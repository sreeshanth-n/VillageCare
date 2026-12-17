"""Build a printable English user guide from the single bilingual guide source."""
from __future__ import annotations

import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem, PageBreak

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "guide" / "content.json"
OUTPUT = ROOT / "docs" / "guide" / "User_Guide.pdf"


def build_pdf(output: Path = OUTPUT) -> Path:
    guide = json.loads(SOURCE.read_text(encoding="utf-8"))
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="GuideTitle", parent=styles["Title"], alignment=TA_CENTER,
        textColor=colors.HexColor("#166534"), fontSize=22, leading=27, spaceAfter=14,
    ))
    styles.add(ParagraphStyle(
        name="GuideRole", parent=styles["Heading1"], textColor=colors.HexColor("#166534"),
        fontSize=17, leading=21, spaceBefore=12, spaceAfter=7,
    ))
    styles.add(ParagraphStyle(
        name="GuideSection", parent=styles["Heading2"], textColor=colors.HexColor("#14532d"),
        fontSize=12, leading=16, spaceBefore=9, spaceAfter=4,
    ))
    styles["BodyText"].fontSize = 10.5
    styles["BodyText"].leading = 15
    story = [Paragraph(guide["title"]["en"], styles["GuideTitle"]),
             Paragraph(guide["intro"]["en"], styles["BodyText"]), Spacer(1, 0.18 * inch)]
    for role in ("patient", "worker", "admin"):
        if role != "patient":
            story.append(PageBreak())
        role_content = guide["roles"][role]
        story.append(Paragraph(role_content["label"]["en"], styles["GuideRole"]))
        for section in role_content["sections"]:
            story.append(Paragraph(section["title"]["en"], styles["GuideSection"]))
            items = [ListItem(Paragraph(step["en"], styles["BodyText"]), leftIndent=12)
                     for step in section["steps"]]
            story.append(ListFlowable(items, bulletType="1", start="1", leftIndent=19, bulletFontSize=9))
    story.extend([
        Paragraph(guide["ui"]["safety_title"]["en"], styles["GuideRole"]),
        Paragraph(guide["ui"]["safety"]["en"], styles["BodyText"]),
        Spacer(1, 0.2 * inch),
        Paragraph(guide["ui"]["print_hint"]["en"], styles["BodyText"]),
    ])
    output.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output), pagesize=letter, rightMargin=0.7 * inch, leftMargin=0.7 * inch,
        topMargin=0.65 * inch, bottomMargin=0.65 * inch, title=guide["title"]["en"],
        author="VillageCare",
    )
    document.build(story)
    return output


if __name__ == "__main__":
    print(build_pdf())
