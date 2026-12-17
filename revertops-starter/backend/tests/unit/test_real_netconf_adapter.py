import pytest
from lxml import etree
from app.services.adapter import AdapterError, AdapterLockError, AdapterRpcError
from app.services.netconf_client import (RealNetconfAdapter, RealNetconfSession, WRITABLE,
    LAB, NC, _normalize, _device_from_xml, _operation_xml)

BASE = f'<data xmlns="{NC}"><device xmlns="{LAB}"><interface><name>eth1</name><description>Original</description><enabled>true</enabled></interface><interface><name>eth2</name><enabled>0</enabled></interface></device></data>'

class Stub:
    server_capabilities = [WRITABLE]
    def __init__(self): self.calls = []
    def lock(self, **kw): self.calls.append(('lock', kw))
    def unlock(self, **kw): self.calls.append(('unlock', kw))
    def edit_config(self, **kw): self.calls.append(('edit', kw))
    def get_config(self, **kw):
        self.calls.append(('read', kw))
        return type('Reply', (), {'data_xml': BASE})()
    def close_session(self): self.calls.append(('close', {}))

def test_normalize():
    state = _normalize(_device_from_xml(BASE))
    assert state['eth1'] == dict(description='Original', enabled=True, ipv4=None, prefix_length=None)
    assert state['eth2']['enabled'] is False

def test_loopback_xml():
    xml = _operation_xml(dict(type='set_loopback', interface='Loopback100', ipv4='10.255.0.1', prefix_length=32))
    state = _normalize(_device_from_xml(xml))
    assert state['Loopback100']['prefix_length'] == 32
    assert state['Loopback100']['enabled'] is True

def test_description_escaped():
    xml = _operation_xml(dict(type='set_description', interface='eth1', description='A & <B>'))
    assert etree.fromstring(xml.encode()).findtext(f'{{{LAB}}}device/{{{LAB}}}interface/{{{LAB}}}description') == 'A & <B>'

@pytest.mark.parametrize('operation', [dict(type='set_enabled', interface='eth2', enabled='false'),dict(type='set_description', interface='eth1', description='x'*129),dict(type='set_loopback', interface='Loopback100', ipv4='10.0.0.1', prefix_length=33)])
def test_invalid_operations(operation):
    with pytest.raises(AdapterRpcError): _operation_xml(operation)

def test_lock_and_restore():
    stub=Stub(); s=RealNetconfSession(stub, 'r1')
    with pytest.raises(AdapterLockError): s.restore_managed(BASE)
    s.lock_running(); s.restore_managed(BASE)
    op=stub.calls[-1][1]
    assert op['default_operation']=='none'
    subtree=etree.fromstring(op['config'].encode()).find(f'{{{LAB}}}device')
    assert subtree.get(f'{{{NC}}}operation')=='replace'
    assert s.verify(_normalize(_device_from_xml(BASE)))
    s.unlock_running()

def test_session_mapping_and_cleanup():
    stub=Stub(); args={}
    def connect(**kw): args.update(kw); return stub
    a=RealNetconfAdapter(connector=connect)
    with a.session('r3') as s: s.lock_running()
    assert args['port']==1832
    assert [x[0] for x in stub.calls]==['lock','unlock','close']
    with pytest.raises(AdapterError):
        with a.session('unknown'): pass

def test_missing_subtree():
    with pytest.raises(AdapterRpcError): _device_from_xml(f'<data xmlns="{NC}"/>')

def test_missing_mandatory_leaf():
    with pytest.raises(AdapterRpcError):
        _normalize(_device_from_xml(f'<device xmlns="{LAB}"><interface><name>eth1</name></interface></device>'))
