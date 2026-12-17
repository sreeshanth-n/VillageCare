import json
import string
from pathlib import Path

from app.services.phrase_service import LANGUAGE_CODES, PHRASE_DIR, phrase
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


MODULE3_KEYS = {
    "module3_language_note", "reminder_center_title", "reminder_due", "reminder_taken", "reminder_skipped", "reminder_snoozed",
    "first_aid_title", "first_aid_step", "first_aid_emergency", "first_aid_bleeding", "first_aid_burns", "first_aid_snakebite",
    "first_aid_choking", "first_aid_fainting", "first_aid_seizure", "first_aid_heart_attack", "first_aid_poisoning",
    "first_aid_fracture", "first_aid_child_fever", "first_aid_drowning", "voice_review_prompt", "voice_quick_send", "voice_stop",
    "voice_emergency", "education_preventive", "education_maternal", "education_child", "education_elderly", "education_antenatal",
    "education_pregnancy_danger", "education_pregnancy_nutrition", "education_delivery_plan", "education_breastfeeding",
    "education_child_nutrition", "education_child_danger", "education_vaccination", "education_falls", "education_bp_sugar",
    "education_medicine_safety", "education_loneliness", "education_safe_water", "education_handwashing", "education_mosquito",
    "education_tb_fever", "recommendation_title", "recommendation_why", "recommendation_missed", "recommendation_follow_up",
    "recommendation_vaccine", "recommendation_maternal", "recommendation_elderly", "recommendation_medicine_safety",
    "recommendation_symptom", "recommendation_child", "recommendation_chronic", "education_listen", "vaccination_estimate_notice",
}


def _fields(template):
    return {field for _, field, _, _ in string.Formatter().parse(template) if field}


def test_module3_keys_and_placeholders_exist_in_all_language_packs():
    packs = {code: json.loads((PHRASE_DIR / f"{code}.json").read_text(encoding="utf-8")) for code in LANGUAGE_CODES}
    english = packs["en"]
    for code, pack in packs.items():
        assert MODULE3_KEYS.issubset(pack), f"Missing Module 3 phrases for {code}: {MODULE3_KEYS - set(pack)}"
        assert pack["reviewed"] is False
        assert "native speaker" in pack["_review_notice"].casefold()
        for key in MODULE3_KEYS:
            assert _fields(pack[key]) == _fields(english[key]), f"Placeholder mismatch in {code}:{key}"


def test_reminder_keeps_medicine_name_and_numbers_in_every_language():
    for code in LANGUAGE_CODES:
        result = phrase(code, "reminder_due", medicine="Paracetamol 650 mg", amount="1 tablet", time="08:05")
        assert "Paracetamol 650 mg" in result
        assert "1 tablet" in result
        assert "08:05" in result


def test_language_status_keeps_all_modules_marked_unreviewed():
    login = client.post("/api/auth/login", json={"username": "patient1", "password": "password123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    languages = client.get("/api/ai/languages", headers=headers).json()["languages"]
    assert len(languages) == 12
    assert all(item["reviewed"] is False for item in languages)
    assert all(item["module3_phrase_fallback"] for item in languages if item["code"] not in {"en", "hi"})
