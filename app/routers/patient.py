from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    User, Patient, MedicalDocument, MedicationSchedule,
    HealthcareWorker, WorkerAvailabilitySlot, Message, Appointment
)
from app.schemas import PatientProfileUpdate
from app.auth import get_current_user, require_patient, log_activity

router = APIRouter(prefix="/api/patient", tags=["Patient Dashboard"])

@router.get("/profile")
def get_patient_profile(current_user: User = Depends(require_patient), db: Session = Depends(get_db)):
    patient = current_user.patient_profile
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")

    worker_info = None
    if patient.assigned_worker:
        w = patient.assigned_worker
        today_str = date.today().isoformat()
        slots = db.query(WorkerAvailabilitySlot).filter(
            WorkerAvailabilitySlot.worker_id == w.id,
            WorkerAvailabilitySlot.is_available.is_(True),
            WorkerAvailabilitySlot.slot_date >= today_str,
        ).order_by(WorkerAvailabilitySlot.slot_date.asc(), WorkerAvailabilitySlot.start_time.asc()).limit(10).all()
        worker_info = {
            "worker_id": w.id,
            "worker_code": w.worker_code,
            "name": w.user.full_name if w.user else "Community Health Worker",
            "qualification": w.qualification,
            "phc_center": w.phc_center,
            "assigned_village": w.assigned_village,
            "phone": w.phone,
            "available_slots": [
                {
                    "id": s.id,
                    "slot_date": s.slot_date,
                    "start_time": s.start_time,
                    "end_time": s.end_time,
                    "consultation_type": s.consultation_type,
                }
                for s in slots
            ],
        }

    unread_messages = 0
    if patient.assigned_worker_id:
        unread_messages = db.query(Message).filter(
            Message.patient_id == patient.id,
            Message.worker_id == patient.assigned_worker_id,
            Message.sender_user_id != current_user.id,
            Message.is_read.is_(False),
        ).count()
    upcoming_appts = db.query(Appointment).filter(
        Appointment.patient_id == patient.id,
        Appointment.status.in_(["pending", "approved"]),
    ).count()

    return {
        "id": patient.id,
        "user_id": current_user.id,
        "patient_code": patient.patient_code,
        "full_name": current_user.full_name,
        "username": current_user.username,
        "age": patient.age,
        "gender": patient.gender,
        "village": patient.village,
        "phone": patient.phone,
        "preferred_language": patient.preferred_language or "hi",
        "emergency_contact": patient.emergency_contact,
        "caregiver_name": patient.caregiver_name,
        "caregiver_phone": patient.caregiver_phone,
        "caregiver_consent": bool(patient.caregiver_consent),
        "assigned_worker": worker_info,
        "unread_messages_count": unread_messages,
        "upcoming_appointments_count": upcoming_appts,
    }

@router.put("/profile")
def update_patient_profile(data: PatientProfileUpdate, current_user: User = Depends(require_patient), db: Session = Depends(get_db)):
    patient = current_user.patient_profile
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")

    if data.full_name is not None:
        current_user.full_name = data.full_name.strip()
    if data.age is not None:
        patient.age = data.age
    if data.gender is not None:
        patient.gender = data.gender
    if data.village is not None:
        patient.village = data.village.strip()
    if data.phone is not None:
        patient.phone = data.phone.strip()
    if data.preferred_language is not None:
        patient.preferred_language = data.preferred_language
        current_user.preferred_language = data.preferred_language
    if data.emergency_contact is not None:
        patient.emergency_contact = data.emergency_contact.strip()
    if data.caregiver_name is not None:
        patient.caregiver_name = data.caregiver_name.strip()
    if data.caregiver_phone is not None:
        patient.caregiver_phone = data.caregiver_phone.strip()
    if data.caregiver_consent is not None:
        patient.caregiver_consent = bool(data.caregiver_consent)

    db.commit()
    log_activity(db, current_user.id, "PROFILE_UPDATE", f"Patient {current_user.username} updated profile")
    return {"message": "Profile updated successfully.", "preferred_language": patient.preferred_language}

@router.get("/dashboard")
def get_patient_dashboard(current_user: User = Depends(require_patient), db: Session = Depends(get_db)):
    patient = current_user.patient_profile
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")

    total_docs = db.query(MedicalDocument).filter(MedicalDocument.patient_id == patient.id).count()
    active_reminders = db.query(MedicationSchedule).filter(
        MedicationSchedule.patient_id == patient.id,
        MedicationSchedule.status == "active"
    ).count()

    recent_docs = db.query(MedicalDocument).filter(
        MedicalDocument.patient_id == patient.id
    ).order_by(MedicalDocument.created_at.desc()).limit(5).all()

    docs_list = []
    for d in recent_docs:
        docs_list.append({
            "id": d.id,
            "title": d.title,
            "document_type": d.document_type,
            "file_name": d.file_name,
            "file_path": f"/api/documents/{d.id}/file",
            "file_url": f"/api/documents/{d.id}/file",
            "status": d.status,
            "has_ocr": d.ocr_result is not None,
            "has_ai_result": d.translated_info is not None,
            "created_at": d.created_at.strftime("%Y-%m-%d %H:%M")
        })

    today_reminders = db.query(MedicationSchedule).filter(
        MedicationSchedule.patient_id == patient.id,
        MedicationSchedule.status == "active"
    ).all()

    reminders_list = []
    for r in today_reminders:
        reminders_list.append({
            "id": r.id,
            "medicine_name": r.medicine_name,
            "dosage": r.dosage,
            "frequency": r.frequency,
            "timing": r.timing,
            "reminder_time": r.reminder_time,
            "is_taken_today": r.is_taken_today,
            "status": r.status
        })

    return {
        "patient_name": current_user.full_name,
        "patient_code": patient.patient_code,
        "preferred_language": patient.preferred_language or "hi",
        "total_documents": total_docs,
        "active_reminders_count": active_reminders,
        "recent_documents": docs_list,
        "today_reminders": reminders_list
    }
