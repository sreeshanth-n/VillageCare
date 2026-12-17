from pathlib import Path
import uuid
import pytest

from fastapi.testclient import TestClient
from app.main import app

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


def _patient_headers():
    username = f"portalfix{uuid.uuid4().hex[:8]}"
    response = client.post("/api/auth/register", json={
        "username": username,
        "password": "testpass123",
        "full_name": "Prescription Portal Test",
        "role": "patient"
    })
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_chat_greeting_and_languages_endpoint():
    headers = _patient_headers()
    greeting = client.post("/api/ai/chat", headers=headers, json={"question": "hi", "language": "en"})
    assert greeting.status_code == 200, greeting.text
    assert "Hello" in greeting.json()["response"]
    languages = client.get("/api/ai/languages", headers=headers)
    assert languages.status_code == 200, languages.text
    codes = {item["code"] for item in languages.json()["languages"]}
    assert {"en", "hi", "bn", "ta", "te", "mr", "or"}.issubset(codes)


def test_reviewed_document_translation_hindi_and_english():
    from app.services.ocr_service import is_tesseract_available
    if not is_tesseract_available():
        pytest.skip("Tesseract is not installed; OCR-backed translation flow skipped. Install Tesseract OCR and rerun.")
    headers = _patient_headers()
    sample = ROOT / "sample_prescriptions" / "sample_prescription_fever.jpg"
    with sample.open("rb") as image_file:
        upload = client.post(
            "/api/documents/upload",
            headers=headers,
            data={"title": "Translation test", "document_type": "prescription"},
            files={"file": ("translation-test.jpg", image_file, "image/jpeg")}
        )
    assert upload.status_code == 200, upload.text
    document_id = upload.json()["document_id"]
    assert upload.json()["ocr_result"] and upload.json()["ocr_result"]["raw_text"]

    reviewed_text = "Tab Paracetamol 500mg BD for 3 days"
    correction = client.put(
        f"/api/ocr/correct/{document_id}",
        headers=headers,
        json={"corrected_text": reviewed_text}
    )
    assert correction.status_code == 200, correction.text

    english = client.post(
        f"/api/ai/translate/{document_id}",
        headers=headers,
        json={"target_language": "en"}
    )
    assert english.status_code == 200, english.text
    english_text = english.json()["translated_text"]
    assert "Take Paracetamol 500mg two times a day" in english_text
    assert "Written advice: Tab Paracetamol" not in english_text

    hindi = client.post(
        f"/api/ai/translate/{document_id}",
        headers=headers,
        json={"target_language": "hi"}
    )
    assert hindi.status_code == 200, hindi.text
    assert hindi.json()["translated_text"]
    assert hindi.json()["language_code"] == "hi"

    # The chat endpoint stays on the prescription workflow and answers from reviewed text.
    chat = client.post("/api/ai/chat", headers=headers, json={
        "question": "What is the dose?", "document_id": document_id, "language": "en"
    })
    assert chat.status_code == 200, chat.text
    assert "Recorded details" in chat.json()["response"]
    assert "Paracetamol 500mg" in chat.json()["response"]

    # A second patient must not be able to query another patient's medical record.
    other_patient = _patient_headers()
    forbidden = client.post("/api/ai/chat", headers=other_patient, json={
        "question": "What is the dose?", "document_id": document_id, "language": "en"
    })
    assert forbidden.status_code == 403, forbidden.text


def test_patient_portal_unifies_document_tools_and_has_handlers():
    html = (ROOT / "app" / "static" / "patient.html").read_text(encoding="utf-8")
    js = (ROOT / "app" / "static" / "js" / "patient.js").read_text(encoding="utf-8")
    assert "Upload Medical Documents" not in html
    assert "id=\"view-upload\"" not in html
    assert "id=\"view-ocr-reader\"" not in html
    assert "id=\"view-ai-assistant\"" not in html
    assert "id=\"ocr-reader-upload-form\"" in html
    assert "Translate document" in html
    assert "Translate prescriptions, discharge summaries and healthcare instructions" in html
    assert 'value="healthcare_instructions"' in html
    assert "handleAIChatSubmit(event)" in html
    assert "function handleAIChatSubmit(event)" in js
    assert "function handleLogout()" in js
