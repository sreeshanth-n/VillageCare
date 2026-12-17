import json
import shutil
import uuid
import re
import logging
import traceback
from datetime import datetime
from pathlib import Path
from io import BytesIO
from PIL import Image
import fitz
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.database import get_db
from app.config import UPLOAD_DIR, ROLE_PATIENT, ROLE_WORKER, ROLE_ADMIN
from app.models import User, Patient, MedicalDocument, OCRResult
from app.auth import get_current_user, require_any_authenticated, log_activity

router = APIRouter(prefix="/api/documents", tags=["Medical Documents"])
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_DOCUMENT_TYPES = {"prescription", "discharge_summary", "medical_report", "lab_report", "healthcare_instructions", "other"}
STORAGE_NAME_PREFIX = re.compile(r"^[a-f0-9]{12}_(.+)$", re.IGNORECASE)


def _display_file_name(doc: MedicalDocument) -> str:
    stored_name = Path(doc.file_path).name
    display_name = Path(doc.file_name or stored_name).name
    if display_name == stored_name:
        match = STORAGE_NAME_PREFIX.match(stored_name)
        if match:
            return match.group(1)
    return display_name

@router.post("/upload")
def upload_medical_document(
    file: UploadFile = File(...),
    title: str = Form("Medical Prescription"),
    document_type: str = Form("prescription"),
    patient_id: Optional[int] = Form(None),
    notes: Optional[str] = Form(None),
    handwriting_mode: bool = Form(False),
    vision_consent: bool = Form(False),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    """Store a medical record and attempt OCR/AI processing without hiding failures."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Please select a file to upload.")

    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            raise HTTPException(status_code=400, detail="Patient profile not found.")
        target_patient_id = current_user.patient_profile.id
    elif current_user.role == ROLE_WORKER:
        if not patient_id:
            raise HTTPException(status_code=400, detail="Choose an assigned patient before uploading.")
        target_patient = db.query(Patient).filter(Patient.id == patient_id).first()
        if not target_patient:
            raise HTTPException(status_code=404, detail="Target patient not found.")
        from app.document_access import get_accessible_patient
        get_accessible_patient(db, target_patient.id, current_user)
        target_patient_id = target_patient.id
    elif current_user.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Administrators cannot upload patient medical documents.")
    else:
        raise HTTPException(status_code=403, detail="This account cannot upload medical documents.")

    original_name = Path(file.filename).name
    display_name = original_name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Unsupported file format. Allowed formats: JPG, JPEG, PNG, WEBP, PDF.")

    clean_type = (document_type or "prescription").strip().lower()
    if clean_type not in ALLOWED_DOCUMENT_TYPES:
        raise HTTPException(status_code=400, detail="Unsupported document type.")
    clean_title = (title or "Medical Prescription").strip()[:200] or "Medical Prescription"
    clean_notes = (notes or "").strip()[:4000] or None
    if handwriting_mode and not vision_consent:
        raise HTTPException(status_code=400, detail="Please agree before sending this photo to an online reading service.")

    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The selected file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File is larger than the 10 MB upload limit.")

    # Verify file contents, not just the browser-provided extension/MIME type.
    try:
        if ext == ".pdf":
            if not content.startswith(b"%PDF-"):
                raise ValueError("The file does not appear to be a valid PDF.")
            with fitz.open(stream=content, filetype="pdf") as pdf:
                if pdf.page_count < 1:
                    raise ValueError("The PDF contains no pages.")
                if pdf.page_count > 50:
                    raise ValueError("PDFs may contain at most 50 pages.")
            mime_type = "application/pdf"
        else:
            with Image.open(BytesIO(content)) as img:
                img.verify()
            mime_type = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[ext]
    except Exception:
        raise HTTPException(status_code=400, detail=f"The uploaded file is not a readable {ext[1:].upper()} document. Check the file and try again.")

    safe_name = f"{uuid.uuid4().hex[:12]}_{original_name.replace('/', '_').replace('\\', '_')}"
    save_path = UPLOAD_DIR / safe_name
    try:
        save_path.write_bytes(content)
        doc = MedicalDocument(
            patient_id=target_patient_id,
            uploaded_by_user_id=current_user.id,
            title=clean_title,
            document_type=clean_type,
            file_path=str(save_path),
            file_name=display_name,
            file_size=len(content),
            mime_type=mime_type,
            status="uploaded",
            notes=clean_notes
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
    except Exception:
        db.rollback()
        if save_path.exists():
            save_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail="The document could not be saved. Please try again.")

    ocr_info = None
    processing_warning = None
    try:
        from app.services.ocr_service import process_document_ocr
        from app.services.structured_result import (
            confidence_score as structured_confidence,
            encode_structured_result,
            needs_unclear_confirmation,
        )

        ocr_data = None
        if handwriting_mode and mime_type.startswith("image/"):
            from app.services.vision_ocr import (
                VisionReadError, provider_status, read_structured_prescription,
            )
            try:
                from app.services.ai_service import KNOWN_MEDICINES
                from app.services.vision_ocr import structured_review_text
                structured = read_structured_prescription(content, KNOWN_MEDICINES)
                structured["online_translation_consent"] = bool(vision_consent)
                ocr_data = {
                    "raw_text": encode_structured_result(structured),
                    "corrected_text": structured_review_text(structured),
                    "structured_result": structured,
                    "confidence_score": structured_confidence(structured),
                    "is_unclear": needs_unclear_confirmation(structured) or structured_confidence(structured) < 0.6,
                    "ocr_engine": provider_status()["engine_name"],
                    "language_detected": "structured",
                    "hindi_language_warning": False,
                    "warning": None,
                }
            except VisionReadError as exc:
                processing_warning = exc.public_message
            except Exception as exc:
                logger.warning("Optional online reader failed (%s, module=%s)", type(exc).__name__, getattr(exc, "name", "unknown"))
                processing_warning = "Online reading could not finish. The document will use standard text reading instead."
        if ocr_data is None:
            ocr_data = process_document_ocr(str(save_path), mime_type)
        if not ocr_data.get("raw_text"):
            raise RuntimeError("No readable text was detected. Try a clearer, well-lit image or a scanned PDF.")

        db_ocr = OCRResult(
            document_id=doc.id,
            raw_text=ocr_data["raw_text"],
            corrected_text=ocr_data.get("corrected_text") or ocr_data["raw_text"],
            confidence_score=ocr_data["confidence_score"],
            language_detected=ocr_data["language_detected"],
            ocr_engine=ocr_data["ocr_engine"],
            is_verified=False
        )
        db.add(db_ocr)
        doc.status = "ocr_completed"
        db.commit()
        db.refresh(doc)
        db.refresh(db_ocr)
        ocr_info = {
            "raw_text": db_ocr.corrected_text or db_ocr.raw_text,
            "corrected_text": db_ocr.corrected_text,
            "confidence_score": db_ocr.confidence_score,
            "is_verified": False,
            "is_unclear": ocr_data.get("is_unclear", False),
            "language_detected": db_ocr.language_detected,
            "ocr_engine": db_ocr.ocr_engine,
            "hindi_language_warning": ocr_data.get("hindi_language_warning", False),
            "uncertain_words": ocr_data.get("uncertain_words", []),
            "warning": ocr_data.get("warning")
        }
        structured = ocr_data.get("structured_result")
        if structured:
            ocr_info["structured_result"] = structured
            ocr_info["requires_unclear_confirmation"] = needs_unclear_confirmation(structured)
        processing_warning = processing_warning or ocr_data.get("warning")
    except Exception as exc:
        # Log only the exception type. Never log document bytes, extracted text,
        # provider keys, or provider responses.
        failure = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
        site = f" at {Path(failure.filename).name}:{failure.lineno}" if failure else ""
        logger.warning("Document text reading failed (%s%s)", type(exc).__name__, site)
        db.rollback()
        doc = db.query(MedicalDocument).filter(MedicalDocument.id == doc.id).first()
        if doc:
            doc.status = "failed"
            db.commit()
        processing_warning = "Document saved, but text reading did not finish. Try a clearer image or ask a health worker to review it."

    log_activity(db, current_user.id, "DOCUMENT_UPLOAD", f"Document '{doc.title}' uploaded by {current_user.username} for Patient ID {target_patient_id}")

    return {
        "message": "Document uploaded and OCR processing completed." if ocr_info else "Document saved, but OCR could not be completed.",
        "document_id": doc.id,
        "title": doc.title,
        "file_name": _display_file_name(doc),
        "file_url": f"/api/documents/{doc.id}/file",
        "status": doc.status,
        "document_type": doc.document_type,
        "ocr_result": ocr_info,
        "hindi_language_warning": ocr_info.get("hindi_language_warning", False) if ocr_info else False,
        "ai_result": None,
        "processing_warning": processing_warning
    }

@router.get("")
def list_documents(
    patient_id: Optional[int] = None,
    document_type: Optional[str] = Query(None, max_length=50),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    query = db.query(MedicalDocument)

    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            return []
        query = query.filter(MedicalDocument.patient_id == current_user.patient_profile.id)
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile:
            raise HTTPException(status_code=403, detail="Healthcare worker profile not found.")
        query = query.join(Patient).filter(Patient.assigned_worker_id == current_user.worker_profile.id)
        if patient_id:
            from app.document_access import get_accessible_patient
            get_accessible_patient(db, patient_id, current_user)
            query = query.filter(MedicalDocument.patient_id == patient_id)
    else:
        raise HTTPException(status_code=403, detail="Administrators do not have access to patient medical records.")

    if document_type:
        clean_type = document_type.strip().lower()
        if clean_type not in ALLOWED_DOCUMENT_TYPES:
            raise HTTPException(status_code=422, detail="Choose a valid document type.")
        query = query.filter(MedicalDocument.document_type == clean_type)

    docs = query.order_by(MedicalDocument.created_at.desc(), MedicalDocument.id.desc()).all()
    results = []
    for d in docs:
        results.append({
            "id": d.id,
            "patient_id": d.patient_id,
            "patient_name": d.patient.user.full_name if d.patient and d.patient.user else "Patient",
            "patient_code": d.patient.patient_code if d.patient else "",
            "title": d.title,
            "document_type": d.document_type,
            "file_name": _display_file_name(d),
            "file_path": f"/api/documents/{d.id}/file",
            "file_url": f"/api/documents/{d.id}/file",
            "status": d.status,
            "notes": d.notes,
            "created_at": d.created_at.strftime("%Y-%m-%d %H:%M"),
            "has_ocr": d.ocr_result is not None,
            "has_ai_result": d.translated_info is not None
        })
    return results

@router.get("/vision-status")
def get_document_vision_status(current_user: User = Depends(require_any_authenticated)):
    """Expose sanitized vision engine availability for prescription scanning UI."""
    from app.services.vision_ocr import provider_status
    return provider_status()


@router.post("/{document_id}/analyze-vision")
def analyze_document_with_openai_vision(
    document_id: int,
    vision_consent: bool = Query(False),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    """Interpret an uploaded prescription/medical image directly using OpenAI Vision."""
    from app.document_access import get_accessible_document
    from app.services.ai_service import KNOWN_MEDICINES
    from app.services.structured_result import (
        confidence_score as structured_confidence,
        encode_structured_result,
        needs_unclear_confirmation,
    )
    from app.services.vision_ocr import (
        VisionReadError,
        provider_status,
        read_structured_prescription,
        structured_review_text,
    )

    doc = get_accessible_document(db, document_id, current_user)
    if not (doc.mime_type or "").startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Direct vision image analysis applies to uploaded images (JPG, PNG, WebP). Use standard text reading for PDFs.",
        )
    if not vision_consent:
        raise HTTPException(
            status_code=400,
            detail="Please confirm consent to send this prescription photo for online AI image interpretation.",
        )
    file_path = Path(doc.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Uploaded image file was not found on the server.")

    status_info = provider_status()
    if not status_info.get("available"):
        raise HTTPException(
            status_code=503,
            detail="OpenAI Vision is not currently configured on the server. Review or edit the transcript manually.",
        )

    try:
        image_bytes = file_path.read_bytes()
        structured = read_structured_prescription(image_bytes, KNOWN_MEDICINES)
    except VisionReadError as exc:
        raise HTTPException(status_code=502, detail=exc.public_message)
    except Exception as exc:
        logger.warning("Direct vision analysis failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="OpenAI Vision could not finish analyzing this image. Please try again or review manually.",
        )

    structured["online_translation_consent"] = True
    encoded = encode_structured_result(structured)
    review_text = structured_review_text(structured)
    conf_score = structured_confidence(structured)
    requires_confirm = needs_unclear_confirmation(structured)
    is_unclear = requires_confirm or conf_score < 0.6

    existing_ocr = db.query(OCRResult).filter(OCRResult.document_id == doc.id).first()
    if existing_ocr:
        existing_ocr.raw_text = encoded
        existing_ocr.corrected_text = review_text
        existing_ocr.confidence_score = conf_score
        existing_ocr.language_detected = "structured"
        existing_ocr.ocr_engine = status_info["engine_name"]
        existing_ocr.is_verified = False
        existing_ocr.verified_by_role = None
        existing_ocr.verified_at = None
        db_ocr = existing_ocr
    else:
        db_ocr = OCRResult(
            document_id=doc.id,
            raw_text=encoded,
            corrected_text=review_text,
            confidence_score=conf_score,
            language_detected="structured",
            ocr_engine=status_info["engine_name"],
            is_verified=False,
        )
        db.add(db_ocr)

    if doc.translated_info:
        db.delete(doc.translated_info)
    for schedule in list(doc.schedules):
        schedule.status = "discontinued"
    doc.status = "ocr_completed"
    db.commit()
    db.refresh(db_ocr)

    log_activity(db, current_user.id, "VISION_ANALYSIS", f"Ran direct OpenAI Vision analysis on document {doc.id}")
    return {
        "document_id": doc.id,
        "raw_text": db_ocr.corrected_text or db_ocr.raw_text,
        "corrected_text": db_ocr.corrected_text,
        "confidence_score": db_ocr.confidence_score,
        "is_verified": False,
        "is_unclear": is_unclear,
        "language_detected": db_ocr.language_detected,
        "ocr_engine": db_ocr.ocr_engine,
        "structured_result": structured,
        "requires_unclear_confirmation": requires_confirm,
        "message": "Prescription image analyzed. Review any uncertain items against the original photo before saving.",
    }


@router.get("/{document_id}")
def get_document_details(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    from app.document_access import get_accessible_document
    doc = get_accessible_document(db, document_id, current_user)

    ocr_info = None
    if doc.ocr_result:
        from app.services.ocr_service import hindi_fallback_active
        from app.services.structured_result import decode_structured_result, needs_unclear_confirmation
        structured = decode_structured_result(doc.ocr_result.raw_text)
        readable_text = doc.ocr_result.corrected_text or doc.ocr_result.raw_text
        try:
            correction_history = json.loads(doc.ocr_result.correction_history_json or "[]")
        except (TypeError, ValueError):
            correction_history = []
        ocr_info = {
            "id": doc.ocr_result.id,
            "raw_text": readable_text,
            "corrected_text": readable_text,
            "confidence_score": doc.ocr_result.confidence_score,
            "is_verified": doc.ocr_result.is_verified,
            "verified_by_role": getattr(doc.ocr_result, "verified_by_role", None),
            "verified_at": doc.ocr_result.verified_at.strftime("%Y-%m-%d %H:%M") if getattr(doc.ocr_result, "verified_at", None) else None,
            "correction_history": correction_history,
            "ocr_engine": doc.ocr_result.ocr_engine,
            "is_unclear": len((readable_text or "").strip()) < 25 or doc.ocr_result.confidence_score < 0.70,
            "hindi_language_warning": hindi_fallback_active(),
            "created_at": doc.ocr_result.created_at.strftime("%Y-%m-%d %H:%M")
        }
        if structured:
            ocr_info["structured_result"] = structured
            ocr_info["requires_unclear_confirmation"] = needs_unclear_confirmation(structured)

    ai_info = None
    if doc.translated_info:
        from app.services.ai_service import process_prescription_with_ai
        meds = []
        try:
            if doc.translated_info.extracted_medicines_json:
                meds = json.loads(doc.translated_info.extracted_medicines_json)
        except Exception:
            meds = []
        nlp = process_prescription_with_ai(
            (doc.ocr_result.corrected_text or doc.ocr_result.raw_text) if doc.ocr_result else "",
            doc.id,
            document_type=doc.document_type or "prescription",
        )

        ai_info = {
            "id": doc.translated_info.id,
            "document_type": doc.document_type or "prescription",
            "medicines": meds,
            "identified_medicines": meds,
            "symptoms": nlp.get("symptoms", []),
            "doctor_info": nlp.get("doctor_info", {}),
            "lab_findings": nlp.get("lab_findings", []),
            "extracted_entities": nlp.get("extracted_entities", {}),
            "doctor_notes": doc.translated_info.doctor_notes,
            "warnings": doc.translated_info.warnings,
            "simplified_english": doc.translated_info.simplified_english,
            "simplified_hindi": doc.translated_info.simplified_hindi
        }

    return {
        "id": doc.id,
        "patient_id": doc.patient_id,
        "patient_name": doc.patient.user.full_name if doc.patient and doc.patient.user else "Patient",
        "title": doc.title,
        "document_type": doc.document_type,
        "file_name": _display_file_name(doc),
        "file_url": f"/api/documents/{doc.id}/file",
        "mime_type": doc.mime_type,
        "status": doc.status,
        "notes": doc.notes,
        "created_at": doc.created_at.strftime("%Y-%m-%d %H:%M"),
        "ocr_result": ocr_info,
        "ai_result": ai_info
    }

@router.delete("/{document_id}")
def delete_document(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    from app.document_access import get_accessible_document
    doc = get_accessible_document(db, document_id, current_user)

    # Remove physical file if present
    file_path = Path(doc.file_path)
    if file_path.exists():
        try:
            file_path.unlink()
        except OSError:
            raise HTTPException(status_code=500, detail="The document file could not be removed. Please try again.")

    db.delete(doc)
    db.commit()
    log_activity(db, current_user.id, "DOCUMENT_DELETE", f"Document ID {document_id} deleted by {current_user.username}")
    return {"message": "Document removed successfully."}


@router.get("/{document_id}/file")
def serve_document_file(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    """Stream the original uploaded file for in-browser preview."""
    from app.document_access import get_accessible_document
    doc = get_accessible_document(db, document_id, current_user)

    file_path = Path(doc.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Physical file not found on server.")

    mime = doc.mime_type or "image/jpeg"
    return FileResponse(
        path=str(file_path),
        media_type=mime,
        filename=_display_file_name(doc),
        content_disposition_type="inline"
    )
