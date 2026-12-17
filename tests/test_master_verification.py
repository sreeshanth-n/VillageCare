"""Comprehensive verification tests for Cobalt Blue theme, OCR safety workflow,
voice commands, AI RAG emergency guidance, navigation guides, and appointments."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.services.ocr_service import is_tesseract_available

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]


def _login(username: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _register_patient_user(prefix: str = "pat") -> tuple[dict, dict[str, str]]:
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    res = client.post("/api/auth/register", json={
        "username": uname,
        "password": "password123",
        "full_name": f"Test Patient {uname[-4:]}",
        "role": "patient",
        "age": 34,
        "gender": "Female",
        "village": "Rampur",
        "preferred_language": "en",
    })
    assert res.status_code == 200, res.text
    data = res.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def test_blue_theme_and_guides_present_across_portals():
    theme_css = (ROOT / "app" / "static" / "css" / "theme.css").read_text(encoding="utf-8")
    for expected_blue in ("#0D3E6B", "#1976D2", "#2E8ECE", "#E3F0FF", "#F5F9FF"):
        assert expected_blue in theme_css
    # Cream, sand, terracotta, and danger preserved
    for preserved in ("#FAF7F0", "#F4F1E4", "#D9C9A3", "#D68A58", "#9C3B20"):
        assert preserved in theme_css

    for page in ("/", "/register", "/patient", "/worker", "/admin"):
        html = client.get(page).text
        assert 'content="#0D3E6B"' in html, f"Missing Deep Navy theme-color in {page}"

    patient_html = client.get("/patient").text
    worker_html = client.get("/worker").text
    admin_html = client.get("/admin").text
    for portal_html in (patient_html, worker_html, admin_html):
        assert 'id="global-nav-help-btn"' in portal_html
        assert "navigation_guide.js" in portal_html

    assert 'id="patient-appt-guide-card"' in patient_html
    assert 'data-i18n="appt_guide_title"' in patient_html
    for step_num in range(1, 11):
        assert f'data-i18n="appt_step_{step_num}"' in patient_html

    i18n_src = (ROOT / "app" / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
    assert "nav_find_help" in i18n_src
    assert "appt_guide_title" in i18n_src
    assert "appt_step_10" in i18n_src


def test_voice_commands_navigation_prescriptions_appointments_and_emergency():
    patient_headers = _login("patient1", "password123")
    worker_headers = _login("worker1", "password123")

    # Command 1: Open my appointments (Patient + Hindi/Telugu/Tamil + Worker)
    for lang, phrase in [
        ("en", "Open my appointments."),
        ("hi", "मेरे अपॉइंटमेंट खोलें"),
        ("te", "నా అపాయింట్‌మెంట్లు తెరవండి"),
        ("ta", "என் சந்திப்புகளைத் திற"),
    ]:
        r = client.post("/api/voice/query", headers=patient_headers, json={"transcript": phrase, "language": lang})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["intent"] == "navigate_appointments"
        assert data["action"]["view"] == "appointments"
        assert data["action"]["auto_navigate"] is True

    rw = client.post("/api/voice/query", headers=worker_headers, json={"transcript": "Open my appointments.", "language": "en"})
    assert rw.status_code == 200
    assert rw.json()["action"]["view"] == "appointments"

    # Command 2: Where can I find my prescriptions?
    r2 = client.post("/api/voice/query", headers=patient_headers, json={"transcript": "Where can I find my prescriptions?", "language": "en"})
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["intent"] == "navigation_help"
    assert "prescriptions" in d2["answer_text"].lower()
    assert d2["action"]["view"] == "prescriptions"
    assert d2["action"]["auto_navigate"] is False

    # Command 3: Appointment guidance (does not book automatically)
    r3 = client.post("/api/voice/query", headers=patient_headers, json={"transcript": "How do I book an appointment?", "language": "en"})
    assert r3.status_code == 200, r3.text
    d3 = r3.json()
    assert d3["intent"] == "appointment_guidance"
    assert "confirmation" in d3["answer_text"].lower()
    assert d3["action"]["view"] == "appointments"

    r3b = client.post("/api/voice/query", headers=patient_headers, json={"transcript": "Show me my upcoming appointments.", "language": "en"})
    assert r3b.status_code == 200
    assert r3b.json()["intent"] == "appointment_details"
    assert r3b.json()["action"]["view"] == "appointments"

    # Emergency includes both 112 and 108 across en/hi/te/ta
    for lang, phrase in [
        ("en", "chest pain"),
        ("hi", "सीने में दर्द"),
        ("te", "ఛాతి నొప్పి"),
        ("ta", "மார்பு வலி"),
    ]:
        re_resp = client.post("/api/voice/query", headers=patient_headers, json={"transcript": phrase, "language": lang})
        assert re_resp.status_code == 200, re_resp.text
        body = re_resp.json()
        assert body["is_emergency"] is True
        assert "112" in body["answer_text"] and "108" in body["answer_text"]

    # Out of scope & multi-turn snakebite context
    roos = client.post("/api/voice/query", headers=patient_headers, json={"transcript": "Who won yesterday's IPL cricket match?", "language": "en"})
    assert roos.status_code == 200
    assert roos.json()["intent"] == "out_of_scope"

    rsnake = client.post("/api/voice/query", headers=patient_headers, json={
        "transcript": "What if the person starts vomiting?",
        "language": "en",
        "history": [
            {"role": "user", "text": "What is a snake bite?"},
            {"role": "assistant", "text": "Call 108 immediately and keep the limb still."},
        ],
    })
    assert rsnake.status_code == 200
    assert rsnake.json()["is_emergency"] is True
    assert "108" in rsnake.json()["answer_text"]


def test_appointment_booking_double_booking_protection_and_rbac():
    worker_headers = _login("worker1", "password123")
    patient1_headers = _login("patient1", "password123")
    admin_headers = _login("admin", "adminpassword123")

    # Ensure patient1 is assigned to worker1
    p1_profile = client.get("/api/patient/profile", headers=patient1_headers).json()
    workers = client.get("/api/admin/workers", headers=admin_headers).json()
    w1 = next(w for w in workers if w["worker_code"].startswith("HW-"))
    if p1_profile.get("assigned_worker", {}).get("id") != w1["id"]:
        res_a1 = client.put(f"/api/admin/patients/{p1_profile['id']}/assign", headers=admin_headers, json={"worker_id": w1["id"]})
        assert res_a1.status_code in (200, 409), res_a1.text

    # Register & assign a second competing patient to the same worker
    p2_data, p2_headers = _register_patient_user("comp")
    p2_profile = client.get("/api/patient/profile", headers=p2_headers).json()
    res_a2 = client.put(f"/api/admin/patients/{p2_profile['id']}/assign", headers=admin_headers, json={"worker_id": w1["id"]})
    assert res_a2.status_code == 200, res_a2.text

    appt_date = (date.today() + timedelta(days=5)).isoformat()
    slot_time = "11:30"

    slot_res = client.post("/api/appointments/slots", headers=worker_headers, json={
        "slot_date": appt_date,
        "start_time": slot_time,
        "end_time": "12:00",
        "consultation_type": "video",
    })
    if slot_res.status_code == 200:
        slot_id = slot_res.json()["id"]
    else:
        slots = client.get("/api/appointments/slots", headers=worker_headers).json()
        slot_id = next(s["id"] for s in slots if s["slot_date"] == appt_date and s["start_time"] == slot_time)

    # Past date rejected
    past = client.post("/api/appointments", headers=patient1_headers, json={
        "appointment_date": (date.today() - timedelta(days=1)).isoformat(),
        "appointment_time": slot_time,
        "consultation_type": "video",
    })
    assert past.status_code == 422

    # Clean up any leftover conflict for that slot first
    book = client.post("/api/appointments", headers=patient1_headers, json={
        "appointment_date": appt_date,
        "appointment_time": slot_time,
        "consultation_type": "video",
        "reason": "Fever follow-up",
        "slot_id": slot_id,
    })
    assert book.status_code == 200, book.text
    appt_id = book.json()["id"]
    assert book.json()["status"] == "pending"

    # Same patient double-booking rejected (409)
    dup_same = client.post("/api/appointments", headers=patient1_headers, json={
        "appointment_date": appt_date,
        "appointment_time": slot_time,
        "consultation_type": "video",
    })
    assert dup_same.status_code == 409

    # Different patient double-booking same worker & time rejected (409)
    dup_other = client.post("/api/appointments", headers=p2_headers, json={
        "appointment_date": appt_date,
        "appointment_time": slot_time,
        "consultation_type": "video",
    })
    assert dup_other.status_code == 409

    # Unauthorized patient cannot cancel p1's appointment (403)
    forbid = client.put(f"/api/appointments/{appt_id}/status", headers=p2_headers, json={"status": "cancelled"})
    assert forbid.status_code == 403

    # Worker approves, then patient cancels cleanly so slot isn't left dirty
    approve = client.put(f"/api/appointments/{appt_id}/status", headers=worker_headers, json={"status": "approved", "worker_remarks": "Join on time"})
    assert approve.status_code == 200
    assert approve.json()["status"] == "approved"

    cancel = client.put(f"/api/appointments/{appt_id}/status", headers=patient1_headers, json={"status": "cancelled"})
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "cancelled"


def test_real_ocr_upload_worker_verification_and_safety():
    worker_headers = _login("worker1", "password123")
    patient_headers = _login("patient1", "password123")
    p1_profile = client.get("/api/patient/profile", headers=patient_headers).json()

    # Invalid file type rejected
    bad_upload = client.post(
        "/api/documents/upload",
        headers=patient_headers,
        data={"title": "Invalid executable", "document_type": "prescription"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert bad_upload.status_code in (400, 422)

    if not is_tesseract_available():
        return

    sample = ROOT / "sample_prescriptions" / "sample_prescription_fever.jpg"
    with sample.open("rb") as f:
        up = client.post(
            "/api/documents/upload",
            headers=patient_headers,
            data={"title": "Master QA Rx", "document_type": "prescription"},
            files={"file": ("rx-fever.jpg", f, "image/jpeg")},
        )
    assert up.status_code == 200, up.text
    doc_id = up.json()["document_id"]
    ocr = up.json()["ocr_result"]
    assert ocr and "Amoxicillin" in ocr["raw_text"]
    assert ocr["is_verified"] is False

    # Worker edits and verifies corrected text
    corrected = ocr["raw_text"].replace("BD pe.", "BD p.c.")
    corr = client.put(f"/api/ocr/correct/{doc_id}", headers=worker_headers, json={"corrected_text": corrected})
    assert corr.status_code == 200, corr.text
    assert corr.json()["is_verified"] is True

    # Document appears in patient unified record
    rec = client.get(f"/api/consultations/unified-record/{p1_profile['id']}", headers=patient_headers)
    assert rec.status_code == 200
    assert any(d["id"] == doc_id for d in rec.json()["documents"])
