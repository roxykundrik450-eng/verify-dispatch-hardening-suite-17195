"""Logistics dispatch service for one depot desk.

The service coordinates the board: staff sign in, dispatchers intake
shipments and assign drivers, drivers read their rounds, auditors
read the day book and the manifest, and the retention run clears aged
contact fields. Each concern lives in its own module; this class is
the wiring that keeps the public method signatures stable.
"""

import os

from . import legacy_endpoints
from .assignment_signer import AssignmentSigner
from .audit_chain import AuditChain
from .auth_rbac import (
    ASSIGN_ROLES, AUDIT_ROLES, CREATE_ROLES, EXPORT_ROLES, READ_ROLES,
    UPDATE_ROLES, can_list_driver, can_read_shipment, require_role,
    visible_driver_filter,
)
from .clock import VirtualClock
from .config import default_config
from .errors import AuthError, RateLimitedError, ValidationError
from .fixtures import synthetic_shipments
from .manifest_exporter import build_manifest
from .models import ROLES, STATUSES, ShipmentRecord, UserRecord
from .pg_repository import (
    InMemoryRepository, ping_postgres, save_board_live,
)
from .rate_limiter import LoginRateLimiter
from .redis_cache import (
    DeskCache, manifest_key, ping_redis, publish_board_summary,
)
from .retention_policy import purge_shipments
from .session_store import SessionStore, new_token

__all__ = ["DispatchService", "AuthError", "RateLimitedError",
           "ValidationError", "ROLES", "STATUSES"]


class DispatchService:
    """In memory dispatch service driven by a virtual clock."""

    def __init__(self, signing_key=b"synthetic-signing-key",
                 start_time=1700000000, config=None):
        self.config = config or default_config()
        self.clock = VirtualClock(start_time)
        self.signing_key = signing_key
        self.repository = InMemoryRepository()
        self.session_store = SessionStore()
        self.rate_limiter = LoginRateLimiter(self.config)
        self.signer = AssignmentSigner(signing_key)
        self.audit_chain = AuditChain()
        self.cache = DeskCache()
        self.assignments = []
        self._persisted_assignments = 0
        self._persisted_audit = 0

    @property
    def now(self):
        return self.clock.now

    @now.setter
    def now(self, value):
        self.clock.now = value

    @property
    def users(self):
        return self.repository.users

    @property
    def shipments(self):
        return self.repository.shipments

    @property
    def sessions(self):
        return self.session_store.records

    @property
    def audit(self):
        return self.audit_chain.entries

    @property
    def login_failures(self):
        return self.rate_limiter.failures

    def advance_time(self, seconds):
        """Move the depot clock forward and return the new reading."""
        return self.clock.advance(seconds)

    def register_user(self, user_id, role, password):
        """Add one staff account to the desk roster."""
        record = UserRecord.create(user_id, role, password)
        if record.user_id in self.users:
            raise ValidationError("duplicate user: %s" % record.user_id)
        self.repository.add_user(record.to_dict())
        return {"user_id": record.user_id, "role": record.role}

    def login(self, user_id, password):
        """Sign one staff account in and return its session token."""
        if self.rate_limiter.is_locked(user_id, self.now):
            raise RateLimitedError("account temporarily locked")
        user = self.users.get(user_id)
        if user is None or user["password"] != password:
            self.rate_limiter.record_failure(user_id, self.now)
            raise AuthError("invalid credentials")
        self.rate_limiter.clear(user_id)
        token = new_token()
        self.session_store.put(token, user_id, self.now)
        return token

    def logout(self, token):
        """End one session immediately."""
        self.session_store.revoke(token)

    def _require(self, token, allowed, claimed_role=None):
        return require_role(
            self.users, self.session_store, token, allowed,
            claimed_role=claimed_role, now=self.now,
            ttl_seconds=self.config.session_ttl_seconds)

    def _audit(self, actor, action, subject):
        return self.audit_chain.append(actor, action, subject, self.now)

    def create_shipment(self, token, shipment_id, phone, address,
                        weight_kg, price_cents, legal_hold=False,
                        personal_expires_at=None, claimed_role=None):
        """Intake one shipment onto the board."""
        user = self._require(token, CREATE_ROLES, claimed_role)
        if shipment_id in self.shipments:
            raise ValidationError("duplicate shipment: %s" % shipment_id)
        record = ShipmentRecord.create(
            shipment_id, phone, address, weight_kg, price_cents,
            legal_hold=legal_hold,
            personal_expires_at=personal_expires_at)
        row = record.to_dict()
        self.repository.add_shipment(row)
        self._audit(user["user_id"], "create_shipment", shipment_id)
        return dict(row)

    def _assign(self, user, shipment_id, driver_id, ttl_seconds):
        shipment = self.shipments.get(shipment_id)
        if shipment is None:
            raise ValidationError("unknown shipment: %s" % shipment_id)
        driver = self.users.get(driver_id)
        if driver is None or driver["role"] != "driver":
            raise ValidationError("unknown driver: %s" % driver_id)
        shipment["driver_id"] = driver_id
        shipment["status"] = "assigned"
        self._audit(user["user_id"], "assign", shipment_id)
        issued_at = self.now
        expires_at = self.config.assignment_deadline(
            issued_at, ttl_seconds)
        slip = self.signer.issue(shipment_id, driver_id,
                                 issued_at, expires_at)
        self.assignments.append(dict(slip))
        return slip

    def assign(self, token, shipment_id, driver_id, ttl_seconds=3600,
               claimed_role=None):
        """Assign one shipment to a driver and return the slip."""
        user = self._require(token, ASSIGN_ROLES, claimed_role)
        return self._assign(user, shipment_id, driver_id, ttl_seconds)

    def legacy_assign(self, token, shipment_id, driver_id,
                      ttl_seconds=3600, claimed_role=None):
        """Assign through the older partner route."""
        return legacy_endpoints.legacy_assign(
            self, token, shipment_id, driver_id,
            ttl_seconds=ttl_seconds, claimed_role=claimed_role)

    def verify_assignment(self, assignment):
        """Check one assignment slip against the board rules."""
        return self.signer.verify(assignment, self.now)

    def get_shipment(self, token, shipment_id, claimed_role=None):
        """Open one shipment detail from the board."""
        user = self._require(token, READ_ROLES, claimed_role)
        shipment = self.shipments.get(shipment_id)
        if shipment is None:
            raise ValidationError("unknown shipment: %s" % shipment_id)
        if not can_read_shipment(user, shipment):
            raise AuthError("drivers read only their own assignments")
        return dict(shipment)

    def list_assignments(self, token, driver_id=None, claimed_role=None):
        """List assigned shipments, optionally for one driver."""
        user = self._require(token, READ_ROLES, claimed_role)
        if not can_list_driver(user, driver_id):
            raise AuthError("drivers list only their own assignments")
        wanted = visible_driver_filter(user, driver_id)
        rows = [dict(s) for s in self.shipments.values()
                if s["driver_id"] is not None]
        if wanted is not None:
            rows = [row for row in rows if row["driver_id"] == wanted]
        return sorted(rows, key=lambda row: row["shipment_id"])

    def update_status(self, token, shipment_id, status,
                      claimed_role=None):
        """Move one shipment to a new status on the route card."""
        user = self._require(token, UPDATE_ROLES, claimed_role)
        if status not in STATUSES:
            raise ValidationError("unknown status: %s" % status)
        shipment = self.shipments.get(shipment_id)
        if shipment is None:
            raise ValidationError("unknown shipment: %s" % shipment_id)
        shipment["status"] = status
        self._audit(user["user_id"], "update_status", shipment_id)
        return dict(shipment)

    def _export(self, user):
        manifest = build_manifest(list(self.shipments.values()))
        self.cache.set(manifest_key(self.config.depot_name),
                       manifest["totals"], self.now)
        self._audit(user["user_id"], "export_manifest", "manifest")
        return manifest

    def export_manifest(self, token, claimed_role=None):
        """Pull the manifest for the finance desk."""
        user = self._require(token, EXPORT_ROLES, claimed_role)
        return self._export(user)

    def legacy_export(self, token, claimed_role=None):
        """Pull the manifest through the older partner route."""
        return legacy_endpoints.legacy_export(
            self, token, claimed_role=claimed_role)

    def audit_log(self, token, claimed_role=None):
        """Read the desk day book."""
        self._require(token, AUDIT_ROLES, claimed_role)
        return self.audit_chain.rows()

    def verify_audit_chain(self, token=None, claimed_role=None):
        """Check the day book reads consistently end to end."""
        if token is not None:
            self._require(token, AUDIT_ROLES, claimed_role)
        return self.audit_chain.verify()

    def purge_expired(self, token, claimed_role=None):
        """Run the retention pass over aged contact fields."""
        user = self._require(token, ("dispatcher",), claimed_role)
        result = purge_shipments(list(self.shipments.values()), self.now)
        self.cache.delete(manifest_key(self.config.depot_name))
        self._audit(user["user_id"], "purge_expired", "retention")
        return result

    def storage_snapshot(self):
        """Return what the desk currently holds, for storage reports."""
        return {
            "session_keys": self.session_store.keys(),
            "users": [dict(u) for u in self.users.values()],
            "audit": self.audit_chain.rows(),
        }


SEEDED_ACCOUNTS = (
    ("dispatcher-1", "dispatcher", "dispatcher-pass"),
    ("driver-1", "driver", "driver-pass"),
    ("driver-2", "driver", "driver-pass"),
    ("auditor-1", "auditor", "auditor-pass"),
)

_SHARED_SERVICE = None


def seeded_service():
    """Build the shared desk with synthetic staff and shipments."""
    service = DispatchService()
    for user_id, role, password in SEEDED_ACCOUNTS:
        service.register_user(user_id, role, password)
    token = service.login("dispatcher-1", "dispatcher-pass")
    for row in synthetic_shipments(seed=17195, count=4):
        service.create_shipment(token, **row)
    service.logout(token)
    return service


def shared_service():
    """Return the process wide seeded desk, building it once."""
    global _SHARED_SERVICE
    if _SHARED_SERVICE is None:
        _SHARED_SERVICE = seeded_service()
    return _SHARED_SERVICE


def health_probe(env=None):
    """Report live Postgres and Redis reachability for /health.

    When PGHOST or REDIS_HOST is configured the probe runs a real
    SELECT 1 through pg8000 and a real PING through redis-py. With
    no server configured the field reads not_configured, which is
    the offline unit run shape.
    """
    source = os.environ if env is None else env
    report = {"status": "ok", "postgres": "not_configured",
              "redis": "not_configured"}
    if source.get("PGHOST"):
        try:
            report["postgres"] = "ok" if ping_postgres(source) \
                else "error"
        except Exception:
            report["postgres"] = "error"
    if source.get("REDIS_HOST"):
        try:
            report["redis"] = "ok" if ping_redis(source) else "error"
        except Exception:
            report["redis"] = "error"
    if "error" in (report["postgres"], report["redis"]):
        report["status"] = "degraded"
    return report


def persist_board_snapshot(service, env=None):
    """Persist the board to Postgres and Redis when configured.

    Roster and shipment rows upsert, assignment slips and day book
    entries append once each, and the manifest totals publish to
    the cache. Offline runs report the memory backend and write
    nothing anywhere.
    """
    source = os.environ if env is None else env
    manifest = build_manifest(list(service.shipments.values()))
    result = {"postgres": {"backend": "memory"},
              "redis": {"backend": "memory"}}
    if source.get("PGHOST"):
        new_slips = service.assignments[
            service._persisted_assignments:]
        new_entries = service.audit_chain.entries[
            service._persisted_audit:]
        result["postgres"] = save_board_live(
            [dict(u) for u in service.users.values()],
            [dict(s) for s in service.shipments.values()],
            [dict(slip) for slip in new_slips],
            [dict(entry) for entry in new_entries],
            env=source)
        service._persisted_assignments = len(service.assignments)
        service._persisted_audit = len(service.audit_chain.entries)
    if source.get("REDIS_HOST"):
        result["redis"] = publish_board_summary(
            service.config.depot_name, manifest["totals"],
            len(service.assignments), env=source)
    result["totals"] = manifest["totals"]
    return result


def run_board_operation(payload, service=None):
    """Run one HTTP board operation on the shared seeded desk.

    The HTTP layer resolves this function at request time, so the
    behavior answering a request is always the behavior in the
    current workspace tree.
    """
    desk = service if service is not None else shared_service()
    operation = payload.get("operation")
    token = payload.get("token")
    claimed = payload.get("claimed_role")
    if operation == "login":
        issued = desk.login(payload["user_id"], payload["password"])
        return {"token": issued, "user_id": payload["user_id"]}
    if operation == "shipments":
        row = desk.create_shipment(
            token, payload["shipment_id"], payload.get("phone"),
            payload.get("address"), payload["weight_kg"],
            payload["price_cents"],
            legal_hold=bool(payload.get("legal_hold", False)),
            personal_expires_at=payload.get("personal_expires_at"),
            claimed_role=claimed)
        return {"shipment": row,
                "persistence": persist_board_snapshot(desk)}
    if operation == "assign":
        slip = desk.assign(
            token, payload["shipment_id"], payload["driver_id"],
            ttl_seconds=int(payload.get("ttl_seconds", 3600)),
            claimed_role=claimed)
        return {"assignment": slip,
                "persistence": persist_board_snapshot(desk)}
    if operation == "verify-assignment":
        return {"valid": desk.verify_assignment(payload["assignment"])}
    if operation == "export":
        manifest = desk.export_manifest(token, claimed_role=claimed)
        return {"manifest": manifest,
                "persistence": persist_board_snapshot(desk)}
    if operation == "audit":
        entries = desk.audit_log(token, claimed_role=claimed)
        return {"entries": entries,
                "chain_valid": desk.verify_audit_chain(token)}
    if operation == "health":
        return health_probe()
    raise ValidationError("unknown operation: %s" % operation)
