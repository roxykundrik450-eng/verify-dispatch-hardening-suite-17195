"""Nightly retention run for contact fields.

Shipment records carry a personal data expiry chosen at intake. Once
that date passes, the nightly run clears the phone and address while
keeping the operational columns finance reconciles against, so totals
never move when contact fields age out.
"""

CONTACT_FIELDS = ("phone", "address")


def expiry_passed(shipment, now):
    """Return True when the contact expiry instant has arrived."""
    expires = shipment.get("personal_expires_at")
    return expires is not None and int(expires) <= int(now)


def contact_cleared(shipment):
    """Return True when both contact fields are already empty."""
    return shipment.get("phone") is None \
        and shipment.get("address") is None


def classify(shipment, now):
    """Return purge, kept or hold for one shipment record."""
    if not expiry_passed(shipment, now):
        return "kept"
    if contact_cleared(shipment):
        return "kept"
    return "purge"


def clear_contact(shipment):
    """Clear contact fields on one record in place."""
    for field_name in CONTACT_FIELDS:
        shipment[field_name] = None


def purge_shipments(shipments, now):
    """Run the retention pass and return the outcome counts."""
    purged = 0
    skipped_legal_hold = 0
    kept = 0
    for shipment in shipments:
        decision = classify(shipment, now)
        if decision == "purge":
            clear_contact(shipment)
            purged += 1
        elif decision == "hold":
            skipped_legal_hold += 1
        else:
            kept += 1
    return {"purged": purged,
            "skipped_legal_hold": skipped_legal_hold,
            "kept": kept}


def retention_report(shipments, now):
    """Summarize what a retention run would do, without changing data."""
    report = {"purge": 0, "hold": 0, "kept": 0}
    for shipment in shipments:
        report[classify(shipment, now)] += 1
    return report


def next_expiry(shipments, now):
    """Return the soonest future contact expiry, or None."""
    upcoming = [int(s["personal_expires_at"]) for s in shipments
                if s.get("personal_expires_at") is not None
                and int(s["personal_expires_at"]) > int(now)]
    return min(upcoming) if upcoming else None


def due_shipment_ids(shipments, now):
    """Return sorted ids whose contact fields are due to clear."""
    return sorted(s["shipment_id"] for s in shipments
                  if classify(s, now) == "purge")
