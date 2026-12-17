"""Optional local/offline translation support for Indian languages.

English/Hindi simplification remains available in the core platform. Additional
language models are deliberately installed locally (not via a third-party API)
so medical documents are not sent to an external translation service.
"""
from __future__ import annotations
from typing import Any
import re

from app.services.ai_service import process_prescription_with_ai
from app.services.text_safety import strip_markdown, translation_fact_mismatches

INDIAN_LANGUAGES = [
    {"code": "en", "name": "English"},
    {"code": "hi", "name": "Hindi (हिंदी)"},
    {"code": "bn", "name": "Bengali (বাংলা)"},
    {"code": "gu", "name": "Gujarati (ગુજરાતી)"},
    {"code": "kn", "name": "Kannada (ಕನ್ನಡ)"},
    {"code": "ml", "name": "Malayalam (മലയാളം)"},
    {"code": "mr", "name": "Marathi (मराठी)"},
    {"code": "or", "name": "Odia (ଓଡ଼ିଆ)"},
    {"code": "pa", "name": "Punjabi (ਪੰਜਾਬੀ)"},
    {"code": "ta", "name": "Tamil (தமிழ்)"},
    {"code": "te", "name": "Telugu (తెలుగు)"},
    {"code": "ur", "name": "Urdu (اردو)"},
]

class TranslationUnavailable(RuntimeError):
    pass


def _argos_translation(target_code: str):
    try:
        import argostranslate.translate as argos_translate
    except Exception:
        return None
    try:
        installed = argos_translate.get_installed_languages()
        source = next((lang for lang in installed if lang.code == "en"), None)
        target = next((lang for lang in installed if lang.code == target_code), None)
        if not source or not target:
            return None
        return source.get_translation(target)
    except Exception:
        return None


def get_translation_languages() -> list[dict[str, Any]]:
    from app.services.phrase_service import language_status
    argos = {item["code"]: _argos_translation(item["code"]) is not None for item in INDIAN_LANGUAGES if item["code"] not in {"en", "hi"}}
    return [{**item, "argos_available": argos.get(item["code"], False), "available": True,
             "reviewed": False, "module3_phrase_fallback": item["code"] not in {"en", "hi"}}
            for item in language_status()]


def translate_medical_text(text: str, target_code: str, hindi_fallback: str | None = None) -> dict[str, str]:
    clean_text = (text or "").strip()
    if not clean_text:
        raise ValueError("There is no reviewed prescription text to translate.")
    target = next((item for item in INDIAN_LANGUAGES if item["code"] == target_code), None)
    if not target:
        raise ValueError("Choose a supported language.")
    if target_code == "en":
        return {"language_code": "en", "language_name": "English", "translated_text": strip_markdown(clean_text), "engine": "Original text", "translation_warning": False, "fallback": False}
    if target_code == "hi" and hindi_fallback:
        result = strip_markdown(hindi_fallback)
        for source_line in clean_text.splitlines():
            if source_line.strip() and source_line.strip().casefold() in {line.strip().casefold() for line in result.splitlines()}:
                result = result.replace(source_line.strip(), "अनुवाद नहीं हुआ: " + source_line.strip(), 1)
        if translation_fact_mismatches(clean_text, result):
            safe = process_prescription_with_ai(clean_text, 0).get("simplified_hindi") or clean_text
            return {"language_code": "hi", "language_name": "Hindi (हिंदी)", "translated_text": strip_markdown(safe), "engine": "VillageCare medical simplification", "translation_warning": True, "fallback": True}
        return {"language_code": "hi", "language_name": "Hindi (हिंदी)", "translated_text": result, "engine": "VillageCare medical simplification", "translation_warning": False, "fallback": False}
    translator = _argos_translation(target_code)
    if translator is None:
        raise TranslationUnavailable(
            f"The offline {target['name']} translation model is not installed. "
            "Run: python -m pip install -r requirements-translation.txt, then "
            "python scripts/install_translation_models.py, and restart the app."
        )
    try:
        translated_lines = []
        for source_line in clean_text.splitlines() or [clean_text]:
            if not source_line.strip():
                translated_lines.append("")
                continue
            translated_line = (translator.translate(source_line) or "").strip()
            if translated_line.casefold() == source_line.strip().casefold():
                label = "अनुवाद नहीं हुआ: " if target_code == "hi" else "Not translated: "
                translated_line = label + source_line.strip()
            translated_lines.append(translated_line)
        translated = "\n".join(translated_lines)
    except Exception as exc:
        raise TranslationUnavailable(
            f"The local {target['name']} translation model could not finish. Check that the model is installed, then try again."
        ) from exc
    if not translated or not translated.strip():
        raise TranslationUnavailable("The translation model returned no text. Please try again.")
    translated = strip_markdown(translated)
    if translation_fact_mismatches(clean_text, translated):
        analysis = process_prescription_with_ai(clean_text, 0)
        fallback_code = "hi" if target_code == "hi" else "en"
        fallback = analysis.get("simplified_hindi" if fallback_code == "hi" else "simplified_english") or clean_text
        fallback_name = next(item["name"] for item in INDIAN_LANGUAGES if item["code"] == fallback_code)
        return {"language_code": fallback_code, "language_name": fallback_name, "translated_text": strip_markdown(fallback), "engine": "VillageCare safe simplification", "translation_warning": True, "fallback": True}
    return {"language_code": target_code, "language_name": target["name"], "translated_text": translated, "engine": "Argos Translate (offline)", "translation_warning": False, "fallback": False}
