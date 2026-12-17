"""Regression tests for corrupted UTF-8 repair, i18n completeness, portal bugs, and RBAC."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
client = TestClient(app)

MOJIBAKE_RE = re.compile(
    r"à¤|à¥|à¦|à¨|àª|à¬|à®|à°|à²|à´|â€|Ã|ðŸ|Â·|âœ|â†"
)


def _headers(username: str, password: str) -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _new_patient(preferred_language: str = "hi") -> tuple[dict, dict[str, str]]:
    username = f"bugfixpat{uuid.uuid4().hex[:8]}"
    res = client.post("/api/auth/register", json={
        "username": username,
        "password": "testpass123",
        "full_name": "Regression Test Patient",
        "role": "patient",
        "village": "Test Hamlet",
        "preferred_language": preferred_language,
    })
    assert res.status_code == 200, res.text
    data = res.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


def test_static_files_have_no_mojibake_and_utf8_headers():
    for path in STATIC.rglob("*"):
        if not path.is_file() or path.suffix not in {".html", ".js", ".css"}:
            continue
        if path.name == "lucide.min.js":
            continue
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"Unexpected UTF-8 BOM in {path.relative_to(STATIC)}"
        text = raw.decode("utf-8", errors="strict")
        bad_lines = [
            (idx, line.strip()[:100])
            for idx, line in enumerate(text.splitlines(), 1)
            if MOJIBAKE_RE.search(line)
        ]
        assert not bad_lines, f"Mojibake in {path.relative_to(STATIC)}: {bad_lines[:3]}"

    for route in ["/", "/patient", "/worker", "/admin"]:
        resp = client.get(route)
        assert resp.status_code == 200
        assert "utf-8" in resp.headers.get("content-type", "").lower()
        assert '<meta charset="UTF-8">' in resp.text or '<meta charset="utf-8">' in resp.text.lower()


def test_all_translation_json_packs_valid_utf8_and_clean():
    for path in (ROOT / "app" / "data").rglob("*.json"):
        raw = path.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"BOM in {path}"
        text = raw.decode("utf-8", errors="strict")
        assert not MOJIBAKE_RE.search(text), f"Mojibake in {path}"
        json.loads(text)


def test_i18n_dictionary_complete_clean_and_supports_rtl_in_node():
    if not shutil.which("node"):
        return
    script = r"""
const fs = require("fs");
global.localStorage = { getItem: () => "en", setItem: () => {} };
global.document = {
    addEventListener: () => {},
    body: null,
    documentElement: { lang: "en", dir: "ltr" }
};
global.window = { addEventListener: () => {}, dispatchEvent: () => {} };
(0, eval)(
    fs.readFileSync("app/static/js/i18n.js", "utf8") + "\n" +
    fs.readFileSync("app/static/js/landing_i18n.js", "utf8") + "\n" +
    "global._api = { I18N_DICTIONARY, t, isRtlLanguage, applyLanguageDirection, I18N_ENGLISH_TO_HINDI };"
);
const api = global._api;
const moji = /à¤|à¥|à¦|à¨|àª|à¬|à®|à°|à²|à´|â€|Ã|ðŸ|Â·|âœ|â†/;
for (const lang of ["en", "hi", "te", "ta"]) {
    for (const [k, v] of Object.entries(api.I18N_DICTIONARY[lang])) {
        if (moji.test(String(v))) throw new Error(`Mojibake in ${lang}.${k}: ${v}`);
    }
}
for (const htmlFile of ["index.html", "patient.html", "worker.html", "admin.html"]) {
    const html = fs.readFileSync("app/static/" + htmlFile, "utf8");
    const used = [...new Set([...html.matchAll(/data-i18n(?:-[a-z-]+)?="([^"]+)"/g)].map(m => m[1]))];
    for (const key of used) {
        for (const lang of ["en", "hi", "te", "ta"]) {
            if (!api.I18N_DICTIONARY[lang]?.[key]) {
                throw new Error(`Missing i18n key ${key} for ${lang} used in ${htmlFile}`);
            }
        }
    }
}
if (api.t("nonexistent_key_xyz") !== "") throw new Error("Raw key leaked from t()");
if (!api.isRtlLanguage("ur") || api.isRtlLanguage("hi")) throw new Error("RTL check failed");
const fakeEl = { attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } };
api.applyLanguageDirection(fakeEl, "ur");
if (fakeEl.attrs.dir !== "rtl" || fakeEl.attrs.lang !== "ur") throw new Error("applyLanguageDirection failed for Urdu");
if (!api.I18N_ENGLISH_TO_HINDI.has("Patient Portal")) throw new Error("Dynamic English->Hindi map missing post-load keys");
console.log("NODE_I18N_OK");
"""
    proc = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, f"Node i18n check failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}"
    assert "NODE_I18N_OK" in proc.stdout


def test_worker_login_redirect_and_portal_regressions_fixed():
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'res.role === "healthcare_worker"' in index_html

    worker_js = (STATIC / "js" / "worker.js").read_text(encoding="utf-8")
    assert "escapeHtml(" not in worker_js
    assert "fetchProtectedDocumentBlob" in worker_js
    assert "openProtectedDocumentFile" in worker_js
    assert "saveAndExplainWorkerPrescription" in worker_js

    worker_html = (STATIC / "worker.html").read_text(encoding="utf-8")
    assert "/static/img/sample.jpg" not in worker_html
    assert 'id="stat-worker-adherence">92%<' not in worker_html
    assert 'id="worker-dropdown-menu"' in worker_html
    assert 'id="worker-topbar-profile-btn"' in worker_html
    assert 'title="Toggle Menu"' not in worker_html
    for code in ("en", "hi", "te", "ta"):
        assert f'id="wlang-card-{code}"' in worker_html

    theme_css = (STATIC / "css" / "theme.css").read_text(encoding="utf-8")
    assert "data-tip" not in theme_css
    assert "ease-out" in theme_css and "scale(0.99)" in theme_css and "prefers-reduced-motion" in theme_css
    assert "border-top: 4px" not in theme_css
    assert "border-left: none" in theme_css

    patient_html = (STATIC / "patient.html").read_text(encoding="utf-8")
    assert "VA Cum Chatbot" not in patient_html
    assert "VillageCare Assistant" in patient_html

    ui_js = (STATIC / "js" / "ui_accessibility.js").read_text(encoding="utf-8")
    assert 'setAttribute("data-tip"' not in ui_js

    admin_html = (STATIC / "admin.html").read_text(encoding="utf-8")
    assert 'id="nav-content-mgmt"' in admin_html
    assert 'id="view-content-mgmt" class="dashboard-view space-y-6"' in admin_html
    assert 'id="guide-warning-hi"' in admin_html
    assert admin_html.count('value="maternal"') == 1

    admin_js = (STATIC / "js" / "admin.js").read_text(encoding="utf-8")
    assert 'document.getElementById("badge-admin-docs").innerText' not in admin_js


def test_hindi_telugu_urdu_utf8_api_responses():
    patient_headers = _headers("patient1", "password123")
    guides = client.get("/api/healthcare/content")
    assert guides.status_code == 200
    assert any("बुखार" in item["title_hi"] for item in guides.json())

    te = client.post("/api/voice/query", headers=patient_headers, json={
        "transcript": "నా మందుల జాబితా చదవండి",
        "language": "te",
    })
    assert te.status_code == 200, te.text
    assert te.json()["language"] == "te"
    assert not MOJIBAKE_RE.search(te.json()["answer_text"])

    ur = client.post("/api/voice/query", headers=patient_headers, json={
        "transcript": "مدد چاہیے",
        "language": "ur",
    })
    assert ur.status_code == 200, ur.text
    assert ur.json()["language"] == "ur"
    assert not MOJIBAKE_RE.search(ur.json()["answer_text"])


def test_facility_duplicate_returns_409_and_rbac_enforced():
    admin_headers = _headers("admin", "adminpassword123")
    _, patient_headers = _new_patient("en")
    suffix = uuid.uuid4().hex[:6]
    payload = {
        "name": f"Unique PHC {suffix}",
        "facility_type": "PHC",
        "district": f"District {suffix}",
        "locality": "Town A",
        "open_24x7": True,
        "services": ["general care"],
        "sample_data": False,
    }
    first = client.post("/api/healthcare/facilities", headers=admin_headers, json=payload)
    assert first.status_code == 201, first.text
    duplicate = client.post("/api/healthcare/facilities", headers=admin_headers, json=payload)
    assert duplicate.status_code == 409

    # RBAC checks
    assert client.get("/api/admin/stats", headers=patient_headers).status_code == 403
    assert client.get("/api/worker/dashboard", headers=patient_headers).status_code == 403
    assert client.get("/api/documents", headers=admin_headers).status_code == 403

    # Cleanup test facility
    client.delete(f"/api/healthcare/facilities/{first.json()['id']}", headers=admin_headers)


def test_language_preference_en_hi_te_ta_and_voice_responses():
    _, patient_headers = _new_patient("en")
    for code in ("en", "hi", "te", "ta"):
        res = client.put("/api/auth/language", headers=patient_headers, json={"preferred_language": code})
        assert res.status_code == 200, res.text
        assert res.json()["preferred_language"] == code

    te_voice = client.post("/api/voice/query", headers=patient_headers, json={"transcript": "hello", "language": "te"})
    assert te_voice.status_code == 200 and te_voice.json()["answer_language"] == "te"
    assert "నమస్కారం" in te_voice.json()["answer_text"]

    ta_voice = client.post("/api/voice/query", headers=patient_headers, json={"transcript": "hello", "language": "ta"})
    assert ta_voice.status_code == 200 and ta_voice.json()["answer_language"] == "ta"
    assert "வணக்கம்" in ta_voice.json()["answer_text"]

    worker_headers = _headers("worker1", "password123")
    original_worker_lang = client.get("/api/auth/me", headers=worker_headers).json()["preferred_language"]
    try:
        for code in ("en", "hi", "te", "ta"):
            put_res = client.put("/api/auth/language", headers=worker_headers, json={"preferred_language": code})
            assert put_res.status_code == 200
            me_res = client.get("/api/auth/me", headers=worker_headers)
            assert me_res.status_code == 200 and me_res.json()["preferred_language"] == code
    finally:
        client.put("/api/auth/language", headers=worker_headers, json={"preferred_language": original_worker_lang})


def test_ocr_wrapped_medicine_extraction_and_uncertain_never_guesses():
    from app.services.ai_service import extract_medicines_from_text

    sample = (
        "1. Tab Paracetamol 500mg\n"
        "(1-0-1 after food x 5 days)\n"
        "2. Tab Amoxicillin\n"
    )
    meds = extract_medicines_from_text(sample)
    assert len(meds) == 2
    assert meds[0]["name"] == "Paracetamol"
    assert meds[0]["dosage"] == "500mg"
    assert meds[0]["frequency"] == "Twice daily"
    assert meds[0]["timing"] == "After meals"
    assert meds[0]["duration"] == "5 days"
    # Second medicine has no dosage/frequency written -> must NOT invent values
    assert meds[1]["name"] == "Amoxicillin"
    assert meds[1]["dosage"] == "Not clear in document"
    assert meds[1]["frequency"] == "Not clear in document"
    assert meds[1]["confidence"] == "low"


def test_optional_chatgpt_service_fallback_and_fact_guard(monkeypatch):
    from app.services import openai_service

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert openai_service.is_openai_configured() is False
    assert openai_service.simplify_reviewed_prescription("Tab Paracetamol 500mg", [], "en") is None
    assert openai_service.answer_health_chatbot("Hello", "en") is None

    # Mock OpenAI enabled with fabricated dosage mismatch -> must be rejected safely
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-fake-key-never-real")

    class _FakeResp:
        status_code = 200
        def json(self):
            return {"choices": [{"message": {"content": "Take Paracetamol 1000mg four times daily"}}]}

    monkeypatch.setattr(openai_service.requests, "post", lambda *a, **kw: _FakeResp())
    assert openai_service.simplify_reviewed_prescription("Tab Paracetamol 500mg BD x3 days", [{"name": "Paracetamol"}], "en") is None

