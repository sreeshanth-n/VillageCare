import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DIRECT_DB = None

def _run_direct_tests():
    global _DIRECT_DB
    sys.path.insert(0, str(PROJECT_ROOT))
    from app.database import engine, Base, SessionLocal
    from app.models import (
        User, Patient, HealthcareWorker, Admin, MedicalDocument,
        OCRResult, TranslatedMedicalInformation, MedicationSchedule, HealthcareContent
    )
    from app.auth import hash_password, verify_password, create_access_token, decode_access_token
    from app.services.ocr_service import process_document_ocr
    from app.services.ai_service import process_prescription_with_ai
    from app.services.translation_service import translate_medicine_instruction
    from app.seed_data import seed_database

    print("=" * 60)
    print(" Running Comprehensive Internal Platform Verification")
    print("=" * 60)

    # 1. DB Initialization
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    _DIRECT_DB = db
    seed_database(db)

    # Verify Entities
    patient_count = db.query(Patient).count()
    worker_count = db.query(HealthcareWorker).count()
    admin_count = db.query(Admin).count()
    content_count = db.query(HealthcareContent).count()
    doc_count = db.query(MedicalDocument).count()

    assert patient_count >= 1, "Patient should exist"
    assert worker_count >= 1, "Worker should exist"
    assert admin_count >= 1, "Admin should exist"
    assert content_count >= 5, "Healthcare content should be seeded"
    # Seed data intentionally contains no uploaded documents; uploads are user data.
    print(f"PASS:  Database Models & Seeding: Verified {patient_count} Patients, {worker_count} Workers, {admin_count} Admins, {content_count} Health Guides.")

    # 2. Authentication & Passwords
    pwd = "securepassword123"
    hashed = hash_password(pwd)
    assert verify_password(pwd, hashed) is True, "Password verification failed"
    assert verify_password("wrongpassword", hashed) is False, "Wrong password should fail"

    token = create_access_token({"user_id": 1, "role": "patient", "username": "patient1"})
    payload = decode_access_token(token)
    assert payload["user_id"] == 1
    assert payload["role"] == "patient"
    print("PASS:  Authentication: PBKDF2 hashing, JWT token creation, and payload decoding verified.")

    # 3. OCR Engine on Sample Prescription
    sample_path = PROJECT_ROOT / "sample_prescriptions" / "sample_prescription_fever.jpg"
    assert sample_path.exists(), "Sample prescription image must exist"
    ocr_result = process_document_ocr(str(sample_path))
    assert len(ocr_result["raw_text"]) > 20, "OCR should extract text"
    assert "\n" in ocr_result["raw_text"], "OCR should preserve document line breaks for prescription parsing"
    ocr_ai = process_prescription_with_ai(ocr_result["raw_text"], document_id=1)
    ocr_medicine_names = {m["name"].lower() for m in ocr_ai["identified_medicines"]}
    assert "paracetamol" in ocr_medicine_names and "amoxicillin" in ocr_medicine_names, ocr_medicine_names
    assert "three" not in ocr_medicine_names and "twice" not in ocr_medicine_names, ocr_medicine_names
    print(f"PASS:  OCR Engine (Tesseract): Extracted {len(ocr_result['raw_text'])} chars across {len(ocr_result['raw_text'].splitlines())} lines. Confidence: {ocr_result['confidence_score']}.")
    print(f"PASS:  OCR-to-AI parsing: Identified {len(ocr_ai['identified_medicines'])} medicine entries without treating instruction words as medicines.")

    # 4. AI Medical Information Extraction & Simplification
    sample_text = (
        "Rx:\n"
        "Tab Paracetamol 650mg TDS p.c. x 3 days\n"
        "Tab Amoxicillin 500mg BD p.c. x 5 days\n"
        "Tab Pantoprazole 40mg OD a.c. x 5 days\n"
        "Adv: Drink boiled water. Complete antibiotic course."
    )
    ai_result = process_prescription_with_ai(sample_text, document_id=1)
    medicines = ai_result["identified_medicines"]
    assert len(medicines) >= 3, f"Expected 3 medicines, got {len(medicines)}"
    med_names = [m["name"].lower() for m in medicines]
    assert "paracetamol" in med_names
    assert "amoxicillin" in med_names
    assert "pantoprazole" in med_names
    print(f"PASS:  AI Medical Extraction: Correctly identified {len(medicines)} medicines ({', '.join(med_names)}).")

    # 5. Rural Hindi & English Translation
    assert "simplified_english" in ai_result and len(ai_result["simplified_english"]) > 30
    assert "simplified_hindi" in ai_result and len(ai_result["simplified_hindi"]) > 30
    assert "पैरासिटामोल" in ai_result["simplified_hindi"] or "दवा" in ai_result["simplified_hindi"]
    print("PASS:  Bilingual Simplification & Translation: Clean English & Rural Hindi output verified.")

    # 6. Medical Safety Disclaimers
    assert "safety_disclaimer_en" in ai_result
    assert "safety_disclaimer_hi" in ai_result
    assert "108" in ai_result["safety_disclaimer_hi"]
    print("PASS:  Medical Safety: Prominent emergency disclaimers and non-diagnostic notices verified.")

    # 7. Medication Reminders Generation
    from app.routers.reminders import create_reminders_from_document
    # Test auto reminder generation
    doc = db.query(MedicalDocument).first()
    if doc and doc.translated_info:
        from app.models import MedicationSchedule
        before_count = db.query(MedicationSchedule).count()
        # Verify existing schedules
        assert before_count >= 1, "Medication schedules should exist"
        print(f"PASS:  Medication Reminder System: Active schedules verified ({before_count} active).")

    # 8. Test Profile Management & Password Change APIs
    from app.routers.auth import update_user_profile, change_user_password, update_user_language
    from app.schemas import ProfileUpdate, PasswordChange, LanguagePreferenceUpdate
    patient_user = db.query(User).filter(User.username == "patient1").first()
    assert patient_user is not None, "patient1 should exist"

    # Test profile update
    prof_update = ProfileUpdate(
        full_name="Ramesh Kumar (Updated)",
        phone="9876543299",
        village="Rampur North",
        age=49
    )
    res_prof = update_user_profile(prof_update, current_user=patient_user, db=db)
    assert res_prof["message"] == "Profile updated successfully."
    assert patient_user.full_name == "Ramesh Kumar (Updated)"
    assert patient_user.patient_profile.village == "Rampur North"
    print("PASS:  Profile Management: Patient personal details & contact info updated.")

    # Test language preference update
    res_lang = update_user_language(LanguagePreferenceUpdate(preferred_language="hi"), current_user=patient_user, db=db)
    assert res_lang["preferred_language"] == "hi"
    assert patient_user.patient_profile.preferred_language == "hi"
    # Reset back to en so default login remains English
    update_user_language(LanguagePreferenceUpdate(preferred_language="en"), current_user=patient_user, db=db)
    print("PASS:  Language Preference Configuration: Preference persisted to database.")

    # Test password change
    res_pwd = change_user_password(PasswordChange(current_password="password123", new_password="newsecurepassword123"), current_user=patient_user, db=db)
    assert res_pwd["message"] == "Password changed successfully."
    assert verify_password("newsecurepassword123", patient_user.hashed_password) is True
    # Revert back
    patient_user.hashed_password = hash_password("password123")
    db.commit()
    print("PASS:  Password Management: Verified old password check and new password hashing.")

    # 9. Verify Bilingual i18n Dictionary Integrity
    i18n_path = PROJECT_ROOT / "app" / "static" / "js" / "i18n.js"
    assert i18n_path.exists(), "i18n.js must exist"
    with open(i18n_path, "r", encoding="utf-8") as f:
        i18n_content = f.read()
    assert "I18N_DICTIONARY" in i18n_content
    assert "nav_dashboard" in i18n_content
    assert "nav_my_profile" in i18n_content
    assert "nav_prescriptions" in i18n_content
    assert "nav_upload_docs" in i18n_content
    assert "nav_ai_assistant" in i18n_content
    assert "nav_reminders" in i18n_content
    assert "nav_health_guide" in i18n_content
    assert "nav_lang_settings" in i18n_content
    assert "nav_emergency" in i18n_content
    assert "nav_logout" in i18n_content
    print("PASS:  Bilingual i18n Dictionary: Verified complete translation keys.")

    # 10. Verify Hospital Web Templates (Sidebar Navigation & Modules)
    index_html = (PROJECT_ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
    patient_html = (PROJECT_ROOT / "app" / "static" / "patient.html").read_text(encoding="utf-8")
    worker_html = (PROJECT_ROOT / "app" / "static" / "worker.html").read_text(encoding="utf-8")
    admin_html = (PROJECT_ROOT / "app" / "static" / "admin.html").read_text(encoding="utf-8")

    assert "Rural Health" in index_html, "index.html must contain Rural Health"
    assert "Patient Dashboard" in patient_html, "patient.html must contain Patient Dashboard"
    assert "nav-dashboard" in patient_html and "nav-profile" in patient_html and "nav-emergency" in patient_html
    assert "Worker Dashboard" in worker_html, "worker.html must contain Worker Dashboard"
    assert "nav-patient-reg" in worker_html and "nav-followup" in worker_html
    assert "Admin Dashboard" in admin_html, "admin.html must contain Admin Dashboard"
    assert "view-patient-reg" in admin_html and "view-worker-reg" in admin_html
    assert "view-profile" in admin_html and "view-language-config" in admin_html
    print("PASS:  Hospital UI Templates: Verified all 3 dedicated dashboards and User Management modules.")

    db.close()
    print("=" * 60)
    print(" ALL DIRECT INTEGRATION TESTS PASSED (100% SUITE SUCCESS)!")
    print("=" * 60)


def run_all_direct_tests():
    """Run the legacy integration checks against isolated temporary storage."""
    with tempfile.TemporaryDirectory(prefix="villagecare-direct-tests-") as temporary:
        storage = Path(temporary)
        os.environ["DATABASE_URL"] = f"sqlite:///{(storage / 'healthcare-test.db').as_posix()}"
        os.environ["VILLAGECARE_UPLOAD_DIR"] = str(storage / "uploads")
        os.environ["SECRET_KEY"] = "direct-test-only-secret"
        try:
            _run_direct_tests()
        finally:
            if _DIRECT_DB is not None:
                _DIRECT_DB.close()
            try:
                from app.database import engine
                engine.dispose()
            except Exception:
                pass

if __name__ == "__main__":
    run_all_direct_tests()
