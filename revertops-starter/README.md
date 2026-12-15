# RevertOps

A DEVASC (IT26210) project for centralized NETCONF configuration management, automated snapshots, verified rollback and Webex incident notifications. Built with React, Tailwind CSS, FastAPI, SQLite, ncclient, Docker Compose and Jenkins.

**Status:** planning / starter scaffold, not a working rollback product yet. The lab and dependencies must be validated on Day 1. Never connect this prototype to production equipment.

## Start here

1. Read [team guide](docs/TEAM_GUIDE.md), [API contract](docs/API_CONTRACT.md) and [backlog](docs/BACKLOG.md).
2. Install Git, VS Code, Python 3.12, Node.js 22.12+ (or compatible LTS) and Docker Desktop with WSL 2 on Windows (Docker Engine + Compose on Linux). Docker is required only for live lab tests; frontend and unit-test work can use mocks. Jenkins is needed on one integration machine only.
3. Clone the repository after the owner publishes it, then open it in VS Code. From the repository root:

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements.txt
docker compose up -d
docker compose ps
python scripts/probe_lab.py
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

In a second terminal:

```sh
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`; API docs: `http://127.0.0.1:8000/docs`. The starter UI only displays the backend health check. On macOS/Linux use `cp .env.example .env` and `source .venv/bin/activate`. Do not recreate the React scaffold. Commit the generated `package-lock.json` once, then use `npm ci`.

## Lab and tests

R1/R2/R3 map to localhost ports 1830/1831/1832 (NETCONF over SSH). Compose launches independent simulated datastores, not packet-forwarding routers. The supplied schema/seed are provisional until the network owner validates read, edit, replacement and readback. `docker compose logs` shows startup errors; retry the probe after startup. `docker compose down` removes containers and resets their ephemeral state on the next `up`. Do not reset during a test or if you need evidence.

```sh
python -m pytest backend/tests/unit -q
```

Mock tests must be separate from live NETCONF integration tests. Webex is optional locally (`WEBEX_ENABLED=false`); one owner configures a bot token and room ID privately on the demo backend. No tokens or real snapshots in Git. See [setup guide](docs/TEAM_GUIDE.md).

## Collaboration

Branch from `develop`, link an issue, implement and test a small feature, open a PR into `develop`, obtain peer review and pass CI, then merge. `main` contains reviewed releases. Each teammate owns a workstream but shares integration and testing. See [AGENTS.md](AGENTS.md) for AI coding rules.

## Project scope

Three operations: interface description, IPv4 loopback, non-management interface administrative state. Snapshot before changes; on a detected failure restore the managed subtree and independently verify it. Track unresolved failures honestly. The MVP is lab-only and single-device-per-transaction; no actual traffic forwarding, production deployment, or external CLI attribution. See [references](docs/references.md).
