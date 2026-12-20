"""Time handling: UTC instants, IANA zones and integer minutes from a run origin.

Rules (DATABASE.md, SCHEDULING_ENGINE.md):
* Instants are stored in UTC, the event keeps its IANA zone for display and local input.
* Local input without an offset is rejected when it is ambiguous (autumn fold) or does not exist
  (spring gap). Input with an explicit offset is always accepted.
* The solver works with integer minutes from the run origin. Minutes are computed on UTC instants, so
  daylight-saving transitions and midnight need no special case.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class TimeInputError(ValueError):
    """Raised for local times that cannot be converted unambiguously."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise TimeInputError("UNKNOWN_TIMEZONE", f"Unknown IANA time zone: {name}") from exc


def parse_instant(value: str, zone_name: str) -> datetime:
    """Parse an ISO 8601 date-time. Without offset it is interpreted in ``zone_name``.

    Returns an aware datetime in UTC.
    """
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise TimeInputError("INVALID_TIME", f"Not an ISO 8601 date-time: {value}") from exc
    if parsed.tzinfo is not None:
        return parsed.astimezone(UTC)
    return localize(parsed, zone_name)


def localize(naive: datetime, zone_name: str) -> datetime:
    """Attach ``zone_name`` to a naive local time, rejecting gaps and folds."""
    tz = zone(zone_name)
    first = naive.replace(tzinfo=tz, fold=0)
    second = naive.replace(tzinfo=tz, fold=1)
    if first.utcoffset() != second.utcoffset():
        # Either the wall time occurs twice (fold) or not at all (gap).
        roundtrip = first.astimezone(UTC).astimezone(tz).replace(tzinfo=None)
        if roundtrip != naive:
            raise TimeInputError(
                "NONEXISTENT_LOCAL_TIME",
                f"{naive.isoformat()} does not exist in {zone_name} (daylight-saving gap)",
            )
        raise TimeInputError(
            "AMBIGUOUS_LOCAL_TIME",
            f"{naive.isoformat()} occurs twice in {zone_name}; supply an explicit UTC offset",
        )
    return first.astimezone(UTC)


def to_minutes(origin: datetime, instant: datetime) -> int:
    """Whole minutes from ``origin`` to ``instant``, rounding down."""
    delta = instant - origin
    return int(delta.total_seconds() // 60)


def to_minutes_ceil(origin: datetime, instant: datetime) -> int:
    """Whole minutes from ``origin`` to ``instant``, rounding up (used for 'now' bounds)."""
    seconds = (instant - origin).total_seconds()
    whole = int(seconds // 60)
    return whole if seconds == whole * 60 else whole + 1


def from_minutes(origin: datetime, minutes: int) -> datetime:
    return origin + timedelta(minutes=minutes)


def local_text(instant: datetime, zone_name: str) -> str:
    """Local wall time with offset, e.g. ``2027-06-12T18:00:00+02:00``."""
    return instant.astimezone(zone(zone_name)).isoformat()


def iso_utc(instant: datetime | None) -> str | None:
    if instant is None:
        return None
    return instant.astimezone(UTC).isoformat().replace("+00:00", "Z")
