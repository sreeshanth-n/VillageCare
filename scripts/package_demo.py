"""Create a source demo archive while honoring .gitignore and private-data exclusions."""
from __future__ import annotations

import argparse
import fnmatch
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "dist" / "VillageCare_demo.zip"
NEVER_PACKAGE = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", "tmp",
    ".ruff_cache", "uploads", "dist", "healthcare.db", ".env", "*.pyc", "*.pyo", "*.log",
}


def _patterns() -> list[str]:
    ignore_file = ROOT / ".gitignore"
    from_gitignore = []
    if ignore_file.exists():
        from_gitignore = [line.strip() for line in ignore_file.read_text(encoding="utf-8").splitlines()
                          if line.strip() and not line.lstrip().startswith("#") and not line.startswith("!")]
    return [*NEVER_PACKAGE, *from_gitignore, "healthcare.db.*", "*.db-wal", "*.db-shm", "*.bak"]


def _excluded(relative: Path, patterns: list[str]) -> bool:
    parts = relative.parts
    normalized = relative.as_posix()
    for pattern in patterns:
        candidate = pattern.rstrip("/")
        if not candidate:
            continue
        if fnmatch.fnmatchcase(normalized, candidate) or fnmatch.fnmatchcase(relative.name, candidate):
            return True
        if any(fnmatch.fnmatchcase(part, candidate) for part in parts):
            return True
        if candidate.startswith("/") and fnmatch.fnmatchcase("/" + normalized, candidate):
            return True
    return False


def create_archive(output: Path = DEFAULT_OUTPUT) -> tuple[Path, int]:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    patterns = _patterns()
    files = []
    for item in ROOT.rglob("*"):
        relative = item.relative_to(ROOT)
        if item == output or _excluded(relative, patterns):
            continue
        if item.is_file():
            files.append((item, relative))
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=8) as archive:
        for item, relative in sorted(files, key=lambda pair: pair[1].as_posix().lower()):
            archive.write(item, Path("VillageCare") / relative)
    return output, output.stat().st_size


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    path, size = create_archive(args.output)
    print(f"Created {path} ({size:,} bytes)")
