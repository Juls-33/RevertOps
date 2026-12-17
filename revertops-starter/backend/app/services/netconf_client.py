"""Real NETCONF adapter for the isolated RevertOps Docker lab.

Implements the existing FakeNetconfAdapter session contract. Transaction policy,
backup persistence, per-device serialization and recovery decisions belong to
its caller. No implicit retries or rollback are performed here.
"""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from ipaddress import IPv4Address
import logging
import os
from typing import Any

from lxml import etree
from .adapter import AdapterError, AdapterLockError, AdapterRpcError

LAB = "urn:revertops:lab"
NC = "urn:ietf:params:xml:ns:netconf:base:1.0"
WRITABLE = "urn:ietf:params:netconf:capability:writable-running:1.0"
log = logging.getLogger(__name__)


def _tag(name):
    return f"{{{LAB}}}{name}"


def _device_from_xml(xml: str):
    try:
        root = etree.fromstring(xml.encode("utf-8"), parser=etree.XMLParser(
            resolve_entities=False, no_network=True, load_dtd=False))
        if root.getroottree().docinfo.doctype:
            raise ValueError("DOCTYPE is not supported")
        if root.tag == _tag("device"):
            return root
        if root.tag in (f"{{{NC}}}data", f"{{{NC}}}config"):
            nodes = root.findall(_tag("device"))
        elif root.tag == f"{{{NC}}}rpc-reply":
            nodes = root.findall(f"{{{NC}}}data/{_tag('device')}")
        else:
            nodes = []
        if len(nodes) != 1:
            raise ValueError("Expected exactly one managed device subtree")
        return nodes[0]
    except (etree.XMLSyntaxError, ValueError, TypeError, AttributeError) as exc:
        raise AdapterRpcError("Invalid or missing managed configuration XML") from exc


def _normalize(device):
    result = {}
    allowed = {_tag(k) for k in ('name', 'description', 'enabled', 'ipv4', 'prefix-length')}
    try:
        for interface in device:
            if interface.tag != _tag('interface'):
                raise ValueError('Unexpected device child')
            children = [c.tag for c in interface]
            if len(children) != len(set(children)) or not set(children) <= allowed:
                raise ValueError('Unexpected or duplicate leaf')
            if any(len(c) for c in interface):
                raise ValueError('Unexpected nested leaf')
            name = interface.findtext(_tag('name'))
            enabled = interface.findtext(_tag('enabled'))
            address = interface.findtext(_tag('ipv4'))
            prefix = interface.findtext(_tag('prefix-length'))
            if not name or name in result or enabled not in ('true','false','1','0'):
                raise ValueError('Missing or invalid mandatory leaf')
            if (address is None) != (prefix is None):
                raise ValueError('Incomplete IPv4 pair')
            p = int(prefix) if prefix is not None else None
            if p is not None and not 0 <= p <= 32:
                raise ValueError('Invalid prefix')
            result[name] = dict(description=interface.findtext(_tag('description')),
                enabled=enabled in ('true','1'), ipv4=str(IPv4Address(address)) if address is not None else None,
                prefix_length=p)
        return result
    except (ValueError, TypeError) as exc:
        raise AdapterRpcError('Invalid managed configuration state') from exc


def _wrap(device):
    root = etree.Element(f'{{{NC}}}config', nsmap={'nc': NC})
    root.append(deepcopy(device))
    return etree.tostring(root, encoding='unicode')


def _operation_xml(operation):
    """Construct only typed lab operations, never arbitrary client XML."""
    try:
        kind = operation['type']
        name = operation['interface']
        device = etree.Element(_tag('device'), nsmap={None: LAB})
        iface = etree.SubElement(device, _tag('interface'))
        etree.SubElement(iface, _tag('name')).text = name
        if kind == 'set_description' and name in ('eth1','eth2'):
            value = operation['description']
            if not isinstance(value, str) or not value.strip() or len(value) > 128:
                raise ValueError('Description must be 1–128 characters')
            etree.SubElement(iface, _tag('description')).text = value
        elif kind == 'set_loopback' and name == 'Loopback100':
            prefix = operation['prefix_length']
            if type(prefix) is not int or not 1 <= prefix <= 32:
                raise ValueError('Prefix must be an integer from 1 to 32')
            etree.SubElement(iface, _tag('enabled')).text = 'true'
            etree.SubElement(iface, _tag('ipv4')).text = str(IPv4Address(operation['ipv4']))
            etree.SubElement(iface, _tag('prefix-length')).text = str(prefix)
        elif kind == 'set_enabled' and name in ('eth1','eth2'):
            value = operation['enabled']
            if type(value) is not bool:
                raise ValueError('enabled must be boolean')
            etree.SubElement(iface, _tag('enabled')).text = 'true' if value else 'false'
        else:
            raise ValueError('Unsupported operation or interface')
        return _wrap(device)
    except (KeyError, ValueError, TypeError) as exc:
        raise AdapterRpcError('Invalid typed configuration operation') from exc


@dataclass(frozen=True)
class LabEndpoint:
    host: str
    port: int


LAB_ENDPOINTS = {f'r{i}': LabEndpoint('127.0.0.1', 1829+i) for i in (1,2,3)}


class RealNetconfSession:
    def __init__(self, connection, device_id):
        self._connection = connection
        self.device_id = device_id
        self.capabilities = [str(c) for c in connection.server_capabilities]
        self._locked = False

    def _call(self, method, error_type=AdapterRpcError, **kwargs):
        try:
            return getattr(self._connection, method)(**kwargs)
        except Exception as exc:
            # Avoid exposing raw XML or credentials in API/audit errors.
            tag = getattr(exc, 'tag', None)
            detail = f' ({tag})' if tag and str(tag).replace('-', '').isalnum() else ''
            raise error_type(f'{self.device_id}: {method} failed{detail}') from exc

    def lock_running(self):
        if WRITABLE not in self.capabilities:
            raise AdapterLockError(f'{self.device_id}: writable-running unavailable')
        self._call('lock', AdapterLockError, target='running')
        self._locked = True

    def unlock_running(self):
        self._call('unlock', AdapterLockError, target='running')
        self._locked = False

    def read_running_xml(self) -> str:
        response = self._call('get_config', source='running')
        return response.data_xml

    def read_managed(self) -> dict[str, dict[str, Any]]:
        return _normalize(_device_from_xml(self.read_running_xml()))

    def _require_lock(self):
        if not self._locked:
            raise AdapterLockError(f'{self.device_id}: running lock required before writes')

    def apply(self, operation: dict[str, Any], step_index: int = 1):
        self._require_lock()
        self._call('edit_config', target='running', config=_operation_xml(operation),
                   default_operation='merge')

    def restore_managed(self, snapshot_xml: str):
        self._require_lock()
        device = deepcopy(_device_from_xml(snapshot_xml))
        _normalize(device)  # Fail closed on malformed snapshot before writing.
        # Raw readback contains data, not edit directives; reject unexpected metadata.
        if any(node.attrib for node in device.iter()):
            raise AdapterRpcError('Unexpected attributes in managed snapshot')
        device.set(f'{{{NC}}}operation', 'replace')
        self._call('edit_config', target='running', config=_wrap(device),
                   default_operation='none')

    def verify(self, expected_managed: dict[str, dict[str, Any]]) -> bool:
        return self.read_managed() == expected_managed


class RealNetconfAdapter:
    def __init__(self, username=None, password=None, timeout=15, connector=None):
        self.username = username if username is not None else os.getenv('NETCONF_USER', 'admin')
        self._password = password if password is not None else os.getenv('NETCONF_PASSWORD', 'admin')
        self.timeout = timeout
        self._connector = connector

    @contextmanager
    def session(self, device_id: str):
        endpoint = LAB_ENDPOINTS.get(device_id)
        if endpoint is None:
            raise AdapterError('Unknown lab device')
        try:
            connector = self._connector
            if connector is None:
                from ncclient import manager
                connector = manager.connect
            connection = connector(host=endpoint.host, port=endpoint.port,
                username=self.username, password=self._password, hostkey_verify=False,
                allow_agent=False, look_for_keys=False, timeout=self.timeout)
        except Exception as exc:
            raise AdapterRpcError(f'{device_id}: NETCONF connection failed') from exc
        session = None
        primary = None
        try:
            session = RealNetconfSession(connection, device_id)
            yield session
        except BaseException as exc:
            primary = exc
            raise
        finally:
            cleanup = None
            if session is not None and session._locked:
                try:
                    session.unlock_running()
                except AdapterLockError as exc:
                    cleanup = exc
            try:
                connection.close_session()
            except Exception as exc:
                if cleanup is None:
                    cleanup = AdapterRpcError(f'{device_id}: NETCONF close failed')
                    cleanup.__cause__ = exc
            if cleanup is not None:
                if primary is None:
                    raise cleanup
                # Preserve the original failure but do not hide cleanup failure.
                add_note = getattr(primary, 'add_note', None)
                if callable(add_note):
                    add_note(str(cleanup))
                log.warning('%s: NETCONF cleanup also failed', device_id)
