# VillageCare — System Architecture Documentation

## 1. Overview

VillageCare (**AI-Driven Healthcare Assistance Platform for Rural Communities with Multilingual Medical Communication Support**) is a role-based web and Progressive Web Application (PWA) built with **FastAPI**, **SQLAlchemy**, **SQLite / PostgreSQL**, and a **vanilla HTML/CSS/JavaScript** multi-portal frontend.

## 2. Technology Stack

| Layer | Implemented Technology | Notes |
| --- | --- | --- |
| **Backend Web Framework** | FastAPI (`uvicorn` ASGI server) | 10 API routers, 84 HTTP routes, OpenAPI schema at `/openapi.json` |
| **Database ORM & Drivers** | SQLAlchemy 2.x, SQLite (default), PostgreSQL (`psycopg2-binary`) | 17 relational tables defined in `app/models.py` & `scripts/init_postgres.sql` |
| **Authentication & Security** | PBKDF2-HMAC-SHA256 (`hashlib`), HS256 JWT (`PyJWT`), Role Dependencies | Tokens verified per request (`401` unauthenticated, `403` wrong role/patient scope) |
| **OCR & Image Preprocessing** | OpenCV (`cv2`), Pillow (`PIL`), PyMuPDF (`fitz`), Tesseract (`pytesseract`) | Local offline OCR; optional consent-gated vision providers (`VISION_PROVIDER`) |
| **NLP & AI Services** | Deterministic Regex/Glossary Parser (`ai_service.py`), Healthcare RAG (`healthcare_rag.py`), Optional OpenAI ChatGPT (`openai_service.py`) | Never invents missing dosages; falls back offline when `OPENAI_API_KEY` is unset |
| **Multilingual & Voice UI** | Custom `I18N_DICTIONARY` (`i18n.js`), Phrase Packs (`en`, `hi`, `te`, `ta` + 8 draft packs), Web Speech API STT, Browser `speechSynthesis` TTS | Shared `tts.js` audio controller, speech speed slider (`0.75x–1.5x`), text scale (`Small`–`Extra Large`) |
| **Frontend UI & Offline PWA** | Vanilla HTML5/CSS3/JS, local `lucide.min.js`, Leaflet/facility search, `manifest.webmanifest`, `sw.js` (`villagecare-v3`) | Mobile bottom navigation (`360px`/`768px`) & desktop sidebar (`1440px`); private API routes excluded from SW cache |

## 3. High-Level Architecture Diagram

```
+-----------------------------------------------------------------------+
|                       Client Browser / Mobile PWA                     |
|  Landing (/) | Register (/register) | Patient (/patient)              |
|  Health Worker (/worker) | Hospital Admin (/admin)                    |
|  Shared JS: api.js, i18n.js, voice.js, tts.js, pwa.js, facility_map   |
|  Service Worker (sw.js): Static shell + Public guides ONLY            |
+----------------------------------+------------------------------------+
                                   | HTTPS / HTTP + Bearer JWT
                                   v
+-----------------------------------------------------------------------+
|                       FastAPI Application (app/main.py)               |
|  Routers: auth, patient, worker, admin, documents, ocr, ai_engine,    |
|           reminders, healthcare, voice                                |
|  Background Lifespan Task: _reminder_loop (30s tick -> missed doses)  |
+--------+---------------------+---------------------+------------------+
         |                     |                     |
         v                     v                     v
+-----------------+   +-------------------+   +-------------------------+
| OCR & Vision    |   | NLP, RAG & Voice  |   | Persistence Layer       |
| - ocr_service   |   | - ai_service      |   | SQLAlchemy ORM          |
| - vision_ocr    |   | - healthcare_rag  |   | -> SQLite (default)     |
| (OpenCV +       |   | - recommendation_ |   | -> PostgreSQL (optional |
|  Tesseract/PDF) |   |   engine          |   |    via DATABASE_URL)    |
|                 |   | - openai_service  |   | Local files: uploads/   |
+-----------------+   +-------------------+   +-------------------------+
```

## 4. Portal & Authorization Boundaries

- **Landing & Registration (`/`, `/register`)**: Single unified login form redirects authenticated users based on database `role` (`patient` -> `/patient`, `healthcare_worker` -> `/worker`, `admin` -> `/admin`). Public registration supports Patient accounts on `/register` cleanly without public Admin self-registration.
- **Patient Portal (`/patient`)**: Patients view/manage only their own profile (including `caregiver_consent`), uploaded documents, OCR reviews, plain-language simplifications, medication reminders, caregiver missed-dose alerts, health guides (including guides shared by their assigned worker), child vaccination estimates, voice assistant queries, and nearby health centers.
- **Healthcare Worker Portal (`/worker`)**: Workers manage only patients assigned (`patient.assigned_worker_id == worker.id`) enforced by `get_accessible_patient()` and `get_accessible_document()` in `app/document_access.py`. Supports patient registration, document upload, OCR review/notes, guide sharing (`SharedHealthGuide`), and weekly follow-up adherence monitoring.
- **Admin Portal (`/admin`)**: Administrators manage users (`patient`, `healthcare_worker`), worker assignments, facility verification/CRUD (`Facility`), public health content (`HealthcareContent`), recommendation rules (`RecommendationRule`), system OCR/vision health, audit logs (`ActivityLog`), and aggregate counts. Clinical records and uploaded medical files are denied (`403`) to administrators.

## 5. Folder Structure

- `app/main.py`: FastAPI entrypoint, CORS configuration, router mounting, static HTML routes, `/health`, and 30s reminder scheduler lifespan loop.
- `app/config.py`: `.env` loader, `DATABASE_URL`, `SECRET_KEY`, upload directory, Tesseract executable discovery (`TESSERACT_CANDIDATES`), scheduler flags.
- `app/database.py` & `app/models.py`: SQLAlchemy engine (`check_same_thread=False` for SQLite; `pool_pre_ping=True` for PostgreSQL), additive `add_safe_columns()`, and 17 ORM tables.
- `app/routers/`: REST endpoint controllers (`auth.py`, `patient.py`, `worker.py`, `admin.py`, `documents.py`, `ocr.py`, `ai_engine.py`, `reminders.py`, `healthcare.py`, `voice.py`).
- `app/services/`: Core domain services (`ocr_service.py`, `vision_ocr.py`, `ai_service.py`, `prescription_chat.py`, `healthcare_rag.py`, `openai_service.py`, `multilingual_service.py`, `translation_service.py`, `phrase_service.py`, `text_safety.py`, `recommendation_engine.py`, `reminder_scheduler.py`, `reminder_notifier.py`).
- `app/static/`: Frontend assets (`index.html`, `register.html`, `patient.html`, `worker.html`, `admin.html`, `offline.html`, `css/`, `js/`, `icons/`, `manifest.webmanifest`, `sw.js`).
- `scripts/init_postgres.sql`: PostgreSQL schema matching ORM tables (verified by `tests/test_modules_1_2_acceptance.py`).
- `tests/`: Automated pytest suite, `tests/test_http_e2e.py`, and `tests/test_direct.py`.
