import os
from copy import deepcopy

from dotenv import load_dotenv
from lxml import etree
from ncclient import manager

load_dotenv()

LAB = "urn:revertops:lab"
NC = "urn:ietf:params:xml:ns:netconf:base:1.0"

def tag(name):
    return f"{{{LAB}}}{name}"

def read_device(session):
    response = session.get_config(
        source="running",
        filter=("subtree",f'<device xmlns="{LAB}"/>')
    )
    
    device = response.data.find(tag("device"))
    
    if device is None:
        raise RuntimeError("Managed configuration not found")
    
    return device

def normalize(device):
    return{
        iface.findtext(tag("name")):{
            "description": iface.findtext(tag("description")),
            "enabled": iface.findtext(tag("enabled")) in ("true", "1"),
            "ipv4": iface.findtext(tag("ipv4")),
            "prefix_length": iface.findtext(tag("prefix-length"))
        }
        for iface in device.findall(tag("interface"))
    }
    
def config_wrapper(device):
    config = etree.Element(f"{{{NC}}}config")
    config.append(deepcopy(device))
    return etree.tostring(config, encoding="unicode")

with manager.connect(
    host="127.0.0.1",
    port=1830,
    username=os.getenv("NETCONF_USER", "admin"),
    password=os.getenv("NETCONF_PASSWORD", "admin"),
    hostkey_verify=False,
    allow_agent=False,
    look_for_keys=False,
    timeout=15
) as session:

    print("[PASS] Connected to R1")

    if not any(
        "writable-running" in str(cap)
        for cap in session.server_capabilities
    ):
        raise RuntimeError("Writable-running not supported")

    session.lock(target="running")

    try:
        original = deepcopy(read_device(session))
        before = normalize(original)

        print("[BACKUP]", before)

        # Construct the configuration change.
        device = etree.Element(tag("device"))
        interface = etree.SubElement(device, tag("interface"))

        etree.SubElement(interface, tag("name")).text = "eth1"
        etree.SubElement(interface, tag("description")).text = (
            "RevertOps rollback test"
        )

        try:
            session.edit_config(
                target="running",
                config=config_wrapper(device),
                default_operation="merge"
            )

            modified = normalize(read_device(session))

            assert modified["eth1"]["description"] == (
                "RevertOps rollback test"
            )

            print("[PASS] Configuration modified")
            print("[MODIFIED]", modified)

        finally:
            # Restore only the managed configuration subtree.
            restore = deepcopy(original)
            restore.set(f"{{{NC}}}operation", "replace")

            session.edit_config(
                target="running",
                config=config_wrapper(restore),
                default_operation="none"
            )

            restored = normalize(read_device(session))

            if restored != before:
                raise RuntimeError("Rollback verification failed")

            print("[PASS] Original configuration restored")
            print("[RESTORED]", restored)

    finally:
        session.unlock(target="running")
