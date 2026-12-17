from datetime import datetime
import hashlib
import hmac
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Patient, HealthcareWorker, Admin, ActivityLog, PasswordResetRequest
from app.schemas import (
    UserRegister, UserLogin, TokenResponse, UserOut,
    ProfileUpdate, PasswordChange, LanguagePreferenceUpdate,
    ForgotPasswordRequest, PasswordResetCompleteRequest
)
from app.auth import (
    hash_password, verify_password, create_access_token,
    get_current_user, log_activity
)
from app.config import ROLE_PATIENT, ROLE_WORKER, ROLE_ADMIN, VALID_ROLES

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

def create_user_account(
    user_data: UserRegister,
    role: str,
    request: Request,
    db: Session,
    actor_user_id: int | None = None,
) -> dict:
    existing = db.query(User).filter(User.username == user_data.username.strip().lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username or mobile number is already registered."
        )

    user = User(
        username=user_data.username.strip().lower(),
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        full_name=user_data.full_name.strip(),
        role=role,
        preferred_language=user_data.preferred_language or "en",
        is_active=True
    )
    db.add(user)
    db.flush()

    profile_id = None
    if role == ROLE_PATIENT:
        code_count = db.query(Patient).count() + 1
        patient = Patient(
            user_id=user.id,
            patient_code=f"PAT-{code_count:04d}",
            age=user_data.age,
            gender=user_data.gender,
            village=user_data.village,
            phone=user_data.phone or user_data.username,
            preferred_language=user_data.preferred_language or "en",
            emergency_contact=user_data.emergency_contact
        )
        db.add(patient)
        db.flush()
        profile_id = patient.id
    elif role == ROLE_WORKER:
        worker_count = db.query(HealthcareWorker).count() + 1
        worker = HealthcareWorker(
            user_id=user.id,
            worker_code=f"HW-{worker_count:04d}",
            qualification=user_data.qualification or "Community Health Worker",
            phc_center=user_data.phc_center or "Primary Health Centre",
            assigned_village=user_data.assigned_village or "Rural Block 1",
            phone=user_data.phone or user_data.username
        )
        db.add(worker)
        db.flush()
        profile_id = worker.id
    elif role == ROLE_ADMIN:
        admin_count = db.query(Admin).count() + 1
        admin = Admin(
            user_id=user.id,
            admin_code=f"ADM-{admin_count:03d}",
            department="Rural Healthcare Administration",
            phone=user_data.phone or user_data.username
        )
        db.add(admin)
        db.flush()
        profile_id = admin.id

    db.commit()
    db.refresh(user)

    client_ip = request.client.host if request.client else None
    log_activity(db, actor_user_id or user.id, "REGISTER", f"New {role} registered: {user.username}", client_ip)

    token = create_access_token({"user_id": user.id, "role": user.role, "username": user.username})

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
        "full_name": user.full_name,
        "user_id": user.id,
        "profile_id": profile_id,
        "preferred_language": user_data.preferred_language or "en"
    }


@router.post("/register", response_model=TokenResponse)
def register(user_data: UserRegister, request: Request, db: Session = Depends(get_db)):
    """Public registration endpoint strictly restricted to patient accounts."""
    requested_role = (user_data.role or ROLE_PATIENT).strip().lower()
    if requested_role not in VALID_ROLES:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Choose a valid role.")
    if requested_role != ROLE_PATIENT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is only available for patients. Contact an administrator to create healthcare worker or administrator accounts."
        )
    return create_user_account(user_data, ROLE_PATIENT, request, db)

@router.post("/login", response_model=TokenResponse)
def login(credentials: UserLogin, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == credentials.username.strip().lower()).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password. Please verify your credentials."
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Please contact the administrator."
        )

    profile_id = None
    pref_lang = user.preferred_language or "en"
    if user.role == ROLE_PATIENT and user.patient_profile:
        profile_id = user.patient_profile.id
        pref_lang = user.patient_profile.preferred_language or "en"
    elif user.role == ROLE_WORKER and user.worker_profile:
        profile_id = user.worker_profile.id
    elif user.role == ROLE_ADMIN and user.admin_profile:
        profile_id = user.admin_profile.id

    token = create_access_token({"user_id": user.id, "role": user.role, "username": user.username})

    client_ip = request.client.host if request.client else None
    log_activity(db, user.id, "LOGIN", f"{user.role.capitalize()} logged in: {user.username}", client_ip)

    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "username": user.username,
        "full_name": user.full_name,
        "user_id": user.id,
        "profile_id": profile_id,
        "preferred_language": pref_lang
    }

@router.get("/me")
def get_current_user_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    profile_data = {
        "user_id": current_user.id,
        "username": current_user.username,
        "full_name": current_user.full_name,
        "email": current_user.email,
        "role": current_user.role,
        "is_active": current_user.is_active,
        "preferred_language": current_user.preferred_language or "en"
    }

    if current_user.role == ROLE_PATIENT and current_user.patient_profile:
        p = current_user.patient_profile
        profile_data.update({
            "patient_id": p.id,
            "patient_code": p.patient_code,
            "age": p.age,
            "gender": p.gender,
            "village": p.village,
            "phone": p.phone,
            "preferred_language": p.preferred_language,
            "emergency_contact": p.emergency_contact
        })
    elif current_user.role == ROLE_WORKER and current_user.worker_profile:
        w = current_user.worker_profile
        profile_data.update({
            "worker_id": w.id,
            "worker_code": w.worker_code,
            "qualification": w.qualification,
            "phc_center": w.phc_center,
            "assigned_village": w.assigned_village,
            "phone": w.phone
        })
    elif current_user.role == ROLE_ADMIN and current_user.admin_profile:
        a = current_user.admin_profile
        profile_data.update({
            "admin_id": a.id,
            "admin_code": a.admin_code,
            "department": a.department,
            "phone": a.phone
        })

    return profile_data

@router.put("/profile")
def update_user_profile(
    data: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if data.full_name is not None and data.full_name.strip():
        current_user.full_name = data.full_name.strip()
    if data.email is not None:
        current_user.email = data.email.strip() if data.email else None
    if data.preferred_language is not None:
        lang = data.preferred_language.strip().lower()
        if lang not in {"en", "hi", "te", "ta"}:
            raise HTTPException(status_code=422, detail="Choose English, Hindi, Telugu, or Tamil.")
        current_user.preferred_language = lang
        if current_user.patient_profile:
            current_user.patient_profile.preferred_language = lang

    if current_user.role == ROLE_PATIENT and current_user.patient_profile:
        p = current_user.patient_profile
        if data.age is not None:
            p.age = data.age
        if data.gender is not None:
            p.gender = data.gender
        if data.village is not None:
            p.village = data.village.strip()
        if data.phone is not None:
            p.phone = data.phone.strip()
        if data.emergency_contact is not None:
            p.emergency_contact = data.emergency_contact.strip()
    elif current_user.role == ROLE_WORKER and current_user.worker_profile:
        w = current_user.worker_profile
        if data.qualification is not None:
            w.qualification = data.qualification.strip()
        if data.phc_center is not None:
            w.phc_center = data.phc_center.strip()
        if data.assigned_village is not None:
            w.assigned_village = data.assigned_village.strip()
        if data.phone is not None:
            w.phone = data.phone.strip()
    elif current_user.role == ROLE_ADMIN and current_user.admin_profile:
        a = current_user.admin_profile
        if data.department is not None:
            a.department = data.department.strip()
        if data.phone is not None:
            a.phone = data.phone.strip()

    db.commit()
    db.refresh(current_user)
    log_activity(db, current_user.id, "PROFILE_UPDATE", f"{current_user.role.capitalize()} {current_user.username} updated profile")
    return {"message": "Profile updated successfully.", "user_id": current_user.id}

@router.put("/change-password")
def change_user_password(
    data: PasswordChange,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if not verify_password(data.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect."
        )

    current_user.hashed_password = hash_password(data.new_password)
    db.commit()
    log_activity(db, current_user.id, "PASSWORD_CHANGE", f"User {current_user.username} changed password")
    return {"message": "Password changed successfully."}

@router.put("/language")
def update_user_language(
    data: LanguagePreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    lang = data.preferred_language.strip().lower()
    if lang not in {"hi", "en", "te", "ta"}:
        raise HTTPException(status_code=422, detail="Choose English, Hindi, Telugu, or Tamil.")

    current_user.preferred_language = lang

    if current_user.role == ROLE_PATIENT and current_user.patient_profile:
        current_user.patient_profile.preferred_language = lang

    db.commit()
    log_activity(db, current_user.id, "LANGUAGE_CHANGE", f"User {current_user.username} changed language to {lang}")
    return {"message": "Language preference updated successfully.", "preferred_language": lang}


@router.post("/forgot-password")
def request_password_reset(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Accept a public password reset request; never confirms/leaks account existence or existing passwords."""
    clean_username = payload.username.strip().lower()
    user = db.query(User).filter(User.username == clean_username).first()
    generic_msg = "If an active account matches that username, a password reset request has been submitted for administrator review."
    if user and user.is_active:
        existing_pending = (
            db.query(PasswordResetRequest)
            .filter(PasswordResetRequest.user_id == user.id, PasswordResetRequest.status == "pending")
            .first()
        )
        if not existing_pending:
            req_row = PasswordResetRequest(
                user_id=user.id,
                username_snapshot=user.username,
                reason=(payload.reason or "").strip() or None,
                status="pending",
            )
            db.add(req_row)
            db.commit()
            client_ip = request.client.host if request.client else None
            log_activity(db, user.id, "PASSWORD_RESET_REQUESTED", f"Password reset requested for {user.username}", client_ip)
    return {"message": generic_msg, "status": "pending_admin_review"}


@router.post("/reset-password")
def complete_password_reset(
    payload: PasswordResetCompleteRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Verify an admin-approved one-time reset code and store only a new PBKDF2 password hash."""
    clean_username = payload.username.strip().lower()
    clean_code = payload.reset_code.strip().upper()
    code_hash = hashlib.sha256(clean_code.encode("utf-8")).hexdigest()

    user = db.query(User).filter(User.username == clean_username, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid username, reset code, or the request has not been approved by an administrator.",
        )

    approved_reqs = (
        db.query(PasswordResetRequest)
        .filter(
            PasswordResetRequest.user_id == user.id,
            PasswordResetRequest.status == "approved",
            PasswordResetRequest.reset_token_hash.isnot(None),
        )
        .order_by(PasswordResetRequest.reviewed_at.desc(), PasswordResetRequest.id.desc())
        .all()
    )

    now = datetime.utcnow()
    matched = None
    for candidate in approved_reqs:
        if candidate.expires_at and candidate.expires_at < now:
            continue
        if candidate.reset_token_hash and hmac.compare_digest(code_hash, candidate.reset_token_hash):
            matched = candidate
            break

    if not matched:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset code, or the request has not been approved yet.",
        )

    user.hashed_password = hash_password(payload.new_password)
    matched.status = "completed"
    matched.reset_token_hash = None
    matched.completed_at = now
    db.commit()

    client_ip = request.client.host if request.client else None
    log_activity(db, user.id, "PASSWORD_RESET_COMPLETED", f"Completed password reset for {user.username}", client_ip)
    return {"message": "Password updated successfully. You can now sign in with your new password."}
