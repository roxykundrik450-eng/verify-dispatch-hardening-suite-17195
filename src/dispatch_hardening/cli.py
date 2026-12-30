"""Command line smoke path for the solve container.

The entrypoint seeds a small board from the fixture generator, signs
in a dispatcher, assigns the first shipment, pulls the manifest and
prints the reconciliation totals. It doubles as a wiring check that
every module in the package imports and cooperates offline.
"""

import json
import secrets

from .fixtures import driver_roster, synthetic_shipments
from .route_planner import route_estimate
from .service import DispatchService


def parse_args(argv):
    """Parse the small flag set the smoke path understands."""
    options = {"count": 4, "seed": 17195, "format": "json"}
    args = list(argv or [])
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--count" and index + 1 < len(args):
            options["count"] = int(args[index + 1])
            index += 2
        elif arg == "--seed" and index + 1 < len(args):
            options["seed"] = int(args[index + 1])
            index += 2
        elif arg == "--format" and index + 1 < len(args):
            options["format"] = args[index + 1]
            index += 2
        elif arg in ("--help", "-h"):
            options["format"] = "help"
            index += 1
        else:
            index += 1
    return options


def build_demo_service(seed=17195, count=4):
    """Seed a service with staff and shipments for the smoke path."""
    service = DispatchService()
    dispatcher_password = secrets.token_hex(12)
    service.register_user("dispatcher-1", "dispatcher",
                          dispatcher_password)
    for driver_id in driver_roster():
        service.register_user(driver_id, "driver", secrets.token_hex(12))
    token = service.login("dispatcher-1", dispatcher_password)
    rows = synthetic_shipments(seed=seed, count=count)
    for row in rows:
        service.create_shipment(token, **row)
    if rows:
        service.assign(token, rows[0]["shipment_id"], driver_roster()[0])
    return service, token, rows


def demo_summary(seed=17195, count=4):
    """Run the smoke path and return its summary dictionary."""
    service, token, rows = build_demo_service(seed=seed, count=count)
    manifest = service.export_manifest(token)
    estimate = route_estimate(rows)
    return {
        "totals": manifest["totals"],
        "rows": len(manifest["rows"]),
        "route_stops": estimate["stops"],
        "route_distance_km": estimate["distance_km"],
        "audit_entries": len(service.audit_log(token)),
    }


def render_text(summary):
    """Render a smoke summary as plain counter text."""
    totals = summary["totals"]
    return "\n".join([
        "shipments: %d" % totals["count"],
        "total weight kg: %s" % totals["total_weight_kg"],
        "total price cents: %d" % totals["total_price_cents"],
        "route stops: %d" % summary["route_stops"],
        "audit entries: %d" % summary["audit_entries"],
    ])


def main(argv=None):
    """Entry point used by the module runner."""
    options = parse_args(argv)
    if options["format"] == "help":
        print("usage: python3 -m dispatch_hardening "
              "[--seed N] [--count N] [--format json|text]")
        return 0
    summary = demo_summary(seed=options["seed"], count=options["count"])
    if options["format"] == "text":
        print(render_text(summary))
    else:
        print(json.dumps(summary, sort_keys=True))
    return 0
