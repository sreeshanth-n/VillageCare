"""Shared authorization helper for medical-document APIs."""
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.config import ROLE_PATIENT, ROLE_WORKER, ROLE_ADMIN
from app.models import User, Patient, MedicalDocument


def get_accessible_patient(db: Session, patient_id: int, current_user: User) -> Patient:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
    if current_user.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Administrators do not have access to patient medical records.")
    if current_user.role == ROLE_PATIENT:
        if not current_user.patient_profile or patient.id != current_user.patient_profile.id:
            raise HTTPException(status_code=403, detail="Access denied to this patient record.")
    elif current_user.role == ROLE_WORKER:
        if not current_user.worker_profile or patient.assigned_worker_id != current_user.worker_profile.id:
            raise HTTPException(status_code=403, detail="This patient is not assigned to your account.")
    else:
        raise HTTPException(status_code=403, detail="Access denied to this patient record.")
    return patient


def get_accessible_document(db: Session, document_id: int, current_user: User) -> MedicalDocument:
    if current_user.role == ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Administrators do not have access to patient medical records.")
    document = db.query(MedicalDocument).filter(MedicalDocument.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Medical document not found.")
    get_accessible_patient(db, document.patient_id, current_user)
    return document
