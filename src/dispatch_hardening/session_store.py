"""Session table for staff signed in at the dispatch desk.

A session row remembers who signed in and when, so route handlers can
resolve a presented token back to a staff account and the shift report
can count who is on the board. Rows live in a dictionary keyed by the
token text handed out at sign in.
"""

import secrets


def new_token():
    """Mint a fresh session token for a sign in."""
    return secrets.token_urlsafe(32)


class SessionStore:
    """In memory session rows keyed by presented token."""

    def __init__(self):
        self.records = {}

    def put(self, token, user_id, issued_at):
        """Record a session and return the stored row."""
        row = {"user_id": user_id, "issued_at": int(issued_at)}
        self.records[token] = row
        return row

    def get(self, token, now=None, ttl_seconds=None):
        """Return the session row for token, or None when absent."""
        if token is None:
            return None
        return self.records.get(token)

    def revoke(self, token):
        """Drop one session, returning True when a row was removed."""
        return self.records.pop(token, None) is not None

    def revoke_user(self, user_id):
        """Drop every session for one account and return the count."""
        keys = [key for key, row in self.records.items()
                if row["user_id"] == user_id]
        for key in keys:
            del self.records[key]
        return len(keys)

    def keys(self):
        """Return the sorted session keys for storage reports."""
        return sorted(self.records.keys())

    def rows(self):
        """Return copies of every session row, oldest first."""
        ordered = sorted(self.records.values(),
                         key=lambda row: row["issued_at"])
        return [dict(row) for row in ordered]

    def count_for_user(self, user_id):
        """Return how many live sessions one account holds."""
        return sum(1 for row in self.records.values()
                   if row["user_id"] == user_id)

    def active_users(self):
        """Return sorted account ids with at least one session."""
        return sorted({row["user_id"] for row in self.records.values()})

    def oldest_issued_at(self):
        """Return the earliest issue time, or None when empty."""
        if not self.records:
            return None
        return min(row["issued_at"] for row in self.records.values())

    def prune_issued_before(self, cutoff):
        """Remove rows issued before cutoff and return the count."""
        keys = [key for key, row in self.records.items()
                if row["issued_at"] < int(cutoff)]
        for key in keys:
            del self.records[key]
        return len(keys)

    def __len__(self):
        return len(self.records)

    def __contains__(self, token):
        return token in self.records
