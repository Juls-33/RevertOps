"""Read-only smoke check for the three local lab endpoints. Not a rollback test."""
import os
from dotenv import load_dotenv
from ncclient import manager
load_dotenv()
failed = False
for port in (1830, 1831, 1832):
    try:
        with manager.connect(host='127.0.0.1', port=port,
                             username=os.getenv('NETCONF_USER', 'admin'),
                             password=os.getenv('NETCONF_PASSWORD', 'admin'),
                             hostkey_verify=False, allow_agent=False, look_for_keys=False,
                             timeout=15) as session:
            print(f'\nR{port-1829} connected')
            print('\n'.join(map(str, session.server_capabilities)))
            print(session.get_config(source='running', filter=('subtree', '<device xmlns="urn:revertops:lab"/>')).data_xml)
    except Exception as exc:
        failed = True
        print(f'Port {port} failed: {type(exc).__name__}: {exc}')
raise SystemExit(int(failed))
