"""Connected Healthcare Workflows: Appointments, Private Messaging, Unified Records, Consultations, Emergencies & WebRTC Signaling."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.auth import decode_access_token, log_activity, require_admin, require_any_authenticated, require_patient, require_worker
from app.config import ROLE_ADMIN, ROLE_PATIENT, ROLE_WORKER, UPLOAD_DIR
from app.database import get_db
from app.document_access import get_accessible_patient
from app.models import (
    Appointment,
    ConsultationRecord,
    EmergencyCase,
    HealthcareWorker,
    MedicalDocument,
    MedicationSchedule,
    Message,
    Patient,
    SharedHealthGuide,
    User,
    WebRTCSignal,
    WorkerAvailabilitySlot,
)
from app.schemas import (
    AppointmentCreate,
    AppointmentRescheduleRequest,
    AppointmentStatusUpdate,
    AvailabilitySlotCreate,
    ConsultationCreate,
    EmergencyCaseCreate,
    EmergencyCaseUpdate,
    WebRTCSignalCreate,
)

router = APIRouter(tags=["Connected Healthcare Workflows"])

ALLOWED_MSG_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
MAX_MSG_UPLOAD_BYTES = 5 * 1024 * 1024


# ---------------------------------------------------------------------------
# WebSocket Connection Manager for WebRTC Consultations
# ---------------------------------------------------------------------------
class _ConsultationRoomManager:
    def __init__(self) -> None:
        self.rooms: dict[int, list[tuple[int, WebSocket]]] = {}

    async def connect(self, appointment_id: int, user_id: int, ws: WebSocket) -> None:
        await ws.accept()
        self.rooms.setdefault(appointment_id, []).append((user_id, ws))

    def disconnect(self, appointment_id: int, ws: WebSocket) -> None:
        if appointment_id in self.rooms:
            self.rooms[appointment_id] = [(uid, sock) for uid, sock in self.rooms[appointment_id] if sock is not ws]
            if not self.rooms[appointment_id]:
                self.rooms.pop(appointment_id, None)

    async def broadcast_except(self, appointment_id: int, sender_user_id: int, message: dict[str, Any]) -> None:
        for uid, sock in list(self.rooms.get(appointment_id, [])):
            if uid != sender_user_id:
                try:
                    await sock.send_json(message)
                except Exception:
                    pass


_rtc_rooms = _ConsultationRoomManager()


# ---------------------------------------------------------------------------
# Helpers & RBAC
# ---------------------------------------------------------------------------
def _assert_patient_messaging_access(db: Session, patient_id: int, current_user: User) -> tuple[Patient, HealthcareWorker]:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient record not found.")
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile or current_user.patient_profile.id != patient_id:
            raise HTTPException(status_code=403, detail="You can only access your own messages.")
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile or patient.assigned_worker_id != current_user.worker_profile.id:
            raise HTTPException(status_code=403, detail="You can only message patients currently assigned to you.")
    else:
        raise HTTPException(status_code=403, detail="Administrators do not have unrestricted access to private clinical conversations.")

    worker = patient.assigned_worker
    if not worker:
        raise HTTPException(status_code=400, detail="Patient is not currently assigned to a healthcare worker.")
    return patient, worker


def _serialize_appointment(a: Appointment, conflict_keys: set[tuple[int, str, str]] | None = None) -> dict[str, Any]:
    has_conflict = bool(conflict_keys and (a.worker_id, a.appointment_date, a.appointment_time) in conflict_keys)
    return {
        "id": a.id,
        "patient_id": a.patient_id,
        "patient_name": a.patient.user.full_name if a.patient and a.patient.user else "Patient",
        "patient_code": a.patient.patient_code if a.patient else "",
        "worker_id": a.worker_id,
        "worker_name": a.worker.user.full_name if a.worker and a.worker.user else "Health Worker",
        "worker_code": a.worker.worker_code if a.worker else "",
        "slot_id": a.slot_id,
        "appointment_date": a.appointment_date,
        "appointment_time": a.appointment_time,
        "consultation_type": a.consultation_type,
        "reason": a.reason or "",
        "status": a.status,
        "worker_remarks": a.worker_remarks or "",
        "meeting_room_code": a.meeting_room_code if a.status == "approved" else None,
        "has_conflict": has_conflict,
        "created_at": a.created_at.strftime("%Y-%m-%d %H:%M") if a.created_at else None,
    }


def _check_double_booking(db: Session, worker_id: int, patient_id: int, appt_date: str, appt_time: str, exclude_id: int | None = None) -> None:
    wq = db.query(Appointment).filter(
        Appointment.worker_id == worker_id,
        Appointment.appointment_date == appt_date,
        Appointment.appointment_time == appt_time,
        Appointment.status.in_(["pending", "approved"]),
    )
    if exclude_id is not None:
        wq = wq.filter(Appointment.id != exclude_id)
    if wq.first():
        raise HTTPException(status_code=409, detail="That healthcare worker already has an appointment at the selected date and time.")

    pq = db.query(Appointment).filter(
        Appointment.patient_id == patient_id,
        Appointment.appointment_date == appt_date,
        Appointment.appointment_time == appt_time,
        Appointment.status.in_(["pending", "approved"]),
    )
    if exclude_id is not None:
        pq = pq.filter(Appointment.id != exclude_id)
    if pq.first():
        raise HTTPException(status_code=409, detail="You already have an appointment scheduled at that date and time.")


def _validate_future_slot(appt_date: str, appt_time: str) -> None:
    try:
        parsed_date = datetime.strptime(appt_date, "%Y-%m-%d").date()
        datetime.strptime(appt_time, "%H:%M")
    except ValueError:
        raise HTTPException(status_code=422, detail="Enter a valid date (YYYY-MM-DD) and 24-hour time (HH:MM).")
    if parsed_date < date.today():
        raise HTTPException(status_code=422, detail="Appointment date cannot be in the past.")


# ---------------------------------------------------------------------------
# PART 3: Worker Availability & Appointments
# ---------------------------------------------------------------------------
@router.post("/api/appointments/slots")
def create_availability_slot(
    payload: AvailabilitySlotCreate,
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db),
):
    worker = current_user.worker_profile
    if not worker:
        raise HTTPException(status_code=404, detail="Worker profile not found.")
    try:
        d = datetime.strptime(payload.slot_date, "%Y-%m-%d").date()
        t_start = datetime.strptime(payload.start_time, "%H:%M").time()
        t_end = datetime.strptime(payload.end_time, "%H:%M").time()
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid date or time format.")
    if d < date.today():
        raise HTTPException(status_code=422, detail="Availability slot date cannot be in the past.")
    if t_end <= t_start:
        raise HTTPException(status_code=422, detail="End time must be after start time.")

    dup = db.query(WorkerAvailabilitySlot).filter(
        WorkerAvailabilitySlot.worker_id == worker.id,
        WorkerAvailabilitySlot.slot_date == payload.slot_date,
        WorkerAvailabilitySlot.start_time == payload.start_time,
        WorkerAvailabilitySlot.is_available.is_(True),
    ).first()
    if dup:
        raise HTTPException(status_code=409, detail="An active availability slot already exists for that start time.")

    slot = WorkerAvailabilitySlot(
        worker_id=worker.id,
        slot_date=payload.slot_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        consultation_type=payload.consultation_type,
        is_available=True,
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return {
        "id": slot.id,
        "slot_date": slot.slot_date,
        "start_time": slot.start_time,
        "end_time": slot.end_time,
        "consultation_type": slot.consultation_type,
        "is_available": slot.is_available,
    }


@router.get("/api/appointments/slots")
def list_availability_slots(
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    today_str = date.today().isoformat()
    q = db.query(WorkerAvailabilitySlot).filter(
        WorkerAvailabilitySlot.is_available.is_(True),
        WorkerAvailabilitySlot.slot_date >= today_str,
    )
    if current_user.role == ROLE_PATIENT:
        patient = current_user.patient_profile
        if not patient or not patient.assigned_worker_id:
            return []
        q = q.filter(WorkerAvailabilitySlot.worker_id == patient.assigned_worker_id)
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile:
            return []
        q = q.filter(WorkerAvailabilitySlot.worker_id == current_user.worker_profile.id)

    rows = q.order_by(WorkerAvailabilitySlot.slot_date.asc(), WorkerAvailabilitySlot.start_time.asc()).all()
    return [
        {
            "id": s.id,
            "worker_id": s.worker_id,
            "worker_name": s.worker.user.full_name if s.worker and s.worker.user else "Health Worker",
            "slot_date": s.slot_date,
            "start_time": s.start_time,
            "end_time": s.end_time,
            "consultation_type": s.consultation_type,
            "is_available": s.is_available,
        }
        for s in rows
    ]


@router.delete("/api/appointments/slots/{slot_id}")
def delete_availability_slot(
    slot_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    slot = db.query(WorkerAvailabilitySlot).filter(WorkerAvailabilitySlot.id == slot_id).first()
    if not slot:
        raise HTTPException(status_code=404, detail="Availability slot not found.")
    if current_user.role == ROLE_WORKER:
        if not current_user.worker_profile or slot.worker_id != current_user.worker_profile.id:
            raise HTTPException(status_code=403, detail="Cannot remove another worker's slot.")
    elif current_user.role != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Only workers or administrators can remove slots.")
    db.delete(slot)
    db.commit()
    return {"message": "Availability slot removed."}


@router.post("/api/appointments")
def request_appointment(
    payload: AppointmentCreate,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = current_user.patient_profile
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    if not patient.assigned_worker_id or not patient.assigned_worker:
        raise HTTPException(status_code=400, detail="You do not have an assigned healthcare worker yet. Contact an administrator.")

    _validate_future_slot(payload.appointment_date, payload.appointment_time)
    _check_double_booking(db, patient.assigned_worker_id, patient.id, payload.appointment_date, payload.appointment_time)

    slot_id = payload.slot_id
    if slot_id is not None:
        slot = db.query(WorkerAvailabilitySlot).filter(
            WorkerAvailabilitySlot.id == slot_id,
            WorkerAvailabilitySlot.worker_id == patient.assigned_worker_id,
            WorkerAvailabilitySlot.is_available.is_(True),
        ).first()
        if not slot:
            raise HTTPException(status_code=404, detail="Selected worker availability slot is no longer available.")

    appt = Appointment(
        patient_id=patient.id,
        worker_id=patient.assigned_worker_id,
        slot_id=slot_id,
        appointment_date=payload.appointment_date,
        appointment_time=payload.appointment_time,
        consultation_type=payload.consultation_type,
        reason=(payload.reason or "").strip() or None,
        status="pending",
    )
    db.add(appt)
    db.commit()
    db.refresh(appt)
    log_activity(db, current_user.id, "APPOINTMENT_REQUESTED", f"Patient {patient.patient_code} requested {appt.consultation_type} appointment on {appt.appointment_date} {appt.appointment_time}")
    return _serialize_appointment(appt)


@router.get("/api/appointments")
def list_appointments(
    status_filter: Optional[str] = Query(None, pattern="^(pending|approved|rejected|completed|cancelled)$"),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    q = db.query(Appointment)
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            return []
        q = q.filter(Appointment.patient_id == current_user.patient_profile.id)
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile:
            return []
        q = q.filter(Appointment.worker_id == current_user.worker_profile.id)
    if status_filter:
        q = q.filter(Appointment.status == status_filter)

    rows = q.order_by(Appointment.appointment_date.asc(), Appointment.appointment_time.asc(), Appointment.id.desc()).all()

    # Detect double-booking overlaps among active/pending appointments for admin monitoring
    seen_counts: dict[tuple[int, str, str], int] = {}
    for row in rows:
        if row.status in {"pending", "approved"}:
            key = (row.worker_id, row.appointment_date, row.appointment_time)
            seen_counts[key] = seen_counts.get(key, 0) + 1
    conflict_keys = {k for k, c in seen_counts.items() if c > 1}
    return [_serialize_appointment(r, conflict_keys) for r in rows]


@router.put("/api/appointments/{appointment_id}/status")
def update_appointment_status(
    appointment_id: int,
    payload: AppointmentStatusUpdate,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")

    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile or appt.patient_id != current_user.patient_profile.id:
            raise HTTPException(status_code=403, detail="Access denied.")
        if payload.status != "cancelled":
            raise HTTPException(status_code=403, detail="Patients can only cancel their appointments.")
        if appt.status not in {"pending", "approved"}:
            raise HTTPException(status_code=400, detail=f"Cannot cancel an appointment with status {appt.status}.")
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile or appt.worker_id != current_user.worker_profile.id:
            raise HTTPException(status_code=403, detail="Access denied.")
    elif current_user.role != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Access denied.")

    if payload.status == "approved":
        _check_double_booking(db, appt.worker_id, appt.patient_id, appt.appointment_date, appt.appointment_time, exclude_id=appt.id)
        if appt.consultation_type in {"audio", "video"} and not appt.meeting_room_code:
            appt.meeting_room_code = f"vc-{appt.id}-{secrets.token_urlsafe(8)}"

    appt.status = payload.status
    if payload.worker_remarks is not None:
        appt.worker_remarks = payload.worker_remarks.strip() or None
    db.commit()
    db.refresh(appt)
    log_activity(db, current_user.id, f"APPOINTMENT_{payload.status.upper()}", f"Appointment #{appt.id} updated to {payload.status}")
    return _serialize_appointment(appt)


@router.put("/api/appointments/{appointment_id}/reschedule")
def reschedule_appointment(
    appointment_id: int,
    payload: AppointmentRescheduleRequest,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    if not current_user.patient_profile or appt.patient_id != current_user.patient_profile.id:
        raise HTTPException(status_code=403, detail="Access denied.")
    if appt.status not in {"pending", "approved"}:
        raise HTTPException(status_code=400, detail="Only pending or approved appointments can be rescheduled.")

    _validate_future_slot(payload.appointment_date, payload.appointment_time)
    _check_double_booking(db, appt.worker_id, appt.patient_id, payload.appointment_date, payload.appointment_time, exclude_id=appt.id)

    appt.appointment_date = payload.appointment_date
    appt.appointment_time = payload.appointment_time
    if payload.consultation_type:
        appt.consultation_type = payload.consultation_type
    if payload.reason is not None:
        appt.reason = payload.reason.strip() or None
    appt.status = "pending"
    db.commit()
    db.refresh(appt)
    log_activity(db, current_user.id, "APPOINTMENT_RESCHEDULED", f"Appointment #{appt.id} rescheduled to {appt.appointment_date} {appt.appointment_time}")
    return _serialize_appointment(appt)


# ---------------------------------------------------------------------------
# PART 4: Private One-to-One Messaging (Patient <-> Assigned Worker)
# ---------------------------------------------------------------------------
@router.get("/api/messages/threads")
def list_message_threads(
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    if current_user.role == ROLE_PATIENT:
        patient = current_user.patient_profile
        if not patient or not patient.assigned_worker:
            return []
        worker = patient.assigned_worker
        msgs = db.query(Message).filter(Message.patient_id == patient.id, Message.worker_id == worker.id).order_by(Message.created_at.desc(), Message.id.desc()).all()
        unread = sum(1 for m in msgs if not m.is_read and m.sender_user_id != current_user.id)
        last = msgs[0] if msgs else None
        return [{
            "patient_id": patient.id,
            "worker_id": worker.id,
            "peer_name": worker.user.full_name if worker.user else "Healthcare Worker",
            "peer_code": worker.worker_code,
            "peer_phone": worker.phone or "",
            "unread_count": unread,
            "last_message": (last.body or last.attachment_name or "") if last else "",
            "last_at": last.created_at.strftime("%Y-%m-%d %H:%M") if last else None,
        }]

    if current_user.role == ROLE_WORKER:
        worker = current_user.worker_profile
        if not worker:
            return []
        patients = db.query(Patient).filter(Patient.assigned_worker_id == worker.id).all()
        threads = []
        for p in patients:
            msgs = db.query(Message).filter(Message.patient_id == p.id, Message.worker_id == worker.id).order_by(Message.created_at.desc(), Message.id.desc()).all()
            unread = sum(1 for m in msgs if not m.is_read and m.sender_user_id != current_user.id)
            last = msgs[0] if msgs else None
            threads.append({
                "patient_id": p.id,
                "worker_id": worker.id,
                "peer_name": p.user.full_name if p.user else "Patient",
                "peer_code": p.patient_code,
                "peer_phone": p.phone or "",
                "unread_count": unread,
                "last_message": (last.body or last.attachment_name or "") if last else "",
                "last_at": last.created_at.strftime("%Y-%m-%d %H:%M") if last else None,
            })
        return threads

    raise HTTPException(status_code=403, detail="Administrators cannot browse private clinical message threads.")


@router.get("/api/messages/attachments/{message_id}")
def get_message_attachment(
    message_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    msg = db.query(Message).filter(Message.id == message_id).first()
    if not msg or not msg.attachment_path:
        raise HTTPException(status_code=404, detail="Attachment not found.")
    _assert_patient_messaging_access(db, msg.patient_id, current_user)
    file_path = (UPLOAD_DIR / msg.attachment_path).resolve()
    if not file_path.is_file() or UPLOAD_DIR not in file_path.parents:
        raise HTTPException(status_code=404, detail="Attachment file missing on server.")
    return FileResponse(file_path, media_type=msg.attachment_mime or "application/octet-stream", filename=msg.attachment_name or file_path.name)


@router.get("/api/messages/{patient_id}")
def get_conversation_messages(
    patient_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    patient, worker = _assert_patient_messaging_access(db, patient_id, current_user)
    msgs = db.query(Message).filter(
        Message.patient_id == patient.id,
        Message.worker_id == worker.id,
    ).order_by(Message.created_at.asc(), Message.id.asc()).all()

    now = datetime.utcnow()
    updated = False
    for m in msgs:
        if m.sender_user_id != current_user.id and not m.is_read:
            m.is_read = True
            m.read_at = now
            updated = True
    if updated:
        db.commit()

    return {
        "patient_id": patient.id,
        "worker_id": worker.id,
        "patient_name": patient.user.full_name if patient.user else "Patient",
        "worker_name": worker.user.full_name if worker.user else "Healthcare Worker",
        "messages": [
            {
                "id": m.id,
                "sender_user_id": m.sender_user_id,
                "sender_name": m.sender.full_name if m.sender else "User",
                "sender_role": m.sender.role if m.sender else "",
                "is_mine": m.sender_user_id == current_user.id,
                "body": m.body or "",
                "has_attachment": bool(m.attachment_path),
                "attachment_name": m.attachment_name,
                "attachment_mime": m.attachment_mime,
                "is_read": bool(m.is_read),
                "read_at": m.read_at.strftime("%Y-%m-%d %H:%M") if m.read_at else None,
                "created_at": m.created_at.strftime("%Y-%m-%d %H:%M") if m.created_at else None,
            }
            for m in msgs
        ],
    }


@router.post("/api/messages/{patient_id}")
def send_conversation_message(
    patient_id: int,
    body: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    patient, worker = _assert_patient_messaging_access(db, patient_id, current_user)
    clean_body = (body or "").strip()
    if len(clean_body) > 2000:
        raise HTTPException(status_code=422, detail="Message body cannot exceed 2,000 characters.")
    if not clean_body and (not file or not file.filename):
        raise HTTPException(status_code=422, detail="Enter a message or attach a file.")

    attach_rel = None
    attach_name = None
    attach_mime = None
    if file and file.filename:
        safe_orig = Path(file.filename).name
        ext = Path(safe_orig).suffix.lower()
        if ext not in ALLOWED_MSG_EXTENSIONS:
            raise HTTPException(status_code=400, detail="Unsupported attachment format. Allowed: JPG, PNG, WEBP, PDF.")
        raw_bytes = file.file.read(MAX_MSG_UPLOAD_BYTES + 1)
        if len(raw_bytes) > MAX_MSG_UPLOAD_BYTES:
            raise HTTPException(status_code=400, detail="Attachment exceeds 5 MB size limit.")
        stored_name = f"msg_{uuid.uuid4().hex[:12]}_{safe_orig}"
        dest = (UPLOAD_DIR / stored_name).resolve()
        with open(dest, "wb") as out:
            out.write(raw_bytes)
        attach_rel = stored_name
        attach_name = safe_orig
        attach_mime = file.content_type or "application/octet-stream"

    msg = Message(
        patient_id=patient.id,
        worker_id=worker.id,
        sender_user_id=current_user.id,
        body=clean_body or None,
        attachment_path=attach_rel,
        attachment_name=attach_name,
        attachment_mime=attach_mime,
        is_read=False,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return {
        "id": msg.id,
        "sender_user_id": msg.sender_user_id,
        "sender_name": current_user.full_name,
        "is_mine": True,
        "body": msg.body or "",
        "has_attachment": bool(msg.attachment_path),
        "attachment_name": msg.attachment_name,
        "is_read": False,
        "created_at": msg.created_at.strftime("%Y-%m-%d %H:%M"),
    }


# ---------------------------------------------------------------------------
# PART 6 & 7: Unified Patient Record & Worker Consultations
# ---------------------------------------------------------------------------
@router.get("/api/consultations/unified-record/{patient_id}")
def get_unified_patient_record(
    patient_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    if current_user.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Administrators cannot access full private patient medical records.")
    patient = get_accessible_patient(db, patient_id, current_user)

    docs = db.query(MedicalDocument).filter(MedicalDocument.patient_id == patient.id).order_by(MedicalDocument.created_at.desc()).all()
    schedules = db.query(MedicationSchedule).filter(MedicationSchedule.patient_id == patient.id).order_by(MedicationSchedule.created_at.desc()).all()
    consults = db.query(ConsultationRecord).filter(ConsultationRecord.patient_id == patient.id).order_by(ConsultationRecord.created_at.desc()).all()
    appts = db.query(Appointment).filter(Appointment.patient_id == patient.id).order_by(Appointment.appointment_date.desc(), Appointment.appointment_time.desc()).all()
    emergencies = db.query(EmergencyCase).filter(EmergencyCase.patient_id == patient.id).order_by(EmergencyCase.created_at.desc()).all()
    shared = db.query(SharedHealthGuide).filter(SharedHealthGuide.patient_id == patient.id).order_by(SharedHealthGuide.created_at.desc()).all()

    w = patient.assigned_worker
    return {
        "profile": {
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
        },
        "assigned_worker": {
            "id": w.id,
            "name": w.user.full_name if w.user else "Health Worker",
            "worker_code": w.worker_code,
            "phone": w.phone,
            "phc_center": w.phc_center,
        } if w else None,
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "document_type": d.document_type,
                "file_name": d.file_name,
                "status": d.status,
                "notes": d.notes,
                "created_at": d.created_at.strftime("%Y-%m-%d %H:%M") if d.created_at else None,
                "ocr_verified": bool(d.ocr_result and d.ocr_result.is_verified),
                "simplified_summary": d.translated_info.simplified_english if d.translated_info else None,
            }
            for d in docs
        ],
        "medications": [
            {
                "id": m.id,
                "medicine_name": m.medicine_name,
                "dosage": m.dosage,
                "frequency": m.frequency,
                "timing": m.timing,
                "status": m.status,
                "reminder_time": m.reminder_time,
                "is_taken_today": bool(m.is_taken_today),
            }
            for m in schedules
        ],
        "consultations": [
            {
                "id": c.id,
                "worker_name": c.worker.user.full_name if c.worker and c.worker.user else "Health Worker",
                "appointment_id": c.appointment_id,
                "symptoms": c.symptoms or "",
                "observations": c.observations or "",
                "clinical_remarks": c.clinical_remarks or "",
                "follow_up_instructions": c.follow_up_instructions or "",
                "next_follow_up_date": c.next_follow_up_date or "",
                "linked_document_ids": json.loads(c.linked_document_ids) if c.linked_document_ids else [],
                "status": c.status,
                "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else None,
            }
            for c in consults
        ],
        "appointments": [_serialize_appointment(a) for a in appts],
        "emergency_cases": [
            {
                "id": e.id,
                "urgency_level": e.urgency_level,
                "symptoms_summary": e.symptoms_summary or "",
                "status": e.status,
                "worker_remarks": e.worker_remarks or "",
                "created_at": e.created_at.strftime("%Y-%m-%d %H:%M") if e.created_at else None,
            }
            for e in emergencies
        ],
        "shared_guides": [
            {
                "id": s.id,
                "title_en": s.content.title_en if s.content else "",
                "note": s.note or "",
                "created_at": s.created_at.strftime("%Y-%m-%d %H:%M") if s.created_at else None,
            }
            for s in shared
        ],
    }


@router.post("/api/consultations")
def create_consultation_entry(
    payload: ConsultationCreate,
    current_user: User = Depends(require_worker),
    db: Session = Depends(get_db),
):
    patient = get_accessible_patient(db, payload.patient_id, current_user)
    worker = current_user.worker_profile
    linked_ids: list[int] = []
    if payload.linked_document_ids:
        owned_ids = {
            d.id
            for d in db.query(MedicalDocument.id).filter(
                MedicalDocument.patient_id == patient.id,
                MedicalDocument.id.in_(payload.linked_document_ids),
            ).all()
        }
        linked_ids = [doc_id for doc_id in payload.linked_document_ids if doc_id in owned_ids]

    record = ConsultationRecord(
        patient_id=patient.id,
        worker_id=worker.id,
        appointment_id=payload.appointment_id,
        symptoms=(payload.symptoms or "").strip() or None,
        observations=(payload.observations or "").strip() or None,
        clinical_remarks=(payload.clinical_remarks or "").strip() or None,
        follow_up_instructions=(payload.follow_up_instructions or "").strip() or None,
        next_follow_up_date=(payload.next_follow_up_date or "").strip() or None,
        linked_document_ids=json.dumps(linked_ids),
        status=payload.status,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    log_activity(db, current_user.id, "CONSULTATION_RECORDED", f"Worker {worker.worker_code} recorded consultation #{record.id} for {patient.patient_code}")
    return {
        "id": record.id,
        "patient_id": record.patient_id,
        "status": record.status,
        "next_follow_up_date": record.next_follow_up_date,
        "message": "Consultation record saved successfully.",
    }


@router.get("/api/consultations")
def list_consultations(
    patient_id: Optional[int] = None,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    if current_user.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Administrators receive aggregate consultation metrics only.")
    q = db.query(ConsultationRecord)
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            return []
        q = q.filter(ConsultationRecord.patient_id == current_user.patient_profile.id)
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile:
            return []
        assigned_ids = [p.id for p in current_user.worker_profile.assigned_patients]
        if not assigned_ids:
            return []
        q = q.filter(ConsultationRecord.patient_id.in_(assigned_ids))
    if patient_id is not None:
        get_accessible_patient(db, patient_id, current_user)
        q = q.filter(ConsultationRecord.patient_id == patient_id)

    rows = q.order_by(ConsultationRecord.created_at.desc(), ConsultationRecord.id.desc()).all()
    return [
        {
            "id": c.id,
            "patient_id": c.patient_id,
            "patient_name": c.patient.user.full_name if c.patient and c.patient.user else "Patient",
            "worker_name": c.worker.user.full_name if c.worker and c.worker.user else "Health Worker",
            "symptoms": c.symptoms or "",
            "observations": c.observations or "",
            "clinical_remarks": c.clinical_remarks or "",
            "follow_up_instructions": c.follow_up_instructions or "",
            "next_follow_up_date": c.next_follow_up_date or "",
            "status": c.status,
            "created_at": c.created_at.strftime("%Y-%m-%d %H:%M") if c.created_at else None,
        }
        for c in rows
    ]


# ---------------------------------------------------------------------------
# PART 5: WebRTC Consultation Config & Signaling
# ---------------------------------------------------------------------------
def _assert_appointment_participant(db: Session, appointment_id: int, user: User) -> Appointment:
    appt = db.query(Appointment).filter(Appointment.id == appointment_id).first()
    if not appt:
        raise HTTPException(status_code=404, detail="Appointment not found.")
    is_patient = user.role == ROLE_PATIENT and user.patient_profile and user.patient_profile.id == appt.patient_id
    is_worker = user.role == ROLE_WORKER and user.worker_profile and user.worker_profile.id == appt.worker_id
    if not (is_patient or is_worker):
        raise HTTPException(status_code=403, detail="Only the appointment's patient and assigned healthcare worker can access this consultation.")
    if appt.status != "approved":
        raise HTTPException(status_code=409, detail="Consultation room opens only after the appointment is approved.")
    if appt.consultation_type not in {"audio", "video"}:
        raise HTTPException(status_code=400, detail="This appointment is marked in-person rather than audio/video.")
    return appt


@router.get("/api/consultations/appointments/{appointment_id}/rtc-config")
def get_rtc_config(
    appointment_id: int,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    appt = _assert_appointment_participant(db, appointment_id, current_user)
    ice_servers: list[dict[str, Any]] = [{"urls": ["stun:stun.l.google.com:19302"]}]
    turn_url = (os.getenv("TURN_SERVER_URL") or "").strip()
    turn_user = (os.getenv("TURN_USERNAME") or "").strip()
    turn_cred = (os.getenv("TURN_CREDENTIAL") or "").strip()
    if turn_url:
        turn_entry: dict[str, Any] = {"urls": [turn_url]}
        if turn_user and turn_cred:
            turn_entry["username"] = turn_user
            turn_entry["credential"] = turn_cred
        ice_servers.append(turn_entry)
    return {
        "appointment_id": appt.id,
        "room_code": appt.meeting_room_code,
        "consultation_type": appt.consultation_type,
        "recording_enabled": False,
        "turn_configured": bool(turn_url),
        "turn_note": None if turn_url else "STUN-only WebRTC configured. Strict cellular/Symmetric NAT networks require setting TURN_SERVER_URL in backend .env for guaranteed relay connectivity.",
        "ice_servers": ice_servers,
    }


@router.post("/api/consultations/appointments/{appointment_id}/signal")
def post_webrtc_signal(
    appointment_id: int,
    payload: WebRTCSignalCreate,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    _assert_appointment_participant(db, appointment_id, current_user)
    row = WebRTCSignal(
        appointment_id=appointment_id,
        sender_user_id=current_user.id,
        signal_type=payload.signal_type,
        payload_json=json.dumps(payload.payload),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "signal_type": row.signal_type}


@router.get("/api/consultations/appointments/{appointment_id}/signals")
def poll_webrtc_signals(
    appointment_id: int,
    since_id: int = Query(0, ge=0),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    _assert_appointment_participant(db, appointment_id, current_user)
    rows = db.query(WebRTCSignal).filter(
        WebRTCSignal.appointment_id == appointment_id,
        WebRTCSignal.id > since_id,
        WebRTCSignal.sender_user_id != current_user.id,
    ).order_by(WebRTCSignal.id.asc()).all()
    return [
        {
            "id": r.id,
            "sender_user_id": r.sender_user_id,
            "signal_type": r.signal_type,
            "payload": json.loads(r.payload_json),
        }
        for r in rows
    ]


@router.websocket("/ws/webrtc/{appointment_id}")
async def webrtc_websocket(websocket: WebSocket, appointment_id: int, token: str = Query(...)):
    db = next(get_db())
    try:
        try:
            payload = decode_access_token(token)
            user = db.query(User).filter(User.id == payload.get("user_id"), User.is_active.is_(True)).first()
            if not user:
                await websocket.close(code=4401)
                return
            _assert_appointment_participant(db, appointment_id, user)
        except HTTPException:
            await websocket.close(code=4403)
            return
    finally:
        db.close()

    await _rtc_rooms.connect(appointment_id, user.id, websocket)
    await _rtc_rooms.broadcast_except(appointment_id, user.id, {"type": "peer_joined", "user_id": user.id})
    try:
        while True:
            data = await websocket.receive_json()
            await _rtc_rooms.broadcast_except(appointment_id, user.id, {**data, "sender_user_id": user.id})
    except WebSocketDisconnect:
        _rtc_rooms.disconnect(appointment_id, websocket)
        await _rtc_rooms.broadcast_except(appointment_id, user.id, {"type": "peer_left", "user_id": user.id})


# ---------------------------------------------------------------------------
# PART 8: Emergency Case Workflow
# ---------------------------------------------------------------------------
def _serialize_emergency(e: EmergencyCase) -> dict[str, Any]:
    return {
        "id": e.id,
        "patient_id": e.patient_id,
        "patient_name": e.patient.user.full_name if e.patient and e.patient.user else "Patient",
        "patient_code": e.patient.patient_code if e.patient else "",
        "assigned_worker_id": e.assigned_worker_id,
        "assigned_worker_name": e.worker.user.full_name if e.worker and e.worker.user else None,
        "urgency_level": e.urgency_level,
        "symptoms_summary": e.symptoms_summary or "",
        "contact_phone": e.contact_phone or (e.patient.phone if e.patient else "") or "",
        "location_text": e.location_text or (e.patient.village if e.patient else "") or "",
        "status": e.status,
        "worker_remarks": e.worker_remarks or "",
        "admin_notes": e.admin_notes or "",
        "created_at": e.created_at.strftime("%Y-%m-%d %H:%M") if e.created_at else None,
        "resolved_at": e.resolved_at.strftime("%Y-%m-%d %H:%M") if e.resolved_at else None,
    }


@router.post("/api/emergencies")
def create_emergency_case(
    payload: EmergencyCaseCreate,
    current_user: User = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = current_user.patient_profile
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    case = EmergencyCase(
        patient_id=patient.id,
        assigned_worker_id=patient.assigned_worker_id,
        urgency_level=payload.urgency_level,
        symptoms_summary=payload.symptoms_summary.strip(),
        contact_phone=(payload.contact_phone or patient.phone or "").strip() or None,
        location_text=(payload.location_text or patient.village or "").strip() or None,
        status="open",
    )
    db.add(case)
    db.commit()
    db.refresh(case)
    log_activity(db, current_user.id, "EMERGENCY_CASE_CREATED", f"Urgent assistance case #{case.id} ({case.urgency_level}) created by {patient.patient_code}")
    return {
        **_serialize_emergency(case),
        "emergency_notice": "For life-threatening emergencies in India, call 108 (Ambulance) or 112 immediately. VillageCare does not replace emergency services.",
    }


@router.get("/api/emergencies")
def list_emergency_cases(
    status_filter: Optional[str] = Query(None, pattern="^(open|in_progress|escalated|resolved)$"),
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    q = db.query(EmergencyCase)
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile:
            return []
        q = q.filter(EmergencyCase.patient_id == current_user.patient_profile.id)
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile:
            return []
        w_id = current_user.worker_profile.id
        assigned_p_ids = [p.id for p in current_user.worker_profile.assigned_patients]
        if assigned_p_ids:
            q = q.filter((EmergencyCase.assigned_worker_id == w_id) | (EmergencyCase.patient_id.in_(assigned_p_ids)))
        else:
            q = q.filter(EmergencyCase.assigned_worker_id == w_id)
    if status_filter:
        q = q.filter(EmergencyCase.status == status_filter)

    rows = q.order_by(EmergencyCase.created_at.desc(), EmergencyCase.id.desc()).all()
    return [_serialize_emergency(r) for r in rows]


@router.put("/api/emergencies/{case_id}")
def update_emergency_case(
    case_id: int,
    payload: EmergencyCaseUpdate,
    current_user: User = Depends(require_any_authenticated),
    db: Session = Depends(get_db),
):
    case = db.query(EmergencyCase).filter(EmergencyCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Emergency case not found.")

    if current_user.role == ROLE_WORKER:
        w = current_user.worker_profile
        is_assigned = bool(w and (case.assigned_worker_id == w.id or (case.patient and case.patient.assigned_worker_id == w.id)))
        if not is_assigned:
            raise HTTPException(status_code=403, detail="Access denied to unassigned emergency case.")
    elif current_user.role != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Only healthcare workers or administrators can update emergency cases.")

    if payload.urgency_level is not None:
        case.urgency_level = payload.urgency_level
    if payload.worker_remarks is not None and current_user.role in {ROLE_WORKER, ROLE_ADMIN}:
        case.worker_remarks = payload.worker_remarks.strip() or None
    if payload.admin_notes is not None and current_user.role == ROLE_ADMIN:
        case.admin_notes = payload.admin_notes.strip() or None
    if payload.assigned_worker_id is not None and current_user.role == ROLE_ADMIN:
        worker = db.query(HealthcareWorker).filter(HealthcareWorker.id == payload.assigned_worker_id).first()
        if not worker:
            raise HTTPException(status_code=404, detail="Target healthcare worker not found.")
        case.assigned_worker_id = worker.id
    if payload.status is not None:
        case.status = payload.status
        if payload.status == "resolved" and not case.resolved_at:
            case.resolved_at = datetime.utcnow()

    db.commit()
    db.refresh(case)
    log_activity(db, current_user.id, "EMERGENCY_CASE_UPDATED", f"Emergency case #{case.id} -> status={case.status}, urgency={case.urgency_level}")
    return _serialize_emergency(case)
