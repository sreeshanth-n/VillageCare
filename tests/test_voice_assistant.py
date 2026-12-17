"""Acceptance checks for authenticated voice guidance and local safety handling."""
import re
import uuid

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import MedicalDocument, OCRResult, Patient, User
from app.services.multilingual_service import TranslationUnavailable
from app.services.voice_intents import match_voice_intent

client = TestClient(app)


@pytest.mark.parametrize("language,phrase,expected", [
    ("en", "Open medicines", "medicines"),
    ("hi", "दवाएँ खोलें", "medicines"),
    ("te", "మందులు తెరవండి", "medicines"),
    ("en", "ambulance", "emergency"),
    ("hi", "एम्बुलेंस", "emergency"),
    ("te", "అంబులెన్స్", "emergency"),
])
def test_voice_navigation_and_emergency_intents(language, phrase, expected):
    assert match_voice_intent(phrase, language) == expected


@pytest.mark.parametrize("language,phrase", [
    ("en", "ambulance"), ("hi", "मदद चाहिए"), ("te", "అత్యవసరం"),
    ("bn", "অ্যাম্বুলেন্স"), ("ta", "அவசரம்"), ("ur", "ہنگامی حالت"),
])
def test_emergency_voice_shortcuts_return_108_without_confirmation(language, phrase):
    response = client.post("/api/voice/query", headers=_login(), json={"transcript": phrase, "language": language})
    assert response.status_code == 200, response.text
    assert response.json()["intent"] == "emergency"
    assert response.json()["is_emergency"] is True
    assert "108" in response.json()["answer_text"]


def _login(username="patient1", password="password123"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _document(owner_username="patient1", verified=True):
    db = SessionLocal()
    try:
        owner = db.query(User).filter(User.username == owner_username).first()
        assert owner and owner.patient_profile
        document = MedicalDocument(
            patient_id=owner.patient_profile.id,
            uploaded_by_user_id=owner.id,
            title=f"Voice test {uuid.uuid4().hex[:6]}",
            document_type="prescription",
            file_path="uploads/voice-test.png",
            file_name="voice-test.png",
        )
        db.add(document)
        db.flush()
        db.add(OCRResult(
            document_id=document.id,
            raw_text="Tab Paracetamol 500mg BD after food",
            corrected_text="Tab Paracetamol 500mg BD after food",
            is_verified=verified,
        ))
        db.commit()
        return document.id
    finally:
        db.close()


def _register_patient():
    username = f"voicepatient{uuid.uuid4().hex[:8]}"
    response = client.post("/api/auth/register", json={
        "username": username,
        "password": "testpass123",
        "full_name": "Voice Test Patient",
        "role": "patient",
    })
    assert response.status_code == 200, response.text
    return username, {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_voice_auth_validation_and_config():
    assert client.get("/api/voice/config").status_code == 401
    assert client.get("/api/voice/history").status_code == 401
    assert client.post("/api/voice/query", json={"transcript": "hello", "language": "en"}).status_code == 401
    headers = _login()
    blank = client.post("/api/voice/query", headers=headers, json={"transcript": "   ", "language": "en"})
    assert blank.status_code == 422
    too_long = client.post("/api/voice/query", headers=headers, json={"transcript": "x" * 501, "language": "en"})
    assert too_long.status_code == 422
    invalid_language = client.post("/api/voice/query", headers=headers, json={"transcript": "hello", "language": "xx"})
    assert invalid_language.status_code == 422
    config = client.get("/api/voice/config", headers=headers)
    assert config.status_code == 200
    locales = {item["code"]: item["locale"] for item in config.json()["supported_languages"]}
    assert locales == {
        "en": "en-IN", "hi": "hi-IN", "bn": "bn-IN", "gu": "gu-IN",
        "kn": "kn-IN", "ml": "ml-IN", "mr": "mr-IN", "or": "or-IN",
        "pa": "pa-IN", "ta": "ta-IN", "te": "te-IN", "ur": "ur-IN",
    }
    assert config.json()["suggested_questions"]
    assert client.get("/api/voice/config", headers=_login("worker1")).status_code == 200
    assert client.get("/api/voice/config", headers=_login("admin", "adminpassword123")).status_code == 200


@pytest.mark.parametrize("language,transcript", [
    ("en", "I have chest pain"),
    ("hi", "मुझे सीने में दर्द है"),
    ("te", "ఛాతి నొప్పి"),
    ("ta", "மார்பு வலி"),
    ("bn", "বুকে ব্যথা"),
])
def test_emergencies_are_detected_before_other_intents(language, transcript):
    result = client.post("/api/voice/query", headers=_login(), json={
        "transcript": f"{transcript}; what dose of medicine should I take?",
        "language": language,
    })
    assert result.status_code == 200, result.text
    assert result.json()["is_emergency"] is True
    assert result.json()["intent"] == "emergency"
    assert "108" in result.json()["answer_text"]


def test_reviewed_prescription_unverified_document_and_safe_stop_refusal():
    headers = _login()
    verified_id = _document(verified=True)
    reviewed = client.post("/api/voice/query", headers=headers, json={
        "transcript": "What dose is written on my prescription?", "language": "en", "document_id": verified_id,
    })
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["document_id"] == verified_id
    assert "Recorded details" in reviewed.json()["answer_text"]

    hindi = client.post("/api/voice/query", headers=headers, json={
        "transcript": "What dose is written on my prescription?", "language": "hi", "document_id": verified_id,
    })
    assert hindi.status_code == 200
    assert hindi.json()["answer_language"] == "hi"
    assert "स्वास्थ्य कार्यकर्ता" in hindi.json()["answer_text"]
    assert not re.search(r"[*_#`]", hindi.json()["answer_text"] + hindi.json()["spoken_text"])
    assert "पर्चे में दर्ज जानकारी" in hindi.json()["answer_text"]

    unverified_id = _document(verified=False)
    unverified = client.post("/api/voice/query", headers=headers, json={
        "transcript": "What dose is written on my prescription?", "language": "en", "document_id": unverified_id,
    })
    assert unverified.status_code == 200
    assert "review the text against the original document" in unverified.json()["answer_text"].lower()

    stop = client.post("/api/voice/query", headers=headers, json={
        "transcript": "Should I stop this medicine?", "language": "en", "document_id": verified_id,
    })
    assert stop.status_code == 200
    assert "cannot confirm" in stop.json()["answer_text"].lower()
    assert "advise stopping or changing" in stop.json()["answer_text"].lower()
    no_document_stop = client.post("/api/voice/query", headers=headers, json={
        "transcript": "Should I stop this medicine?", "language": "en",
    })
    assert "cannot confirm" in no_document_stop.json()["answer_text"].lower()
    hindi_stop = client.post("/api/voice/query", headers=headers, json={
        "transcript": "Should I stop this medicine?", "language": "hi", "document_id": verified_id,
    })
    assert "दवा बंद करने" in hindi_stop.json()["answer_text"]

    other_username, other_headers = _register_patient()
    other_document = _document(owner_username=other_username, verified=True)
    forbidden = client.post("/api/voice/query", headers=headers, json={
        "transcript": "What dose is written on my prescription?", "language": "en", "document_id": other_document,
    })
    assert forbidden.status_code == 403


def test_general_content_translation_fallback_and_spoken_text(monkeypatch):
    headers = _login()
    general = client.post("/api/voice/query", headers=headers, json={"transcript": "What can I do for a fever?", "language": "en"})
    assert general.status_code == 200, general.text
    assert "fever" in general.json()["answer_text"].lower()
    spoken = general.json()["spoken_text"]
    assert len(spoken) < 600
    assert not re.search(r"[*_#`]|[\U0001F000-\U0001FAFF\U00002600-\U000027BF]", spoken)
    assert spoken.rstrip().endswith("healthcare worker.")

    hindi_emergency = client.post("/api/voice/query", headers=headers, json={
        "transcript": "मुझे सीने में दर्द है", "language": "hi"
    })
    assert hindi_emergency.status_code == 200
    assert hindi_emergency.json()["is_emergency"] is True
    assert "स्वास्थ्य कार्यकर्ता" in hindi_emergency.json()["answer_text"]
    assert not re.search(r"[*_#`]", hindi_emergency.json()["answer_text"] + hindi_emergency.json()["spoken_text"])

    import app.routers.voice as voice_router

    def unavailable(*_args, **_kwargs):
        raise TranslationUnavailable("offline model missing")

    monkeypatch.setattr(voice_router, "translate_medical_text", unavailable)
    fallback = client.post("/api/voice/query", headers=headers, json={"transcript": "What can I do for a fever?", "language": "te"})
    assert fallback.status_code == 200, fallback.text
    assert fallback.json()["translated"] is False
    assert fallback.json()["answer_language"] == "en"
    assert "English" in fallback.json()["notice"]


def test_voice_history_is_private_and_clearable_and_ai_chat_unchanged():
    first_headers = _login()
    second_username, second_headers = _register_patient()
    client.delete("/api/voice/history", headers=first_headers)
    client.delete("/api/voice/history", headers=second_headers)
    first_query = client.post("/api/voice/query", headers=first_headers, json={"transcript": "hello", "language": "en"})
    second_query = client.post("/api/voice/query", headers=second_headers, json={"transcript": "hello", "language": "en"})
    assert first_query.status_code == second_query.status_code == 200
    first_history = client.get("/api/voice/history", headers=first_headers).json()["items"]
    second_history = client.get("/api/voice/history", headers=second_headers).json()["items"]
    assert all(item["transcript"] == "hello" for item in first_history)
    assert first_history and second_history and first_history[0]["id"] != second_history[0]["id"]
    cleared = client.delete("/api/voice/history", headers=first_headers)
    assert cleared.status_code == 200
    assert client.get("/api/voice/history", headers=first_headers).json()["items"] == []
    assert client.get("/api/voice/history", headers=second_headers).json()["items"]

    chat = client.post("/api/ai/chat", headers=first_headers, json={"question": "hi", "language": "en"})
    assert chat.status_code == 200 and "Hello" in chat.json()["response"]
