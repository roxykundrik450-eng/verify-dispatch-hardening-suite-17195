"""Cache key shapes and a small in memory cache for the desk.

The depot cache holds short lived board summaries between manifest
pulls. Keys are namespaced per desk concern and every entry carries
an expiry on the same clock the service uses, so a stale summary can
never outlive the shift that produced it.
"""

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
