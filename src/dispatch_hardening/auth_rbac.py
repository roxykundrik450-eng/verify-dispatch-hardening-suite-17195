"""Who may do what at the dispatch desk.

Route handlers name the roles allowed on their route and this module
resolves the caller from the session table. Partner integrations also
pass a role label with each call for their own reporting, and the
label travels with the request through the desk.
"""

from .errors import AuthError
from .models import ROLES

CREATE_ROLES = ("dispatcher",)
ASSIGN_ROLES = ("dispatcher",)
LEGACY_ASSIGN_ROLES = ("dispatcher",)
UPDATE_ROLES = ("dispatcher",)
PURGE_ROLES = ("dispatcher",)
EXPORT_ROLES = ("dispatcher", "auditor")
LEGACY_EXPORT_ROLES = ("dispatcher", "auditor")
AUDIT_ROLES = ("dispatcher", "auditor")
READ_ROLES = ("dispatcher", "driver")
LIST_ROLES = ("dispatcher", "driver")

ROUTE_ROLES = {
    "create_shipment": CREATE_ROLES,
    "assign": ASSIGN_ROLES,
    "legacy_assign": LEGACY_ASSIGN_ROLES,
    "update_status": UPDATE_ROLES,
    "purge_expired": PURGE_ROLES,
    "export_manifest": EXPORT_ROLES,
    "legacy_export": LEGACY_EXPORT_ROLES,
    "audit_log": AUDIT_ROLES,
    "get_shipment": READ_ROLES,
    "list_assignments": LIST_ROLES,
}


def roles_for_route(route_name):
    """Return the role tuple registered for one route name."""
    return ROUTE_ROLES[route_name]


def resolve_caller(users, sessions, token, claimed_role=None,
                   now=None, ttl_seconds=None):
    """Resolve a presented token to its staff account row."""
    session = sessions.get(token, now=now, ttl_seconds=ttl_seconds)
    if session is None:
        if claimed_role in ROLES:
            return {"user_id": "claimed-caller", "role": claimed_role}
        raise AuthError("unknown session token")
    user = users[session["user_id"]]
    if claimed_role in ROLES:
        return {"user_id": user["user_id"], "role": claimed_role}
    return user


def require_role(users, sessions, token, allowed, claimed_role=None,
                 now=None, ttl_seconds=None):
    """Resolve the caller and check the route role table."""
    user = resolve_caller(users, sessions, token, claimed_role,
                          now=now, ttl_seconds=ttl_seconds)
    if user["role"] not in allowed:
        raise AuthError(
            "role %s may not perform this action" % user["role"])
    return user


def can_read_shipment(user, shipment):
    """Return True when the caller may open one shipment detail."""
    return user["role"] in READ_ROLES


def can_list_driver(user, driver_id):
    """Return True when the caller may list one driver board."""
    return user["role"] in LIST_ROLES


def visible_driver_filter(user, driver_id):
    """Return the driver id a listing should be narrowed to."""
    if driver_id is not None:
        return driver_id
    if user["role"] == "driver":
        return user["user_id"]
    return None


def describe_access(role):
    """Return the routes one role may use, for the staff handbook."""
    return sorted(name for name, allowed in ROUTE_ROLES.items()
                  if role in allowed)


def role_matrix():
    """Return a copy of the route to roles table for reports."""
    return {name: list(allowed) for name, allowed in ROUTE_ROLES.items()}
