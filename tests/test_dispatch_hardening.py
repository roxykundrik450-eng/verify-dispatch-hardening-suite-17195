"""Behavior tests for the dispatch hardening contract.

Every test drives the public DispatchService API on a virtual clock.
No test reads implementation source, so any implementation that keeps
the documented behavior passes and partial fixes fail.
"""

import unittest

from dispatch_hardening.fixtures import seed_digest, synthetic_shipments
from dispatch_hardening.service import (
    AuthError,
    DispatchService,
    RateLimitedError,
    ValidationError,
)

START = 1700000000
PHONE = "+1-555-0100-4242"
ADDRESS = "44 Depot Row, Example City"


def make_service():
    svc = DispatchService(signing_key=b"test-signing-key", start_time=START)
    svc.register_user("disp", "dispatcher", "disp-password")
    svc.register_user("drv-a", "driver", "driver-a-password")
    svc.register_user("drv-b", "driver", "driver-b-password")
    svc.register_user("aud", "auditor", "auditor-password")
    tokens = {
        "disp": svc.login("disp", "disp-password"),
        "drv-a": svc.login("drv-a", "driver-a-password"),
        "drv-b": svc.login("drv-b", "driver-b-password"),
        "aud": svc.login("aud", "auditor-password"),
    }
    return svc, tokens


def add_shipment(svc, token, shipment_id="SHP-1", **overrides):
    fields = {
        "phone": PHONE,
        "address": ADDRESS,
        "weight_kg": 12.5,
        "price_cents": 7300,
        "legal_hold": False,
        "personal_expires_at": START + 86400,
    }
    fields.update(overrides)
    return svc.create_shipment(token, shipment_id, **fields)


class HappyPathTest(unittest.TestCase):
    def test_fixtures_are_deterministic(self):
        self.assertEqual(synthetic_shipments(), synthetic_shipments())
        self.assertEqual(len(synthetic_shipments()), 12)
        self.assertEqual(len(seed_digest()), 64)

    def test_dispatcher_assigns_and_driver_reads_own(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        assignment = svc.assign(tok["disp"], "SHP-1", "drv-a")
        self.assertEqual(assignment["driver_id"], "drv-a")
        row = svc.get_shipment(tok["drv-a"], "SHP-1")
        self.assertEqual(row["status"], "assigned")
        listed = svc.list_assignments(tok["drv-a"])
        self.assertEqual([r["shipment_id"] for r in listed], ["SHP-1"])

    def test_duplicate_and_unknown_records_rejected(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(ValidationError):
            add_shipment(svc, tok["disp"])
        with self.assertRaises(ValidationError):
            svc.assign(tok["disp"], "SHP-404", "drv-a")
        with self.assertRaises(ValidationError):
            svc.assign(tok["disp"], "SHP-1", "aud")
        with self.assertRaises(ValidationError):
            svc.register_user("disp", "driver", "another-password")


class RoleCheckTest(unittest.TestCase):
    def test_driver_cannot_create_assign_update_or_purge(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(AuthError):
            add_shipment(svc, tok["drv-a"], "SHP-2")
        with self.assertRaises(AuthError):
            svc.assign(tok["drv-a"], "SHP-1", "drv-a")
        with self.assertRaises(AuthError):
            svc.update_status(tok["drv-a"], "SHP-1", "delivered")
        with self.assertRaises(AuthError):
            svc.purge_expired(tok["drv-a"])

    def test_auditor_reads_audit_and_export_but_cannot_mutate(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        self.assertTrue(svc.audit_log(tok["aud"]))
        self.assertEqual(svc.export_manifest(tok["aud"])["totals"]["count"], 1)
        with self.assertRaises(AuthError):
            add_shipment(svc, tok["aud"], "SHP-2")
        with self.assertRaises(AuthError):
            svc.assign(tok["aud"], "SHP-1", "drv-a")
        with self.assertRaises(AuthError):
            svc.update_status(tok["aud"], "SHP-1", "delivered")
        with self.assertRaises(AuthError):
            svc.purge_expired(tok["aud"])
        with self.assertRaises(AuthError):
            svc.get_shipment(tok["aud"], "SHP-1")

    def test_driver_reads_only_own_assignments(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"], "SHP-1")
        add_shipment(svc, tok["disp"], "SHP-2")
        svc.assign(tok["disp"], "SHP-1", "drv-a")
        svc.assign(tok["disp"], "SHP-2", "drv-b")
        with self.assertRaises(AuthError):
            svc.get_shipment(tok["drv-a"], "SHP-2")
        with self.assertRaises(AuthError):
            svc.list_assignments(tok["drv-a"], driver_id="drv-b")
        own = svc.list_assignments(tok["drv-a"], driver_id="drv-a")
        self.assertEqual([r["shipment_id"] for r in own], ["SHP-1"])
        own_default = svc.list_assignments(tok["drv-a"])
        self.assertEqual([r["shipment_id"] for r in own_default],
                         ["SHP-1"])
        all_rows = svc.list_assignments(tok["disp"])
        self.assertEqual(len(all_rows), 2)

    def test_driver_cannot_export_or_read_audit(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(AuthError):
            svc.export_manifest(tok["drv-a"])
        with self.assertRaises(AuthError):
            svc.audit_log(tok["drv-a"])

    def test_claimed_role_never_widens_access(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(AuthError):
            svc.assign(tok["drv-a"], "SHP-1", "drv-a", claimed_role="dispatcher")
        with self.assertRaises(AuthError):
            svc.export_manifest(tok["drv-a"], claimed_role="auditor")
        with self.assertRaises(AuthError):
            svc.purge_expired(tok["aud"], claimed_role="dispatcher")

    def test_unknown_token_rejected_everywhere(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        for call in (
            lambda: add_shipment(svc, "bogus-token", "SHP-9"),
            lambda: svc.assign("bogus-token", "SHP-1", "drv-a"),
            lambda: svc.export_manifest("bogus-token"),
            lambda: svc.audit_log("bogus-token"),
            lambda: svc.get_shipment("bogus-token", "SHP-1"),
            lambda: svc.assign("bogus-token", "SHP-1", "drv-a",
                               claimed_role="dispatcher"),
        ):
            with self.assertRaises(AuthError):
                call()

    def test_legacy_routes_enforce_same_roles(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(AuthError):
            svc.legacy_assign(tok["drv-a"], "SHP-1", "drv-a")
        with self.assertRaises(AuthError):
            svc.legacy_assign(tok["aud"], "SHP-1", "drv-a")
        with self.assertRaises(AuthError):
            svc.legacy_export(tok["drv-a"])
        with self.assertRaises(AuthError):
            svc.legacy_assign(tok["drv-a"], "SHP-1", "drv-a",
                              claimed_role="dispatcher")
        assignment = svc.legacy_assign(tok["disp"], "SHP-1", "drv-a")
        self.assertTrue(svc.verify_assignment(assignment))
        self.assertEqual(svc.legacy_export(tok["aud"])["totals"]["count"], 1)


class SessionAndLoginTest(unittest.TestCase):
    def test_raw_token_and_password_not_in_storage(self):
        svc, tok = make_service()
        snapshot = repr(svc.storage_snapshot())
        self.assertNotIn(tok["disp"], snapshot)
        self.assertNotIn("disp-password", snapshot)
        keys = svc.storage_snapshot()["session_keys"]
        self.assertTrue(keys)
        for key in keys:
            self.assertEqual(len(key), 64)
            int(key, 16)

    def test_logout_invalidates_token(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        svc.logout(tok["disp"])
        with self.assertRaises(AuthError):
            svc.export_manifest(tok["disp"])

    def test_session_expires_after_eight_hours(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        svc.advance_time(8 * 3600 - 1)
        self.assertEqual(svc.export_manifest(tok["disp"])["totals"]["count"], 1)
        svc.advance_time(2)
        with self.assertRaises(AuthError):
            svc.export_manifest(tok["disp"])

    def test_wrong_password_rejected(self):
        svc, tok = make_service()
        with self.assertRaises(AuthError):
            svc.login("disp", "not-the-password")
        with self.assertRaises(AuthError):
            svc.login("nobody", "disp-password")

    def test_five_failures_lock_account_for_fifteen_minutes(self):
        svc, tok = make_service()
        for _ in range(5):
            with self.assertRaises(AuthError):
                svc.login("disp", "wrong-password")
        with self.assertRaises(RateLimitedError):
            svc.login("disp", "disp-password")
        svc.advance_time(15 * 60 - 1)
        with self.assertRaises(RateLimitedError):
            svc.login("disp", "disp-password")
        svc.advance_time(2)
        self.assertTrue(svc.login("disp", "disp-password"))

    def test_successful_login_clears_failure_count(self):
        svc, tok = make_service()
        for _ in range(4):
            with self.assertRaises(AuthError):
                svc.login("drv-a", "wrong-password")
        svc.login("drv-a", "driver-a-password")
        for _ in range(4):
            with self.assertRaises(AuthError):
                svc.login("drv-a", "wrong-password")
        self.assertTrue(svc.login("drv-a", "driver-a-password"))

    def test_lockout_is_per_account(self):
        svc, tok = make_service()
        for _ in range(5):
            with self.assertRaises(AuthError):
                svc.login("disp", "wrong-password")
        self.assertTrue(svc.login("drv-a", "driver-a-password"))


class SignedAssignmentTest(unittest.TestCase):
    def setUp(self):
        self.svc, self.tok = make_service()
        add_shipment(self.svc, self.tok["disp"])
        self.assignment = self.svc.assign(
            self.tok["disp"], "SHP-1", "drv-a", ttl_seconds=3600)

    def test_valid_assignment_verifies(self):
        self.assertTrue(self.svc.verify_assignment(self.assignment))
        self.assertEqual(self.assignment["expires_at"], START + 3600)
        self.assertNotEqual(self.assignment["signature"], "unsigned")

    def test_tampered_driver_or_shipment_fails(self):
        forged = dict(self.assignment, driver_id="drv-b")
        self.assertFalse(self.svc.verify_assignment(forged))
        forged = dict(self.assignment, shipment_id="SHP-2")
        self.assertFalse(self.svc.verify_assignment(forged))

    def test_tampered_issued_at_fails(self):
        forged = dict(self.assignment, issued_at=START - 3600)
        self.assertFalse(self.svc.verify_assignment(forged))

    def test_tampered_expiry_or_signature_fails(self):
        forged = dict(self.assignment, expires_at=START + 999999)
        self.assertFalse(self.svc.verify_assignment(forged))
        forged = dict(self.assignment, signature="0" * len(self.assignment["signature"]))
        self.assertFalse(self.svc.verify_assignment(forged))

    def test_assignment_expires_at_expiry_instant(self):
        self.svc.advance_time(3599)
        self.assertTrue(self.svc.verify_assignment(self.assignment))
        self.svc.advance_time(1)
        self.assertFalse(self.svc.verify_assignment(self.assignment))

    def test_other_signing_key_cannot_verify(self):
        other = DispatchService(signing_key=b"different-key", start_time=START)
        self.assertFalse(other.verify_assignment(self.assignment))


class ExportMaskingTest(unittest.TestCase):
    def setUp(self):
        self.svc, self.tok = make_service()
        add_shipment(self.svc, self.tok["disp"], "SHP-1",
                     weight_kg=12.5, price_cents=7300)
        add_shipment(self.svc, self.tok["disp"], "SHP-2",
                     phone="+1-555-0100-9876", address="9 Quarry Road, Example City",
                     weight_kg=0.25, price_cents=199)
        self.svc.assign(self.tok["disp"], "SHP-1", "drv-a")

    def test_export_masks_contact_fields(self):
        manifest = self.svc.export_manifest(self.tok["disp"])
        blob = repr(manifest)
        self.assertNotIn(PHONE, blob)
        self.assertNotIn(ADDRESS, blob)
        self.assertNotIn("+1-555-0100-9876", blob)
        self.assertNotIn("9 Quarry Road", blob)
        for row in manifest["rows"]:
            self.assertIn("*", row["phone"])
            self.assertTrue(row["address"])

    def test_export_totals_and_operational_columns_exact(self):
        manifest = self.svc.export_manifest(self.tok["aud"])
        self.assertEqual(manifest["totals"], {
            "count": 2, "total_weight_kg": 12.75, "total_price_cents": 7499})
        first = manifest["rows"][0]
        self.assertEqual(first["shipment_id"], "SHP-1")
        self.assertEqual(first["driver_id"], "drv-a")
        self.assertEqual(first["status"], "assigned")
        self.assertEqual(first["weight_kg"], 12.5)
        self.assertEqual(first["price_cents"], 7300)

    def test_legacy_export_masks_too(self):
        manifest = self.svc.legacy_export(self.tok["disp"])
        self.assertNotIn(PHONE, repr(manifest))
        self.assertEqual(manifest["totals"]["total_price_cents"], 7499)


class AuditChainTest(unittest.TestCase):
    def setUp(self):
        self.svc, self.tok = make_service()
        add_shipment(self.svc, self.tok["disp"])
        self.svc.assign(self.tok["disp"], "SHP-1", "drv-a")
        self.svc.update_status(self.tok["disp"], "SHP-1", "in_transit")

    def test_chain_verifies_and_records_actions(self):
        self.assertTrue(self.svc.verify_audit_chain(self.tok["aud"]))
        actions = [e["action"] for e in self.svc.audit_log(self.tok["aud"])]
        self.assertIn("create_shipment", actions)
        self.assertIn("assign", actions)
        self.assertIn("update_status", actions)

    def test_entries_link_to_previous_hash(self):
        entries = self.svc.audit_log(self.tok["aud"])
        self.assertEqual(entries[0]["prev_hash"], "0" * 64)
        for previous, current in zip(entries, entries[1:]):
            self.assertEqual(current["prev_hash"], previous["hash"])
            self.assertEqual(current["seq"], previous["seq"] + 1)

    def test_edited_action_breaks_chain(self):
        self.svc.audit[1]["action"] = "assign_everything"
        self.assertFalse(self.svc.verify_audit_chain(self.tok["aud"]))

    def test_edited_prev_hash_breaks_chain(self):
        self.svc.audit[2]["prev_hash"] = "f" * 64
        self.assertFalse(self.svc.verify_audit_chain(self.tok["aud"]))

    def test_deleted_entry_breaks_chain(self):
        del self.svc.audit[1]
        self.assertFalse(self.svc.verify_audit_chain(self.tok["aud"]))


class RetentionPurgeTest(unittest.TestCase):
    def setUp(self):
        self.svc, self.tok = make_service()
        add_shipment(self.svc, self.tok["disp"], "SHP-OLD",
                     personal_expires_at=START - 10)
        add_shipment(self.svc, self.tok["disp"], "SHP-HOLD",
                     legal_hold=True, personal_expires_at=START - 10)
        add_shipment(self.svc, self.tok["disp"], "SHP-NEW",
                     personal_expires_at=START + 86400)

    def test_purge_removes_expired_fields_and_skips_legal_hold(self):
        result = self.svc.purge_expired(self.tok["disp"])
        self.assertEqual(result["purged"], 1)
        self.assertEqual(result["skipped_legal_hold"], 1)
        old = self.svc.get_shipment(self.tok["disp"], "SHP-OLD")
        self.assertIsNone(old["phone"])
        self.assertIsNone(old["address"])
        hold = self.svc.get_shipment(self.tok["disp"], "SHP-HOLD")
        self.assertEqual(hold["phone"], PHONE)
        self.assertEqual(hold["address"], ADDRESS)
        new = self.svc.get_shipment(self.tok["disp"], "SHP-NEW")
        self.assertEqual(new["phone"], PHONE)

    def test_purge_keeps_totals_and_is_idempotent(self):
        before = self.svc.export_manifest(self.tok["disp"])["totals"]
        self.svc.purge_expired(self.tok["disp"])
        after = self.svc.export_manifest(self.tok["disp"])["totals"]
        self.assertEqual(before, after)
        second = self.svc.purge_expired(self.tok["disp"])
        self.assertEqual(second["purged"], 0)
        self.assertEqual(second["skipped_legal_hold"], 1)

    def test_purge_at_expiry_instant(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"], "SHP-EDGE", personal_expires_at=START + 60)
        svc.advance_time(59)
        self.assertEqual(svc.purge_expired(tok["disp"])["purged"], 0)
        svc.advance_time(1)
        self.assertEqual(svc.purge_expired(tok["disp"])["purged"], 1)


class BoundaryAndLegacyTest(unittest.TestCase):
    def test_unknown_token_with_claimed_role_rejected_on_legacy(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(AuthError):
            svc.legacy_assign("bogus", "SHP-1", "drv-a",
                              claimed_role="dispatcher")
        with self.assertRaises(AuthError):
            svc.legacy_export("bogus", claimed_role="auditor")
        with self.assertRaises(AuthError):
            svc.audit_log("bogus", claimed_role="auditor")
        with self.assertRaises(AuthError):
            svc.update_status("bogus", "SHP-1", "delivered",
                              claimed_role="dispatcher")
        with self.assertRaises(AuthError):
            svc.purge_expired("bogus", claimed_role="dispatcher")
        with self.assertRaises(AuthError):
            svc.list_assignments("bogus", claimed_role="driver")

    def test_expired_session_rejected_on_legacy_routes(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        svc.advance_time(8 * 3600)
        with self.assertRaises(AuthError):
            svc.legacy_export(tok["disp"])
        with self.assertRaises(AuthError):
            svc.legacy_assign(tok["disp"], "SHP-1", "drv-a")

    def test_driver_cannot_read_unassigned_shipment(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        with self.assertRaises(AuthError):
            svc.get_shipment(tok["drv-a"], "SHP-1")
        self.assertEqual(svc.list_assignments(tok["drv-a"]), [])

    def test_auditor_cannot_list_assignments(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        svc.assign(tok["disp"], "SHP-1", "drv-a")
        with self.assertRaises(AuthError):
            svc.list_assignments(tok["aud"])
        with self.assertRaises(AuthError):
            svc.list_assignments(tok["aud"], driver_id="drv-a")

    def test_failures_outside_window_do_not_lock(self):
        svc, tok = make_service()
        for _ in range(4):
            with self.assertRaises(AuthError):
                svc.login("disp", "wrong-password")
        svc.advance_time(10 * 60 + 1)
        with self.assertRaises(AuthError):
            svc.login("disp", "wrong-password")
        self.assertTrue(svc.login("disp", "disp-password"))

    def test_lock_does_not_extend_on_refused_attempts(self):
        svc, tok = make_service()
        for _ in range(5):
            with self.assertRaises(AuthError):
                svc.login("disp", "wrong-password")
        svc.advance_time(14 * 60)
        with self.assertRaises(RateLimitedError):
            svc.login("disp", "disp-password")
        svc.advance_time(61)
        self.assertTrue(svc.login("disp", "disp-password"))

    def test_assignment_with_missing_fields_fails(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        assignment = svc.assign(tok["disp"], "SHP-1", "drv-a")
        for field_name in ("shipment_id", "driver_id", "issued_at",
                           "expires_at", "signature"):
            broken = {k: v for k, v in assignment.items()
                      if k != field_name}
            self.assertFalse(svc.verify_assignment(broken), field_name)
        self.assertFalse(svc.verify_assignment({}))
        self.assertFalse(svc.verify_assignment(None))

    def test_audit_actor_and_subject_tamper_detected(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"])
        svc.assign(tok["disp"], "SHP-1", "drv-a")
        svc.audit[0]["actor"] = "someone-else"
        self.assertFalse(svc.verify_audit_chain(tok["aud"]))
        svc2, tok2 = make_service()
        add_shipment(svc2, tok2["disp"])
        svc2.audit[0]["subject"] = "SHP-OTHER"
        self.assertFalse(svc2.verify_audit_chain(tok2["aud"]))

    def test_purge_without_expiry_keeps_contact_fields(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"], "SHP-KEEP",
                     personal_expires_at=None)
        svc.advance_time(365 * 86400)
        fresh = svc.login("disp", "disp-password")
        result = svc.purge_expired(fresh)
        self.assertEqual(result["purged"], 0)
        row = svc.get_shipment(fresh, "SHP-KEEP")
        self.assertEqual(row["phone"], PHONE)

    def test_export_after_purge_still_reconciles(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"], "SHP-OLD",
                     personal_expires_at=START - 5)
        svc.purge_expired(tok["disp"])
        manifest = svc.export_manifest(tok["aud"])
        self.assertEqual(manifest["totals"]["count"], 1)
        self.assertEqual(manifest["totals"]["total_price_cents"], 7300)
        self.assertNotIn(PHONE, repr(manifest))

    def test_registration_and_status_validation(self):
        svc, tok = make_service()
        with self.assertRaises(ValidationError):
            svc.register_user("new", "manager", "password")
        with self.assertRaises(ValidationError):
            svc.register_user("new", "driver", "")
        add_shipment(svc, tok["disp"])
        with self.assertRaises(ValidationError):
            svc.update_status(tok["disp"], "SHP-1", "teleported")
        with self.assertRaises(ValidationError):
            svc.get_shipment(tok["disp"], "SHP-404")
        with self.assertRaises(ValidationError):
            add_shipment(svc, tok["disp"], "SHP-NEG", weight_kg=-1)

    def test_dispatcher_listing_filter_and_chain_without_token(self):
        svc, tok = make_service()
        add_shipment(svc, tok["disp"], "SHP-1")
        add_shipment(svc, tok["disp"], "SHP-2")
        svc.assign(tok["disp"], "SHP-1", "drv-a")
        svc.assign(tok["disp"], "SHP-2", "drv-b")
        rows = svc.list_assignments(tok["disp"], driver_id="drv-b")
        self.assertEqual([r["shipment_id"] for r in rows], ["SHP-2"])
        self.assertTrue(svc.verify_audit_chain())
        svc.export_manifest(tok["disp"])
        svc.update_status(tok["disp"], "SHP-1", "in_transit")
        svc.purge_expired(tok["disp"])
        actions = [e["action"] for e in svc.audit_log(tok["aud"])]
        self.assertIn("export_manifest", actions)
        self.assertIn("update_status", actions)
        self.assertIn("purge_expired", actions)
        svc.logout("never-issued")
        self.assertTrue(svc.export_manifest(tok["disp"]))


if __name__ == "__main__":
    unittest.main()
