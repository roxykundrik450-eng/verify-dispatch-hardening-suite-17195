"""Older partner routes kept for depot integrations.

Two routes predate the current desk layout: partner systems still
assign drivers and pull manifests through them, so they stay wired to
the same service operations and the same route role tables as the
newer endpoints. Response shapes match the current routes field for
field so partners can migrate at their own pace.
"""

from .auth_rbac import LEGACY_ASSIGN_ROLES, LEGACY_EXPORT_ROLES

LEGACY_ROUTES = ("legacy_assign", "legacy_export")


def legacy_assign(service, token, shipment_id, driver_id,
                  ttl_seconds=3600, claimed_role=None):
    """Assign a driver through the older partner route."""
    user = service._require(token, LEGACY_ASSIGN_ROLES, claimed_role)
    return service._assign(user, shipment_id, driver_id, ttl_seconds)


def legacy_export(service, token, claimed_role=None):
    """Pull the manifest through the older partner route."""
    user = service._require(token, LEGACY_EXPORT_ROLES, claimed_role)
    return service._export(user)


def route_catalog():
    """Return the older routes and their role tables for partners."""
    return {
        "legacy_assign": list(LEGACY_ASSIGN_ROLES),
        "legacy_export": list(LEGACY_EXPORT_ROLES),
    }


def is_legacy_route(route_name):
    """Return True when a route name belongs to the older surface."""
    return route_name in LEGACY_ROUTES
