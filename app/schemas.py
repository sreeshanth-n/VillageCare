from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field, field_validator

SUPPORTED_MEDICAL_LANGUAGES = {"en", "hi", "bn", "gu", "kn", "ml", "mr", "or", "pa", "ta", "te", "ur"}

# ----------------- Auth Schemas -----------------
class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    role: str = "patient"  # patient, healthcare_worker, admin
    email: Optional[str] = None
    # Patient specific optional fields
    age: Optional[int] = Field(None, ge=0, le=120)
    gender: Optional[str] = "Other"
    village: Optional[str] = None
    phone: Optional[str] = None
    preferred_language: Optional[str] = "hi"
    emergency_contact: Optional[str] = None
    # Worker specific optional fields
    qualification: Optional[str] = None
    phc_center: Optional[str] = None
    assigned_village: Optional[str] = None

    @field_validator("username")
    @classmethod
    def username_not_blank(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Enter a username or mobile number.")
        return value

    @field_validator("preferred_language")
    @classmethod
    def supported_preferred_language(cls, value):
        if value is not None and value.strip().lower() not in SUPPORTED_MEDICAL_LANGUAGES:
            raise ValueError("Choose one of the supported Indian languages.")
        return value.strip().lower() if value else value


class WorkerPatientCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)
    age: Optional[int] = Field(None, ge=0, le=120)
    gender: Optional[str] = Field(None, max_length=20)
    village: str = Field(..., min_length=2, max_length=150)
    phone: Optional[str] = Field(None, max_length=20)
    preferred_language: str = "hi"
    emergency_contact: Optional[str] = Field(None, max_length=100)

    @field_validator("preferred_language")
    @classmethod
    def supported_language(cls, value):
        value = value.strip().lower()
        if value not in SUPPORTED_MEDICAL_LANGUAGES:
            raise ValueError("Choose one of the supported Indian languages.")
        return value

class UserLogin(BaseModel):
    username: str
    password: str

class ProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    # Patient fields
    age: Optional[int] = None
    gender: Optional[str] = None
    village: Optional[str] = None
    emergency_contact: Optional[str] = None
    # Worker fields
    qualification: Optional[str] = None
    phc_center: Optional[str] = None
    assigned_village: Optional[str] = None
    # Admin fields
    department: Optional[str] = None
    preferred_language: Optional[str] = None

    @field_validator("preferred_language")
    @classmethod
    def profile_language_supported(cls, value):
        if value is not None and value.strip().lower() not in SUPPORTED_MEDICAL_LANGUAGES:
            raise ValueError("Choose one of the supported Indian languages.")
        return value.strip().lower() if value else value

class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)

class LanguagePreferenceUpdate(BaseModel):
    preferred_language: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str
    full_name: str
    user_id: int
    profile_id: Optional[int] = None
    preferred_language: Optional[str] = "hi"

class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

# ----------------- Patient Schemas -----------------
class PatientProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    village: Optional[str] = None
    phone: Optional[str] = None
    preferred_language: Optional[str] = None
    emergency_contact: Optional[str] = None
    caregiver_name: Optional[str] = Field(None, max_length=150)
    caregiver_phone: Optional[str] = Field(None, max_length=30)
    caregiver_consent: Optional[bool] = None

    @field_validator("preferred_language")
    @classmethod
    def patient_language_supported(cls, value):
        if value is not None and value.strip().lower() not in SUPPORTED_MEDICAL_LANGUAGES:
            raise ValueError("Choose one of the supported Indian languages.")
        return value.strip().lower() if value else value

class PatientOut(BaseModel):
    id: int
    user_id: int
    patient_code: str
    full_name: str
    username: str
    age: Optional[int] = None
    gender: Optional[str] = None
    village: Optional[str] = None
    phone: Optional[str] = None
    preferred_language: Optional[str] = "hi"
    emergency_contact: Optional[str] = None
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True

# ----------------- Healthcare Worker Schemas -----------------
class WorkerOut(BaseModel):
    id: int
    user_id: int
    worker_code: str
    full_name: str
    username: str
    qualification: Optional[str] = None
    phc_center: Optional[str] = None
    assigned_village: Optional[str] = None
    phone: Optional[str] = None

    class Config:
        from_attributes = True

# ----------------- Document & OCR Schemas -----------------
class DocumentOut(BaseModel):
    id: int
    patient_id: int
    patient_name: Optional[str] = None
    patient_code: Optional[str] = None
    title: str
    document_type: str
    file_name: str
    file_path: str
    status: str
    notes: Optional[str] = None
    created_at: datetime
    has_ocr: bool = False
    has_ai_result: bool = False

    class Config:
        from_attributes = True

class OCRCorrectionRequest(BaseModel):
    corrected_text: str
    confirm_unclear_fields: bool = False

class OCROut(BaseModel):
    id: int
    document_id: int
    raw_text: str
    corrected_text: Optional[str] = None
    confidence_score: float
    is_verified: bool
    language_detected: str
    ocr_engine: str
    created_at: datetime

    class Config:
        from_attributes = True

# ----------------- AI Medical Extraction & Translation Schemas -----------------
class MedicineItem(BaseModel):
    name: str
    dosage: str
    frequency: str
    duration: str
    timing: str
    instructions_en: str
    instructions_hi: str
    warnings_en: Optional[str] = None
    warnings_hi: Optional[str] = None
    purpose_en: Optional[str] = None
    purpose_hi: Optional[str] = None
    caution_en: Optional[str] = None
    caution_hi: Optional[str] = None
    possible_match: Optional[str] = None
    confidence: Optional[str] = None
    unclear_fields: List[str] = Field(default_factory=list)

class AIProcessRequest(BaseModel):
    text: Optional[str] = None  # If provided, uses this text; otherwise uses document's OCR corrected_text or raw_text
    target_language: Optional[str] = None


class AIChatRequest(BaseModel):
    question: str
    document_id: Optional[int] = None
    language: Optional[str] = "en"


class AIGuidanceRequest(BaseModel):
    document_id: int
    focus: str = Field(..., pattern="^(explain|medicines|follow_up)$")
    language: str = Field(default="en", pattern="^(en|hi|bn|gu|kn|ml|mr|or|pa|ta|te|ur)$")


class VoiceConversationTurn(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    text: str = Field(..., min_length=1, max_length=2500)


class VoiceQueryRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=500)
    language: str
    document_id: Optional[int] = None
    history: Optional[List[VoiceConversationTurn]] = Field(default=None, max_length=20)

    @field_validator("transcript")
    @classmethod
    def transcript_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Transcript cannot be empty.")
        return value.strip()


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5500)
    language: str = Field(default="en", min_length=2, max_length=16)
    pace: float = Field(default=1.0, ge=0.75, le=1.5)
    speaker: Optional[str] = Field(default=None, max_length=80)
    cacheable: bool = Field(default=False)

    @field_validator("text")
    @classmethod
    def text_must_not_be_blank(cls, value):
        if not value.strip():
            raise ValueError("Text to speak cannot be empty.")
        return value.strip()

class DocumentTranslationRequest(BaseModel):
    target_language: str

class AIProcessResponse(BaseModel):
    document_id: int
    original_text: str
    identified_medicines: List[MedicineItem]
    identified_conditions: List[str] = Field(default_factory=list)
    treatment_instructions: List[dict[str, str]] = Field(default_factory=list)
    doctor_notes: str
    warnings: str
    simplified_english: str
    simplified_hindi: str
    safety_disclaimer_en: str
    safety_disclaimer_hi: str
    medicine_cards_en: List[dict[str, str]] = Field(default_factory=list)
    medicine_cards_hi: List[dict[str, str]] = Field(default_factory=list)
    document_type: str = "prescription"
    symptoms: List[str] = Field(default_factory=list)
    doctor_info: dict[str, Optional[str]] = Field(default_factory=dict)
    lab_findings: List[dict[str, str]] = Field(default_factory=list)
    extracted_entities: dict[str, Any] = Field(default_factory=dict)
    ocr_confidence_score: Optional[float] = None
    has_uncertain_ocr: bool = False

# ----------------- Medication Reminder Schemas -----------------
class ScheduleCreate(BaseModel):
    patient_id: Optional[int] = None
    document_id: Optional[int] = None
    medicine_name: str
    dosage: str
    frequency: str
    timing: Optional[str] = "After food"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=1, le=3650)
    reminder_time: Optional[str] = "08:00 AM, 08:00 PM"
    notes: Optional[str] = None

class PrescriptionReminderChoice(BaseModel):
    medicine_index: int = Field(..., ge=0)
    reminder_time: str = Field(..., min_length=1, max_length=100)
    timing: str = Field(..., min_length=1, max_length=150)
    start_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    duration_days: int = Field(..., ge=1, le=3650)

class PrescriptionReminderRequest(BaseModel):
    choices: List[PrescriptionReminderChoice] = Field(..., min_length=1, max_length=50)

class FacilityCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    facility_type: str = Field(..., pattern=r"^(government hospital|PHC|CHC|district hospital|other)$")
    district: str = Field(..., min_length=2, max_length=120)
    locality: str = Field(..., min_length=2, max_length=150)
    address: Optional[str] = Field(None, max_length=400)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    open_24x7: bool = False
    services: List[str] = Field(default_factory=list, max_length=30)
    phone: Optional[str] = Field(None, max_length=30)
    sample_data: bool = False
    verified: bool = True

class FacilityUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=200)
    facility_type: Optional[str] = Field(None, pattern=r"^(government hospital|PHC|CHC|district hospital|other)$")
    district: Optional[str] = Field(None, min_length=2, max_length=120)
    locality: Optional[str] = Field(None, min_length=2, max_length=150)
    address: Optional[str] = Field(None, max_length=400)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    open_24x7: Optional[bool] = None
    services: Optional[List[str]] = Field(None, max_length=30)
    phone: Optional[str] = Field(None, max_length=30)
    sample_data: Optional[bool] = None
    verified: Optional[bool] = None

class ScheduleUpdate(BaseModel):
    medicine_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    timing: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=1, le=3650)
    reminder_time: Optional[str] = None
    status: Optional[str] = None
    is_taken_today: Optional[bool] = None

class ScheduleOut(BaseModel):
    id: int
    patient_id: int
    document_id: Optional[int] = None
    medicine_name: str
    dosage: str
    frequency: str
    timing: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    reminder_time: Optional[str] = None
    status: str
    is_taken_today: bool
    last_taken_at: Optional[datetime] = None
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

# ----------------- Healthcare Content Schemas -----------------
class ContentCreate(BaseModel):
    category: str = Field(..., min_length=2, max_length=50)
    title_en: str = Field(..., min_length=2, max_length=200)
    title_hi: str = Field(..., min_length=2, max_length=200)
    content_en: str = Field(..., min_length=1, max_length=20000)
    content_hi: str = Field(..., min_length=1, max_length=20000)
    emergency_warning_en: Optional[str] = Field(None, max_length=4000)
    emergency_warning_hi: Optional[str] = Field(None, max_length=4000)
    icon: Optional[str] = "heart-pulse"
    is_active: Optional[bool] = True

class ContentUpdate(BaseModel):
    category: Optional[str] = Field(None, min_length=2, max_length=50)
    title_en: Optional[str] = Field(None, min_length=2, max_length=200)
    title_hi: Optional[str] = Field(None, min_length=2, max_length=200)
    content_en: Optional[str] = Field(None, min_length=1, max_length=20000)
    content_hi: Optional[str] = Field(None, min_length=1, max_length=20000)
    emergency_warning_en: Optional[str] = Field(None, max_length=4000)
    emergency_warning_hi: Optional[str] = Field(None, max_length=4000)
    icon: Optional[str] = None
    is_active: Optional[bool] = None

class ContentOut(BaseModel):
    id: int
    category: str
    title_en: str
    title_hi: str
    content_en: str
    content_hi: str
    emergency_warning_en: Optional[str] = None
    emergency_warning_hi: Optional[str] = None
    icon: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class RecommendationRulesUpdate(BaseModel):
    rules: dict[str, bool]


class SharedHealthGuideCreate(BaseModel):
    content_id: int
    note: Optional[str] = Field(None, max_length=500)


class PatientAssignWorkerRequest(BaseModel):
    worker_id: Optional[int] = None


class ForgotPasswordRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    reason: Optional[str] = Field(None, max_length=500)


class AdminResetReviewRequest(BaseModel):
    admin_note: Optional[str] = Field(None, max_length=300)


class PasswordResetCompleteRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=100)
    reset_code: str = Field(..., min_length=6, max_length=100)
    new_password: str = Field(..., min_length=6, max_length=128)


class AvailabilitySlotCreate(BaseModel):
    slot_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    start_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    end_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    consultation_type: str = Field("any", pattern=r"^(any|in_person|audio|video)$")


class AppointmentCreate(BaseModel):
    appointment_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    appointment_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    consultation_type: str = Field("in_person", pattern=r"^(in_person|audio|video)$")
    reason: Optional[str] = Field(None, max_length=500)
    slot_id: Optional[int] = None


class AppointmentStatusUpdate(BaseModel):
    status: str = Field(..., pattern=r"^(approved|rejected|completed|cancelled)$")
    worker_remarks: Optional[str] = Field(None, max_length=500)


class AppointmentRescheduleRequest(BaseModel):
    appointment_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    appointment_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    consultation_type: Optional[str] = Field(None, pattern=r"^(in_person|audio|video)$")
    reason: Optional[str] = Field(None, max_length=500)


class ConsultationCreate(BaseModel):
    patient_id: int
    appointment_id: Optional[int] = None
    symptoms: Optional[str] = Field(None, max_length=2000)
    observations: Optional[str] = Field(None, max_length=2000)
    clinical_remarks: Optional[str] = Field(None, max_length=2000)
    follow_up_instructions: Optional[str] = Field(None, max_length=2000)
    next_follow_up_date: Optional[str] = Field(None, pattern=r"^(\d{4}-\d{2}-\d{2})?$")
    linked_document_ids: Optional[List[int]] = None
    status: str = Field("open", pattern=r"^(open|follow_up_needed|completed)$")


class EmergencyCaseCreate(BaseModel):
    urgency_level: str = Field("high", pattern=r"^(critical|high|moderate)$")
    symptoms_summary: str = Field(..., min_length=2, max_length=1000)
    contact_phone: Optional[str] = Field(None, max_length=30)
    location_text: Optional[str] = Field(None, max_length=255)


class EmergencyCaseUpdate(BaseModel):
    urgency_level: Optional[str] = Field(None, pattern=r"^(critical|high|moderate)$")
    status: Optional[str] = Field(None, pattern=r"^(open|in_progress|escalated|resolved)$")
    worker_remarks: Optional[str] = Field(None, max_length=1000)
    admin_notes: Optional[str] = Field(None, max_length=1000)
    assigned_worker_id: Optional[int] = None


class WebRTCSignalCreate(BaseModel):
    signal_type: str = Field(..., pattern=r"^(offer|answer|candidate|leave|ping)$")
    payload: dict[str, Any] = Field(default_factory=dict)

# ----------------- Admin Analytics & Activity Log Schemas -----------------
class AdminStatsOut(BaseModel):
    total_patients: int
    total_workers: int
    total_documents: int
    total_ocr_processed: int
    total_ai_simplified: int
    total_active_reminders: int

class ActivityLogOut(BaseModel):
    id: int
    user_id: Optional[int] = None
    username: Optional[str] = None
    action: str
    description: str
    ip_address: Optional[str] = None
    timestamp: datetime

    class Config:
        from_attributes = True
