"""Regression checks for Package 1; no live NETCONF server is required."""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import default_database_path, engine
from app.main import app
from app.services.adapter import FakeNetconfAdapter, AdapterRpcError
from app.services.netconf_client import RealNetconfAdapter, WRITABLE


def test_mode_specific_default_databases():
    assert Path(default_database_path('fake')).name == 'revertops-fake.db'
    assert Path(default_database_path('real')).name == 'revertops-live.db'
    assert default_database_path('fake') != default_database_path('real')


def test_unit_test_environment_isolated(request):
    assert Path(engine.url.database).resolve() == Path(os.environ["REVERTOPS_DATABASE_URL"].removeprefix("sqlite:///")).resolve()
    assert os.environ['REVERTOPS_ADAPTER_MODE'] == 'fake'
    assert os.environ['WEBEX_ENABLED'] == 'false'
    assert os.environ['WEBEX_NOTIFICATIONS_ENABLED'] == 'false'
    assert os.environ['WEBEX_WEBHOOK_URL'] == ''
    assert os.environ['WEBEX_BOT_TOKEN'] == ''


def test_health_identifies_real_mode_without_live_connection(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, 'adapter_mode', 'real')
    assert TestClient(app).get('/api/health').json()['adapter_mode'] == 'real'


def test_cleanup_preserves_primary_exception_without_add_note():
    class LegacyError(AdapterRpcError):
        add_note = None  # emulate Python 3.10 exception interface

    class FailingCleanup:
        server_capabilities = [WRITABLE]
        def lock(self, **kwargs):
            pass
        def unlock(self, **kwargs):
            raise RuntimeError('unlock failed')
        def close_session(self):
            raise RuntimeError('close failed')

    adapter = RealNetconfAdapter(connector=lambda **kwargs: FailingCleanup())
    original = LegacyError('primary RPC failure')
    with pytest.raises(LegacyError) as caught:
        with adapter.session('r1') as session:
            session.lock_running()
            raise original
    assert caught.value is original


def test_inventory_matches_real_adapter_endpoints(monkeypatch):
    from app.database import Base, SessionLocal
    from app.main import seed_devices
    from app.models import Device
    from app.services.netconf_client import LAB_ENDPOINTS
    Base.metadata.create_all(bind=engine)
    monkeypatch.setenv('REVERTOPS_R1_HOST', 'not-the-lab')
    with SessionLocal() as db:
        seed_devices(db)
        row = db.get(Device, 'r1')
        row.host, row.port = 'stale-host', 9999
        db.commit()
        seed_devices(db)
        assert (row.host, row.port) == (LAB_ENDPOINTS['r1'].host, LAB_ENDPOINTS['r1'].port)
