"""Storage helpers for structured vision output without a database migration."""
from __future__ import annotations

import json
from typing import Any


PREFIX = "__VILLAGECARE_STRUCTURED_V1__\n"


def encode_structured_result(result: dict[str, Any]) -> str:
    return PREFIX + json.dumps(result, ensure_ascii=False, separators=(",", ":"))


def decode_structured_result(raw_text: str | None) -> dict[str, Any] | None:
    if not raw_text or not raw_text.startswith(PREFIX):
        return None
    try:
        value = json.loads(raw_text[len(PREFIX):])
    except (TypeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def needs_unclear_confirmation(result: dict[str, Any] | None) -> bool:
    if not result:
        return False
    if result.get("unreadable"):
        return True
    return any(
        medicine.get("confidence") == "low" or medicine.get("possible_match")
        for medicine in result.get("medicines", [])
        if isinstance(medicine, dict)
    )


def confidence_score(result: dict[str, Any]) -> float:
    medicines = result.get("medicines", [])
    if result.get("unreadable"):
        return 0.35
    if not medicines:
        return 0.5
    scores = {"high": 0.92, "medium": 0.68, "low": 0.35}
    return round(sum(scores.get(item.get("confidence", "low"), 0.35) for item in medicines) / len(medicines), 2)

