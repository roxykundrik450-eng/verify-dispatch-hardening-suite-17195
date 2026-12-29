"""Logistics dispatch service, starter version.

The routing, shipment records and manifest export work, but the security
posture is the thing under repair: caller supplied roles are trusted,
session tokens and passwords sit in storage exactly as presented, contact
fields leave in exports untouched, audit rows carry no chain, and the
retention purge pays no attention to legal hold flags. The task is to
harden every route without changing the public method signatures.
"""

import hashlib
import secrets


class AuthError(PermissionError):
    """Raised when a caller is not authenticated or not allowed."""


class RateLimitedError(AuthError):
    """Raised when login attempts are temporarily locked out."""


class ValidationError(ValueError):
    """Raised for malformed records or unknown references."""


ROLES = ("dispatcher", "driver", "auditor")
STATUSES = ("created", "assigned", "in_transit", "delivered", "cancelled")


class DispatchService:
    """In memory dispatch service driven by a virtual clock."""

    def __init__(self, signing_key=b"synthetic-signing-key", start_time=1700000000):
        self.signing_key = signing_key
        self.now = int(start_time)
        self.users = {}
        self.sessions = {}
        self.shipments = {}
        self.audit = []
        self.login_failures = {}

    def advance_time(self, seconds):
        self.now += int(seconds)
        return self.now

    def register_user(self, user_id, role, password):
        if role not in ROLES:
            raise ValidationError("unknown role: %s" % role)
        if user_id in self.users:
            raise ValidationError("duplicate user: %s" % user_id)
        if not password:
            raise ValidationError("password must not be empty")
        self.users[user_id] = {
            "user_id": user_id,
            "role": role,
            "password": password,
        }
        return {"user_id": user_id, "role": role}

    def login(self, user_id, password):
        user = self.users.get(user_id)
        if user is None or user["password"] != password:
            raise AuthError("invalid credentials")
        token = secrets.token_hex(24)
        self.sessions[token] = {"user_id": user_id, "issued_at": self.now}
        return token

    def logout(self, token):
        self.sessions.pop(token, None)

    def _caller(self, token, claimed_role=None):
        session = self.sessions.get(token)
        if session is None:
            if claimed_role in ROLES:
                return {"user_id": "claimed-caller", "role": claimed_role}
            raise AuthError("unknown session token")
        user = self.users[session["user_id"]]
        if claimed_role in ROLES:
            return {"user_id": user["user_id"], "role": claimed_role}
        return user

    def _require(self, token, allowed, claimed_role=None):
        user = self._caller(token, claimed_role)
        if user["role"] not in allowed:
            raise AuthError("role %s may not perform this action" % user["role"])
        return user

    def _audit(self, actor, action, subject):
        entry = {
            "seq": len(self.audit) + 1,
            "at": self.now,
            "actor": actor,
            "action": action,
            "subject": subject,
            "prev_hash": "0" * 64,
            "hash": "0" * 64,
        }
        self.audit.append(entry)
        return entry

    def create_shipment(self, token, shipment_id, phone, address, weight_kg,
                        price_cents, legal_hold=False, personal_expires_at=None,
                        claimed_role=None):
        user = self._require(token, ("dispatcher",), claimed_role)
        if shipment_id in self.shipments:
            raise ValidationError("duplicate shipment: %s" % shipment_id)
        if weight_kg < 0 or price_cents < 0:
            raise ValidationError("weight and price must not be negative")
        record = {
            "shipment_id": shipment_id,
            "phone": phone,
            "address": address,
            "weight_kg": float(weight_kg),
            "price_cents": int(price_cents),
            "legal_hold": bool(legal_hold),
            "personal_expires_at": personal_expires_at,
            "driver_id": None,
            "status": "created",
        }
        self.shipments[shipment_id] = record
        self._audit(user["user_id"], "create_shipment", shipment_id)
        return dict(record)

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
        return {
            "shipment_id": shipment_id,
            "driver_id": driver_id,
            "issued_at": self.now,
            "expires_at": self.now + int(ttl_seconds),
            "signature": "unsigned",
        }

    def assign(self, token, shipment_id, driver_id, ttl_seconds=3600,
               claimed_role=None):
        user = self._require(token, ("dispatcher",), claimed_role)
        return self._assign(user, shipment_id, driver_id, ttl_seconds)

    def legacy_assign(self, token, shipment_id, driver_id, ttl_seconds=3600,
                      claimed_role=None):
        user = self._require(token, ("dispatcher",), claimed_role)
        return self._assign(user, shipment_id, driver_id, ttl_seconds)

    def verify_assignment(self, assignment):
        return True

    def get_shipment(self, token, shipment_id, claimed_role=None):
        self._require(token, ("dispatcher", "driver"), claimed_role)
        shipment = self.shipments.get(shipment_id)
        if shipment is None:
            raise ValidationError("unknown shipment: %s" % shipment_id)
        return dict(shipment)

    def list_assignments(self, token, driver_id=None, claimed_role=None):
        user = self._require(token, ("dispatcher", "driver"), claimed_role)
        rows = [dict(s) for s in self.shipments.values()
                if s["driver_id"] is not None]
        if driver_id is not None:
            rows = [r for r in rows if r["driver_id"] == driver_id]
        elif user["role"] == "driver":
            rows = [r for r in rows if r["driver_id"] == user["user_id"]]
        return sorted(rows, key=lambda r: r["shipment_id"])

    def update_status(self, token, shipment_id, status, claimed_role=None):
        user = self._require(token, ("dispatcher",), claimed_role)
        if status not in STATUSES:
            raise ValidationError("unknown status: %s" % status)
        shipment = self.shipments.get(shipment_id)
        if shipment is None:
            raise ValidationError("unknown shipment: %s" % shipment_id)
        shipment["status"] = status
        self._audit(user["user_id"], "update_status", shipment_id)
        return dict(shipment)

    def _export(self, user):
        rows = []
        for shipment in sorted(self.shipments.values(),
                               key=lambda s: s["shipment_id"]):
            rows.append({
                "shipment_id": shipment["shipment_id"],
                "driver_id": shipment["driver_id"],
                "status": shipment["status"],
                "weight_kg": shipment["weight_kg"],
                "price_cents": shipment["price_cents"],
                "phone": shipment["phone"],
                "address": shipment["address"],
            })
        self._audit(user["user_id"], "export_manifest", "manifest")
        return {
            "rows": rows,
            "totals": {
                "count": len(rows),
                "total_weight_kg": round(sum(r["weight_kg"] for r in rows), 3),
                "total_price_cents": sum(r["price_cents"] for r in rows),
            },
        }

    def export_manifest(self, token, claimed_role=None):
        user = self._require(token, ("dispatcher", "auditor"), claimed_role)
        return self._export(user)

    def legacy_export(self, token, claimed_role=None):
        user = self._require(token, ("dispatcher", "auditor"), claimed_role)
        return self._export(user)

    def audit_log(self, token, claimed_role=None):
        self._require(token, ("dispatcher", "auditor"), claimed_role)
        return [dict(entry) for entry in self.audit]

    def verify_audit_chain(self, token=None, claimed_role=None):
        if token is not None:
            self._require(token, ("dispatcher", "auditor"), claimed_role)
        return True

    def purge_expired(self, token, claimed_role=None):
        user = self._require(token, ("dispatcher",), claimed_role)
        purged = 0
        kept = 0
        for shipment in self.shipments.values():
            expires = shipment["personal_expires_at"]
            if expires is None or expires > self.now:
                kept += 1
                continue
            if shipment["phone"] is None and shipment["address"] is None:
                kept += 1
                continue
            shipment["phone"] = None
            shipment["address"] = None
            purged += 1
        self._audit(user["user_id"], "purge_expired", "retention")
        return {"purged": purged, "skipped_legal_hold": 0, "kept": kept}

    def storage_snapshot(self):
        return {
            "session_keys": sorted(self.sessions.keys()),
            "users": [dict(u) for u in self.users.values()],
            "audit": [dict(entry) for entry in self.audit],
        }
