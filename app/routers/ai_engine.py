import json
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, MedicalDocument, OCRResult, TranslatedMedicalInformation
from app.schemas import AIProcessRequest, AIProcessResponse, AIChatRequest, AIGuidanceRequest, DocumentTranslationRequest
from app.services.ai_service import process_prescription_with_ai
from app.services.prescription_chat import answer_prescription_question
from app.auth import require_any_authenticated, log_activity
from app.document_access import get_accessible_document
from app.services.multilingual_service import (
    get_translation_languages, translate_medical_text, TranslationUnavailable
)
from app.services.prescription_chat import prescription_guidance
from app.services.text_safety import strip_markdown
from app.services.structured_result import decode_structured_result
from app.services.ai_service import summarize_prescription
from app.services.phrase_service import LANGUAGE_NAMES
from app.services.text_safety import translation_fact_mismatches

router = APIRouter(prefix="/api/ai", tags=["AI Medical Assistance Engine"])

@router.post("/process/{document_id}", response_model=AIProcessResponse)
def process_document_with_ai(
    document_id: int,
    payload: AIProcessRequest = None,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    doc = get_accessible_document(db, document_id, current_user)

    ocr = doc.ocr_result
    # Require the OCR transcript to be reviewed before generating patient-facing
    # medication explanations. Upload-time preliminary analysis remains advisory.
    text_to_process = ""
    if ocr:
        if not ocr.is_verified:
            raise HTTPException(
                status_code=409,
                detail="Review and save the extracted text against the original document before running the medical explanation."
            )
        saved_text = (ocr.corrected_text or ocr.raw_text or "").strip()
        if payload and payload.text and payload.text.strip() and payload.text.strip() != saved_text:
            raise HTTPException(status_code=400, detail="Save the edited OCR transcript before processing it.")
        text_to_process = saved_text
    elif payload and payload.text and payload.text.strip():
        text_to_process = payload.text.strip()
    else:
        raise HTTPException(
            status_code=400,
            detail="No extracted prescription text found. Please run OCR or provide text."
        )

    # Run AI extraction, simplification, and bilingual translation
    ai_result = process_prescription_with_ai(text_to_process, document_id, document_type=doc.document_type or "prescription")
    ocr_conf = ocr.confidence_score if ocr else None
    has_uncertain_ocr = bool(
        (ocr and (ocr.confidence_score < 0.7 or not ocr.is_verified))
        or (ai_result.get("extracted_entities") or {}).get("uncertain_medicines_count", 0) > 0
    )
    ai_result["ocr_confidence_score"] = ocr_conf
    ai_result["has_uncertain_ocr"] = has_uncertain_ocr

    # Persist or update TranslatedMedicalInformation
    existing_trans = db.query(TranslatedMedicalInformation).filter(
        TranslatedMedicalInformation.document_id == document_id
    ).first()

    meds_json = json.dumps(ai_result["identified_medicines"], ensure_ascii=False)

    if existing_trans:
        existing_trans.extracted_medicines_json = meds_json
        existing_trans.doctor_notes = ai_result["doctor_notes"]
        existing_trans.warnings = ai_result["warnings"]
        existing_trans.simplified_english = ai_result["simplified_english"]
        existing_trans.simplified_hindi = ai_result["simplified_hindi"]
        db_trans = existing_trans
    else:
        db_trans = TranslatedMedicalInformation(
            document_id=doc.id,
            extracted_medicines_json=meds_json,
            doctor_notes=ai_result["doctor_notes"],
            warnings=ai_result["warnings"],
            simplified_english=ai_result["simplified_english"],
            simplified_hindi=ai_result["simplified_hindi"]
        )
        db.add(db_trans)

    doc.status = "processed"
    db.commit()

    log_activity(
        db,
        current_user.id,
        "AI_PROCESS",
        f"AI simplified medical instructions & generated Hindi/English translation for document {document_id}"
    )

    return {key: strip_markdown(value) if isinstance(value, str) else value for key, value in ai_result.items()}

@router.get("/result/{document_id}", response_model=AIProcessResponse)
def get_ai_result(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    doc = get_accessible_document(db, document_id, current_user)

    trans = doc.translated_info
    if not trans:
        raise HTTPException(status_code=404, detail="AI has not processed this document yet.")

    ocr = doc.ocr_result
    raw_text = ocr.corrected_text or ocr.raw_text if ocr else ""
    analysis = process_prescription_with_ai(raw_text, document_id, document_type=doc.document_type or "prescription")

    meds = []
    if trans.extracted_medicines_json:
        try:
            meds = json.loads(trans.extracted_medicines_json)
        except Exception:
            meds = []

    from app.services.translation_service import EMERGENCY_DISCLAIMER

    result = {
        "document_id": document_id,
        "document_type": doc.document_type or "prescription",
        "original_text": raw_text,
        "identified_medicines": meds,
        "identified_conditions": analysis["identified_conditions"],
        "symptoms": analysis.get("symptoms", []),
        "doctor_info": analysis.get("doctor_info", {}),
        "lab_findings": analysis.get("lab_findings", []),
        "extracted_entities": analysis.get("extracted_entities", {}),
        "ocr_confidence_score": ocr.confidence_score if ocr else None,
        "has_uncertain_ocr": bool((ocr and ocr.confidence_score < 0.7) or (analysis.get("extracted_entities") or {}).get("uncertain_medicines_count", 0) > 0),
        "treatment_instructions": analysis["treatment_instructions"],
        "doctor_notes": trans.doctor_notes or "",
        "warnings": trans.warnings or "",
        "simplified_english": trans.simplified_english or "",
        "simplified_hindi": trans.simplified_hindi or "",
        "safety_disclaimer_en": EMERGENCY_DISCLAIMER["en"],
        "safety_disclaimer_hi": strip_markdown(EMERGENCY_DISCLAIMER["hi"])
    }
    return {key: strip_markdown(value) if isinstance(value, str) else value for key, value in result.items()}

@router.post("/quick-simplify")
def quick_simplify_custom_text(
    payload: AIProcessRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    """Allows testing or ad-hoc medical simplification for healthcare workers or patients."""
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Administrators do not process patient medical text.")
    if not payload.text or not payload.text.strip():
        raise HTTPException(status_code=400, detail="Text cannot be empty.")

    result = process_prescription_with_ai(payload.text.strip(), document_id=0)
    target = (payload.target_language or "").strip().lower()
    if target and target in LANGUAGE_NAMES:
        summary = summarize_prescription(result, target)
        translated_text = strip_markdown(summary["text"])
        from app.services.openai_service import is_openai_configured, simplify_reviewed_prescription
        if is_openai_configured():
            ai_text = simplify_reviewed_prescription(
                payload.text.strip(),
                result.get("identified_medicines", []),
                target_language=target,
            )
            if ai_text and not translation_fact_mismatches(payload.text.strip(), strip_markdown(ai_text)):
                translated_text = strip_markdown(ai_text)
        result["translated_text"] = translated_text
        result["language_code"] = target
        result["language_name"] = LANGUAGE_NAMES[target]
    log_activity(db, current_user.id, "AI_QUICK_SIMPLIFY", f"Quick medical text simplified by {current_user.username}")
    return {key: strip_markdown(value) if isinstance(value, str) else value for key, value in result.items()}


@router.get("/languages")
def list_translation_languages(current_user: User = Depends(require_any_authenticated)):
    """Show available phrase drafts and whether they have native-speaker review."""
    return {"languages": get_translation_languages()}


@router.post("/translate/{document_id}")
def translate_reviewed_document(
    document_id: int,
    payload: DocumentTranslationRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    """Build a reviewed explanation from fixed phrase files and safe free-text fallbacks."""
    doc = get_accessible_document(db, document_id, current_user)
    ocr = doc.ocr_result
    if not ocr:
        raise HTTPException(status_code=409, detail="Run OCR on this document before translating it.")
    if not ocr.is_verified:
        raise HTTPException(status_code=409, detail="Review and save the extracted text before translating it.")
    source_text = (ocr.corrected_text or ocr.raw_text or "").strip()
    if not source_text:
        raise HTTPException(status_code=422, detail="There is no reviewed text to translate.")

    target = (payload.target_language or "").strip().lower()
    if target not in LANGUAGE_NAMES:
        raise HTTPException(status_code=422, detail="Choose a supported language.")
    analysis = process_prescription_with_ai(source_text, doc.id, document_type=doc.document_type or "prescription")
    structured = decode_structured_result(ocr.raw_text)
    allow_online = bool(structured and structured.get("online_translation_consent"))
    summary = summarize_prescription(analysis, target, allow_online=allow_online, document_type=doc.document_type or "prescription")
    translated_text = strip_markdown(summary["text"])
    engine_label = "Reviewed phrase files"

    from app.services.openai_service import is_openai_configured, openai_status, simplify_reviewed_prescription
    ai_fallback_reason = None
    if is_openai_configured():
        ai_text = simplify_reviewed_prescription(
            source_text,
            analysis.get("identified_medicines", []),
            target_language=target,
        )
        if ai_text:
            translated_text = strip_markdown(ai_text)
            engine_label = "ChatGPT (Reviewed)"
        else:
            ai_fallback_reason = openai_status().get("last_error") or "safety_or_network_fallback"

    mismatches = translation_fact_mismatches(source_text, translated_text) if target != "en" else []
    fallback = bool(mismatches)
    if fallback:
        summary = summarize_prescription(analysis, "en", document_type=doc.document_type or "prescription")
        translated_text = strip_markdown(summary.get("text") or analysis.get("simplified_english") or source_text)
        target = "en"
        engine_label = "Reviewed phrase files"
    result = {
        "language_code": target,
        "language_name": LANGUAGE_NAMES[target],
        "translated_text": translated_text,
        "medicine_cards": summary.get("medicine_cards", []),
        "engine": engine_label,
        "translation_warning": fallback,
        "fallback": fallback,
        "ai_fallback_reason": ai_fallback_reason,
    }

    log_activity(db, current_user.id, "DOCUMENT_TRANSLATION", f"Translated document {document_id} into {result['language_code']}")
    return {
        "document_id": document_id,
        "source_language": "en",
        **result,
        "safety_note": "Showing the simple version. Please check with your doctor or pharmacist." if fallback else "Please check medicine names and directions with your doctor or pharmacist.",
        "fact_mismatches": mismatches,
    }


@router.post("/chat")
def prescription_chat(
    payload: AIChatRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    """A safe, context-aware helper for questions about a selected prescription."""
    result = answer_prescription_question(
        db=db,
        current_user=current_user,
        question=payload.question,
        document_id=payload.document_id,
        language=payload.language or "en",
    )
    return {key: strip_markdown(value) if isinstance(value, str) else value for key, value in result.items()}


@router.post("/guidance")
def reviewed_document_guidance(
    payload: AIGuidanceRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    """Return one of three rule-based explanations from a reviewed document."""
    return prescription_guidance(db, current_user, payload.document_id, payload.focus, payload.language)
