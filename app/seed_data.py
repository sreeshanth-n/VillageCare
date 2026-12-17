"""Create demo accounts and insert missing public health guides safely."""

import json
from pathlib import Path
from sqlalchemy import func
from sqlalchemy.orm import Session
import re

from app.auth import hash_password
from app.health_guides import HEALTH_GUIDES
from app.models import Admin, HealthcareContent, HealthcareWorker, Patient, User, Facility, RecommendationRule


def migrate_seeded_worker_labels(db: Session) -> bool:
    """Replace only recognized default labels on the seeded worker account."""
    user = db.query(User).filter(User.username == "worker1", User.role == "healthcare_worker").first()
    worker = user.worker_profile if user else None
    if not user or not worker:
        return False

    legacy_emails = {
        "sunita." + "as" + "ha@villagecare.local",
        "sunita." + "as" + "ha@ruralhealth.org",
    }
    legacy_qualifications = {
        "A" + "SHA community health worker",
        "Senior A" + "SHA Worker",
    }
    changed = False
    if user.email in legacy_emails:
        email_in_use = db.query(User.id).filter(
            User.email == "sunita.worker@ruralhealth.org",
            User.id != user.id,
        ).first()
        if not email_in_use:
            user.email = "sunita.worker@ruralhealth.org"
            changed = True
    if worker.qualification in legacy_qualifications:
        worker.qualification = "Community Health Worker"
        changed = True
    return changed


def _next_code(db: Session, model, prefix: str, width: int) -> str:
    last_id = db.query(func.max(model.id)).scalar() or 0
    return f"{prefix}-{last_id + 1:0{width}d}"


def _seed_demo_accounts(db: Session) -> None:
    admin = db.query(User).filter(User.username == "admin").first()
    if not admin:
        admin = User(
            username="admin", full_name="Dr. Rajesh Gupta", email="admin@villagecare.local",
            hashed_password=hash_password("adminpassword123"), role="admin", preferred_language="en", is_active=True,
        )
        db.add(admin)
        db.flush()
        db.add(Admin(user_id=admin.id, admin_code=_next_code(db, Admin, "ADM", 3), department="Community Health", phone="9876543210"))

    worker_user = db.query(User).filter(User.username == "worker1").first()
    worker = worker_user.worker_profile if worker_user else None
    if not worker_user:
        worker_user = User(
            username="worker1", full_name="Sunita Sharma", email="sunita.worker@ruralhealth.org",
            hashed_password=hash_password("password123"), role="healthcare_worker", preferred_language="hi", is_active=True,
        )
        db.add(worker_user)
        db.flush()
        worker = HealthcareWorker(
            user_id=worker_user.id, worker_code=_next_code(db, HealthcareWorker, "HW", 4),
            qualification="Community Health Worker", phc_center="Rampur Primary Health Centre",
            assigned_village="Rampur", phone="9123456780",
        )
        db.add(worker)
        db.flush()

    patient_user = db.query(User).filter(User.username == "patient1").first()
    if not patient_user:
        patient_user = User(
            username="patient1", full_name="Ramesh Kumar", email="ramesh@villagecare.local",
            hashed_password=hash_password("password123"), role="patient", preferred_language="hi", is_active=True,
        )
        db.add(patient_user)
        db.flush()
        db.add(Patient(
            user_id=patient_user.id, patient_code=_next_code(db, Patient, "PAT", 4), age=48,
            gender="Male", village="Rampur", phone="9898989898", preferred_language="hi",
            emergency_contact="9898989899", assigned_worker_id=worker.id if worker else None,
        ))


def seed_database(db: Session) -> None:
    """Insert only absent rows; existing accounts and guide edits are preserved."""
    try:
        _seed_demo_accounts(db)
        education_guides = json.loads((Path(__file__).resolve().parent / "data" / "education_guides.json").read_text(encoding="utf-8"))
        existing_titles = {title.strip().casefold() for (title,) in db.query(HealthcareContent.title_en).all() if title}
        existing_seed_keys = {key for (key,) in db.query(HealthcareContent.seed_key).filter(HealthcareContent.seed_key.isnot(None)).all()}
        for guide in education_guides:
            seed_key = "education-" + re.sub(r"[^a-z0-9]+", "-", guide["title_en"].casefold()).strip("-")
            if seed_key in existing_seed_keys or guide["title_en"].casefold() in existing_titles:
                continue
            db.add(HealthcareContent(**guide, seed_key=seed_key, is_active=True))
            existing_titles.add(guide["title_en"].casefold())
            existing_seed_keys.add(seed_key)
        rule_keys = ("missed_dose", "follow_up", "vaccine_due", "maternal", "elderly", "medicine_safety", "symptom_followup", "child", "chronic_followup")
        existing_rules = {key for (key,) in db.query(RecommendationRule.rule_key).all()}
        for rule_key in rule_keys:
            if rule_key not in existing_rules:
                db.add(RecommendationRule(rule_key=rule_key, enabled=True))
        for facility_file in ("facilities_telangana.json", "facilities_sample.json"):
            facility_rows = json.loads((Path(__file__).resolve().parent / "data" / facility_file).read_text(encoding="utf-8"))
            for row in facility_rows:
                facility = dict(row)
                is_sample = bool(facility.get("sample_data", False))
                facility.setdefault("verified", not is_sample)
                facility.setdefault("address", f"{facility.get('locality', '')}, {facility.get('district', '')}".strip(", "))
                exists = db.query(Facility).filter_by(name=facility["name"], district=facility["district"]).first()
                if not exists:
                    facility["services"] = json.dumps(facility["services"], ensure_ascii=False)
                    db.add(Facility(**facility))
                else:
                    if exists.sample_data and exists.verified:
                        exists.verified = False
                    if not exists.address:
                        exists.address = facility["address"]
        migrate_seeded_worker_labels(db)
        existing_titles = {
            title.strip().casefold()
            for (title,) in db.query(HealthcareContent.title_en).all()
            if title
        }
        existing_seed_keys = {key for (key,) in db.query(HealthcareContent.seed_key).filter(HealthcareContent.seed_key.isnot(None)).all()}
        for guide in HEALTH_GUIDES:
            seed_key = "guide-" + re.sub(r"[^a-z0-9]+", "-", guide["title_en"].casefold()).strip("-")
            if seed_key in existing_seed_keys or guide["title_en"].casefold() in existing_titles:
                continue
            db.add(HealthcareContent(**guide, seed_key=seed_key, is_active=True))
            existing_titles.add(guide["title_en"].casefold())
            existing_seed_keys.add(seed_key)
        db.commit()
    except Exception:
        db.rollback()
        raise
