"""Create synthetic, clearly printed medical documents for OCR checks."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "sample_prescriptions"
SIZE = (1654, 2339)
INK = (28, 38, 48)
BLUE = (30, 101, 158)
GREEN = (54, 140, 127)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _base(kind: str, accent: tuple[int, int, int], title: str, subtitle: str) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    image = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((42, 42, SIZE[0] - 42, 285), fill=(245, 249, 252), outline=accent, width=4)
    draw.text((84, 86), "VILLAGECARE TRAINING SAMPLE - FICTIONAL", font=_font(28, True), fill=accent)
    draw.text((84, 139), title, font=_font(46, True), fill=INK)
    draw.text((84, 212), subtitle, font=_font(27), fill=INK)
    draw.line((42, 322, SIZE[0] - 42, 322), fill=(186, 198, 208), width=3)
    y = 365
    draw.text((84, y), kind, font=_font(34, True), fill=accent)
    return image, draw, y + 80


def _write(name: str, image: Image.Image) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    image.save(OUTPUT / name, format="JPEG", quality=94, subsampling=0, optimize=True)


def make_diabetes_prescription() -> None:
    image, draw, y = _base("DISTRICT CIVIL HOSPITAL AND COMMUNITY CLINIC", GREEN, "Prescription", "Community clinic training copy")
    lines = [
        ("Doctor: Ananya Roy, MD", True),
        ("Patient: Shanti Devi     Age: 56 years     Sex: Female     Date: 12-11-2026", False),
        ("Vitals: BP 145/95 mmHg     Fasting blood sugar: 160 mg/dL", False),
        ("Diagnosis: Diabetes and high blood pressure", False),
        ("Medicines", True),
        ("1. Tab Metformin 500mg BD after meals for 30 days", False),
        ("2. Tab Amlodipine 5mg OD in the morning for 30 days", False),
        ("3. Tab Vitamin B-Complex OD after food for 15 days", False),
        ("Doctor instructions", True),
        ("Reduce salt and avoid sugary drinks and fried snacks.", False),
        ("Walk for 30 minutes each day if your doctor says it is safe.", False),
        ("Check blood pressure every two weeks with a healthcare worker.", False),
        ("Review after 30 days. Ask the doctor if any direction is unclear.", False),
    ]
    for text, heading in lines:
        if heading:
            y += 26
        draw.text((90, y), text, font=_font(29 if heading else 26, heading), fill=INK)
        y += 64 if heading else 94
        if y > SIZE[1] - 180:
            raise RuntimeError("Prescription sample text exceeded the page.")
    draw.line((84, y + 6, SIZE[0] - 84, y + 6), fill=(186, 198, 208), width=2)
    draw.text((90, y + 45), "For training checks only. Not for treatment.", font=_font(24), fill=(85, 99, 111))
    _write("sample_prescription_diabetes_bp.jpg", image)


def make_discharge_summary() -> None:
    image, draw, y = _base("COMMUNITY HOSPITAL TRAINING RECORD", BLUE, "Discharge Summary", "Fictional example for document-reading practice")
    lines = [
        ("Patient: Radha Kumari     Age: 45 years     Sex: Female", True),
        ("Admission date: 10-11-2026     Discharge date: 12-11-2026", False),
        ("Diagnosis recorded by the hospital: Dengue fever", False),
        ("Hospital course", True),
        ("The patient was observed in the hospital and improved.", False),
        ("Discharge medicines", True),
        ("1. Tab Paracetamol 500mg when needed as written by the doctor", False),
        ("2. Oral rehydration solution (ORS), use as directed on the packet", False),
        ("At home", True),
        ("Drink clean water and rest. Return for the hospital review on 15-11-2026.", False),
        ("Go to the health centre if breathing becomes difficult or you feel much worse.", False),
        ("Contact: Community Hospital, Main Road", False),
        ("For training checks only. Not for treatment.", True),
    ]
    for text, heading in lines:
        if heading:
            y += 22
        draw.text((90, y), text, font=_font(29 if heading else 26, heading), fill=INK)
        y += 62 if heading else 92
        if y > SIZE[1] - 150:
            raise RuntimeError("Discharge sample text exceeded the page.")
    _write("sample_discharge_summary.jpg", image)


if __name__ == "__main__":
    make_diabetes_prescription()
    make_discharge_summary()
    print("Created two fictional printed samples in sample_prescriptions/.")
