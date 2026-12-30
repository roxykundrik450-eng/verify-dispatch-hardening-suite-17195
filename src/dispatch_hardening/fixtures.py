"""Deterministic seed data for the dispatch workspace.

Every name, phone number and street below is invented for this task.
Phone numbers use the reserved 555 exchange pattern and addresses use
fictional depot streets, so no real customer record can appear here.
The same seed always regenerates the same board, which lets the
morning replay compare manifests byte for byte.
"""

import hashlib
import json
import random

STREETS = ("Depot Row", "Harbor Lane", "Quarry Road", "Signal Street")
BASE_TIME = 1700000000


def synthetic_shipments(seed=17195, count=12):
    """Return count seeded shipment intake rows."""
    rng = random.Random(seed)
    rows = []
    for index in range(count):
        rows.append({
            "shipment_id": "SHP-%03d" % (index + 1),
            "phone": "+1-555-01%02d-%04d" % (index % 100, 1000 + index * 37),
            "address": "%d %s, Example City" % (10 + index * 3,
                                                STREETS[index % 4]),
            "weight_kg": round(rng.uniform(0.5, 40.0), 3),
            "price_cents": rng.randrange(500, 20000),
            "legal_hold": index % 5 == 0,
            "personal_expires_at": BASE_TIME + (index - 4) * 86400,
        })
    return rows


def seed_digest(seed=17195):
    """Return the SHA-256 digest of the seeded shipment rows."""
    payload = json.dumps(synthetic_shipments(seed), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def synthetic_users():
    """Return the seeded staff roster without any passwords."""
    return [
        {"user_id": "dispatcher-1", "role": "dispatcher"},
        {"user_id": "dispatcher-2", "role": "dispatcher"},
        {"user_id": "driver-1", "role": "driver"},
        {"user_id": "driver-2", "role": "driver"},
        {"user_id": "driver-3", "role": "driver"},
        {"user_id": "auditor-1", "role": "auditor"},
    ]


def driver_roster():
    """Return seeded driver ids in board order."""
    return [row["user_id"] for row in synthetic_users()
            if row["role"] == "driver"]


def shipment_batches(seed=17195, batch_size=4):
    """Split seeded shipments into intake batches."""
    rows = synthetic_shipments(seed)
    size = max(1, int(batch_size))
    return [rows[start:start + size]
            for start in range(0, len(rows), size)]


def fixture_manifest(seed=17195):
    """Summarize the seeded board for replay comparisons."""
    rows = synthetic_shipments(seed)
    return {
        "seed": seed,
        "shipments": len(rows),
        "digest": seed_digest(seed),
        "total_weight_kg": round(sum(r["weight_kg"] for r in rows), 3),
        "total_price_cents": sum(r["price_cents"] for r in rows),
        "legal_hold_count": sum(1 for r in rows if r["legal_hold"]),
        "streets": sorted({r["address"].split(",")[0].split(" ", 1)[1]
                           for r in rows}),
    }


def validate_fixture_rows(rows):
    """Return a list of problems with seeded intake rows."""
    problems = []
    seen = set()
    for row in rows:
        if row["shipment_id"] in seen:
            problems.append("duplicate %s" % row["shipment_id"])
        seen.add(row["shipment_id"])
        if "555" not in row["phone"]:
            problems.append("phone outside reserved range: %s"
                            % row["shipment_id"])
        if "Example City" not in row["address"]:
            problems.append("address outside fixture city: %s"
                            % row["shipment_id"])
        if row["weight_kg"] < 0 or row["price_cents"] < 0:
            problems.append("negative measure: %s" % row["shipment_id"])
    return problems
