"""The depot wall clock, kept as a plain second counter.

Dispatch work is planned against shift boundaries, slip expiries and
retention dates, so the service carries its own clock value instead of
reading the host clock on every call. Tests and the morning replay can
move the counter forward in exact steps and watch deadlines land.
"""

import datetime

SECONDS_PER_MINUTE = 60
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 86400


class VirtualClock:
    """A manually advanced clock measured in epoch seconds."""

    def __init__(self, start_time=1700000000):
        self._now = int(start_time)

    @property
    def now(self):
        """Current clock reading in epoch seconds."""
        return self._now

    @now.setter
    def now(self, value):
        self._now = int(value)

    def advance(self, seconds):
        """Move the clock forward and return the new reading."""
        self._now += int(seconds)
        return self._now

    def set_to(self, value):
        """Set the clock to an absolute reading and return it."""
        self._now = int(value)
        return self._now

    def deadline(self, seconds_from_now):
        """Return the reading that is seconds_from_now ahead."""
        return self._now + int(seconds_from_now)

    def elapsed_since(self, earlier):
        """Return seconds between an earlier reading and now."""
        return self._now - int(earlier)

    def is_due(self, instant):
        """Return True when instant has been reached or passed."""
        return instant is not None and int(instant) <= self._now

    def is_before(self, instant):
        """Return True while instant is still in the future."""
        return instant is not None and self._now < int(instant)

    def isoformat(self, instant=None):
        """Render a reading as an ISO 8601 UTC timestamp string."""
        value = self._now if instant is None else int(instant)
        moment = datetime.datetime.fromtimestamp(
            value, tz=datetime.timezone.utc)
        return moment.strftime("%Y-%m-%dT%H:%M:%SZ")

    def date_label(self, instant=None):
        """Render a reading as a YYYY-MM-DD depot date label."""
        value = self._now if instant is None else int(instant)
        moment = datetime.datetime.fromtimestamp(
            value, tz=datetime.timezone.utc)
        return moment.strftime("%Y-%m-%d")

    def start_of_day(self, instant=None):
        """Return the epoch second at the start of the UTC day."""
        value = self._now if instant is None else int(instant)
        return value - (value % SECONDS_PER_DAY)

    def end_of_shift(self, shift_hours=8):
        """Return the reading when a shift starting now would end."""
        return self._now + int(shift_hours) * SECONDS_PER_HOUR


def format_duration(seconds):
    """Render a second count the way the route card prints it."""
    total = int(seconds)
    sign = "-" if total < 0 else ""
    total = abs(total)
    hours, remainder = divmod(total, SECONDS_PER_HOUR)
    minutes, secs = divmod(remainder, SECONDS_PER_MINUTE)
    if hours:
        return "%s%dh %02dm" % (sign, hours, minutes)
    if minutes:
        return "%s%dm %02ds" % (sign, minutes, secs)
    return "%s%ds" % (sign, secs)


def parse_offset(text):
    """Parse offsets such as 90s, 15m, 8h or 2d into seconds."""
    cleaned = str(text).strip().lower()
    if not cleaned:
        raise ValueError("offset must not be blank")
    units = {"s": 1, "m": SECONDS_PER_MINUTE, "h": SECONDS_PER_HOUR,
             "d": SECONDS_PER_DAY}
    suffix = cleaned[-1]
    if suffix in units:
        return int(cleaned[:-1]) * units[suffix]
    return int(cleaned)
