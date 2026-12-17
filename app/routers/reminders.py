import json
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Patient, MedicalDocument, MedicationSchedule, TranslatedMedicalInformation, DoseEvent
from app.schemas import ScheduleCreate, ScheduleUpdate, ScheduleOut, PrescriptionReminderRequest
from app.auth import get_current_user, require_any_authenticated, log_activity
from app.config import ROLE_PATIENT, ROLE_WORKER, ROLE_ADMIN
from app.document_access import get_accessible_document

router = APIRouter(prefix="/api/reminders", tags=["Medication Reminders"])


def _can_access_patient(user, patient_id, db):
    if user.role == ROLE_PATIENT:
        return bool(user.patient_profile and user.patient_profile.id == patient_id)
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if user.role == ROLE_WORKER:
        return bool(patient and patient.assigned_worker_id == (user.worker_profile.id if user.worker_profile else None))
    return user.role == ROLE_ADMIN and patient is not None


@router.get("/due")
def get_due_events(current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    from app.services.reminder_scheduler import list_open_events
    if current_user.role == ROLE_PATIENT:
        patient_ids = [current_user.patient_profile.id] if current_user.patient_profile else []
    elif current_user.role == ROLE_WORKER and current_user.worker_profile:
        patient_ids = [p.id for p in current_user.worker_profile.assigned_patients]
    else:
        patient_ids = [p.id for p in db.query(Patient.id).all()]
    events = [event for patient_id in patient_ids for event in list_open_events(db, patient_id)]
    return [{"id": e.id, "schedule_id": e.schedule_id, "medicine_name": e.schedule.medicine_name,
             "dosage": e.schedule.dosage, "timing": e.schedule.timing, "status": e.status,
             "due_at_utc": e.due_at_utc.isoformat()} for e in events]


@router.post("/events/{event_id}/{action}")
def update_dose_event(event_id: int, action: str, current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    from app.services.reminder_scheduler import log_dose_action
    event = db.query(DoseEvent).filter(DoseEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Dose reminder not found.")
    if not _can_access_patient(current_user, event.patient_id, db):
        raise HTTPException(status_code=403, detail="Access denied to this dose reminder.")
    try:
        log_dose_action(db, event, action)
    except ValueError:
        raise HTTPException(status_code=400, detail="Choose taken, skip, snooze10, or snooze30.")
    return {"id": event.id, "status": event.status, "snoozed_until_utc": event.snoozed_until_utc.isoformat() if event.snoozed_until_utc else None}

@router.get("", response_model=List[ScheduleOut])
def get_medication_schedules(
    patient_id: Optional[int] = None,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    query = db.query(MedicationSchedule)

    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            return []
        if patient_id is not None and patient_id != current_user.patient_profile.id:
            raise HTTPException(status_code=403, detail="You can only view your own reminders.")
        query = query.filter(MedicationSchedule.patient_id == current_user.patient_profile.id)
    elif current_user.role == ROLE_WORKER:
        worker_id = current_user.worker_profile.id if current_user.worker_profile else None
        assigned_ids = [row.id for row in db.query(Patient.id).filter(Patient.assigned_worker_id == worker_id).all()]
        if patient_id is not None and patient_id not in assigned_ids:
            raise HTTPException(status_code=403, detail="You can only view assigned patients.")
        query = query.filter(MedicationSchedule.patient_id == patient_id) if patient_id is not None else query.filter(MedicationSchedule.patient_id.in_(assigned_ids))
    elif patient_id:
        if not _can_access_patient(current_user, patient_id, db):
            raise HTTPException(status_code=403, detail="Access denied to this patient's reminders.")
        query = query.filter(MedicationSchedule.patient_id == patient_id)

    return query.order_by(MedicationSchedule.created_at.desc()).all()

@router.post("", response_model=ScheduleOut)
def create_medication_schedule(
    data: ScheduleCreate,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    target_patient_id = None
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            raise HTTPException(status_code=400, detail="Patient profile not found.")
        target_patient_id = current_user.patient_profile.id
    else:
        if not data.patient_id:
            raise HTTPException(status_code=400, detail="Patient ID is required.")
        target_patient = db.query(Patient).filter(Patient.id == data.patient_id).first()
        if not target_patient:
            raise HTTPException(status_code=404, detail="Patient not found.")
        if current_user.role == ROLE_WORKER and not _can_access_patient(current_user, target_patient.id, db):
            raise HTTPException(status_code=403, detail="You can only set reminders for assigned patients.")
        if current_user.role not in {ROLE_WORKER, ROLE_ADMIN}:
            raise HTTPException(status_code=403, detail="Only patients, assigned workers, or admins can set reminders.")
        target_patient_id = target_patient.id

    duplicate = db.query(MedicationSchedule).filter(
        MedicationSchedule.patient_id == target_patient_id,
        MedicationSchedule.status.in_(["active", "paused"]),
        MedicationSchedule.medicine_name.ilike(data.medicine_name.strip()),
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail={
            "message": "A reminder for this medicine already exists. Review it before adding another.",
            "existing_schedule_id": duplicate.id,
        })

    start_date = data.start_date or datetime.utcnow().strftime("%Y-%m-%d")
    end_date = data.end_date
    if not end_date and data.duration_days:
        end_date = (datetime.strptime(start_date, "%Y-%m-%d") + timedelta(days=data.duration_days - 1)).strftime("%Y-%m-%d")
    schedule = MedicationSchedule(
        patient_id=target_patient_id,
        document_id=data.document_id,
        medicine_name=data.medicine_name.strip(),
        dosage=data.dosage.strip(),
        frequency=data.frequency.strip(),
        timing=data.timing or "After food",
        start_date=start_date,
        end_date=end_date,
        duration_days=data.duration_days,
        reminder_time=data.reminder_time or "08:00 AM, 08:00 PM",
        status="active",
        is_taken_today=False,
        notes=data.notes
    )
    db.add(schedule)
    db.commit()
    db.refresh(schedule)

    log_activity(
        db,
        current_user.id,
        "CREATE_REMINDER",
        f"Medication reminder set for {schedule.medicine_name} ({schedule.dosage}) for Patient ID {target_patient_id}"
    )

    return schedule


@router.put("/{reminder_id}", response_model=ScheduleOut)
def edit_medication_schedule(reminder_id: int, data: ScheduleUpdate,
                             current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    schedule = db.query(MedicationSchedule).filter_by(id=reminder_id).first()
    if not schedule:
        raise HTTPException(status_code=404, detail="Medication schedule not found.")
    if not _can_access_patient(current_user, schedule.patient_id, db):
        raise HTTPException(status_code=403, detail="Access denied to this medication reminder.")
    changes = data.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] not in {"active", "paused", "stopped"}:
        raise HTTPException(status_code=400, detail="Choose active, paused, or stopped.")
    for key, value in changes.items():
        if isinstance(value, str) and key not in {"status", "start_date", "end_date"}:
            value = value.strip()
        setattr(schedule, key, value)
    db.commit()
    db.refresh(schedule)
    return schedule


@router.get("/adherence/weekly")
def weekly_adherence(patient_id: Optional[int] = None, current_user: User = Depends(require_any_authenticated),
                     db: Session = Depends(get_db)):
    from datetime import timedelta
    from app.services.reminder_scheduler import IST
    from app.models import DoseEvent
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            raise HTTPException(status_code=404, detail="Patient profile not found.")
        patient_ids = [current_user.patient_profile.id]
    elif current_user.role == ROLE_WORKER:
        patient_ids = [row.id for row in db.query(Patient.id).filter(
            Patient.assigned_worker_id == (current_user.worker_profile.id if current_user.worker_profile else None)
        ).all()]
        if patient_id is not None:
            if patient_id not in patient_ids:
                raise HTTPException(status_code=403, detail="You can only view assigned patients.")
            patient_ids = [patient_id]
    elif current_user.role == ROLE_ADMIN:
        patient_ids = [patient_id] if patient_id is not None else [row.id for row in db.query(Patient.id).all()]
    else:
        raise HTTPException(status_code=403, detail="Access denied.")
    since = (datetime.utcnow() - timedelta(days=7))
    summaries = []
    for pid in patient_ids:
        events = db.query(DoseEvent).filter(DoseEvent.patient_id == pid, DoseEvent.due_at_utc >= since).all()
        denominator = len(events)
        taken = sum(event.status == "taken" for event in events)
        summaries.append({"patient_id": pid, "taken": taken, "scheduled": denominator,
                          "percentage": round(taken * 100 / denominator) if denominator else 0})
    return summaries[0] if current_user.role == ROLE_PATIENT or patient_id is not None else summaries


@router.get("/follow-up")
def worker_follow_up(current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    from app.models import DoseEvent
    if current_user.role != ROLE_WORKER or not current_user.worker_profile:
        raise HTTPException(status_code=403, detail="This list is for assigned healthcare workers.")
    patients = db.query(Patient).filter(Patient.assigned_worker_id == current_user.worker_profile.id).all()
    rows = []
    for patient in patients:
        events = db.query(DoseEvent).filter(DoseEvent.patient_id == patient.id).order_by(DoseEvent.due_at_utc.desc()).limit(30).all()
        missed = sum(event.status == "missed" for event in events)
        taken = sum(event.status == "taken" for event in events)
        decided = sum(event.status in {"taken", "missed", "skip"} for event in events)
        rate = round(taken * 100 / decided) if decided else 100
        if missed or rate < 80:
            rows.append({"patient_id": patient.id, "patient_name": patient.user.full_name if patient.user else "Patient",
                         "patient_code": patient.patient_code, "village": patient.village,
                         "missed_doses": missed, "adherence_percentage": rate})
    return rows


@router.get("/caregiver-alerts")
def caregiver_alerts(current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    from app.models import CaregiverAlert
    if current_user.role == ROLE_WORKER and current_user.worker_profile:
        patient_ids = [p.id for p in current_user.worker_profile.assigned_patients]
    else:
        # A caregiver account is linked by the phone number used as its username.
        patient_ids = [p.id for p in db.query(Patient).filter(Patient.caregiver_phone == current_user.username).all()]
        if current_user.role == ROLE_PATIENT and current_user.patient_profile:
            patient_ids.append(current_user.patient_profile.id)
        if current_user.role == ROLE_ADMIN:
            patient_ids = [p.id for p in db.query(Patient.id).all()]
    alerts = (
        db.query(CaregiverAlert)
        .filter(CaregiverAlert.patient_id.in_(patient_ids))
        .order_by(CaregiverAlert.created_at.desc())
        .all()
        if patient_ids
        else []
    )
    patient_map = (
        {p.id: (p.user.full_name if p.user else "Patient") for p in db.query(Patient).filter(Patient.id.in_(patient_ids)).all()}
        if patient_ids
        else {}
    )
    return [
        {
            "id": a.id,
            "patient_id": a.patient_id,
            "patient_name": patient_map.get(a.patient_id, "Patient"),
            "event_id": a.event_id,
            "channel": "in_app",
            "message": a.message,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        }
        for a in alerts
    ]


@router.post("/caregiver-alerts/{alert_id}/acknowledge")
def acknowledge_caregiver_alert(alert_id: int, current_user: User = Depends(require_any_authenticated), db: Session = Depends(get_db)):
    from app.models import CaregiverAlert
    alert = db.query(CaregiverAlert).filter(CaregiverAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Caregiver alert not found.")
    patient = db.query(Patient).filter(Patient.id == alert.patient_id).first()
    caregiver_match = bool(patient and patient.caregiver_phone == current_user.username)
    if not (_can_access_patient(current_user, alert.patient_id, db) or caregiver_match):
        raise HTTPException(status_code=403, detail="Access denied.")
    if not alert.acknowledged_at:
        alert.acknowledged_at = datetime.utcnow()
        db.commit()
        db.refresh(alert)
        log_activity(db, current_user.id, "ACK_CAREGIVER_ALERT", f"Acknowledged caregiver alert {alert_id}")
    return {
        "id": alert.id,
        "acknowledged_at": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
        "message": "Alert acknowledged.",
    }


@router.get("/notification-capabilities")
def notification_capabilities(current_user: User = Depends(require_any_authenticated)):
    import os
    from app.config import SCHEDULER_ENABLED
    vapid_configured = bool((os.getenv("VAPID_PUBLIC_KEY") or "").strip() and (os.getenv("VAPID_PRIVATE_KEY") or "").strip())
    sms_configured = bool((os.getenv("REMINDER_WEBHOOK_URL") or "").strip())
    return {
        "in_app_alerts": True,
        "missed_dose_scheduler": bool(SCHEDULER_ENABLED),
        "caregiver_consent_required": True,
        "browser_notifications_while_open": True,
        "background_web_push_when_closed": vapid_configured,
        "sms_webhook_configured": sms_configured,
        "limitations": {
            "closed_app_web_push": None if vapid_configured else "Background notifications when the browser or PWA is closed require VAPID push credentials, HTTPS, and a push subscription service.",
            "sms_delivery": None if sms_configured else "External SMS caregiver alerts require configuring REMINDER_WEBHOOK_URL in backend .env; in-app caregiver alerts remain active.",
        },
    }

@router.get("/from-document/{document_id}")
def preview_reminders_from_document(
    document_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    doc = get_accessible_document(db, document_id, current_user)
    if not doc.ocr_result or not doc.ocr_result.is_verified:
        raise HTTPException(status_code=409, detail="Review and save the prescription text before setting reminders.")
    trans = doc.translated_info
    if not trans or not trans.extracted_medicines_json:
        raise HTTPException(status_code=400, detail="Review the prescription and its medicine list first.")
    try:
        medicines = json.loads(trans.extracted_medicines_json)
    except (TypeError, ValueError):
        medicines = []
    safe = []
    unclear = ("not clear", "not readable", "unknown", "illegible", "uncertain", "unreadable")
    for index, medicine in enumerate(medicines):
        r_status = str(medicine.get("readability_status") or "").strip().lower()
        if r_status in {"uncertain", "unreadable"} or medicine.get("requires_verification"):
            continue
        if all((medicine.get(field) or "").strip() for field in ("name", "dosage", "frequency")) and not any(
            term in (medicine.get(field) or "").casefold()
            for term in unclear for field in ("name", "dosage", "frequency")
        ):
            freq_norm = (medicine.get("frequency") or "").casefold()
            timing_norm = (medicine.get("timing") or "").casefold()
            suggested_time = "08:00 AM"
            if "bedtime" in freq_norm or "bedtime" in timing_norm or "night" in freq_norm or "hs" in freq_norm:
                suggested_time = "09:00 PM"
            elif "three" in freq_norm or "tds" in freq_norm:
                suggested_time = "08:00 AM, 02:00 PM, 08:00 PM"
            elif "twice" in freq_norm or "two" in freq_norm or "bd" in freq_norm:
                suggested_time = "08:00 AM, 08:00 PM"
            safe.append({"medicine_index": index, "name": medicine["name"], "dosage": medicine["dosage"],
                         "frequency": medicine["frequency"], "timing": medicine.get("timing") or "",
                         "suggested_reminder_time": suggested_time})
    return {"document_id": doc.id, "medicines": safe}


@router.post("/from-document/{document_id}")
def create_reminders_from_document(
    document_id: int,
    data: PrescriptionReminderRequest,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    """Create schedules only for medicines and times the patient or worker explicitly confirmed."""
    doc = get_accessible_document(db, document_id, current_user)
    if not doc.ocr_result or not doc.ocr_result.is_verified:
        raise HTTPException(status_code=409, detail="Review and save the OCR transcript before creating medication reminders.")

    trans = doc.translated_info
    if not trans or not trans.extracted_medicines_json:
        raise HTTPException(
            status_code=400,
            detail="AI has not extracted medicines from this document yet. Please run AI processing first."
        )

    try:
        meds = json.loads(trans.extracted_medicines_json)
    except Exception:
        meds = []

    if not meds:
        raise HTTPException(status_code=400, detail="No identified medicines found to create reminders.")

    created_schedules = []
    skipped_medicines = []
    selected_indices = {choice.medicine_index for choice in data.choices}
    if len(selected_indices) != len(data.choices) or any(index >= len(meds) for index in selected_indices):
        raise HTTPException(status_code=422, detail="Each selected medicine must appear once in the reviewed prescription.")
    for choice in data.choices:
        med = meds[choice.medicine_index]
        r_status = str(med.get("readability_status") or "").strip().lower()
        name = (med.get("name") or "").strip()
        dosage = (med.get("dosage") or "").strip()
        frequency = (med.get("frequency") or "").strip()
        unknown_markers = ("not clear", "not readable", "unknown", "illegible", "uncertain", "unreadable")
        if r_status in {"uncertain", "unreadable"} or med.get("requires_verification") or not name or not dosage or not frequency or any(
            marker in value.lower() for value in (name, dosage, frequency) for marker in unknown_markers
        ):
            skipped_medicines.append(name or "Unrecognized medicine")
            continue

        start_date = datetime.strptime(choice.start_date, "%Y-%m-%d").date()
        end_date = (start_date + timedelta(days=choice.duration_days - 1)).isoformat()
        duplicate = db.query(MedicationSchedule).filter(
            MedicationSchedule.patient_id == doc.patient_id,
            MedicationSchedule.status.in_(["active", "paused"]),
            MedicationSchedule.medicine_name.ilike(name),
        ).first()
        if duplicate:
            skipped_medicines.append(name)
            continue
        pref_lang = (doc.patient.preferred_language if doc.patient else None) or "hi"
        note_key = "instructions_hi" if pref_lang == "hi" else "instructions_en"
        schedule = MedicationSchedule(
            patient_id=doc.patient_id,
            document_id=doc.id,
            medicine_name=name,
            dosage=dosage,
            frequency=frequency,
            timing=choice.timing,
            start_date=start_date.isoformat(),
            end_date=end_date,
            duration_days=choice.duration_days,
            reminder_time=choice.reminder_time.strip(),
            status="active",
            is_taken_today=False,
            notes=med.get(note_key) or med.get("instructions_en") or med.get("instructions_hi") or ""
        )
        db.add(schedule)
        created_schedules.append(name)

    db.commit()

    log_activity(
        db,
        current_user.id,
        "AUTO_REMINDERS_CREATED",
        f"Created {len(created_schedules)} medication reminders from document {document_id}"
    )

    return {
        "message": f"Created {len(created_schedules)} reminders. {len(skipped_medicines)} medicine entries were skipped because the dose/frequency was unclear or incomplete.",
        "medicines": created_schedules,
        "skipped_medicines": skipped_medicines
    }

@router.put("/{reminder_id}/toggle-taken")
def toggle_medicine_taken(
    reminder_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    schedule = db.query(MedicationSchedule).filter(MedicationSchedule.id == reminder_id).first()
    if not schedule:
        raise HTTPException(status_code=404, detail="Medication schedule not found.")
    if not _can_access_patient(current_user, schedule.patient_id, db):
        raise HTTPException(status_code=403, detail="Access denied to this medication reminder.")

    schedule.is_taken_today = not schedule.is_taken_today
    if schedule.is_taken_today:
        schedule.last_taken_at = datetime.utcnow()

    db.commit()
    status_label = "taken" if schedule.is_taken_today else "marked pending"
    log_activity(db, current_user.id, "REMINDER_TOGGLE", f"Medicine {schedule.medicine_name} {status_label}")

    return {
        "id": schedule.id,
        "medicine_name": schedule.medicine_name,
        "is_taken_today": schedule.is_taken_today,
        "last_taken_at": schedule.last_taken_at.strftime("%Y-%m-%d %H:%M") if schedule.last_taken_at else None
    }

@router.delete("/{reminder_id}")
def delete_medication_schedule(
    reminder_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db)
):
    schedule = db.query(MedicationSchedule).filter(MedicationSchedule.id == reminder_id).first()
    if not schedule:
        raise HTTPException(status_code=404, detail="Medication schedule not found.")
    if not _can_access_patient(current_user, schedule.patient_id, db):
        raise HTTPException(status_code=403, detail="Access denied to this medication reminder.")

    db.delete(schedule)
    db.commit()
    log_activity(db, current_user.id, "DELETE_REMINDER", f"Deleted reminder for {schedule.medicine_name}")
    return {"message": "Medication reminder removed successfully."}
