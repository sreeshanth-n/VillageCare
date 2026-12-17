import os
import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.config import UPLOAD_DIR, BASE_DIR
from app.database import engine, Base, SessionLocal, add_safe_columns
from app.seed_data import seed_database
from app.routers import (
    auth, patient, worker, admin, documents,
    ocr, ai_engine, reminders, healthcare, voice, care_connect
)
from app.config import SCHEDULER_ENABLED, USING_DEVELOPMENT_SECRET
from app.services.reminder_scheduler import run_reminder_tick

# Initialize Database Tables
if USING_DEVELOPMENT_SECRET:
    print("WARNING: SECRET_KEY is unset; using a temporary development key. Set SECRET_KEY for stable sessions.")
Base.metadata.create_all(bind=engine)
add_safe_columns()

# Seed initial default data
db = SessionLocal()
try:
    seed_database(db)
finally:
    db.close()

@asynccontextmanager
async def lifespan(application):
    task = asyncio.create_task(_reminder_loop()) if SCHEDULER_ENABLED else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


async def _reminder_loop():
    while True:
        db = SessionLocal()
        try:
            await asyncio.to_thread(run_reminder_tick, db)
        finally:
            db.close()
        await asyncio.sleep(30)


app = FastAPI(
    title="VillageCare AI - Healthcare Assistance Platform for Rural Communities",
    description="Multilingual Medical Communication Platform supporting OCR, AI Text Simplification, and Hindi Translation.",
    version="1.0.0",
    lifespan=lifespan,
)

# Enable CORS for flexible integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000,http://localhost:8012,http://127.0.0.1:8012,http://localhost:3000,http://127.0.0.1:3000").split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(auth.router)
app.include_router(patient.router)
app.include_router(worker.router)
app.include_router(admin.router)
app.include_router(documents.router)
app.include_router(ocr.router)
app.include_router(ai_engine.router)
app.include_router(reminders.router)
app.include_router(healthcare.router)
app.include_router(voice.router)
app.include_router(care_connect.router)

# Static and Uploads Mounts
STATIC_DIR = BASE_DIR / "app" / "static"
SAMPLES_DIR = BASE_DIR / "sample_prescriptions"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/samples", StaticFiles(directory=str(SAMPLES_DIR)), name="samples")

# Web Interface HTML Routes
_HTML_NO_CACHE = {"Cache-Control": "no-cache, no-store, must-revalidate"}

@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html", headers=_HTML_NO_CACHE)

@app.get("/register")
def serve_register():
    return FileResponse(STATIC_DIR / "register.html", headers=_HTML_NO_CACHE)

@app.get("/patient")
def serve_patient_dashboard():
    return FileResponse(STATIC_DIR / "patient.html", headers=_HTML_NO_CACHE)

@app.get("/worker")
def serve_worker_dashboard():
    return FileResponse(STATIC_DIR / "worker.html", headers=_HTML_NO_CACHE)

@app.get("/admin")
def serve_admin_dashboard():
    return FileResponse(STATIC_DIR / "admin.html", headers=_HTML_NO_CACHE)

@app.get("/manifest.webmanifest")
def serve_manifest():
    return FileResponse(
        STATIC_DIR / "manifest.webmanifest",
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )

@app.get("/sw.js")
def serve_service_worker():
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )

@app.get("/health")
def health_check():
    from app.services.ocr_service import tesseract_diagnostic, available_languages
    from app.services.openai_service import is_openai_configured
    ocr = tesseract_diagnostic()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database_status = "connected"
    except Exception:
        database_status = "unavailable"
    return {
        "status": "healthy" if database_status == "connected" else "unhealthy",
        "service": "AI Rural Healthcare Assistance Platform",
        "version": "1.1.0",
        "ocr_available": ocr["available"],
        "ocr_engine": ocr["executable"] and ("Tesseract + OpenCV" if ocr["available"] else None),
        "ocr_executable": ocr["executable"],
        "ocr_version": ocr["version"],
        "ocr_message": ocr["message"],
        "ocr_languages": available_languages() if ocr["available"] else [],
        "chatgpt_configured": is_openai_configured(),
        "database": database_status
    }
