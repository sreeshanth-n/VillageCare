import json
import os
import subprocess
import uuid
from datetime import date, datetime, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
import requests

from app import database as database_mod
from app.database import SessionLocal
from app.main import app
from app.models import (
    CaregiverAlert,
    DoseEvent,
    HealthcareContent,
    HealthcareWorker,
    MedicalDocument,
    MedicationSchedule,
    OCRResult,
    PasswordResetRequest,
    Patient,
    TranslatedMedicalInformation,
    User,
)
from app.services import ai_service, openai_service, reminder_scheduler

client = TestClient(app)


def _login(username, password="password123"):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _new_patient_headers(preferred_language="en", assigned_worker_username="worker1"):
    username = f"vc_fin_{uuid.uuid4().hex[:10]}"
    resp = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "testpass123",
            "full_name": "Final Completion Patient",
            "role": "patient",
            "preferred_language": preferred_language,
        },
    )
    assert resp.status_code == 200, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        worker_user = db.query(User).filter(User.username == assigned_worker_username).first()
        if user and user.patient_profile and worker_user and worker_user.worker_profile:
            user.patient_profile.assigned_worker_id = worker_user.worker_profile.id
            user.patient_profile.preferred_language = preferred_language
            db.commit()
    finally:
        db.close()
    return headers, username


def test_structured_nlp_for_discharge_summary_and_lab_report():
    discharge_text = (
        "Hospital: City Rural Hospital\n"
        "Doctor: Dr. Priya Sharma\n"
        "Discharge Date: 10/12/2026\n"
        "Patient complained of fever, weakness and dizziness for 3 days.\n"
        "Diagnosis: Viral fever with dehydration\n"
        "Vitals / Labs: BP 118/76 mmHg, Hb 11.4 g/dL, SpO2 98%\n"
        "Tab Paracetamol 500mg 1-0-1 x 5 days after food\n"
        "ORS 1 sachet twice daily after loose stool\n"
        "Follow-up: 18/12/2026\n"
    )
    result = ai_service.process_prescription_with_ai(
        discharge_text,
        document_id=101,
        document_type="discharge_summary",
    )
    assert result["document_type"] == "discharge_summary"
    assert "Priya Sharma" in (result["doctor_info"].get("doctor_name") or "")
    assert "City Rural Hospital" in (result["doctor_info"].get("hospital_name") or "")
    assert result["doctor_info"].get("follow_up_date") == "18/12/2026"
    assert any("fever" in s.lower() for s in result["symptoms"])
    assert any("bp" in lab["test"].lower() and "118/76" in lab["value"] for lab in result["lab_findings"])
    med_names = [m["name"].lower() for m in result["medicines"]]
    assert any("paracetamol" in name for name in med_names)

    lab_only = ai_service.process_prescription_with_ai(
        "Doctor: Dr. Rao\nHb: 10.2 g/dL\nFBS: 110 mg/dL\n",
        document_id=102,
        document_type="lab_report",
    )
    assert lab_only["document_type"] == "lab_report"
    assert len(lab_only["lab_findings"]) >= 2
    assert lab_only["medicines"] == []


def test_ocr_low_confidence_flags_uncertain_warning():
    headers, username = _new_patient_headers()
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        doc = MedicalDocument(
            patient_id=user.patient_profile.id,
            uploaded_by_user_id=user.id,
            title="Blurry Note",
            document_type="prescription",
            file_name="blurry.png",
            file_path="blurry.png",
            status="processed",
        )
        db.add(doc)
        db.flush()
        ocr = OCRResult(
            document_id=doc.id,
            raw_text="Tab ??? 500mg",
            corrected_text="Tab ??? 500mg",
            confidence_score=0.52,
            language_detected="en",
            is_verified=False,
        )
        db.add(ocr)
        db.commit()
        doc_id = doc.id
    finally:
        db.close()

    resp = client.get(f"/api/ocr/result/{doc_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["is_unclear"] is True
    assert payload["warning"]


def test_openai_optional_status_and_safe_error_telemetry():
    with patch.dict(os.environ, {"OPENAI_API_KEY": ""}, clear=False):
        openai_service._LAST_OPENAI_ERROR = None
        openai_service.simplify_reviewed_prescription("Tab Paracetamol 500mg", [], "en")
        status_info = openai_service.openai_status()
        assert status_info["configured"] is False
        assert status_info["last_error"] == "missing_api_key"
        assert "sk-" not in json.dumps(status_info)

    with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test-secret-do-not-leak"}, clear=False):
        with patch("app.services.openai_service.requests.post", side_effect=requests.Timeout("timed out")):
            out = openai_service.answer_health_chatbot("What is fever?")
            assert out is None
            status_info = openai_service.openai_status()
            assert status_info["configured"] is True
            assert status_info["last_error"] == "timeout"
            assert "sk-test-secret" not in json.dumps(status_info)


def test_voice_commands_all_four_languages_and_config():
    headers, _ = _new_patient_headers(preferred_language="ta")
    cfg = client.get("/api/voice/config", headers=headers)
    assert cfg.status_code == 200, cfg.text
    cfg_data = cfg.json()
    assert cfg_data["stt_provider"] == "browser_web_speech_api"
    assert cfg_data["tts_provider"] == "browser_speech_synthesis"

    created = client.post(
        "/api/reminders",
        headers=headers,
        json={
            "medicine_name": "Metformin",
            "dosage": "500 mg",
            "frequency": "once daily",
            "timing": "After food",
            "start_date": str(date.today()),
            "duration_days": 3,
            "reminder_time": "08:00 AM",
        },
    )
    assert created.status_code == 200, created.text

    for lang, prompt, expected_word in (
        ("en", "which medicine is next", "Metformin"),
        ("hi", "अगली दवा कौन सी है", "Metformin"),
        ("te", "నా తదుపరి మందు ఏది", "Metformin"),
        ("ta", "அடுத்த மருந்து எது", "Metformin"),
    ):
        resp = client.post(
            "/api/voice/query",
            headers=headers,
            json={"transcript": prompt, "language": lang},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["answer_language"] == lang
        assert expected_word in data["answer_text"]
        assert "notice" not in data


def test_caregiver_consent_gating_acknowledgement_and_capabilities():
    headers, username = _new_patient_headers()
    other_headers, _ = _new_patient_headers()

    prof = client.get("/api/patient/profile", headers=headers).json()
    assert prof["caregiver_consent"] is False

    upd = client.put(
        "/api/patient/profile",
        headers=headers,
        json={
            "caregiver_name": "Suresh",
            "caregiver_phone": "9876500001",
            "caregiver_consent": True,
        },
    )
    assert upd.status_code == 200, upd.text
    assert client.get("/api/patient/profile", headers=headers).json()["caregiver_consent"] is True

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        patient = user.patient_profile
        today_ist_dt = datetime.utcnow() + timedelta(hours=5, minutes=30)
        past_due_ist = (today_ist_dt - timedelta(minutes=60)).replace(second=0, microsecond=0)
        due_str = past_due_ist.strftime("%H:%M")

        sched = MedicationSchedule(
            patient_id=patient.id,
            medicine_name="Amoxicillin",
            dosage="500 mg",
            frequency="twice daily",
            timing="After food",
            start_date=str(past_due_ist.date()),
            end_date=str(past_due_ist.date() + timedelta(days=2)),
            reminder_time=due_str,
            status="active",
            created_at=past_due_ist - timedelta(hours=6, minutes=30),
        )
        db.add(sched)
        db.flush()
        due_utc = past_due_ist - timedelta(hours=5, minutes=30)
        event = DoseEvent(
            schedule_id=sched.id,
            patient_id=patient.id,
            due_at_utc=due_utc,
            status="due",
        )
        db.add(event)
        db.commit()

        from app.services.reminder_notifier import WebhookNotifier

        # Consent False -> WebhookNotifier.notify must NOT fire when overdue dose becomes missed
        patient.caregiver_consent = False
        db.commit()
        webhook = WebhookNotifier("http://127.0.0.1:9999/hook")
        with patch("app.services.reminder_notifier.get_notifier", return_value=webhook):
            with patch.object(WebhookNotifier, "notify") as mock_notify:
                reminder_scheduler.run_reminder_tick(db, grace_minutes=30)
                mock_notify.assert_not_called()

        # Re-open event and set Consent True -> WebhookNotifier.notify fires
        alert_existing = db.query(CaregiverAlert).filter(CaregiverAlert.event_id == event.id).first()
        if alert_existing:
            db.delete(alert_existing)
        event.status = "due"
        patient.caregiver_consent = True
        db.commit()
        with patch("app.services.reminder_notifier.get_notifier", return_value=webhook):
            with patch.object(WebhookNotifier, "notify") as mock_notify:
                reminder_scheduler.run_reminder_tick(db, grace_minutes=30)
                assert mock_notify.call_count == 1
        alert = db.query(CaregiverAlert).filter(CaregiverAlert.event_id == event.id).first()
        assert alert is not None
        alert_id = alert.id
    finally:
        db.close()

    alerts_list = client.get("/api/reminders/caregiver-alerts", headers=headers)
    assert alerts_list.status_code == 200, alerts_list.text
    assert any(item["id"] == alert_id for item in alerts_list.json())

    forb = client.post(f"/api/reminders/caregiver-alerts/{alert_id}/acknowledge", headers=other_headers)
    assert forb.status_code == 403

    ack = client.post(f"/api/reminders/caregiver-alerts/{alert_id}/acknowledge", headers=headers)
    assert ack.status_code == 200, ack.text
    assert ack.json()["acknowledged_at"] is not None

    caps = client.get("/api/reminders/notification-capabilities", headers=headers)
    assert caps.status_code == 200, caps.text
    cap_data = caps.json()
    assert cap_data["caregiver_consent_required"] is True
    assert "limitations" in cap_data


def test_multilingual_recommendations_from_discharge_summary_and_worker_share():
    headers, username = _new_patient_headers(preferred_language="te")
    other_headers, _ = _new_patient_headers()
    worker_headers = _login("worker1")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        patient_id = user.patient_profile.id
        doc = MedicalDocument(
            patient_id=patient_id,
            uploaded_by_user_id=user.id,
            title="Hospital Discharge",
            document_type="discharge_summary",
            file_name="discharge.png",
            file_path="discharge.png",
            status="processed",
        )
        db.add(doc)
        db.flush()
        ocr = OCRResult(
            document_id=doc.id,
            raw_text="Diagnosis: Hypertension. Follow-up on " + date.today().strftime("%d/%m/%Y"),
            corrected_text="Diagnosis: Hypertension. Follow-up on " + date.today().strftime("%d/%m/%Y"),
            confidence_score=0.92,
            is_verified=True,
        )
        db.add(ocr)
        db.add(
            TranslatedMedicalInformation(
                document_id=doc.id,
                extracted_medicines_json=json.dumps([{"name": "Amlodipine", "dosage": "5mg"}]),
                doctor_notes="Monitor blood pressure daily",
                warnings="Seek urgent help for chest pain",
                simplified_english="Continue daily blood pressure tablets.",
                simplified_hindi="रक्तचाप की दवा रोज़ लें।",
            )
        )
        guide = db.query(HealthcareContent).filter(HealthcareContent.is_active.is_(True)).first()
        assert guide is not None
        guide_id = guide.id
        db.commit()
    finally:
        db.close()

    rec = client.get("/api/healthcare/recommendations", headers=headers)
    assert rec.status_code == 200, rec.text
    rec_data = rec.json()
    assert rec_data["language"] == "te"
    assert rec_data["educational_disclaimer"]
    assert rec_data["reviewed_document_count"] >= 1
    assert any(c.get("is_educational_only") and c.get("title_te") for c in rec_data["recommendations"])

    share = client.post(
        f"/api/worker/patients/{patient_id}/share-guide",
        headers=worker_headers,
        json={"content_id": guide_id, "note": "Please read before next visit."},
    )
    assert share.status_code == 200, share.text

    forb_share = client.post(
        f"/api/worker/patients/{patient_id}/share-guide",
        headers=other_headers,
        json={"content_id": guide_id, "note": "x"},
    )
    assert forb_share.status_code == 403

    shared_list = client.get("/api/healthcare/shared-guides", headers=headers)
    assert shared_list.status_code == 200, shared_list.text
    assert any(g["content_id"] == guide_id for g in shared_list.json()["shared_guides"])


def test_postgres_ddl_boolean_compatibility():
    executed_sql = []

    class FakeConn:
        def execute(self, stmt):
            executed_sql.append(str(stmt))

    class FakeDialect:
        name = "postgresql"

    class FakeEngine:
        dialect = FakeDialect()

        def begin(self):
            class Ctx:
                def __enter__(self_ctx):
                    return FakeConn()

                def __exit__(self_ctx, exc_type, exc, tb):
                    return False

            return Ctx()

    class FakeInspector:
        def get_table_names(self):
            return ["facilities", "patients"]

        def get_columns(self, table):
            return []

    with patch.object(database_mod, "engine", FakeEngine()), patch.object(
        database_mod, "inspect", return_value=FakeInspector()
    ):
        database_mod.add_safe_columns()
    ddl = "\n".join(executed_sql)
    assert "facilities ADD COLUMN verified BOOLEAN NOT NULL DEFAULT true" in ddl
    assert "patients ADD COLUMN caregiver_consent BOOLEAN NOT NULL DEFAULT false" in ddl
    assert "DEFAULT 1" not in ddl and "DEFAULT 0" not in ddl


def test_i18n_dictionary_all_four_languages_complete():
    script = (
        "const fs = require('fs');"
        "const code = fs.readFileSync('app/static/js/i18n.js', 'utf8');"
        "const fn = new Function('window', 'document', 'localStorage', code + '; return I18N_DICTIONARY;');"
        "const d = fn("
        "  {addEventListener:()=>{}},"
        "  {addEventListener:()=>{},documentElement:{setAttribute:()=>{},style:{setProperty:()=>{}}},querySelectorAll:()=>[],getElementById:()=>null},"
        "  {getItem:()=>null,setItem:()=>{}}"
        ");"
        "const requiredKeys = ["
        "  'caregiver_consent_label','caregiver_alerts_heading','acknowledge_alert','alert_acknowledged',"
        "  'notification_capabilities_note','doc_structured_details','doc_symptoms_label','doc_doctor_label',"
        "  'doc_labs_label','shared_guides_heading','recommendations_educational_note',"
        "  'worker_share_guide_heading','worker_share_guide_btn','worker_guide_note_placeholder','worker_shared_success',"
        "  'forgot_password_link','forgot_password_title','forgot_reason_label','forgot_submit_btn',"
        "  'reset_code_label','reset_new_password_label','reset_set_password_btn','admin_assign_title',"
        "  'admin_assign_btn','admin_unassign_btn','admin_assigned_worker_col','admin_reset_requests_title',"
        "  'admin_reset_approve','admin_reset_reject','worker_assigned_patients_title','worker_assigned_patients_subtitle'"
        "];"
        "const missing = {};"
        "for (const lang of ['en','hi','te','ta']) {"
        "  missing[lang] = requiredKeys.filter(k => !d[lang][k]);"
        "}"
        "console.log(JSON.stringify(missing));"
    )
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    missing = json.loads(proc.stdout)
    assert missing == {"en": [], "hi": [], "te": [], "ta": []}, f"Missing translations: {missing}"


def test_offline_yellow_banner_hidden_rule_present():
    from pathlib import Path
    css = Path("app/static/css/style.css").read_text(encoding="utf-8")
    assert ".pwa-offline-banner[hidden]" in css
    assert "display: none !important" in css.split(".pwa-offline-banner[hidden]", 1)[1].split("}", 1)[0]


def test_admin_patient_worker_assignment_and_isolation():
    admin_headers = _login("admin", "adminpassword123")
    worker1_headers = _login("worker1")

    # Create a second worker and a fresh unassigned patient
    worker2_username = f"hw2_{uuid.uuid4().hex[:8]}"
    w2_resp = client.post(
        "/api/admin/users",
        headers=admin_headers,
        json={
            "username": worker2_username,
            "password": "password123",
            "full_name": "Second Worker",
            "role": "healthcare_worker",
        },
    )
    assert w2_resp.status_code == 200, w2_resp.text
    worker2_id = w2_resp.json()["profile_id"]
    worker2_headers = _login(worker2_username)

    pat_username = f"unassigned_{uuid.uuid4().hex[:8]}"
    p_resp = client.post(
        "/api/auth/register",
        json={"username": pat_username, "password": "password123", "full_name": "Assign Test Patient", "role": "patient"},
    )
    assert p_resp.status_code == 200, p_resp.text
    patient_id = p_resp.json()["profile_id"]
    patient_headers = _login(pat_username)

    workers = client.get("/api/admin/workers", headers=admin_headers).json()
    worker1_id = next(w["id"] for w in workers if w["username"] == "worker1")

    # Non-admin cannot assign
    forb = client.put(f"/api/admin/patients/{patient_id}/assign", headers=patient_headers, json={"worker_id": worker1_id})
    assert forb.status_code == 403

    # Neither worker can access unassigned patient
    assert client.get(f"/api/worker/patient/{patient_id}", headers=worker1_headers).status_code == 403

    # Admin assigns to worker1
    res = client.put(f"/api/admin/patients/{patient_id}/assign", headers=admin_headers, json={"worker_id": worker1_id})
    assert res.status_code == 200, res.text
    assert res.json()["assigned_worker_id"] == worker1_id

    # Duplicate same assignment prevented cleanly (409)
    dup = client.put(f"/api/admin/patients/{patient_id}/assign", headers=admin_headers, json={"worker_id": worker1_id})
    assert dup.status_code == 409

    # Worker1 sees patient; Worker2 cannot
    assert any(p["id"] == patient_id for p in client.get("/api/worker/patients", headers=worker1_headers).json())
    assert client.get(f"/api/worker/patient/{patient_id}", headers=worker1_headers).status_code == 200
    assert client.get(f"/api/worker/patient/{patient_id}", headers=worker2_headers).status_code == 403

    # Admin reassigns to worker2 -> worker1 loses access, worker2 gains access
    re_res = client.put(f"/api/admin/patients/{patient_id}/assign", headers=admin_headers, json={"worker_id": worker2_id})
    assert re_res.status_code == 200, re_res.text
    assert client.get(f"/api/worker/patient/{patient_id}", headers=worker1_headers).status_code == 403
    assert client.get(f"/api/worker/patient/{patient_id}", headers=worker2_headers).status_code == 200

    # Admin removes assignment
    rem = client.put(f"/api/admin/patients/{patient_id}/assign", headers=admin_headers, json={"worker_id": None})
    assert rem.status_code == 200, rem.text
    assert rem.json()["assigned_worker_id"] is None
    assert client.put(f"/api/admin/patients/{patient_id}/assign", headers=admin_headers, json={"worker_id": None}).status_code == 400


def test_password_reset_request_approve_complete_and_reject_workflow():
    admin_headers = _login("admin", "adminpassword123")
    username = f"resetusr_{uuid.uuid4().hex[:8]}"
    client.post(
        "/api/auth/register",
        json={"username": username, "password": "oldpassword123", "full_name": "Reset User", "role": "patient"},
    )
    user_headers = _login(username, "oldpassword123")

    # Submit forgot-password request
    fp = client.post("/api/auth/forgot-password", json={"username": username, "reason": "Lost phone"})
    assert fp.status_code == 200, fp.text

    # Non-admin cannot view or approve requests
    assert client.get("/api/admin/password-reset-requests", headers=user_headers).status_code == 403

    # Admin lists pending requests (never exposes password or token hash)
    reqs = client.get("/api/admin/password-reset-requests?status_filter=pending", headers=admin_headers).json()
    match = next(r for r in reqs if r["username"] == username)
    assert "password" not in json.dumps(match).lower()
    assert "reset_token_hash" not in match

    # Cannot complete reset before approval
    early = client.post("/api/auth/reset-password", json={"username": username, "reset_code": "WRONG1234", "new_password": "newpassword123"})
    assert early.status_code == 400

    # Admin approves request -> returns single-use reset code, DB stores hash only
    app_resp = client.post(f"/api/admin/password-reset-requests/{match['id']}/approve", headers=admin_headers, json={})
    assert app_resp.status_code == 200, app_resp.text
    reset_code = app_resp.json()["reset_code"]
    assert len(reset_code) >= 8

    db = SessionLocal()
    try:
        row = db.query(PasswordResetRequest).filter(PasswordResetRequest.id == match["id"]).first()
        assert row.status == "approved"
        assert row.reset_token_hash and row.reset_token_hash != reset_code
    finally:
        db.close()

    # Wrong code fails
    bad = client.post("/api/auth/reset-password", json={"username": username, "reset_code": "INVALID00", "new_password": "newpassword123"})
    assert bad.status_code == 400

    # Valid code resets password cleanly
    ok = client.post("/api/auth/reset-password", json={"username": username, "reset_code": reset_code, "new_password": "newpassword123"})
    assert ok.status_code == 200, ok.text

    # Code cannot be reused
    reuse = client.post("/api/auth/reset-password", json={"username": username, "reset_code": reset_code, "new_password": "anotherpassword"})
    assert reuse.status_code == 400

    # Old password fails, new password works
    assert client.post("/api/auth/login", json={"username": username, "password": "oldpassword123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": username, "password": "newpassword123"}).status_code == 200

    # Reject workflow
    client.post("/api/auth/forgot-password", json={"username": username, "reason": "Second test"})
    reqs2 = client.get("/api/admin/password-reset-requests?status_filter=pending", headers=admin_headers).json()
    req2 = next(r for r in reqs2 if r["username"] == username)
    rej = client.post(f"/api/admin/password-reset-requests/{req2['id']}/reject", headers=admin_headers, json={"admin_note": "Not verified"})
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

