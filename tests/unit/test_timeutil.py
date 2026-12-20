from datetime import UTC, datetime

import pytest

from eventflow_domain.timeutil import TimeInputError, parse_instant, to_minutes, to_minutes_ceil


def test_local_time_is_converted_to_utc():
    assert parse_instant("2027-06-12T18:00", "Europe/Berlin") == datetime(2027, 6, 12, 16, 0, tzinfo=UTC)


def test_explicit_offset_is_accepted():
    assert parse_instant("2027-10-31T02:30+01:00", "Europe/Berlin") == datetime(2027, 10, 31, 1, 30, tzinfo=UTC)


def test_ambiguous_local_time_is_rejected():
    with pytest.raises(TimeInputError) as exc:
        parse_instant("2027-10-31T02:30", "Europe/Berlin")
    assert exc.value.code == "AMBIGUOUS_LOCAL_TIME"


def test_nonexistent_local_time_is_rejected():
    with pytest.raises(TimeInputError) as exc:
        parse_instant("2027-03-28T02:30", "Europe/Berlin")
    assert exc.value.code == "NONEXISTENT_LOCAL_TIME"


def test_minutes_across_dst_and_midnight_use_utc():
    origin = parse_instant("2027-10-30T23:00", "Europe/Berlin")
    after = parse_instant("2027-10-31T03:00", "Europe/Berlin")  # 01:00 CEST->CET adds one hour
    assert to_minutes(origin, after) == 5 * 60


def test_minutes_rounding():
    origin = datetime(2027, 1, 1, tzinfo=UTC)
    instant = datetime(2027, 1, 1, 0, 1, 30, tzinfo=UTC)
    assert to_minutes(origin, instant) == 1
    assert to_minutes_ceil(origin, instant) == 2


def test_unknown_zone():
    with pytest.raises(TimeInputError) as exc:
        parse_instant("2027-06-12T18:00", "Mars/Olympus")
    assert exc.value.code == "UNKNOWN_TIMEZONE"
