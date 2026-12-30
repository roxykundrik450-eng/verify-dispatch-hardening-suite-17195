"""Route planning helpers for the morning dispatch board.

Stops are placed on a simple depot grid derived from the street name
and house number, which is enough to sequence a van round, estimate
drive time between stops and check a load against vehicle capacity
before slips are printed.
"""

import math

ZONE_CENTERS = {
    "Depot Row": (0.0, 0.0),
    "Harbor Lane": (4.0, 1.5),
    "Quarry Road": (-3.0, 5.0),
    "Signal Street": (2.5, -4.0),
}
AVERAGE_SPEED_KMH = 32.0
STOP_SERVICE_MINUTES = 6.0


def zone_for_address(address):
    """Return the depot zone name matched from an address."""
    if not address:
        return "Depot Row"
    for zone in ZONE_CENTERS:
        if zone in str(address):
            return zone
    return "Depot Row"


def house_number(address):
    """Return the leading house number of an address, or zero."""
    if not address:
        return 0
    head = str(address).strip().split(" ", 1)[0]
    return int(head) if head.isdigit() else 0


def grid_point(address):
    """Return the planning grid coordinates for one address."""
    center_x, center_y = ZONE_CENTERS[zone_for_address(address)]
    offset = (house_number(address) % 40) / 40.0
    return (center_x + offset, center_y + offset / 2.0)


def distance_km(first_address, second_address):
    """Return straight line planning distance between two stops."""
    first_x, first_y = grid_point(first_address)
    second_x, second_y = grid_point(second_address)
    return round(math.hypot(first_x - second_x, first_y - second_y), 3)


def drive_minutes(first_address, second_address):
    """Estimate drive minutes between two stops at depot speed."""
    distance = distance_km(first_address, second_address)
    return round(distance / AVERAGE_SPEED_KMH * 60.0, 1)


def sequence_stops(shipments, depot_address="1 Depot Row, Example City"):
    """Order shipments by nearest neighbour from the depot gate."""
    remaining = list(shipments)
    ordered = []
    current = depot_address
    while remaining:
        nearest = min(
            remaining,
            key=lambda row: (distance_km(current, row.get("address")),
                             row["shipment_id"]))
        ordered.append(nearest)
        remaining.remove(nearest)
        current = nearest.get("address") or current
    return ordered


def route_estimate(shipments):
    """Return distance, drive time and stop count for a round."""
    ordered = sequence_stops(shipments)
    total_km = 0.0
    current = "1 Depot Row, Example City"
    for row in ordered:
        total_km += distance_km(current, row.get("address"))
        current = row.get("address") or current
    drive = total_km / AVERAGE_SPEED_KMH * 60.0
    service = STOP_SERVICE_MINUTES * len(ordered)
    return {
        "stops": len(ordered),
        "distance_km": round(total_km, 3),
        "drive_minutes": round(drive, 1),
        "service_minutes": round(service, 1),
        "total_minutes": round(drive + service, 1),
        "order": [row["shipment_id"] for row in ordered],
    }


def load_factor(shipments, capacity_kg):
    """Return total weight as a fraction of vehicle capacity."""
    if capacity_kg <= 0:
        raise ValueError("capacity must be positive")
    total = sum(float(row["weight_kg"]) for row in shipments)
    return round(total / float(capacity_kg), 4)


def fits_vehicle(shipments, capacity_kg):
    """Return True when the combined load fits one vehicle."""
    return load_factor(shipments, capacity_kg) <= 1.0


def split_by_zone(shipments):
    """Group shipments by depot zone for separate van rounds."""
    grouped = {}
    for row in shipments:
        grouped.setdefault(zone_for_address(row.get("address")),
                           []).append(row)
    return grouped


def priority_order(shipments):
    """Order shipments by price density for the priority board."""
    def density(row):
        weight = max(float(row["weight_kg"]), 0.001)
        return -(int(row["price_cents"]) / weight)
    return sorted(shipments, key=lambda row: (density(row),
                                              row["shipment_id"]))
