import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import (
    User, Patient, HealthcareWorker, Admin, MedicalDocument,
    OCRResult, TranslatedMedicalInformation, MedicationSchedule,
    HealthcareContent, ActivityLog, DoseEvent, PasswordResetRequest,
    PatientAssignmentHistory, Appointment, Message, ConsultationRecord, EmergencyCase, Facility
)
from app.schemas import (
    AdminStatsOut, ContentCreate, ContentUpdate, UserRegister, TokenResponse,
    PatientAssignWorkerRequest, AdminResetReviewRequest
)
from app.auth import get_current_user, require_admin, log_activity
from app.config import ROLE_ADMIN, ROLE_PATIENT, ROLE_WORKER
from app.routers.auth import create_user_account

router = APIRouter(prefix="/api/admin", tags=["Admin Dashboard"])


@router.post("/users", response_model=TokenResponse)
def admin_create_user(
    user_data: UserRegister,
    request: Request,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Allow authenticated administrators to provision patient or healthcare worker accounts."""
    requested_role = (user_data.role or ROLE_PATIENT).strip().lower()
    if requested_role not in {ROLE_PATIENT, ROLE_WORKER}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Choose patient or healthcare_worker role."
        )
    return create_user_account(user_data, requested_role, request, db, actor_user_id=current_user.id)


@router.get("/adherence-summary")
def get_admin_adherence_summary(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    missed = db.query(DoseEvent).filter(DoseEvent.status == "missed").all()
    return {"missed_dose_events": len(missed), "patients_with_missed_doses": len({event.patient_id for event in missed})}

@router.get("/vision-status")
def get_vision_status(current_user: User = Depends(require_admin)):
    """Expose engine availability to administrators, never provider secrets."""
    from app.services.vision_ocr import provider_status
    return provider_status()

@router.get("/stats", response_model=AdminStatsOut)
def get_admin_dashboard_stats(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    total_patients = db.query(Patient).count()
    total_workers = db.query(HealthcareWorker).count()
    total_documents = db.query(MedicalDocument).count()
    total_ocr = db.query(OCRResult).count()
    total_ai = db.query(TranslatedMedicalInformation).count()
    total_reminders = db.query(MedicationSchedule).filter(MedicationSchedule.status == "active").count()

    return {
        "total_patients": total_patients,
        "total_workers": total_workers,
        "total_documents": total_documents,
        "total_ocr_processed": total_ocr,
        "total_ai_simplified": total_ai,
        "total_active_reminders": total_reminders
    }

@router.get("/patients")
def get_all_patients(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    patients = db.query(Patient).all()
    results = []
    for p in patients:
        u = p.user
        w = p.assigned_worker
        results.append({
            "id": p.id,
            "user_id": u.id,
            "patient_code": p.patient_code,
            "full_name": u.full_name,
            "username": u.username,
            "phone": p.phone,
            "village": p.village,
            "assigned_worker_id": p.assigned_worker_id,
            "assigned_worker_name": w.user.full_name if w and w.user else None,
            "assigned_worker_code": w.worker_code if w else None,
            "is_active": u.is_active,
            "created_at": u.created_at.strftime("%Y-%m-%d")
        })
    return results


@router.put("/patients/{patient_id}/assign")
def assign_patient_to_worker(
    patient_id: int,
    payload: PatientAssignWorkerRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    if payload.worker_id is None:
        if patient.assigned_worker_id is None:
            raise HTTPException(status_code=400, detail="Patient is not currently assigned to any healthcare worker.")
        prev_id = patient.assigned_worker_id
        patient.assigned_worker_id = None
        db.add(PatientAssignmentHistory(
            patient_id=patient.id,
            worker_id=None,
            previous_worker_id=prev_id,
            action="removed",
            assigned_by_user_id=current_user.id,
        ))
        db.commit()
        log_activity(db, current_user.id, "UNASSIGN_PATIENT_WORKER", f"Removed worker assignment for patient {patient.patient_code}")
        return {
            "patient_id": patient.id,
            "patient_code": patient.patient_code,
            "assigned_worker_id": None,
            "assigned_worker_name": None,
            "assigned_worker_code": None,
            "message": "Patient assignment removed.",
        }

    worker = db.query(HealthcareWorker).filter(HealthcareWorker.id == payload.worker_id).first()
    if not worker or not worker.user or not worker.user.is_active:
        raise HTTPException(status_code=404, detail="Selected active healthcare worker was not found.")
    if patient.assigned_worker_id == worker.id:
        raise HTTPException(status_code=409, detail="Patient is already assigned to this healthcare worker.")

    prev_id = patient.assigned_worker_id
    action = "REASSIGN_PATIENT_WORKER" if prev_id else "ASSIGN_PATIENT_WORKER"
    patient.assigned_worker_id = worker.id
    db.add(PatientAssignmentHistory(
        patient_id=patient.id,
        worker_id=worker.id,
        previous_worker_id=prev_id,
        action="reassigned" if prev_id else "assigned",
        assigned_by_user_id=current_user.id,
    ))
    db.commit()
    log_activity(
        db,
        current_user.id,
        action,
        f"Assigned patient {patient.patient_code} to {worker.worker_code}",
    )
    return {
        "patient_id": patient.id,
        "patient_code": patient.patient_code,
        "assigned_worker_id": worker.id,
        "assigned_worker_name": worker.user.full_name,
        "assigned_worker_code": worker.worker_code,
        "message": f"Assigned {patient.patient_code} to {worker.user.full_name}.",
    }


@router.get("/assignments/history")
def get_assignment_history(
    limit: int = Query(50, le=200),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(PatientAssignmentHistory).order_by(PatientAssignmentHistory.created_at.desc(), PatientAssignmentHistory.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "patient_name": r.patient.user.full_name if r.patient and r.patient.user else "Patient",
            "patient_code": r.patient.patient_code if r.patient else "",
            "worker_name": r.worker.user.full_name if r.worker and r.worker.user else None,
            "worker_code": r.worker.worker_code if r.worker else None,
            "previous_worker_name": r.previous_worker.user.full_name if r.previous_worker and r.previous_worker.user else None,
            "action": r.action,
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else None,
        }
        for r in rows
    ]


@router.get("/connectivity-overview")
def get_connectivity_overview(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Aggregate operational oversight without exposing private clinical conversations or records."""
    assigned_patients = db.query(Patient).filter(Patient.assigned_worker_id.isnot(None)).count()
    unassigned_patients = db.query(Patient).filter(Patient.assigned_worker_id.is_(None)).count()
    appts = db.query(Appointment).all()
    seen_slots: dict[tuple[int, str, str], int] = {}
    for a in appts:
        if a.status in {"pending", "approved"}:
            key = (a.worker_id, a.appointment_date, a.appointment_time)
            seen_slots[key] = seen_slots.get(key, 0) + 1
    conflicts_count = sum(1 for c in seen_slots.values() if c > 1)
    return {
        "assigned_patients": assigned_patients,
        "unassigned_patients": unassigned_patients,
        "appointments_total": len(appts),
        "appointments_pending": sum(1 for a in appts if a.status == "pending"),
        "appointments_approved": sum(1 for a in appts if a.status == "approved"),
        "appointments_completed": sum(1 for a in appts if a.status == "completed"),
        "appointments_conflicts": conflicts_count,
        "messages_total_count": db.query(Message).count(),
        "messages_unread_count": db.query(Message).filter(Message.is_read.is_(False)).count(),
        "consultations_total": db.query(ConsultationRecord).count(),
        "emergency_open": db.query(EmergencyCase).filter(EmergencyCase.status.in_(["open", "in_progress", "escalated"])).count(),
        "emergency_resolved": db.query(EmergencyCase).filter(EmergencyCase.status == "resolved").count(),
        "password_resets_pending": db.query(PasswordResetRequest).filter(PasswordResetRequest.status == "pending").count(),
        "facilities_verified": db.query(Facility).filter(Facility.verified.is_(True)).count(),
    }

@router.get("/workers")
def get_all_workers(current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    workers = db.query(HealthcareWorker).all()
    results = []
    for w in workers:
        u = w.user
        results.append({
            "id": w.id,
            "user_id": u.id,
            "worker_code": w.worker_code,
            "full_name": u.full_name,
            "username": u.username,
            "qualification": w.qualification,
            "phc_center": w.phc_center,
            "assigned_village": w.assigned_village,
            "phone": w.phone,
            "is_active": u.is_active,
            "created_at": u.created_at.strftime("%Y-%m-%d")
        })
    return results

@router.put("/users/{user_id}/toggle-status")
def toggle_user_status(user_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own admin account.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.is_active = not user.is_active
    db.commit()

    action = "ACTIVATE" if user.is_active else "DEACTIVATE"
    log_activity(db, current_user.id, f"USER_{action}", f"Admin {current_user.username} toggled status of user {user.username} to {user.is_active}")
    return {"message": f"User status updated to {'Active' if user.is_active else 'Inactive'}.", "is_active": user.is_active}


@router.delete("/users/{user_id}")
def delete_user_account(user_id: int, current_user: User = Depends(require_admin), db: Session = Depends(get_db)):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete your own admin account.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Administrator accounts cannot be deleted through this endpoint.")

    from pathlib import Path
    if user.patient_profile:
        for doc in list(user.patient_profile.documents or []):
            fp = Path(doc.file_path)
            if fp.exists():
                try:
                    fp.unlink()
                except OSError:
                    pass
    deleted_username = user.username
    db.delete(user)
    db.commit()
    log_activity(db, current_user.id, "USER_DELETE", f"Admin {current_user.username} deleted user {deleted_username}")
    return {"message": f"User '{deleted_username}' removed successfully.", "deleted_user_id": user_id}

@router.get("/logs")
def get_activity_logs(
    limit: int = Query(50, le=200),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    logs = db.query(ActivityLog).order_by(ActivityLog.timestamp.desc()).limit(limit).all()
    results = []
    for log in logs:
        results.append({
            "id": log.id,
            "user_id": log.user_id,
            "username": log.user.username if log.user else "System",
            "role": log.user.role if log.user else "System",
            "action": log.action,
            "description": log.description,
            "ip_address": log.ip_address,
            "timestamp": log.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        })
    return results


@router.get("/password-reset-requests")
def list_password_reset_requests(
    status_filter: Optional[str] = Query(None, pattern="^(pending|approved|rejected|completed)$"),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(PasswordResetRequest)
    if status_filter:
        query = query.filter(PasswordResetRequest.status == status_filter)
    rows = query.order_by(PasswordResetRequest.created_at.desc(), PasswordResetRequest.id.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "username": r.user.username if r.user else r.username_snapshot,
            "full_name": r.user.full_name if r.user else r.username_snapshot,
            "role": r.user.role if r.user else "unknown",
            "reason": r.reason or "",
            "status": r.status,
            "admin_note": r.admin_note or "",
            "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else None,
            "reviewed_at": r.reviewed_at.strftime("%Y-%m-%d %H:%M") if r.reviewed_at else None,
            "completed_at": r.completed_at.strftime("%Y-%m-%d %H:%M") if r.completed_at else None,
        }
        for r in rows
    ]


@router.post("/password-reset-requests/{request_id}/approve")
def approve_password_reset_request(
    request_id: int,
    payload: Optional[AdminResetReviewRequest] = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    req_row = db.query(PasswordResetRequest).filter(PasswordResetRequest.id == request_id).first()
    if not req_row:
        raise HTTPException(status_code=404, detail="Password reset request not found.")
    if req_row.status != "pending":
        raise HTTPException(status_code=409, detail=f"Request is already {req_row.status}.")
    if not req_row.user or not req_row.user.is_active:
        raise HTTPException(status_code=400, detail="Target user account is missing or deactivated.")

    raw_code = secrets.token_urlsafe(9).replace("-", "A").replace("_", "B")[:10].upper()
    req_row.reset_token_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
    req_row.expires_at = datetime.utcnow() + timedelta(hours=24)
    req_row.status = "approved"
    req_row.reviewed_by_user_id = current_user.id
    req_row.reviewed_at = datetime.utcnow()
    req_row.admin_note = (payload.admin_note.strip() if payload and payload.admin_note else None)
    db.commit()

    log_activity(db, current_user.id, "APPROVE_PASSWORD_RESET", f"Approved password reset request #{req_row.id} for {req_row.username_snapshot}")
    return {
        "id": req_row.id,
        "status": "approved",
        "username": req_row.username_snapshot,
        "reset_code": raw_code,
        "expires_at": req_row.expires_at.strftime("%Y-%m-%d %H:%M UTC"),
        "message": "Approved. Share this one-time reset code securely with the user (it is displayed only once).",
    }


@router.post("/password-reset-requests/{request_id}/reject")
def reject_password_reset_request(
    request_id: int,
    payload: Optional[AdminResetReviewRequest] = None,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    req_row = db.query(PasswordResetRequest).filter(PasswordResetRequest.id == request_id).first()
    if not req_row:
        raise HTTPException(status_code=404, detail="Password reset request not found.")
    if req_row.status != "pending":
        raise HTTPException(status_code=409, detail=f"Request is already {req_row.status}.")

    req_row.status = "rejected"
    req_row.reset_token_hash = None
    req_row.expires_at = None
    req_row.reviewed_by_user_id = current_user.id
    req_row.reviewed_at = datetime.utcnow()
    req_row.admin_note = (payload.admin_note.strip() if payload and payload.admin_note else None)
    db.commit()

    log_activity(db, current_user.id, "REJECT_PASSWORD_RESET", f"Rejected password reset request #{req_row.id} for {req_row.username_snapshot}")
    return {"id": req_row.id, "status": "rejected", "message": "Password reset request rejected."}
