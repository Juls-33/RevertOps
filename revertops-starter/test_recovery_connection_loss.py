
import os
import sys
import subprocess
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "backend"))

# Use the standard existing live database.
db_path = ROOT / "revertops-live.db"

if not db_path.is_file():
    raise RuntimeError("Existing live database not found.")

os.environ["REVERTOPS_ADAPTER_MODE"] = "real"
os.environ["REVERTOPS_DATABASE_URL"] = (
    f"sqlite:///{db_path.as_posix()}"
)

from app.services.netconf_client import RealNetconfSession

original_restore = RealNetconfSession.restore_managed
fault_triggered = False


def interrupted_restore(self, snapshot_xml):
    global fault_triggered

    if self.device_id == "r1" and not fault_triggered:
        fault_triggered = True

        print("\n" + "=" * 60, flush=True)
        print("RLB-05: Rollback boundary reached", flush=True)
        print("Interrupting R1 NETCONF connectivity", flush=True)

        subprocess.run(
            ["docker", "compose", "stop", "-t", "1", "r1"],
            cwd=ROOT,
            check=True
        )

        print("R1 container stopped successfully", flush=True)
        print("Attempting original restoration", flush=True)
        print("=" * 60 + "\n", flush=True)

    # Execute the actual restoration implementation.
    return original_restore(self, snapshot_xml)


RealNetconfSession.restore_managed = interrupted_restore

print("RLB-05 controlled fault injection enabled")

uvicorn.run(
    "app.main:app",
    host="127.0.0.1",
    port=8000,
    workers=1,
    env_file=".env" if (ROOT / ".env").exists() else None
)
