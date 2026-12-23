# RevertOps

A DEVASC (IT26210) project for centralized NETCONF configuration management, pre-change snapshots, verified automated rollback, transaction auditing, and Webex incident notifications. Built with React, Tailwind CSS, FastAPI, SQLite, ncclient, Docker Compose, and Jenkins.

**Scope:** isolated virtual configuration laboratory only. The three devices are independent simulated NETCONF datastores (not packet-forwarding routers). Never connect this prototype to production equipment. Authentication and production-grade SSH identity verification are outside the current scope.

## Requirements

- Git, Python 3.10+ (3.12 recommended), Node.js 22.12+ or a compatible LTS release.
- Docker Desktop with WSL 2 on Windows, or Docker Engine with Compose on Linux.
- PowerShell for the optional Windows launch scripts.
- Jenkins and a privately configured Webex bot/space are required for the corresponding CI and incident delivery tests, not for core local testing.

Clone the repository, then work inside `revertops-starter/` (the directory containing `compose.yaml`, `backend/`, and `frontend/`). Read the [API contract](docs/API_CONTRACT.md), [team guide](docs/TEAM_GUIDE.md), and [backlog](docs/BACKLOG.md).

## Quick start (Windows)

First installation, in two separate PowerShell terminals from `revertops-starter/`:

```powershell
# Terminal 1: create the Python environment, install dependencies, start the lab and API
Download docker desktop app
.\start-backend.ps1 -InitializeDatabase
.\start-backend.ps1 -Install
#After initial setup
.\start-backend.ps1
```

```powershell
# Terminal 2: install locked frontend dependencies and start the UI
.\start-frontend.ps1 -Install
#After initial setup
.\start-frontend.ps1
```

On subsequent runs, omit `-Install`. Start Docker Desktop before running the backend. If local policy prevents running scripts, use the manual steps below or run a new PowerShell process with `-ExecutionPolicy Bypass -File .\start-backend.ps1` (process-local policy only). The script starts the lab without resetting device configuration. It does not stop other existing servers; close any earlier backend/frontend instances first.

Open <http://localhost:5173> and <http://127.0.0.1:8000/docs>. The top bar should show **Live NETCONF**. If the browser previously saved sample mode, switch it off. The top bar shows whether the frontend is using sample data, the fake backend, the real adapter, or an unavailable API. Live NETCONF identifies adapter selection, not proof that each device is reachable; use the dashboard's individual status checks.

The launch scripts default to separate project-root `revertops-live.db` and `revertops-fake.db` files, preserving the previously documented live database location. To select an existing database intentionally, pass `-DatabaseUrl 'sqlite:///./your-file.db'`. Do not reuse a live database in fake mode. Direct Uvicorn launches without an explicit database URL use separate mode-specific files under `backend/`. Existing `revertops.db` files are not migrated or deleted automatically.

## Manual setup (Windows)

```powershell
# From revertops-starter/
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
docker compose up -d
docker compose ps
$env:REVERTOPS_ADAPTER_MODE = 'real'
$env:REVERTOPS_DATABASE_URL = 'sqlite:///./revertops-live.db'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --workers 1
```

If using an ignored `.env` file, append `--env-file .env` to the Uvicorn command. In another terminal:

```powershell
cd frontend
npm ci
$env:VITE_USE_MOCK = 'false'
npm run dev
```

On Linux/macOS use `python3 -m venv .venv`, `.venv/bin/python` and `export NAME=value` in place of Windows-specific commands. Use one Uvicorn worker because per-device transaction locks are in-process. Do not expose the API outside localhost. For frontend development without Docker, use `start-backend.ps1 -Mode fake` or select the sample-data toggle. Fake and real histories must be kept separate.

## Lab verification

The real adapter targets fixed loopback endpoints R1/R2/R3 on ports 1830/1831/1832. Inventory metadata is synchronized to these endpoints; changing arbitrary host/port environment variables does not redirect the lab adapter. Run the read-only probe after the containers finish initializing:

```powershell
.\.venv\Scripts\python.exe scripts/probe_lab.py
```

The dashboard actively checks all three devices while Overview or Devices is open. Checks run roughly every five seconds when no previous check is in flight; a slow device may extend the interval. A failed API check is **Unknown**, while a backend-reported NETCONF failure is **Unreachable**. Test recovery by stopping and starting R2 without navigating to its detail drawer. Do not run destructive or state-changing lab scripts concurrently with UI transactions. `docker compose down` removes containers and may reset their ephemeral configuration on the next startup; retain evidence and stop safely instead of resetting unnecessarily.

## Automated tests

From `revertops-starter/`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
cd frontend
node --test tests/reliability.test.mjs
npm run build
```

Pytest forces a temporary database, fake adapter and disabled Webex delivery, regardless of the parent process's live settings. Its fixtures clear only the temporary database. Frontend API tests use stub HTTP responses, not live NETCONF. Production build and independent live tests are separate acceptance steps. Keep test outputs as evidence; do not confuse mock/stub results with live device or Webex evidence.

## Webex incident delivery

Copy `.env.example` to an ignored `.env` only when necessary, and set `WEBEX_NOTIFICATIONS_ENABLED=true` with a private `WEBEX_BOT_TOKEN` and `WEBEX_ROOM_ID` (or `WEBEX_WEBHOOK_URL`). The startup script uses `--env-file .env` if the file exists. Explicit process environment variables take precedence; restart the backend after changing them. Never commit real credentials, raw production configuration, or database files.

Successful transactions do not send incident messages. When enabled, ROLLED_BACK, UNRESOLVED and FAILED_NO_CHANGE outcomes are eligible. Delivery is tracked independently of the configuration outcome. A timeout in the browser does not prove that the backend stopped; review transaction history and device state before retrying. If recovery is unresolved, inspect the device before further changes.

## Collaboration

Create a focused feature/fix branch from the latest `main`, link the issue, test, and open a PR targeting `main`. Coordinate changes to shared modules with teammates and review before merging. Do not push actual credentials, private configuration, generated dependencies, database files, or one-off patch scripts. The Jenkins owner configures and validates the pipeline independently. See [AGENTS.md](AGENTS.md).

## Project boundaries

The three operations are eth1 description modification, Loopback100 IPv4 configuration, and eth2 administrative state modification. The maintenance policy requires eth2 to remain enabled. Configuration changes use writable-running, a durable pre-change snapshot, and verification; failures after writes trigger managed-subtree restoration and readback verification. Unverified recovery is recorded as UNRESOLVED. The application is single-device-per-transaction; traffic forwarding, production deployment, external CLI attribution, and enterprise authentication are outside the current scope. See [references](docs/references.md).

## Validated Development Environment

RevertOps was developed and validated using the following software versions:

- Python 3.10.6
- Node.js 24.19.0
- npm 11.17.0
- Docker Engine 29.10.1
- Docker Compose 5.8.1
- Git 2.56.1

The backend dependencies for the validated Windows environment are recorded in `backend/requirements-lock-windows.txt`. General cross-platform dependency requirements are maintained separately in `backend/requirements.txt`.

Frontend dependencies are installed using `npm ci` to maintain consistency with the committed `package-lock.json`.

The virtual NETCONF laboratory uses a digest-pinned notconf container image to maintain a consistent laboratory environment across installations.

These versions represent the validated development environment and are not necessarily the minimum supported software versions.
Test Update