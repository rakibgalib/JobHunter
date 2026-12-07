# First run installs everything, later runs just start the portal.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

if (-not (Test-Path "$root\backend\.venv")) {
    py -3.12 -m venv "$root\backend\.venv"
    & "$root\backend\.venv\Scripts\python.exe" -m pip install -r "$root\backend\requirements.txt"
}
if (-not (Test-Path "$root\frontend\dist")) {
    Push-Location "$root\frontend"
    npm install
    npm run build
    Pop-Location
}
Write-Host 'Job Portal: http://127.0.0.1:8000'
& "$root\backend\.venv\Scripts\python.exe" -m uvicorn app.main:create_app --factory --app-dir "$root\backend" --port 8000
