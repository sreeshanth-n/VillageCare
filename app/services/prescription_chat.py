"""Reviewed-document-only prescription Q&A built from extracted fields."""
from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.document_access import get_accessible_document
from app.models import User
from app.services.ai_service import process_prescription_with_ai, summarize_prescription
from app.services.phrase_service import LANGUAGE_CODES, medicine_card, phrase, translate_free_text
from app.services.structured_result import decode_structured_result
from app.services.text_safety import strip_markdown


def _language(code: str) -> str:
    return code if code in LANGUAGE_CODES else "en"


def _followup_lines(analysis: dict, language: str, online_consent: bool) -> list[str]:
    return [
        translate_free_text(item.get("source_text", ""), language, online_consent)["text"]
        for item in analysis.get("treatment_instructions", [])
        if item.get("category") == "follow_up"
    ]


def answer_prescription_question(
    db: Session,
    current_user: User,
    question: str,
    document_id: int | None = None,
    language: str = "en",
) -> dict:
    """Answer from reviewed medicine fields only; never return the OCR transcript."""
    question = (question or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Type a question first.")
    if len(question) > 1200:
        raise HTTPException(status_code=413, detail="Please keep the question under 1,200 characters.")

    code = _language(language or "en")
    normalized = question.casefold().strip(" .,!?।")
    if normalized in {"hi", "hello", "hey", "namaste", "नमस्ते", "हेलो", "हाय"}:
        greeting = "Hello! Ask me about the medicine names and directions in a reviewed prescription." if code == "en" else phrase(code, "safety_note")
        return {"response": greeting, "document_id": document_id}

    doc = get_accessible_document(db, document_id, current_user) if document_id else None
    if not doc:
        message = "Select a prescription and review its text first." if code == "en" else phrase(code, "safety_note")
        return {"response": message, "document_id": None}
    ocr = doc.ocr_result
    if not ocr:
        return {"response": phrase(code, "no_medicines"), "document_id": doc.id}
    if not ocr.is_verified:
        return {"response": phrase(code, "chat_review_first"), "document_id": doc.id}

    text = (ocr.corrected_text or "").strip()
    if not text:
        return {"response": phrase(code, "no_medicines"), "document_id": doc.id}
    analysis = process_prescription_with_ai(text, doc.id)
    structured = decode_structured_result(ocr.raw_text)
    allow_online = bool(structured and structured.get("online_translation_consent"))
    medicines = analysis.get("identified_medicines", [])
    cards = [medicine_card(item, code) for item in medicines]

    asks_diagnosis = any(term in normalized for term in (
        "diagnos", "what illness", "what disease", "do i have", "is it infection", "मुझे कौन सी बीमारी", "क्या बीमारी",
    ))
    asks_to_change = any(term in normalized for term in (
        "stop", "stopping", "discontinue", "change dose", "change the dose", "increase dose", "increase the dose", "reduce dose", "reduce the dose", "double dose", "double the dose", "half dose", "half the dose",
        "बंद कर", "मात्रा बदल", "खुराक बदल", "दोगुनी मात्रा",
    ))
    asks_personal_safety = any(term in normalized for term in (
        "side effect", "safe for me", "allerg", "pregnan", "breastfeed", "reaction", "दुष्प्रभाव", "एलर्जी", "गर्भवती",
    ))

    if asks_diagnosis:
        response = phrase(code, "chat_refuse_diagnosis")
    elif asks_to_change:
        response = phrase(code, "chat_refuse_action")
    elif asks_personal_safety:
        response = phrase(code, "safety_note")
    else:
        from app.services.openai_service import answer_health_chatbot, is_openai_configured
        ai_reply = answer_health_chatbot(question, code, reviewed_prescription=text) if is_openai_configured() else None
        if ai_reply:
            response = ai_reply
        elif any(term in normalized for term in ("avoid", "should i avoid", "what should i avoid", "क्या बच", "किससे बच")):
            cautions = [f"{card['name']}: {card['caution']}" for card in cards]
            response = "\n".join(cautions) if cautions else phrase(code, "safety_note")
        elif any(term in normalized for term in ("when should i see", "when should i go", "when do i return", "health centre", "return to the doctor")):
            follow_up = _followup_lines(analysis, code, allow_online)
            response = "\n".join(follow_up) if follow_up else ""
            response = "\n".join(part for part in (response, phrase(code, "urgent_heading"), phrase(code, "urgent_line")) if part)
        elif any(term in normalized for term in ("when", "timing", "dose", "dosage", "how many", "कब", "मात्रा", "खुराक", "कितनी बार")):
            lines = [f"{card['name']}: {card['take']}" for card in cards]
            response = "\n".join(lines) if lines else phrase(code, "no_medicines")
            response += "\n" + phrase(code, "safety_note")
        elif any(term in normalized for term in ("medicine", "medicines", "tablet", "drug", "दवा", "गोली")):
            names = [card["name"] for card in cards]
            response = f"{phrase(code, 'medicines_heading')}: " + (", ".join(names) if names else phrase(code, "no_medicines"))
        elif any(term in normalized for term in ("what should i ask", "questions to ask", "ask my doctor", "डॉक्टर से क्या पूछ")):
            response = "\n".join([
                phrase(code, "doctor_questions_heading"), phrase(code, "doctor_question_name"),
                phrase(code, "doctor_question_amount"), phrase(code, "doctor_question_days"),
                phrase(code, "doctor_question_return"),
            ])
        elif any(term in normalized for term in ("doctor", "see", "return", "health centre", "when should", "डॉक्टर", "केंद्र", "कब दिख")):
            follow_up = _followup_lines(analysis, code, allow_online)
            response = "\n".join(follow_up) if follow_up else ""
            response = "\n".join(part for part in (response, phrase(code, "urgent_heading"), phrase(code, "urgent_line")) if part)
        else:
            response = "\n".join([
                phrase(code, "doctor_questions_heading"),
                phrase(code, "doctor_question_name"),
                phrase(code, "doctor_question_amount"),
                phrase(code, "doctor_question_days"),
                phrase(code, "doctor_question_return"),
            ])
    if not (asks_diagnosis or asks_to_change or asks_personal_safety) and medicines:
        response = phrase(code, "recorded_details") + ":\n" + response
    return {"response": strip_markdown(response), "document_id": doc.id, "language": code}


def prescription_guidance(db: Session, current_user: User, document_id: int, focus: str, language: str) -> dict:
    """Create rule-based guidance from a human-reviewed document."""
    doc = get_accessible_document(db, document_id, current_user)
    ocr = doc.ocr_result
    if not ocr or not ocr.is_verified:
        raise HTTPException(status_code=409, detail="Review and save the document text before continuing.")
    reviewed_text = (ocr.corrected_text or "").strip()
    if not reviewed_text:
        raise HTTPException(status_code=422, detail="There is no reviewed text to explain.")

    code = _language(language or "en")
    analysis = process_prescription_with_ai(reviewed_text, doc.id)
    structured = decode_structured_result(ocr.raw_text)
    allow_online = bool(structured and structured.get("online_translation_consent"))
    if focus == "explain":
        answer = summarize_prescription(analysis, code, allow_online=allow_online)["text"]
    elif focus == "medicines":
        cards = [medicine_card(item, code) for item in analysis.get("identified_medicines", [])]
        answer = "\n".join([phrase(code, "medicines_heading"), *[
            "\n".join((card["name"], card["take"], card["purpose"], card["caution"])) for card in cards
        ]]) if cards else phrase(code, "no_medicines")
    else:
        follow_up = _followup_lines(analysis, code, allow_online)
        answer = "\n".join([
            phrase(code, "doctor_questions_heading"),
            phrase(code, "doctor_question_name"),
            phrase(code, "doctor_question_amount"),
            phrase(code, "doctor_question_days"),
            phrase(code, "doctor_question_return"),
            *follow_up,
        ])
    return {"document_id": doc.id, "response": strip_markdown(answer), "language": code}

