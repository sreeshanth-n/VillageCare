from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, Float, DateTime, ForeignKey, Index
)
from sqlalchemy.orm import relationship
from app.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(150), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    role = Column(String(50), nullable=False, default="patient")  # patient, healthcare_worker, admin
    preferred_language = Column(String(10), nullable=False, default="en")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    patient_profile = relationship("Patient", back_populates="user", uselist=False, cascade="all, delete-orphan")
    worker_profile = relationship("HealthcareWorker", back_populates="user", uselist=False, cascade="all, delete-orphan")
    admin_profile = relationship("Admin", back_populates="user", uselist=False, cascade="all, delete-orphan")
    activity_logs = relationship("ActivityLog", back_populates="user")
    uploaded_documents = relationship("MedicalDocument", foreign_keys="MedicalDocument.uploaded_by_user_id", back_populates="uploaded_by_user")


class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    patient_code = Column(String(50), unique=True, index=True, nullable=False)
    age = Column(Integer, nullable=True)
    gender = Column(String(20), nullable=True)  # Male, Female, Other
    village = Column(String(150), nullable=True)
    phone = Column(String(20), nullable=True)
    preferred_language = Column(String(10), default="hi")  # 'hi' or 'en'
    emergency_contact = Column(String(100), nullable=True)
    caregiver_name = Column(String(150), nullable=True)
    caregiver_phone = Column(String(30), nullable=True)
    caregiver_consent = Column(Boolean, default=False, nullable=False)
    assigned_worker_id = Column(Integer, ForeignKey("healthcare_workers.id"), nullable=True)
    care_notes = Column(Text, nullable=True)

    # Relationships
    user = relationship("User", back_populates="patient_profile")
    assigned_worker = relationship("HealthcareWorker", back_populates="assigned_patients")
    documents = relationship("MedicalDocument", back_populates="patient", cascade="all, delete-orphan")
    schedules = relationship("MedicationSchedule", back_populates="patient", cascade="all, delete-orphan")


class HealthcareWorker(Base):
    __tablename__ = "healthcare_workers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    worker_code = Column(String(50), unique=True, index=True, nullable=False)
    qualification = Column(String(150), nullable=True)  # Community health roles and qualifications.
    phc_center = Column(String(150), nullable=True)      # Primary Health Centre
    assigned_village = Column(String(150), nullable=True)
    phone = Column(String(20), nullable=True)

    # Relationships
    user = relationship("User", back_populates="worker_profile")
    assigned_patients = relationship("Patient", back_populates="assigned_worker")


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    admin_code = Column(String(50), unique=True, nullable=False)
    department = Column(String(150), nullable=True)
    phone = Column(String(20), nullable=True)

    # Relationships
    user = relationship("User", back_populates="admin_profile")


class MedicalDocument(Base):
    __tablename__ = "medical_documents"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    uploaded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    document_type = Column(String(50), default="prescription")  # prescription, lab_report, discharge_summary
    file_path = Column(String(500), nullable=False)
    file_name = Column(String(255), nullable=False)
    file_size = Column(Integer, default=0)
    mime_type = Column(String(100), default="image/jpeg")
    status = Column(String(50), default="uploaded")  # uploaded, ocr_completed, processed, failed
    notes = Column(Text, nullable=True)              # Notes added by healthcare worker or patient
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    patient = relationship("Patient", back_populates="documents")
    uploaded_by_user = relationship("User", foreign_keys=[uploaded_by_user_id], back_populates="uploaded_documents")
    ocr_result = relationship("OCRResult", back_populates="document", uselist=False, cascade="all, delete-orphan")
    translated_info = relationship("TranslatedMedicalInformation", back_populates="document", uselist=False, cascade="all, delete-orphan")
    schedules = relationship("MedicationSchedule", back_populates="document")


class OCRResult(Base):
    __tablename__ = "ocr_results"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("medical_documents.id", ondelete="CASCADE"), unique=True, nullable=False)
    raw_text = Column(Text, nullable=False)
    corrected_text = Column(Text, nullable=True)
    confidence_score = Column(Float, default=0.0)
    is_verified = Column(Boolean, default=False)
    verified_by_role = Column(String(40), nullable=True)
    verified_at = Column(DateTime, nullable=True)
    correction_history_json = Column(Text, nullable=True)
    language_detected = Column(String(50), default="eng")
    ocr_engine = Column(String(50), default="tesseract")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    document = relationship("MedicalDocument", back_populates="ocr_result")


class TranslatedMedicalInformation(Base):
    __tablename__ = "translated_medical_information"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("medical_documents.id", ondelete="CASCADE"), unique=True, nullable=False)
    extracted_medicines_json = Column(Text, nullable=True)  # JSON serialized list of medicines
    doctor_notes = Column(Text, nullable=True)
    warnings = Column(Text, nullable=True)
    simplified_english = Column(Text, nullable=True)
    simplified_hindi = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    document = relationship("MedicalDocument", back_populates="translated_info")


class MedicationSchedule(Base):
    __tablename__ = "medication_schedules"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    document_id = Column(Integer, ForeignKey("medical_documents.id", ondelete="SET NULL"), nullable=True)
    medicine_name = Column(String(150), nullable=False)
    dosage = Column(String(100), nullable=False)
    frequency = Column(String(100), nullable=False)  # Once daily, Twice daily, etc.
    timing = Column(String(150), nullable=True)      # After food, Before food, etc.
    start_date = Column(String(50), nullable=True)
    end_date = Column(String(50), nullable=True)
    reminder_time = Column(String(100), default="08:00 AM, 08:00 PM")
    status = Column(String(50), default="active")    # active, completed, discontinued
    is_taken_today = Column(Boolean, default=False)
    last_taken_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    duration_days = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    patient = relationship("Patient", back_populates="schedules")
    document = relationship("MedicalDocument", back_populates="schedules")
    dose_events = relationship("DoseEvent", back_populates="schedule", cascade="all, delete-orphan")


class DoseEvent(Base):
    __tablename__ = "dose_events"

    id = Column(Integer, primary_key=True, index=True)
    schedule_id = Column(Integer, ForeignKey("medication_schedules.id", ondelete="CASCADE"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    due_at_utc = Column(DateTime, nullable=False)
    status = Column(String(20), nullable=False, default="due")
    snoozed_until_utc = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    schedule = relationship("MedicationSchedule", back_populates="dose_events")
    __table_args__ = (Index("ix_dose_event_schedule_due", "schedule_id", "due_at_utc", unique=True),)


class DoseLog(Base):
    __tablename__ = "dose_logs"

    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(Integer, ForeignKey("dose_events.id", ondelete="CASCADE"), nullable=False, unique=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    action = Column(String(20), nullable=False)
    action_at_utc = Column(DateTime, default=datetime.utcnow, nullable=False)
    note = Column(String(250), nullable=True)


class CaregiverAlert(Base):
    __tablename__ = "caregiver_alerts"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False)
    event_id = Column(Integer, ForeignKey("dose_events.id", ondelete="CASCADE"), nullable=False, unique=True)
    message = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    acknowledged_at = Column(DateTime, nullable=True)


class HealthcareContent(Base):
    __tablename__ = "healthcare_content"

    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(50), nullable=False, index=True)  # common_diseases, hygiene, maternal, child, elderly, preventive, first_aid, faqs
    title_en = Column(String(200), nullable=False)
    title_hi = Column(String(200), nullable=False)
    content_en = Column(Text, nullable=False)
    content_hi = Column(Text, nullable=False)
    emergency_warning_en = Column(Text, nullable=True)
    emergency_warning_hi = Column(Text, nullable=True)
    icon = Column(String(50), default="activity")
    is_active = Column(Boolean, default=True)
    seed_key = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (Index("ix_healthcare_content_seed_key", "seed_key", unique=True),)


class RecommendationRule(Base):
    __tablename__ = "recommendation_rules"

    id = Column(Integer, primary_key=True, index=True)
    rule_key = Column(String(80), unique=True, nullable=False, index=True)
    enabled = Column(Boolean, nullable=False, default=True)


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(100), nullable=False, index=True)
    description = Column(Text, nullable=False)
    ip_address = Column(String(50), nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    user = relationship("User", back_populates="activity_logs")


class VoiceInteraction(Base):
    __tablename__ = "voice_interactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    language = Column(String(10), nullable=False)
    transcript = Column(Text, nullable=False)
    intent = Column(String(50), nullable=False)
    answer_text = Column(Text, nullable=False)
    is_emergency = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class Facility(Base):
    __tablename__ = "facilities"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    facility_type = Column(String(40), nullable=False)  # government hospital, PHC, CHC, district hospital, other
    district = Column(String(120), nullable=False)
    locality = Column(String(150), nullable=False)  # village or town
    address = Column(Text, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    open_24x7 = Column(Boolean, nullable=False, default=False)
    services = Column(Text, nullable=False, default="[]")
    phone = Column(String(30), nullable=True)
    sample_data = Column(Boolean, nullable=False, default=True)
    verified = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (Index("ix_facility_name_district", "name", "district", unique=True),)


class SharedHealthGuide(Base):
    __tablename__ = "shared_health_guides"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    content_id = Column(Integer, ForeignKey("healthcare_content.id", ondelete="CASCADE"), nullable=False)
    note = Column(Text, nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    patient = relationship("Patient")
    worker = relationship("HealthcareWorker")
    content = relationship("HealthcareContent")


class PasswordResetRequest(Base):
    __tablename__ = "password_reset_requests"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    username_snapshot = Column(String(100), nullable=False)
    reason = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="pending")
    reset_token_hash = Column(String(128), nullable=True)
    expires_at = Column(DateTime, nullable=True)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    admin_note = Column(String(300), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    reviewed_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    user = relationship("User", foreign_keys=[user_id])
    reviewed_by = relationship("User", foreign_keys=[reviewed_by_user_id])


class PatientAssignmentHistory(Base):
    __tablename__ = "patient_assignment_history"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="SET NULL"), nullable=True, index=True)
    previous_worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="SET NULL"), nullable=True)
    action = Column(String(30), nullable=False)  # assigned, reassigned, removed
    assigned_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    patient = relationship("Patient")
    worker = relationship("HealthcareWorker", foreign_keys=[worker_id])
    previous_worker = relationship("HealthcareWorker", foreign_keys=[previous_worker_id])


class WorkerAvailabilitySlot(Base):
    __tablename__ = "worker_availability_slots"

    id = Column(Integer, primary_key=True, index=True)
    worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    slot_date = Column(String(20), nullable=False, index=True)  # YYYY-MM-DD
    start_time = Column(String(20), nullable=False)  # HH:MM
    end_time = Column(String(20), nullable=False)    # HH:MM
    consultation_type = Column(String(30), nullable=False, default="any")  # any, in_person, audio, video
    is_available = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    worker = relationship("HealthcareWorker")


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    slot_id = Column(Integer, ForeignKey("worker_availability_slots.id", ondelete="SET NULL"), nullable=True)
    appointment_date = Column(String(20), nullable=False, index=True)
    appointment_time = Column(String(20), nullable=False)
    consultation_type = Column(String(30), nullable=False)  # in_person, audio, video
    reason = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="pending")  # pending, approved, rejected, completed, cancelled
    worker_remarks = Column(Text, nullable=True)
    meeting_room_code = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    patient = relationship("Patient")
    worker = relationship("HealthcareWorker")
    slot = relationship("WorkerAvailabilitySlot")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    body = Column(Text, nullable=True)
    attachment_path = Column(String(500), nullable=True)
    attachment_name = Column(String(255), nullable=True)
    attachment_mime = Column(String(100), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    read_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    patient = relationship("Patient")
    worker = relationship("HealthcareWorker")
    sender = relationship("User", foreign_keys=[sender_user_id])


class ConsultationRecord(Base):
    __tablename__ = "consultation_records"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="CASCADE"), nullable=False, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True)
    symptoms = Column(Text, nullable=True)
    observations = Column(Text, nullable=True)
    clinical_remarks = Column(Text, nullable=True)
    follow_up_instructions = Column(Text, nullable=True)
    next_follow_up_date = Column(String(20), nullable=True)
    linked_document_ids = Column(Text, nullable=True)
    status = Column(String(30), nullable=False, default="open")  # open, follow_up_needed, completed
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    patient = relationship("Patient")
    worker = relationship("HealthcareWorker")
    appointment = relationship("Appointment")


class EmergencyCase(Base):
    __tablename__ = "emergency_cases"

    id = Column(Integer, primary_key=True, index=True)
    patient_id = Column(Integer, ForeignKey("patients.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_worker_id = Column(Integer, ForeignKey("healthcare_workers.id", ondelete="SET NULL"), nullable=True, index=True)
    urgency_level = Column(String(20), nullable=False, default="high")  # critical, high, moderate
    symptoms_summary = Column(Text, nullable=True)
    contact_phone = Column(String(30), nullable=True)
    location_text = Column(String(255), nullable=True)
    status = Column(String(30), nullable=False, default="open")  # open, in_progress, escalated, resolved
    worker_remarks = Column(Text, nullable=True)
    admin_notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    resolved_at = Column(DateTime, nullable=True)

    patient = relationship("Patient")
    worker = relationship("HealthcareWorker", foreign_keys=[assigned_worker_id])


class WebRTCSignal(Base):
    __tablename__ = "webrtc_signals"

    id = Column(Integer, primary_key=True, index=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    signal_type = Column(String(30), nullable=False)  # offer, answer, candidate, leave
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    appointment = relationship("Appointment")
    sender = relationship("User")
