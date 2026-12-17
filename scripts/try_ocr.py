"""Try the configured reader on an image without uploading it to VillageCare.

Default usage is local Tesseract: python scripts/try_ocr.py photo.jpg
For a consented online vision read, add --handwriting --consent-online.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from app.services.ai_service import KNOWN_MEDICINES, extract_document_header, extract_treatment_instructions, process_prescription_with_ai
from app.services.ocr_service import process_document_ocr
from app.services.vision_ocr import VisionReadError, provider_status, read_structured_prescription


def _tesseract_structured(path: Path) -> tuple[str, dict, str | None]:
    result = process_document_ocr(str(path), "image/jpeg")
    analysis = process_prescription_with_ai(result.get("raw_text", ""), 0)
    header = extract_document_header(result.get("raw_text", ""))
    medicines = []
    for item in analysis.get("identified_medicines", []):
        duration = re.search(r"\d+", str(item.get("duration", "")))
        medicines.append({
            "name": item.get("name"),
            "strength": item.get("dosage"),
            "form": None,
            "frequency": item.get("frequency"),
            "timing": item.get("timing"),
            "duration_days": duration.group(0) if duration else None,
            "instructions": item.get("instructions_en"),
            "confidence": "medium" if result.get("confidence_score", 0) >= 0.55 else "low",
        })
    advice = [item["source_text"] for item in extract_treatment_instructions(result.get("raw_text", "")) if item["category"] in {"advice", "diet", "rest"}]
    follow_up = next((item["source_text"] for item in extract_treatment_instructions(result.get("raw_text", "")) if item["category"] == "follow_up"), None)
    structured = {
        "patient_name": header.get("patient_name"),
        "age": header.get("age"),
        "sex": header.get("sex"),
        "date": header.get("date"),
        "doctor": header.get("doctor"),
        "diagnosis": header.get("diagnosis") or ", ".join(analysis.get("identified_conditions", [])) or None,
        "medicines": medicines,
        "advice": advice,
        "follow_up": follow_up,
        "unreadable": [] if medicines else ["No medicine name was recognized. Check the original photo."],
    }
    return "Tesseract", structured, result.get("warning")


def main() -> int:
    parser = argparse.ArgumentParser(description="Read a prescription image locally or with an explicitly consented online reader.")
    parser.add_argument("image", type=Path, help="Path to a JPG, PNG, WEBP, or BMP image")
    parser.add_argument("--handwriting", action="store_true", help="Use the optional configured vision provider")
    parser.add_argument("--consent-online", action="store_true", help="Confirm that this image may be sent to the configured online reader")
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error("The image file was not found.")
    if args.handwriting and not args.consent_online:
        parser.error("Online handwriting reading requires --consent-online.")

    engine = "Tesseract"
    warning = None
    structured = None
    if args.handwriting:
        try:
            structured = read_structured_prescription(args.image.read_bytes(), KNOWN_MEDICINES)
            engine = provider_status()["engine_name"]
            structured["online_translation_consent"] = True
        except VisionReadError as exc:
            warning = exc.public_message
    if structured is None:
        engine, structured, tesseract_warning = _tesseract_structured(args.image)
        warning = warning or tesseract_warning

    print(f"Engine: {engine}")
    if warning:
        print(f"Message: {warning}")
    print(json.dumps(structured, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

