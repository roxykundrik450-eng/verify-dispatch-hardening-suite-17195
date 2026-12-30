"""Manifest building and reconciliation for the finance desk.

A manifest lists every shipment on the board with operational columns
the finance desk reconciles against the day book: count, total weight
and total price must match the underlying records to the cent and to
the gram, whatever presentation the contact columns use.
"""

from .pii_masker import format_address, format_phone

ROW_COLUMNS = ("shipment_id", "driver_id", "status", "weight_kg",
               "price_cents", "phone", "address")


def manifest_row(shipment):
    """Build one manifest row from a shipment record."""
    return {
        "shipment_id": shipment["shipment_id"],
        "driver_id": shipment["driver_id"],
        "status": shipment["status"],
        "weight_kg": shipment["weight_kg"],
        "price_cents": shipment["price_cents"],
        "phone": format_phone(shipment["phone"]),
        "address": format_address(shipment["address"]),
    }


def totals_for(rows):
    """Return reconciliation totals for manifest rows."""
    return {
        "count": len(rows),
        "total_weight_kg": round(sum(r["weight_kg"] for r in rows), 3),
        "total_price_cents": sum(r["price_cents"] for r in rows),
    }


def build_manifest(shipments):
    """Build the full manifest dictionary from shipment records."""
    ordered = sorted(shipments, key=lambda row: row["shipment_id"])
    rows = [manifest_row(shipment) for shipment in ordered]
    return {"rows": rows, "totals": totals_for(rows)}


def reconcile(manifest, shipments):
    """Return True when manifest totals match the source records."""
    expected = totals_for([manifest_row(s) for s in shipments])
    return manifest.get("totals") == expected


def summary_by_status(rows):
    """Count manifest rows per shipment status."""
    counts = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    return counts


def summary_by_driver(rows):
    """Count assigned manifest rows per driver id."""
    counts = {}
    for row in rows:
        if row["driver_id"] is not None:
            counts[row["driver_id"]] = counts.get(row["driver_id"], 0) + 1
    return counts


def page_rows(rows, page=1, page_size=200):
    """Return one page of manifest rows with paging metadata."""
    page = max(1, int(page))
    page_size = max(1, int(page_size))
    start = (page - 1) * page_size
    return {
        "rows": rows[start:start + page_size],
        "page": page,
        "page_size": page_size,
        "total_rows": len(rows),
    }


def csv_lines(manifest):
    """Render a manifest as comma separated lines for finance."""
    lines = [",".join(ROW_COLUMNS)]
    for row in manifest["rows"]:
        values = []
        for column in ROW_COLUMNS:
            value = row.get(column)
            text = "" if value is None else str(value)
            if "," in text:
                text = '"%s"' % text.replace('"', '""')
            values.append(text)
        lines.append(",".join(values))
    return lines


def heaviest_row(rows):
    """Return the manifest row with the greatest weight, or None."""
    if not rows:
        return None
    return max(rows, key=lambda row: row["weight_kg"])
