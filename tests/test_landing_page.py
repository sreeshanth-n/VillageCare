from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def test_landing_page_hindi_copy_is_clean_and_every_translation_key_exists():
    page = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    translations = (ROOT / "app" / "static" / "js" / "landing_i18n.js").read_text(encoding="utf-8")
    assert "à¤" not in page and "Ã" not in page and "\ufffd" not in page
    assert "हिंदी" in page and "తెలుగు" in page and "தமிழ்" in page
    keys = set(re.findall(r'data-i18n(?:-placeholder)?="(landing_[a-z_]+)"', page))
    assert keys
    for key in keys:
        assert re.search(rf"\b{re.escape(key)}\s*:", translations), key


def test_landing_login_is_single_common_form_without_prefilled_credentials():
    page = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    assert 'value="patient1"' not in page
    assert 'value="password123"' not in page
    assert '"admin1"' not in page
    assert 'id="tab-patient"' not in page
    assert 'id="tab-worker"' not in page
    assert 'id="tab-admin"' not in page
    assert 'id="landing-login-form"' in page
    assert 'res.role === "patient"' in page
    assert 'res.role === "healthcare_worker"' in page
    assert 'res.role === "admin"' in page
    assert "Rural Health Portal" not in page
    assert 'data-lucide="heart"' in page


def test_portals_use_clean_heart_logo_stop_controls_and_indian_voice_settings():
    for rel in ("app/static/patient.html", "app/static/worker.html", "app/static/admin.html"):
        html = (ROOT / rel).read_text(encoding="utf-8")
        assert 'data-lucide="heart"' in html
        assert "<svg class=\"brand-mark\"" not in html

    patient_html = (ROOT / "app" / "static" / "patient.html").read_text(encoding="utf-8")
    worker_html = (ROOT / "app" / "static" / "worker.html").read_text(encoding="utf-8")
    assert 'id="patient-voice-select"' in patient_html
    assert 'id="patient-voice-stop-btn"' in patient_html
    assert 'id="patient-speech-rate"' in patient_html
    assert 'min="0.75"' in patient_html and 'max="1.5"' in patient_html
    assert 'class="btn btn-outline touch-target voice-speed' not in patient_html
    assert 'id="voice-chat-thread"' in patient_html
    assert 'id="voice-new-chat"' in patient_html
    assert 'id="topbar-reminder-bell"' in patient_html
    assert 'setTextScale(\'xlarge\')' in patient_html
    assert 'data-i18n="facility_default_location_label"' in patient_html
    assert 'data-lucide="lungs"' not in patient_html
    assert 'id="rem-timing"' not in patient_html
    assert 'id="rem-duration"' not in patient_html
    assert 'id="rem-med-name"' in patient_html
    assert 'id="worker-voice-select"' in worker_html
    assert 'id="worker-voice-stop-btn"' in worker_html
    assert 'id="worker-speech-rate"' in worker_html
    assert 'id="worker-topbar-reminder-bell"' in worker_html
