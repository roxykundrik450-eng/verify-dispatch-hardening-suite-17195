"""Operating settings for one depot dispatch desk.

The defaults match the printed route card used by the morning shift:
sessions last a working day, assignment slips stay valid for an hour,
and the nightly retention run clears contact fields in batches. A
deployment can override any value through a plain mapping, which keeps
this module free of environment access and easy to exercise in tests.
"""

from dataclasses import dataclass, field

from .errors import ValidationError

DEFAULT_DEPOT_NAME = "Example City depot"
DEFAULT_TIMEZONE_LABEL = "depot local time"
MANIFEST_COLUMNS = (
    "shipment_id", "driver_id", "status", "weight_kg", "price_cents",
    "phone", "address",
)


@dataclass
class ServiceConfig:
    """Tunable numbers for sessions, sign in, slips and retention."""

    depot_name: str = DEFAULT_DEPOT_NAME
    session_ttl_seconds: int = 8 * 3600
    max_failed_logins: int = 5
    login_window_seconds: int = 10 * 60
    login_lock_seconds: int = 15 * 60
    assignment_ttl_seconds: int = 3600
    manifest_page_size: int = 200
    retention_batch_size: int = 500
    vehicle_capacity_kg: float = 1200.0
    currency_code: str = "USD"
    timezone_label: str = DEFAULT_TIMEZONE_LABEL
    manifest_columns: tuple = field(default_factory=lambda: MANIFEST_COLUMNS)

    def validate(self):
        """Check the settings hang together and return this config."""
        positive = (
            "session_ttl_seconds", "max_failed_logins",
            "login_window_seconds", "login_lock_seconds",
            "assignment_ttl_seconds", "manifest_page_size",
            "retention_batch_size",
        )
        for name in positive:
            if int(getattr(self, name)) <= 0:
                raise ValidationError("%s must be positive" % name)
        if self.vehicle_capacity_kg <= 0:
            raise ValidationError("vehicle capacity must be positive")
        if not self.depot_name.strip():
            raise ValidationError("depot name must not be blank")
        if len(self.currency_code) != 3:
            raise ValidationError("currency code must be three letters")
        missing = [c for c in MANIFEST_COLUMNS
                   if c not in self.manifest_columns]
        if missing:
            raise ValidationError("manifest columns missing: %s" % missing)
        return self

    @classmethod
    def from_mapping(cls, values):
        """Build a config from a mapping, ignoring unknown keys."""
        known = {name for name in cls.__dataclass_fields__}
        picked = {key: value for key, value in dict(values or {}).items()
                  if key in known}
        if "manifest_columns" in picked:
            picked["manifest_columns"] = tuple(picked["manifest_columns"])
        return cls(**picked).validate()

    def as_dict(self):
        """Return a plain dictionary copy for reports and handouts."""
        return {
            "depot_name": self.depot_name,
            "session_ttl_seconds": self.session_ttl_seconds,
            "max_failed_logins": self.max_failed_logins,
            "login_window_seconds": self.login_window_seconds,
            "login_lock_seconds": self.login_lock_seconds,
            "assignment_ttl_seconds": self.assignment_ttl_seconds,
            "manifest_page_size": self.manifest_page_size,
            "retention_batch_size": self.retention_batch_size,
            "vehicle_capacity_kg": self.vehicle_capacity_kg,
            "currency_code": self.currency_code,
            "timezone_label": self.timezone_label,
            "manifest_columns": list(self.manifest_columns),
        }

    def session_deadline(self, issued_at):
        """Return the instant a session issued at issued_at ends."""
        return int(issued_at) + self.session_ttl_seconds

    def assignment_deadline(self, issued_at, ttl_seconds=None):
        """Return the instant an assignment slip stops being valid."""
        ttl = self.assignment_ttl_seconds if ttl_seconds is None \
            else int(ttl_seconds)
        return int(issued_at) + ttl

    def lock_deadline(self, locked_at):
        """Return the instant a sign in pause lifts."""
        return int(locked_at) + self.login_lock_seconds


def default_config():
    """Return a validated copy of the route card defaults."""
    return ServiceConfig().validate()
