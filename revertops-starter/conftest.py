"""Isolate the entire pytest process before application imports or DB access."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import pytest

if "app.database" in sys.modules or "app.main" in sys.modules:
    raise RuntimeError("Application imported before test isolation; aborting unsafe test run")

_temp = TemporaryDirectory(prefix="revertops-pytest-")
_db = Path(_temp.name, "test.db").resolve()
os.environ["REVERTOPS_DATABASE_URL"] = "sqlite:///" + _db.as_posix()
os.environ["REVERTOPS_ADAPTER_MODE"] = "fake"
os.environ["WEBEX_NOTIFICATIONS_ENABLED"] = "false"
os.environ["WEBEX_ENABLED"] = "false"
for _key in ("WEBEX_BOT_TOKEN", "WEBEX_ROOM_ID", "WEBEX_WEBHOOK_URL"):
    os.environ[_key] = ""

@pytest.fixture(scope="session", autouse=True)
def verify_isolated_test_environment():
    from app.database import engine
    from app.main import adapter
    from app.services.adapter import FakeNetconfAdapter
    if engine.url.get_backend_name() != "sqlite" or Path(engine.url.database).resolve() != _db:
        pytest.exit("Refusing to execute tests against a non-temporary database", returncode=1)
    if not isinstance(adapter, FakeNetconfAdapter):
        pytest.exit("Refusing to execute tests against a real NETCONF device", returncode=1)
    yield

def pytest_sessionfinish(session, exitstatus):
    module = sys.modules.get("app.database")
    if module is not None:
        module.engine.dispose()
    _temp.cleanup()
