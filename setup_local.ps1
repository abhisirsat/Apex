Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   🚀 APEX PLATFORM - LOCAL SINGLE-NODE SETUP" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# 1. Start PostGIS Database
Write-Host "`n[1/4] 📦 Starting local PostGIS Database via Docker Compose..." -ForegroundColor Yellow
docker-compose up -d

Write-Host "Waiting 5 seconds for database to initialize..." -ForegroundColor DarkGray
Start-Sleep -Seconds 5

# 2. Backend (Python) Setup
Write-Host "`n[2/4] 🐍 Setting up Python Backend (apex-core)..." -ForegroundColor Yellow
Set-Location apex-core

if (-not (Test-Path .venv)) {
    Write-Host "Creating Python virtual environment..." -ForegroundColor DarkGray
    python -m venv .venv
}

# Activate venv and install
& .\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

# 3. Optimize YOLO for Intel NPU (OpenVINO)
Write-Host "`n[3/4] 🧠 Exporting YOLOv8 model to OpenVINO for Intel NPU..." -ForegroundColor Yellow
# This creates the yolov8n_openvino_model/ directory
yolo export model=yolov8n.pt format=openvino

Set-Location ..

# 4. Frontend (Node) Setup
Write-Host "`n[4/4] ⚛️ Setting up React Frontend (apex-ui)..." -ForegroundColor Yellow
Set-Location apex-ui
npm install
Set-Location ..

Write-Host "`n==========================================================" -ForegroundColor Green
Write-Host "   ✅ SETUP COMPLETE!" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "`nTo start the unified system, open two terminal windows:"
Write-Host "`nTerminal 1 (Backend):"
Write-Host "  cd apex-core"
Write-Host "  .\.venv\Scripts\Activate.ps1"
Write-Host "  uvicorn api.main:app --host localhost --port 8000"
Write-Host "`nTerminal 2 (Frontend):"
Write-Host "  cd apex-ui"
Write-Host "  npm run dev"
Write-Host "`nMake sure you have copied .env.example to .env and filled it out!"
