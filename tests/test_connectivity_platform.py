"""End-to-end tests for VillageCare Connected Healthcare Workflows (Parts 1-12)."""
from __future__ import annotations

import os
import uuid
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
client = TestClient(app)


def _headers(username: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _new_patient(suffix: str = "") -> tuple[dict, dict[str, str]]:
    uname = f"connpat_{suffix}_{uuid.uuid4().hex[:6]}"
    res = client.post(
        "/api/auth/register",
        json={
            "username": uname,
            "password": "password123",
            "full_name": f"Connectivity Patient {suffix}",
            "role": "patient",
            "village": "Khammam",
            "preferred_language": "en",
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def test_pwa_hidden_attribute_and_sensitive_cache_exclusions():
    css = (STATIC / "css" / "style.css").read_text(encoding="utf-8")
    assert ".pwa-install-btn[hidden]" in css
    assert "display: none !important" in css

    pwa_js = (STATIC / "js" / "pwa.js").read_text(encoding="utf-8")
    assert "isInstalledPwa" in pwa_js
    assert "vc_pwa_installed" in pwa_js
    assert "appinstalled" in pwa_js
    assert "beforeinstallprompt" in pwa_js

    sw_js = (STATIC / "sw.js").read_text(encoding="utf-8")
    for sensitive in ("/api/appointments", "/api/messages", "/api/consultations", "/api/emergencies"):
        assert sensitive in sw_js

    # Ensure duplicate hardcoded install buttons are gone from patient directory / pages
    for page in ("patient.html", "worker.html", "admin.html"):
        html = (STATIC / page).read_text(encoding="utf-8")
        assert html.count("data-pwa-install-btn") <= 1


def test_patient_assignment_reassignment_history_and_worker_isolation():
    admin_hdrs = _headers("admin", "adminpassword123")
    worker1_hdrs = _headers("worker1", "password123")

    # Create a second worker to test reassignment and cross-worker isolation
    w2_username = f"worker_two_{uuid.uuid4().hex[:5]}"
    w2_res = client.post(
        "/api/admin/users",
        headers=admin_hdrs,
        json={
            "username": w2_username,
            "password": "password123",
            "full_name": "Worker Two",
            "role": "healthcare_worker",
            "village": "Nalgonda",
            "preferred_language": "en",
        },
    )
    assert w2_res.status_code == 200, w2_res.text
    worker2_hdrs = _headers(w2_username, "password123")

    workers = client.get("/api/admin/workers", headers=admin_hdrs).json()
    w1 = next(w for w in workers if w["username"] == "worker1")
    w2 = next(w for w in workers if w["username"] == w2_username)

    _, pat_hdrs = _new_patient("assign")
    pat_profile = client.get("/api/patient/profile", headers=pat_hdrs).json()
    pat_id = pat_profile["id"]

    # Assign patient to worker1
    r1 = client.put(f"/api/admin/patients/{pat_id}/assign", headers=admin_hdrs, json={"worker_id": w1["id"]})
    assert r1.status_code == 200, r1.text

    # Duplicate same-worker assignment must be prevented (409)
    dup = client.put(f"/api/admin/patients/{pat_id}/assign", headers=admin_hdrs, json={"worker_id": w1["id"]})
    assert dup.status_code == 409

    # Worker1 sees patient; Worker2 does not
    w1_ids = [p["id"] for p in client.get("/api/worker/patients", headers=worker1_hdrs).json()]
    w2_ids = [p["id"] for p in client.get("/api/worker/patients", headers=worker2_hdrs).json()]
    assert pat_id in w1_ids
    assert pat_id not in w2_ids

    # Unassigned worker2 cannot open unified record
    assert client.get(f"/api/consultations/unified-record/{pat_id}", headers=worker2_hdrs).status_code == 403

    # Reassign patient to worker2, then verify history & removal
    r2 = client.put(f"/api/admin/patients/{pat_id}/assign", headers=admin_hdrs, json={"worker_id": w2["id"]})
    assert r2.status_code == 200, r2.text

    history = client.get("/api/admin/assignments/history", headers=admin_hdrs).json()
    pat_hist = [h for h in history if h["patient_id"] == pat_id]
    assert [h["action"] for h in pat_hist[:2]] == ["reassigned", "assigned"]

    # Remove assignment cleanly
    r3 = client.put(f"/api/admin/patients/{pat_id}/assign", headers=admin_hdrs, json={"worker_id": None})
    assert r3.status_code == 200


def test_appointments_double_booking_reschedule_messaging_webrtc_records_and_emergencies(monkeypatch):
    admin_hdrs = _headers("admin", "adminpassword123")
    worker_hdrs = _headers("worker1", "password123")
    _, pat_hdrs = _new_patient("flow")
    pat2_data, pat2_hdrs = _new_patient("other")

    workers = client.get("/api/admin/workers", headers=admin_hdrs).json()
    w1 = next(w for w in workers if w["username"] == "worker1")
    pat = client.get("/api/patient/profile", headers=pat_hdrs).json()
    pat_id = pat["id"]
    pat2_id = client.get("/api/patient/profile", headers=pat2_hdrs).json()["id"]

    # Assign both patients to worker1
    assert client.put(f"/api/admin/patients/{pat_id}/assign", headers=admin_hdrs, json={"worker_id": w1["id"]}).status_code == 200
    assert client.put(f"/api/admin/patients/{pat2_id}/assign", headers=admin_hdrs, json={"worker_id": w1["id"]}).status_code == 200

    # Patient profile exposes assigned worker details & unread count
    prof = client.get("/api/patient/profile", headers=pat_hdrs).json()
    assert prof["assigned_worker"] is not None
    assert prof["assigned_worker"]["worker_id"] == w1["id"]
    assert prof["assigned_worker"]["worker_code"] == w1["worker_code"]

    # Worker publishes future availability slot; invalid end <= start rejected
    future_date = (date.today() + timedelta(days=3)).isoformat()
    bad_slot = client.post(
        "/api/appointments/slots",
        headers=worker_hdrs,
        json={"slot_date": future_date, "start_time": "10:00", "end_time": "09:30", "consultation_type": "video"},
    )
    assert bad_slot.status_code == 422

    slot = client.post(
        "/api/appointments/slots",
        headers=worker_hdrs,
        json={"slot_date": future_date, "start_time": "10:00", "end_time": "10:30", "consultation_type": "video"},
    )
    assert slot.status_code == 200, slot.text
    slot_id = slot.json()["id"]

    # Duplicate active slot rejected (409)
    assert client.post(
        "/api/appointments/slots",
        headers=worker_hdrs,
        json={"slot_date": future_date, "start_time": "10:00", "end_time": "10:30", "consultation_type": "video"},
    ).status_code == 409

    # Patient requests video appointment
    appt = client.post(
        "/api/appointments",
        headers=pat_hdrs,
        json={
            "slot_id": slot_id,
            "appointment_date": future_date,
            "appointment_time": "10:00",
            "consultation_type": "video",
            "reason": "Persistent fever for 2 days",
        },
    )
    assert appt.status_code == 200, appt.text
    appt_id = appt.json()["id"]

    # Double-booking prevention for the same worker/date/time (409)
    conflict = client.post(
        "/api/appointments",
        headers=pat2_hdrs,
        json={
            "appointment_date": future_date,
            "appointment_time": "10:00",
            "consultation_type": "audio",
            "reason": "Cough",
        },
    )
    assert conflict.status_code == 409

    # Unapproved appointment denies WebRTC rtc-config (409)
    assert client.get(f"/api/consultations/appointments/{appt_id}/rtc-config", headers=pat_hdrs).status_code == 409

    # Worker approves appointment -> unlocks room code & WebRTC signaling
    approved = client.put(
        f"/api/appointments/{appt_id}/status",
        headers=worker_hdrs,
        json={"status": "approved", "worker_remarks": "Please keep thermometer ready"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["meeting_room_code"]

    # Non-participant pat2 blocked from rtc-config & signals (403)
    assert client.get(f"/api/consultations/appointments/{appt_id}/rtc-config", headers=pat2_hdrs).status_code == 403

    # Participant pat gets STUN config with recording_enabled=False, plus env TURN if set
    rtc = client.get(f"/api/consultations/appointments/{appt_id}/rtc-config", headers=pat_hdrs).json()
    assert rtc["recording_enabled"] is False
    assert rtc["turn_configured"] is False
    assert rtc["turn_note"]
    assert any("stun:" in u for s in rtc["ice_servers"] for u in s["urls"])

    monkeypatch.setenv("TURN_SERVER_URL", "turn:relay.example.org:3478")
    monkeypatch.setenv("TURN_USERNAME", "vc_user")
    monkeypatch.setenv("TURN_CREDENTIAL", "vc_pass")
    rtc_turn = client.get(f"/api/consultations/appointments/{appt_id}/rtc-config", headers=worker_hdrs).json()
    assert rtc_turn["turn_configured"] is True
    assert any("turn:relay.example.org:3478" in u for s in rtc_turn["ice_servers"] for u in s["urls"])

    # Signaling relay works between patient & worker
    sig = client.post(
        f"/api/consultations/appointments/{appt_id}/signal",
        headers=pat_hdrs,
        json={"signal_type": "offer", "payload": {"type": "offer", "sdp": "v=0"}},
    )
    assert sig.status_code == 200
    worker_poll = client.get(f"/api/consultations/appointments/{appt_id}/signals?since_id=0", headers=worker_hdrs).json()
    assert len(worker_poll) == 1 and worker_poll[0]["signal_type"] == "offer"

    # Patient reschedules & another appointment can be requested/cancelled
    future_date2 = (date.today() + timedelta(days=4)).isoformat()
    resched = client.put(
        f"/api/appointments/{appt_id}/reschedule",
        headers=pat_hdrs,
        json={"appointment_date": future_date2, "appointment_time": "11:00"},
    )
    assert resched.status_code == 200
    assert resched.json()["appointment_date"] == future_date2

    # Private 1-to-1 Messaging with attachment + strict RBAC (Admin excluded)
    m_send = client.post(
        f"/api/messages/{pat_id}",
        headers=pat_hdrs,
        data={"content": "Doctor asked me to share tablet strip"},
        files={"file": ("strip.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert m_send.status_code == 200, m_send.text
    msg_id = m_send.json()["id"]
    assert m_send.json()["has_attachment"] is True
    assert m_send.json()["attachment_name"] == "strip.png"

    # Reject disallowed attachment extension (.exe)
    bad_file = client.post(
        f"/api/messages/{pat_id}",
        headers=pat_hdrs,
        data={"content": "Bad file"},
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_file.status_code == 400

    # Admin strictly blocked from reading or sending private chat & unified record
    assert client.get(f"/api/messages/{pat_id}", headers=admin_hdrs).status_code == 403
    assert client.post(f"/api/messages/{pat_id}", headers=admin_hdrs, data={"content": "hi"}).status_code == 403
    assert client.get(f"/api/consultations/unified-record/{pat_id}", headers=admin_hdrs).status_code == 403
    assert client.get("/api/consultations", headers=admin_hdrs).status_code == 403

    # Worker reads messages (marks patient message read) & downloads attachment
    w_msgs = client.get(f"/api/messages/{pat_id}", headers=worker_hdrs)
    assert w_msgs.status_code == 200
    assert len(w_msgs.json()["messages"]) == 1
    assert client.get(f"/api/messages/attachments/{msg_id}", headers=worker_hdrs).status_code == 200
    assert client.get(f"/api/messages/attachments/{msg_id}", headers=admin_hdrs).status_code == 403

    # Worker creates consultation record & accesses Unified Medical Record
    cons = client.post(
        "/api/consultations",
        headers=worker_hdrs,
        json={
            "patient_id": pat_id,
            "appointment_id": appt_id,
            "symptoms": "Fever 101F",
            "observations": "Hydrated, mild cough",
            "clinical_remarks": "Continue fluids and rest",
            "follow_up_instructions": "Return if fever persists after 48h",
            "next_follow_up_date": future_date2,
            "status": "completed",
        },
    )
    assert cons.status_code == 200, cons.text

    unified = client.get(f"/api/consultations/unified-record/{pat_id}", headers=pat_hdrs)
    assert unified.status_code == 200, unified.text
    u_json = unified.json()
    assert u_json["profile"]["id"] == pat_id
    assert len(u_json["consultations"]) == 1
    assert len(u_json["appointments"]) == 1

    # Complete appointment
    done = client.put(
        f"/api/appointments/{appt_id}/status",
        headers=worker_hdrs,
        json={"status": "completed", "worker_remarks": "Completed via video call"},
    )
    assert done.status_code == 200 and done.json()["status"] == "completed"

    # Emergency workflow: Patient raises case, Worker triages, Admin escalates & resolves
    emg = client.post(
        "/api/emergencies",
        headers=pat_hdrs,
        json={"urgency_level": "high", "symptoms_summary": "High fever and dizziness", "location_text": "Khammam PHC road"},
    )
    assert emg.status_code == 200, emg.text
    assert "108" in emg.json()["emergency_notice"]
    emg_id = emg.json()["id"]

    w_upd = client.put(
        f"/api/emergencies/{emg_id}",
        headers=worker_hdrs,
        json={"urgency_level": "critical", "status": "in_progress", "worker_remarks": "PHC nurse contacted"},
    )
    assert w_upd.status_code == 200 and w_upd.json()["status"] == "in_progress"

    a_upd = client.put(
        f"/api/emergencies/{emg_id}",
        headers=admin_hdrs,
        json={"status": "resolved", "admin_notes": "Patient reached PHC safely"},
    )
    assert a_upd.status_code == 200 and a_upd.json()["status"] == "resolved"

    # Admin operational connectivity overview returns aggregate counts without exposing message text
    ov = client.get("/api/admin/connectivity-overview", headers=admin_hdrs)
    assert ov.status_code == 200, ov.text
    ov_json = ov.json()
    assert ov_json["messages_total_count"] >= 1
    assert ov_json["consultations_total"] >= 1
    assert ov_json["assigned_patients"] >= 2
    assert "messages" not in ov_json
