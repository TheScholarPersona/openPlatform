"""Proposal payloads: what a reviewer sees for one validated candidate. Pure functions, no I/O.

A change carries a reason, old/new times, displaced minutes and the affected resources. Omitted or
shortened work is listed in ``requiresConsent``; approval must name each of them explicitly.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from eventflow_domain.model import ActivityStatus, Problem, Schedule
from eventflow_domain.timeutil import iso_utc

Instant = Callable[[int], datetime]


def _iso(to_instant: Instant, minutes: int | None) -> str | None:
    return None if minutes is None else iso_utc(to_instant(minutes))


def _reason(problem: Problem, key: str, present: bool, duration: int) -> str:
    a = problem.by_key()[key]
    if a.requested:
        return "REQUESTED"
    if not present:
        return "OMITTED"
    if duration < a.planned_minutes:
        return "SHORTENED"
    return "RESCHEDULED"


def build_payload(problem: Problem, schedule: Schedule, objective: dict[str, int], optimal: bool, *,
                  to_instant: Instant, ids: dict[str, str], titles: dict[str, str]) -> dict[str, Any]:
    """``ids`` maps solver keys to activity or request IDs (``activity:<uuid>`` / ``request:<uuid>``)."""
    acts = problem.by_key()
    slots: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    consent: list[dict[str, Any]] = []
    for key in sorted(schedule.slots, key=lambda k: (schedule.slots[k].start, k)):
        slot, a = schedule.slots[key], acts[key]
        slots.append({"key": key, "ref": ids[key], "title": titles.get(key, a.title),
                      "start": _iso(to_instant, slot.start), "end": _iso(to_instant, slot.end),
                      "present": slot.present, "status": a.status.value,
                      "fixed": a.fixed_start is not None})
        if a.status is not ActivityStatus.PENDING:
            continue
        duration = slot.end - slot.start
        old_start, old_end = a.published_start, a.published_end
        moved = old_start is None or old_start != slot.start or old_end != slot.end or not slot.present
        if not moved:
            continue
        reason = _reason(problem, key, slot.present, duration)
        change = {
            "key": key, "ref": ids[key], "title": titles.get(key, a.title), "reason": reason,
            "old": {"start": _iso(to_instant, old_start), "end": _iso(to_instant, old_end)},
            "new": ({"start": _iso(to_instant, slot.start), "end": _iso(to_instant, slot.end)} if slot.present
                    else None),
            "displacedMinutes": (slot.start - old_start) if old_start is not None and slot.present else None,
            "resources": sorted(a.resources()),
        }
        changes.append(change)
        if reason == "OMITTED":
            consent.append({"key": key, "ref": ids[key], "kind": "OMIT"})
        elif reason == "SHORTENED":
            consent.append({"key": key, "ref": ids[key], "kind": "SHORTEN",
                            "minutes": a.planned_minutes - duration})
    return {
        "slots": slots,
        "changes": changes,
        "requiresConsent": consent,
        "objective": objective,
        "optimal": optimal,
        "headline": headline(problem, schedule, changes, to_instant),
    }


def headline(problem: Problem, schedule: Schedule, changes: list[dict[str, Any]], to_instant: Instant) -> dict[str,
                                                                                                             Any]:
    """Short summary: delays, kept fixed starts and slack before each fixed start."""
    acts = problem.by_key()
    fixed = []
    for key, a in sorted(acts.items(), key=lambda kv: kv[1].fixed_start or 0):
        if a.fixed_start is None or a.status is not ActivityStatus.PENDING:
            continue
        slot = schedule.slots[key]
        before = [s.end for k, s in schedule.slots.items()
                  if k != key and s.present and s.end <= slot.start and acts[k].resources() & a.resources()]
        fixed.append({"key": key, "start": _iso(to_instant, slot.start), "kept": slot.start == a.fixed_start,
                      "slackMinutes": slot.start - max(before) if before else None})
    delays = [c["displacedMinutes"] for c in changes if c["displacedMinutes"]]
    return {
        "changed": len(changes),
        "maxDelayMinutes": max([0, *delays]),
        "added": [c["key"] for c in changes if c["reason"] == "REQUESTED"],
        "omitted": [c["key"] for c in changes if c["reason"] == "OMITTED"],
        "shortened": [c["key"] for c in changes if c["reason"] == "SHORTENED"],
        "fixedStarts": fixed,
    }


def expires_at(problem: Problem, schedule: Schedule, now: datetime, ttl_seconds: int, to_instant: Instant) -> datetime:
    """120 s (configurable) or before the next affected start, whichever comes first."""
    limit = now + timedelta(seconds=ttl_seconds)
    acts = problem.by_key()
    for key, slot in schedule.slots.items():
        a = acts[key]
        if a.status is not ActivityStatus.PENDING:
            continue
        for minutes in (a.published_start, slot.start if slot.present else None):
            if minutes is None:
                continue
            instant = to_instant(minutes)
            if now < instant < limit:
                limit = instant
    return limit
