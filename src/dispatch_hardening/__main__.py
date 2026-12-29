"""Command line smoke entrypoint for the solve container."""

import json
import secrets
import sys

from .fixtures import synthetic_shipments
from .service import DispatchService


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    service = DispatchService()
    pw = secrets.token_hex(12)
    service.register_user("dispatcher-1", "dispatcher", pw)
    service.register_user("driver-1", "driver", secrets.token_hex(12))
    token = service.login("dispatcher-1", pw)
    for row in synthetic_shipments(count=4):
        service.create_shipment(token, **row)
    service.assign(token, "SHP-001", "driver-1")
    manifest = service.export_manifest(token)
    print(json.dumps({"totals": manifest["totals"],
                      "rows": len(manifest["rows"])}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
