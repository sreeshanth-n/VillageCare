from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]


def _login(username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_all_three_portals_render_and_include_redesign_structure():
    patient_html = client.get("/patient").text
    assert 'id="dash-welcome-name"' in patient_html
    assert 'id="patient-next-medicine-card"' in patient_html
    assert 'data-i18n="tile_scan_prescription"' in patient_html
    assert 'data-i18n="tile_ask_voice"' in patient_html
    assert 'data-i18n="tile_feel_sick"' in patient_html
    assert 'data-i18n="tile_my_medicines"' in patient_html
    assert 'data-i18n="call_ambulance_108"' in patient_html
    assert 'id="dash-recent-docs-list"' in patient_html
    assert 'id="patient-recommendations"' in patient_html
    assert 'id="past-medicines-section"' in patient_html
    assert 'id="prescription-target-language"' in patient_html
    assert 'id="guide-topics-grid"' in patient_html
    assert 'id="patient-mobile-bottom-nav"' in patient_html
    assert 'id="patient-mobile-more-sheet"' in patient_html
    assert (
        patient_html.index('id="patient-next-medicine-card"')
        < patient_html.index('data-i18n="call_ambulance_108"')
        < patient_html.index('id="dash-recent-docs-list"')
        < patient_html.index('id="patient-recommendations"')
    )

    worker_html = client.get("/worker").text
    assert 'grid grid-cols-2 lg:grid-cols-4' in worker_html
    assert 'id="stat-worker-patients"' in worker_html
    assert "worker-recommendations-heading" not in worker_html
    assert "For you today" not in worker_html
    assert 'id="worker-trans-target-lang"' in worker_html
    for lang in ("en", "hi", "te", "ta"):
        assert f'<option value="{lang}"' in worker_html
    assert 'id="worker-mobile-bottom-nav"' in worker_html
    assert 'id="worker-mobile-more-sheet"' in worker_html

    admin_html = client.get("/admin").text
    assert "admin-portal" in admin_html
    assert "menu-toggle-btn" in admin_html
    assert "adm-lang-card-te" in admin_html
    assert "adm-lang-card-ta" in admin_html
    assert "admin-visual-analytics" in admin_html
    assert "admin-pipeline-chart" in admin_html
    assert "admin-distribution-chart" in admin_html
    assert "3.1 Patient Registration" not in admin_html

    theme_css = (ROOT / "app" / "static" / "css" / "theme.css").read_text(encoding="utf-8")
    for token in ("#0D3E6B", "#1976D2", "#2E8ECE", "#E3F0FF", "#F5F9FF", "#FAF7F0", "#D9C9A3", "#F4F1E4", "#D68A58", "#9C3B20"):
        assert token in theme_css
    assert "border-left: 4px" not in theme_css
    assert "border-left: 5px" not in theme_css

    # Global top-right language switcher removed from all 3 authenticated portals
    for html_text in (patient_html, worker_html, admin_html):
        assert "lang-switcher-pill" not in html_text
        assert "topbar-avatar-circle" in html_text
        assert "header-profile-dropdown" in html_text
        assert "header-woven-stripe" in html_text
        assert "hero-patient-family.svg" not in html_text
        assert "hero-worker-phc.svg" not in html_text
        assert "hero-admin-phc.svg" not in html_text

    landing_html = client.get("/").text
    assert "village-landscape" not in landing_html
    assert "hero-login-village.svg" not in landing_html
    assert "header-woven-stripe" in landing_html
    assert "lang-switcher-pill" in landing_html


def test_specific_fixes_text_and_i18n_contracts():
    i18n_text = (ROOT / "app" / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
    assert "These dates are estimates. Confirm them at your health centre." in i18n_text
    assert "Schedule needs current Ministry review" not in i18n_text
    assert "Voice not available on this phone." in i18n_text
    assert 'reminder_check_times: "Please check these times."' in i18n_text
    assert 'translate_to: "Translate to"' in i18n_text
    assert "3.1 Patient Registration" not in i18n_text
    assert "village Village Health" not in i18n_text

    guides_raw = (ROOT / "app" / "data" / "education_guides.json").read_text(encoding="utf-8")
    assert "Question:" not in guides_raw
    assert "village Village Health" not in guides_raw
    assert "How long have you felt this low energy?" not in guides_raw

    patient_js = (ROOT / "app" / "static" / "js" / "patient.js").read_text(encoding="utf-8")
    assert "hasScheduleTimingConflict" in patient_js
    assert "normalizeGuideCategoryKey" in patient_js
    assert "renderGuideTopicsGrid" in patient_js

    worker_js = (ROOT / "app" / "static" / "js" / "worker.js").read_text(encoding="utf-8")
    assert "loadWorkerPatientRecommendations" not in worker_js


def test_worker_translation_api_and_bedtime_suggested_time():
    from app.database import SessionLocal
    from app.models import MedicalDocument, OCRResult, TranslatedMedicalInformation

    patient_token = _login("patient1", "password123")
    headers = {"Authorization": f"Bearer {patient_token}"}

    # Verify documented suggested reminder time returns 09:00 PM for "At bedtime"
    db = SessionLocal()
    try:
        from app.models import Patient, User
        user = db.query(User).filter(User.username == "patient1").first()
        patient = db.query(Patient).filter(Patient.user_id == user.id).first()
        doc = MedicalDocument(
            patient_id=patient.id,
            uploaded_by_user_id=user.id,
            title="Bedtime Med Check",
            document_type="prescription",
            file_path="uploads/bedtime-check.png",
            file_name="bedtime-check.png",
            status="processed",
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        db.add(OCRResult(document_id=doc.id, raw_text="Tab Cetirizine 10mg At bedtime", corrected_text="Tab Cetirizine 10mg At bedtime", is_verified=True))
        db.add(TranslatedMedicalInformation(
            document_id=doc.id,
            extracted_medicines_json='[{"name": "Cetirizine", "dosage": "10 mg", "frequency": "At bedtime", "timing": "At bedtime"}]',
        ))
        db.commit()
        doc_id = doc.id
    finally:
        db.close()

    preview = client.get(f"/api/reminders/from-document/{doc_id}", headers=headers)
    assert preview.status_code == 200, preview.text
    meds = preview.json().get("medicines", [])
    assert meds and meds[0]["suggested_reminder_time"] == "09:00 PM"

    worker_token = _login("worker1", "password123")
    for lang in ("en", "hi", "te", "ta"):
        res = client.post(
            "/api/ai/quick-simplify",
            headers={"Authorization": f"Bearer {worker_token}"},
            json={
                "text": "Tab Paracetamol 500mg twice daily after food for 3 days.",
                "target_language": lang,
            },
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data.get("language_code") == lang
        assert (data.get("translated_text") or "").strip()
