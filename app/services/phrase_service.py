"""Draft fixed phrases and safe translation fallbacks for prescription text.

Every language draft must be reviewed by a native speaker before real use.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.services.medicine_knowledge import medicine_knowledge_lookup
from app.services.text_safety import strip_markdown, translation_fact_mismatches

PHRASE_DIR = Path(__file__).resolve().parents[1] / "data" / "phrases"
LANGUAGE_CODES = ("en", "hi", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te", "ur")
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "bn": "Bengali", "gu": "Gujarati", "kn": "Kannada", "ml": "Malayalam", "mr": "Marathi", "or": "Odia", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu", "ur": "Urdu"}


@lru_cache(maxsize=12)
def load_phrases(language: str) -> dict[str, Any]:
    code = language if language in LANGUAGE_CODES else "en"
    with (PHRASE_DIR / f"{code}.json").open(encoding="utf-8") as source:
        return json.load(source)


def phrase(language: str, key: str, **values: str) -> str:
    template = str(load_phrases(language).get(key) or load_phrases("en").get(key) or "")
    try:
        return template.format(**values)
    except (KeyError, ValueError):
        return template


def _frequency_key(value: str) -> str:
    normalized = re.sub(r"[^a-z]+", "", (value or "").casefold())
    if normalized in {"once", "oncedaily", "daily", "od"}:
        return "frequency_once"
    if normalized in {"twice", "twicedaily", "bd", "bid", "101"}:
        return "frequency_twice"
    if normalized in {"threetimesdaily", "tds", "tid", "111"}:
        return "frequency_three"
    if normalized in {"fourtimesdaily", "qid", "qds"}:
        return "frequency_four"
    if normalized in {"asneeded", "sos", "prn"}:
        return "frequency_as_needed"
    return "frequency_unknown"


def _timing_key(value: str) -> str:
    normalized = (value or "").casefold()
    if "after" in normalized:
        return "timing_after"
    if "before" in normalized:
        return "timing_before"
    if "with food" in normalized:
        return "timing_with"
    if "night" in normalized or "bedtime" in normalized:
        return "timing_night"
    return "timing_unknown"


def medicine_card(medicine: dict[str, Any], language: str) -> dict[str, str]:
    name = str(medicine.get("name") or phrase(language, "unclear_field", item="medicine name"))
    raw_dose = str(medicine.get("dosage") or medicine.get("strength") or "")
    dose_missing = not raw_dose or any(marker in raw_dose.casefold() for marker in ("not clear", "unclear", "unknown", "illegible"))
    dose = phrase(language, "dose_unknown") if dose_missing else raw_dose
    frequency_value = str(medicine.get("frequency") or "")
    timing_value = str(medicine.get("timing") or "")
    duration = str(medicine.get("duration") or medicine.get("duration_days") or "")
    duration_match = re.search(r"\d+(?:\.\d+)?", duration)
    days = duration_match.group(0) if duration_match else phrase(language, "duration_unknown")
    frequency_key = _frequency_key(frequency_value)
    timing_key = _timing_key(timing_value)
    frequency = phrase(language, frequency_key)
    timing = phrase(language, timing_key)
    if duration_match:
        if language == "en":
            take = f"Take {name} {dose} {frequency} {timing} for {days} days."
        else:
            take = phrase(language, "medicine_take", medicine=name, dose=dose,
                          frequency=frequency, timing=timing, days=days)
            if not take.endswith(("।", ".")):
                take += "।"
    else:
        take = phrase(language, "medicine_take_no_duration", medicine=name, dose=dose,
                      frequency=frequency, timing=timing)
    knowledge = medicine_knowledge_lookup(name, language) or {}
    purpose = phrase(language, "purpose", purpose=knowledge.get("purpose", ""))
    caution = phrase(language, "caution", caution=knowledge.get("caution", ""))
    unclear = medicine.get("confidence") == "low" or medicine.get("possible_match") or not frequency_value or dose_missing or not duration_match
    return {
        "name": name,
        "take": strip_markdown(take),
        "purpose": strip_markdown(purpose),
        "caution": strip_markdown(caution),
        "possible_match": str(medicine.get("possible_match") or ""),
        "unclear": str(bool(unclear)).lower(),
    }


def translate_free_text(text: str, target_language: str, allow_online: bool = False) -> dict[str, Any]:
    """Try known simple phrases, consented provider translation, then Argos."""
    source = (text or "").strip()
    if not source or target_language == "en":
        return {"text": source, "translated": True, "warning": False}
    normalized = re.sub(r"[^a-z0-9 ]", "", source.casefold()).strip()
    known = {
        "drink plenty of clean water": "advice_water",
        "drink clean water": "advice_water",
        "rest at home": "advice_rest",
        "complete full antibiotic course": "advice_complete_course",
        "complete the full antibiotic course": "advice_complete_course",
        "fever": "condition_fever",
        "diabetes": "condition_diabetes",
        "high blood pressure": "condition_high_blood_pressure",
    }
    follow_up = re.search(r"\bfollow.?up\b.*?\b(\d+)\s+days?\b", source, re.I)
    if follow_up and load_phrases(target_language).get("follow_up_after_days"):
        return {"text": phrase(target_language, "follow_up_after_days", days=follow_up.group(1)), "translated": True, "warning": False}
    key = known.get(normalized)
    if key and load_phrases(target_language).get(key):
        return {"text": phrase(target_language, key), "translated": True, "warning": False}

    if allow_online:
        try:
            from app.services.vision_ocr import translate_text
            translated = strip_markdown(translate_text(source, target_language))
            if translated and not translation_fact_mismatches(source, translated):
                return {"text": translated, "translated": True, "warning": False}
        except Exception:
            pass

    try:
        import argostranslate.translate as argos_translate
        installed = argos_translate.get_installed_languages()
        source_lang = next((item for item in installed if item.code == "en"), None)
        target = next((item for item in installed if item.code == target_language), None)
        translator = source_lang.get_translation(target) if source_lang and target else None
        if translator:
            translated = strip_markdown((translator.translate(source) or "").strip())
            if translated and not translation_fact_mismatches(source, translated):
                return {"text": translated, "translated": True, "warning": False}
    except Exception:
        pass
    return {"text": phrase(target_language, "not_translated", text=source), "translated": False, "warning": True}


def language_status() -> list[dict[str, Any]]:
    return [{"code": code, "name": LANGUAGE_NAMES[code], "available": True, "reviewed": False} for code in LANGUAGE_CODES]

