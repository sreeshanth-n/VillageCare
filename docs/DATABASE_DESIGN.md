# VillageCare — Database Design Documentation

## 1. Engine Support & Compatibility (`app/database.py`)

- **Default Development / Portable Engine**: SQLite (`sqlite:///.../healthcare.db`, `check_same_thread=False`).
- **Production RDBMS Support**: PostgreSQL (`DATABASE_URL=postgresql://...`), configured with `pool_pre_ping=True`.
- **Schema Parity**: Both SQLAlchemy ORM (`app/models.py`) and PostgreSQL initialization DDL (`scripts/init_postgres.sql`) define the exact same **17 tables**, enforced automatically by `tests/test_modules_1_2_acceptance.py::test_postgresql_script_matches_models_without_drop_statements`.
- **Non-Destructive Additive Migrations**: `add_safe_columns()` inspects existing tables at startup and applies dialect-specific `ALTER TABLE ... ADD COLUMN` updates (`DEFAULT false/true` on PostgreSQL, `DEFAULT 0/1` on SQLite) without ever dropping tables or overwriting patient data.

## 2. Entity-Relationship Overview

```
users (1) ──< (1) patients (M) >── (1) healthcare_workers (1) ──> (1) users
  │                  │                          │
  │                  ├──< medical_documents     └──< shared_health_guides >── healthcare_content
  │                  │        ├── (1) ocr_results
  │                  │        └── (1) translated_medical_information
  │                  │
  │                  ├──< medication_schedules ──< dose_events ── (1) dose_logs
  │                  │                                         └── (1) caregiver_alerts
  │                  └──< shared_health_guides
  ├──< admins
  ├──< voice_interactions
  └──< activity_logs

Standalone / Config Tables:
  healthcare_content | recommendation_rules | facilities
```

## 3. Table Catalog (17 Tables)

### 3.1 Core Identity & Roles
1. **`users`**: `id` (PK), `username` (UNIQUE), `email`, `hashed_password` (PBKDF2-HMAC-SHA256 `salt:hash`), `full_name`, `role` (`patient` | `healthcare_worker` | `admin`), `preferred_language` (`en`, `hi`, `te`, `ta`, etc.), `is_active`, `created_at`, `updated_at`.
2. **`patients`**: `id` (PK), `user_id` (UNIQUE FK -> `users.id` CASCADE), `patient_code` (UNIQUE, e.g., `PAT-0001`), `age`, `gender`, `village`, `phone`, `preferred_language`, `emergency_contact`, `caregiver_name`, `caregiver_phone`, `caregiver_consent` (`BOOLEAN NOT NULL DEFAULT false`), `assigned_worker_id` (FK -> `healthcare_workers.id`), `care_notes`.
3. **`healthcare_workers`**: `id` (PK), `user_id` (UNIQUE FK -> `users.id` CASCADE), `worker_code` (UNIQUE), `qualification`, `phc_center`, `assigned_village`, `phone`.
4. **`admins`**: `id` (PK), `user_id` (UNIQUE FK -> `users.id` CASCADE), `admin_code` (UNIQUE), `department`, `phone`.

### 3.2 Medical Documents, OCR & AI
5. **`medical_documents`**: `id` (PK), `patient_id` (FK -> `patients.id` CASCADE), `uploaded_by_user_id` (FK -> `users.id`), `title`, `document_type` (`prescription`, `discharge_summary`, `medical_report`, `lab_report`, `healthcare_instructions`, `other`), `file_path`, `file_name`, `file_size`, `mime_type`, `status`, `notes`, `created_at`.
6. **`ocr_results`**: `id` (PK), `document_id` (UNIQUE FK -> `medical_documents.id` CASCADE), `raw_text`, `corrected_text`, `confidence_score`, `is_verified`, `language_detected`, `ocr_engine`, `created_at`, `updated_at`.
7. **`translated_medical_information`**: `id` (PK), `document_id` (UNIQUE FK -> `medical_documents.id` CASCADE), `extracted_medicines_json`, `doctor_notes`, `warnings`, `simplified_english`, `simplified_hindi`, `created_at`.

### 3.3 Medication Reminders & Caregiver Alerts
8. **`medication_schedules`**: `id` (PK), `patient_id` (FK -> `patients.id` CASCADE), `document_id` (nullable FK -> `medical_documents.id` SET NULL), `medicine_name`, `dosage`, `frequency`, `timing`, `start_date`, `end_date`, `reminder_time`, `status` (`active`, `paused`, `stopped`, `discontinued`, `completed`), `is_taken_today`, `last_taken_at`, `notes`, `duration_days`, `created_at`.
9. **`dose_events`**: `id` (PK), `schedule_id` (FK -> `medication_schedules.id` CASCADE), `patient_id` (FK -> `patients.id` CASCADE), `due_at_utc`, `status` (`due`, `taken`, `skip`, `missed`), `snoozed_until_utc`, `created_at`. Unique index `(schedule_id, due_at_utc)` prevents duplicate dose generation per tick.
10. **`dose_logs`**: `id` (PK), `event_id` (UNIQUE FK -> `dose_events.id` CASCADE), `patient_id` (FK -> `patients.id` CASCADE), `action`, `action_at_utc`, `note`.
11. **`caregiver_alerts`**: `id` (PK), `patient_id` (FK -> `patients.id` CASCADE), `event_id` (UNIQUE FK -> `dose_events.id` CASCADE), `message`, `created_at`, `acknowledged_at`.

### 3.4 Education, Facilities, Voice & Audit
12. **`healthcare_content`**: `id` (PK), `category`, `title_en`, `title_hi`, `content_en`, `content_hi`, `emergency_warning_en`, `emergency_warning_hi`, `icon`, `is_active`, `seed_key` (UNIQUE), `created_at`.
13. **`shared_health_guides`**: `id` (PK), `patient_id` (FK -> `patients.id` CASCADE), `worker_id` (FK -> `healthcare_workers.id` CASCADE), `content_id` (FK -> `healthcare_content.id` CASCADE), `note`, `is_read`, `created_at`.
14. **`recommendation_rules`**: `id` (PK), `rule_key` (UNIQUE), `enabled` (`BOOLEAN`).
15. **`facilities`**: `id` (PK), `name`, `facility_type`, `district`, `locality`, `address`, `latitude`, `longitude`, `open_24x7`, `services`, `phone`, `sample_data`, `verified`, `created_at`. Unique index `(name, district)`.
16. **`voice_interactions`**: `id` (PK), `user_id` (FK -> `users.id` CASCADE), `language`, `transcript`, `intent`, `answer_text`, `is_emergency`, `created_at`.
17. **`activity_logs`**: `id` (PK), `user_id` (nullable FK -> `users.id` SET NULL), `action`, `description`, `ip_address`, `timestamp`.

## 4. Integrity & Privacy Safeguards

- Live SQLite integrity check on `healthcare.db`: `PRAGMA integrity_check` = `ok`, `PRAGMA foreign_key_check` = `0` violations across `32` user accounts.
- All user passwords use per-user 16-byte random salt + 100,000-iteration PBKDF2-HMAC-SHA256.
- Unconsented patients (`caregiver_consent = False`) still generate local in-app `CaregiverAlert` records for audit/follow-up, but external webhook/SMS adapters are strictly gated behind explicit `caregiver_consent`.
