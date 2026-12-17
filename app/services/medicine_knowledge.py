"""Conservative, general medicine descriptions used by prescription summaries."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path


DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "medicines.json"


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())


@lru_cache(maxsize=1)
def _load() -> dict[str, dict[str, object]]:
    with DATA_PATH.open(encoding="utf-8") as source:
        return json.load(source)["medicines"]


def medicine_knowledge_lookup(name: str, language: str = "en") -> dict[str, str] | None:
    """Find a known medicine or return None; never infer an unknown purpose."""
    medicines = _load()
    query = _key(name)
    for generic, item in sorted(medicines.items(), key=lambda pair: len(_key(pair[0])), reverse=True):
        names = [generic, *item.get("aliases", [])]
        if any(query == _key(candidate) or (len(_key(candidate)) >= 5 and query.startswith(_key(candidate))) for candidate in names):
            suffix = "hi" if language == "hi" else "en"
            return {
                "name": generic,
                "purpose": str(item[f"purpose_{suffix}"]),
                "caution": str(item[f"caution_{suffix}"]),
            }
    if language == "hi":
        return {
            "name": name,
            "purpose": "इस दवा का उपयोग डॉक्टर या फार्मासिस्ट से पूछें।",
            "caution": "पर्चे में लिखे तरीके से ही लें। बात साफ़ न हो तो पहले पूछें।",
        }
    return {
        "name": name,
        "purpose": "Ask your doctor or pharmacist what this medicine is for.",
        "caution": "Follow the prescription. Ask before taking it if any instruction is unclear.",
    }


def medicine_knowledge_count() -> int:
    return len(_load())

