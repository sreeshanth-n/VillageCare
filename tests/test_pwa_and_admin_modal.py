from pathlib import Path
import json
import re
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]


def test_pwa_manifest_icons_and_service_worker_served():
    manifest_res = client.get("/manifest.webmanifest")
    assert manifest_res.status_code == 200
    assert "application/manifest+json" in manifest_res.headers["content-type"]
    manifest = manifest_res.json()
    assert manifest["name"] == "VillageCare"
    assert manifest["short_name"] == "VillageCare"
    assert manifest["display"] == "standalone"
    assert manifest["theme_color"] == "#8A4A2E"
    assert manifest["background_color"] == "#EFE2CE"

    sizes = {icon["sizes"]: icon["src"] for icon in manifest["icons"]}
    assert "192x192" in sizes and "512x512" in sizes
    for expected_size, src in sizes.items():
        w, h = (int(x) for x in expected_size.split("x"))
        res = client.get(src)
        assert res.status_code == 200
        img_path = ROOT / "app" / src.lstrip("/")
        with Image.open(img_path) as img:
            assert img.size == (w, h)

    sw_res = client.get("/sw.js")
    assert sw_res.status_code == 200
    assert sw_res.headers.get("service-worker-allowed") == "/"
    sw_text = sw_res.text
    for sensitive in ("/api/auth/", "/api/patient/", "/api/documents/", "/api/reminders/", "/api/voice/", "/api/ai/"):
        assert sensitive in sw_text
    assert "/api/healthcare/content" in sw_text
    assert "/static/offline.html" in sw_text
    assert client.get("/static/offline.html").status_code == 200


def test_all_html_pages_include_manifest_and_pwa_script():
    for page_path in ("/", "/register", "/patient", "/worker", "/admin"):
        res = client.get(page_path)
        assert res.status_code == 200
        assert '<link rel="manifest" href="/manifest.webmanifest">' in res.text
        assert '/static/js/pwa.js' in res.text


def test_admin_guide_modal_has_fixed_overlay_styles_so_it_never_appears_at_bottom():
    style_css = (ROOT / "app" / "static" / "css" / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.modal-overlay\s*\{[^}]*display:\s*none;[^}]*position:\s*fixed;", style_css, re.S)
    assert re.search(r"\.modal-overlay\.active\s*\{[^}]*display:\s*flex;", style_css, re.S)
    assert ".modal-dialog {" in style_css


def test_no_auto_permission_prompts_on_page_load():
    patient_js = (ROOT / "app" / "static" / "js" / "patient.js").read_text(encoding="utf-8")
    dom_ready_block = patient_js.split("document.addEventListener(\"DOMContentLoaded\"")[1].split("});")[0]
    assert "getCurrentPosition" not in dom_ready_block
    assert "requestPermission" not in dom_ready_block
    assert "DEFAULT_HEALTH_CENTER_ORIGIN" not in patient_js
