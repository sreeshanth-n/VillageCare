from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)


def test_help_removed_and_find_health_center_moved_under_emergency():
    assert client.get("/help").status_code == 404
    assert client.get("/api/help/guide").status_code == 404

    for filename in ("patient.html", "worker.html", "admin.html"):
        html = (ROOT / "app" / "static" / filename).read_text(encoding="utf-8")
        assert "/help?role=" not in html

    patient_html = (ROOT / "app" / "static" / "patient.html").read_text(encoding="utf-8")
    assert 'id="view-help"' not in patient_html
    assert 'id="nav-facilities"' not in patient_html
    assert 'id="view-facilities"' not in patient_html
    emergency_start = patient_html.index('id="view-emergency"')
    emergency_end = patient_html.index("</main>", emergency_start)
    emergency_block = patient_html[emergency_start:emergency_end]
    assert 'id="emergency-find-health-center"' in emergency_block
    assert 'id="facility-directory-list"' in emergency_block
