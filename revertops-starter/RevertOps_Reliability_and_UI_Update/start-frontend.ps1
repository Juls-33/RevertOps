# Start the existing React frontend; never recreate its scaffold.
[CmdletBinding()]
param([switch]$Install)
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot 'frontend')
try {
    if (-not (Test-Path 'package-lock.json')) { throw 'Frontend lockfile missing.' }
    if ($Install) {
        npm.cmd ci
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    }
    if (-not (Test-Path 'node_modules')) { throw 'Frontend dependencies missing. Run with -Install first.' }
    $env:VITE_USE_MOCK = 'false'
    Write-Host 'Starting RevertOps frontend at http://localhost:5173. Turn off sample mode if previously saved.'
    npm.cmd run dev
    if ($LASTEXITCODE -ne 0) { throw 'Frontend exited with an error.' }
} finally {
    Pop-Location
}
