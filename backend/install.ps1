# EchoScan Edge – Backend Install Script (Python 3.14 compatible)
# Usage: .\install.ps1

Write-Host ""
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host "  EchoScan Edge - Backend Installer" -ForegroundColor Cyan
Write-Host "  Python 3.14 Compatible Build" -ForegroundColor Cyan
Write-Host "=========================================" -ForegroundColor Cyan
Write-Host ""

# Step 1: Install everything using pre-built wheels only (no compilation)
Write-Host "[1/3] Installing all dependencies (binary wheels only)..." -ForegroundColor Yellow
venv\Scripts\pip install -r requirements.txt --only-binary=:all:

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Dependency install failed." -ForegroundColor Red
    exit 1
}

# Step 2: Install librosa without numba
# numba blocks Python 3.14 (supports only >=3.10,<3.14).
# All EchoScan features (MFCC, Mel spectrogram, FFT) work without it.
Write-Host ""
Write-Host "[2/3] Installing librosa 0.11.0 (numba excluded)..." -ForegroundColor Yellow
venv\Scripts\pip install "librosa==0.11.0" --no-deps --only-binary=:all:

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: librosa install failed." -ForegroundColor Red
    exit 1
}

# Step 3: Verify imports
Write-Host ""
Write-Host "[3/3] Verifying imports..." -ForegroundColor Yellow
venv\Scripts\python verify_imports.py

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Import verification failed." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "=========================================" -ForegroundColor Green
Write-Host "  Installation complete!" -ForegroundColor Green
Write-Host "=========================================" -ForegroundColor Green
Write-Host ""
Write-Host "Start the server with:" -ForegroundColor Cyan
Write-Host "  venv\Scripts\uvicorn app.main:app --reload --port 8000" -ForegroundColor White
Write-Host ""
