# VillageCare — Installation & Deployment Guide

## 1. Prerequisites

- **Python**: 3.12 or 3.13
- **Tesseract OCR** (for scanned image OCR): `eng`, `hin`, `tel`, `tam` traineddata packs
- **PostgreSQL 16+** (optional for production; SQLite is default for local/evaluation)
- **Docker & Docker Compose** (optional containerized deployment; note: Docker CLI is not bundled inside this repo and must be installed on the host)

## 2. Environment Variables (`.env`)

Copy `.env.example` to `.env` and keep `.env` private (never commit `.env` or API keys):

```ini
SECRET_KEY=<generate-a-long-random-32+-character-secret>
DATABASE_URL=sqlite:///healthcare.db   # or postgresql://user:pass@host:5432/villagecare
TESSERACT_LANG=eng+hin+tel+tam
SCHEDULER_ENABLED=true
CORS_ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

# Optional AI & Handwriting OCR (keep strictly on backend)
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini
VISION_PROVIDER=none   # none | openai | gemini | ollama
VISION_API_KEY=
VISION_MODEL=

# Optional external caregiver notifications / closed-app push
REMINDER_NOTIFIER=in_app   # in_app | log | sms_webhook
REMINDER_WEBHOOK_URL=
VAPID_PUBLIC_KEY=
VAPID_PRIVATE_KEY=
```

## 3. Local Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\install_tesseract_windows.ps1   # installs Tesseract OCR + language data
$env:SECRET_KEY = "replace-with-a-long-random-secret-key"
python run.py
```

Access:
- Web UI: `http://127.0.0.1:8000/`
- Health Check: `http://127.0.0.1:8000/health`
- Interactive OpenAPI Docs: `http://127.0.0.1:8000/docs`

*(Windows convenience script `start_windows.bat` is also provided in the project root.)*

## 4. PostgreSQL Configuration

1. Create a database `villagecare` and load the matching schema from [init_postgres.sql](file:///d:/INFOSYIS/healthcare_platform/scripts/init_postgres.sql):
   ```bash
   psql -U villagecare -d villagecare -f scripts/init_postgres.sql
   ```
2. Export `DATABASE_URL=postgresql://villagecare:<password>@<host>:5432/villagecare`.
3. On startup, `Base.metadata.create_all(bind=engine)` and `add_safe_columns()` verify tables and add any additive columns using PostgreSQL boolean defaults (`true`/`false`), while `pool_pre_ping=True` validates pooled connections.

## 5. Docker & Docker Compose Setup

A non-root production [Dockerfile](file:///d:/INFOSYIS/healthcare_platform/Dockerfile) (Python 3.12 slim + `tesseract-ocr` with `eng`, `hin`, `tel`, `tam` + OpenCV libs + `/health` `HEALTHCHECK`) and [docker-compose.yml](file:///d:/INFOSYIS/healthcare_platform/docker-compose.yml) are included.

### SQLite Container Mode (Default)
```bash
cp .env.example .env
# Edit .env and set a strong SECRET_KEY
docker compose up --build -d
```

### PostgreSQL Container Profile
```bash
# In .env set POSTGRES_PASSWORD and:
# DATABASE_URL=postgresql://villagecare:<POSTGRES_PASSWORD>@postgres:5432/villagecare
docker compose --profile postgres up --build -d
```

> **Note**: Docker CLI was not installed on the development workstation used for this build (`docker: command not found`), so container builds (`docker compose up --build`) should be verified on a Docker-enabled target host before cutover.

## 6. Cloud Hosting & Production Requirements

When deploying to a cloud VM, App Platform, or Container Service (e.g., AWS ECS/EC2, GCP Cloud Run, Azure Container Apps, Railway, Render):
1. **HTTPS Required**: Terminate TLS/HTTPS via reverse proxy (Nginx/Caddy/Cloud Load Balancer). HTTPS is mandatory for PWA installation, Service Worker registration, browser Geolocation (`Use My Current Location`), and Web Speech microphone input on non-localhost origins.
2. **Persistent Storage**: Mount persistent volumes for `/app/uploads` (medical scans) and database storage (managed PostgreSQL recommended for multi-worker concurrency).
3. **Secrets & Seeded Credentials**: Immediately set a strong `SECRET_KEY`, set strict `CORS_ALLOWED_ORIGINS`, and change passwords on seeded demo accounts (`patient1`, `worker1`, `admin`).
4. **Closed-App Push & SMS Gateways (Optional)**: Provision VAPID keys + a Web Push subscription endpoint for closed-app notifications, and an external SMS provider gateway URL (`REMINDER_WEBHOOK_URL`) if carrier SMS alerts are required.
5. **Health Probe**: Point load-balancer health checks to `GET /health` (expects HTTP `200` with `"status": "healthy"` and `"database": "connected"`).
