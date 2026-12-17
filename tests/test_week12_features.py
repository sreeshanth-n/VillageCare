"""Week 1-2 acceptance checks: users, profiles, language, records, and document history."""
from pathlib import Path
import uuid
import sys
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)
ROOT = ROOT_DIR


def test_week12_patient_worker_and_document_management():
    from app.services.ocr_service import is_tesseract_available
    if not is_tesseract_available():
        pytest.skip("Tesseract is not installed; OCR-dependent week 12 flow skipped. Install Tesseract OCR and rerun.")
    suffix = uuid.uuid4().hex[:8]
    patient_username = f"w12patient{suffix}"
    worker_username = f"w12worker{suffix}"
    other_username = f"w12other{suffix}"

    # Patient registration also creates the patient information record.
    registered = client.post("/api/auth/register", json={
        "username": patient_username,
        "password": "testpass123",
        "full_name": "Week 12 Patient",
        "role": "patient",
        "age": 42,
        "gender": "Female",
        "village": "Test Village",
        "phone": "9000000012",
        "preferred_language": "hi",
        "emergency_contact": "9000000099"
    })
    assert registered.status_code == 200, registered.text
    patient_data = registered.json()
    assert patient_data["role"] == "patient" and patient_data["profile_id"]
    patient_headers = {"Authorization": f"Bearer {patient_data['access_token']}"}

    # Patient Q&A handles a greeting without submitting/reloading the dashboard.
    greeting = client.post("/api/ai/chat", headers=patient_headers, json={"question": "hi", "language": "en"})
    assert greeting.status_code == 200, greeting.text
    assert "Hello" in greeting.json()["response"]

    # The translation selector exposes Indian languages and their installed state.
    languages = client.get("/api/ai/languages", headers=patient_headers)
    assert languages.status_code == 200, languages.text
    language_codes = {item["code"] for item in languages.json()["languages"]}
    assert {"en", "hi", "bn", "ta", "te", "mr", "or"}.issubset(language_codes)

    me = client.get("/api/auth/me", headers=patient_headers)
    assert me.status_code == 200
    assert me.json()["patient_code"]
    assert me.json()["preferred_language"] == "hi"

    # Profile update and language preference persistence.
    profile_update = client.put("/api/patient/profile", headers=patient_headers, json={
        "full_name": "Updated Week 12 Patient",
        "age": 43,
        "village": "Updated Village",
        "phone": "9000000013",
        "emergency_contact": "9000000098"
    })
    assert profile_update.status_code == 200, profile_update.text
    language_update = client.put("/api/auth/language", headers=patient_headers, json={"preferred_language": "en"})
    assert language_update.status_code == 200
    updated_profile = client.get("/api/patient/profile", headers=patient_headers)
    assert updated_profile.status_code == 200
    assert updated_profile.json()["full_name"] == "Updated Week 12 Patient"
    assert updated_profile.json()["preferred_language"] == "en"

    # Public healthcare worker signup is rejected; administrator provisions worker accounts.
    public_worker_denied = client.post("/api/auth/register", json={
        "username": f"pub{worker_username}",
        "password": "testpass123",
        "full_name": "Public Worker Denied",
        "role": "healthcare_worker",
    })
    assert public_worker_denied.status_code == 403

    admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "adminpassword123"})
    assert admin_login.status_code == 200, admin_login.text
    admin_headers_reg = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    worker_reg = client.post("/api/admin/users", headers=admin_headers_reg, json={
        "username": worker_username,
        "password": "testpass123",
        "full_name": "Week 12 Health Worker",
        "role": "healthcare_worker",
        "qualification": "ANM",
        "phc_center": "Test PHC",
        "assigned_village": "Updated Village",
        "phone": "9000000014"
    })
    assert worker_reg.status_code == 200, worker_reg.text
    assert worker_reg.json()["role"] == "healthcare_worker"
    worker_headers = {"Authorization": f"Bearer {worker_reg.json()['access_token']}"}
    worker_me = client.get("/api/auth/me", headers=worker_headers)
    assert worker_me.status_code == 200
    assert worker_me.json()["worker_code"]

    # Patient uploads a real image. It is stored in the repository and OCR is run.
    sample = ROOT / "sample_prescriptions" / "sample_prescription_fever.jpg"
    assert sample.exists()
    with sample.open("rb") as image_file:
        upload = client.post(
            "/api/documents/upload",
            headers=patient_headers,
            data={"title": "Week 1-2 Record", "document_type": "prescription"},
            files={"file": ("week12-prescription.jpg", image_file, "image/jpeg")}
        )
    assert upload.status_code == 200, upload.text
    uploaded = upload.json()
    assert uploaded["document_id"] and uploaded["status"] in {"processed", "ocr_completed"}
    assert uploaded["ocr_result"] and len(uploaded["ocr_result"]["raw_text"]) > 10
    assert uploaded["ocr_result"]["is_verified"] is False

    # Patient can retrieve history/details and the protected original file.
    history = client.get("/api/documents", headers=patient_headers)
    assert history.status_code == 200
    assert any(record["id"] == uploaded["document_id"] for record in history.json())
    details = client.get(f"/api/documents/{uploaded['document_id']}", headers=patient_headers)
    assert details.status_code == 200
    file_response = client.get(f"/api/documents/{uploaded['document_id']}/file", headers=patient_headers)
    assert file_response.status_code == 200
    # Uploaded patient files must not also be exposed by a public static URL.
    assert client.get(f"/uploads/{uploaded['file_name']}").status_code == 404

    # Unreviewed OCR must not be used for patient-facing AI instructions.
    assert client.post(f"/api/ai/process/{uploaded['document_id']}", headers=patient_headers).status_code == 409

    # OCR transcript can be reviewed and updated by its owner.
    corrected = client.put(
        f"/api/ocr/correct/{uploaded['document_id']}",
        headers=patient_headers,
        json={"corrected_text": "Doctor note:\nTab Paracetamol 500mg BD for 3 days"}
    )
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["is_verified"] is True
    result = client.get(f"/api/ocr/result/{uploaded['document_id']}", headers=patient_headers)
    assert result.status_code == 200
    assert result.json()["corrected_text"].startswith("Doctor note")

    # Translation is available only after the OCR transcript is reviewed.
    english_translation = client.post(
        f"/api/ai/translate/{uploaded['document_id']}",
        headers=patient_headers, json={"target_language": "en"}
    )
    assert english_translation.status_code == 200, english_translation.text
    english_text = english_translation.json()["translated_text"]
    assert "Take Paracetamol 500mg two times a day" in english_text
    assert "Written advice: Tab Paracetamol" not in english_text

    hindi_translation = client.post(
        f"/api/ai/translate/{uploaded['document_id']}",
        headers=patient_headers, json={"target_language": "hi"}
    )
    assert hindi_translation.status_code == 200, hindi_translation.text
    assert hindi_translation.json()["translated_text"]

    # A different patient cannot read this patient's record or OCR result.
    other_reg = client.post("/api/auth/register", json={
        "username": other_username,
        "password": "testpass123",
        "full_name": "Other Week 12 Patient",
        "role": "patient"
    })
    assert other_reg.status_code == 200
    other_headers = {"Authorization": f"Bearer {other_reg.json()['access_token']}"}
    assert client.get(f"/api/documents/{uploaded['document_id']}", headers=other_headers).status_code == 403
    assert client.get(f"/api/ocr/result/{uploaded['document_id']}", headers=other_headers).status_code == 403
    assert client.post(f"/api/ai/process/{uploaded['document_id']}", headers=other_headers).status_code == 403

    # Workers cannot upload to an unassigned patient's record.
    with sample.open("rb") as image_file:
        unassigned_upload = client.post(
            "/api/documents/upload",
            headers=worker_headers,
            data={"patient_id": patient_data["profile_id"], "title": "Unassigned Report", "document_type": "medical_report"},
            files={"file": ("unassigned-upload.jpg", image_file, "image/jpeg")}
        )
    assert unassigned_upload.status_code == 403, unassigned_upload.text

    # A worker can register a patient and upload into that assigned patient's record.
    assigned_patient = client.post("/api/worker/patients", headers=worker_headers, json={
        "username": f"assigned{suffix}",
        "password": "assignedpass123",
        "full_name": "Assigned Patient",
        "age": 35,
        "gender": "Female",
        "village": "Updated Village",
        "phone": "9000000020",
        "preferred_language": "hi"
    })
    assert assigned_patient.status_code == 201, assigned_patient.text
    with sample.open("rb") as image_file:
        worker_upload = client.post(
            "/api/documents/upload",
            headers=worker_headers,
            data={"patient_id": assigned_patient.json()["id"], "title": "Worker Uploaded Report", "document_type": "medical_report"},
            files={"file": ("worker-upload.jpg", image_file, "image/jpeg")}
        )
    assert worker_upload.status_code == 200, worker_upload.text
    worker_doc = worker_upload.json()
    assert worker_doc["document_type"] == "medical_report"
    assert client.get(f"/api/documents/{worker_doc['document_id']}/file", headers=worker_headers).status_code == 200

    # Discharge summaries are accepted as a separate medical-record type.
    with sample.open("rb") as image_file:
        discharge_upload = client.post(
            "/api/documents/upload",
            headers=patient_headers,
            data={"title": "Discharge Summary", "document_type": "discharge_summary"},
            files={"file": ("discharge-summary.jpg", image_file, "image/jpeg")}
        )
    assert discharge_upload.status_code == 200, discharge_upload.text
    assert discharge_upload.json()["document_type"] == "discharge_summary"


def test_healthcare_content_repository_admin_crud():
    admin_login = client.post("/api/auth/login", json={
        "username": "admin", "password": "adminpassword123"
    })
    assert admin_login.status_code == 200, admin_login.text
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    payload = {
        "category": "week12_test",
        "title_en": "Week 1-2 Test Guide",
        "title_hi": "सप्ताह 1-2 परीक्षण मार्गदर्शिका",
        "content_en": "Test content for the healthcare information repository.",
        "content_hi": "स्वास्थ्य जानकारी भंडार के लिए परीक्षण सामग्री।",
        "emergency_warning_en": "Confirm medical guidance with a healthcare professional.",
        "emergency_warning_hi": "चिकित्सक से सलाह की पुष्टि करें।",
        "icon": "book-open",
        "is_active": True
    }
    created = client.post("/api/healthcare/content", headers=admin_headers, json=payload)
    assert created.status_code == 200, created.text
    content_id = created.json()["id"]

    public_read = client.get(f"/api/healthcare/content/{content_id}")
    assert public_read.status_code == 200
    assert public_read.json()["title_en"] == payload["title_en"]

    updated = client.put(
        f"/api/healthcare/content/{content_id}",
        headers=admin_headers,
        json={"title_en": "Updated Week 1-2 Test Guide"}
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title_en"] == "Updated Week 1-2 Test Guide"

    # A regular patient cannot edit repository content.
    patient_login = client.post("/api/auth/login", json={
        "username": "patient1", "password": "password123"
    })
    patient_headers = {"Authorization": f"Bearer {patient_login.json()['access_token']}"}
    denied = client.post("/api/healthcare/content", headers=patient_headers, json=payload)
    assert denied.status_code == 403

    deleted = client.delete(f"/api/healthcare/content/{content_id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/healthcare/content/{content_id}").status_code == 404


def test_public_registration_cannot_create_admin():
    response = client.post("/api/auth/register", json={
        "username": f"w12admin{uuid.uuid4().hex[:8]}",
        "password": "testpass123",
        "full_name": "Unexpected Admin",
        "role": "admin"
    })
    assert response.status_code == 403
