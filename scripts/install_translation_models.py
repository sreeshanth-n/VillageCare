"""Download locally-run English -> Indian language Argos translation models.
Run after: python -m pip install -r requirements-translation.txt
"""
from __future__ import annotations

import sys

LANGUAGES = {
    "hi": "Hindi",
    "bn": "Bengali",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "mr": "Marathi",
    "or": "Odia",
    "pa": "Punjabi",
    "ta": "Tamil",
    "te": "Telugu",
    "ur": "Urdu",
}


def main() -> int:
    try:
        import argostranslate.package as package
    except ImportError:
        print("Argos Translate is not installed. Run: python -m pip install -r requirements-translation.txt")
        return 1

    print("Checking the Argos Translate package index...")
    available = package.get_available_packages()
    installed = 0
    missing = []
    for code, name in LANGUAGES.items():
        model = next((item for item in available if item.from_code == "en" and item.to_code == code), None)
        if model is None:
            missing.append(name)
            print(f"- {name}: no English-to-{name} model is currently listed by the model index")
            continue
        print(f"- Downloading English -> {name} model...")
        package_path = model.download()
        package.install_from_path(package_path)
        installed += 1
        print(f"  Installed {name}.")

    print(f"\nInstalled {installed} translation model(s). Restart the VillageCare server.")
    if missing:
        print("Not available from the current model index: " + ", ".join(missing))
    return 0 if installed else 2


if __name__ == "__main__":
    raise SystemExit(main())
