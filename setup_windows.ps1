# One-time setup on Windows: creates .venv inside this folder only and installs the pinned packages.
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating virtual environment in $PSScriptRoot\.venv (Python 3.12) ..."
    & py -3.12 -m venv .venv
}
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $py -m pip install --upgrade pip --quiet
& $py -m pip install --quiet --index-url https://download.pytorch.org/whl/cpu torch==2.15.0+cpu
& $py -m pip install --quiet numpy==2.5.5 netCDF4==1.7.5.1.post1 cftime==1.6.6.1 fastapi==0.168.1 uvicorn==0.57.0 pytest==9.2.0 tzdata==2026.6
& $py -c "import torch,numpy,netCDF4,fastapi;print('setup OK: torch',torch.__version__,'numpy',numpy.__version__,'netCDF4',netCDF4.__version__)"
