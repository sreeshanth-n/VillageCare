"""Offline, rule-based extraction and plain-language prescription explanations."""

import re
import json
from pathlib import Path
from difflib import SequenceMatcher, get_close_matches
from typing import Any

from app.services.medical_glossary import GLOSSARY, simplify_medical_text as glossary_simplify_medical_text, words_explained
from app.services.translation_service import EMERGENCY_DISCLAIMER, translate_medicine_instruction


KNOWN_MEDICINES = [
    "Paracetamol", "Dolo", "Crocin", "Calpol", "Amoxicillin", "Augmentin", "Azithromycin", "Aziwok",
    "Cefixime", "Ciprofloxacin", "Ofloxacin", "Pantoprazole", "Pan-40", "Pan-D", "Omeprazole", "Omez",
    "Rabeprazole", "Ranitidine", "Aciloc", "Cetirizine", "Levocetirizine", "Montelukast", "Avil", "Metformin",
    "Glimepiride", "Teneligliptin", "Amlodipine", "Telmisartan", "Atenolol", "Enalapril", "Ibuprofen",
    "Combiflam", "Aceclofenac", "Diclofenac", "Zerodol", "Voveran", "ORS", "Electral", "Zinc Sulphate",
    "Vitamin B-Complex", "Becosules", "Vitamin C", "Limcee", "Calcium", "Shelcal", "Iron Folic Acid",
    "Cough Syrup", "Ascoril", "Benadryl", "Corex", "Salbutamol", "Asthalin", "Metronidazole", "Flagyl",
    "Gliclazide", "Sitagliptin", "Insulin", "Losartan", "Hydrochlorothiazide", "Furosemide", "Atorvastatin",
    "Rosuvastatin", "Aspirin", "Clopidogrel", "Warfarin", "Naproxen", "Ferrous Sulfate", "Folic Acid",
    "Vitamin B12", "Vitamin D3", "Budesonide", "Prednisolone", "Dextromethorphan", "Bromhexine", "Ambroxol",
    "Domperidone", "Ondansetron", "Loperamide", "Lactulose", "Albendazole", "Ivermectin", "Chloroquine",
    "Artemether Lumefantrine", "Probiotic", "Levothyroxine", "Digoxin", "Isosorbide Mononitrate",
    "Hydroxychloroquine", "Vitamin A", "Magnesium Hydroxide", "Hydrocortisone Cream", "Clotrimazole",
    "Amitriptyline", "Sertraline", "Oral Rehydration Salts", "Amoxicillin Clavulanate", "Chlorpheniramine",
    "Famotidine", "Zinc Sulfate with ORS",
]

try:
    _medicine_data = json.loads((Path(__file__).resolve().parents[1] / "data" / "medicines.json").read_text(encoding="utf-8"))["medicines"]
    KNOWN_MEDICINES.extend(name.title() for name in _medicine_data if name.title().casefold() not in {item.casefold() for item in KNOWN_MEDICINES})
    KNOWN_MEDICINES.extend(alias for item in _medicine_data.values() for alias in item.get("aliases", []) if alias.casefold() not in {known.casefold() for known in KNOWN_MEDICINES})
except Exception:
    pass

ABBREVIATION_EXPANSIONS = {
    key: value["en"] for key, value in GLOSSARY.items()
    if key in {"od", "bd", "bid", "tds", "tid", "qid", "sos", "prn", "ac", "pc", "hs", "po", "rx", "bp"}
}

KNOWN_CONDITIONS = [
    ("upper respiratory infection", "Respiratory infection"), ("respiratory infection", "Respiratory infection"),
    ("tuberculosis", "Tuberculosis (TB)"), ("diabetes", "Diabetes"), ("malaria", "Malaria"),
    ("dengue", "Dengue"), ("hypertension", "High blood pressure"), ("high blood pressure", "High blood pressure"),
    ("anaemia", "Anaemia"), ("anemia", "Anaemia"), ("asthma", "Asthma"), ("pneumonia", "Pneumonia"),
    ("diarrhea", "Diarrhoea"), ("diarrhoea", "Diarrhoea"), ("uti", "Urine infection"),
    ("urinary infection", "Urine infection"), ("migraine", "Migraine"), ("arthritis", "Arthritis"),
    ("thyroid", "Thyroid condition"), ("epilepsy", "Epilepsy"), ("jaundice", "Jaundice"),
    ("kidney disease", "Kidney condition"), ("heart disease", "Heart condition"),
]

CONDITION_HINDI = {
    "Respiratory infection": "साँस का संक्रमण",
    "Tuberculosis (TB)": "टीबी (तपेदिक)", "Diabetes": "मधुमेह", "Malaria": "मलेरिया", "Dengue": "डेंगू",
    "High blood pressure": "उच्च रक्तचाप", "Anaemia": "खून की कमी", "Asthma": "दमा",
    "Pneumonia": "निमोनिया", "Diarrhoea": "दस्त", "Urine infection": "पेशाब का संक्रमण",
    "Migraine": "माइग्रेन", "Arthritis": "जोड़ों की सूजन", "Thyroid condition": "थायरॉइड की समस्या",
    "Epilepsy": "मिर्गी", "Jaundice": "पीलिया", "Kidney condition": "गुर्दे की समस्या", "Heart condition": "दिल की समस्या",
}


def extract_medicines_from_text(text: str) -> list[dict[str, Any]]:
    """Read medicine details from prescription-like lines without filling gaps."""
    medicine_names = "|".join(re.escape(name) for name in sorted(KNOWN_MEDICINES, key=len, reverse=True))
    medicine_start = (
        rf"(?:\d+\s*[.)]?[,]?\s*)?"
        rf"(?:(?:Tab(?:let)?|Cap(?:sule)?|Syp|Syrup|Inj(?:ection)?)\.?\s*)?"
        rf"(?:{medicine_names})\b"
    )
    lines = [
        line.strip() for line in re.split(
            rf"\r?\n+|(?<=[.!?])\s+(?={medicine_start})", text or "", flags=re.I
        ) if line.strip()
    ]
    extracted: list[dict[str, Any]] = []
    seen: set[str] = set()
    dose_re = re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|μg|g|ml|iu|units?|tablets?|tabs?|capsules?|caps?|puffs?|drops?)\b", re.I)
    frequency_re = re.compile(
        r"\b(?:1\s*[-–]\s*0\s*[-–]\s*1|1\s*[-–]\s*1\s*[-–]\s*1|0\s*[-–]\s*0\s*[-–]\s*1|1\s*[-–]\s*0\s*[-–]\s*0|0\s*[-–]\s*1\s*[-–]\s*0|OD|O\.?D\.?|BD|BID|B\.?D\.?|TDS|TID|QID|QDS|SOS|PRN|H\.?S\.?)\b|\b(?:once|twice|three times|four times)\s+(?:a|per)\s+day\b|\b(?:daily|at bedtime)\b|\bOD(?=after|before|with|morning|night)",
        re.I,
    )
    duration_re = re.compile(r"\b(?:for\s+)?\d+\s*(?:days?|weeks?|months?|d)\b|\bx\s*\d+\s*(?:days?|weeks?|months?|d)?\b", re.I)
    timing_re = re.compile(r"\b(?:before\s+(?:food|meals?)|after\s+(?:food|meals?)|with\s+food|with\s+milk|at\s+night|empty\s+stomach|A\.?C\.?|P\.?C\.?)\b", re.I)
    forms_re = re.compile(r"^\s*(?:\d+\s*[.)]?[,]?\s*)?(?:Tab(?:let)?|Cap(?:sule)?|Syp|Syrup|Inj(?:ection)?)\.?\s*", re.I)
    ordered_medicines = sorted(KNOWN_MEDICINES, key=len, reverse=True)
    known_keys = {re.sub(r"[^a-z0-9]+", "", name.casefold()): name for name in KNOWN_MEDICINES}

    def _parse_schedule_fields(target_text: str) -> tuple[str, str, str, str]:
        parsing_line = re.sub(
            r"\b(OD|BD|BID|TDS|TID|QID|SOS|PRN|HS)(?=x\s*\d)",
            r"\1 ", target_text, flags=re.I,
        )
        dose_match = dose_re.search(target_text)
        freq_match = frequency_re.search(parsing_line)
        duration_match = duration_re.search(parsing_line)
        timing_match = timing_re.search(target_text)
        dose_val = dose_match.group(0).strip() if dose_match else "Not clear in document"
        freq_val = "Not clear in document"
        if freq_match:
            raw = re.sub(r"[.\s]", "", freq_match.group(0)).casefold()
            freq_val = {
                "bd": "Twice daily", "bid": "Twice daily", "1-0-1": "Twice daily", "tds": "Three times daily",
                "tid": "Three times daily", "1-1-1": "Three times daily", "qid": "Four times daily", "qds": "Four times daily",
                "od": "Once daily", "0-0-1": "Once daily", "1-0-0": "Once daily", "sos": "As needed",
                "prn": "As needed", "hs": "At bedtime", "onceaday": "Once daily", "twiceaday": "Twice daily",
                "threetimesaday": "Three times daily", "fourtimesaday": "Four times daily", "daily": "Once daily",
                "atbedtime": "At bedtime",
            }.get(raw, freq_match.group(0).strip())
        duration_val = duration_match.group(0).strip() if duration_match else "Not clear in document"
        duration_val = re.sub(r"^for\s*", "", duration_val, flags=re.I)
        duration_val = re.sub(r"^x\s*", "", duration_val, flags=re.I)
        timing_val = "Not clear in document"
        if timing_match:
            raw_timing = timing_match.group(0).casefold()
            if "before" in raw_timing or "empty" in raw_timing or re.search(r"\bA\.?C\.?\b", raw_timing, re.I):
                timing_val = "Before meals"
            elif "night" in raw_timing:
                timing_val = "At night"
            elif "milk" in raw_timing:
                timing_val = "With milk"
            elif "food" in raw_timing or "meal" in raw_timing or re.search(r"\bP\.?C\.?\b", raw_timing, re.I):
                timing_val = "After meals"
        return dose_val, freq_val, duration_val, timing_val

    for idx, line in enumerate(lines):
        line = re.sub(r"^\s*(?:doctor(?:'s)?\s+note|prescription|medications?)\s*[:.-]\s*", "", line, flags=re.I)
        if line.lstrip().startswith(("(", "•", "-")):
            continue
        match = forms_re.match(line)
        medicine_text = line[match.end():] if match else line
        medicine = next((name for name in ordered_medicines if re.match(rf"\s*{re.escape(name)}\b", medicine_text, re.I)), None)
        if not medicine and match:
            candidate = re.match(r"\s*([A-Za-z][A-Za-z0-9-]{2,})", medicine_text)
            if candidate and candidate.group(1).casefold() not in {"take", "after", "before", "with"}:
                medicine = candidate.group(1).capitalize()
        if not medicine or medicine.casefold() in seen:
            continue
        seen.add(medicine.casefold())

        # Merge an immediately following parenthetical or bulleted instruction line belonging to this medicine.
        combined_line = line
        extra_instruction = ""
        if idx + 1 < len(lines) and lines[idx + 1].lstrip().startswith(("(", "-")):
            next_line = lines[idx + 1].strip()
            combined_line = f"{line} {next_line}"
            extra_instruction = next_line.strip("() ").strip()

        dose, frequency, duration, timing = _parse_schedule_fields(combined_line)
        candidate_key = re.sub(r"[^a-z0-9]+", "", medicine.casefold())
        possible_match = None
        if candidate_key not in known_keys:
            close = get_close_matches(candidate_key, list(known_keys), n=1, cutoff=0.78)
            if close and SequenceMatcher(None, candidate_key, close[0]).ratio() >= 0.78:
                possible_match = known_keys[close[0]]
        unclear_fields = [
            label for label, val in (("dosage", dose), ("frequency", frequency), ("duration", duration), ("timing", timing))
            if val == "Not clear in document"
        ]
        confidence = "low" if (possible_match or len(unclear_fields) >= 2) else ("high" if not unclear_fields else "medium")
        item = {
            "name": medicine, "dosage": dose, "frequency": frequency, "duration": duration, "timing": timing,
            "instructions": extra_instruction or combined_line,
            "possible_match": possible_match, "confidence": confidence, "unclear_fields": unclear_fields,
        }
        translated = translate_medicine_instruction(item)
        item.update({
            "instructions_en": translated["instructions_en"], "instructions_hi": translated["instructions_hi"],
            "warnings_en": translated["caution_en"], "warnings_hi": translated["caution_hi"],
            "purpose_en": translated["purpose_en"], "purpose_hi": translated["purpose_hi"],
        })
        extracted.append(item)
    return extracted


def extract_conditions(text: str) -> list[str]:
    lower = (text or "").casefold()
    conditions = []
    for keyword, label in KNOWN_CONDITIONS:
        if re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", lower) and label not in conditions:
            conditions.append(label)
    return conditions


def extract_treatment_instructions(text: str) -> list[dict[str, str]]:
    """Group only source lines that explicitly mention care or follow-up."""
    rules = [
        ("advice", re.compile(r"^(?:adv(?:ice)?\s*[:.-]|advice\b|complete\b.*\bcourse\b)", re.I)),
        ("diet", re.compile(r"\b(food|diet|eat|avoid|drink|water|salt|sugar|ORS|meal)\b", re.I)),
        ("rest", re.compile(r"\b(rest|sleep|bed rest|activity)\b", re.I)),
        ("follow_up", re.compile(r"\b(follow.?up|review|return|revisit|next visit|come back|on \d{1,2}[/-]\d{1,2})\b", re.I)),
        ("warning_signs", re.compile(r"\b(if|warning|urgent|emergency|worse|worsen|bleeding|breath|chest pain|fever persists)\b", re.I)),
    ]
    results: list[dict[str, str]] = []
    parts = re.split(r"(?<=[.!?])\s+|\r?\n+", text or "")
    for line in (part.strip() for part in parts if part.strip()):
        # Do not turn a medicine direction such as “Tab X 500mg after food”
        # into general food advice. It is represented by the medicine card.
        if re.search(r"\b(?:tab(?:let)?|cap(?:sule)?|syp|syrup|inj(?:ection)?)\b", line, re.I) and extract_medicines_from_text(line):
            continue
        for kind, pattern in rules:
            if pattern.search(line):
                clean_line = re.sub(r"^(?:adv(?:ice)?\s*[:.-]\s*)", "", line, flags=re.I).strip()
                results.append({"category": kind, "source_text": clean_line[:500]})
                break
    return results


def simplify_medical_text(text: str, language: str = "en") -> str:
    return glossary_simplify_medical_text(text, language)


def extract_doctor_notes_and_warnings(text: str) -> dict[str, str]:
    instructions = extract_treatment_instructions(text)
    notes = [item["source_text"] for item in instructions if item["category"] in {"advice", "diet", "rest", "follow_up"}]
    warnings = [item["source_text"] for item in instructions if item["category"] == "warning_signs"]
    return {
        "doctor_notes": "\n".join(f"• {line}" for line in notes) or "Follow the written instructions. Ask the prescribing health worker if anything is unclear.",
        "warnings": "\n".join(f"• {line}" for line in warnings) or "Do not guess unclear medicine details or change a prescribed dose. Keep medicines away from children.",
    }


def extract_symptoms(text: str) -> list[str]:
    """Extract explicitly stated symptoms verbatim/canonically without diagnosing."""
    symptom_catalog = [
        ("high fever", "High fever"), ("fever", "Fever"), ("cough", "Cough"),
        ("shortness of breath", "Shortness of breath"), ("difficulty breathing", "Difficulty breathing"),
        ("breathlessness", "Breathlessness"), ("chest pain", "Chest pain"),
        ("headache", "Headache"), ("body ache", "Body ache"), ("dizziness", "Dizziness"),
        ("vomiting", "Vomiting"), ("nausea", "Nausea"), ("loose motions", "Loose motions"),
        ("diarrhea", "Diarrhoea"), ("diarrhoea", "Diarrhoea"), ("weakness", "Weakness"),
        ("fatigue", "Fatigue"), ("abdominal pain", "Abdominal pain"), ("stomach pain", "Stomach pain"),
        ("joint pain", "Joint pain"), ("rash", "Skin rash"), ("swelling", "Swelling"),
        ("sore throat", "Sore throat"), ("burning urination", "Burning urination"),
    ]
    lower = (text or "").casefold()
    found: list[str] = []
    for kw, label in symptom_catalog:
        if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", lower) and label not in found:
            found.append(label)
    explicit_line = re.search(r"(?im)^\s*(?:symptoms?|chief complaints?|c/o|complaints?)\s*[:.-]\s*([^\n]{1,220})", text or "")
    if explicit_line:
        for chunk in re.split(r"[,;/]", explicit_line.group(1)):
            clean = chunk.strip(" .:-")
            if clean and clean.casefold() not in {f.casefold() for f in found} and len(clean) >= 3:
                found.append(clean)
    return found[:12]


def extract_lab_findings(text: str) -> list[dict[str, str]]:
    """Extract verbatim lab/vital measurements with units without inventing normal ranges."""
    patterns = [
        ("Blood Pressure (BP)", r"\b(?:BP|Blood Pressure)\s*[:=-]?\s*(\d{2,3}\s*/\s*\d{2,3}(?:\s*mm\s*Hg)?)\b"),
        ("Hemoglobin (Hb)", r"\b(?:Hb|Hemoglobin|Haemoglobin)\s*[:=-]?\s*(\d+(?:\.\d+)?\s*(?:g/dL|gm/dL|g%|gm%)?)\b"),
        ("WBC Count", r"\b(?:WBC|Total Count|TLC)\s*[:=-]?\s*(\d[\d,]*(?:\.\d+)?\s*(?:/cumm|cells/uL|x10\^?3/uL|K/uL)?)\b"),
        ("Platelets", r"\b(?:Platelets?|PLT)\s*[:=-]?\s*(\d[\d,]*(?:\.\d+)?\s*(?:/cumm|lakhs?/cumm|x10\^?3/uL)?)\b"),
        ("Fasting Blood Sugar (FBS)", r"\b(?:FBS|Fasting Blood Sugar|Fasting Glucose)\s*[:=-]?\s*(\d+(?:\.\d+)?\s*(?:mg/dL|mmol/L)?)\b"),
        ("Random Blood Sugar (RBS)", r"\b(?:RBS|Random Blood Sugar|GRBS)\s*[:=-]?\s*(\d+(?:\.\d+)?\s*(?:mg/dL|mmol/L)?)\b"),
        ("Post-Meal Blood Sugar (PPBS)", r"\b(?:PPBS|Postprandial Blood Sugar)\s*[:=-]?\s*(\d+(?:\.\d+)?\s*(?:mg/dL|mmol/L)?)\b"),
        ("HbA1c", r"\b(?:HbA1c)\s*[:=-]?\s*(\d+(?:\.\d+)?\s*%?)\b"),
        ("Serum Creatinine", r"\b(?:Serum\s+)?Creatinine\s*[:=-]?\s*(\d+(?:\.\d+)?\s*(?:mg/dL|umol/L)?)\b"),
        ("Oxygen Saturation (SpO2)", r"\b(?:SpO2|Oxygen Saturation)\s*[:=-]?\s*(\d{2,3}\s*%?)\b"),
        ("Temperature", r"\b(?:Temp|Temperature)\s*[:=-]?\s*(\d{2,3}(?:\.\d+)?\s*(?:°?[FC]|F|C)?)\b"),
    ]
    findings: list[dict[str, str]] = []
    source = text or ""
    for label, pat in patterns:
        match = re.search(pat, source, re.I)
        if match:
            val = re.sub(r"\s+", " ", match.group(1)).strip(" .,:;")
            if val:
                findings.append({"test": label, "value": val})
    return findings


def extract_document_header(text: str) -> dict[str, str | None]:
    patterns = {
        "patient_name": r"(?im)^\s*(?:patient(?:\s+name)?|name)\s*[:.-]\s*([^\n]{1,120}?)(?=\s+\b(?:age|sex|gender|date)\b\s*[:.-]?\s*|\s*$)",
        "age": r"(?i)\bage\s*[:.-]?\s*(\d{1,3})\s*(?:years?|yrs?)?\b",
        "sex": r"(?i)\b(?:sex|gender)\s*[:.-]?\s*(male|female|other|पुरुष|महिला|अन्य)\b",
        "doctor": r"(?im)^\s*(?:doctor\b|dr\.?\s+|prescriber\b|consulting doctor\b)\s*[:.-]?\s*([^\n]{1,120})",
        "hospital": r"(?im)^\s*(?:hospital|clinic|phc|chc|health centre|health center|facility)\s*[:.-]\s*([^\n]{1,140})",
        "diagnosis": r"(?im)^\s*(?:diagnosis(?:\s+recorded\s+by\s+the\s+hospital)?|final diagnosis|impression|condition)\s*[:.-]\s*([^\n]{1,240})",
    }
    result: dict[str, str | None] = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text or "")
        result[key] = match.group(1).strip(" .:-") if match else None
    source = text or ""
    date_match = re.search(r"(?i)\bdischarge\s+date\s*[:.-]\s*([0-9][^\s,;]*)", source)
    if not date_match:
        date_match = re.search(r"(?i)(?<!admission )\bdate\s*[:.-]\s*([0-9][^\s,;]*)", source)
    result["date"] = date_match.group(1).strip(" .:-") if date_match else None
    adm_match = re.search(r"(?i)\badmission\s+date\s*[:.-]\s*([0-9][^\s,;]*)", source)
    result["admission_date"] = adm_match.group(1).strip(" .:-") if adm_match else None
    fu_match = re.search(r"(?i)\b(?:follow.?up|review|next visit)(?:\s+date)?\s*(?:on|:|-)?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|in\s+\d+\s+days?)", source)
    result["follow_up_date"] = fu_match.group(1).strip(" .:-") if fu_match else None
    return result


def summarize_prescription(
    analysis: dict[str, Any],
    language: str = "en",
    allow_online: bool = False,
    document_type: str = "prescription",
) -> dict[str, Any]:
    """Render structured fields through fixed language phrases; never include OCR dump."""
    from app.services.phrase_service import LANGUAGE_NAMES, medicine_card, phrase, translate_free_text

    code = language if language in LANGUAGE_NAMES else "en"
    header = analysis.get("header", {})
    doc_kind = (document_type or analysis.get("document_type") or "prescription").strip().lower()
    lines = [phrase(code, "patient_date", patient=header.get("patient_name") or phrase(code, "not_listed"), date=header.get("date") or phrase(code, "not_listed"))]
    if header.get("age") or header.get("sex"):
        raw_sex = str(header.get("sex") or "").strip().casefold()
        sex_key = "gender_male" if raw_sex in {"male", "man", "पुरुष"} else "gender_female" if raw_sex in {"female", "woman", "महिला"} else "gender_other" if raw_sex in {"other", "अन्य"} else None
        sex = phrase(code, sex_key) if sex_key else (header.get("sex") or phrase(code, "not_listed"))
        lines.append(phrase(code, "patient_facts", age=header.get("age") or phrase(code, "not_listed"), sex=sex))
    if header.get("doctor") or header.get("hospital"):
        doc_parts = [p for p in (header.get("doctor"), header.get("hospital")) if p]
        lines.append(" · ".join(doc_parts))
    if doc_kind == "discharge_summary" and (header.get("admission_date") or header.get("date")):
        lines.append(f"Discharge summary: Admission {header.get('admission_date') or 'not listed'} · Discharge {header.get('date') or 'not listed'}.")

    symptoms = analysis.get("symptoms") or []
    if symptoms and doc_kind in {"discharge_summary", "medical_report", "lab_report"}:
        sym_text = ", ".join(symptoms)
        translated_sym = translate_free_text(sym_text, code, allow_online)
        lines.append(f"Symptoms recorded: {translated_sym['text']}.")

    diagnosis = header.get("diagnosis") or (analysis.get("identified_conditions") or [None])[0]
    if diagnosis:
        translated = translate_free_text(str(diagnosis), code, allow_online)
        lines.extend([phrase(code, "condition_heading"), phrase(code, "condition", condition=translated["text"])])

    lab_findings = analysis.get("lab_findings") or []
    if lab_findings:
        lab_summary = "; ".join(f"{item['test']}: {item['value']}" for item in lab_findings)
        lines.append(f"Recorded measurements / lab values: {lab_summary}. Ask your doctor to explain what these values mean for you.")

    lines.append(phrase(code, "medicines_heading"))
    cards = []
    for medicine in analysis.get("identified_medicines", []):
        card = medicine_card(medicine, code)
        cards.append(card)
        lines.extend([card["name"], card["take"], card["purpose"], card["caution"]])
        if card["possible_match"]:
            lines.append(phrase(code, "possible_match", medicine=card["name"], suggestion=card["possible_match"]))
        if card["unclear"] == "true":
            lines.append(phrase(code, "unclear_field", item=card["name"]))
    if not cards and doc_kind in {"prescription", "discharge_summary"}:
        lines.append(phrase(code, "no_medicines"))

    advice = [item["source_text"] for item in analysis.get("treatment_instructions", []) if item["category"] in {"advice", "diet", "rest"}]
    if advice:
        lines.append(phrase(code, "advice_heading"))
        for item in advice:
            translation = translate_free_text(item, code, allow_online)
            lines.append(phrase(code, "advice_line", text=translation["text"]))

    follow_up = [item["source_text"] for item in analysis.get("treatment_instructions", []) if item["category"] == "follow_up"]
    if follow_up:
        lines.append(phrase(code, "follow_up_heading"))
        for item in follow_up:
            translation = translate_free_text(item, code, allow_online)
            lines.append(phrase(code, "follow_up_line", text=translation["text"]))

    warnings = [item["source_text"] for item in analysis.get("treatment_instructions", []) if item["category"] == "warning_signs"]
    lines.append(phrase(code, "urgent_heading"))
    for warning in warnings or [phrase(code, "urgent_line")]:
        lines.append(translate_free_text(warning, code, allow_online)["text"] if warnings else warning)

    other_words = words_explained(str(analysis.get("original_text") or ""), code)
    if other_words:
        lines.append(phrase(code, "words_explained_heading"))
        lines.extend(f"{item['word']}: {item['meaning']}" for item in other_words[:12])
    lines.append(phrase(code, "safety_note"))
    return {"text": "\n".join(line for line in lines if line), "medicine_cards": cards, "language": code, "reviewed": False}


def process_prescription_with_ai(
    prescription_text: str,
    document_id: int,
    document_type: str = "prescription",
) -> dict[str, Any]:
    clean_text = (prescription_text or "").strip()
    doc_kind = (document_type or "prescription").strip().lower()
    medicines = extract_medicines_from_text(clean_text)
    conditions = extract_conditions(clean_text)
    symptoms = extract_symptoms(clean_text)
    lab_findings = extract_lab_findings(clean_text)
    instructions = extract_treatment_instructions(clean_text)
    notes = extract_doctor_notes_and_warnings(clean_text)
    header = extract_document_header(clean_text)
    analysis = {
        "document_type": doc_kind,
        "original_text": clean_text,
        "header": header,
        "symptoms": symptoms,
        "lab_findings": lab_findings,
        "identified_medicines": medicines,
        "identified_conditions": conditions,
        "treatment_instructions": instructions,
    }
    english = summarize_prescription(analysis, "en", document_type=doc_kind)
    hindi = summarize_prescription(analysis, "hi", document_type=doc_kind)
    doctor_info = {
        "doctor_name": header.get("doctor"),
        "hospital_name": header.get("hospital"),
        "visit_or_discharge_date": header.get("date"),
        "admission_date": header.get("admission_date"),
        "follow_up_date": header.get("follow_up_date"),
    }
    uncertain_count = sum(1 for m in medicines if m.get("unclear_fields") or m.get("possible_match"))
    return {
        "document_id": document_id,
        "document_type": doc_kind,
        "original_text": clean_text,
        "header": header,
        "patient_name": header.get("patient_name"),
        "date": header.get("date"),
        "diagnosis": header.get("diagnosis"),
        "symptoms": symptoms,
        "doctor_info": doctor_info,
        "lab_findings": lab_findings,
        "extracted_entities": {
            "document_type": doc_kind,
            "patient_name": header.get("patient_name"),
            "age": header.get("age"),
            "sex": header.get("sex"),
            "doctor_info": doctor_info,
            "symptoms": symptoms,
            "diagnosis": header.get("diagnosis"),
            "identified_conditions": conditions,
            "lab_findings": lab_findings,
            "medicines_count": len(medicines),
            "uncertain_medicines_count": uncertain_count,
        },
        "medicines": medicines,
        "identified_medicines": medicines,
        "identified_conditions": conditions,
        "treatment_instructions": instructions,
        "doctor_notes": notes["doctor_notes"],
        "warnings": notes["warnings"],
        "simplified_english": english["text"],
        "simplified_hindi": hindi["text"],
        "medicine_cards_en": english["medicine_cards"],
        "medicine_cards_hi": hindi["medicine_cards"],
        "safety_disclaimer_en": EMERGENCY_DISCLAIMER["en"],
        "safety_disclaimer_hi": EMERGENCY_DISCLAIMER["hi"],
    }
