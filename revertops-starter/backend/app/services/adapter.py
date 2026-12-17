"""
A FAKE NETCONF adapter used for testing.

Instead of talking to a real router, it keeps the "device" in memory (a Python
dict). It can also be told to fail on purpose (lock fails, read fails, etc.)
so you can test how the rest of the app handles errors and rollbacks.
"""

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any
from lxml import etree

# XML namespace for our lab's config. Namespaces stop tag names from
# clashing with other XML vocabularies.
LAB_NS = "urn:revertops:lab"
# lxml uses this mapping when building XML. Key None means "default namespace",
# so tags don't need a prefix like <lab:interface>.
NSMAP = {None: LAB_NS}


# ---------------------------------------------------------------------------
# ERRORS
# A small family of exceptions so callers can catch "any adapter problem"
# (AdapterError) or a specific kind (lock vs. RPC).
# ---------------------------------------------------------------------------
class AdapterError(Exception):
    """Base exception for NETCONF adapter errors."""


class AdapterLockError(AdapterError):
    """Raised when locking or unlocking the running datastore fails."""


class AdapterRpcError(AdapterError):
    """Raised when a NETCONF read, edit, restore, or verification RPC fails."""


# ---------------------------------------------------------------------------
# FAKE DEVICE STATE
# Everything a pretend router "remembers", plus switches for simulating failures.
# ---------------------------------------------------------------------------
@dataclass
class FakeDeviceState:
    device_id: str

    # The router's interfaces. default_factory builds a fresh dict for every
    # device (a plain default would be shared between all devices - a classic
    # Python bug).
    interfaces: dict[str, dict[str, Any]] = field(
        default_factory=lambda: {
            "eth1": {"description": "Uplink to core", "enabled": True, "ipv4": None, "prefix_length": None},
            "eth2": {"description": "Downlink segment", "enabled": True, "ipv4": None, "prefix_length": None},
            "Loopback100": {"description": "Lab loopback", "enabled": True, "ipv4": None, "prefix_length": None},
        }
    )

    # Is the config currently locked? (Real devices lock the config so two
    # people can't edit it at once.)
    locked: bool = False

    # --- Failure switches: set these to True in tests to simulate problems ---
    fail_lock: bool = False
    fail_unlock: bool = False
    fail_read: bool = False
    # Which operation number should fail (e.g. 2 = fail on the second one).
    # None means no operation fails.
    fail_apply_at_op_index: int | None = None
    fail_restore: bool = False
    # Force verify() to return True/False regardless of the real state.
    # None means "do a real comparison".
    verify_result_override: bool | None = None


# ---------------------------------------------------------------------------
# FAKE SESSION
# Mimics one open connection to a device. All the actions you'd do on a real
# NETCONF session are here: lock, read, apply, restore, verify.
# ---------------------------------------------------------------------------
class FakeNetconfSession:
    def __init__(self, state: FakeDeviceState) -> None:
        self._state = state
        # NETCONF capabilities this "device" claims to support.
        self.capabilities: list[str] = ["urn:ietf:params:netconf:capability:writable-running:1.0"]

    def lock_running(self) -> None:
        """Lock the running config so nobody else edits it meanwhile."""
        if self._state.fail_lock:
            raise AdapterLockError(f"Failed to lock running datastore on {self._state.device_id}")
        self._state.locked = True

    def unlock_running(self) -> None:
        """Release the lock."""
        if self._state.fail_unlock:
            raise AdapterLockError(f"Failed to unlock running datastore on {self._state.device_id}")
        self._state.locked = False

    def read_running_xml(self) -> str:
        """Return the device's current config as an XML string (used for snapshots)."""
        if self._state.fail_read:
            raise AdapterRpcError(f"Failed to read running XML on {self._state.device_id}")

        # Build the XML tree: <config><managed-interfaces><interface>...
        root = etree.Element("config", nsmap=NSMAP)
        managed = etree.SubElement(root, "managed-interfaces")

        # sorted() keeps interface order stable, so the same config always
        # produces the same XML (important for checksums).
        for iface_name, cfg in sorted(self._state.interfaces.items()):
            iface_el = etree.SubElement(managed, "interface")
            etree.SubElement(iface_el, "name").text = iface_name

            # Only write a description tag if one exists
            if cfg.get("description") is not None:
                etree.SubElement(iface_el, "description").text = str(cfg["description"])

            # XML has no booleans, so write the strings "true"/"false"
            etree.SubElement(iface_el, "enabled").text = "true" if bool(cfg.get("enabled", True)) else "false"

            # Only write the IP block if BOTH address and prefix are set
            if cfg.get("ipv4") is not None and cfg.get("prefix_length") is not None:
                ip_el = etree.SubElement(iface_el, "ipv4")
                etree.SubElement(ip_el, "address").text = str(cfg["ipv4"])
                etree.SubElement(ip_el, "prefix-length").text = str(cfg["prefix_length"])

        # Convert the tree to a readable, indented string
        return etree.tostring(root, encoding="unicode", pretty_print=True)

    def read_managed(self) -> dict[str, dict[str, Any]]:
        """Return the managed interfaces as a clean Python dict (easy to compare)."""
        if self._state.fail_read:
            raise AdapterRpcError(f"Failed to read managed state on {self._state.device_id}")

        # Copy each interface into a consistent shape so comparisons are reliable
        # (e.g. "enabled" is always a real bool).
        normalized: dict[str, dict[str, Any]] = {}
        for name, cfg in self._state.interfaces.items():
            normalized[name] = {
                "description": cfg.get("description"),
                "enabled": bool(cfg.get("enabled", True)),
                "ipv4": cfg.get("ipv4"),
                "prefix_length": cfg.get("prefix_length"),
            }
        return normalized

    def apply(self, operation: dict[str, Any], step_index: int = 1) -> None:
        """Apply ONE change operation to the fake device."""
        # Simulated failure: blow up if this is the step we were told to break
        if self._state.fail_apply_at_op_index == step_index:
            raise AdapterRpcError(f"Operation {step_index} failed on {self._state.device_id}")

        op_type = operation["type"]
        iface = operation["interface"]

        # Can't configure an interface the device doesn't have
        if iface not in self._state.interfaces:
            raise AdapterRpcError(f"Interface {iface} not found in managed state")

        # Do what the operation type says (same three types as the Pydantic models)
        if op_type == "set_description":
            self._state.interfaces[iface]["description"] = operation["description"]
        elif op_type == "set_loopback":
            self._state.interfaces[iface]["ipv4"] = operation["ipv4"]
            self._state.interfaces[iface]["prefix_length"] = operation["prefix_length"]
        elif op_type == "set_enabled":
            self._state.interfaces[iface]["enabled"] = bool(operation["enabled"])
        else:
            raise AdapterRpcError(f"Unsupported operation type: {op_type}")

    # Drop-in replacement for the method inside FakeNetconfSession
    # (indentation kept so it pastes straight into the class).

    def restore_managed(self, snapshot_xml: str) -> None:
        """ROLLBACK: put the device back to what a saved XML snapshot says."""
        # Simulated failure switch, used by tests to check error handling
        if self._state.fail_restore:
            raise AdapterRpcError(f"Failed to restore managed subtree on {self._state.device_id}")

        # Step 1: turn the snapshot text back into an XML tree.
        # If the text isn't valid XML, report it as an adapter error instead of
        # letting a raw lxml exception escape.
        try:
            root = etree.fromstring(snapshot_xml.encode("utf-8"))
        except etree.XMLSyntaxError as exc:
            raise AdapterRpcError("Invalid snapshot XML") from exc

        # Step 2: find every <interface> node.
        # The snapshot XML declares a default namespace, so once it's parsed
        # every tag lives in LAB_NS. xpath needs a prefix for that namespace,
        # so we map "lab" -> LAB_NS and write "lab:" in front of each tag name.
        ns = {"lab": LAB_NS}
        iface_nodes = root.xpath(".//lab:managed-interfaces/lab:interface", namespaces=ns)

        # Remember WHICH style matched, because the tag lookups below must use
        # the same style (with "lab:" prefixes or without).
        has_ns = bool(iface_nodes)

        # Fallback: if nothing matched, try plain tags with no namespace
        # (e.g. a hand-written snapshot that doesn't declare one).
        if not iface_nodes:
            iface_nodes = root.xpath(".//managed-interfaces/interface")

        def _text(parent: etree._Element, path: str) -> str | None:
            """Read the text of a child tag, using the namespace style that matched."""
            if not has_ns:
                # No namespace: plain lookup, e.g. "ipv4/address"
                return parent.findtext(path)
            # Namespaced: put "lab:" before every part of the path, so
            # "ipv4/address" becomes "lab:ipv4/lab:address"
            ns_path = "/".join(f"lab:{part}" for part in path.split("/"))
            return parent.findtext(ns_path, namespaces=ns)

        # Step 3: rebuild the interfaces dict from the XML, one node at a time
        restored: dict[str, dict[str, Any]] = {}
        for node in iface_nodes:
            name_text = _text(node, "name")
            if not name_text:
                continue  # skip any interface that has no name
            desc_text = _text(node, "description")
            # A missing <enabled> tag is treated as "true"
            enabled_text = (_text(node, "enabled") or "true").strip().lower()
            addr_text = _text(node, "ipv4/address")
            prefix_text = _text(node, "ipv4/prefix-length")
            restored[name_text.strip()] = {
                "description": desc_text,
                "enabled": enabled_text == "true",  # "true" -> True, anything else -> False
                "ipv4": addr_text.strip() if addr_text else None,
                # XML text is always a string, so convert the prefix back to an int
                "prefix_length": int(prefix_text) if prefix_text else None,
            }

        # Step 4: replace the device's interfaces with the restored version.
        # This overwrites the whole dict, so any interface missing from the
        # snapshot is removed from the device.
        self._state.interfaces = restored

    def verify(self, expected_managed: dict[str, dict[str, Any]]) -> bool:
        """Check the device now matches what we expect (used to confirm a rollback worked)."""
        # Tests can force the answer
        if self._state.verify_result_override is not None:
            return self._state.verify_result_override
        # Otherwise compare the real current state with the expected one
        current = self.read_managed()
        return current == expected_managed


# ---------------------------------------------------------------------------
# FAKE ADAPTER
# The entry point: hands out sessions for devices. Think of it as a tiny
# "device manager" holding the state of several pretend routers.
# ---------------------------------------------------------------------------
class FakeNetconfAdapter:
    def __init__(self, states: dict[str, FakeDeviceState] | None = None) -> None:
        # Use the states passed in (handy for tests), otherwise start with
        # three default routers: r1, r2, r3.
        self._states: dict[str, FakeDeviceState] = states if states is not None else {
            "r1": FakeDeviceState(device_id="r1"),
            "r2": FakeDeviceState(device_id="r2"),
            "r3": FakeDeviceState(device_id="r3"),
        }

    def get_state(self, device_id: str) -> FakeDeviceState:
        """Get a device's state, creating a fresh default one if it's unknown."""
        if device_id not in self._states:
            self._states[device_id] = FakeDeviceState(device_id=device_id)
        return self._states[device_id]

    @contextmanager
    def session(self, device_id: str):
        """
        Use it like:  with adapter.session("r1") as s: ...
        Mimics opening a connection to the device. (A real adapter would
        also close the connection when the `with` block ends.)
        """
        state = self.get_state(device_id)
        yield FakeNetconfSession(state)
