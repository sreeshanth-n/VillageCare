import base64
import io
import wave
from pathlib import Path

from fastapi.testclient import TestClient
import requests

from app.main import app
from app.services import sarvam_tts_service


client = TestClient(app)


def _make_test_wav(num_frames: int = 800, sample_rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x01" * num_frames)
    return buf.getvalue()


def _patient_headers() -> dict[str, str]:
    res = client.post("/api/auth/login", json={"username": "patient1", "password": "password123"})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_env_and_gitignore_sarvam_setup():
    root = Path(__file__).resolve().parent.parent
    env_text = (root / ".env").read_text(encoding="utf-8")
    gitignore_text = (root / ".gitignore").read_text(encoding="utf-8")

    assert "SARVAM_API_KEY=" in env_text
    assert "SARVAM_TTS_ENABLED=true" in env_text
    assert "SARVAM_TTS_MODEL=bulbul:v4-flash" in env_text
    assert ".env" in [line.strip() for line in gitignore_text.splitlines()]


def test_tts_requires_auth_and_status_hides_secret(monkeypatch):
    sarvam_tts_service.clear_guide_audio_cache()
    assert client.post("/api/voice/tts", json={"text": "Hello", "language": "en-IN"}).status_code in (401, 403)
    assert client.get("/api/voice/tts/status").status_code in (401, 403)

    headers = _patient_headers()
    monkeypatch.setenv("SARVAM_API_KEY", "")
    st = client.get("/api/voice/tts/status", headers=headers)
    assert st.status_code == 200
    assert st.json()["configured"] is False
    assert st.json()["provider"] == "browser"
    assert st.json()["languages"] == ["en-IN", "hi-IN", "te-IN", "ta-IN"]

    fake_secret = "sk_test_super_secret_sarvam_999"
    monkeypatch.setenv("SARVAM_API_KEY", fake_secret)
    st2 = client.get("/api/voice/tts/status", headers=headers)
    assert st2.status_code == 200
    assert st2.json()["configured"] is True
    assert st2.json()["model"] == "bulbul:v4-flash"
    assert fake_secret not in st2.text


def test_tts_missing_key_returns_503_gracefully(monkeypatch):
    sarvam_tts_service.clear_guide_audio_cache()
    monkeypatch.setenv("SARVAM_API_KEY", "")
    headers = _patient_headers()
    res = client.post(
        "/api/voice/tts",
        headers=headers,
        json={"text": "Take medicine after meals.", "language": "en-IN", "pace": 1.0},
    )
    assert res.status_code == 503
    assert res.json()["code"] == "not_configured"


def test_tts_validation_limits_and_languages(monkeypatch):
    headers = _patient_headers()
    monkeypatch.setenv("SARVAM_API_KEY", "sk_fake_test_123")

    # Pace out of 0.75-1.5 range
    assert client.post("/api/voice/tts", headers=headers, json={"text": "Hello", "language": "en-IN", "pace": 0.5}).status_code == 422
    assert client.post("/api/voice/tts", headers=headers, json={"text": "Hello", "language": "en-IN", "pace": 1.8}).status_code == 422
    # Blank text
    assert client.post("/api/voice/tts", headers=headers, json={"text": "   ", "language": "en-IN", "pace": 1.0}).status_code == 422
    # Unsupported language
    bad_lang = client.post("/api/voice/tts", headers=headers, json={"text": "Bonjour", "language": "fr-FR", "pace": 1.0})
    assert bad_lang.status_code == 400
    assert bad_lang.json()["code"] == "unsupported_language"
    # Exceeds VillageCare maximum 5000 sanitized characters
    too_long = "word " * 1100
    res_long = client.post("/api/voice/tts", headers=headers, json={"text": too_long[:5400], "language": "en-IN", "pace": 1.0})
    assert res_long.status_code == 400
    assert res_long.json()["code"] == "text_too_long"


def test_tts_mocked_sarvam_languages_chunking_and_cache(monkeypatch):
    sarvam_tts_service.clear_guide_audio_cache()
    headers = _patient_headers()
    fake_key = "sk_live_secret_must_never_leak"
    monkeypatch.setenv("SARVAM_API_KEY", fake_key)
    monkeypatch.setenv("SARVAM_TTS_MODEL", "bulbul:v4-flash")
    monkeypatch.setenv("SARVAM_TTS_ENABLED", "true")

    wav_sample = _make_test_wav(600)
    b64_wav = base64.b64encode(wav_sample).decode("ascii")
    calls = []

    class FakeResponse:
        def __init__(self, status_code=200, json_body=None):
            self.status_code = status_code
            self._json = json_body or {}

        def json(self):
            return self._json

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        return FakeResponse(200, {"request_id": "req_123", "audios": [b64_wav]})

    monkeypatch.setattr(sarvam_tts_service.requests, "post", fake_post)

    expected = [
        ("en", "en-IN", "simran_en_customer", "Drink boiled or clean water."),
        ("hi", "hi-IN", "aditya_hi_conversational", "साफ और उबला हुआ पानी पिएं।"),
        ("te", "te-IN", "kavitha_te_conversation", "శుభ్రమైన మరిగించిన నీరు త్రాగండి."),
        ("ta", "ta-IN", "vijay_ta_narration", "சுத்தமான கொதிக்க வைத்த நீரைக் குடிக்கவும்."),
    ]
    for code, bcp47, expected_speaker, sample_text in expected:
        res = client.post(
            "/api/voice/tts",
            headers=headers,
            json={"text": sample_text, "language": code, "pace": 1.15, "cacheable": False},
        )
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("audio/wav")
        assert res.headers.get("cache-control") == "no-store"
        assert res.headers.get("x-tts-provider") == "sarvam"
        assert res.content[:4] == b"RIFF"

        last = calls[-1]
        assert last["url"] == "https://api.sarvam.ai/text-to-speech"
        assert last["headers"]["api-subscription-key"] == fake_key
        assert last["json"]["model"] == "bulbul:v4-flash"
        assert last["json"]["language_code"] == bcp47
        assert last["json"]["target_language_code"] == bcp47
        assert last["json"]["speaker"] == expected_speaker
        assert last["json"]["pace"] == 1.15
        assert last["json"]["output_audio_codec"] == "wav"

    # Verify non-personal guide caching works for cacheable=True and never caches cacheable=False
    before_personal = len(calls)
    client.post("/api/voice/tts", headers=headers, json={"text": "Take Dolo 650 at 8 PM.", "language": "en-IN", "cacheable": False})
    client.post("/api/voice/tts", headers=headers, json={"text": "Take Dolo 650 at 8 PM.", "language": "en-IN", "cacheable": False})
    assert len(calls) == before_personal + 2

    guide_payload = {"text": "Wash hands before eating meals.", "language": "en-IN", "cacheable": True}
    g1 = client.post("/api/voice/tts", headers=headers, json=guide_payload)
    g2 = client.post("/api/voice/tts", headers=headers, json=guide_payload)
    assert g1.status_code == 200 and g2.status_code == 200
    assert g1.headers.get("x-tts-cache") == "false"
    assert g2.headers.get("x-tts-cache") == "true"
    assert len(calls) == before_personal + 3

    # Verify 2,500-char REST limit splitting + multi-chunk WAV stitching
    long_text = ("Clean water helps prevent stomach infection. " * 70).strip()  # ~3,150 chars
    assert 2500 < len(long_text) <= 5000
    before_chunk = len(calls)
    res_multi = client.post("/api/voice/tts", headers=headers, json={"text": long_text, "language": "en-IN", "pace": 0.9})
    assert res_multi.status_code == 200
    assert len(calls) == before_chunk + 2
    assert all(len(c["json"]["text"]) <= 2500 for c in calls[before_chunk:])
    with wave.open(io.BytesIO(res_multi.content), "rb") as combined:
        assert combined.getnframes() == 1200


def test_tts_upstream_errors_and_timeouts_do_not_leak_secrets(monkeypatch):
    sarvam_tts_service.clear_guide_audio_cache()
    headers = _patient_headers()
    secret = "sk_very_secret_sarvam_key_xyz"
    monkeypatch.setenv("SARVAM_API_KEY", secret)

    class ErrResp:
        def __init__(self, status_code):
            self.status_code = status_code

        def json(self):
            return {"error": secret}

    # 429 rate limit
    monkeypatch.setattr(sarvam_tts_service.requests, "post", lambda *a, **kw: ErrResp(429))
    r429 = client.post("/api/voice/tts", headers=headers, json={"text": "Hello", "language": "en-IN"})
    assert r429.status_code == 429
    assert secret not in r429.text

    # 401 auth failure
    monkeypatch.setattr(sarvam_tts_service.requests, "post", lambda *a, **kw: ErrResp(401))
    r401 = client.post("/api/voice/tts", headers=headers, json={"text": "Hello", "language": "en-IN"})
    assert r401.status_code == 502
    assert secret not in r401.text

    # Timeout
    def raise_timeout(*a, **kw):
        raise requests.Timeout(f"timeout using {secret}")

    monkeypatch.setattr(sarvam_tts_service.requests, "post", raise_timeout)
    r504 = client.post("/api/voice/tts", headers=headers, json={"text": "Hello", "language": "en-IN"})
    assert r504.status_code == 504
    assert secret not in r504.text
