import base64
import io
import json
import wave
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.services import sarvam_tts_service, vision_ocr

client = TestClient(app)
ROOT = Path(__file__).resolve().parent.parent


def _register_and_login(prefix: str = "vv", role: str = "patient") -> tuple[str, dict[str, str]]:
    import uuid
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": f"Test {uname}",
            "username": uname,
            "password": "Password123!",
            "role": "patient",
            "preferred_language": "en",
            "village": "Rampur",
        },
    )
    assert res.status_code == 200, res.text
    return uname, {"Authorization": f"Bearer {res.json()['access_token']}"}


def _admin_headers() -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": "admin", "password": "adminpassword123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _png_bytes(width: int = 320, height: int = 180) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (width, height), (245, 245, 240)).save(buf, format="PNG")
    return buf.getvalue()


def _wav_bytes(frames: int = 400) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x01\x00" * frames)
    return buf.getvalue()


def test_openai_direct_vision_payload_correction_and_reminder_block(monkeypatch):
    secret = "sk-test-openai-vision-never-leak"
    monkeypatch.setenv("VISION_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", secret)
    monkeypatch.setenv("OPENAI_VISION_MODEL", "gpt-4o-mini")

    captured = {}

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "patient_name": "Raju",
                                    "prescription_date": "2026-12-10",
                                    "doctor_details": "Dr. Meena Rao",
                                    "facility_details": "PHC Shamshabad",
                                    "diagnosis": "Viral fever",
                                    "medicines": [
                                        {
                                            "medicine_name": "Paracetamol",
                                            "strength": "500mg",
                                            "form": "Tablet",
                                            "dosage": "1 tablet",
                                            "frequency": "Twice daily",
                                            "duration": "3 days",
                                            "duration_days": 3,
                                            "route": "Oral",
                                            "timing_instructions": "Morning and night",
                                            "food_instructions": "After food",
                                            "other_directions": "Take with warm water",
                                            "readability_status": "clear",
                                            "exact_text_observed": "Tab Paracetamol 500mg BD x 3d",
                                            "interpreted_value": "Paracetamol 500mg twice daily for 3 days",
                                            "uncertainty_reason": None,
                                            "requires_verification": False,
                                        },
                                        {
                                            "medicine_name": "Amox[?]",
                                            "strength": None,
                                            "form": "Capsule",
                                            "dosage": None,
                                            "frequency": "Twice daily",
                                            "duration": "5 days",
                                            "duration_days": 5,
                                            "route": "Oral",
                                            "timing_instructions": None,
                                            "food_instructions": None,
                                            "other_directions": None,
                                            "readability_status": "uncertain",
                                            "exact_text_observed": "Cap Amox?? ?? BD",
                                            "interpreted_value": "Possible Amoxicillin, strength unclear",
                                            "uncertainty_reason": "Strength is smudged and illegible.",
                                            "requires_verification": True,
                                        },
                                    ],
                                    "other_directions": ["Drink plenty of clean fluids"],
                                    "follow_up": "Return if fever persists after 3 days",
                                    "warnings": [],
                                    "unreadable": ["Bottom signature line unclear"],
                                    "document_uncertainty_summary": "One medicine strength is smudged.",
                                }
                            )
                        }
                    }
                ]
            }

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return FakeResp()

    monkeypatch.setattr(vision_ocr.requests, "post", fake_post)

    _, p_headers = _register_and_login("patvision")
    up = client.post(
        "/api/documents/upload",
        headers=p_headers,
        data={"title": "Fever Rx", "document_type": "prescription"},
        files={"file": ("rx.png", _png_bytes(), "image/png")},
    )
    assert up.status_code == 200, up.text
    doc_id = up.json()["document_id"]

    # Consent is required for direct OpenAI Vision analysis endpoint
    no_consent = client.post(f"/api/documents/{doc_id}/analyze-vision?vision_consent=false", headers=p_headers)
    assert no_consent.status_code == 400

    vision_res = client.post(f"/api/documents/{doc_id}/analyze-vision?vision_consent=true", headers=p_headers)
    assert vision_res.status_code == 200, vision_res.text
    vbody = vision_res.json()
    assert secret not in vision_res.text
    assert vbody["requires_unclear_confirmation"] is True
    assert captured["json"]["model"] == "gpt-4o-mini"
    assert captured["json"]["messages"][0]["role"] == "system"
    user_parts = captured["json"]["messages"][1]["content"]
    assert user_parts[1]["image_url"]["detail"] == "high"
    assert user_parts[1]["image_url"]["url"].startswith("data:image/png;base64,")

    # Save confirmation + correction history
    reviewed = "Tab Paracetamol 500mg BD for 3 days\nCap Amoxicillin [uncertain strength] BD for 5 days"
    save = client.put(
        f"/api/ocr/correct/{doc_id}",
        headers=p_headers,
        json={"corrected_text": reviewed, "confirm_unclear_fields": True},
    )
    assert save.status_code == 200, save.text
    doc_details = client.get(f"/api/documents/{doc_id}", headers=p_headers)
    assert doc_details.status_code == 200
    assert doc_details.json()["ocr_result"]["verified_by_role"] == "patient"
    assert len(doc_details.json()["ocr_result"]["correction_history"]) >= 1

    # Uncertain medicine must NEVER enter reminder preview or creation
    proc = client.post(
        f"/api/ai/process/{doc_id}",
        headers=p_headers,
        json={"text": reviewed},
    )
    assert proc.status_code == 200, proc.text
    rem_preview = client.get(f"/api/reminders/from-document/{doc_id}", headers=p_headers)
    assert rem_preview.status_code == 200
    preview_names = [m["name"].lower() for m in rem_preview.json()["medicines"]]
    assert all("uncertain" not in name and "?" not in name for name in preview_names)


def test_sarvam_4_language_speakers_and_custom_persona(monkeypatch):
    sarvam_tts_service.clear_guide_audio_cache()
    _, headers = _register_and_login("ttsuser")
    monkeypatch.setenv("SARVAM_API_KEY", "sk_fake_sarvam_999")
    monkeypatch.setenv("SARVAM_TTS_ENABLED", "true")
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")

    status_res = client.get("/api/voice/tts/status", headers=headers)
    assert status_res.status_code == 200
    st = status_res.json()
    assert set(st["speakers_by_language"].keys()) == {"en-IN", "hi-IN", "te-IN", "ta-IN"}
    assert st["speakers"]["ta-IN"] == "vijay_ta_narration"

    wav = base64.b64encode(_wav_bytes()).decode("ascii")
    calls = []

    class FakeSarvamResp:
        status_code = 200

        def json(self):
            return {"request_id": "req_9", "audios": [wav]}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(json)
        return FakeSarvamResp()

    monkeypatch.setattr(sarvam_tts_service.requests, "post", fake_post)

    # Valid custom Tamil speaker persona works
    ok_res = client.post(
        "/api/voice/tts",
        headers=headers,
        json={"text": "வணக்கம்", "language": "ta-IN", "pace": 1.0, "speaker": "gokul_ta_narration"},
    )
    assert ok_res.status_code == 200
    assert calls[-1]["speaker"] == "gokul_ta_narration"
    assert calls[-1]["language_code"] == "ta-IN"

    # Cross-language or invalid speaker rejected with 400
    bad_res = client.post(
        "/api/voice/tts",
        headers=headers,
        json={"text": "வணக்கம்", "language": "ta-IN", "pace": 1.0, "speaker": "simran_en_customer"},
    )
    assert bad_res.status_code == 400
    assert bad_res.json()["code"] == "invalid_speaker"


def test_admin_dead_buttons_removed_and_user_delete():
    admin_html = (ROOT / "app" / "static" / "admin.html").read_text(encoding="utf-8")
    assert "switchAdminView('assignments')" not in admin_html
    assert "switchAdminView('monitoring')" not in admin_html

    uname, _ = _register_and_login("todelete")
    adm = _admin_headers()
    patients = client.get("/api/admin/patients", headers=adm).json()
    target = next((p for p in patients if p["username"] == uname), None)
    assert target is not None

    # Cannot delete admin self
    me = client.get("/api/auth/me", headers=adm).json()
    assert client.delete(f"/api/admin/users/{me['user_id']}", headers=adm).status_code == 400

    # Delete regular patient user
    del_res = client.delete(f"/api/admin/users/{target['user_id']}", headers=adm)
    assert del_res.status_code == 200, del_res.text
    patients_after = client.get("/api/admin/patients", headers=adm).json()
    assert all(p["username"] != uname for p in patients_after)
