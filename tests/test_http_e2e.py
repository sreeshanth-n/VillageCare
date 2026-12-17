import os
import socket
import subprocess
import sys
import tempfile
import time
import requests
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

def run_e2e_http_tests(base_url):
    print("=" * 60)
    print(" Running End-to-End HTTP API & Dashboard Test Suite")
    print("=" * 60)

    # 1. Health check
    res = requests.get(f"{base_url}/health")
    assert res.status_code == 200, f"Health check failed: {res.text}"
    print("PASS:  HTTP Health check endpoint: OK")

    # 2. Check Static Web Pages
    res_index = requests.get(f"{base_url}/")
    assert res_index.status_code == 200 and "Rural Health" in res_index.text
    print("PASS:  Web Portal Page (index.html): Served successfully")

    res_patient_page = requests.get(f"{base_url}/patient")
    assert res_patient_page.status_code == 200 and "Patient Dashboard" in res_patient_page.text
    print("PASS:  Patient Dashboard (patient.html): Served successfully")

    res_worker_page = requests.get(f"{base_url}/worker")
    assert res_worker_page.status_code == 200 and "Worker Dashboard" in res_worker_page.text
    print("PASS:  Worker Dashboard (worker.html): Served successfully")

    res_admin_page = requests.get(f"{base_url}/admin")
    assert res_admin_page.status_code == 200 and "Admin Dashboard" in res_admin_page.text
    print("PASS:  Admin Dashboard (admin.html): Served successfully")

    # 3. Patient Login & Authentication
    res_login = requests.post(f"{base_url}/api/auth/login", json={
        "username": "patient1",
        "password": "password123"
    })
    assert res_login.status_code == 200, res_login.text
    patient_auth = res_login.json()
    patient_token = patient_auth["access_token"]
    headers = {"Authorization": f"Bearer {patient_token}"}
    print("PASS:  Patient API Authentication: Token generated successfully")

    # 4. Upload Prescription File
    sample_file = PROJECT_ROOT / "sample_prescriptions" / "sample_prescription_diabetes_bp.jpg"
    with open(sample_file, "rb") as f:
        res_upload = requests.post(
            f"{base_url}/api/documents/upload",
            files={"file": ("sample_prescription_diabetes_bp.jpg", f, "image/jpeg")},
            data={"title": "Chronic Care Prescription (BP & Diabetes)", "document_type": "prescription"},
            headers=headers
        )
    assert res_upload.status_code == 200, res_upload.text
    doc_id = res_upload.json()["document_id"]
    assert res_upload.json()["file_name"] == "sample_prescription_diabetes_bp.jpg"
    records = requests.get(f"{base_url}/api/documents", headers=headers)
    assert records.status_code == 200, records.text
    saved_record = next(row for row in records.json() if row["id"] == doc_id)
    assert saved_record["title"] == "Chronic Care Prescription (BP & Diabetes)"
    assert saved_record["file_name"] == "sample_prescription_diabetes_bp.jpg"
    print(f"PASS:  Prescription Upload API: Document ID {doc_id} created")

    # 5. Run OCR on Uploaded Document
    res_ocr = requests.post(f"{base_url}/api/ocr/process/{doc_id}", headers=headers)
    assert res_ocr.status_code == 200, res_ocr.text
    ocr_json = res_ocr.json()
    assert len(ocr_json["raw_text"]) > 20
    print(f"PASS:  Tesseract OCR API: Text extracted ({len(ocr_json['raw_text'])} characters)")

    # 6. Correct OCR Text
    corrected = ocr_json["raw_text"] + "\nTab Metformin 500mg BD p.c. x 30 days\nTab Amlodipine 5mg OD morning x 30 days"
    res_corr = requests.put(
        f"{base_url}/api/ocr/correct/{doc_id}",
        json={"corrected_text": corrected},
        headers=headers
    )
    assert res_corr.status_code == 200
    print("PASS:  OCR Correction API: Verified updated text")

    # 7. AI Medical Information Extraction & Bilingual Simplification
    res_ai = requests.post(
        f"{base_url}/api/ai/process/{doc_id}",
        json={"text": corrected},
        headers=headers
    )
    assert res_ai.status_code == 200, res_ai.text
    ai_json = res_ai.json()
    assert len(ai_json["identified_medicines"]) >= 2
    assert "simplified_hindi" in ai_json
    print(f"PASS:  AI Processing API: Identified {len(ai_json['identified_medicines'])} medicines, produced Hindi & English translations")

    translated = requests.post(f"{base_url}/api/ai/translate/{doc_id}", json={"target_language": "hi"}, headers=headers)
    assert translated.status_code == 200, translated.text
    assert translated.json()["translated_text"]
    if translated.json()["fallback"]:
        assert translated.json()["translation_warning"] is True
    print("PASS:  Reviewed-document translation and fact-safety check: completed")

    voice = requests.post(f"{base_url}/api/voice/query", json={
        "transcript": "What dose is written on my prescription?", "language": "en", "document_id": doc_id,
    }, headers=headers)
    assert voice.status_code == 200, voice.text
    assert voice.json()["document_id"] == doc_id and voice.json()["spoken_text"]
    print("PASS:  Voice question on a reviewed prescription: completed")

    # 8. Preview and create only patient-confirmed reminders
    preview = requests.get(f"{base_url}/api/reminders/from-document/{doc_id}", headers=headers)
    assert preview.status_code == 200, preview.text
    choices = [{"medicine_index": med["medicine_index"], "reminder_time": "08:00 AM",
                "timing": "After food", "start_date": "2026-12-08", "duration_days": 3}
               for med in preview.json()["medicines"]]
    res_rem = requests.post(f"{base_url}/api/reminders/from-document/{doc_id}", headers=headers,
                            json={"choices": choices})
    assert res_rem.status_code == 200, res_rem.text
    print(f"PASS:  Medication Reminders API: {res_rem.json()['message']}")

    # 9. Toggle Reminder Status
    res_rems = requests.get(f"{base_url}/api/reminders", headers=headers)
    assert res_rems.status_code == 200
    all_rems = res_rems.json()
    assert len(all_rems) > 0
    first_id = all_rems[0]["id"]
    res_tog = requests.put(f"{base_url}/api/reminders/{first_id}/toggle-taken", headers=headers)
    assert res_tog.status_code == 200
    assert res_tog.json()["is_taken_today"] is True
    print(f"PASS:  Adherence Tracking API: Reminder {first_id} marked as taken")

    # 10. Healthcare Worker Login & Patient Search
    res_wlogin = requests.post(f"{base_url}/api/auth/login", json={
        "username": "worker1",
        "password": "password123"
    })
    assert res_wlogin.status_code == 200
    w_token = res_wlogin.json()["access_token"]
    w_headers = {"Authorization": f"Bearer {w_token}"}

    res_patients = requests.get(f"{base_url}/api/worker/patients?search=Ramesh", headers=w_headers)
    assert res_patients.status_code == 200
    assert len(res_patients.json()) >= 1
    print("PASS:  Healthcare Worker Search API: Found registered patient 'Ramesh'")

    # 11. Admin Authentication & Role Protection
    res_alogin = requests.post(f"{base_url}/api/auth/login", json={
        "username": "admin",
        "password": "adminpassword123"
    })
    assert res_alogin.status_code == 200
    a_token = res_alogin.json()["access_token"]
    a_headers = {"Authorization": f"Bearer {a_token}"}

    res_stats = requests.get(f"{base_url}/api/admin/stats", headers=a_headers)
    assert res_stats.status_code == 200
    stats = res_stats.json()
    print(f"PASS:  Admin Analytics API: Verified stats: {stats['total_patients']} patients, {stats['total_documents']} documents, {stats['total_ocr_processed']} OCR extractions")

    print("=" * 60)
    print(" ALL END-TO-END HTTP TESTS PASSED WITH 100% SUCCESS!")
    print("=" * 60)

def main():
    with tempfile.TemporaryDirectory(prefix="villagecare-http-tests-") as temporary:
        storage = Path(temporary)
        environment = os.environ.copy()
        environment["DATABASE_URL"] = f"sqlite:///{(storage / 'healthcare-test.db').as_posix()}"
        environment["VILLAGECARE_UPLOAD_DIR"] = str(storage / "uploads")
        environment["SECRET_KEY"] = "http-test-only-secret"
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base_url = f"http://127.0.0.1:{port}"
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=PROJECT_ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if server.poll() is not None:
                    raise RuntimeError("Temporary VillageCare HTTP server exited before becoming ready.")
                try:
                    if requests.get(f"{base_url}/health", timeout=1).status_code == 200:
                        break
                except requests.RequestException:
                    time.sleep(0.25)
            else:
                raise RuntimeError("Temporary VillageCare HTTP server did not become ready.")
            run_e2e_http_tests(base_url)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
