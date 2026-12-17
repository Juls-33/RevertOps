# Run from any directory. Start only the isolated RevertOps lab and one API worker.
[CmdletBinding()]
param(
    [ValidateSet('real', 'fake')][string]$Mode = 'real',
    [string]$DatabaseUrl,
    [switch]$Install
)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    if (-not (Test-Path 'compose.yaml')) { throw 'Run from the RevertOps project.' }
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if ($Install) {
        if (-not (Test-Path $python)) {
            python -m venv .venv
            if ($LASTEXITCODE -ne 0) { throw 'Could not create Python virtual environment.' }
        }
        & $python -m pip install -r backend/requirements.txt
        if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
    }
    if (-not (Test-Path $python)) { throw 'Python environment missing. Run with -Install first.' }
    if ($Mode -eq 'real') {
        docker compose up -d
        if ($LASTEXITCODE -ne 0) { throw 'Docker lab failed to start. Check Docker Desktop.' }
        docker compose ps
        if ($LASTEXITCODE -ne 0) { throw 'Docker lab status check failed.' }
    }
    $env:REVERTOPS_ADAPTER_MODE = $Mode
    if (-not $DatabaseUrl) { $DatabaseUrl = "sqlite:///./revertops-$Mode.db" }
    $env:REVERTOPS_DATABASE_URL = $DatabaseUrl
    # Environment is configured before the Python application is imported.
    $uvicornArgs = @('-m','uvicorn','app.main:app','--app-dir','backend','--host','127.0.0.1','--port','8000','--workers','1')
    if (Test-Path '.env') { $uvicornArgs += @('--env-file','.env') }
    Write-Host "Starting RevertOps adapter mode: $Mode (one worker)."
    & $python @uvicornArgs
    if ($LASTEXITCODE -ne 0) { throw 'Backend exited with an error.' }
} finally {
    Pop-Location
}
