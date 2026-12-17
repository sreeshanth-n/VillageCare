from typing import Optional, List
import json
import math
import re
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import HealthcareContent, User, Facility, Patient, MedicalDocument, DoseEvent, RecommendationRule, SharedHealthGuide
from app.schemas import ContentCreate, ContentUpdate, ContentOut, FacilityCreate, FacilityUpdate, RecommendationRulesUpdate
from app.auth import require_admin, require_any_authenticated, log_activity
from app.services.text_safety import replace_legacy_worker_labels
from app.services.recommendation_engine import build_recommendations, EDUCATIONAL_DISTINCTION
from app.data.vaccination_schedule import VACCINATION_SCHEDULE

router = APIRouter(prefix="/api/healthcare", tags=["Healthcare Information & Education"])

RECOMMENDATION_RULE_KEYS = {"missed_dose", "follow_up", "vaccine_due", "maternal", "elderly",
                            "medicine_safety", "symptom_followup", "child", "chronic_followup"}


@router.get("/vaccinations")
def calculate_vaccination_dates(date_of_birth: date = Query(...), language: str = Query("en", pattern="^(en|hi)$")):
    today = date.today()
    if date_of_birth > today or date_of_birth < date(1900, 1, 1):
        raise HTTPException(status_code=422, detail="Enter a valid date of birth.")
    due = []
    for item in VACCINATION_SCHEDULE:
        if "age_days" in item:
            due_date = date_of_birth + timedelta(days=item["age_days"])
        else:
            months = item["age_months"]
            year = date_of_birth.year + (date_of_birth.month - 1 + months) // 12
            month = (date_of_birth.month - 1 + months) % 12 + 1
            day = min(date_of_birth.day, [31, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28,
                                          31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
            due_date = date(year, month, day)
        status_value = "estimated_due" if today - timedelta(days=30) <= due_date <= today else ("past_estimate" if due_date < today - timedelta(days=30) else "upcoming")
        due.append({"date": due_date.isoformat(), "label": item[f"label_{language}"],
                    "vaccines": item[f"vaccines_{language}"], "status": status_value})
    return {"dates": due, "notice_en": "Estimated routine dates only. Confirm the current schedule and doses already given with a health centre.",
            "notice_hi": "ये केवल अनुमानित नियमित तारीखें हैं। वर्तमान कार्यक्रम और पहले लगे टीकों की पुष्टि स्वास्थ्य केंद्र से करें।"}


@router.get("/recommendation-rules")
def get_recommendation_rules(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = {row.rule_key: row.enabled for row in db.query(RecommendationRule).all()}
    return {key: rows.get(key, True) for key in sorted(RECOMMENDATION_RULE_KEYS)}


@router.put("/recommendation-rules")
def update_recommendation_rules(data: RecommendationRulesUpdate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if set(data.rules) != RECOMMENDATION_RULE_KEYS:
        raise HTTPException(status_code=422, detail="Provide each recommendation rule exactly once.")
    for key, enabled in data.rules.items():
        row = db.query(RecommendationRule).filter_by(rule_key=key).first()
        if row:
            row.enabled = enabled
        else:
            db.add(RecommendationRule(rule_key=key, enabled=enabled))
    db.commit()
    return data.rules


def _recommendation_patient(db: Session, current_user: User, patient_id: Optional[int]) -> Patient:
    if current_user.role == "patient" and current_user.patient_profile:
        if patient_id and patient_id != current_user.patient_profile.id:
            raise HTTPException(status_code=403, detail="Patients can view only their own recommendations.")
        return current_user.patient_profile
    if current_user.role == "healthcare_worker" and current_user.worker_profile:
        if not patient_id:
            raise HTTPException(status_code=422, detail="Choose an assigned patient.")
        patient = db.query(Patient).filter_by(id=patient_id, assigned_worker_id=current_user.worker_profile.id).first()
        if not patient:
            raise HTTPException(status_code=403, detail="This patient is not assigned to you.")
        return patient
    raise HTTPException(status_code=403, detail="Recommendations are available to patients and their assigned healthcare workers.")


@router.get("/recommendations")
def get_recommendations(patient_id: Optional[int] = None, child_dob: Optional[date] = None,
                        recent_symptom: Optional[str] = Query(None, max_length=100),
                        current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    patient = _recommendation_patient(db, current_user, patient_id)
    supported_types = ("prescription", "discharge_summary", "medical_report", "lab_report")
    docs = db.query(MedicalDocument).filter(
        MedicalDocument.patient_id == patient.id,
        MedicalDocument.document_type.in_(supported_types),
    ).all()
    reviewed = [doc for doc in docs if doc.ocr_result and doc.ocr_result.is_verified]
    reviewed_texts = []
    medicines = []
    for doc in reviewed:
        text_part = doc.ocr_result.corrected_text or doc.ocr_result.raw_text or ""
        translated = doc.translated_info
        if translated:
            if translated.doctor_notes:
                text_part += f" {translated.doctor_notes}"
            if translated.warnings:
                text_part += f" {translated.warnings}"
            if translated.simplified_english:
                text_part += f" {translated.simplified_english}"
            if translated.extracted_medicines_json:
                try:
                    medicines.extend(json.loads(translated.extracted_medicines_json))
                except (TypeError, ValueError):
                    pass
        reviewed_texts.append(text_part)
    all_text = " ".join(reviewed_texts).casefold()
    today = date.today()
    follow_up_due = False
    for match in re.finditer(r"(?:follow[ -]?up|review|return|next visit)[^\n]{0,80}", all_text):
        for raw_date in re.findall(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2})\b", match.group(0)):
            for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y"):
                try:
                    follow_up_due = datetime.strptime(raw_date, fmt).date() <= today + timedelta(days=30)
                    break
                except ValueError:
                    continue
    missed = db.query(DoseEvent).filter_by(patient_id=patient.id, status="missed").count()
    child_due = False
    if child_dob:
        schedule_result = calculate_vaccination_dates(child_dob, "en")
        child_due = any(item["status"] == "estimated_due" for item in schedule_result["dates"])
    rules = {row.rule_key for row in db.query(RecommendationRule).filter_by(enabled=True).all()}
    if not db.query(RecommendationRule.id).first():
        rules = set(RECOMMENDATION_RULE_KEYS)
    cards = build_recommendations({"age": patient.age, "reviewed_texts": reviewed_texts,
                                   "reviewed_medicines": len(medicines) > 0, "missed_doses": missed,
                                   "follow_up_due": follow_up_due,
                                   "pregnancy_context": any(term in all_text for term in ("pregnan", "antenatal", "anc", "maternal")),
                                   "chronic_context": any(term in all_text for term in ("hypertension", "blood pressure", "diabetes", "blood sugar", "asthma", "thyroid")),
                                   "gender": patient.gender,
                                   "child_vaccine_due": child_due,
                                   "recent_symptom": bool(recent_symptom and recent_symptom.strip())}, rules)
    language = patient.preferred_language if patient.preferred_language in {"en", "hi", "te", "ta"} else "en"
    for card in cards:
        card["title"] = card.get(f"title_{language}") or card.get("title_en")
        card["content"] = card.get(f"content_{language}") or card.get("content_en")
        card["why"] = card.get(f"why_{language}") or card.get("why_en")
        card["is_educational_only"] = True
    return {
        "language": language,
        "educational_disclaimer": EDUCATIONAL_DISTINCTION.get(language, EDUCATIONAL_DISTINCTION["en"]),
        "reviewed_document_count": len(reviewed),
        "recommendations": cards,
    }


@router.get("/shared-guides")
def list_shared_guides(
    patient_id: Optional[int] = None,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    patient = _recommendation_patient(db, current_user, patient_id)
    rows = db.query(SharedHealthGuide).filter(
        SharedHealthGuide.patient_id == patient.id
    ).order_by(SharedHealthGuide.created_at.desc(), SharedHealthGuide.id.desc()).all()
    items = []
    for row in rows:
        guide = row.content
        if not guide or not guide.is_active:
            continue
        items.append({
            "id": row.id,
            "content_id": guide.id,
            "category": guide.category,
            "title_en": replace_legacy_worker_labels(guide.title_en),
            "title_hi": replace_legacy_worker_labels(guide.title_hi),
            "content_en": replace_legacy_worker_labels(guide.content_en),
            "content_hi": replace_legacy_worker_labels(guide.content_hi),
            "note": replace_legacy_worker_labels(row.note) if row.note else "",
            "shared_by": row.worker.user.full_name if row.worker and row.worker.user else "Healthcare Worker",
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "is_educational_only": True,
        })
    return {"patient_id": patient.id, "shared_guides": items}

SYMPTOM_GUIDES = {
    "fever": "Fever", "hot": "Fever", "temperature": "Fever", "bukhar": "Fever", "बुखार": "Fever",
    "diarrhea": "Loose motions and ORS", "diarrhoea": "Loose motions and ORS", "loose motion": "Loose motions and ORS", "loose stool": "Loose motions and ORS", "दस्त": "Loose motions and ORS",
    "cough": "Cough and breathing infection", "breathing": "Cough and breathing infection", "खांसी": "Cough and breathing infection", "खाँसी": "Cough and breathing infection",
    "weakness": "Anaemia and low blood", "tired": "Anaemia and low blood", "fatigue": "Anaemia and low blood", "कमजोरी": "Anaemia and low blood",
    "rash": "Skin rash or itching", "itch": "Skin rash or itching", "खुजली": "Skin rash or itching",
    "eye": "Eye redness or irritation", "red eye": "Eye redness or irritation",
    "tooth": "Toothache and mouth care", "mouth": "Toothache and mouth care", "दांत": "Toothache and mouth care", "दाँत": "Toothache and mouth care",
    "snakebite": "Snakebite first aid", "snake bite": "Snakebite first aid", "snake": "Snakebite first aid", "साँप": "Snakebite first aid",
    "pregnancy": "Pregnancy check-ups", "pregnant": "Pregnancy check-ups", "गर्भ": "Pregnancy check-ups",
    "newborn": "Newborn care", "baby": "Newborn care", "नवजात": "Newborn care",
    "cut": "Small cuts and wounds", "wound": "Small cuts and wounds", "घाव": "Small cuts and wounds",
    "heat": "Heat and dehydration", "dehydration": "Heat and dehydration", "गर्मी": "Heat and dehydration",
    "dengue": "Dengue", "malaria": "Malaria", "tuberculosis": "Tuberculosis (TB)", "tb": "Tuberculosis (TB)",
    "diabetes": "Diabetes", "sugar": "Diabetes", "blood pressure": "High blood pressure", "hypertension": "High blood pressure",
    "malnutrition": "Poor appetite and undernutrition", "not eating": "Poor appetite and undernutrition",
}

EMERGENCY_SERVICES = {
    "ambulance": {
        "number": "108",
        "title_en": "Emergency Ambulance Service (24/7)",
        "title_hi": "आपातकालीन एम्बुलेंस सेवा (24 घंटे)",
        "desc_en": "Call for transport to the nearest government hospital or health centre in an emergency.",
        "desc_hi": "आपात स्थिति में पास के सरकारी अस्पताल या स्वास्थ्य केंद्र तक जाने के लिए फोन करें।",
    },
    "maternal_child": {
        "number": "102",
        "title_en": "Pregnancy and Newborn Transport",
        "title_hi": "गर्भवती महिलाओं और नवजात के लिए वाहन सेवा",
        "desc_en": "Ask about transport for pregnancy care, delivery, or a sick infant.",
        "desc_hi": "गर्भावस्था की देखभाल, प्रसव या बीमार शिशु के लिए वाहन सहायता माँगें।",
    },
    "health_helpline": {
        "number": "104",
        "title_en": "Health Information Helpline",
        "title_hi": "स्वास्थ्य जानकारी हेल्पलाइन",
        "desc_en": "Ask for general health information and details about nearby health services.",
        "desc_hi": "सामान्य स्वास्थ्य जानकारी और पास की स्वास्थ्य सेवाओं के बारे में पूछें।",
    },
}
NATIONAL_EMERGENCY_NUMBERS = ["108", "102", "112", "104", "181", "1098"]


KNOWN_LOCATION_CENTROIDS = {
    "hyderabad": (17.3850, 78.4867, "Hyderabad, Telangana"),
    "secunderabad": (17.4399, 78.4983, "Secunderabad, Telangana"),
    "ranga reddy": (17.4000, 78.3800, "Ranga Reddy, Telangana"),
    "rangareddy": (17.4000, 78.3800, "Ranga Reddy, Telangana"),
    "kondapur": (17.4650, 78.3640, "Kondapur, Ranga Reddy"),
    "golconda": (17.38526, 78.40261, "Golconda, Hyderabad"),
    "nallakunta": (17.39550, 78.50244, "Nallakunta, Hyderabad"),
    "afzal gunj": (17.37295, 78.47427, "Afzal Gunj, Hyderabad"),
    "king koti": (17.39368, 78.48240, "King Koti, Hyderabad"),
    "musheerabad": (17.42412, 78.50200, "Musheerabad, Secunderabad"),
    "500001": (17.3850, 78.4867, "Hyderabad PIN 500001"),
    "500008": (17.38526, 78.40261, "Golconda PIN 500008"),
    "500020": (17.4100, 78.5000, "Secunderabad PIN 500020"),
    "500084": (17.4650, 78.3640, "Kondapur PIN 500084"),
    "sitapur": (27.5670, 80.6800, "Sitapur District"),
    "rampur": (27.5660, 80.6800, "Rampur, Sitapur"),
    "barabanki": (26.9320, 81.1970, "Barabanki District"),
    "nawabganj": (26.9320, 81.1970, "Nawabganj, Barabanki"),
}


def _facility_out(facility: Facility, origin=None):
    distance = None
    if origin and facility.latitude is not None and facility.longitude is not None:
        lat1, lon1 = map(math.radians, origin)
        lat2, lon2 = map(math.radians, (facility.latitude, facility.longitude))
        dlat, dlon = lat2 - lat1, lon2 - lon1
        a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        distance = round(6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)
    address_text = (facility.address or "").strip()
    if not address_text:
        if facility.district and facility.district.casefold() in (facility.locality or "").casefold():
            address_text = facility.locality
        else:
            address_text = f"{facility.locality}, {facility.district}".strip(", ")
    verified_flag = bool(getattr(facility, "verified", not facility.sample_data)) and not bool(facility.sample_data)
    return {
        "id": facility.id,
        "name": facility.name,
        "facility_type": facility.facility_type,
        "district": facility.district,
        "locality": facility.locality,
        "address": address_text,
        "latitude": facility.latitude,
        "longitude": facility.longitude,
        "open_24x7": facility.open_24x7,
        "services": json.loads(facility.services or "[]"),
        "phone": facility.phone,
        "sample_data": facility.sample_data,
        "verified": verified_flag,
        "distance_km": distance,
    }


def _resolve_manual_origin(query_text: Optional[str], db_rows: List[Facility]):
    cleaned = " ".join((query_text or "").strip().split())
    if not cleaned:
        return None
    norm = cleaned.casefold()
    if norm in KNOWN_LOCATION_CENTROIDS:
        lat, lon, label = KNOWN_LOCATION_CENTROIDS[norm]
        return {"latitude": lat, "longitude": lon, "label": label}
    for key, (lat, lon, label) in KNOWN_LOCATION_CENTROIDS.items():
        if key in norm or (len(norm) >= 3 and norm in key):
            return {"latitude": lat, "longitude": lon, "label": label}
    matched_coords = [
        row for row in db_rows
        if row.latitude is not None and row.longitude is not None and (
            norm in (row.name or "").casefold()
            or norm in (row.district or "").casefold()
            or norm in (row.locality or "").casefold()
            or norm in (row.address or "").casefold()
        )
    ]
    if matched_coords:
        avg_lat = round(sum(r.latitude for r in matched_coords) / len(matched_coords), 5)
        avg_lon = round(sum(r.longitude for r in matched_coords) / len(matched_coords), 5)
        return {"latitude": avg_lat, "longitude": avg_lon, "label": f"Area matching \"{cleaned}\""}
    return None


@router.get("/emergency")
def get_emergency_contacts():
    return {"numbers": NATIONAL_EMERGENCY_NUMBERS, **EMERGENCY_SERVICES}


@router.get("/first-aid")
def get_first_aid_guides():
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "data" / "first_aid_guides.json"
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/facilities")
def list_facilities(
    district: Optional[str] = None,
    facility_type: Optional[str] = None,
    query: Optional[str] = Query(None, max_length=120),
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: Optional[float] = Query(None, gt=0, le=2000),
    verified_only: Optional[bool] = None,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    q = db.query(Facility)
    if district:
        q = q.filter(Facility.district.ilike(district.strip()))
    if facility_type:
        q = q.filter(Facility.facility_type == facility_type)
    if verified_only is True:
        q = q.filter(Facility.verified.is_(True), Facility.sample_data.is_(False))
    rows = q.all()
    search_norm = " ".join((query or "").strip().split()).casefold()
    resolved = _resolve_manual_origin(query, rows) if (search_norm and (latitude is None or longitude is None)) else None
    origin = (latitude, longitude) if latitude is not None and longitude is not None else (
        (resolved["latitude"], resolved["longitude"]) if resolved else None
    )
    if search_norm and not resolved:
        rows = [
            row for row in rows
            if search_norm in (row.name or "").casefold()
            or search_norm in (row.district or "").casefold()
            or search_norm in (row.locality or "").casefold()
            or search_norm in (row.address or "").casefold()
        ]
    results = [_facility_out(row, origin) for row in rows]
    if origin and radius_km is not None:
        results = [item for item in results if item["distance_km"] is not None and item["distance_km"] <= radius_km]
    if origin:
        results.sort(key=lambda item: (item["distance_km"] if item["distance_km"] is not None else float("inf"), item["name"].casefold()))
    else:
        results.sort(key=lambda item: (not item["verified"], item["district"].casefold(), item["name"].casefold()))
    return results


@router.get("/facilities/search")
def search_facilities(
    district: Optional[str] = None,
    facility_type: Optional[str] = None,
    query: Optional[str] = Query(None, max_length=120),
    latitude: Optional[float] = Query(None, ge=-90, le=90),
    longitude: Optional[float] = Query(None, ge=-180, le=180),
    radius_km: Optional[float] = Query(None, gt=0, le=2000),
    verified_only: Optional[bool] = None,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    q = db.query(Facility)
    if district:
        q = q.filter(Facility.district.ilike(district.strip()))
    if facility_type:
        q = q.filter(Facility.facility_type == facility_type)
    if verified_only is True:
        q = q.filter(Facility.verified.is_(True), Facility.sample_data.is_(False))
    rows = q.all()

    cleaned_query = " ".join((query or "").strip().split())
    search_norm = cleaned_query.casefold()
    origin = None
    origin_source = "none"
    origin_label = None

    if latitude is not None and longitude is not None:
        origin = (latitude, longitude)
        origin_source = "gps"
        origin_label = f"{latitude:.4f}, {longitude:.4f}"
    elif search_norm:
        resolved = _resolve_manual_origin(cleaned_query, rows)
        if resolved:
            origin = (resolved["latitude"], resolved["longitude"])
            origin_source = "manual"
            origin_label = resolved["label"]

    if search_norm and origin_source != "manual":
        rows = [
            row for row in rows
            if search_norm in (row.name or "").casefold()
            or search_norm in (row.district or "").casefold()
            or search_norm in (row.locality or "").casefold()
            or search_norm in (row.address or "").casefold()
        ]
    elif search_norm and origin_source == "manual":
        # Prefer showing both facilities within radius of resolved manual area AND exact text matches if outside radius
        all_mapped = [_facility_out(row, origin) for row in rows]
        if radius_km is not None:
            within = [
                item for item in all_mapped
                if (item["distance_km"] is not None and item["distance_km"] <= radius_km)
                or search_norm in item["name"].casefold()
                or search_norm in item["district"].casefold()
                or search_norm in item["locality"].casefold()
                or search_norm in (item["address"] or "").casefold()
            ]
            within.sort(key=lambda item: (item["distance_km"] if item["distance_km"] is not None else float("inf"), item["name"].casefold()))
            outside_count = max(0, len(all_mapped) - len(within))
            return {
                "origin": {"latitude": origin[0], "longitude": origin[1], "source": origin_source, "label": origin_label},
                "radius_km": radius_km,
                "query": cleaned_query or None,
                "total_count": len(within),
                "outside_radius_count": outside_count,
                "facilities": within,
            }

    all_out = [_facility_out(row, origin) for row in rows]
    outside_count = 0
    if origin and radius_km is not None:
        filtered = [item for item in all_out if item["distance_km"] is not None and item["distance_km"] <= radius_km]
        outside_count = max(0, len(all_out) - len(filtered))
        results = filtered
    else:
        results = all_out

    if origin:
        results.sort(key=lambda item: (item["distance_km"] if item["distance_km"] is not None else float("inf"), item["name"].casefold()))
    else:
        results.sort(key=lambda item: (not item["verified"], item["district"].casefold(), item["name"].casefold()))

    return {
        "origin": (
            {"latitude": origin[0], "longitude": origin[1], "source": origin_source, "label": origin_label}
            if origin else {"latitude": None, "longitude": None, "source": "none", "label": None}
        ),
        "radius_km": radius_km,
        "query": cleaned_query or None,
        "total_count": len(results),
        "outside_radius_count": outside_count,
        "facilities": results,
    }


@router.post("/facilities", status_code=201)
def create_facility(data: FacilityCreate, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = Facility(**{**data.model_dump(exclude={"services"}), "services": json.dumps(data.services, ensure_ascii=False)})
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A facility with this name and district already exists.")
    db.refresh(item)
    return _facility_out(item)


@router.put("/facilities/{facility_id}")
def update_facility(facility_id: int, data: FacilityUpdate,
                    current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = db.query(Facility).filter_by(id=facility_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Facility not found.")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(item, key, json.dumps(value, ensure_ascii=False) if key == "services" else value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Another facility with this name and district already exists.")
    db.refresh(item)
    return _facility_out(item)


@router.delete("/facilities/{facility_id}")
def delete_facility(facility_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    item = db.query(Facility).filter_by(id=facility_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Facility not found.")
    db.delete(item)
    db.commit()
    return {"message": "Facility removed."}


@router.get("/symptoms")
def list_symptom_topics(db: Session = Depends(get_db)):
    rows = db.query(HealthcareContent.title_en, HealthcareContent.title_hi).filter(
        HealthcareContent.is_active.is_(True)
    ).order_by(HealthcareContent.title_en).all()
    return {"topics": [{"title_en": replace_legacy_worker_labels(row.title_en), "title_hi": replace_legacy_worker_labels(row.title_hi)} for row in rows]}


@router.get("/symptoms/explain")
def explain_symptom(query: str = Query(..., min_length=1, max_length=100), db: Session = Depends(get_db)):
    term = " ".join(query.strip().casefold().split())
    title = SYMPTOM_GUIDES.get(term)
    if not title:
        title = next((guide for keyword, guide in SYMPTOM_GUIDES.items() if keyword in term), None)
    if not title:
        raise HTTPException(status_code=404, detail="No guide matches that symptom. Try fever, cough, loose motions, weakness, rash, eye, tooth, or a snakebite.")
    guide = db.query(HealthcareContent).filter(
        HealthcareContent.title_en == title,
        HealthcareContent.is_active.is_(True),
    ).first()
    if not guide:
        raise HTTPException(status_code=404, detail="The health guide is not available right now. Ask a health worker for help.")
    return {
        "query": query.strip(),
        "guide_id": guide.id,
        "title_en": guide.title_en,
        "title_hi": guide.title_hi,
        "explanation_en": "This symptom can have many causes. This guide shares general information and cannot tell what is causing your symptom.",
        "explanation_hi": "इस लक्षण के कई कारण हो सकते हैं। यह जानकारी सामान्य है और लक्षण का कारण तय नहीं करती।",
        "home_care_en": replace_legacy_worker_labels(guide.content_en),
        "home_care_hi": replace_legacy_worker_labels(guide.content_hi),
        "when_to_get_help_en": guide.emergency_warning_en or "Contact a doctor or health worker if the symptom continues, gets worse, or worries you.",
        "when_to_get_help_hi": guide.emergency_warning_hi or "लक्षण बना रहे, बढ़े या चिंता हो तो डॉक्टर या स्वास्थ्यकर्मी से मिलें।",
        "safety_note_en": "This is not a diagnosis. Contact a doctor or health worker for personal advice. Get urgent help for severe symptoms.",
        "safety_note_hi": "यह बीमारी की जाँच नहीं है। अपनी स्थिति के लिए डॉक्टर या स्वास्थ्यकर्मी से पूछें। गंभीर लक्षण हों तो तुरंत मदद लें।",
    }

@router.get("/content", response_model=List[ContentOut])
def get_healthcare_content(
    category: Optional[str] = Query(None, description="Category filter"),
    db: Session = Depends(get_db)
):
    query = db.query(HealthcareContent).filter(HealthcareContent.is_active == True)
    if category:
        query = query.filter(HealthcareContent.category == category)
    rows = query.order_by(HealthcareContent.id.asc()).all()
    return [
        {field: replace_legacy_worker_labels(getattr(row, field)) if isinstance(getattr(row, field), str) else getattr(row, field)
         for field in ContentOut.model_fields}
        for row in rows
    ]

@router.get("/content/{content_id}", response_model=ContentOut)
def get_content_by_id(content_id: int, db: Session = Depends(get_db)):
    item = db.query(HealthcareContent).filter(HealthcareContent.id == content_id, HealthcareContent.is_active.is_(True)).first()
    if not item:
        raise HTTPException(status_code=404, detail="Healthcare content not found.")
    return {field: replace_legacy_worker_labels(getattr(item, field)) if isinstance(getattr(item, field), str) else getattr(item, field)
            for field in ContentOut.model_fields}

@router.post("/content", response_model=ContentOut)
def create_healthcare_content(
    data: ContentCreate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    content = HealthcareContent(
        category=data.category,
        title_en=data.title_en,
        title_hi=data.title_hi,
        content_en=data.content_en,
        content_hi=data.content_hi,
        emergency_warning_en=data.emergency_warning_en,
        emergency_warning_hi=data.emergency_warning_hi,
        icon=data.icon or "activity",
        is_active=data.is_active if data.is_active is not None else True
    )
    db.add(content)
    db.commit()
    db.refresh(content)
    log_activity(db, current_user.id, "CREATE_HEALTH_CONTENT", f"Created healthcare guide: {content.title_en}")
    return {field: replace_legacy_worker_labels(getattr(content, field)) if isinstance(getattr(content, field), str) else getattr(content, field)
            for field in ContentOut.model_fields}

@router.put("/content/{content_id}", response_model=ContentOut)
def update_healthcare_content(
    content_id: int,
    data: ContentUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    content = db.query(HealthcareContent).filter(HealthcareContent.id == content_id, HealthcareContent.is_active.is_(True)).first()
    if not content:
        raise HTTPException(status_code=404, detail="Content not found.")

    if data.category is not None:
        content.category = data.category
    if data.title_en is not None:
        content.title_en = data.title_en
    if data.title_hi is not None:
        content.title_hi = data.title_hi
    if data.content_en is not None:
        content.content_en = data.content_en
    if data.content_hi is not None:
        content.content_hi = data.content_hi
    if data.emergency_warning_en is not None:
        content.emergency_warning_en = data.emergency_warning_en
    if data.emergency_warning_hi is not None:
        content.emergency_warning_hi = data.emergency_warning_hi
    if data.icon is not None:
        content.icon = data.icon
    if data.is_active is not None:
        content.is_active = data.is_active

    db.commit()
    db.refresh(content)
    log_activity(db, current_user.id, "UPDATE_HEALTH_CONTENT", f"Updated guide: {content.title_en}")
    return {field: replace_legacy_worker_labels(getattr(content, field)) if isinstance(getattr(content, field), str) else getattr(content, field)
            for field in ContentOut.model_fields}

@router.delete("/content/{content_id}")
def delete_healthcare_content(
    content_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    content = db.query(HealthcareContent).filter(HealthcareContent.id == content_id, HealthcareContent.is_active.is_(True)).first()
    if not content:
        raise HTTPException(status_code=404, detail="Content not found.")

    content.is_active = False
    db.commit()
    log_activity(db, current_user.id, "DELETE_HEALTH_CONTENT", f"Deleted guide ID {content_id}")
    return {"message": "Healthcare content deleted successfully."}
