from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.database import get_db
from app.models import User, Patient, HealthcareWorker, MedicalDocument, MedicationSchedule, HealthcareContent, SharedHealthGuide
from app.schemas import WorkerPatientCreate, SharedHealthGuideCreate
from app.auth import require_worker, log_activity, hash_password
from app.document_access import get_accessible_patient

router = APIRouter(prefix="/api/worker", tags=["Healthcare Worker Dashboard"])

@router.get("/dashboard")
def get_worker_dashboard(current_user: User = Depends(require_worker), db: Session = Depends(get_db)):
    worker = current_user.worker_profile
    if not worker:
        raise HTTPException(status_code=404, detail="Healthcare worker profile not found.")

    total_patients = db.query(Patient).filter(Patient.assigned_worker_id == worker.id).count()
    total_docs_uploaded = db.query(MedicalDocument).join(Patient).filter(Patient.assigned_worker_id == worker.id).count()
    active_schedules = db.query(MedicationSchedule).join(Patient).filter(
        Patient.assigned_worker_id == worker.id, MedicationSchedule.status == "active"
    ).count()

    recent_docs = db.query(MedicalDocument).join(Patient).filter(
        Patient.assigned_worker_id == worker.id
    ).order_by(MedicalDocument.created_at.desc(), MedicalDocument.id.desc()).limit(6).all()
    recent_docs_list = []
    for d in recent_docs:
        patient_name = d.patient.user.full_name if d.patient and d.patient.user else "Unknown Patient"
        recent_docs_list.append({
            "id": d.id,
            "patient_id": d.patient_id,
            "patient_name": patient_name,
            "patient_code": d.patient.patient_code if d.patient else "",
            "title": d.title,
            "document_type": d.document_type,
            "status": d.status,
            "created_at": d.created_at.strftime("%Y-%m-%d %H:%M"),
            "has_ocr": d.ocr_result is not None,
            "has_ai_result": d.translated_info is not None
        })

    return {
        "worker_name": current_user.full_name,
        "worker_code": worker.worker_code,
        "qualification": worker.qualification,
        "phc_center": worker.phc_center,
        "assigned_village": worker.assigned_village,
        "total_patients": total_patients,
        "total_documents": total_docs_uploaded,
        "active_schedules": active_schedules,
        "recent_documents": recent_docs_list
    }

@router.get("/patients")
def list_patients(
    search: Optional[str] = Query(None, description="Search by patient name, code, or phone"),
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db)
):
    worker = current_user.worker_profile
    if not worker:
        raise HTTPException(status_code=403, detail="Healthcare worker profile not found.")
    query = db.query(Patient).join(User, Patient.user_id == User.id).filter(Patient.assigned_worker_id == worker.id)

    if search:
        search_term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(search_term),
                Patient.patient_code.ilike(search_term),
                Patient.phone.ilike(search_term),
                Patient.village.ilike(search_term)
            )
        )

    patients = query.all()
    results = []
    for p in patients:
        docs_count = db.query(MedicalDocument).filter(MedicalDocument.patient_id == p.id).count()
        active_reminders = db.query(MedicationSchedule).filter(
            MedicationSchedule.patient_id == p.id,
            MedicationSchedule.status == "active"
        ).count()

        results.append({
            "id": p.id,
            "user_id": p.user_id,
            "patient_code": p.patient_code,
            "full_name": p.user.full_name if p.user else "Patient",
            "age": p.age,
            "gender": p.gender,
            "village": p.village,
            "phone": p.phone,
            "preferred_language": p.preferred_language,
            "emergency_contact": p.emergency_contact,
            "total_documents": docs_count,
            "active_reminders": active_reminders
        })

    return results


@router.post("/patients", status_code=201)
def register_assigned_patient(
    data: WorkerPatientCreate,
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db),
):
    worker = current_user.worker_profile
    if not worker:
        raise HTTPException(status_code=403, detail="Healthcare worker profile not found.")
    username = data.username.strip().lower()
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(status_code=409, detail="This username or mobile number is already registered.")
    user = User(
        username=username,
        full_name=data.full_name.strip(),
        hashed_password=hash_password(data.password),
        role="patient",
        preferred_language=data.preferred_language,
        is_active=True,
    )
    db.add(user)
    db.flush()
    last_id = db.query(Patient.id).order_by(Patient.id.desc()).first()
    patient_code = f"PAT-{((last_id[0] if last_id else 0) + 1):04d}"
    patient = Patient(
        user_id=user.id,
        patient_code=patient_code,
        age=data.age,
        gender=data.gender,
        village=data.village.strip(),
        phone=(data.phone or username).strip(),
        preferred_language=data.preferred_language,
        emergency_contact=data.emergency_contact.strip() if data.emergency_contact else None,
        assigned_worker_id=worker.id,
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    log_activity(db, current_user.id, "WORKER_REGISTER_PATIENT", f"Registered patient {patient.patient_code}")
    return {
        "id": patient.id,
        "user_id": user.id,
        "patient_code": patient.patient_code,
        "full_name": user.full_name,
        "username": user.username,
        "preferred_language": patient.preferred_language,
    }

@router.get("/patient/{patient_id}")
def get_patient_details(
    patient_id: int,
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db)
):
    patient = get_accessible_patient(db, patient_id, current_user)

    docs = db.query(MedicalDocument).filter(MedicalDocument.patient_id == patient.id).order_by(MedicalDocument.created_at.desc()).all()
    docs_list = []
    for d in docs:
        docs_list.append({
            "id": d.id,
            "title": d.title,
            "document_type": d.document_type,
            "file_name": d.file_name,
            "file_path": f"/api/documents/{d.id}/file",
            "file_url": f"/api/documents/{d.id}/file",
            "status": d.status,
            "notes": d.notes,
            "created_at": d.created_at.strftime("%Y-%m-%d %H:%M"),
            "has_ocr": d.ocr_result is not None,
            "has_ai_result": d.translated_info is not None
        })

    schedules = db.query(MedicationSchedule).filter(MedicationSchedule.patient_id == patient.id).all()
    schedules_list = []
    for s in schedules:
        schedules_list.append({
            "id": s.id,
            "medicine_name": s.medicine_name,
            "dosage": s.dosage,
            "frequency": s.frequency,
            "timing": s.timing,
            "start_date": s.start_date,
            "end_date": s.end_date,
            "reminder_time": s.reminder_time,
            "status": s.status,
            "is_taken_today": s.is_taken_today,
            "notes": s.notes
        })

    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "full_name": patient.user.full_name if patient.user else "Patient",
        "age": patient.age,
        "gender": patient.gender,
        "village": patient.village,
        "phone": patient.phone,
        "preferred_language": patient.preferred_language,
        "emergency_contact": patient.emergency_contact,
        "care_notes": patient.care_notes,
        "documents": docs_list,
        "medication_schedules": schedules_list
    }

@router.post("/patient/{patient_id}/notes")
def add_patient_instruction_note(
    patient_id: int,
    document_id: Optional[int] = None,
    note: str = Query(..., description="Healthcare worker instruction note"),
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db)
):
    patient = get_accessible_patient(db, patient_id, current_user)

    note = note.strip()
    if not note or len(note) > 2000:
        raise HTTPException(status_code=422, detail="Enter an instruction note of 1 to 2,000 characters.")

    if document_id:
        doc = db.query(MedicalDocument).filter(
            MedicalDocument.id == document_id,
            MedicalDocument.patient_id == patient_id
        ).first()
        if not doc:
            raise HTTPException(status_code=404, detail="That document was not found in this patient's record.")
        doc.notes = f"{doc.notes or ''}\n[{current_user.full_name}]: {note}".strip()

    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    patient.care_notes = f"{patient.care_notes or ''}\n[{timestamp} - {current_user.full_name}]: {note}".strip()
    db.commit()

    log_activity(db, current_user.id, "WORKER_NOTE", f"Worker added instructions for Patient {patient.patient_code}")
    return {"message": "Instruction note recorded successfully."}


@router.post("/patients/{patient_id}/share-guide")
def share_health_guide_with_patient(
    patient_id: int,
    data: SharedHealthGuideCreate,
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db),
):
    patient = get_accessible_patient(db, patient_id, current_user)
    guide = db.query(HealthcareContent).filter(
        HealthcareContent.id == data.content_id,
        HealthcareContent.is_active.is_(True),
    ).first()
    if not guide:
        raise HTTPException(status_code=404, detail="Health guide not found.")
    worker = current_user.worker_profile
    if not worker:
        raise HTTPException(status_code=404, detail="Healthcare worker profile not found.")
    shared = SharedHealthGuide(
        patient_id=patient.id,
        worker_id=worker.id,
        content_id=guide.id,
        note=(data.note or "").strip() or None,
    )
    db.add(shared)
    db.commit()
    db.refresh(shared)
    log_activity(db, current_user.id, "SHARE_HEALTH_GUIDE", f"Shared guide {guide.title_en} with Patient {patient.patient_code}")
    return {
        "message": "Health guide shared with patient successfully.",
        "shared_guide": {
            "id": shared.id,
            "patient_id": shared.patient_id,
            "content_id": shared.content_id,
            "title_en": guide.title_en,
            "title_hi": guide.title_hi,
            "note": shared.note or "",
            "created_at": shared.created_at.isoformat() if shared.created_at else None,
        },
    }


@router.get("/shared-guides")
def list_worker_shared_guides(
    patient_id: Optional[int] = None,
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db),
):
    worker = current_user.worker_profile
    if not worker:
        raise HTTPException(status_code=404, detail="Healthcare worker profile not found.")
    q = db.query(SharedHealthGuide).join(Patient).filter(Patient.assigned_worker_id == worker.id)
    if patient_id is not None:
        get_accessible_patient(db, patient_id, current_user)
        q = q.filter(SharedHealthGuide.patient_id == patient_id)
    rows = q.order_by(SharedHealthGuide.created_at.desc(), SharedHealthGuide.id.desc()).all()
    return [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "patient_name": r.patient.user.full_name if r.patient and r.patient.user else "Patient",
            "content_id": r.content_id,
            "title_en": r.content.title_en if r.content else "",
            "title_hi": r.content.title_hi if r.content else "",
            "note": r.note or "",
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
