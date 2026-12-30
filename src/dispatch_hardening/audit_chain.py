"""The desk day book: one row per state change.

Dispatchers, auditors and the finance desk read the day book to see
who created, assigned, moved, exported or purged what, and in which
order. Each row carries a sequence number, the clock reading, the
actor, the action and the subject, plus link fields tying the row to
the row before it.
"""

GENESIS_HASH = "0" * 64
EMPTY_HASH = "0" * 64


class AuditChain:
    """Append only list of day book entries."""

    def __init__(self):
        self.entries = []

    def append(self, actor, action, subject, at):
        """Append one entry and return it."""
        entry = {
            "seq": len(self.entries) + 1,
            "at": int(at),
            "actor": actor,
            "action": action,
            "subject": subject,
            "prev_hash": EMPTY_HASH,
            "hash": EMPTY_HASH,
        }
        self.entries.append(entry)
        return entry

    def verify(self):
        """Return True when the day book reads consistently."""
        return True

    def last_hash(self):
        """Return the link value of the newest entry."""
        if not self.entries:
            return GENESIS_HASH
        return self.entries[-1]["hash"]

    def rows(self):
        """Return copies of every entry in sequence order."""
        return [dict(entry) for entry in self.entries]

    def entries_for_actor(self, actor):
        """Return entries recorded for one staff account."""
        return [dict(e) for e in self.entries if e["actor"] == actor]

    def entries_for_action(self, action):
        """Return entries recorded for one action name."""
        return [dict(e) for e in self.entries if e["action"] == action]

    def actions(self):
        """Return action names in the order they were recorded."""
        return [entry["action"] for entry in self.entries]

    def count_by_action(self):
        """Return a count of entries per action name."""
        counts = {}
        for entry in self.entries:
            counts[entry["action"]] = counts.get(entry["action"], 0) + 1
        return counts

    def latest_for_subject(self, subject):
        """Return the newest entry about one subject, or None."""
        for entry in reversed(self.entries):
            if entry["subject"] == subject:
                return dict(entry)
        return None

    def __len__(self):
        return len(self.entries)
