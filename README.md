# VillageCare

### Rural healthcare assistance, designed for clearer coordination

VillageCare is a rural healthcare assistance web platform built for patients, community healthcare workers, and hospital administrators in India. This student-developed academic project explores how accessible web tools can support healthcare communication and coordination.

[View the GitHub repository](https://github.com/sreeshanth-n/VillageCare)

**Built with:** Python · FastAPI · SQLAlchemy · SQLite · HTML/CSS/JavaScript · Tesseract OCR

![VillageCare patient dashboard](app/static/img/previews/patient-dashboard.png)

*Patient portal dashboard*

<details>
<summary>Contents</summary>

- [Overview](#overview)
- [Features](#features)
- [Screenshots](#screenshots)
- [Technology](#technology)
- [Architecture](#architecture)
- [Local setup](#local-setup)
- [Configuration](#configuration)
- [Database and files](#database-and-files)
- [Tests](#tests)
- [Install as a PWA](#install-as-a-pwa)
- [Security and privacy](#security-and-privacy)
- [Medical safety](#medical-safety)
- [Demo accounts](#demo-accounts)
- [Project structure](#project-structure)
- [Limitations and future work](#limitations-and-future-work)
- [Contributing](#contributing)
- [License](#license)

</details>

## Overview

Rural patients may face barriers to understanding prescriptions, keeping track of medicines, and coordinating with care providers. VillageCare brings selected patient, worker, and administrator workflows into one web application, with multilingual interface features and tools for reviewing medical documents.

The platform has three roles: **Patients** can manage health information and appointments; **Healthcare Workers** can coordinate with assigned patients; and **Hospital Administrators** can manage users, assignments, and availability. Administrators assign workers to patients, workers publish availability, and patients can communicate with their care team and request appointments. Document OCR results are presented for review before they are used in explanations or reminders.

## Features

### Patient portal

- Upload prescription and medical documents; review OCR output and correct extracted text.
- View plain-language explanations and healthcare guidance, with optional AI-backed responses.
- Manage medication schedules and review missed-dose alerts.
- Book appointments and exchange messages with assigned workers.
- Use voice navigation, speech playback, accessibility controls, and multilingual interface support.

### Healthcare worker and administrator portals

- Workers can view assigned patients, manage availability, appointments, and patient communication, and access consultation features.
- Administrators can manage patients and workers, make patient-worker assignments, and view assignment history.
- WebRTC audio/video consultation functionality is included in the application; successful calls depend on browser and network conditions.

### Document, language, and access tools

- OCR uses Tesseract and OpenCV for images, with PyMuPDF for PDF pages. Optional consent-gated vision providers support handwritten document analysis.
- Healthcare guidance uses local reviewed content retrieval; OpenAI integration is optional.
- Sarvam AI text-to-speech is optional; browser speech synthesis is available as a fallback.
- The interface includes language options, voice navigation, a searchable role-aware help guide, and appointment booking guidance.
- The installable PWA service worker caches selected static interface assets and public guides. Private records and authenticated features need a network connection.

## Screenshots

| Patient portal | Healthcare worker portal |
|---|---|
| ![Patient dashboard](app/static/img/previews/patient-dashboard.png) | ![Worker portal](app/static/img/previews/worker-portal.png) |

| Administrator portal | Prescription review |
|---|---|
| ![Admin portal](app/static/img/previews/admin-portal.png) | ![Prescription OCR review](app/static/img/previews/prescription-vision.png) |

![Voice assistant](app/static/img/previews/voice-assistant.png)

*Voice assistant and speech controls*

## Technology

| Area | Implementation |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn, Pydantic |
| Data | SQLAlchemy ORM; SQLite by default, PostgreSQL connection URL supported |
| Frontend | HTML, CSS, and vanilla JavaScript; local Lucide icon library |
| Authentication | JWT tokens, password hashing, and role checks |
| Documents | Tesseract OCR, pytesseract, OpenCV, Pillow, and PyMuPDF |
| Guidance and AI | Local healthcare content retrieval and rules; optional OpenAI and vision-provider integrations |
| Speech | Browser SpeechSynthesis and optional Sarvam AI TTS |
| Calls | WebRTC browser functionality |
| PWA | Web app manifest and service worker |
| Tests | pytest and Node.js scripts for selected frontend/PWA behavior |

## Architecture

```mermaid
flowchart LR
    U[Patient, worker, or administrator] --> B[Browser / installable PWA]
    B --> F[HTML, CSS, and JavaScript interface]
    F --> API[FastAPI application and REST routers]
    API --> AUTH[JWT authentication and role checks]
    API --> SVC[OCR, healthcare guidance, appointments, reminders, messaging]
    SVC --> DB[(SQLAlchemy database: SQLite or configured PostgreSQL)]
    SVC --> FILES[Local uploaded documents]
    SVC -. optional .-> AI[OpenAI or configured vision provider]
    API -. optional .-> TTS[Sarvam AI text-to-speech]
    B -. browser support .-> RTC[WebRTC consultation]
```

The browser loads the static interface from the FastAPI application and calls its API routes. Routers apply authentication and role-based access before using application services, which read or update the database and uploaded files. External AI and speech services are optional backend integrations.

## Local setup

### Prerequisites

- Python 3.11 or newer and pip.
- Git.
- Tesseract OCR for document text extraction. Install the language data needed for your documents; the example configuration requests English, Hindi, Telugu, and Tamil.
- Node.js only if you intend to run the JavaScript test scripts.

### Windows / PowerShell

Clone the repository:

```powershell
git clone https://github.com/sreeshanth-n/VillageCare.git
```

Enter the project folder:

```powershell
Set-Location VillageCare
```

Create and activate a virtual environment:

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\Activate.ps1
```

Install Python dependencies:

```powershell
python -m pip install -r requirements.txt
```

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set a private `SECRET_KEY`. Optional API integrations can be configured there. Tesseract may be installed separately; the repository includes `install_tesseract_windows.ps1` as an installer helper.

Start the application:

```powershell
python run.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

### Linux / macOS

Clone and enter the repository:

```bash
git clone https://github.com/sreeshanth-n/VillageCare.git
```

```bash
cd VillageCare
```

Install Tesseract using your operating system's package manager. For Debian or Ubuntu, for example:

```bash
sudo apt-get update
sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin tesseract-ocr-tel tesseract-ocr-tam
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

Install dependencies and copy the environment template:

```bash
python -m pip install -r requirements.txt
```

```bash
cp .env.example .env
```

Set a private `SECRET_KEY` in `.env`, then run the app:

```bash
python run.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). OCR requires the Tesseract executable and matching language data to be installed separately.

## Configuration

The application reads `.env` at startup. Values already set in the process environment take precedence. Copy `.env.example` to `.env`; **never commit `.env` or API keys**.

| Variable | Purpose and default | Required / external account |
|---|---|---|
| `SECRET_KEY` | JWT signing key. If empty, a temporary random development key is generated. | Set a stable secret for persistent sessions; no external account. |
| `DATABASE_URL` | Database connection. Defaults to project-local SQLite `healthcare.db`. | Optional; PostgreSQL requires a database and credentials. |
| `OPENAI_API_KEY` | Enables optional OpenAI-backed guidance/explanations. | Optional; OpenAI account and API key required to use it. |
| `OPENAI_MODEL` | Chat model; default `gpt-4o-mini`. | Optional; used with OpenAI. |
| `OPENAI_VISION_MODEL` | Vision model setting; default `gpt-4o-mini`. | Optional; used with supported OpenAI vision flow. |
| `OPENAI_BASE_URL`, `OPENAI_TIMEOUT` | OpenAI endpoint and timeout; defaults to the OpenAI chat completions URL and `20` seconds. | Optional. |
| `VISION_PROVIDER` | Handwriting provider: `none`, `openai`, `gemini`, or `ollama`; default `none`. | Optional. Provider setup may need `VISION_API_KEY`, `VISION_MODEL`, or `VISION_OLLAMA_URL`. |
| `TESSERACT_LANG` | OCR language codes; template default `eng+hin+tel+tam`. | Tesseract and corresponding language data are local system requirements. |
| `SARVAM_API_KEY` | Enables Sarvam AI speech generation when configured. | Optional; Sarvam account/API key required. |
| `SARVAM_TTS_ENABLED`, `SARVAM_TTS_MODEL` | TTS switch and model; defaults `true` and `bulbul:v4-flash`. | Optional; browser speech is the fallback. |
| `SCHEDULER_ENABLED` | Enables background missed-dose checks; default `true`. | Optional; set `false` to disable. |
| `REMINDER_GRACE_MINUTES` | Missed-dose grace period; default `60`. | Optional. |
| `VILLAGECARE_UPLOAD_DIR` | Upload storage location; defaults to project `uploads/`. | Optional; ensure the app can write to the chosen directory. |
| `REMINDER_NOTIFIER`, `REMINDER_WEBHOOK_URL` | Optional external reminder webhook configuration; default notifier is in-app. | Optional; webhook endpoint required for webhook delivery. |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | Optional web-push configuration variables recognized by reminder status logic. | Optional; configure matching VAPID keys for push. |
| `TESSERACT_CMD` | Optional explicit path to the Tesseract executable. | Optional; needed only if it is not discoverable automatically. |

## Database and files

On first application import, SQLAlchemy creates missing tables and a seed routine inserts demo accounts, guides, facilities, and recommendation rules where absent. This is not a versioned migration system. SQLite is the default; the code also accepts a PostgreSQL `DATABASE_URL` and includes the PostgreSQL driver in `requirements.txt`.

Uploaded documents are stored locally under `uploads/` by default. The database and upload contents are runtime data and are excluded from Git. Back up and protect them appropriately; changing `VILLAGECARE_UPLOAD_DIR` changes the upload location.

## Tests

The Python suite uses `pytest`, which is not listed in `requirements.txt` or `requirements-dev.txt`. Install it in your development environment if needed:

```powershell
python -m pip install pytest
```

Run the Python suite:

```powershell
python -m pytest -q
```

Several OCR checks may skip when Tesseract is unavailable. The test fixture configures an isolated SQLite database and disables the reminder scheduler.

The following Node.js scripts cover selected speech and PWA behavior and require Node.js:

```powershell
node tests/test_tts_sarvam_frontend.cjs
```

```powershell
node tests/test_tts_ranking.cjs
```

```powershell
node tests/test_sw_and_pwa.cjs
```

## Install as a PWA

Run the app locally and open it in a supported browser. Localhost is treated as a secure context for service workers; a deployed site generally needs HTTPS. Use the browser's Install or Add to Home Screen action when available.

The service worker caches selected static interface files and public guides. Authentication, patient records, appointments, uploads, and API-backed functions require a network connection; the offline page provides an offline notice rather than offline access to private data.

## Security and privacy

The application uses JWT authentication, hashed passwords, and role checks on protected routes. API keys are intended to remain in the backend environment. Document upload handling includes file type and size checks, and routes apply user and assignment access checks. The service worker does not cache private records or authentication tokens.

These safeguards do not replace a security review. Before any deployment, configure a strong secret, protect database and upload storage, restrict network origins appropriately, and review authentication, authorization, and external service data handling for the intended environment.

## Medical safety

> **VillageCare is an educational and healthcare communication aid. It does not diagnose illnesses, prescribe medications, modify prescribed dosages, replace qualified healthcare professionals, or dispatch emergency services. OCR and AI-generated explanations may contain errors and require appropriate human verification.**
>
> For emergencies in India, call **112** (general emergency) or **108** (ambulance service).

## Demo accounts

These local development accounts are seeded when missing during application startup:

| Role | Username | Password |
|---|---|---|
| Patient | `patient1` | `password123` |
| Healthcare Worker | `worker1` | `password123` |
| Administrator | `admin` | `adminpassword123` |

They are public demo credentials, not suitable for deployment. Change or disable them before exposing an instance to other users.

## Project structure

```text
app/
  routers/       API endpoints grouped by feature and role
  services/      OCR, language, reminders, speech, and guidance logic
  data/          Local guides, phrases, facilities, and reference data
  static/        HTML, CSS, JavaScript, PWA assets, and screenshots
tests/           Python and Node.js tests
docs/            Architecture, API, user, database, and setup documentation
sample_prescriptions/  Sample documents used by the project
run.py           Local development entry point
requirements.txt Python runtime dependencies
.env.example    Environment variable template
```

## Limitations and future work

### Current limitations

- OCR quality depends on document clarity and installed Tesseract language data; extracted text needs human review.
- Offline support is limited to selected static content. Patient and worker workflows need the running server and network.
- External AI, vision, speech, webhook, and push functions depend on configuration and provider availability.
- This academic project has no specified production hosting or clinical validation process.

### Possible future improvements

- Add a formal database migration workflow and documented deployment configuration.
- Expand automated accessibility and browser-level testing.
- Evaluate OCR and multilingual content with qualified reviewers and representative, consented test documents.

## Contributing

Contributions and feedback are welcome. Fork the repository, create a feature branch, make a focused change, and run the relevant tests before opening a pull request. Please avoid including real patient information, credentials, or API keys in issues and commits.

## License

No open-source license has been specified in this repository. All rights remain with the copyright holder unless a license is added.
