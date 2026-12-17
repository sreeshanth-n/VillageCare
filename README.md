# VillageCare

VillageCare is a rural healthcare assistance web platform built for patients, community healthcare workers, and hospital administrators in India. It combines prescription and medical document OCR (with human verification before simplification), multilingual explanations, medication scheduling and missed-dose tracking, role-scoped navigation help, private patient–worker messaging, appointment booking with double-booking protection, and voice-assisted healthcare guidance.

> **Medical Safety Notice:** VillageCare is an educational and communication aid. It does not diagnose illnesses, prescribe medications, modify dosages, or dispatch ambulances. In an emergency in India, call **112** (general emergency) or **108** (ambulance).

---

## Key Features

- **Role-Based Portals**: Single sign-in (`/`) routing to dedicated **Patient**, **Healthcare Worker**, and **Hospital Admin** portals with strict JWT and RBAC enforcement.
- **Multilingual Interface (4 Languages)**: Full UI and patient communication support for **English (`en`)**, **हिंदी (`hi`)**, **తెలుగు (`te`)**, and **தமிழ் (`ta`)**, plus regional text scaling and accessibility controls.
- **Prescription & Medical Document OCR**:
  - Supports `JPG`, `PNG`, `WEBP`, and `PDF` uploads up to 10 MB.
  - Preprocesses images (OpenCV / Tesseract + PyMuPDF) and highlights uncertain/low-confidence words.
  - Preserves original images and requires human review/confirmation (`PUT /api/ocr/correct/{id}`) before generating plain-language explanations or reminders.
  - Optional consent-gated Vision/OpenAI interpretation configured exclusively via backend environment variables.
- **Healthcare-Only Assistant & Voice Controls**:
  - Grounded Retrieval-Augmented Generation (RAG) over reviewed local healthcare guides (`healthcare_rag.py`) with multi-turn follow-up context, emergency `112`/`108` detection, and off-topic/diagnosis refusals.
  - Voice navigation commands (`"Open my appointments."`, `"Where can I find my prescriptions?"`, `"How do I book an appointment?"`) and Speech Synthesis (`tts.js`) supporting Sarvam AI (`bulbul:v4-flash`) when configured, with automatic browser TTS fallback and Play/Stop controls.
- **Connected Care & Appointments**:
  - Admin patient-to-worker assignment with assignment history.
  - Worker availability slots, patient appointment booking with server-side double-booking prevention, rescheduling, cancellation, private messaging with file attachments, and WebRTC audio/video consultations.
- **Navigation & Booking Guides**:
  - Role-aware **"Help Me Find Something"** searchable guide across Patient, Worker, and Admin portals.
  - Step-by-step **"How to Book an Appointment"** guide in Patient Portal with Listen/Stop audio controls.
- **Progressive Web App (PWA)**: Installable manifest (`manifest.webmanifest`) and conservative Service Worker (`sw.js`) that caches static UI assets and public guides without caching PII, tokens, or private medical records.

---

## Technology Stack

- **Backend**: Python 3.11+, FastAPI, SQLAlchemy ORM, Pydantic, PyJWT / Passlib
- **Database**: SQLite (`healthcare.db` locally) or PostgreSQL (`DATABASE_URL`)
- **Frontend**: Vanilla HTML, CSS (`theme.css`, `style.css`, `utilities.css`), Vanilla JavaScript, local Lucide icons
- **OCR & PDF**: Tesseract OCR (`eng+hin+tel+tam`), OpenCV (`opencv-python-headless`), PyMuPDF (`pymupdf`)
- **Optional External AI/Speech**: OpenAI API (`OPENAI_API_KEY`), Sarvam AI TTS (`SARVAM_API_KEY`), Gemini/Ollama Vision (`VISION_PROVIDER`)

---

## Installation & Running Locally

### Windows (PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env to set SECRET_KEY (and optional API keys)
.\install_tesseract_windows.ps1   # Optional: installs Tesseract OCR
python run.py
```

### Linux / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin
cp .env.example .env
python run.py
```

Open `http://127.0.0.1:8000` in your browser.

---

## Environment Variables (`.env`)

Copy `.env.example` to `.env`. **Never commit `.env` or API keys.**

| Variable | Purpose | Default / Notes |
| --- | --- | --- |
| `SECRET_KEY` | JWT signing secret | Set a long random secret in production |
| `DATABASE_URL` | Optional PostgreSQL URI | Defaults to local SQLite `./healthcare.db` |
| `OPENAI_API_KEY` | Optional OpenAI key (backend-only) | If empty, uses offline rules & local RAG |
| `OPENAI_MODEL` | Chat model name | `gpt-4o-mini` |
| `OPENAI_VISION_MODEL` | Vision model override | `gpt-4o-mini` |
| `SARVAM_API_KEY` | Optional Sarvam TTS key (backend-only) | If empty, uses browser SpeechSynthesis |
| `SARVAM_TTS_ENABLED` | Toggle Sarvam TTS | `true` |
| `SARVAM_TTS_MODEL` | Sarvam TTS model | `bulbul:v4-flash` |
| `VISION_PROVIDER` | Optional handwriting reader | `none` \| `openai` \| `gemini` \| `ollama` |
| `TESSERACT_LANG` | Tesseract language packs | `eng+hin+tel+tam` |
| `SCHEDULER_ENABLED` | Background missed-dose checker | `true` |

---

## Running Tests

Tests run against isolated temporary SQLite databases and temporary upload folders (your local `healthcare.db` and `uploads/` are not touched):

```powershell
python -m pytest -q
node tests/test_tts_sarvam_frontend.cjs
node tests/test_tts_ranking.cjs
node tests/test_sw_and_pwa.cjs
```

---

## PWA Installation

1. Open VillageCare over `https://` (or `http://localhost` / `http://127.0.0.1`) in Chrome/Edge on desktop or Android.
2. Tap **Install VillageCare** in the header (when installation is supported) or use browser **Add to Home screen / Install app**.
3. The Service Worker caches static shell files and previously viewed public guides only; authentication, prescriptions, appointments, and AI chat require network connectivity and display a clear offline notice when disconnected.

---

## Security Notes

- API keys (`OPENAI_API_KEY`, `SARVAM_API_KEY`, `VISION_API_KEY`) are read exclusively on the backend from `.env` and are never exposed to HTML, JavaScript, browser storage, or error logs.
- Role-based authorization isolates patient records (`403 Forbidden` for unauthorized cross-patient or unassigned-worker access).
- `.gitignore` excludes `.env`, `.env.*` (while keeping `.env.example`), `healthcare.db`, `healthcare.db.*.bak`, `uploads/*`, `.venv/`, `tmp/`, and `dist/`.

---

## Demo Accounts (Local Development)

| Role | Username | Password |
| --- | --- | --- |
| Patient | `patient1` | `password123` |
| Healthcare Worker | `worker1` | `password123` |
| Administrator | `admin` | `adminpassword123` |

*(Change demo passwords or disable/seed appropriately before any public or clinical deployment.)*
