"""Live infrastructure checks against real Postgres, Redis and HTTP.

These run when REQUIRE_LIVE_INFRA=1 or PGHOST is present, which is
how the compose verify service invokes the suite. Offline runs skip
them because no server is configured there. Every assertion reads
state back through a native driver or a real TCP HTTP call: board
writes made through the HTTP API must land as rows in Postgres and
as keys with a TTL in Redis, and the hardening contract must hold
on that same live surface, so an untouched starter fails here too.
"""

import json
import os
import sys
import unittest
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

LIVE = os.environ.get("REQUIRE_LIVE_INFRA") == "1" or bool(
    os.environ.get("PGHOST"))


def pg_connect():
    import pg8000.dbapi

    return pg8000.dbapi.connect(
        host=os.environ.get("PGHOST", "db"),
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "dispatch"),
        user=os.environ.get("PGUSER", "dispatch"),
        password=os.environ.get("PGPASSWORD", "dispatch"),
        timeout=10,
    )


def redis_connect():
    import redis

    return redis.Redis(
        host=os.environ.get("REDIS_HOST", "cache"),
        port=int(os.environ.get("REDIS_PORT", "6379")),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def api_base():
    return os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")


def http_json(path, payload=None):
    url = api_base() + path
    if payload is None:
        request = urllib.request.Request(url, method="GET")
    else:
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST")
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def count_rows(connection, table):
    cursor = connection.cursor()
    try:
        cursor.execute("SELECT COUNT(*) FROM " + table)
        return cursor.fetchone()[0]
    finally:
        cursor.close()


def login(user_id, password):
    status, result = http_json(
        "/login", {"user_id": user_id, "password": password})
    assert status == 200, result
    return result["token"]


@unittest.skipUnless(LIVE, "live infrastructure not configured")
class LiveIntegrationTests(unittest.TestCase):
    def test_health_reports_real_postgres_and_redis(self):
        status, report = http_json("/health")
        self.assertEqual(200, status)
        self.assertEqual("ok", report["status"])
        self.assertEqual("ok", report["postgres"])
        self.assertEqual("ok", report["redis"])

    def test_board_flow_persists_rows_cache_and_masked_export(self):
        connection = pg_connect()
        client = redis_connect()
        try:
            self.assertTrue(client.ping())
            before = {table: count_rows(connection, table)
                      for table in ("shipments", "assignments",
                                    "audit_entries", "users")}
            commands_before = client.info("stats")[
                "total_commands_processed"]

            token = login("dispatcher-1", "dispatcher-pass")
            shipment_id = "LIVE-" + uuid.uuid4().hex[:10].upper()
            phone = "+1-555-0199-4242"
            address = "77 Live Probe Road, Example City"
            status, created = http_json("/shipments", {
                "token": token,
                "shipment_id": shipment_id,
                "phone": phone,
                "address": address,
                "weight_kg": 9.5,
                "price_cents": 12345,
                "legal_hold": False,
                "personal_expires_at": 1999999999,
            })
            self.assertEqual(200, status, created)
            self.assertEqual(
                "postgres", created["persistence"]["postgres"]
                ["backend"])
            self.assertEqual(
                "redis", created["persistence"]["redis"]["backend"])

            status, assigned = http_json("/assign", {
                "token": token,
                "shipment_id": shipment_id,
                "driver_id": "driver-1",
            })
            self.assertEqual(200, status, assigned)
            slip = assigned["assignment"]
            self.assertNotEqual("unsigned", slip["signature"])
            status, checked = http_json(
                "/verify-assignment", {"assignment": slip})
            self.assertEqual(200, status)
            self.assertTrue(checked["valid"])
            tampered = dict(slip, driver_id="driver-2")
            status, checked = http_json(
                "/verify-assignment", {"assignment": tampered})
            self.assertEqual(200, status)
            self.assertFalse(checked["valid"])

            status, exported = http_json("/export", {"token": token})
            self.assertEqual(200, status, exported)
            manifest = exported["manifest"]
            rows = {row["shipment_id"]: row
                    for row in manifest["rows"]}
            self.assertIn(shipment_id, rows)
            row = rows[shipment_id]
            self.assertNotEqual(phone, row["phone"])
            self.assertIn("*", row["phone"])
            self.assertNotEqual(address, row["address"])
            self.assertEqual(9.5, row["weight_kg"])
            self.assertEqual(12345, row["price_cents"])
            self.assertEqual(
                manifest["totals"]["count"], len(manifest["rows"]))
            self.assertEqual(
                manifest["totals"]["total_price_cents"],
                sum(r["price_cents"] for r in manifest["rows"]))

            after = {table: count_rows(connection, table)
                     for table in before}
            self.assertEqual(before["shipments"] + 1,
                             after["shipments"])
            self.assertEqual(before["assignments"] + 1,
                             after["assignments"])
            self.assertGreaterEqual(after["audit_entries"],
                                    before["audit_entries"] + 3)
            self.assertGreaterEqual(after["users"], before["users"])

            cursor = connection.cursor()
            try:
                cursor.execute(
                    "SELECT driver_id, status, price_cents FROM "
                    "shipments WHERE shipment_id = %s",
                    (shipment_id,))
                stored = cursor.fetchone()
                self.assertIsNotNone(stored)
                self.assertEqual("driver-1", stored[0])
                self.assertEqual("assigned", stored[1])
                self.assertEqual(12345, stored[2])
                cursor.execute(
                    "SELECT column_name FROM information_schema."
                    "columns WHERE table_name = 'shipments'")
                columns = {item[0] for item in cursor.fetchall()}
                self.assertTrue(
                    {"shipment_id", "phone", "address", "weight_kg",
                     "price_cents", "legal_hold", "driver_id",
                     "status"} <= columns)
                cursor.execute(
                    "SELECT signature FROM assignments WHERE "
                    "shipment_id = %s ORDER BY assignment_id DESC",
                    (shipment_id,))
                self.assertEqual(slip["signature"],
                                 cursor.fetchone()[0])
            finally:
                cursor.close()

            cache = exported["persistence"]["redis"]
            self.assertEqual("redis", cache["backend"])
            self.assertTrue(cache["ping"])
            raw = client.get(cache["key"])
            self.assertIsNotNone(raw)
            self.assertEqual(manifest["totals"],
                             json.loads(raw)["totals"])
            ttl = client.ttl(cache["key"])
            self.assertGreater(ttl, 0)
            self.assertLessEqual(ttl, 300)
            self.assertTrue(client.sismember(cache["index_key"],
                                             cache["key"]))
            commands_after = client.info("stats")[
                "total_commands_processed"]
            self.assertGreater(commands_after, commands_before)

            probe_key = "dispatch:live-probe"
            client.setex(probe_key, 60, "ready")
            self.assertEqual("ready", client.get(probe_key))
            self.assertGreater(client.ttl(probe_key), 0)
            client.sadd("dispatch:live-probe-set", probe_key)
            self.assertTrue(client.sismember(
                "dispatch:live-probe-set", probe_key))
            client.delete(probe_key, "dispatch:live-probe-set")
            self.assertIsNone(client.get(probe_key))
        finally:
            client.close()
            connection.close()

    def test_claimed_role_and_driver_scope_hold_over_http(self):
        driver_token = login("driver-1", "driver-pass")
        status, result = http_json("/export", {
            "token": driver_token, "claimed_role": "dispatcher"})
        self.assertEqual(403, status, result)
        status, result = http_json("/shipments", {
            "token": driver_token,
            "claimed_role": "dispatcher",
            "shipment_id": "LIVE-DENIED-" + uuid.uuid4().hex[:8],
            "phone": "+1-555-0100-0000",
            "address": "1 Denied Way, Example City",
            "weight_kg": 1.0,
            "price_cents": 100,
        })
        self.assertEqual(403, status, result)
        status, result = http_json("/export", {
            "token": "not-a-real-token",
            "claimed_role": "auditor"})
        self.assertEqual(403, status, result)
        auditor_token = login("auditor-1", "auditor-pass")
        status, result = http_json("/audit", {"token": auditor_token})
        self.assertEqual(200, status, result)
        self.assertTrue(result["chain_valid"])
        self.assertGreater(len(result["entries"]), 0)


if __name__ == "__main__":
    unittest.main()
