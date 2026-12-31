"""Cache shapes and the live Redis board summary publisher.

The depot cache holds short lived board summaries between manifest
pulls. Keys are namespaced per desk concern and every entry carries
an expiry, so a stale summary can never outlive the shift that
produced it. When REDIS_HOST is present the publisher talks to a
real Redis server through the redis-py client over TCP. The small
in memory cache remains only for local runs with no cache server
configured in the environment.
"""

import json
import os

NAMESPACE = "dispatch"
DEFAULT_TTL_SECONDS = 300


def session_key(token_digest):
    return "%s:session:%s" % (NAMESPACE, token_digest)


def assignment_key(shipment_id):
    return "%s:assignment:%s" % (NAMESPACE, shipment_id)


def manifest_key(depot_name):
    slug = str(depot_name).strip().lower().replace(" ", "-")
    return "%s:manifest:%s" % (NAMESPACE, slug)


def rate_limit_key(user_id):
    return "%s:login:%s" % (NAMESPACE, user_id)


def driver_board_key(driver_id):
    return "%s:board:%s" % (NAMESPACE, driver_id)


class DeskCache:
    """Expiring in memory cache driven by the service clock."""

    def __init__(self, default_ttl=DEFAULT_TTL_SECONDS):
        self.default_ttl = int(default_ttl)
        self.entries = {}
        self.hits = 0
        self.misses = 0

    def set(self, key, value, now, ttl_seconds=None):
        """Store a value until now plus its time to live."""
        ttl = self.default_ttl if ttl_seconds is None else int(ttl_seconds)
        self.entries[key] = {"value": value, "expires_at": int(now) + ttl}
        return value

    def get(self, key, now):
        """Return a cached value, or None when absent or expired."""
        entry = self.entries.get(key)
        if entry is None or int(now) >= entry["expires_at"]:
            self.misses += 1
            if entry is not None:
                del self.entries[key]
            return None
        self.hits += 1
        return entry["value"]

    def delete(self, key):
        """Remove one key, returning True when it was present."""
        return self.entries.pop(key, None) is not None

    def delete_prefix(self, prefix):
        """Remove every key under a prefix and return the count."""
        keys = [key for key in self.entries if key.startswith(prefix)]
        for key in keys:
            del self.entries[key]
        return len(keys)

    def remaining_ttl(self, key, now):
        """Return seconds before a key expires, or zero."""
        entry = self.entries.get(key)
        if entry is None:
            return 0
        return max(0, entry["expires_at"] - int(now))

    def evict_expired(self, now):
        """Drop expired entries and return how many went."""
        keys = [key for key, entry in self.entries.items()
                if int(now) >= entry["expires_at"]]
        for key in keys:
            del self.entries[key]
        return len(keys)

    def stats(self):
        """Return hit, miss and size counters for the dashboard."""
        return {"hits": self.hits, "misses": self.misses,
                "entries": len(self.entries)}

    def clear(self):
        self.entries.clear()
        self.hits = 0
        self.misses = 0


def connect_redis(env=None):
    """Open a redis-py client from REDIS_HOST style environment values."""
    import redis

    source = os.environ if env is None else env
    return redis.Redis(
        host=source.get("REDIS_HOST", "localhost"),
        port=int(source.get("REDIS_PORT", "6379")),
        db=int(source.get("REDIS_DB", "0")),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def ping_redis(env=None):
    """Ping the configured Redis server over TCP and close the client."""
    client = connect_redis(env)
    try:
        return bool(client.ping())
    finally:
        client.close()


BOARD_INDEX_KEY = "dispatch:board:index"
BOARD_PROBE_KEY = "dispatch:board:probe"


def publish_board_summary(depot_name, totals, assignment_count,
                          env=None, ttl_seconds=DEFAULT_TTL_SECONDS):
    """Publish manifest totals to Redis and read them back.

    The round trip issues ping, setex, sadd, get and delete against
    the live server: the summary lands under the manifest key with
    a TTL, the key joins the board index set, the value is read
    back for comparison, and a short lived probe key is removed.
    """
    client = connect_redis(env)
    try:
        key = manifest_key(depot_name)
        payload = {
            "totals": totals,
            "assignment_count": int(assignment_count),
            "depot": depot_name,
        }
        ping_ok = bool(client.ping())
        client.setex(key, int(ttl_seconds),
                     json.dumps(payload, sort_keys=True))
        client.sadd(BOARD_INDEX_KEY, key)
        raw = client.get(key)
        client.setex(BOARD_PROBE_KEY, 30, "ready")
        probe_deleted = client.delete(BOARD_PROBE_KEY)
        ttl = client.ttl(key)
        return {
            "backend": "redis",
            "ping": ping_ok,
            "key": key,
            "index_key": BOARD_INDEX_KEY,
            "ttl_seconds": int(ttl),
            "probe_deleted": int(probe_deleted),
            "totals": json.loads(raw)["totals"] if raw else None,
        }
    finally:
        client.close()
