"""Operations tests for the dispatch desk building blocks.

These tests cover the parts of the board that work the same before
and after the hardening pass: the clock, settings, record shapes,
route planning, manifest arithmetic, repository SQL shapes, cache
expiry and the seeded fixtures. They run offline on the standard
library only and never read implementation source.
"""

import unittest

from dispatch_hardening.clock import VirtualClock, format_duration, parse_offset
from dispatch_hardening.config import ServiceConfig, default_config
from dispatch_hardening.errors import (
    AuthError, ConflictError, NotFoundError, RateLimitedError,
    ValidationError, describe_error, error_code, is_retryable,
)
from dispatch_hardening.fixtures import (
    driver_roster, fixture_manifest, shipment_batches, synthetic_users,
    validate_fixture_rows,
)
from dispatch_hardening.manifest_exporter import (
    build_manifest, csv_lines, heaviest_row, page_rows, reconcile,
    summary_by_driver, summary_by_status,
)
from dispatch_hardening.models import (
    ShipmentRecord, can_transition, clean_identifier, is_terminal,
)
from dispatch_hardening.pg_repository import (
    InMemoryRepository, audit_params, connection_settings,
    driver_board_sql, insert_audit_sql, insert_shipment_sql,
    insert_user_sql, manifest_totals_sql, retention_due_sql,
    shipment_params, update_shipment_status_sql,
)
from dispatch_hardening.redis_cache import (
    DeskCache, assignment_key, driver_board_key, manifest_key,
    rate_limit_key, session_key,
)
from dispatch_hardening.retention_policy import (
    due_shipment_ids, next_expiry, retention_report,
)
from dispatch_hardening.route_planner import (
    distance_km, drive_minutes, fits_vehicle, grid_point,
    house_number, load_factor, priority_order, route_estimate,
    sequence_stops, split_by_zone, zone_for_address,
)

START = 1700000000


def sample_shipments():
    return [
        {"shipment_id": "SHP-1", "phone": "+1-555-0100-4242",
         "address": "44 Depot Row, Example City", "weight_kg": 12.5,
         "price_cents": 7300, "legal_hold": False,
         "personal_expires_at": START + 86400, "driver_id": "drv-a",
         "status": "assigned"},
        {"shipment_id": "SHP-2", "phone": "+1-555-0100-9876",
         "address": "9 Quarry Road, Example City", "weight_kg": 0.25,
         "price_cents": 199, "legal_hold": True,
         "personal_expires_at": START - 10, "driver_id": None,
         "status": "created"},
        {"shipment_id": "SHP-3", "phone": None, "address": None,
         "weight_kg": 3.0, "price_cents": 1500, "legal_hold": False,
         "personal_expires_at": None, "driver_id": "drv-a",
         "status": "delivered"},
    ]


class ClockTest(unittest.TestCase):
    def test_advance_and_deadlines(self):
        clock = VirtualClock(START)
        self.assertEqual(clock.now, START)
        self.assertEqual(clock.advance(90), START + 90)
        self.assertEqual(clock.deadline(600), START + 690)
        self.assertEqual(clock.elapsed_since(START), 90)
        self.assertTrue(clock.is_due(START + 90))
        self.assertTrue(clock.is_before(START + 91))
        self.assertFalse(clock.is_due(None))

    def test_rendering_helpers(self):
        clock = VirtualClock(START)
        self.assertTrue(clock.isoformat().endswith("Z"))
        self.assertEqual(len(clock.date_label()), 10)
        self.assertEqual(clock.start_of_day() % 86400, 0)
        self.assertEqual(clock.end_of_shift(8), START + 8 * 3600)
        self.assertEqual(format_duration(3661), "1h 01m")
        self.assertEqual(format_duration(125), "2m 05s")
        self.assertEqual(format_duration(9), "9s")
        self.assertEqual(parse_offset("15m"), 900)
        self.assertEqual(parse_offset("8h"), 28800)
        self.assertEqual(parse_offset("2d"), 172800)
        self.assertEqual(parse_offset("45"), 45)


class ConfigTest(unittest.TestCase):
    def test_defaults_match_route_card(self):
        config = default_config()
        self.assertEqual(config.session_ttl_seconds, 8 * 3600)
        self.assertEqual(config.max_failed_logins, 5)
        self.assertEqual(config.login_window_seconds, 600)
        self.assertEqual(config.login_lock_seconds, 900)
        self.assertEqual(config.session_deadline(START), START + 28800)
        self.assertEqual(config.assignment_deadline(START), START + 3600)
        self.assertEqual(config.assignment_deadline(START, 60), START + 60)
        self.assertEqual(config.lock_deadline(START), START + 900)

    def test_from_mapping_ignores_unknown_keys(self):
        config = ServiceConfig.from_mapping(
            {"depot_name": "North depot", "surprise": True})
        self.assertEqual(config.depot_name, "North depot")
        self.assertEqual(config.as_dict()["currency_code"], "USD")

    def test_invalid_settings_rejected(self):
        with self.assertRaises(ValidationError):
            ServiceConfig(session_ttl_seconds=0).validate()
        with self.assertRaises(ValidationError):
            ServiceConfig(currency_code="US").validate()
        with self.assertRaises(ValidationError):
            ServiceConfig(manifest_columns=("shipment_id",)).validate()


class ErrorShapeTest(unittest.TestCase):
    def test_labels_and_codes(self):
        self.assertEqual(describe_error(RateLimitedError("x")),
                         "sign in paused")
        self.assertEqual(error_code(AuthError("x")), "auth")
        self.assertEqual(error_code(NotFoundError("x")), "not_found")
        self.assertEqual(error_code(ConflictError("x")), "conflict")
        self.assertTrue(is_retryable(RateLimitedError("x")))
        self.assertFalse(is_retryable(AuthError("x")))
        self.assertIsInstance(ConflictError("x"), ValidationError)


class ModelTest(unittest.TestCase):
    def test_identifier_cleaning(self):
        self.assertEqual(clean_identifier("  SHP-9 ", "shipment id"),
                         "SHP-9")
        with self.assertRaises(ValidationError):
            clean_identifier("has space", "shipment id")
        with self.assertRaises(ValidationError):
            clean_identifier("", "shipment id")

    def test_status_flow(self):
        self.assertTrue(can_transition("created", "assigned"))
        self.assertTrue(can_transition("in_transit", "delivered"))
        self.assertFalse(can_transition("delivered", "created"))
        self.assertTrue(is_terminal("cancelled"))
        self.assertFalse(is_terminal("assigned"))

    def test_shipment_record_round_trip(self):
        record = ShipmentRecord.create(
            "SHP-7", " +1-555-0100-1111 ", " 2 Depot Row, Example City ",
            2.5, 900, legal_hold=True, personal_expires_at=START)
        row = record.to_dict()
        self.assertEqual(row["phone"], "+1-555-0100-1111")
        self.assertEqual(ShipmentRecord.from_dict(row).to_dict(), row)
        with self.assertRaises(ValidationError):
            ShipmentRecord.create("SHP-8", None, None, -1, 100)


class RoutePlannerTest(unittest.TestCase):
    def test_zones_and_grid(self):
        self.assertEqual(zone_for_address("9 Quarry Road, Example City"),
                         "Quarry Road")
        self.assertEqual(zone_for_address(None), "Depot Row")
        self.assertEqual(house_number("44 Depot Row, Example City"), 44)
        self.assertEqual(house_number(None), 0)
        point = grid_point("44 Depot Row, Example City")
        self.assertEqual(len(point), 2)
        self.assertGreater(
            distance_km("1 Depot Row, Example City",
                        "9 Quarry Road, Example City"), 0)
        self.assertGreater(
            drive_minutes("1 Depot Row, Example City",
                          "9 Quarry Road, Example City"), 0)

    def test_sequence_and_estimate(self):
        rows = sample_shipments()
        ordered = sequence_stops(rows)
        self.assertEqual(len(ordered), 3)
        estimate = route_estimate(rows)
        self.assertEqual(estimate["stops"], 3)
        self.assertEqual(sorted(estimate["order"]),
                         ["SHP-1", "SHP-2", "SHP-3"])
        self.assertGreaterEqual(estimate["total_minutes"],
                                estimate["drive_minutes"])

    def test_load_and_grouping(self):
        rows = sample_shipments()
        self.assertTrue(fits_vehicle(rows, 1200.0))
        self.assertFalse(fits_vehicle(rows, 10.0))
        self.assertGreater(load_factor(rows, 100.0), 0)
        grouped = split_by_zone(rows)
        self.assertIn("Depot Row", grouped)
        ranked = priority_order(rows)
        self.assertEqual(ranked[0]["shipment_id"], "SHP-2")


class ManifestArithmeticTest(unittest.TestCase):
    def test_totals_reconcile(self):
        rows = sample_shipments()
        manifest = build_manifest(rows)
        self.assertEqual(manifest["totals"]["count"], 3)
        self.assertEqual(manifest["totals"]["total_price_cents"], 8999)
        self.assertEqual(manifest["totals"]["total_weight_kg"], 15.75)
        self.assertTrue(reconcile(manifest, rows))
        self.assertEqual(summary_by_status(manifest["rows"])["assigned"], 1)
        self.assertEqual(summary_by_driver(manifest["rows"])["drv-a"], 2)
        self.assertEqual(heaviest_row(manifest["rows"])["shipment_id"],
                         "SHP-1")
        self.assertIsNone(heaviest_row([]))

    def test_paging_and_csv(self):
        manifest = build_manifest(sample_shipments())
        page = page_rows(manifest["rows"], page=2, page_size=2)
        self.assertEqual(len(page["rows"]), 1)
        self.assertEqual(page["total_rows"], 3)
        lines = csv_lines(manifest)
        self.assertEqual(len(lines), 4)
        self.assertTrue(lines[0].startswith("shipment_id,driver_id"))


class RepositoryShapeTest(unittest.TestCase):
    def test_in_memory_tables(self):
        repo = InMemoryRepository()
        repo.add_user({"user_id": "drv-a", "role": "driver",
                       "password": "x"})
        for row in sample_shipments():
            repo.add_shipment(dict(row))
        self.assertEqual(repo.counts(), {"users": 1, "shipments": 3})
        self.assertEqual(len(repo.list_users(role="driver")), 1)
        self.assertEqual(len(repo.list_shipments(driver_id="drv-a")), 2)
        snapshot = repo.snapshot()
        repo.shipments.clear()
        repo.restore(snapshot)
        self.assertEqual(repo.counts()["shipments"], 3)

    def test_sql_builders_are_parameterized(self):
        for sql in (insert_user_sql(), insert_shipment_sql(),
                    insert_audit_sql(), update_shipment_status_sql(),
                    retention_due_sql(), driver_board_sql()):
            self.assertIn("%(", sql)
        self.assertIn("SUM(price_cents)", manifest_totals_sql())
        params = shipment_params(sample_shipments()[0])
        self.assertEqual(params["shipment_id"], "SHP-1")
        entry = {"seq": 1, "at": START, "actor": "disp",
                 "action": "assign", "subject": "SHP-1",
                 "prev_hash": "0" * 64, "hash": "a" * 64}
        self.assertEqual(audit_params(entry)["seq"], 1)
        settings = connection_settings({"port": "5433"})
        self.assertEqual(settings["port"], 5433)
        self.assertEqual(settings["host"], "postgres")


class CacheTest(unittest.TestCase):
    def test_expiry_and_stats(self):
        cache = DeskCache(default_ttl=60)
        cache.set(manifest_key("Example City depot"), {"count": 3}, START)
        self.assertEqual(
            cache.get(manifest_key("Example City depot"), START + 59),
            {"count": 3})
        self.assertIsNone(
            cache.get(manifest_key("Example City depot"), START + 60))
        stats = cache.stats()
        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["misses"], 1)

    def test_keys_and_prefix_delete(self):
        self.assertTrue(session_key("abc").endswith("session:abc"))
        self.assertIn("assignment:SHP-1", assignment_key("SHP-1"))
        self.assertIn("login:disp", rate_limit_key("disp"))
        self.assertIn("board:drv-a", driver_board_key("drv-a"))
        cache = DeskCache()
        cache.set(driver_board_key("drv-a"), [1], START)
        cache.set(driver_board_key("drv-b"), [2], START)
        self.assertEqual(cache.delete_prefix("dispatch:board:"), 2)
        cache.set("dispatch:manifest:x", 1, START, ttl_seconds=10)
        self.assertEqual(cache.evict_expired(START + 11), 1)
        self.assertEqual(cache.remaining_ttl("missing", START), 0)


class FixtureAndRetentionShapeTest(unittest.TestCase):
    def test_fixture_helpers(self):
        self.assertEqual(len(synthetic_users()), 6)
        self.assertEqual(driver_roster(),
                         ["driver-1", "driver-2", "driver-3"])
        batches = shipment_batches(batch_size=5)
        self.assertEqual([len(b) for b in batches], [5, 5, 2])
        manifest = fixture_manifest()
        self.assertEqual(manifest["shipments"], 12)
        self.assertEqual(manifest["legal_hold_count"], 3)
        from dispatch_hardening.fixtures import synthetic_shipments
        self.assertEqual(validate_fixture_rows(synthetic_shipments()), [])

    def test_retention_reporting(self):
        rows = sample_shipments()
        report = retention_report(rows, START)
        self.assertEqual(sum(report.values()), 3)
        self.assertEqual(next_expiry(rows, START), START + 86400)
        due = due_shipment_ids(rows, START + 90000)
        self.assertIn("SHP-1", due)


if __name__ == "__main__":
    unittest.main()
