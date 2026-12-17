import os
import sys
from pathlib import Path
import pytest

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import User, Patient, HealthcareWorker, Admin, MedicalDocument, OCRResult

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    print("PASS:  Health check endpoint passed.")

def test_authentication_and_roles():
    # 1. Test Patient Login
    res_patient = client.post("/api/auth/login", json={
        "username": "patient1",
        "password": "password123"
    })
    assert res_patient.status_code == 200, res_patient.text
    patient_data = res_patient.json()
    assert patient_data["role"] == "patient"
    patient_token = patient_data["access_token"]
    print("PASS:  Patient login verified.")

    # 2. Test Healthcare Worker Login
    res_worker = client.post("/api/auth/login", json={
        "username": "worker1",
        "password": "password123"
    })
    assert res_worker.status_code == 200
    worker_data = res_worker.json()
    assert worker_data["role"] == "healthcare_worker"
    worker_token = worker_data["access_token"]
    print("PASS:  Healthcare Worker login verified.")

    # 3. Test Admin Login
    res_admin = client.post("/api/auth/login", json={
        "username": "admin",
        "password": "adminpassword123"
    })
    assert res_admin.status_code == 200
    admin_data = res_admin.json()
    assert admin_data["role"] == "admin"
    admin_token = admin_data["access_token"]
    print("PASS:  Admin login verified.")

    # 4. Test Role-Based Access Control: Patient cannot access Admin stats
    res_denied = client.get(
        "/api/admin/stats",
        headers={"Authorization": f"Bearer {patient_token}"}
    )
    assert res_denied.status_code == 403
    print("PASS:  RBAC Security: Patient access to admin stats correctly blocked (403 Forbidden).")

    # 5. Test Admin can access Admin stats
    res_allowed = client.get(
        "/api/admin/stats",
        headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert res_allowed.status_code == 200
    stats = res_allowed.json()
    assert stats["total_patients"] >= 1
    assert stats["total_workers"] >= 1
    print("PASS:  Admin authorized access to stats verified.")

def test_ocr_and_ai_pipeline():
    from app.services.ocr_service import is_tesseract_available
    if not is_tesseract_available():
        pytest.skip("Tesseract is not installed; OCR and AI upload flow skipped. Install Tesseract OCR and rerun.")
    # Login as patient
    res_login = client.post("/api/auth/login", json={
        "username": "patient1",
        "password": "password123"
    })
    token = res_login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Upload sample prescription
    sample_img_path = PROJECT_ROOT / "sample_prescriptions" / "sample_prescription_fever.jpg"
    assert sample_img_path.exists(), "Sample prescription image must exist"

    with open(sample_img_path, "rb") as f:
        res_upload = client.post(
            "/api/documents/upload",
            files={"file": ("sample_prescription_fever.jpg", f, "image/jpeg")},
            data={"title": "Fever & Antibiotics Test Prescription", "document_type": "prescription"},
            headers=headers
        )

    assert res_upload.status_code == 200, res_upload.text
    doc_id = res_upload.json()["document_id"]
    print(f"PASS:  Document upload verified (Document ID: {doc_id}).")

    # Run OCR Extraction
    res_ocr = client.post(f"/api/ocr/process/{doc_id}", headers=headers)
    assert res_ocr.status_code == 200, res_ocr.text
    ocr_data = res_ocr.json()
    assert len(ocr_data["raw_text"]) > 20
    print(f"PASS:  OCR processing verified. Extracted text snippet: {ocr_data['raw_text'][:60]}...")

    # Test OCR Correction
    res_corr = client.put(
        f"/api/ocr/correct/{doc_id}",
        json={"corrected_text": ocr_data["raw_text"] + "\nTab Dolo 650mg TDS"},
        headers=headers
    )
    assert res_corr.status_code == 200
    print("PASS:  OCR text correction verified.")

    # Run AI Simplification and Translation
    res_ai = client.post(f"/api/ai/process/{doc_id}", headers=headers)
    assert res_ai.status_code == 200, res_ai.text
    ai_data = res_ai.json()

    assert len(ai_data["identified_medicines"]) >= 1, "Should identify at least 1 medicine"
    assert "simplified_english" in ai_data and len(ai_data["simplified_english"]) > 20
    assert "simplified_hindi" in ai_data and len(ai_data["simplified_hindi"]) > 20
    assert "safety_disclaimer_hi" in ai_data
    print(f"PASS:  AI Medical Extraction & Hindi Translation verified: {len(ai_data['identified_medicines'])} medicines identified.")

    # The patient reviews each medicine and chooses timing and duration.
    preview = client.get(f"/api/reminders/from-document/{doc_id}", headers=headers)
    assert preview.status_code == 200, preview.text
    choices = [{"medicine_index": med["medicine_index"], "reminder_time": "08:00 AM",
                "timing": "After food", "start_date": "2026-12-08", "duration_days": 3}
               for med in preview.json()["medicines"]]
    res_rem = client.post(f"/api/reminders/from-document/{doc_id}", headers=headers, json={"choices": choices})
    assert res_rem.status_code == 200
    print(f"PASS:  Medication reminders auto-created from document: {res_rem.json()['message']}")

    # Verify reminders list and toggle taken status
    res_list = client.get("/api/reminders", headers=headers)
    assert res_list.status_code == 200
    reminders = res_list.json()
    assert len(reminders) >= 1

    first_rem_id = reminders[0]["id"]
    res_toggle = client.put(f"/api/reminders/{first_rem_id}/toggle-taken", headers=headers)
    assert res_toggle.status_code == 200
    assert res_toggle.json()["is_taken_today"] == True
    print("PASS:  Medication adherence tracking (Mark as Taken) verified.")

def test_healthcare_content_and_faqs():
    res = client.get("/api/healthcare/content")
    assert res.status_code == 200
    content_list = res.json()
    assert len(content_list) >= 5, "Pre-seeded educational modules must be present"

    # Verify emergency helpline endpoint
    res_em = client.get("/api/healthcare/emergency")
    assert res_em.status_code == 200
    assert res_em.json()["ambulance"]["number"] == "108"
    print("PASS:  Bilingual Healthcare educational guides & emergency helplines verified.")

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print(" Running AI Healthcare Assistance Platform Test Suite")
    print("=" * 60)
    test_health_check()
    test_authentication_and_roles()
    test_ocr_and_ai_pipeline()
    test_healthcare_content_and_faqs()
    print("=" * 60)
    print(" ALL TESTS PASSED SUCCESSFULLY! 100% COMPLETE.")
    print("=" * 60 + "\n")
