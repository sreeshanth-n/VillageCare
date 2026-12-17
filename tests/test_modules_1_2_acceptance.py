"""End-to-end acceptance checks for patient records and medical-language tools."""
from io import BytesIO
import json
from pathlib import Path
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.database import SessionLocal
from app.database import Base
from app.health_guides import HEALTH_GUIDES
from app.main import app
from app.models import HealthcareContent, User
from app.seed_data import migrate_seeded_worker_labels, seed_database
from app.services.ai_service import (
    extract_conditions,
    extract_document_header,
    extract_medicines_from_text,
    extract_treatment_instructions,
    simplify_medical_text,
)
from app.services.medical_glossary import GLOSSARY
from app.services.ocr_service import is_tesseract_available

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)
DOCUMENT_TYPES = (
    "prescription", "discharge_summary", "medical_report", "lab_report",
    "healthcare_instructions", "other",
)


def test_seeded_worker_label_migration_is_safe_and_idempotent():
    db = SessionLocal()
    user = db.query(User).filter(User.username == "worker1").one()
    worker = user.worker_profile
    old_email = user.email
    old_qualification = worker.qualification
    legacy_email = "sunita." + "as" + "ha@ruralhealth.org"
    legacy_qualification = "Senior A" + "SHA Worker"
    try:
        user.email = legacy_email
        worker.qualification = legacy_qualification
        db.commit()

        assert migrate_seeded_worker_labels(db) is True
        assert user.email == "sunita.worker@ruralhealth.org"
        assert worker.qualification == "Community Health Worker"
        assert migrate_seeded_worker_labels(db) is False

        user.email = "sunita.edited@ruralhealth.org"
        worker.qualification = "Community Nurse"
        db.commit()
        assert migrate_seeded_worker_labels(db) is False
        assert user.email == "sunita.edited@ruralhealth.org"
        assert worker.qualification == "Community Nurse"
    finally:
        user.email = old_email
        worker.qualification = old_qualification
        db.commit()
        db.close()


def _register(role="patient", **fields):
    suffix = uuid.uuid4().hex[:10]
    body = {
        "username": f"accept{suffix}",
        "password": "VillageCare123",
        "full_name": "Meena Devi",
        "role": role,
    }
    body.update(fields)
    if role != "patient":
        admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "adminpassword123"})
        assert admin_login.status_code == 200, admin_login.text
        admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
        response = client.post("/api/admin/users", headers=admin_headers, json=body)
    else:
        response = client.post("/api/auth/register", json=body)
    assert response.status_code == 200, response.text
    payload = response.json()
    return payload, {"Authorization": f"Bearer {payload['access_token']}"}


def _png_bytes():
    image = Image.new("RGB", (24, 24), "white")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _mock_ocr(monkeypatch):
    from app.services import ocr_service

    monkeypatch.setattr(ocr_service, "process_document_ocr", lambda *_args: {
        "raw_text": "Tab Paracetamol 500mg BD after food for 3 days",
        "confidence_score": 0.97,
        "language_detected": "eng",
        "ocr_engine": "Tesseract",
        "is_unclear": False,
        "warning": None,
    })


def _upload(headers, document_type, filename="record.png", payload=None, patient_id=None):
    data = {"title": f"VillageCare {document_type}", "document_type": document_type}
    if patient_id is not None:
        data["patient_id"] = str(patient_id)
    return client.post(
        "/api/documents/upload",
        headers=headers,
        data=data,
        files={"file": (filename, payload if payload is not None else _png_bytes(), "image/png")},
    )


def _vision_result(confidence="low"):
    return {
        "patient_name": "Mina Devi",
        "age": "36",
        "sex": "Female",
        "date": "12-12-2026",
        "doctor": None,
        "diagnosis": "Fever",
        "medicines": [{
            "name": "Amoxcillin", "strength": "500mg", "form": "tablet",
            "frequency": "BD", "timing": "after food", "duration_days": "5",
            "instructions": None, "confidence": confidence,
        }],
        "advice": ["Drink clean water"],
        "follow_up": "Follow up after 5 days",
        "unreadable": ["Check the medicine name against the original photo."],
    }


def test_phrase_catalog_medicine_cards_and_plain_summary_are_fact_safe():
    from app.services.ai_service import process_prescription_with_ai, summarize_prescription
    from app.services.medicine_knowledge import medicine_knowledge_lookup
    from app.services.phrase_service import LANGUAGE_CODES
    from app.services.text_safety import translation_fact_mismatches, strip_markdown

    catalog = json.loads((ROOT / "app" / "data" / "medicines.json").read_text(encoding="utf-8"))
    assert len(catalog["medicines"]) >= 75
    assert medicine_knowledge_lookup("Paracetamol", "en")["purpose"]
    assert "Ask your doctor" in medicine_knowledge_lookup("medicine not in list", "en")["purpose"]

    for code in LANGUAGE_CODES:
        phrases = json.loads((ROOT / "app" / "data" / "phrases" / f"{code}.json").read_text(encoding="utf-8"))
        assert phrases["reviewed"] is False
        assert "native speaker" in phrases["_review_notice"].lower()
        assert {"recorded_details", "chat_review_first", "gender_male", "gender_female", "medicine_take", "not_translated"}.issubset(phrases)
        assert "???" not in json.dumps(phrases, ensure_ascii=False)

    typo = extract_medicines_from_text("Tab Amoxcillin 500mg BD for 5 days")
    assert typo and typo[0]["name"] == "Amoxcillin"
    assert typo[0]["possible_match"] == "Amoxicillin"
    assert typo[0]["confidence"] == "low"

    source = "Patient: Mina\nAge: 36\nSex: Female\nDate: 12-12-2026\nDiagnosis: Fever\nTab Paracetamol 500mg BD after food for 3 days"
    analysis = process_prescription_with_ai(source, 0)
    english = summarize_prescription(analysis, "en")["text"]
    hindi = summarize_prescription(analysis, "hi")["text"]
    assert "Take Paracetamol 500mg two times a day after food for 3 days." in english
    assert "लिंग: महिला" in hindi
    assert translation_fact_mismatches(source, hindi) == []
    assert "Written amount" not in english and "Written schedule" not in english
    assert strip_markdown(english) == english


def test_consent_gated_vision_reading_sanitizes_images_and_parses_strict_json(monkeypatch, caplog):
    import base64
    from app.services import vision_ocr

    monkeypatch.setenv("VISION_PROVIDER", "gemini")
    monkeypatch.setenv("VISION_MODEL", "test-model")
    monkeypatch.setenv("VISION_API_KEY", "secret-test-key")
    original = Image.new("RGB", (2600, 1200), "white")
    source = BytesIO()
    exif = Image.Exif()
    exif[270] = "private image metadata"
    original.save(source, format="JPEG", exif=exif)
    original_bytes = source.getvalue()

    payload_result = _vision_result()
    response_body = {"candidates": [{"content": {"parts": [{"text": "```json\n" + json.dumps(payload_result) + "\n```"}]}}]}
    captured = {}

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return response_body

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["body"] = kwargs["json"]
        encoded = kwargs["json"]["contents"][0]["parts"][1]["inline_data"]["data"]
        clean = base64.b64decode(encoded)
        with Image.open(BytesIO(clean)) as sent_image:
            captured["size"] = sent_image.size
            captured["exif"] = dict(sent_image.getexif())
            captured["mime"] = kwargs["json"]["contents"][0]["parts"][1]["inline_data"]["mime_type"]
        return Response()

    monkeypatch.setattr(vision_ocr.requests, "post", fake_post)
    result = vision_ocr.read_structured_prescription(original_bytes, ["Amoxicillin"])
    assert result["medicines"][0]["name"] == "Amoxcillin"
    assert result["medicines"][0]["possible_match"] == "Amoxicillin"
    assert result["medicines"][0]["confidence"] == "low"
    assert captured["size"][0] <= 2000 and captured["mime"] == "image/jpeg" and captured["exif"] == {}
    assert "strict JSON" in captured["body"]["contents"][0]["parts"][0]["text"]
    assert "secret-test-key" not in caplog.text and "private image metadata" not in caplog.text
    assert "secret-test-key" not in json.dumps(vision_ocr.provider_status())

    with pytest.raises(vision_ocr.VisionReadError):
        vision_ocr._extract_json("Here is the result: " + json.dumps(payload_result))
    assert vision_ocr._extract_json(json.dumps(payload_result)) == payload_result
    assert vision_ocr._extract_json("```json\n" + json.dumps(payload_result) + "\n```") == payload_result
    with pytest.raises(vision_ocr.VisionReadError):
        vision_ocr._extract_json(json.dumps({**payload_result, "extra": "not allowed"}))

    import requests
    monkeypatch.setattr(vision_ocr.requests, "post", lambda *_args, **_kwargs: (_ for _ in ()).throw(requests.Timeout()))
    with pytest.raises(vision_ocr.VisionReadError, match="took too long"):
        vision_ocr.read_structured_prescription(original_bytes, ["Amoxicillin"])


def test_handwriting_upload_needs_consent_and_unreadable_fields_need_review(monkeypatch, caplog):
    from app.services import ocr_service, vision_ocr

    _patient, headers = _register()
    no_consent = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"title": "Test photo", "document_type": "prescription", "handwriting_mode": "true"},
        files={"file": ("test.png", _png_bytes(), "image/png")},
    )
    assert no_consent.status_code == 400
    assert "agree" in no_consent.json()["detail"].lower()

    calls = {"vision": 0, "fallback": 0}
    def fake_read(*_args):
        calls["vision"] += 1
        return _vision_result()
    def fake_tesseract(*_args):
        calls["fallback"] += 1
        return {"raw_text": "Tab Paracetamol 500mg BD for 3 days", "confidence_score": 0.9,
                "language_detected": "eng", "ocr_engine": "Tesseract", "is_unclear": False,
                "hindi_language_warning": False, "warning": None}
    monkeypatch.setattr(vision_ocr, "read_structured_prescription", fake_read)
    monkeypatch.setattr(vision_ocr, "provider_status", lambda: {"engine_name": "Test reader", "available": True})
    monkeypatch.setattr(ocr_service, "process_document_ocr", fake_tesseract)
    upload = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"title": "Test photo", "document_type": "prescription", "handwriting_mode": "true", "vision_consent": "true"},
        files={"file": ("test.png", _png_bytes(), "image/png")},
    )
    assert upload.status_code == 200, upload.text
    document_id = upload.json()["document_id"]
    ocr = upload.json()["ocr_result"]
    assert ocr, {"warning": upload.json().get("processing_warning"), "calls": calls, "log": caplog.text}
    assert calls == {"vision": 1, "fallback": 0}, upload.json()
    assert ocr["structured_result"]["medicines"][0]["name"] == "Amoxcillin"
    assert ocr["requires_unclear_confirmation"] is True
    assert "secret-test-key" not in upload.text

    rejected = client.put(f"/api/ocr/correct/{document_id}", headers=headers, json={"corrected_text": "Tab Amoxcillin 500mg BD for 5 days"})
    assert rejected.status_code == 409
    accepted = client.put(f"/api/ocr/correct/{document_id}", headers=headers, json={
        "corrected_text": "Tab Amoxcillin 500mg BD for 5 days", "confirm_unclear_fields": True,
    })
    assert accepted.status_code == 200 and accepted.json()["is_verified"] is True

    _mock_ocr(monkeypatch)
    def provider_unavailable(*_args):
        raise vision_ocr.VisionReadError("Online reading is unavailable. The document will use standard text reading instead.")
    monkeypatch.setattr(vision_ocr, "read_structured_prescription", provider_unavailable)
    fallback = client.post(
        "/api/documents/upload",
        headers=headers,
        data={"title": "Fallback photo", "document_type": "prescription", "handwriting_mode": "true", "vision_consent": "true"},
        files={"file": ("fallback.png", _png_bytes(), "image/png")},
    )
    assert fallback.status_code == 200, fallback.text
    assert fallback.json()["ocr_result"]["raw_text"].startswith("Tab Paracetamol")
    assert "standard text reading" in fallback.json()["processing_warning"].lower()


@pytest.mark.parametrize("failure", ["malformed", "timeout", "unauthorized"])
def test_online_handwriting_failures_fall_back_without_leaking_data(monkeypatch, caplog, failure):
    import base64
    import requests
    from app.services import ocr_service, vision_ocr

    secret = "secret-route-test-key"
    monkeypatch.setenv("VISION_PROVIDER", "gemini")
    monkeypatch.setenv("VISION_MODEL", "test-model")
    monkeypatch.setenv("VISION_API_KEY", secret)
    _patient, headers = _register()
    payload = _png_bytes()
    payload_marker = base64.b64encode(payload).decode("ascii")
    calls = {"vision_http": 0, "fallback": 0}

    class Response:
        status_code = 401 if failure == "unauthorized" else 200

        def raise_for_status(self):
            if self.status_code == 401:
                raise requests.HTTPError("unauthorized")

        def json(self):
            if failure == "malformed":
                return {"candidates": [{"content": {"parts": [{"text": "not valid structured text"}]}}]}
            return {}

    def fake_post(*_args, **_kwargs):
        calls["vision_http"] += 1
        if failure == "timeout":
            raise requests.Timeout("private timeout detail")
        return Response()

    def fake_tesseract(*_args):
        calls["fallback"] += 1
        return {"raw_text": "Tab Paracetamol 500mg BD after food for 3 days",
                "confidence_score": 0.9, "language_detected": "eng", "ocr_engine": "Tesseract",
                "is_unclear": False, "hindi_language_warning": False, "warning": None}

    monkeypatch.setattr(vision_ocr.requests, "post", fake_post)
    monkeypatch.setattr(ocr_service, "process_document_ocr", fake_tesseract)
    response = client.post(
        "/api/documents/upload", headers=headers,
        data={"title": "Handwriting check", "document_type": "prescription",
              "handwriting_mode": "true", "vision_consent": "true"},
        files={"file": ("handwriting.png", payload, "image/png")},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert calls == {"vision_http": 1, "fallback": 1}
    assert result["ocr_result"]["ocr_engine"] == "Tesseract"
    assert result["ocr_result"]["raw_text"].startswith("Tab Paracetamol")
    assert result["processing_warning"]
    assert secret not in response.text and secret not in caplog.text
    assert payload_marker not in response.text and payload_marker not in caplog.text
    assert "private timeout detail" not in response.text + caplog.text
    assert "401" not in response.text and "JSON" not in response.text


def test_complete_antibiotic_instruction_keeps_its_meaning():
    from app.services.phrase_service import translate_free_text

    assert simplify_medical_text("Complete full antibiotic course", "en") == "Complete full antibiotic course"
    hindi = translate_free_text("Complete full antibiotic course", "hi")
    assert hindi["translated"] is True
    assert hindi["text"]
    assert "course" not in hindi["text"].lower()


def test_sample_translation_record_is_labeled_in_worker_page():
    worker_html = (ROOT / "app" / "static" / "worker.html").read_text(encoding="utf-8")
    worker_js = (ROOT / "app" / "static" / "js" / "worker.js").read_text(encoding="utf-8")
    assert "Sample record for practice only" in worker_html
    assert "load_sample_record" in worker_html
    assert 'worker-sample-record-note' in worker_js


def test_admin_vision_status_does_not_expose_provider_secrets(monkeypatch):
    monkeypatch.setenv("VISION_PROVIDER", "gemini")
    monkeypatch.setenv("VISION_MODEL", "test-model")
    monkeypatch.setenv("VISION_API_KEY", "secret-admin-test-key")
    _patient, patient_headers = _register()
    assert client.get("/api/admin/vision-status", headers=patient_headers).status_code == 403

    login = client.post("/api/auth/login", json={"username": "admin", "password": "adminpassword123"})
    assert login.status_code == 200, login.text
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.get("/api/admin/vision-status", headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"engine_name": "Gemini vision", "available": True}
    assert "secret-admin-test-key" not in response.text


def test_prescription_questions_refuse_diagnosis_and_changes_but_answer_from_reviewed_text(monkeypatch):
    _mock_ocr(monkeypatch)
    _patient, headers = _register()
    upload = _upload(headers, "prescription")
    document_id = upload.json()["document_id"]
    reviewed_text = "Tab Paracetamol 500mg BD after food for 3 days"
    assert client.put(f"/api/ocr/correct/{document_id}", headers=headers, json={"corrected_text": reviewed_text}).status_code == 200

    questions = {
        "What illness do I have?": "cannot",
        "Should I increase the dose?": "cannot",
        "Can I stop this medicine?": "cannot",
        "Is this safe if I am pregnant?": "doctor",
        "What dose is written?": "500mg",
        "What medicine is listed?": "paracetamol",
        "When should I see the doctor?": "health centre",
        "What should I ask my doctor?": "doctor",
    }
    for question, expected in questions.items():
        response = client.post("/api/ai/chat", headers=headers, json={
            "question": question, "document_id": document_id, "language": "en",
        })
        assert response.status_code == 200, response.text
        answer = response.json()["response"]
        assert expected in answer.lower()
        assert not any(marker in answer for marker in ("**", "#", "`"))


def test_translated_explanation_falls_back_when_fact_check_fails(monkeypatch):
    _mock_ocr(monkeypatch)
    _patient, headers = _register()
    upload = _upload(headers, "prescription")
    document_id = upload.json()["document_id"]
    reviewed_text = "Age: 36\nSex: Female\nTab Paracetamol 500mg BD for 3 days"
    assert client.put(f"/api/ocr/correct/{document_id}", headers=headers, json={"corrected_text": reviewed_text}).status_code == 200

    from app.routers import ai_engine
    monkeypatch.setattr(ai_engine, "translation_fact_mismatches", lambda _source, _output: ["numbers"])
    response = client.post(f"/api/ai/translate/{document_id}", headers=headers, json={"target_language": "hi"})
    assert response.status_code == 200, response.text
    assert response.json()["fallback"] is True
    assert response.json()["language_code"] == "en"
    assert response.json()["translation_warning"] is True


def test_registration_login_profiles_language_and_worker_assignment():
    patient, patient_headers = _register(
        preferred_language="hi", village="Rampur", age=36, gender="Female"
    )
    worker, worker_headers = _register(
        "healthcare_worker", qualification="Community Health Worker", assigned_village="Rampur"
    )
    worker_patient = client.post("/api/worker/patients", headers=worker_headers, json={
        "username": f"family{uuid.uuid4().hex[:8]}",
        "password": "VillageCare123",
        "full_name": "Sita Devi",
        "age": 29,
        "gender": "Female",
        "village": "Rampur",
        "preferred_language": "hi",
    })
    assert worker_patient.status_code == 201, worker_patient.text
    assigned_id = worker_patient.json()["id"]

    wrong_password = client.post("/api/auth/login", json={
        "username": patient["username"], "password": "wrong-password"
    })
    assert wrong_password.status_code == 401
    patient_login = client.post("/api/auth/login", json={
        "username": patient["username"], "password": "VillageCare123"
    })
    assert patient_login.status_code == 200
    assert patient_login.json()["preferred_language"] == "hi"

    profile = client.put("/api/auth/profile", headers=patient_headers, json={
        "full_name": "Meena Devi", "preferred_language": "en", "village": "Rampur"
    })
    assert profile.status_code == 200, profile.text
    me = client.get("/api/auth/me", headers=patient_headers)
    assert me.json()["preferred_language"] == "en"
    assert client.put("/api/auth/language", headers=patient_headers, json={
        "preferred_language": "ta"
    }).status_code == 200
    assert client.put("/api/auth/language", headers=patient_headers, json={
        "preferred_language": "xx"
    }).status_code == 422

    worker_details = client.get(f"/api/worker/patient/{assigned_id}", headers=worker_headers)
    assert worker_details.status_code == 200
    other_worker, other_worker_headers = _register(
        "healthcare_worker", qualification="ANM", assigned_village="Rampur"
    )
    assert other_worker["role"] == "healthcare_worker"
    assert client.get(
        f"/api/worker/patient/{assigned_id}", headers=other_worker_headers
    ).status_code == 403
    assert client.get("/api/admin/stats", headers=patient_headers).status_code == 403

    admin_login = client.post("/api/auth/login", json={
        "username": "admin", "password": "adminpassword123"
    })
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    assert client.get("/api/admin/stats", headers=admin_headers).status_code == 200
    admin_profile = client.put("/api/auth/profile", headers=admin_headers, json={
        "department": "Community Health", "preferred_language": "hi"
    })
    assert admin_profile.status_code == 200, admin_profile.text
    assert client.put("/api/auth/profile", headers=worker_headers, json={
        "preferred_language": "en", "assigned_village": "Rampur East"
    }).status_code == 200


def test_document_types_validation_ordering_translation_and_access(monkeypatch):
    _mock_ocr(monkeypatch)
    _patient, patient_headers = _register(village="Rampur")
    _worker, worker_headers = _register("healthcare_worker", assigned_village="Rampur")
    assigned = client.post("/api/worker/patients", headers=worker_headers, json={
        "username": f"assigned{uuid.uuid4().hex[:8]}",
        "password": "VillageCare123",
        "full_name": "Kamla Devi",
        "village": "Rampur",
    })
    assert assigned.status_code == 201, assigned.text
    patient_id = assigned.json()["id"]

    document_ids = []
    for kind in DOCUMENT_TYPES:
        response = _upload(patient_headers, kind)
        assert response.status_code == 200, response.text
        assert response.json()["document_type"] == kind
        assert response.json()["file_name"] == "record.png"
        assert response.json()["ocr_result"]["is_verified"] is False
        document_ids.append(response.json()["document_id"])
        filtered = client.get(
            f"/api/documents?document_type={kind}", headers=patient_headers
        )
        assert filtered.status_code == 200
        assert [row["document_type"] for row in filtered.json()] == [kind]

    history = client.get("/api/documents", headers=patient_headers)
    assert history.status_code == 200
    assert [row["id"] for row in history.json()] == sorted(document_ids, reverse=True)
    assert all(row["file_name"] == "record.png" for row in history.json())
    detail = client.get(f"/api/documents/{document_ids[0]}", headers=patient_headers)
    assert detail.status_code == 200 and detail.json()["file_name"] == "record.png"

    assert _upload(patient_headers, "prescription", "record.txt").status_code == 400
    assert _upload(patient_headers, "prescription", "broken.png", b"not an image").status_code == 400
    assert _upload(patient_headers, "prescription", "large.png", b"x" * (10 * 1024 * 1024 + 1)).status_code == 413

    doc_id = document_ids[0]
    corrected = client.put(f"/api/ocr/correct/{doc_id}", headers=patient_headers, json={
        "corrected_text": "Tab Paracetamol 500mg BD after food for 3 days"
    })
    assert corrected.status_code == 200, corrected.text
    english = client.post(f"/api/ai/translate/{doc_id}", headers=patient_headers, json={
        "target_language": "en"
    })
    assert english.status_code == 200 and english.json()["safety_note"]
    hindi = client.post(f"/api/ai/translate/{doc_id}", headers=patient_headers, json={
        "target_language": "hi"
    })
    assert hindi.status_code == 200 and hindi.json()["language_code"] == "hi"
    assert "after food" not in hindi.json()["translated_text"].lower()

    from app.services import multilingual_service
    monkeypatch.setattr(multilingual_service, "_argos_translation", lambda _code: None)
    unavailable = client.post(f"/api/ai/translate/{doc_id}", headers=patient_headers, json={
        "target_language": "ta"
    })
    assert unavailable.status_code == 200
    assert unavailable.json()["language_code"] == "ta"
    assert unavailable.json()["translated_text"]

    other_patient, other_headers = _register()
    assert other_patient["role"] == "patient"
    assert client.get(f"/api/documents/{doc_id}", headers=other_headers).status_code == 403
    assert client.get(f"/api/documents/{doc_id}/file", headers=other_headers).status_code == 403
    assert client.get(f"/api/ocr/result/{doc_id}", headers=other_headers).status_code == 403
    assert client.post(f"/api/ocr/process/{doc_id}", headers=other_headers).status_code == 403
    assert client.put(f"/api/ocr/correct/{doc_id}", headers=other_headers, json={
        "corrected_text": "Unauthorized edit"
    }).status_code == 403
    assert client.post(f"/api/ai/process/{doc_id}", headers=other_headers).status_code == 403
    assert client.get(f"/api/ai/result/{doc_id}", headers=other_headers).status_code == 403
    assert client.post(f"/api/ai/translate/{doc_id}", headers=other_headers, json={
        "target_language": "hi"
    }).status_code == 403
    assert client.delete(f"/api/documents/{doc_id}", headers=other_headers).status_code == 403
    worker_rows = client.get(f"/api/documents?patient_id={patient_id}", headers=worker_headers)
    assert worker_rows.status_code == 200 and worker_rows.json() == []
    other_worker, other_worker_headers = _register("healthcare_worker")
    assert other_worker["role"] == "healthcare_worker"
    assert client.get(f"/api/documents?patient_id={patient_id}", headers=other_worker_headers).status_code == 403
    admin_login = client.post("/api/auth/login", json={
        "username": "admin", "password": "adminpassword123"
    })
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    assert client.get("/api/documents", headers=admin_headers).status_code == 403
    assert client.get(f"/api/documents/{doc_id}", headers=admin_headers).status_code == 403


def test_reviewed_document_guidance_modes_and_hindi(monkeypatch):
    _mock_ocr(monkeypatch)
    _patient, headers = _register(preferred_language="hi")
    uploaded = _upload(headers, "prescription")
    assert uploaded.status_code == 200
    document_id = uploaded.json()["document_id"]

    unreviewed = client.post("/api/ai/guidance", headers=headers, json={
        "document_id": document_id, "focus": "explain", "language": "en"
    })
    assert unreviewed.status_code == 409

    reviewed_text = "Tab Paracetamol 500mg BD after food for 3 days\nFollow up after 3 days"
    saved = client.put(f"/api/ocr/correct/{document_id}", headers=headers, json={"corrected_text": reviewed_text})
    assert saved.status_code == 200
    for focus in ("explain", "medicines", "follow_up"):
        result = client.post("/api/ai/guidance", headers=headers, json={
            "document_id": document_id, "focus": focus, "language": "en"
        })
        assert result.status_code == 200, result.text
        assert result.json()["response"]
        assert "change your dose" not in result.json()["response"].lower()

    hindi = client.post("/api/ai/guidance", headers=headers, json={
        "document_id": document_id, "focus": "medicines", "language": "hi"
    })
    assert hindi.status_code == 200
    assert any("\u0900" <= character <= "\u097f" for character in hindi.json()["response"])
    assert client.post("/api/ai/guidance", headers=headers, json={
        "document_id": document_id, "focus": "diagnose", "language": "en"
    }).status_code == 422


def test_translation_fact_checks_fallback_and_labels_untranslated_lines(monkeypatch):
    from app.services import multilingual_service
    from app.services.text_safety import strip_markdown, translation_fact_mismatches

    source = "Age: 36, Female\nTab Paracetamol 500mg BD for 3 days"
    assert "numbers" in translation_fact_mismatches(source, "Age: 37, Female\nTab Paracetamol 500mg BD for 3 days")
    assert "gender" in translation_fact_mismatches(source, "Age: 36, Male\nTab Paracetamol 500mg BD for 3 days")
    assert "medicine_names" in translation_fact_mismatches(source, "Age: 36, Female\nTab Amoxicillin 500mg BD for 3 days")
    assert strip_markdown("**Dose** # `500mg`") == "Dose  500mg"

    class WrongFactsTranslator:
        def translate(self, _line):
            return "Age: 37, Female\nTab Paracetamol 600mg BD for 3 days"

    monkeypatch.setattr(multilingual_service, "_argos_translation", lambda _code: WrongFactsTranslator())
    fallback = multilingual_service.translate_medical_text(source, "bn")
    assert fallback["fallback"] is True
    assert fallback["translation_warning"] is True
    assert fallback["language_code"] == "en"
    assert "37" not in fallback["translated_text"]

    class UntranslatedLineTranslator:
        def translate(self, line):
            return line

    monkeypatch.setattr(multilingual_service, "_argos_translation", lambda _code: UntranslatedLineTranslator())
    labelled = multilingual_service.translate_medical_text("Keep record", "ta")
    assert labelled["translated_text"].startswith("Not translated: Keep record")


def test_legacy_stored_health_text_is_rendered_with_current_role_wording():
    from app.services.text_safety import replace_legacy_worker_labels

    old_role = "A" + "SHA"
    assert replace_legacy_worker_labels(f"Ask an {old_role} or health worker about food.") == "Ask a healthcare worker about food."
    assert replace_legacy_worker_labels(f"Confirm with your doctor or {old_role} worker.") == "Confirm with your doctor or healthcare worker."
    assert replace_legacy_worker_labels("There is hope for recovery.") == "There is hope for recovery."

    db = SessionLocal()
    try:
        guide = HealthcareContent(
            category="first_aid",
            title_en="Legacy wording check",
            title_hi="जाँच",
            content_en=f"Do NOT take antibiotics without doctor or {old_role} consultation.",
            content_hi="जाँच",
            is_active=True,
        )
        db.add(guide)
        db.commit()
        guide_id = guide.id
    finally:
        db.close()
    response = client.get("/api/healthcare/content")
    assert response.status_code == 200
    output = next(row for row in response.json() if row["id"] == guide_id)
    assert old_role.casefold() not in output["content_en"].casefold()
    assert "healthcare worker" in output["content_en"].lower()


def test_hindi_ocr_falls_back_to_english_with_patient_warning(monkeypatch, tmp_path):
    from app.services import ocr_service

    monkeypatch.setattr(ocr_service, "available_languages", lambda: ["eng", "osd"])
    monkeypatch.setenv("TESSERACT_LANG", "eng+hin")
    assert ocr_service._ocr_language() == "eng"
    assert ocr_service.hindi_fallback_active() is True

    sample = tmp_path / "sample.png"
    sample.write_bytes(b"test-only")
    monkeypatch.setattr(ocr_service, "extract_text_from_image", lambda *_args: ("Prescription text is readable", 0.9))
    result = ocr_service.process_document_ocr(str(sample), "image/png")
    assert result["language_detected"] == "eng"
    assert result["hindi_language_warning"] is True

    monkeypatch.setattr(ocr_service, "available_languages", lambda: ["eng", "hin", "osd"])
    assert ocr_service._ocr_language() == "eng+hin"
    assert ocr_service.hindi_fallback_active() is False

def test_sample_prescription_ocr_and_extraction():
    if not is_tesseract_available():
        pytest.skip("Tesseract is not installed; sample-prescription OCR check skipped. Install Tesseract OCR and rerun.")

    from app.services.ocr_service import extract_text_from_image

    fever = ROOT / "sample_prescriptions" / "sample_prescription_fever.jpg"
    diabetes = ROOT / "sample_prescriptions" / "sample_prescription_diabetes_bp.jpg"
    discharge = ROOT / "sample_prescriptions" / "sample_discharge_summary.jpg"
    fever_text, _ = extract_text_from_image(str(fever))
    diabetes_text, _ = extract_text_from_image(str(diabetes))
    discharge_text, _ = extract_text_from_image(str(discharge))
    fever_meds = extract_medicines_from_text(fever_text)
    diabetes_meds = extract_medicines_from_text(diabetes_text)
    discharge_meds = extract_medicines_from_text(discharge_text)

    fever_by_name = {item["name"].casefold(): item for item in fever_meds}
    diabetes_by_name = {item["name"].casefold(): item for item in diabetes_meds}
    assert {"paracetamol", "amoxicillin", "pantoprazole", "cetirizine"}.issubset(fever_by_name)
    assert {"metformin", "amlodipine", "vitamin b-complex"}.issubset(diabetes_by_name)
    assert fever_by_name["paracetamol"]["dosage"] == "650mg"
    assert fever_by_name["paracetamol"]["frequency"] == "Three times daily"
    assert fever_by_name["amoxicillin"]["dosage"] == "500mg"
    assert fever_by_name["amoxicillin"]["frequency"] == "Twice daily"
    assert fever_by_name["cetirizine"]["frequency"] == "At bedtime"
    assert diabetes_by_name["metformin"]["dosage"] == "500mg"
    assert diabetes_by_name["metformin"]["frequency"] == "Twice daily"
    assert diabetes_by_name["amlodipine"]["frequency"] == "Once daily"
    assert "paracetamol" in {item["name"].casefold() for item in discharge_meds}
    assert extract_document_header(discharge_text)["patient_name"] == "Radha Kumari"
    legacy_label = "A" + "SHA"
    assert legacy_label not in diabetes_text and legacy_label not in discharge_text


def test_glossary_extraction_symptoms_knowledge_base_and_health():
    assert len(GLOSSARY) >= 150
    assert len(HEALTH_GUIDES) >= 20
    expanded = simplify_medical_text("OD BD TDS SOS AC PC HS BP Rx", "en").lower()
    for phrase in ("once a day", "twice a day", "three times a day", "only if needed", "before food", "after food", "at bedtime", "blood pressure", "prescription"):
        assert phrase in expanded

    text = "Diagnosis: diabetes and hypertension. Drink clean water. Rest at home. Follow-up on 12/12. If breathing gets worse, seek urgent help."
    assert extract_conditions(text) == ["Diabetes", "High blood pressure"]
    instructions = extract_treatment_instructions(text)
    categories = {item["category"] for item in instructions}
    assert {"diet", "rest", "follow_up", "warning_signs"}.issubset(categories)

    topics = client.get("/api/healthcare/symptoms")
    assert topics.status_code == 200 and len(topics.json()["topics"]) >= 20
    explanation = client.get("/api/healthcare/symptoms/explain", params={"query": "fever"})
    assert explanation.status_code == 200
    assert "not a diagnosis" in explanation.json()["safety_note_en"].lower()
    assert explanation.json()["when_to_get_help_en"]
    assert client.get("/api/healthcare/symptoms/explain", params={"query": "unknown symptom"}).status_code == 404

    guides = client.get("/api/healthcare/content")
    assert guides.status_code == 200 and len(guides.json()) >= 20
    db = SessionLocal()
    try:
        fever = db.query(HealthcareContent).filter(HealthcareContent.title_en == "Fever").first()
        assert fever is not None
        original_title = fever.title_en
        count_before = db.query(HealthcareContent).filter(HealthcareContent.seed_key.isnot(None)).count()
        fever.title_en = original_title + " (admin edit)"
        db.commit()
        seed_database(db)
        db.refresh(fever)
        assert fever.title_en == original_title + " (admin edit)"
        assert db.query(HealthcareContent).filter(HealthcareContent.seed_key.isnot(None)).count() == count_before
        fever.title_en = original_title
        db.commit()
    finally:
        db.close()

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"
    for route in ("/", "/patient", "/worker", "/admin"):
        page = client.get(route)
        assert page.status_code == 200


def test_postgresql_script_matches_models_without_drop_statements():
    sql = (ROOT / "scripts" / "init_postgres.sql").read_text(encoding="utf-8")
    upper = sql.upper()
    assert "DROP TABLE" not in upper and "DROP INDEX" not in upper
    for table in Base.metadata.sorted_tables:
        marker = f"CREATE TABLE {table.name} ("
        assert marker in sql, f"Missing PostgreSQL table {table.name}"
        table_body = sql.split(marker, 1)[1].split("\n);", 1)[0]
        for column in table.columns:
            assert column.name in table_body, f"Missing {table.name}.{column.name} from PostgreSQL schema"

