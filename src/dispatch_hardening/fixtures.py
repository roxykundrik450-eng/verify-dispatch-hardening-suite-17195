"""Deterministic synthetic seed data for the dispatch workspace.

Every name, phone number and street below is invented for this task.
Phone numbers use the reserved 555 exchange pattern and addresses use
fictional depot streets, so no real customer record can appear here.
"""

import hashlib
import json
import random


def synthetic_shipments(seed=17195, count=12):
    rng = random.Random(seed)
    streets = ["Depot Row", "Harbor Lane", "Quarry Road", "Signal Street"]
    rows = []
    for index in range(count):
        rows.append({
            "shipment_id": "SHP-%03d" % (index + 1),
            "phone": "+1-555-01%02d-%04d" % (index % 100, 1000 + index * 37),
            "address": "%d %s, Example City" % (10 + index * 3, streets[index % 4]),
            "weight_kg": round(rng.uniform(0.5, 40.0), 3),
            "price_cents": rng.randrange(500, 20000),
            "legal_hold": index % 5 == 0,
            "personal_expires_at": 1700000000 + (index - 4) * 86400,
        })
    return rows


def seed_digest(seed=17195):
    payload = json.dumps(synthetic_shipments(seed), sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
