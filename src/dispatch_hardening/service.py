"""Logistics dispatch service for one depot desk.

The service coordinates the board: staff sign in, dispatchers intake
shipments and assign drivers, drivers read their rounds, auditors
read the day book and the manifest, and the retention run clears aged
contact fields. Each concern lives in its own module; this class is
the wiring that keeps the public method signatures stable.
"""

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
from .manifest_exporter import build_manifest
from .models import ROLES, STATUSES, ShipmentRecord, UserRecord
from .pg_repository import InMemoryRepository
from .rate_limiter import LoginRateLimiter
from .redis_cache import DeskCache, manifest_key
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
        return self.signer.issue(shipment_id, driver_id,
                                 issued_at, expires_at)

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
