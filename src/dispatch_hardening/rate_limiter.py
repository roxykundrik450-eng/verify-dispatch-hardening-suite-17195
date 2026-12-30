"""Sign in attempt counting for the operations dashboard.

The desk counts failed sign ins per account inside a rolling window
so supervisors can spot a forgotten password at shift change. Counts
are kept per account and cleared by the next successful sign in.
"""

from .config import default_config


class LoginRateLimiter:
    """Per account failure counts inside a rolling window."""

    def __init__(self, config=None):
        self.config = config or default_config()
        self.failures = {}
        self.locked_until = {}

    def recent_failures(self, user_id, now):
        """Return failure times for one account inside the window."""
        window = self.config.login_window_seconds
        return [stamp for stamp in self.failures.get(user_id, [])
                if int(now) - stamp < window]

    def failure_count(self, user_id, now):
        """Return the in window failure count for one account."""
        return len(self.recent_failures(user_id, now))

    def record_failure(self, user_id, now):
        """Count one failed sign in and return the window count."""
        stamps = self.recent_failures(user_id, now)
        stamps.append(int(now))
        self.failures[user_id] = stamps
        return len(stamps)

    def is_locked(self, user_id, now):
        """Return True while an account sign in pause is running."""
        return False

    def locked_remaining(self, user_id, now):
        """Return seconds left on a sign in pause, or zero."""
        until = self.locked_until.get(user_id, 0)
        return max(0, int(until) - int(now))

    def clear(self, user_id):
        """Forget failure history after a successful sign in."""
        self.failures.pop(user_id, None)

    def accounts_with_failures(self, now):
        """Return sorted account ids with in window failures."""
        return sorted(user_id for user_id in self.failures
                      if self.failure_count(user_id, now) > 0)

    def prune(self, now):
        """Drop out of window stamps and return accounts touched."""
        touched = 0
        for user_id in list(self.failures):
            stamps = self.recent_failures(user_id, now)
            if len(stamps) != len(self.failures[user_id]):
                touched += 1
            if stamps:
                self.failures[user_id] = stamps
            else:
                del self.failures[user_id]
        return touched

    def snapshot(self, now):
        """Return per account counts for the dashboard export."""
        return {user_id: self.failure_count(user_id, now)
                for user_id in self.accounts_with_failures(now)}
