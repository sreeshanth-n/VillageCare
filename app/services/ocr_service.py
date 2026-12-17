"""Document text extraction using OpenCV preprocessing, Tesseract OCR, and PyMuPDF.

Tesseract is useful for printed text and some clearly written handwriting,
but it is not a reliable handwriting-recognition system. Uncertain words are
flagged so a patient or health worker can verify them against the original
prescription before use.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, Any, Tuple

import fitz
from PIL import Image, ImageOps, ImageEnhance, ImageFilter

try:
    import cv2
    import numpy as np
except Exception:  # Optional fallback if OpenCV is unavailable at runtime.
    cv2 = None
    np = None

try:
    import pytesseract
    from pytesseract import Output
    from app.config import get_tesseract_cmd
    _tesseract_cmd = get_tesseract_cmd()
    pytesseract.pytesseract.tesseract_cmd = _tesseract_cmd
except Exception:  # Dependency may be absent on an installation machine.
    pytesseract = None
    Output = None


def tesseract_diagnostic() -> Dict[str, Any]:
    """Return actionable OCR setup diagnostics for the health check and UI."""
    if pytesseract is None:
        return {
            "available": False,
            "executable": None,
            "version": None,
            "message": "The Python pytesseract package is missing. Run: python -m pip install -r requirements.txt",
        }
    try:
        version = str(pytesseract.get_tesseract_version())
        executable = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
        return {"available": True, "executable": executable, "version": version, "message": "Tesseract OCR is ready."}
    except Exception as exc:
        from app.config import get_tesseract_cmd
        executable = get_tesseract_cmd()
        return {
            "available": False,
            "executable": executable,
            "version": None,
            "message": (
                "Tesseract OCR engine is not installed or cannot be found. "
                "On Windows run install_tesseract_windows.ps1, or set TESSERACT_CMD "
                "to the full path of tesseract.exe. Then restart the application. "
                f"Details: {exc}"
            ),
        }


def is_tesseract_available() -> bool:
    """Return True only when the Tesseract executable can actually be called."""
    return bool(tesseract_diagnostic()["available"])


def available_languages() -> list[str]:
    if not is_tesseract_available():
        return []
    try:
        return list(pytesseract.get_languages(config=""))
    except Exception:
        return []


def hindi_data_available() -> bool:
    return "hin" in available_languages()


def hindi_fallback_active() -> bool:
    languages = set(available_languages())
    return "eng" in languages and "hin" not in languages


def _ocr_language() -> str:
    """Use English and common Indian scripts when installed; fall back safely."""
    languages = set(available_languages())
    requested = os.getenv("TESSERACT_LANG", "eng+hin")
    requested_parts = [part for part in requested.split("+") if part]
    if "hin" in requested_parts and "hin" not in languages and "eng" in languages:
        return "eng"
    selected = [part for part in requested_parts if part in languages]
    if not selected and "eng" in languages:
        selected = ["eng"]
    return "+".join(selected) if selected else "eng"


def _deskew_gray(gray: "np.ndarray") -> "np.ndarray":
    """Correct small tilts (+/-15 deg) without cropping document borders."""
    if cv2 is None or np is None:
        return gray
    try:
        inv = cv2.bitwise_not(gray)
        _, thresh = cv2.threshold(inv, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
        coords = np.column_stack(np.where(thresh > 0))
        if len(coords) < 200:
            return gray
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) < 0.75 or abs(angle) > 15.0:
            return gray
        h, w = gray.shape[:2]
        matrix = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        return cv2.warpAffine(gray, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    except Exception:
        return gray


def _preprocess_variants(image: Image.Image) -> list[Image.Image]:
    """Prepare rotation-corrected, denoised, contrast-enhanced variants for OCR."""
    image = ImageOps.exif_transpose(image)
    if pytesseract is not None and Output is not None:
        try:
            orientation = pytesseract.image_to_osd(image, output_type=Output.DICT)
            rotation = int(orientation.get("rotate", 0))
            if rotation in {90, 180, 270}:
                image = image.rotate(-rotation, expand=True)
        except Exception:
            pass

    gray_pil = image.convert("L")
    if max(gray_pil.size) < 2200:
        scale = min(2.2, 2200 / max(gray_pil.size))
        gray_pil = gray_pil.resize(
            (int(gray_pil.width * scale), int(gray_pil.height * scale)),
            Image.Resampling.LANCZOS,
        )

    if cv2 is not None and np is not None:
        arr = np.array(gray_pil)
        arr = _deskew_gray(arr)
        denoised = cv2.bilateralFilter(arr, 7, 50, 50)
        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(denoised)
        gaussian = cv2.GaussianBlur(clahe, (0, 0), sigmaX=1.5)
        sharpened = cv2.addWeighted(clahe, 1.5, gaussian, -0.5, 0)
        adaptive = cv2.adaptiveThreshold(
            clahe, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 14
        )
        otsu = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        return [
            Image.fromarray(arr),
            Image.fromarray(sharpened),
            Image.fromarray(adaptive),
            Image.fromarray(otsu),
        ]

    original = gray_pil.copy()
    contrast = ImageEnhance.Contrast(ImageOps.autocontrast(gray_pil)).enhance(1.5).filter(ImageFilter.SHARPEN)
    threshold = ImageOps.autocontrast(gray_pil).point(lambda value: 255 if value > 165 else 0, mode="1").convert("L")
    return [original, contrast, threshold]


def _run_tesseract_pass(prepared: Image.Image, lang: str, psm: int = 6) -> tuple[str, float, list[dict[str, Any]], float]:
    """Run one Tesseract image_to_data pass and return text, confidence, uncertain words, and score."""
    config = f"--oem 3 --psm {psm}"
    data = pytesseract.image_to_data(
        prepared, lang=lang, config=config, output_type=Output.DICT
    )
    line_groups: list[tuple[tuple[int, int, int, int], list[str]]] = []
    confidences: list[float] = []
    uncertain_words: list[dict[str, Any]] = []
    seen_uncertain: set[tuple[str, int]] = set()
    current_key = None
    current_words: list[str] = []
    line_counter = 0

    text_words = data.get("text", [])
    conf_values = data.get("conf", [])
    page_values = data.get("page_num", [])
    block_values = data.get("block_num", [])
    paragraph_values = data.get("par_num", [])
    line_values = data.get("line_num", [])

    for index, raw_word in enumerate(text_words):
        word = (raw_word or "").strip()
        if not word:
            continue
        key = (
            int(page_values[index]) if index < len(page_values) else 1,
            int(block_values[index]) if index < len(block_values) else 1,
            int(paragraph_values[index]) if index < len(paragraph_values) else 1,
            int(line_values[index]) if index < len(line_values) else 1,
        )
        if current_key is not None and key != current_key:
            if current_words:
                line_groups.append((current_key, current_words))
                line_counter += 1
            current_words = []
        current_key = key
        current_words.append(word)

        try:
            numeric_conf = float(conf_values[index]) if index < len(conf_values) else -1
        except (TypeError, ValueError):
            numeric_conf = -1
        if numeric_conf >= 0:
            norm_conf = numeric_conf / 100.0
            confidences.append(norm_conf)
            cleaned_token = re.sub(r"^[^\w\u0900-\u0D7F]+|[^\w\u0900-\u0D7F]+$", "", word)
            if len(cleaned_token) >= 2 and numeric_conf < 65:
                dedup_key = (cleaned_token.casefold(), line_counter + 1)
                if dedup_key not in seen_uncertain:
                    seen_uncertain.add(dedup_key)
                    uncertain_words.append({
                        "word": cleaned_token,
                        "confidence": round(norm_conf, 2),
                        "line": line_counter + 1,
                    })

    if current_key is not None and current_words:
        line_groups.append((current_key, current_words))

    text = "\n".join(" ".join(words) for _, words in line_groups).strip()
    confidence = round(max(0.0, min(sum(confidences) / len(confidences), 1.0)), 2) if confidences else 0.0
    alnum_count = len(re.findall(r"[A-Za-z0-9\u0900-\u0D7F]", text))
    # Favor readable non-empty extraction combined with confidence; short noise is penalized.
    quality_score = confidence * (1.0 if alnum_count >= 15 else 0.35) + min(alnum_count, 250) / 1000.0
    return text, confidence, uncertain_words[:40], quality_score


def extract_ocr_details_with_tesseract(image: Image.Image) -> Dict[str, Any]:
    """Run multi-variant OCR and return best transcript, confidence, and uncertain words."""
    diagnostic = tesseract_diagnostic()
    if not diagnostic["available"]:
        raise RuntimeError(diagnostic["message"])
    lang = _ocr_language()
    variants = _preprocess_variants(image)
    candidates: list[tuple[str, float, list[dict[str, Any]], float]] = []
    for prepared in variants:
        candidates.append(_run_tesseract_pass(prepared, lang, psm=6))

    best = max(candidates, key=lambda item: item[3]) if candidates else ("", 0.0, [], 0.0)
    # Sparse handwriting / tilted blocks can fail PSM 6; try PSM 4 & PSM 11 on weak results.
    if best[1] < 0.55 or len(best[0].strip()) < 20:
        for psm in (4, 11):
            for prepared in variants[:2]:
                candidates.append(_run_tesseract_pass(prepared, lang, psm=psm))
        best = max(candidates, key=lambda item: item[3])
    return {
        "text": best[0],
        "confidence": best[1],
        "uncertain_words": best[2],
    }


def extract_text_with_tesseract_image(image: Image.Image) -> Tuple[str, float]:
    details = extract_ocr_details_with_tesseract(image)
    return details["text"], details["confidence"]


def extract_ocr_details_from_image(image_path: str) -> Dict[str, Any]:
    with Image.open(image_path) as image:
        return extract_ocr_details_with_tesseract(image.copy())


def extract_text_with_pytesseract(image_path: str) -> Tuple[str, float]:
    details = extract_ocr_details_from_image(image_path)
    return details["text"], details["confidence"]


def extract_text_from_image(image_path: str) -> Tuple[str, float]:
    try:
        return extract_text_with_pytesseract(image_path)
    except Exception as exc:
        raise RuntimeError(f"Tesseract could not read this image: {exc}") from exc


_DEFAULT_EXTRACT_TEXT_FROM_IMAGE = extract_text_from_image


def extract_ocr_details_from_pdf(pdf_path: str) -> Dict[str, Any]:
    """Read embedded PDF text first, otherwise OCR every page in the document."""
    if not Path(pdf_path).is_file():
        raise FileNotFoundError("Uploaded PDF was not found on the server.")
    page_texts: list[str] = []
    page_confidences: list[float] = []
    uncertain_words: list[dict[str, Any]] = []
    with fitz.open(pdf_path) as pdf:
        for page in pdf:
            embedded = (page.get_text("text") or "").strip()
            if len(embedded) >= 8:
                page_texts.append(embedded)
                page_confidences.append(0.99)
                continue
            pix = page.get_pixmap(dpi=250, alpha=False)
            image = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            details = extract_ocr_details_with_tesseract(image)
            page_texts.append(details["text"])
            if details["text"]:
                page_confidences.append(details["confidence"])
            uncertain_words.extend(details["uncertain_words"])
    combined = "\n\n".join(text for text in page_texts if text).strip()
    confidence = sum(page_confidences) / len(page_confidences) if page_confidences else 0.0
    return {
        "text": combined,
        "confidence": round(confidence, 2),
        "uncertain_words": uncertain_words[:40],
    }


def extract_text_from_pdf(pdf_path: str) -> Tuple[str, float]:
    details = extract_ocr_details_from_pdf(pdf_path)
    return details["text"], details["confidence"]


_DEFAULT_EXTRACT_TEXT_FROM_PDF = extract_text_from_pdf


def process_document_ocr(file_path: str, mime_type: str = "image/jpeg") -> Dict[str, Any]:
    """Unified OCR entry point. Raises on OCR engine failures instead of faking text."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError("The uploaded medical document could not be found.")
    ext = path.suffix.lower()
    if ext == ".pdf" or "pdf" in (mime_type or "").lower():
        if extract_text_from_pdf is not _DEFAULT_EXTRACT_TEXT_FROM_PDF:
            extracted_text, confidence = extract_text_from_pdf(str(path))
            uncertain_words = []
        else:
            details = extract_ocr_details_from_pdf(str(path))
            extracted_text, confidence = details["text"], details["confidence"]
            uncertain_words = details.get("uncertain_words", [])
    else:
        if extract_text_from_image is not _DEFAULT_EXTRACT_TEXT_FROM_IMAGE:
            extracted_text, confidence = extract_text_from_image(str(path))
            uncertain_words = []
        else:
            details = extract_ocr_details_from_image(str(path))
            extracted_text, confidence = details["text"], details["confidence"]
            uncertain_words = details.get("uncertain_words", [])

    cleaned = extracted_text.strip()
    is_unclear = len(cleaned) < 15 or confidence < 0.45 or len(uncertain_words) >= 3
    languages = _ocr_language()
    return {
        "raw_text": cleaned,
        "confidence_score": confidence,
        "is_unclear": is_unclear,
        "uncertain_words": uncertain_words,
        "ocr_engine": "Tesseract + OpenCV" if cv2 is not None else "Tesseract",
        "language_detected": languages,
        "hindi_language_warning": hindi_fallback_active(),
        "warning": (
            "Some words have low confidence or unclear handwriting. Compare highlighted words with the original prescription before saving."
            if is_unclear else None
        )
    }
