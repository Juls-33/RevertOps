"""Live failure/recovery test, only for the isolated RevertOps Docker lab.

Run with no other configuration writers. This test deliberately bypasses typed
input validation for ONE RPC; never expose that capability through the API.
"""
from copy import deepcopy
from pathlib import Path
import sys
from uuid import uuid4

from dotenv import load_dotenv
from ncclient.operations.rpc import RPCError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
load_dotenv(ROOT / '.env')
from app.services.adapter import AdapterRpcError
from app.services.netconf_client import (
    RealNetconfAdapter,
    _device_from_xml,
    _normalize  
)

INVALID_EDIT = '''<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <device xmlns="urn:revertops:lab">
    <interface><name>Loopback100</name><prefix-length>99</prefix-length></interface>
  </device>
</config>'''


def check(condition, message):
    if not condition:
        raise RuntimeError(message)
    print('[PASS]', message, flush=True)


def run():
    adapter = RealNetconfAdapter()

    def read(device_id):
        with adapter.session(device_id) as session:
            return session.read_managed()

    peers = {d: read(d) for d in ('r2', 'r3')}
    with adapter.session('r1') as s:
        s.lock_running()
        snapshot = s.read_running_xml()
        baseline = _normalize(_device_from_xml(snapshot))
        if not {'eth1', 'eth2'} <= baseline.keys() or 'Loopback100' in baseline or not baseline['eth2']['enabled']:
            raise RuntimeError('Expected initial lab state; no edits attempted')
        check(s.verify(baseline), 'R1 snapshot captured and verified')
        expected = deepcopy(baseline)
        description = 'RevertOps RPC recovery ' + uuid4().hex[:12]
        # Restore even if the test fails unexpectedly after a write attempt.
        try:
            s.apply({'type': 'set_description', 'interface': 'eth1', 'description': description})
            expected['eth1']['description'] = description
            check(s.verify(expected), 'Operation 1: description changed')
            s.apply({'type': 'set_loopback', 'interface': 'Loopback100', 'ipv4': '10.255.0.1', 'prefix_length': 32}, 2)
            expected['Loopback100'] = dict(description=None, enabled=True, ipv4='10.255.0.1', prefix_length=32)
            check(s.verify(expected), 'Operation 2: Loopback100 created')
            # Test-only seam: use the adapter's RPC wrapper so the error is
            # mapped to AdapterRpcError exactly as normal adapter RPCs are.
            # The public apply() would reject 99 locally before sending it.
            s._require_lock()
            try:
                s._call('edit_config', target='running', config=INVALID_EDIT,
                        default_operation='merge', error_option='rollback-on-error')
            except AdapterRpcError as exc:
                cause = exc.__cause__
                if not isinstance(cause, RPCError):
                    raise RuntimeError('Expected a server rpc-error, not a transport or client error') from exc
                print('[PASS] Operation 3: genuine server RPC rejection', flush=True)
                print('[RPC ERROR]', cause.tag, str(cause), flush=True)
                check(s.verify(expected), 'Earlier successful edits remain after rejected RPC')
                print('[RECOVERY] Restoring pre-change snapshot after RPC rejection', flush=True)
            else:
                raise RuntimeError('Invalid prefix unexpectedly accepted; test failed')
        finally:
            try:
                s.restore_managed(snapshot)
                check(s.verify(baseline), 'R1 restored to pre-change snapshot; loopback removed')
            except Exception:
                print('[FAIL] Restoration could not be verified; inspect R1 before further tests', file=sys.stderr, flush=True)
                raise
        # The session context manager also attempts unlock on exceptions.
        s.unlock_running()

    check(read('r1') == baseline, 'Fresh NETCONF session confirms restored R1')
    for d, initial in peers.items():
        check(read(d) == initial, f'{d.upper()} unchanged')
    print('[PASS] RPC failure and recovery validation complete', flush=True)


if __name__ == '__main__':
    run()