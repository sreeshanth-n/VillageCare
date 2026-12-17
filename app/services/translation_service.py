"""Plain language medicine sentences built from extracted prescription fields."""
from __future__ import annotations

from typing import Any

from app.services.medicine_knowledge import medicine_knowledge_lookup


EMERGENCY_DISCLAIMER = {
    "en": (
        "This is a simple reading of the document, not a diagnosis. Do not guess or change a medicine amount. "
        "Check unclear names, amounts, or times with your doctor or pharmacist. For a serious emergency, call 108 or go to the nearest health centre."
    ),
    "hi": (
        "यह पर्चे को आसान भाषा में पढ़ना है, बीमारी की जाँच नहीं। दवा की मात्रा का अंदाज़ा न लगाएँ और न बदलें। "
        "नाम, मात्रा या समय साफ़ न हो तो डॉक्टर या फार्मासिस्ट से पूछें। गंभीर स्थिति में 108 पर फोन करें या पास के स्वास्थ्य केंद्र जाएँ।"
    ),
}


def translate_medicine_instruction(item: dict[str, Any]) -> dict[str, str]:
    """Return one natural sentence plus a cautious purpose and safety note."""
    from app.services.phrase_service import medicine_card
    card_en = medicine_card(item, "en")
    card_hi = medicine_card(item, "hi")
    knowledge_en = medicine_knowledge_lookup(str(item.get("name") or ""), "en") or {}
    knowledge_hi = medicine_knowledge_lookup(str(item.get("name") or ""), "hi") or {}
    return {
        "instructions_en": card_en["take"],
        "instructions_hi": card_hi["take"],
        "explanation_en": card_en["purpose"],
        "explanation_hi": card_hi["purpose"],
        "purpose_en": knowledge_en.get("purpose", "Ask your doctor or pharmacist what this medicine is for."),
        "purpose_hi": knowledge_hi.get("purpose", "इस दवा का उपयोग डॉक्टर या फार्मासिस्ट से पूछें।"),
        "caution_en": knowledge_en.get("caution", "Follow the prescription and ask if an instruction is unclear."),
        "caution_hi": knowledge_hi.get("caution", "पर्चे में लिखे तरीके से लें और बात साफ़ न हो तो पूछें।"),
    }

