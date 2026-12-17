import uuid

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def _login(username, password="password123"):
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _new_patient_headers():
    username = f"reminder{uuid.uuid4().hex[:10]}"
    response = client.post("/api/auth/register", json={
        "username": username, "password": "testpass123", "full_name": "Reminder Test Patient", "role": "patient"
    })
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_schedule_lifecycle_duplicate_dates_and_private_access():
    patient_headers = _new_patient_headers()
    profile = client.get("/api/patient/profile", headers=patient_headers).json()
    payload = {
        "medicine_name": "Test medicine " + uuid.uuid4().hex[:6],
        "dosage": "as written on prescription", "frequency": "once daily", "timing": "After food",
        "start_date": "2026-12-08", "duration_days": 4, "reminder_time": "08:15 AM"
    }
    created = client.post("/api/reminders", headers=patient_headers, json=payload)
    assert created.status_code == 200, created.text
    schedule = created.json()
    assert schedule["end_date"] == "2026-12-11"
    assert schedule["dosage"] == payload["dosage"]
    duplicate = client.post("/api/reminders", headers=patient_headers, json=payload)
    assert duplicate.status_code == 409

    other_headers = _new_patient_headers()
    forbidden = client.get(f"/api/reminders?patient_id={profile['id']}", headers=other_headers)
    assert forbidden.status_code == 403
    forbidden_edit = client.put(f"/api/reminders/{schedule['id']}", headers=other_headers, json={"status": "paused"})
    assert forbidden_edit.status_code == 403

    paused = client.put(f"/api/reminders/{schedule['id']}", headers=patient_headers, json={"status": "paused"})
    assert paused.status_code == 200 and paused.json()["status"] == "paused"
    resumed = client.put(f"/api/reminders/{schedule['id']}", headers=patient_headers, json={"status": "active"})
    assert resumed.status_code == 200 and resumed.json()["status"] == "active"
    weekly = client.get("/api/reminders/adherence/weekly", headers=patient_headers)
    assert weekly.status_code == 200
    assert weekly.json()["patient_id"] == profile["id"]
    assert 0 <= weekly.json()["percentage"] <= 100

    removed = client.delete(f"/api/reminders/{schedule['id']}", headers=patient_headers)
    assert removed.status_code == 200


def test_worker_can_manage_only_assigned_patient_reminders():
    worker_headers = _login("worker1")
    patient_headers = _login("patient1")
    patient_id = client.get("/api/patient/profile", headers=patient_headers).json()["id"]
    payload = {
        "patient_id": patient_id, "medicine_name": "Worker test " + uuid.uuid4().hex[:6],
        "dosage": "one tablet as prescribed", "frequency": "once daily", "start_date": "2026-12-08",
        "reminder_time": "09:00 AM"
    }
    created = client.post("/api/reminders", headers=worker_headers, json=payload)
    assert created.status_code == 200, created.text
    assert created.json()["patient_id"] == patient_id

    other_patient_headers = _new_patient_headers()
    other_patient_id = client.get("/api/patient/profile", headers=other_patient_headers).json()["id"]
    denied = client.post("/api/reminders", headers=worker_headers, json={**payload, "patient_id": other_patient_id})
    assert denied.status_code == 403
    worker_list = client.get(f"/api/reminders?patient_id={patient_id}", headers=worker_headers)
    assert worker_list.status_code == 200
    assert any(item["id"] == created.json()["id"] for item in worker_list.json())
    client.delete(f"/api/reminders/{created.json()['id']}", headers=worker_headers)


def test_caregiver_profile_voice_medicine_commands_and_notifier_adapters(monkeypatch):
    from app.services.reminder_notifier import InAppNotifier, WebhookNotifier, get_notifier

    patient_headers = _new_patient_headers()
    saved = client.put("/api/patient/profile", headers=patient_headers, json={
        "caregiver_name": "Meena Devi", "caregiver_phone": "9000000001"
    })
    assert saved.status_code == 200, saved.text
    profile = client.get("/api/patient/profile", headers=patient_headers).json()
    assert profile["caregiver_name"] == "Meena Devi"
    assert profile["caregiver_phone"] == "9000000001"

    for phrase, language in [
        ("I took my medicine", "en"),
        ("मेरी दवाओं की सूची पढ़ें", "hi"),
        ("నా మందుల జాబితా చదవండి", "te"),
    ]:
        response = client.post("/api/voice/query", headers=patient_headers,
                               json={"transcript": phrase, "language": language})
        assert response.status_code == 200, response.text
        assert response.json()["intent"].startswith("medication_")

    assert isinstance(get_notifier(), InAppNotifier)
    monkeypatch.setenv("REMINDER_NOTIFIER", "sms_webhook")
    monkeypatch.setenv("REMINDER_WEBHOOK_URL", "http://localhost.invalid/hook")
    assert isinstance(get_notifier(), WebhookNotifier)
    assert get_notifier().tested is False


def test_admin_adherence_summary_contains_counts_only():
    admin_headers = _login("admin", "adminpassword123")
    summary = client.get("/api/admin/adherence-summary", headers=admin_headers)
    assert summary.status_code == 200
    assert set(summary.json()) == {"missed_dose_events", "patients_with_missed_doses"}
    assert all(isinstance(value, int) for value in summary.json().values())
    patient_headers = _new_patient_headers()
    assert client.get("/api/admin/adherence-summary", headers=patient_headers).status_code == 403
