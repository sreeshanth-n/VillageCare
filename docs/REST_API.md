# VillageCare — REST API Documentation

**Base URL**: `http://127.0.0.1:8000` (interactive OpenAPI Swagger UI at `/docs`, ReDoc at `/redoc`, raw schema at `/openapi.json`)  
**Total Endpoints**: 84 HTTP routes  
**Authentication**: `Authorization: Bearer <JWT>` (`HS256`, 24-hour expiry via `/api/auth/login` or `/api/auth/register`)

---

## 1. Web UI, PWA & Health Routes

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/` | Public | Unified login & landing portal (`index.html`) |
| `GET` | `/register` | Public | Standalone patient registration page (`register.html`) |
| `GET` | `/patient` | Public shell* | Patient portal UI (`patient.html`; API calls enforce Patient JWT) |
| `GET` | `/worker` | Public shell* | Healthcare Worker portal UI (`worker.html`; API calls enforce Worker JWT) |
| `GET` | `/admin` | Public shell* | Admin portal UI (`admin.html`; API calls enforce Admin JWT) |
| `GET` | `/manifest.webmanifest` | Public | PWA manifest (`application/manifest+json`) |
| `GET` | `/sw.js` | Public | Conservative Service Worker (`villagecare-v3`) |
| `GET` | `/health` | Public | Database connectivity, Tesseract availability/languages, & OpenAI config status |

---

## 2. Authentication (`/api/auth`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/api/auth/login` | Public | Authenticate `username` + `password`; returns JWT & user `role` for redirect |
| `POST` | `/api/auth/register` | Public | Register a new Patient account (public Admin registration blocked) |
| `GET` | `/api/auth/me` | Authenticated | Return current user metadata |
| `PUT` | `/api/auth/profile` | Authenticated | Update user/worker profile details |
| `PUT` | `/api/auth/language` | Authenticated | Persist `preferred_language` (`en`, `hi`, `te`, `ta`, etc.) |
| `PUT` | `/api/auth/change-password` | Authenticated | Verify current password and hash/save new password |

---

## 3. Patient Portal (`/api/patient`)

| Method | Path | Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/patient/dashboard` | Patient | Summary counts, today's reminders, and recent documents for current patient |
| `GET` | `/api/patient/profile` | Patient | Full patient profile including `caregiver_name`, `caregiver_phone`, `caregiver_consent` |
| `PUT` | `/api/patient/profile` | Patient | Update demographics, village, emergency contact, and caregiver consent opt-in |

---

## 4. Healthcare Worker Portal (`/api/worker`)

| Method | Path | Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/worker/dashboard` | Worker | Assigned patient stats and recent uploads for current worker |
| `GET` | `/api/worker/patients` | Worker | Search/list patients assigned to current worker |
| `POST` | `/api/worker/patients` | Worker | Register a new patient assigned automatically to the current worker |
| `GET` | `/api/worker/patient/{patient_id}` | Worker | Inspect demographics, documents, and medication schedules for an assigned patient |
| `POST` | `/api/worker/patient/{patient_id}/notes` | Worker | Record home visit / clinical instruction notes on patient/document |
| `POST` | `/api/worker/patients/{patient_id}/share-guide` | Worker | Share an active `HealthcareContent` guide + optional note with an assigned patient |
| `GET` | `/api/worker/shared-guides` | Worker | List guides shared by current worker (filterable by `patient_id`) |

---

## 5. Admin Portal (`/api/admin`)

*Note: Administrators receive aggregate counts and system status only; direct access to patient medical documents returns `403`.*

| Method | Path | Role | Description |
| --- | --- | --- | --- |
| `GET` | `/api/admin/stats` | Admin | Aggregate platform counts (patients, workers, documents, OCR extractions, AI results, active reminders) |
| `GET` | `/api/admin/adherence-summary` | Admin | Aggregate weekly missed-dose / adherence counts (no PII clinical records) |
| `GET` | `/api/admin/patients` | Admin | Directory & assignment overview of patient accounts |
| `GET` | `/api/admin/workers` | Admin | Directory of healthcare worker accounts |
| `POST` | `/api/admin/users` | Admin | Provision Patient or Healthcare Worker user accounts |
| `PUT` | `/api/admin/users/{user_id}/toggle-status` | Admin | Activate or deactivate non-self user accounts |
| `GET` | `/api/admin/logs` | Admin | Recent `ActivityLog` audit records |
| `GET` | `/api/admin/vision-status` | Admin | Non-secret status of optional cloud/Ollama handwriting reader |

---

## 6. Medical Documents, OCR & AI Simplification

### Documents (`/api/documents`)
- `POST /api/documents/upload` *(Patient / Assigned Worker)* — Upload `.jpg`, `.jpeg`, `.png`, `.webp`, or `.pdf` (<= 10 MB) as `prescription`, `discharge_summary`, `medical_report`, `lab_report`, `healthcare_instructions`, or `other`. Validates consent if `handwriting_mode=true`.
- `GET /api/documents` *(Authenticated, scoped by role)* — List accessible documents (`403` for Admin).
- `GET /api/documents/{document_id}` *(Patient owner / Assigned Worker)* — Metadata, OCR draft, and AI extracted entities (`doctor_info`, `symptoms`, `lab_findings`, `medicines`).
- `GET /api/documents/{document_id}/file` *(Patient owner / Assigned Worker)* — Serve stored original scan/PDF cleanly (`FileResponse`).
- `DELETE /api/documents/{document_id}` *(Owner / Assigned Worker)* — Delete document record and uploaded file.

### OCR (`/api/ocr`)
- `POST /api/ocr/process/{document_id}` — Run/re-run OpenCV + Tesseract/PyMuPDF extraction (or consent-gated Vision fallback).
- `GET /api/ocr/result/{document_id}` — Retrieve `raw_text`, `corrected_text`, `confidence_score`, `is_verified`, uncertain token highlights, and `is_unclear` warning when confidence `< 0.70`.
- `PUT /api/ocr/correct/{document_id}` — Save human-reviewed/corrected text (`is_verified=True`).

### AI & Translation Engine (`/api/ai`)
- `POST /api/ai/process/{document_id}` — Extract structured entities & simplified explanations (`en`, `hi` + phrase packs) after OCR review. Returns `document_type`, `doctor_info`, `symptoms`, `lab_findings`, `identified_medicines`, `has_uncertain_ocr`.
- `GET /api/ai/result/{document_id}` — Fetch saved simplified clinical explanation and structured metadata.
- `POST /api/ai/translate/{document_id}` — Translate a reviewed document into a target Indian language while running `translation_fact_mismatches` safety checks.
- `POST /api/ai/quick-simplify` — Worker/patient practice simplification endpoint for non-saved text.
- `POST /api/ai/chat` & `POST /api/ai/guidance` — Reviewed prescription Q&A and structured safety guidance.
- `GET /api/ai/languages` — List supported language packs and availability flags.

---

## 7. Medication Reminders & Caregiver Alerts (`/api/reminders`)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/reminders` | Scoped Patient / Worker / Admin | List active & past (`discontinued`/`stopped`/`completed`) schedules |
| `POST` | `/api/reminders` | Patient / Assigned Worker | Create a medication schedule |
| `PUT` | `/api/reminders/{reminder_id}` | Owner / Assigned Worker | Edit medicine time, dosage, frequency, or status |
| `DELETE` | `/api/reminders/{reminder_id}` | Owner / Assigned Worker | Delete a schedule |
| `PUT` | `/api/reminders/{reminder_id}/toggle-taken` | Owner / Assigned Worker | Toggle taken-today state cleanly |
| `GET` | `/api/reminders/from-document/{document_id}` | Owner / Assigned Worker | Preview candidate schedules from a reviewed prescription |
| `POST` | `/api/reminders/from-document/{document_id}` | Owner / Assigned Worker | Create confirmed reminders from reviewed prescription choices |
| `GET` | `/api/reminders/due` | Scoped Authenticated | Open `due` / `missed` dose events |
| `POST` | `/api/reminders/events/{event_id}/{action}` | Owner / Assigned Worker | Log `taken`, `skip`, `snooze10`, or `snooze30` |
| `GET` | `/api/reminders/adherence/weekly` | Scoped Authenticated | Weekly adherence percentage & counts |
| `GET` | `/api/reminders/follow-up` | Worker / Admin | Patients with recent missed doses needing community follow-up |
| `GET` | `/api/reminders/caregiver-alerts` | Scoped / Caregiver phone | List missed-dose caregiver alerts |
| `POST` | `/api/reminders/caregiver-alerts/{alert_id}/acknowledge` | Scoped / Caregiver phone | Mark a caregiver alert as acknowledged (`acknowledged_at`) |
| `GET` | `/api/reminders/notification-capabilities` | Authenticated | Factually reports in-app, browser-open, webhook/SMS, and closed-app push capability status |

---

## 8. Healthcare Guides, Recommendations, Facilities & Voice

### Healthcare (`/api/healthcare`)
- `GET /api/healthcare/content` & `GET /api/healthcare/content/{content_id}` *(Public)* — Active health education guides (`HealthcareContent`).
- `POST /api/healthcare/content`, `PUT /api/healthcare/content/{content_id}`, `DELETE /api/healthcare/content/{content_id}` *(Admin)* — Create/update/soft-delete guides.
- `GET /api/healthcare/first-aid` *(Public)* — Curated rural first-aid guides (including snakebite, burns, fractures).
- `GET /api/healthcare/symptoms` & `GET /api/healthcare/symptoms/explain` *(Public)* — Symptom explanation lookup.
- `GET /api/healthcare/emergency` *(Public)* — National emergency helplines (`108`, `102`, `112`, `104`, `181`, `1098`).
- `GET /api/healthcare/vaccinations` *(Public)* — Child vaccine schedule date calculator (`date_of_birth`).
- `GET /api/healthcare/recommendations` *(Authenticated)* — Personalized educational cards across all verified patient document types + `educational_disclaimer`.
- `GET /api/healthcare/shared-guides` *(Authenticated)* — Guides shared with the patient by their assigned healthcare worker.
- `GET /api/healthcare/recommendation-rules` & `PUT /api/healthcare/recommendation-rules` *(Admin)* — Enable/disable rule toggles.
- `GET /api/healthcare/facilities` & `GET /api/healthcare/facilities/search` *(Authenticated)* — Facility search by coordinates (Haversine distance sort), radius, village/district/PIN, and verification flag.
- `POST /api/healthcare/facilities`, `PUT /api/healthcare/facilities/{facility_id}`, `DELETE /api/healthcare/facilities/{facility_id}` *(Admin)* — Facility CRUD and verification control.

### Voice & Healthcare RAG (`/api/voice`)
- `GET /api/voice/config` *(Authenticated)* — Supported locales (`en-IN`, `hi-IN`, `te-IN`, `ta-IN`, etc.), STT/TTS providers, and OpenAI availability.
- `POST /api/voice/query` *(Authenticated)* — Conversational healthcare-only RAG, emergency detection, medication voice commands (`taken`, `next`, `list`), and reviewed prescription Q&A.
- `GET /api/voice/history` & `DELETE /api/voice/history` *(Authenticated)* — Per-user saved query history.
