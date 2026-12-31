"""Repository layer and the Postgres shapes behind the desk.

The running desk keeps records in memory for the shift, while the
depot database mirrors the same tables for reporting. This module
owns both sides of that contract: an in memory repository with the
table layout the service uses, parameterized SQL builders whose
column lists match db/init so the two never drift apart, and a live
store that connects through the pg8000 DB-API driver whenever the
PGHOST environment variable names a real PostgreSQL server. Board
writes land in one transaction and every cursor and connection is
closed in a finally block.
"""

import os

TABLES = ("users", "sessions", "shipments", "assignments",
          "audit_entries", "login_attempts")

USER_COLUMNS = ("user_id", "role", "password")
SHIPMENT_COLUMNS = ("shipment_id", "phone", "address", "weight_kg",
                    "price_cents", "legal_hold", "personal_expires_at",
                    "driver_id", "status")
AUDIT_COLUMNS = ("seq", "at", "actor", "action", "subject",
                 "prev_hash", "hash")


class InMemoryRepository:
    """Table shaped record storage for one dispatch desk."""

    def __init__(self):
        self.users = {}
        self.shipments = {}

    def add_user(self, row):
        self.users[row["user_id"]] = row
        return row

    def get_user(self, user_id):
        return self.users.get(user_id)

    def list_users(self, role=None):
        rows = [dict(row) for row in self.users.values()]
        if role is not None:
            rows = [row for row in rows if row["role"] == role]
        return sorted(rows, key=lambda row: row["user_id"])

    def add_shipment(self, row):
        self.shipments[row["shipment_id"]] = row
        return row

    def get_shipment(self, shipment_id):
        return self.shipments.get(shipment_id)

    def list_shipments(self, status=None, driver_id=None):
        rows = [dict(row) for row in self.shipments.values()]
        if status is not None:
            rows = [row for row in rows if row["status"] == status]
        if driver_id is not None:
            rows = [row for row in rows if row["driver_id"] == driver_id]
        return sorted(rows, key=lambda row: row["shipment_id"])

    def snapshot(self):
        """Return a deep enough copy to roll back a failed batch."""
        return {
            "users": {key: dict(row) for key, row in self.users.items()},
            "shipments": {key: dict(row)
                          for key, row in self.shipments.items()},
        }

    def restore(self, snapshot):
        """Replace table contents from an earlier snapshot."""
        self.users = {key: dict(row)
                      for key, row in snapshot["users"].items()}
        self.shipments = {key: dict(row) for key, row
                          in snapshot["shipments"].items()}

    def counts(self):
        return {"users": len(self.users),
                "shipments": len(self.shipments)}


def _bind_names(columns):
    return ", ".join("%%(%s)s" % column for column in columns)


def insert_user_sql():
    """Parameterized insert for the users table."""
    return "INSERT INTO users (%s) VALUES (%s)" % (
        ", ".join(USER_COLUMNS), _bind_names(USER_COLUMNS))


def insert_shipment_sql():
    """Parameterized insert for the shipments table."""
    return "INSERT INTO shipments (%s) VALUES (%s)" % (
        ", ".join(SHIPMENT_COLUMNS), _bind_names(SHIPMENT_COLUMNS))


def update_shipment_status_sql():
    """Parameterized status update keyed by shipment id."""
    return ("UPDATE shipments SET status = %(status)s, "
            "driver_id = %(driver_id)s "
            "WHERE shipment_id = %(shipment_id)s")


def insert_audit_sql():
    """Parameterized insert for one day book entry."""
    return "INSERT INTO audit_entries (%s) VALUES (%s)" % (
        ", ".join(AUDIT_COLUMNS), _bind_names(AUDIT_COLUMNS))


def manifest_totals_sql():
    """Reconciliation totals straight from the shipments table."""
    return ("SELECT COUNT(*) AS count, "
            "COALESCE(SUM(weight_kg), 0) AS total_weight_kg, "
            "COALESCE(SUM(price_cents), 0) AS total_price_cents "
            "FROM shipments")


def retention_due_sql():
    """Shipments whose contact expiry has arrived by a given instant."""
    return ("SELECT shipment_id FROM shipments "
            "WHERE personal_expires_at IS NOT NULL "
            "AND personal_expires_at <= %(now)s "
            "AND (phone IS NOT NULL OR address IS NOT NULL) "
            "ORDER BY shipment_id")


def driver_board_sql():
    """Assigned shipments for one driver, board order."""
    return ("SELECT %s FROM shipments WHERE driver_id = %%(driver_id)s "
            "ORDER BY shipment_id" % ", ".join(SHIPMENT_COLUMNS))


def shipment_params(row):
    """Pick shipment columns from a record for the SQL builders."""
    return {column: row.get(column) for column in SHIPMENT_COLUMNS}


def audit_params(entry):
    """Pick audit columns from an entry for the SQL builders."""
    return {column: entry.get(column) for column in AUDIT_COLUMNS}


def connection_settings(values=None):
    """Return database connection settings with depot defaults."""
    settings = {"host": "postgres", "port": 5432, "dbname": "dispatch",
                "user": "dispatch"}
    settings.update(dict(values or {}))
    settings["port"] = int(settings["port"])
    return settings


def connect_postgres(env=None):
    """Open a pg8000 DB-API connection from PG style environment values."""
    import pg8000.dbapi

    source = os.environ if env is None else env
    return pg8000.dbapi.connect(
        host=source.get("PGHOST", "localhost"),
        port=int(source.get("PGPORT", "5432")),
        database=source.get("PGDATABASE", "dispatch"),
        user=source.get("PGUSER", "dispatch"),
        password=source.get("PGPASSWORD", "dispatch"),
        timeout=10,
    )


def ping_postgres(env=None):
    """Run SELECT 1 on the configured server and close the connection."""
    connection = connect_postgres(env)
    try:
        cursor = connection.cursor()
        try:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
            return bool(row and row[0] == 1)
        finally:
            cursor.close()
    finally:
        connection.close()


UPSERT_USER = (
    "INSERT INTO users (user_id, role, password) VALUES (%s, %s, %s) "
    "ON CONFLICT (user_id) DO UPDATE SET role = EXCLUDED.role, "
    "password = EXCLUDED.password"
)
UPSERT_SHIPMENT = (
    "INSERT INTO shipments (shipment_id, phone, address, weight_kg, "
    "price_cents, legal_hold, personal_expires_at, driver_id, status) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (shipment_id) DO UPDATE SET phone = EXCLUDED.phone, "
    "address = EXCLUDED.address, weight_kg = EXCLUDED.weight_kg, "
    "price_cents = EXCLUDED.price_cents, "
    "legal_hold = EXCLUDED.legal_hold, "
    "personal_expires_at = EXCLUDED.personal_expires_at, "
    "driver_id = EXCLUDED.driver_id, status = EXCLUDED.status, "
    "updated_at = now()"
)
INSERT_ASSIGNMENT = (
    "INSERT INTO assignments (shipment_id, driver_id, issued_at, "
    "expires_at, signature) VALUES (%s, %s, %s, %s, %s) RETURNING "
    "assignment_id"
)
INSERT_AUDIT_LIVE = (
    "INSERT INTO audit_entries (seq, at, actor, action, subject, "
    "prev_hash, hash) VALUES ((SELECT COALESCE(MAX(seq), 0) + 1 FROM "
    "audit_entries), %s, %s, %s, %s, %s, %s) RETURNING seq"
)


def _stored_password(user):
    """Return the at rest password value a user row carries."""
    return user.get("password_hash") or user.get("password") or ""


class PostgresBoardStore:
    """Transactional board writes against a real PostgreSQL server."""

    def __init__(self, connection):
        self.connection = connection

    def save_board(self, users, shipments, assignments, audit_entries):
        """Upsert roster and shipments, append slips and day book rows.

        Assignment slips and audit entries passed here are the ones
        not yet persisted, so each call appends exactly those rows.
        The whole board lands in one transaction.
        """
        cursor = self.connection.cursor()
        try:
            for user in users:
                cursor.execute(UPSERT_USER, (
                    user["user_id"], user["role"],
                    _stored_password(user)))
            for shipment in shipments:
                cursor.execute(UPSERT_SHIPMENT, (
                    shipment["shipment_id"], shipment.get("phone"),
                    shipment.get("address"),
                    float(shipment["weight_kg"]),
                    int(shipment["price_cents"]),
                    bool(shipment.get("legal_hold", False)),
                    shipment.get("personal_expires_at"),
                    shipment.get("driver_id"),
                    shipment.get("status", "created")))
            assignment_ids = []
            for slip in assignments:
                cursor.execute(INSERT_ASSIGNMENT, (
                    slip["shipment_id"], slip["driver_id"],
                    int(slip["issued_at"]), int(slip["expires_at"]),
                    str(slip.get("signature", ""))))
                assignment_ids.append(cursor.fetchone()[0])
            audit_seqs = []
            for entry in audit_entries:
                cursor.execute(INSERT_AUDIT_LIVE, (
                    int(entry["at"]), entry["actor"], entry["action"],
                    entry["subject"], entry["prev_hash"],
                    entry["hash"]))
                audit_seqs.append(cursor.fetchone()[0])
            cursor.execute("SELECT COUNT(*) FROM shipments")
            shipment_rows = cursor.fetchone()[0]
            self.connection.commit()
            return {
                "backend": "postgres",
                "users": len(users),
                "shipments": len(shipments),
                "shipment_rows": shipment_rows,
                "assignment_ids": assignment_ids,
                "audit_seqs": audit_seqs,
            }
        except Exception:
            self.connection.rollback()
            raise
        finally:
            cursor.close()


def save_board_live(users, shipments, assignments, audit_entries,
                    env=None):
    """Persist one board snapshot and always close the connection."""
    connection = connect_postgres(env)
    try:
        store = PostgresBoardStore(connection)
        return store.save_board(users, shipments, assignments,
                                audit_entries)
    finally:
        connection.close()
