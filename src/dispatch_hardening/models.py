"""Record shapes for people, shipments, slips and audit rows.

The desk keeps records as plain dictionaries so the manifest exporter,
the repository layer and the handout printer all read the same fields.
These dataclasses are the one place that knows which fields exist, how
they are cleaned up on intake, and how a row is copied for a caller.
"""

from dataclasses import dataclass

from .errors import ValidationError

ROLES = ("dispatcher", "driver", "auditor")
STATUSES = ("created", "assigned", "in_transit", "delivered", "cancelled")
TERMINAL_STATUSES = ("delivered", "cancelled")
STATUS_FLOW = {
    "created": ("assigned", "cancelled"),
    "assigned": ("in_transit", "cancelled", "created"),
    "in_transit": ("delivered", "cancelled"),
    "delivered": (),
    "cancelled": (),
}


def clean_identifier(value, label):
    """Trim an identifier and reject blanks or embedded spaces."""
    text = str(value).strip() if value is not None else ""
    if not text:
        raise ValidationError("%s must not be blank" % label)
    if any(ch.isspace() for ch in text):
        raise ValidationError("%s must not contain spaces" % label)
    return text


def clean_contact(value):
    """Trim a contact field, keeping None as None."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def check_role(role):
    """Return role when it is a known desk role, else raise."""
    if role not in ROLES:
        raise ValidationError("unknown role: %s" % role)
    return role


def check_status(status):
    """Return status when it is a known shipment status, else raise."""
    if status not in STATUSES:
        raise ValidationError("unknown status: %s" % status)
    return status


def can_transition(current, target):
    """Return True when the route card allows current to target."""
    check_status(current)
    check_status(target)
    return target in STATUS_FLOW[current]


def is_terminal(status):
    """Return True for delivered and cancelled shipments."""
    return status in TERMINAL_STATUSES


@dataclass
class UserRecord:
    """One staff account on the dispatch desk."""

    user_id: str
    role: str
    password: str

    def to_dict(self):
        return {"user_id": self.user_id, "role": self.role,
                "password": self.password}

    @classmethod
    def create(cls, user_id, role, password):
        if not password:
            raise ValidationError("password must not be empty")
        return cls(clean_identifier(user_id, "user id"),
                   check_role(role), password)


@dataclass
class ShipmentRecord:
    """One parcel or pallet moving through the depot."""

    shipment_id: str
    phone: object
    address: object
    weight_kg: float
    price_cents: int
    legal_hold: bool = False
    personal_expires_at: object = None
    driver_id: object = None
    status: str = "created"

    def to_dict(self):
        return {
            "shipment_id": self.shipment_id,
            "phone": self.phone,
            "address": self.address,
            "weight_kg": self.weight_kg,
            "price_cents": self.price_cents,
            "legal_hold": self.legal_hold,
            "personal_expires_at": self.personal_expires_at,
            "driver_id": self.driver_id,
            "status": self.status,
        }

    @classmethod
    def create(cls, shipment_id, phone, address, weight_kg, price_cents,
               legal_hold=False, personal_expires_at=None):
        if float(weight_kg) < 0 or int(price_cents) < 0:
            raise ValidationError("weight and price must not be negative")
        expiry = None if personal_expires_at is None \
            else int(personal_expires_at)
        return cls(
            shipment_id=clean_identifier(shipment_id, "shipment id"),
            phone=clean_contact(phone),
            address=clean_contact(address),
            weight_kg=float(weight_kg),
            price_cents=int(price_cents),
            legal_hold=bool(legal_hold),
            personal_expires_at=expiry,
        )

    @classmethod
    def from_dict(cls, row):
        return cls(
            shipment_id=row["shipment_id"], phone=row.get("phone"),
            address=row.get("address"), weight_kg=float(row["weight_kg"]),
            price_cents=int(row["price_cents"]),
            legal_hold=bool(row.get("legal_hold", False)),
            personal_expires_at=row.get("personal_expires_at"),
            driver_id=row.get("driver_id"),
            status=row.get("status", "created"),
        )


@dataclass
class AssignmentRecord:
    """The slip handed to a driver for one shipment."""

    shipment_id: str
    driver_id: str
    issued_at: int
    expires_at: int
    signature: str

    def to_dict(self):
        return {
            "shipment_id": self.shipment_id,
            "driver_id": self.driver_id,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "signature": self.signature,
        }

    def is_expired(self, now):
        return int(now) >= self.expires_at


@dataclass
class AuditEntry:
    """One line in the desk day book."""

    seq: int
    at: int
    actor: str
    action: str
    subject: str
    prev_hash: str
    hash: str

    def to_dict(self):
        return {
            "seq": self.seq, "at": self.at, "actor": self.actor,
            "action": self.action, "subject": self.subject,
            "prev_hash": self.prev_hash, "hash": self.hash,
        }
