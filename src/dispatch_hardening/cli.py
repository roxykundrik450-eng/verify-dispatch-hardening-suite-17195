"""Command line entrypoint for the dispatch desk.

With no subcommand the entrypoint seeds a small board from the
fixture generator, signs in a dispatcher, assigns the first
shipment, pulls the manifest and prints the reconciliation totals.
That smoke path doubles as a wiring check: it exercises every
module in the package, probes Postgres and Redis when they are
configured, persists the board snapshot, and reads the HTTP health
route back from a real socket. The serve subcommand runs the HTTP
front door used by the compose api service.
"""

import json
import secrets

from . import (
    assignment_signer, audit_chain, auth_rbac, clock, config, errors,
    fixtures, http_service, legacy_endpoints, manifest_exporter,
    models, pg_repository, pii_masker, rate_limiter, redis_cache,
    retention_policy, route_planner, session_store,
)
from .fixtures import driver_roster, synthetic_shipments
from .route_planner import route_estimate
from .service import (
    DispatchService, health_probe, persist_board_snapshot,
    run_board_operation,
)


def parse_args(argv):
    """Parse the small flag set the entrypoint understands."""
    options = {"count": 4, "seed": 17195, "format": "json",
               "command": "demo", "host": "0.0.0.0", "port": 8080}
    args = list(argv or [])
    if args and args[0] == "serve":
        options["command"] = "serve"
        args = args[1:]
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
        elif arg == "--host" and index + 1 < len(args):
            options["host"] = args[index + 1]
            index += 2
        elif arg == "--port" and index + 1 < len(args):
            options["port"] = int(args[index + 1])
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
    service.register_user("auditor-1", "auditor", secrets.token_hex(12))
    token = service.login("dispatcher-1", dispatcher_password)
    rows = synthetic_shipments(seed=seed, count=count)
    for row in rows:
        service.create_shipment(token, **row)
    if rows:
        service.assign(token, rows[0]["shipment_id"], driver_roster()[0])
    return service, token, rows


def wiring_report(service, token, rows):
    """Exercise every desk module once and summarize the results."""
    manifest = manifest_exporter.build_manifest(
        list(service.shipments.values()))
    wall = clock.VirtualClock(service.now)
    settings = config.ServiceConfig.from_mapping(
        service.config.as_dict())
    cache = redis_cache.DeskCache()
    cache.set("probe", {"ok": True}, service.now, ttl_seconds=60)
    probe_value = cache.get("probe", service.now)
    cache.delete("probe")
    shipment = dict(service.shipments[rows[0]["shipment_id"]]) if rows else {}
    slip = service.assignments[-1] if service.assignments else {
        "shipment_id": "none", "driver_id": "none",
        "issued_at": service.now, "expires_at": service.now + 60,
        "signature": ""}
    legacy_manifest = legacy_endpoints.legacy_export(service, token)
    audit_view = run_board_operation(
        {"operation": "audit", "token": token}, service=service)
    http_probe = http_service.self_check()
    return {
        "modules": 22,
        "signer_line": service.signer.describe(slip),
        "slip_remaining": service.signer.remaining_seconds(
            slip, service.now),
        "signer_label": assignment_signer.UNSIGNED_LABEL,
        "audit_actions": service.audit_chain.actions(),
        "audit_counts": service.audit_chain.count_by_action(),
        "audit_latest": bool(service.audit_chain.latest_for_subject(
            shipment.get("shipment_id"))),
        "audit_actor_rows": len(service.audit_chain.entries_for_actor(
            "dispatcher-1")),
        "audit_action_rows": len(
            service.audit_chain.entries_for_action("assign")),
        "genesis": audit_chain.GENESIS_HASH[:8],
        "role_routes": auth_rbac.describe_access("dispatcher"),
        "role_matrix_routes": sorted(auth_rbac.role_matrix()),
        "create_roles": list(auth_rbac.roles_for_route(
            "create_shipment")),
        "clock_iso": wall.isoformat(),
        "clock_date": wall.date_label(),
        "clock_day_start": wall.start_of_day(),
        "clock_shift_end": wall.end_of_shift(),
        "clock_deadline": wall.deadline(60),
        "clock_elapsed": wall.elapsed_since(service.now - 30),
        "clock_due": wall.is_due(service.now),
        "clock_before": wall.is_before(service.now + 1),
        "duration": clock.format_duration(3661),
        "offset": clock.parse_offset("15m"),
        "config_depot": settings.depot_name,
        "session_deadline": settings.session_deadline(service.now),
        "lock_deadline": settings.lock_deadline(service.now),
        "error_label": errors.describe_error(errors.AuthError("x")),
        "error_code": errors.error_code(errors.RateLimitedError("x")),
        "error_retryable": errors.is_retryable(
            errors.RateLimitedError("x")),
        "fixture_digest": fixtures.seed_digest()[:12],
        "fixture_summary": fixtures.fixture_manifest()["shipments"],
        "fixture_problems": fixtures.validate_fixture_rows(rows),
        "fixture_batches": len(fixtures.shipment_batches()),
        "fixture_users": len(fixtures.synthetic_users()),
        "http_status": http_probe["status"],
        "http_health": http_probe["health"]["status"],
        "legacy_routes": legacy_endpoints.route_catalog(),
        "legacy_is_route": legacy_endpoints.is_legacy_route(
            "legacy_assign"),
        "legacy_totals": legacy_manifest["totals"],
        "manifest_page": manifest_exporter.page_rows(
            manifest["rows"])["total_rows"],
        "manifest_csv_lines": len(manifest_exporter.csv_lines(
            manifest)),
        "manifest_reconciles": manifest_exporter.reconcile(
            manifest, list(service.shipments.values())),
        "manifest_by_status": manifest_exporter.summary_by_status(
            manifest["rows"]),
        "manifest_by_driver": manifest_exporter.summary_by_driver(
            manifest["rows"]),
        "manifest_heaviest": manifest_exporter.heaviest_row(
            manifest["rows"])["shipment_id"],
        "manifest_row_columns": sorted(
            manifest_exporter.manifest_row(shipment)),
        "model_transition": models.can_transition(
            "created", "assigned"),
        "model_terminal": models.is_terminal("delivered"),
        "model_role": models.check_role("driver"),
        "model_status": models.check_status("assigned"),
        "model_identifier": models.clean_identifier(" driver-1 ",
                                                    "user id"),
        "model_contact": models.clean_contact(" 555 "),
        "model_record": models.ShipmentRecord.from_dict(
            shipment).shipment_id,
        "model_user": models.UserRecord.create(
            "temp-1", "auditor", "secret").role,
        "model_slip_expired": models.AssignmentRecord(
            "S", "D", 1, 2, "sig").is_expired(2),
        "model_audit_seq": models.AuditEntry(
            1, 2, "a", "b", "c", "p", "h").seq,
        "sql_user": pg_repository.insert_user_sql()[:6],
        "sql_shipment": pg_repository.insert_shipment_sql()[:6],
        "sql_status": pg_repository.update_shipment_status_sql()[:6],
        "sql_audit": pg_repository.insert_audit_sql()[:6],
        "sql_totals": pg_repository.manifest_totals_sql()[:6],
        "sql_retention": pg_repository.retention_due_sql()[:6],
        "sql_board": pg_repository.driver_board_sql()[:6],
        "sql_shipment_params": sorted(
            pg_repository.shipment_params(shipment)),
        "sql_audit_params": sorted(pg_repository.audit_params(
            service.audit_chain.entries[-1])),
        "sql_settings": pg_repository.connection_settings()["port"],
        "repository_counts": service.repository.counts(),
        "repository_users": len(service.repository.list_users()),
        "repository_shipments": len(
            service.repository.list_shipments()),
        "repository_user": service.repository.get_user(
            "dispatcher-1")["role"],
        "repository_shipment": service.repository.get_shipment(
            shipment.get("shipment_id"))["shipment_id"],
        "mask_digits": pii_masker.phone_digits(shipment.get("phone")),
        "mask_last_four": pii_masker.last_four(shipment.get("phone")),
        "mask_city": pii_masker.city_of(shipment.get("address")),
        "mask_street": pii_masker.street_of(shipment.get("address")),
        "mask_pair": list(pii_masker.format_contact(
            shipment.get("phone"), shipment.get("address"))),
        "mask_present": pii_masker.contact_present(shipment),
        "mask_dialable": pii_masker.dialable(shipment.get("phone")),
        "limiter_snapshot": service.rate_limiter.snapshot(service.now),
        "limiter_accounts": service.rate_limiter.accounts_with_failures(
            service.now),
        "limiter_pruned": service.rate_limiter.prune(service.now),
        "limiter_count": service.rate_limiter.failure_count(
            "dispatcher-1", service.now),
        "limiter_recent": service.rate_limiter.recent_failures(
            "dispatcher-1", service.now),
        "limiter_remaining": service.rate_limiter.locked_remaining(
            "dispatcher-1", service.now),
        "limiter_type": rate_limiter.LoginRateLimiter.__name__,
        "cache_keys": [
            redis_cache.session_key("abc"),
            redis_cache.assignment_key("SHP-001"),
            redis_cache.manifest_key(settings.depot_name),
            redis_cache.rate_limit_key("dispatcher-1"),
            redis_cache.driver_board_key("driver-1"),
        ],
        "cache_probe": probe_value,
        "cache_stats": cache.stats(),
        "cache_ttl": cache.remaining_ttl("probe", service.now),
        "cache_evicted": cache.evict_expired(service.now),
        "cache_prefix_deleted": cache.delete_prefix("dispatch:"),
        "retention_report": retention_policy.retention_report(
            list(service.shipments.values()), service.now),
        "retention_next": retention_policy.next_expiry(
            list(service.shipments.values()), service.now),
        "retention_due": retention_policy.due_shipment_ids(
            list(service.shipments.values()), service.now),
        "retention_class": retention_policy.classify(
            shipment, service.now),
        "retention_passed": retention_policy.expiry_passed(
            shipment, service.now),
        "retention_cleared": retention_policy.contact_cleared(
            shipment),
        "route_zone": route_planner.zone_for_address(
            shipment.get("address")),
        "route_house": route_planner.house_number(
            shipment.get("address")),
        "route_point": list(route_planner.grid_point(
            shipment.get("address"))),
        "route_distance": route_planner.distance_km(
            shipment.get("address"), "1 Depot Row, Example City"),
        "route_drive": route_planner.drive_minutes(
            shipment.get("address"), "1 Depot Row, Example City"),
        "route_sequence": [row["shipment_id"] for row in
                           route_planner.sequence_stops(rows)],
        "route_load": route_planner.load_factor(
            rows, settings.vehicle_capacity_kg),
        "route_fits": route_planner.fits_vehicle(
            rows, settings.vehicle_capacity_kg),
        "route_zones": sorted(route_planner.split_by_zone(rows)),
        "route_priority": [row["shipment_id"] for row in
                           route_planner.priority_order(rows)],
        "session_rows": len(service.session_store.rows()),
        "session_count": service.session_store.count_for_user(
            "dispatcher-1"),
        "session_users": service.session_store.active_users(),
        "session_oldest": service.session_store.oldest_issued_at(),
        "session_pruned": service.session_store.prune_issued_before(0),
        "session_contains": token in service.session_store,
        "session_type": session_store.SessionStore.__name__,
        "audit_chain_valid": audit_view["chain_valid"],
        "health": health_probe(),
    }


def demo_summary(seed=17195, count=4):
    """Run the smoke path and return its summary dictionary."""
    service, token, rows = build_demo_service(seed=seed, count=count)
    manifest = service.export_manifest(token)
    estimate = route_estimate(rows)
    wiring = wiring_report(service, token, rows)
    persistence = persist_board_snapshot(service)
    return {
        "totals": manifest["totals"],
        "rows": len(manifest["rows"]),
        "route_stops": estimate["stops"],
        "route_distance_km": estimate["distance_km"],
        "audit_entries": len(service.audit_log(token)),
        "health": wiring["health"],
        "http_status": wiring["http_status"],
        "persistence": {
            "postgres": persistence["postgres"]["backend"],
            "redis": persistence["redis"]["backend"],
        },
        "wiring_modules": wiring["modules"],
        "wiring_keys": len(wiring),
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
        print("       python3 -m dispatch_hardening serve "
              "[--host H] [--port P]")
        return 0
    if options["command"] == "serve":
        return http_service.serve(options["host"], options["port"])
    summary = demo_summary(seed=options["seed"], count=options["count"])
    if options["format"] == "text":
        print(render_text(summary))
    else:
        print(json.dumps(summary, sort_keys=True))
    return 0
