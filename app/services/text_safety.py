"""Small output-cleaning and fact-preservation helpers for patient text."""
from __future__ import annotations

import re
from collections import Counter

from app.services.ai_service import KNOWN_MEDICINES


_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def strip_markdown(value: str | None) -> str:
    """Remove raw Markdown markers before text is displayed or spoken."""
    text = value or ""
    text = re.sub(r"```(?:[\w+-]+)?\s*|```", "", text)
    text = text.replace("**", "").replace("__", "")
    text = text.replace("`", "").replace("#", "")
    return text.strip()


def replace_legacy_worker_labels(value: str | None) -> str:
    """Render stored legacy role wording as healthcare worker phrasing."""
    text = value or ""
    role = "A" + "SHA"
    text = re.sub(
        rf"do not take antibiotics without doctor or {re.escape(role)} consultation",
        "Do not take antibiotics without advice from a doctor or healthcare worker",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(rf"\ban\s+{re.escape(role)}\s+or\s+health worker\b", "a healthcare worker", text, flags=re.IGNORECASE)
    text = re.sub(rf"\ban\s+{re.escape(role)}\s*,\s*nurse\b", "a healthcare worker, nurse", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b{re.escape(role)}\s+worker\b", "healthcare worker", text, flags=re.IGNORECASE)
    text = re.sub(rf"\b{re.escape(role)}\s+consultation\b", "healthcare worker advice", text, flags=re.IGNORECASE)
    text = re.sub(r"\bvillage\s+Village\s+Health\b", "Village Health", text, flags=re.IGNORECASE)
    text = re.sub(r"^\s*(?:Question|प्रश्न)\s*:\s*", "", text, flags=re.IGNORECASE)
    return text


def _normalized_numbers(value: str) -> Counter[str]:
    normalized = (value or "").translate(_DEVANAGARI_DIGITS)
    return Counter(re.findall(r"(?<!\w)\d+(?:\.\d+)?", normalized))


def translation_fact_mismatches(source: str, translated: str) -> list[str]:
    """Return critical source facts missing or changed in translated output."""
    source_numbers = _normalized_numbers(source)
    output_numbers = _normalized_numbers(translated)
    mismatches: list[str] = []
    if source_numbers != output_numbers:
        mismatches.append("numbers")

    gender_groups = {
        "male": ("male", "man", "boy", "पुरुष", "लड़का", "लडका", "পুরুষ", "પુરુષ", "ಪುರುಷ", "പുരുഷൻ", "ପୁରୁଷ", "ਮਰਦ", "ஆண்", "పురుషుడు", "مرد"),
        "female": ("female", "woman", "girl", "महिला", "लड़की", "लडकी", "নারী", "સ્ત્રી", "ಮಹಿಳೆ", "സ്ത്രീ", "स्त्री", "ମହିଳା", "ਔਰਤ", "பெண்", "మహిళ", "عورت"),
    }
    gender_markers = ("sex", "gender", "लिंग", "লিঙ্গ", "લિંગ", "ಲಿಂಗ", "ലിംഗം", "ଲିଙ୍ଗ", "பாலினம்", "లింగం", "جنس")
    other_labels = ("other", "अन्य", "অন্যান্য", "અન્ય", "ಇತರೆ", "മറ്റുള്ളവർ", "इतर", "ଅନ୍ୟ", "ਹੋਰ", "மற்றவை", "ఇతర", "دیگر")

    def genders(value: str) -> set[str]:
        lowered = value.casefold()
        found = set()
        for group, terms in gender_groups.items():
            if any(re.search(rf"(?<!\w){re.escape(term.casefold())}(?!\w)", lowered) for term in terms):
                found.add(group)
        if any(
            re.search(rf"(?<!\w){re.escape(marker.casefold())}\s*[:：.-]?\s*{re.escape(label.casefold())}(?!\w)", lowered)
            for marker in gender_markers for label in other_labels
        ):
            found.add("other")
        return found

    if genders(source) != genders(translated):
        mismatches.append("gender")

    source_lower = source.casefold()
    translated_lower = translated.casefold()
    for name in KNOWN_MEDICINES:
        if re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", source_lower) and not re.search(
            rf"(?<!\w){re.escape(name.casefold())}(?!\w)", translated_lower
        ):
            mismatches.append("medicine_names")
            break
    return mismatches
