"""Sarvam AI Text-to-Speech backend service (Bulbul v4 Flash).

Reads SARVAM_API_KEY strictly from backend environment variables (never exposed to clients).
Handles en-IN, hi-IN, te-IN, and ta-IN synthesis with input validation, Sarvam's 2,500-char
REST chunking limit, non-personal guide caching only, and safe error handling.
"""
from __future__ import annotations

import base64
from collections import OrderedDict
import hashlib
import io
import os
import re
import threading
import wave
from typing import Any

import requests

SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
SARVAM_DEFAULT_MODEL = "bulbul:v4-flash"
SARVAM_REST_CHAR_LIMIT = 2500
SARVAM_CHUNK_TARGET_CHARS = 2400
VILLAGECARE_MAX_TTS_CHARS = 5000
VILLAGECARE_MIN_PACE = 0.75
VILLAGECARE_MAX_PACE = 1.50
SARVAM_SAMPLE_RATE = 24000

# Verified Bulbul v4 Flash persona speakers (<name>_<language>_<style>) per official catalog
LANGUAGE_CONFIG: dict[str, dict[str, str]] = {
    "en": {
        "target_language_code": "en-IN",
        "speaker": "simran_en_customer",
        "env_override": "SARVAM_SPEAKER_EN",
    },
    "hi": {
        "target_language_code": "hi-IN",
        "speaker": "aditya_hi_conversational",
        "env_override": "SARVAM_SPEAKER_HI",
    },
    "te": {
        "target_language_code": "te-IN",
        "speaker": "kavitha_te_conversation",
        "env_override": "SARVAM_SPEAKER_TE",
    },
    "ta": {
        "target_language_code": "ta-IN",
        "speaker": "vijay_ta_narration",
        "env_override": "SARVAM_SPEAKER_TA",
    },
}

CURATED_SPEAKERS: dict[str, list[dict[str, str]]] = {
    "en-IN": [
        {"id": "simran_en_customer", "label": "Simran — Conversational (en-IN)"},
        {"id": "ishita_en_medical", "label": "Ishita — Medical (en-IN)"},
        {"id": "ritu_en_medical", "label": "Ritu — Medical (en-IN)"},
        {"id": "dev_en_recovery", "label": "Dev — Calm Care (en-IN)"},
    ],
    "hi-IN": [
        {"id": "aditya_hi_conversational", "label": "Aditya — Conversational (hi-IN)"},
        {"id": "ritu_hi_medical", "label": "Ritu — Medical (hi-IN)"},
        {"id": "priya_hi_recovery", "label": "Priya — Recovery (hi-IN)"},
        {"id": "kavya_hi_conversational", "label": "Kavya — Conversational (hi-IN)"},
    ],
    "te-IN": [
        {"id": "kavitha_te_conversation", "label": "Kavitha — Conversational (te-IN)"},
        {"id": "pooja_te_conversation", "label": "Pooja — Conversational (te-IN)"},
        {"id": "tarun_te_narration", "label": "Tarun — Clear Narration (te-IN)"},
    ],
    "ta-IN": [
        {"id": "vijay_ta_narration", "label": "Vijay — Clear Narration (ta-IN)"},
        {"id": "gokul_ta_narration", "label": "Gokul — Narration (ta-IN)"},
        {"id": "aravind_ta_ads", "label": "Aravind — Expressive (ta-IN)"},
    ],
}

_BULBUL_V4_SPEAKER_RE = re.compile(r"^[a-z][a-z0-9]*_[a-z]{2,4}_[a-z0-9_]+$")

_GUIDE_AUDIO_CACHE_MAX = 48
_guide_audio_cache: OrderedDict[str, bytes] = OrderedDict()
_cache_lock = threading.Lock()


class SarvamTTSError(Exception):
    """Structured, non-secret error raised by the Sarvam TTS integration."""

    def __init__(self, message: str, *, status_code: int = 503, code: str = "tts_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


def _truthy(value: str | None, default: bool = True) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _get_settings() -> dict[str, Any]:
    api_key = os.getenv("SARVAM_API_KEY", "").strip()
    enabled = _truthy(os.getenv("SARVAM_TTS_ENABLED"), default=True)
    model = (os.getenv("SARVAM_TTS_MODEL") or SARVAM_DEFAULT_MODEL).strip() or SARVAM_DEFAULT_MODEL
    try:
        timeout = min(max(float(os.getenv("SARVAM_TTS_TIMEOUT", "15")), 3.0), 45.0)
    except ValueError:
        timeout = 15.0
    return {
        "api_key": api_key,
        "enabled": enabled,
        "model": model,
        "timeout": timeout,
    }


def sarvam_tts_status() -> dict[str, Any]:
    """Return safe, non-secret Sarvam TTS configuration state."""
    cfg = _get_settings()
    configured = bool(cfg["enabled"] and cfg["api_key"])
    return {
        "enabled": cfg["enabled"],
        "configured": configured,
        "provider": "sarvam" if configured else "browser",
        "model": cfg["model"],
        "languages": [entry["target_language_code"] for entry in LANGUAGE_CONFIG.values()],
        "speakers": {
            entry["target_language_code"]: (os.getenv(entry["env_override"], "").strip() or entry["speaker"])
            for entry in LANGUAGE_CONFIG.values()
        },
        "speakers_by_language": CURATED_SPEAKERS,
    }


def normalize_language_code(language: str | None) -> str:
    """Normalize 'en'/'en-IN'/'hi'/'te'/'ta' to base language code."""
    raw = str(language or "en").strip().lower()
    base = raw.split("-")[0]
    if base not in LANGUAGE_CONFIG:
        raise SarvamTTSError(
            "Unsupported speech language. Supported languages are English (en-IN), Hindi (hi-IN), Telugu (te-IN), and Tamil (ta-IN).",
            status_code=400,
            code="unsupported_language",
        )
    return base


def resolve_language_and_speaker(
    base_language: str,
    model: str,
    requested_speaker: str | None = None,
) -> tuple[str, str]:
    """Return validated (BCP-47 target_language_code, Bulbul v4 compatible speaker)."""
    entry = LANGUAGE_CONFIG[base_language]
    bcp47 = entry["target_language_code"]
    speaker = entry["speaker"]
    override = os.getenv(entry["env_override"], "").strip()
    if override and _BULBUL_V4_SPEAKER_RE.match(override):
        speaker = override
    if requested_speaker and requested_speaker.strip():
        clean_req = requested_speaker.strip()
        allowed_ids = {item["id"] for item in CURATED_SPEAKERS.get(bcp47, [])}
        if clean_req not in allowed_ids:
            raise SarvamTTSError(
                f"Voice persona '{clean_req}' is not valid for {bcp47}.",
                status_code=400,
                code="invalid_speaker",
            )
        speaker = clean_req
    # Guard against passing flat Bulbul v3 speakers when Bulbul v4 Flash is active
    if "v4" in model.lower() and not _BULBUL_V4_SPEAKER_RE.match(speaker):
        speaker = entry["speaker"]
    return bcp47, speaker


def sanitize_tts_text(text: str) -> str:
    """Clean markdown/control artifacts so Sarvam pronounces medical guidance naturally."""
    cleaned = str(text or "")
    cleaned = re.sub(r"```.*?```", " ", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"https?://\S+", " ", cleaned)
    cleaned = re.sub(r"[`*_#>|]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def validate_pace(pace: float | int | None) -> float:
    """Validate speech speed against VillageCare (0.75x-1.5x) and Sarvam (0.5-2.0) limits."""
    try:
        numeric = float(1.0 if pace is None else pace)
    except (TypeError, ValueError):
        raise SarvamTTSError(
            "Speech speed (pace) must be a valid number between 0.75 and 1.5.",
            status_code=400,
            code="invalid_pace",
        )
    if numeric < VILLAGECARE_MIN_PACE or numeric > VILLAGECARE_MAX_PACE:
        raise SarvamTTSError(
            f"Speech speed must be between {VILLAGECARE_MIN_PACE} and {VILLAGECARE_MAX_PACE}.",
            status_code=400,
            code="invalid_pace",
        )
    return round(numeric, 2)


def split_text_for_sarvam(text: str, max_chars: int = SARVAM_CHUNK_TARGET_CHARS) -> list[str]:
    """Split text cleanly along sentence boundaries without exceeding Sarvam's 2,500-char REST limit."""
    limit = min(max_chars, SARVAM_REST_CHAR_LIMIT)
    if len(text) <= limit:
        return [text]

    sentences = re.findall(r"[^.!?।\n]+[.!?।\n]?", text) or [text]
    chunks: list[str] = []
    current = ""

    for sentence in sentences:
        part = sentence.strip()
        if not part:
            continue
        if len(part) > limit:
            if current:
                chunks.append(current)
                current = ""
            words = part.split()
            word_buf = ""
            for word in words:
                while len(word) > limit:
                    if word_buf:
                        chunks.append(word_buf)
                        word_buf = ""
                    chunks.append(word[:limit])
                    word = word[limit:]
                candidate = f"{word_buf} {word}".strip() if word_buf else word
                if len(candidate) <= limit:
                    word_buf = candidate
                else:
                    chunks.append(word_buf)
                    word_buf = word
            if word_buf:
                chunks.append(word_buf)
            continue

        candidate = f"{current} {part}".strip() if current else part
        if len(candidate) <= limit:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = part

    if current:
        chunks.append(current)
    return chunks


def _merge_wav_chunks(wav_chunks: list[bytes]) -> bytes:
    """Combine multiple PCM WAV payloads cleanly into a single WAV byte buffer."""
    if len(wav_chunks) == 1:
        return wav_chunks[0]

    frames: list[bytes] = []
    params = None
    for chunk in wav_chunks:
        try:
            with wave.open(io.BytesIO(chunk), "rb") as reader:
                chunk_params = (
                    reader.getnchannels(),
                    reader.getsampwidth(),
                    reader.getframerate(),
                    reader.getcomptype(),
                    reader.getcompname(),
                )
                if params is None:
                    params = chunk_params
                elif chunk_params[:3] != params[:3]:
                    raise SarvamTTSError("Inconsistent audio format returned during synthesis.", status_code=502, code="audio_decode_error")
                frames.append(reader.readframes(reader.getnframes()))
        except wave.Error as exc:
            raise SarvamTTSError("Could not assemble generated audio chunks.", status_code=502, code="audio_decode_error") from exc

    if params is None:
        raise SarvamTTSError("No audio output generated.", status_code=502, code="empty_audio")

    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(params[0])
        writer.setsampwidth(params[1])
        writer.setframerate(params[2])
        writer.writeframes(b"".join(frames))
    return out.getvalue()


def _safe_upstream_error_message(response: requests.Response) -> str:
    if response.status_code in (401, 403):
        return "Voice service authentication failed. Please check the backend Sarvam API configuration."
    if response.status_code == 429:
        return "Voice service is busy right now. Using device voice instead or please try again shortly."
    if response.status_code == 400:
        return "Could not synthesize speech for this text request."
    return "Cloud voice service is temporarily unavailable."


def _synthesize_single_chunk(
    text: str,
    target_language_code: str,
    model: str,
    speaker: str,
    pace: float,
    api_key: str,
    timeout: float,
) -> bytes:
    payload = {
        "text": text,
        "language_code": target_language_code,
        "target_language_code": target_language_code,
        "model": model,
        "speaker": speaker,
        "pace": pace,
        "speech_sample_rate": SARVAM_SAMPLE_RATE,
        "output_audio_codec": "wav",
    }
    headers = {
        "api-subscription-key": api_key,
        "Content-Type": "application/json",
    }
    try:
        response = requests.post(SARVAM_TTS_URL, headers=headers, json=payload, timeout=timeout)
    except requests.Timeout as exc:
        raise SarvamTTSError("Voice generation timed out. Please try again.", status_code=504, code="timeout") from exc
    except requests.RequestException as exc:
        raise SarvamTTSError("Could not reach the voice service.", status_code=503, code="upstream_unavailable") from exc

    if response.status_code != 200:
        code = (
            "auth_failed" if response.status_code in (401, 403)
            else "rate_limited" if response.status_code == 429
            else "invalid_request" if response.status_code == 400
            else "upstream_error"
        )
        status = (
            502 if response.status_code in (401, 403)
            else 429 if response.status_code == 429
            else 400 if response.status_code == 400
            else 503
        )
        raise SarvamTTSError(_safe_upstream_error_message(response), status_code=status, code=code)

    try:
        body = response.json()
    except ValueError as exc:
        raise SarvamTTSError("Voice service returned an invalid response.", status_code=502, code="invalid_response") from exc

    audios = body.get("audios")
    if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
        raise SarvamTTSError("Voice service returned empty audio output.", status_code=502, code="empty_audio")

    try:
        decoded_parts = [base64.b64decode(item, validate=True) for item in audios if item]
    except Exception as exc:
        raise SarvamTTSError("Voice service returned unreadable audio data.", status_code=502, code="audio_decode_error") from exc

    if not decoded_parts or not all(part.startswith(b"RIFF") for part in decoded_parts):
        raise SarvamTTSError("Voice service returned invalid audio format.", status_code=502, code="invalid_audio")
    return _merge_wav_chunks(decoded_parts)


def clear_guide_audio_cache() -> None:
    """Clear cached non-personal guide audio (primarily for tests)."""
    with _cache_lock:
        _guide_audio_cache.clear()


def synthesize_speech(
    text: str,
    language: str = "en",
    pace: float = 1.0,
    *,
    speaker: str | None = None,
    cacheable: bool = False,
) -> tuple[bytes, dict[str, str]]:
    """Synthesize speech via Sarvam Bulbul v4 Flash and return (wav_bytes, metadata)."""
    cfg = _get_settings()
    if not cfg["enabled"] or not cfg["api_key"]:
        raise SarvamTTSError(
            "Sarvam AI Text-to-Speech is not configured on the server.",
            status_code=503,
            code="not_configured",
        )

    cleaned = sanitize_tts_text(text)
    if not cleaned:
        raise SarvamTTSError("Please provide text to read aloud.", status_code=400, code="empty_text")
    if len(cleaned) > VILLAGECARE_MAX_TTS_CHARS:
        raise SarvamTTSError(
            f"Text is too long for speech synthesis (maximum {VILLAGECARE_MAX_TTS_CHARS} characters).",
            status_code=400,
            code="text_too_long",
        )

    base_language = normalize_language_code(language)
    validated_pace = validate_pace(pace)
    target_language_code, resolved_speaker = resolve_language_and_speaker(
        base_language,
        cfg["model"],
        requested_speaker=speaker,
    )

    cache_key: str | None = None
    if cacheable:
        raw_key = f"{cfg['model']}|{target_language_code}|{resolved_speaker}|{validated_pace:.2f}|{cleaned}"
        cache_key = hashlib.sha256(raw_key.encode("utf-8")).hexdigest()
        with _cache_lock:
            cached = _guide_audio_cache.get(cache_key)
            if cached is not None:
                _guide_audio_cache.move_to_end(cache_key)
                return cached, {
                    "target_language_code": target_language_code,
                    "speaker": resolved_speaker,
                    "model": cfg["model"],
                    "cached": "true",
                }

    chunks = split_text_for_sarvam(cleaned, SARVAM_CHUNK_TARGET_CHARS)
    wav_parts = [
        _synthesize_single_chunk(
            chunk,
            target_language_code=target_language_code,
            model=cfg["model"],
            speaker=resolved_speaker,
            pace=validated_pace,
            api_key=cfg["api_key"],
            timeout=cfg["timeout"],
        )
        for chunk in chunks
    ]
    audio_bytes = _merge_wav_chunks(wav_parts)

    if cache_key is not None:
        with _cache_lock:
            _guide_audio_cache[cache_key] = audio_bytes
            _guide_audio_cache.move_to_end(cache_key)
            while len(_guide_audio_cache) > _GUIDE_AUDIO_CACHE_MAX:
                _guide_audio_cache.popitem(last=False)

    return audio_bytes, {
        "target_language_code": target_language_code,
        "speaker": resolved_speaker,
        "model": cfg["model"],
        "cached": "false",
    }
