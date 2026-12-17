import os
import secrets
import shutil
import warnings
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file(env_path: Path) -> None:
    """Load simple KEY=VALUE lines from .env without overriding existing process env vars."""
    if not env_path.is_file():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key = key.strip()
            if key.startswith("export "):
                key = key[7:].strip()
            val = val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
                val = val[1:-1]
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv_file(BASE_DIR / ".env")

# Database configuration: defaults to SQLite for portable plug-and-play evaluation,
# or accepts PostgreSQL URI via environment variable: postgresql://user:password@localhost:5432/healthcare
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'healthcare.db'}")

SECRET_KEY = os.getenv("SECRET_KEY")
USING_DEVELOPMENT_SECRET = not SECRET_KEY
if not SECRET_KEY:
    SECRET_KEY = secrets.token_urlsafe(32)
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
REMINDER_GRACE_MINUTES = max(1, int(os.getenv("REMINDER_GRACE_MINUTES", "60")))
SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "true").strip().lower() not in {"0", "false", "no", "off"}

UPLOAD_DIR = Path(os.getenv("VILLAGECARE_UPLOAD_DIR", str(BASE_DIR / "uploads"))).resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Tesseract executable lookup. TESSERACT_CMD takes priority, then PATH and
# common Windows/Linux install locations are checked. This avoids depending
# on the terminal's PATH being refreshed after a Windows installation.
TESSERACT_CANDIDATES = [
    os.getenv("TESSERACT_CMD", ""),
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    str(Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
    r"C:\tools\tesseract\tesseract.exe",
    "/usr/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
    "tesseract",
]

def get_tesseract_cmd() -> str:
    """Resolve the installed Tesseract executable without relying on PATH alone."""
    for candidate in TESSERACT_CANDIDATES:
        if not candidate:
            continue
        candidate_path = Path(candidate).expanduser()
        if candidate_path.is_absolute() and candidate_path.is_file():
            return str(candidate_path)
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return "tesseract"

ROLE_PATIENT = "patient"
ROLE_WORKER = "healthcare_worker"
ROLE_ADMIN = "admin"
VALID_ROLES = [ROLE_PATIENT, ROLE_WORKER, ROLE_ADMIN]
