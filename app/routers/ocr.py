from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, MedicalDocument, OCRResult, TranslatedMedicalInformation
from app.schemas import OCRCorrectionRequest, OCROut
from app.services.ocr_service import hindi_fallback_active, process_document_ocr, tesseract_diagnostic
from app.auth import require_any_authenticated, log_activity
from app.document_access import get_accessible_document
from app.services.structured_result import decode_structured_result, needs_unclear_confirmation

router = APIRouter(prefix="/api/ocr", tags=["OCR Processing"])

@router.post("/process/{document_id}")
def process_ocr_for_document(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    doc = get_accessible_document(db, document_id, current_user)

    # Run OCR processing using Tesseract / PyMuPDF
    try:
        ocr_data = process_document_ocr(doc.file_path, doc.mime_type)
    except Exception:
        raise HTTPException(status_code=503, detail="The document text could not be read. Check the file and try a clearer photo.")
    if not ocr_data.get("raw_text"):
        raise HTTPException(status_code=422, detail="No readable text was extracted. Try a clearer image or PDF scan.")

    # Check if OCR result already exists for document
    existing_ocr = db.query(OCRResult).filter(OCRResult.document_id == document_id).first()
    if existing_ocr:
        # Old AI explanations/reminders no longer match a newly extracted transcript.
        if doc.translated_info:
            db.delete(doc.translated_info)
        for schedule in list(doc.schedules):
            schedule.status = "discontinued"
        existing_ocr.raw_text = ocr_data["raw_text"]
        existing_ocr.corrected_text = ocr_data["raw_text"]
        existing_ocr.confidence_score = ocr_data["confidence_score"]
        existing_ocr.language_detected = ocr_data["language_detected"]
        existing_ocr.ocr_engine = ocr_data["ocr_engine"]
        existing_ocr.is_verified = False
        db_ocr = existing_ocr
    else:
        db_ocr = OCRResult(
            document_id=doc.id,
            raw_text=ocr_data["raw_text"],
            corrected_text=ocr_data["raw_text"],
            confidence_score=ocr_data["confidence_score"],
            language_detected=ocr_data["language_detected"],
            ocr_engine=ocr_data["ocr_engine"],
            is_verified=False
        )
        db.add(db_ocr)

    doc.status = "ocr_completed"
    db.commit()
    db.refresh(db_ocr)

    log_activity(
        db,
        current_user.id,
        "RUN_OCR",
        f"OCR performed on document ID {document_id} by {current_user.username}. Confidence: {db_ocr.confidence_score}"
    )

    return {
        "message": "OCR text extraction completed.",
        "document_id": doc.id,
        "ocr_result_id": db_ocr.id,
        "raw_text": db_ocr.corrected_text or db_ocr.raw_text,
        "corrected_text": db_ocr.corrected_text or db_ocr.raw_text,
        "confidence_score": db_ocr.confidence_score,
        "is_unclear": ocr_data["is_unclear"],
        "uncertain_words": ocr_data.get("uncertain_words", []),
        "hindi_language_warning": ocr_data.get("hindi_language_warning", hindi_fallback_active()),
        "warning": (
            "OCR can misread handwriting. Check this text against the original document. "
            "Confirm medicine names, amounts, and timing with the prescribing health worker."
            if ocr_data["is_unclear"] else None
        )
    }

@router.get("/result/{document_id}")
def get_ocr_result(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    doc = get_accessible_document(db, document_id, current_user)
    ocr = db.query(OCRResult).filter(OCRResult.document_id == doc.id).first()
    if not ocr:
        raise HTTPException(status_code=404, detail="OCR has not been run on this document yet.")

    structured = decode_structured_result(ocr.raw_text)
    readable_text = ocr.corrected_text or ocr.raw_text
    is_unclear = len(readable_text.strip()) < 25 or ocr.confidence_score < 0.70

    result = {
        "document_id": document_id,
        "raw_text": readable_text,
        "corrected_text": readable_text,
        "confidence_score": ocr.confidence_score,
        "is_verified": ocr.is_verified,
        "hindi_language_warning": hindi_fallback_active(),
        "is_unclear": is_unclear,
        "warning": (
            "Some extracted text has lower OCR confidence. Compare carefully against the original document."
            if is_unclear else None
        ),
        "language_detected": ocr.language_detected,
        "ocr_engine": ocr.ocr_engine,
        "created_at": ocr.created_at.strftime("%Y-%m-%d %H:%M")
    }
    if structured:
        result["structured_result"] = structured
        result["requires_unclear_confirmation"] = needs_unclear_confirmation(structured)
    return result

@router.put("/correct/{document_id}")
def correct_ocr_text(
    document_id: int,
    data: OCRCorrectionRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    doc = get_accessible_document(db, document_id, current_user)
    ocr = db.query(OCRResult).filter(OCRResult.document_id == doc.id).first()
    if not ocr:
        raise HTTPException(status_code=404, detail="OCR result not found for this document.")
    if not data.corrected_text.strip():
        raise HTTPException(status_code=400, detail="Corrected text cannot be empty.")
    structured = decode_structured_result(ocr.raw_text)
    if needs_unclear_confirmation(structured) and not data.confirm_unclear_fields:
        raise HTTPException(
            status_code=409,
            detail="Check every unclear medicine name and instruction against the original, then confirm to continue.",
        )

    new_text = data.corrected_text.strip()
    prior_text = (ocr.corrected_text or ocr.raw_text or "").strip()
    import json
    from datetime import datetime
    try:
        history = json.loads(getattr(ocr, "correction_history_json", None) or "[]")
        if not isinstance(history, list):
            history = []
    except (TypeError, ValueError):
        history = []

    if new_text != prior_text:
        history.append({
            "edited_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            "edited_by": current_user.username,
            "edited_by_role": current_user.role,
            "previous_text": prior_text[:1500],
            "new_text": new_text[:1500],
            "confirmed_unclear": bool(data.confirm_unclear_fields),
        })
        # A changed transcript invalidates AI explanations and reminders from an older version.
        if doc.translated_info:
            db.delete(doc.translated_info)
        for schedule in list(doc.schedules):
            schedule.status = "discontinued"
        # The reviewed transcript is now the source of truth; discard the older
        # structured extraction so later explanations cannot use stale fields.
        if structured:
            ocr.raw_text = new_text
            structured = None
    elif data.confirm_unclear_fields:
        history.append({
            "edited_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
            "edited_by": current_user.username,
            "edited_by_role": current_user.role,
            "confirmed_unclear": True,
            "note": "Confirmed extracted unclear fields against original document.",
        })
    ocr.correction_history_json = json.dumps(history[-20:])
    ocr.corrected_text = new_text
    ocr.is_verified = True  # Human transcript review, or healthcare personnel verification.
    ocr.verified_by_role = current_user.role
    ocr.verified_at = datetime.utcnow()
    doc.status = "ocr_completed"
    db.commit()

    log_activity(
        db,
        current_user.id,
        "OCR_CORRECTION",
        f"User {current_user.username} reviewed and corrected OCR text for document {document_id}"
    )

    result = {
        "message": "Reviewed OCR transcript saved successfully.",
        "document_id": document_id,
        "corrected_text": ocr.corrected_text,
        "is_verified": ocr.is_verified
    }
    if structured:
        result["structured_result"] = structured
    return result
