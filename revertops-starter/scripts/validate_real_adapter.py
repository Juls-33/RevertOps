"""Live lab test: run from project root with no concurrent writers."""
import sys
from pathlib import Path
from copy import deepcopy
from uuid import uuid4
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
load_dotenv(ROOT / '.env')
from app.services.netconf_client import RealNetconfAdapter, _device_from_xml, _normalize


def check(condition, message):
    if not condition:
        raise RuntimeError(message)
    print('[PASS]', message)


def run():
    adapter = RealNetconfAdapter()
    def read(device_id):
        with adapter.session(device_id) as session:
            return session.read_managed()
    peers = {d: read(d) for d in ('r2', 'r3')}
    with adapter.session('r1') as s:
        s.lock_running()
        try:
            snapshot = s.read_running_xml()
            baseline = _normalize(_device_from_xml(snapshot))
            if not {'eth1', 'eth2'} <= baseline.keys():
                raise RuntimeError('Missing baseline interfaces; no edits attempted')
            if 'Loopback100' in baseline or not baseline['eth2']['enabled']:
                raise RuntimeError('Expected initial lab state; no edits attempted')
            expected = deepcopy(baseline)
            description = 'RevertOps isolation ' + uuid4().hex[:12]
            try:
                s.apply({'type':'set_description','interface':'eth1','description':description})
                expected['eth1']['description'] = description
                check(s.verify(expected), 'Description changed on R1')
                for d, initial in peers.items():
                    check(read(d) == initial, f'{d.upper()} unaffected by R1 write')
                s.apply({'type':'set_loopback','interface':'Loopback100','ipv4':'10.255.0.1','prefix_length':32}, 2)
                expected['Loopback100'] = dict(description=None, enabled=True, ipv4='10.255.0.1', prefix_length=32)
                check(s.verify(expected), 'Loopback100 created on R1')
                s.apply({'type':'set_enabled','interface':'eth2','enabled':False}, 3)
                expected['eth2']['enabled'] = False
                check(s.verify(expected), 'eth2 disabled; policy violation reproduced')
                for d, initial in peers.items():
                    check(read(d) == initial, f'{d.upper()} unaffected by all three writes')
            finally:
                s.restore_managed(snapshot)
                check(s.verify(baseline), 'R1 original state restored; Loopback100 removed')
        finally:
            s.unlock_running()
    for d, initial in peers.items():
        check(read(d) == initial, f'{d.upper()} unchanged after restoration')
    print('[PASS] Live adapter validation complete')


if __name__ == '__main__':
    run()
