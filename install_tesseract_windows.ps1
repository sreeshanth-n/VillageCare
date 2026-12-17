$ErrorActionPreference = "Stop"

$possiblePaths = @(
    "$env:ProgramFiles\Tesseract-OCR\tesseract.exe",
    "${env:ProgramFiles(x86)}\Tesseract-OCR\tesseract.exe",
    "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe",
    "C:\tools\tesseract\tesseract.exe"
)

$exe = $null
foreach ($path in $possiblePaths) {
    if ($path -and (Test-Path $path)) { $exe = $path; break }
}

if (-not $exe -and (Get-Command tesseract -ErrorAction SilentlyContinue)) {
    $exe = (Get-Command tesseract).Source
}

if (-not $exe) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Error "Tesseract is not installed and Windows Package Manager (winget) was not found. Install Tesseract OCR 5 for Windows, then rerun this script."
        exit 1
    }
    Write-Host "Installing Tesseract OCR using winget..." -ForegroundColor Cyan
    winget install --id UB-Mannheim.TesseractOCR -e --silent --accept-package-agreements --accept-source-agreements
    foreach ($path in $possiblePaths) {
        if ($path -and (Test-Path $path)) { $exe = $path; break }
    }
    if (-not $exe -and (Get-Command tesseract -ErrorAction SilentlyContinue)) {
        $exe = (Get-Command tesseract).Source
    }
}

if (-not $exe) {
    Write-Error "Tesseract installer completed, but tesseract.exe could not be located. Restart Windows or set TESSERACT_CMD manually."
    exit 1
}

[Environment]::SetEnvironmentVariable("TESSERACT_CMD", $exe, "User")
$env:TESSERACT_CMD = $exe
Write-Host "Tesseract found: $exe" -ForegroundColor Green
& $exe --version | Select-Object -First 1
Write-Host "Saved TESSERACT_CMD for the current Windows user." -ForegroundColor Green
Write-Host "Close and reopen your terminal, then start the platform with: python run.py" -ForegroundColor Yellow
Write-Host "If Hindi OCR is needed, ensure hin.traineddata is present in the Tesseract tessdata folder."
