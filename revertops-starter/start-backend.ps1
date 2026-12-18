
# Run from any directory.
# Start only the isolated RevertOps lab and one API worker.

[CmdletBinding()]
param(
    [ValidateSet('real', 'fake')][string]$Mode = 'real',
    [string]$DatabaseUrl,
    [switch]$Install,
    [switch]$InitializeDatabase
)

$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot

try {
    if (-not (Test-Path 'compose.yaml')) {
        throw 'Run from the RevertOps project.'
    }

    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

    # Configure adapter mode.
    $env:REVERTOPS_ADAPTER_MODE = $Mode

    # Select the appropriate persistent database.
    if (-not $DatabaseUrl) {
        if ($Mode -eq 'real') {
            $dbName = 'revertops-live.db'
        } else {
            $dbName = 'revertops-fake.db'
        }

        $dbPath = Join-Path $PSScriptRoot $dbName

        # Prevent accidental creation of an empty live database.
        if (
            $Mode -eq 'real' -and
            -not (Test-Path -LiteralPath $dbPath -PathType Leaf) -and
            -not $InitializeDatabase
        ) {
            throw "Live database not found: $dbPath. Use -InitializeDatabase only for a new installation."
        }

        $dbPath = $dbPath.Replace('\', '/')
        $DatabaseUrl = "sqlite:///$dbPath"

        Write-Host "[RevertOps] Database: $dbPath" -ForegroundColor Cyan
    } else {
        Write-Host "[RevertOps] Using custom database URL."
    }

    $env:REVERTOPS_DATABASE_URL = $DatabaseUrl

    Write-Host "[RevertOps] Adapter: $Mode" -ForegroundColor Green

    # Install Python dependencies if requested.
    if ($Install) {
        if (-not (Test-Path $python)) {
            # Detect an available Python launcher.
            $pythonCommand = $null

            foreach ($candidate in @('py', 'python')) {
                if (-not (Get-Command $candidate -ErrorAction SilentlyContinue)) {
                    continue
                }

                & $candidate -c "import sys; print(sys.version)"

                if ($LASTEXITCODE -eq 0) {
                    $pythonCommand = $candidate
                    break
                }
            }

            if (-not $pythonCommand) {
                throw 'No working Python installation found.'
            }

            & $pythonCommand -m venv .venv

            if ($LASTEXITCODE -ne 0) {
                throw 'Could not create Python virtual environment.'
            }
        }

        & $python -m pip install -r backend/requirements-lock-windows.txt

        if ($LASTEXITCODE -ne 0) {
            throw 'Python dependency installation failed.'
        }
    }

    if (-not (Test-Path $python)) {
        throw 'Python environment missing. Run with -Install first.'
    }

    # Start Docker NETCONF devices in real mode.
    if ($Mode -eq 'real') {
        docker compose up -d

        if ($LASTEXITCODE -ne 0) {
            throw 'Docker lab failed to start. Check Docker Desktop.'
        }

        docker compose ps

        if ($LASTEXITCODE -ne 0) {
            throw 'Docker lab status check failed.'
        }
    }

    # Configure FastAPI startup.
    $uvicornArgs = @(
        '-m',
        'uvicorn',
        'app.main:app',
        '--app-dir',
        'backend',
        '--host',
        '127.0.0.1',
        '--port',
        '8000',
        '--workers',
        '1'
    )

    # Load environment configuration if available.
    if (Test-Path '.env') {
        $uvicornArgs += @('--env-file', '.env')
    }

    Write-Host "Starting RevertOps adapter mode: $Mode (one worker)."

    & $python @uvicornArgs

    if ($LASTEXITCODE -ne 0) {
        throw 'Backend exited with an error.'
    }
} finally {
    Pop-Location
}
