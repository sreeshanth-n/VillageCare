@echo off
setlocal
cd /d "%~dp0"
echo Installing or checking Python dependencies...
python -m pip install -r requirements.txt
if errorlevel 1 goto :error
python -c "from app.services.ocr_service import is_tesseract_available; raise SystemExit(0 if is_tesseract_available() else 1)"
if errorlevel 1 (
  echo Tesseract OCR is not ready. Run install_tesseract_windows.ps1 first.
  echo PowerShell command: powershell -ExecutionPolicy Bypass -File .\install_tesseract_windows.ps1
  pause
  exit /b 1
)
echo Starting VillageCare AI...
python run.py
exit /b 0
:error
echo Dependency installation failed. Check your Python installation and internet connection.
pause
exit /b 1
