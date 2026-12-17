"""Keep the test suite away from the developer's local database and uploads."""
import os
import shutil
import tempfile
from pathlib import Path

import pytest

TEST_STORAGE = Path(tempfile.mkdtemp(prefix="villagecare-tests-"))
TEST_DATABASE = TEST_STORAGE / "healthcare-test.db"
TEST_UPLOADS = TEST_STORAGE / "uploads"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DATABASE.as_posix()}"
os.environ["VILLAGECARE_UPLOAD_DIR"] = str(TEST_UPLOADS)
os.environ["SCHEDULER_ENABLED"] = "false"


@pytest.fixture(scope="session", autouse=True)
def clean_test_storage():
    from app.config import UPLOAD_DIR
    from app.database import engine

    assert Path(engine.url.database).resolve() == TEST_DATABASE.resolve(), (
        "Tests must use the temporary VillageCare SQLite database."
    )
    assert Path(UPLOAD_DIR).resolve() == TEST_UPLOADS.resolve(), (
        "Tests must use the temporary VillageCare uploads directory."
    )
    yield
    try:
        engine.dispose()
    except Exception:
        pass
    shutil.rmtree(TEST_STORAGE, ignore_errors=True)
