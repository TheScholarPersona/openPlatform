"""Versioned plan document (JSON import/export) and the reference-fixture adapter.

Format ``eventflow.plan`` version 1. Times are ISO 8601; without an offset they are local to the event
time zone and rejected when ambiguous. The fixture adapter converts DEMO_WEDDING.json into a plan plus a
scenario (the two operational changes). It deliberately drops ``expectedStarts``: expected outcomes are
never solver input; they are only used by tests to compare results.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .model import Demand, EdgeSpec, TransferSpec, find_cycle
from .timeutil import TimeInputError, iso_utc, local_text, parse_instant, zone

FORMAT = "eventflow.plan"
VERSION = 1
RESOURCE_KINDS = ("person", "group", "place", "equipment")


class PlanError(ValueError):
    """Invalid plan document. ``fields`` maps JSON paths to messages."""

    def __init__(self, fields: dict[str, str]) -> None:
        super().__init__("; ".join(f"{k}: {v}" for k, v in fields.items()))
        self.fields = fields


@dataclass(frozen=True, slots=True)
class PlanResource:
    key: str
    name: str
    kind: str = "person"
    capacity: int = 1
    mobile: bool = False


@dataclass(frozen=True, slots=True)
class PlanActivity:
    key: str
    title: str
    start: datetime
    minutes: int
    min_minutes: int
    fixed: bool = False
    optional: bool = False
    zone: str | None = None
    notes: str = ""
    demands: tuple[Demand, ...] = ()
    after: tuple[EdgeSpec, ...] = ()


@dataclass(frozen=True, slots=True)
class ActiveFact:
    key: str
    actual_start: datetime
    forecast_end: datetime | None = None


@dataclass(frozen=True, slots=True)
class DoneFact:
    key: str
    actual_start: datetime
    actual_end: datetime


@dataclass(frozen=True, slots=True)
class PlanDocument:
    name: str
    timezone: str
    window_start: datetime
    window_end: datetime
    resources: tuple[PlanResource, ...]
    activities: tuple[PlanActivity, ...]
    transfers: tuple[TransferSpec, ...] = ()
    simulated_now: datetime | None = None
    active: tuple[ActiveFact, ...] = ()
    done: tuple[DoneFact, ...] = ()


@dataclass(frozen=True, slots=True)
class FixtureRequest:
    key: str
    title: str
    minutes: int
    resources: tuple[str, ...]
    after: tuple[str, ...]
    before: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FixtureScenario:
    """Operational changes described by the fixture. Contains no expected schedule."""

    now: datetime
    active: str
    remaining_minutes: int
    request: FixtureRequest
    blocked_edge: tuple[str, str, int]
    extras: dict[str, Any] = field(default_factory=dict)


def _req(obj: dict[str, Any], key: str, path: str, errors: dict[str, str]) -> Any:
    if key not in obj or obj[key] is None:
        errors[f"{path}.{key}"] = "required"
        return None
    return obj[key]


def _int(value: Any, path: str, errors: dict[str, str], minimum: int = 0) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        errors[path] = f"must be an integer >= {minimum}"
        return minimum
    return value


def _time(value: Any, tz: str, path: str, errors: dict[str, str]) -> datetime | None:
    if not isinstance(value, str):
        errors[path] = "must be an ISO 8601 date-time"
        return None
    try:
        return parse_instant(value, tz)
    except TimeInputError as exc:
        errors[path] = f"{exc.code}: {exc}"
        return None


def parse_plan(doc: dict[str, Any]) -> PlanDocument:
    """Validate and convert a plan document. Raises :class:`PlanError` with field paths."""
    errors: dict[str, str] = {}
    if not isinstance(doc, dict):
        raise PlanError({"$": "must be an object"})
    if doc.get("format") != FORMAT:
        errors["format"] = f"must be '{FORMAT}'"
    if doc.get("version") != VERSION:
        errors["version"] = f"unsupported version, expected {VERSION}"
    event = doc.get("event") or {}
    tz = event.get("timezone") or ""
    try:
        zone(tz)
    except TimeInputError as exc:
        errors["event.timezone"] = str(exc)
        raise PlanError(errors) from exc
    name = event.get("name") or ""
    if not isinstance(name, str) or not name.strip() or len(name) > 200:
        errors["event.name"] = "required, at most 200 characters"
    window_start = _time(event.get("windowStart"), tz, "event.windowStart", errors)
    window_end = _time(event.get("windowEnd"), tz, "event.windowEnd", errors)
    if window_start and window_end and window_end <= window_start:
        errors["event.windowEnd"] = "must be after windowStart"
    if window_start and window_end and window_end - window_start > timedelta(days=7):
        errors["event.windowEnd"] = "event window is limited to seven days"
    simulated_now = None
    if doc.get("clock", {}).get("simulatedNow") is not None:
        simulated_now = _time(doc["clock"]["simulatedNow"], tz, "clock.simulatedNow", errors)

    resources: list[PlanResource] = []
    seen_res: set[str] = set()
    for i, r in enumerate(doc.get("resources") or []):
        p = f"resources[{i}]"
        key = _req(r, "key", p, errors)
        if key in seen_res:
            errors[f"{p}.key"] = "duplicate key"
        seen_res.add(key)
        kind = r.get("kind", "person")
        if kind not in RESOURCE_KINDS:
            errors[f"{p}.kind"] = f"one of {', '.join(RESOURCE_KINDS)}"
        resources.append(PlanResource(key=str(key), name=str(r.get("name") or key), kind=kind,
                                      capacity=_int(r.get("capacity", 1), f"{p}.capacity", errors, 1),
                                      mobile=bool(r.get("mobile", False))))
    cap = {r.key: r.capacity for r in resources}

    transfers: list[TransferSpec] = []
    for i, t in enumerate(doc.get("transfers") or []):
        p = f"transfers[{i}]"
        res = _req(t, "resource", p, errors)
        if res not in cap:
            errors[f"{p}.resource"] = "unknown resource"
        transfers.append(TransferSpec(str(res), str(_req(t, "fromZone", p, errors)),
                                      str(_req(t, "toZone", p, errors)),
                                      _int(t.get("minutes"), f"{p}.minutes", errors)))

    raw_acts = doc.get("activities") or []
    keys = [a.get("key") for a in raw_acts]
    activities: list[PlanActivity] = []
    for i, a in enumerate(raw_acts):
        p = f"activities[{i}]"
        key = _req(a, "key", p, errors)
        if keys.count(key) > 1:
            errors[f"{p}.key"] = "duplicate key"
        title = a.get("title") or key
        start = _time(a.get("start"), tz, f"{p}.start", errors)
        minutes = _int(a.get("minutes"), f"{p}.minutes", errors, 1)
        min_minutes = _int(a.get("minMinutes", minutes), f"{p}.minMinutes", errors, 1)
        if min_minutes > minutes:
            errors[f"{p}.minMinutes"] = "must not exceed minutes"
        demands = []
        for j, d in enumerate(a.get("resources") or []):
            rk = d.get("key")
            units = _int(d.get("units", 1), f"{p}.resources[{j}].units", errors, 1)
            if rk not in cap:
                errors[f"{p}.resources[{j}].key"] = "unknown resource"
            elif units > cap[rk]:
                errors[f"{p}.resources[{j}].units"] = "exceeds resource capacity"
            demands.append(Demand(str(rk), units))
        after = []
        for j, e in enumerate(a.get("after") or []):
            before = e.get("key")
            if before not in keys:
                errors[f"{p}.after[{j}].key"] = "unknown activity"
            after.append(EdgeSpec(str(before), str(key), _int(e.get("lagMinutes", 0), f"{p}.after[{j}].lagMinutes",
                                                                 errors)))
        if start and window_start and window_end and not (window_start <= start
                                                          and start + timedelta(minutes=minutes) <= window_end):
            errors[f"{p}.start"] = "activity must lie within the event window"
        activities.append(PlanActivity(key=str(key), title=str(title)[:200], start=start or datetime.min,
                                       minutes=minutes, min_minutes=min_minutes, fixed=bool(a.get("fixed", False)),
                                       optional=bool(a.get("optional", False)), zone=a.get("zone"),
                                       notes=str(a.get("notes") or "")[:2000], demands=tuple(demands),
                                       after=tuple(after)))
    cycle = find_cycle([a.key for a in activities], [e for a in activities for e in a.after])
    if cycle:
        errors["activities"] = "cyclic dependency: " + " -> ".join(cycle)

    execution = doc.get("execution") or {}
    active = []
    for i, f in enumerate(execution.get("active") or []):
        p = f"execution.active[{i}]"
        if f.get("key") not in keys:
            errors[f"{p}.key"] = "unknown activity"
        s = _time(f.get("actualStart"), tz, f"{p}.actualStart", errors)
        fe = _time(f["forecastEnd"], tz, f"{p}.forecastEnd", errors) if f.get("forecastEnd") else None
        if s:
            active.append(ActiveFact(str(f.get("key")), s, fe))
    done = []
    for i, f in enumerate(execution.get("done") or []):
        p = f"execution.done[{i}]"
        if f.get("key") not in keys:
            errors[f"{p}.key"] = "unknown activity"
        s = _time(f.get("actualStart"), tz, f"{p}.actualStart", errors)
        e = _time(f.get("actualEnd"), tz, f"{p}.actualEnd", errors)
        if s and e:
            if e < s:
                errors[f"{p}.actualEnd"] = "must not be before actualStart"
            done.append(DoneFact(str(f.get("key")), s, e))

    if errors:
        raise PlanError(errors)
    assert window_start and window_end
    return PlanDocument(name=name.strip(), timezone=tz, window_start=window_start, window_end=window_end,
                        resources=tuple(resources), activities=tuple(activities), transfers=tuple(transfers),
                        simulated_now=simulated_now, active=tuple(active), done=tuple(done))


def export_plan(plan: PlanDocument) -> dict[str, Any]:
    tz = plan.timezone
    doc: dict[str, Any] = {
        "format": FORMAT,
        "version": VERSION,
        "event": {"name": plan.name, "timezone": tz, "windowStart": local_text(plan.window_start, tz),
                  "windowEnd": local_text(plan.window_end, tz)},
        "resources": [{"key": r.key, "name": r.name, "kind": r.kind, "capacity": r.capacity, "mobile": r.mobile}
                      for r in plan.resources],
        "transfers": [{"resource": t.resource, "fromZone": t.from_zone, "toZone": t.to_zone, "minutes": t.minutes}
                      for t in plan.transfers],
        "activities": [{"key": a.key, "title": a.title, "start": local_text(a.start, tz), "minutes": a.minutes,
                        "minMinutes": a.min_minutes, "fixed": a.fixed, "optional": a.optional, "zone": a.zone,
                        "notes": a.notes,
                        "resources": [{"key": d.resource, "units": d.units} for d in a.demands],
                        "after": [{"key": e.before, "lagMinutes": e.lag} for e in a.after]}
                       for a in plan.activities],
    }
    if plan.simulated_now:
        doc["clock"] = {"simulatedNow": local_text(plan.simulated_now, tz)}
    if plan.active or plan.done:
        doc["execution"] = {
            "active": [{"key": f.key, "actualStart": local_text(f.actual_start, tz),
                        **({"forecastEnd": local_text(f.forecast_end, tz)} if f.forecast_end else {})}
                       for f in plan.active],
            "done": [{"key": f.key, "actualStart": local_text(f.actual_start, tz),
                      "actualEnd": local_text(f.actual_end, tz)} for f in plan.done],
        }
    return doc


# --- reference fixture ---------------------------------------------------------------------------

FIXTURE_TITLES = {
    "shoot": "Portrait shoot",
    "group": "Group photos",
    "speech": "Speech",
    "dinner": "Dinner",
    "game": "Wedding game",
    "cake": "Cake cutting",
    "dance": "First dance",
    "extra": "Additional speech",
}

FIXTURE_RESOURCE_NAMES = {
    "couple": ("Couple", "group"),
    "photo": ("Photographer", "person"),
    "dj": ("DJ", "person"),
    "father": ("Father of the bride", "person"),
    "kitchen": ("Kitchen", "group"),
    "bestman": ("Best man", "person"),
}


def fixture_to_plan(fixture: dict[str, Any], *, name: str = "Reference wedding") -> tuple[PlanDocument,
                                                                                           FixtureScenario]:
    """Convert DEMO_WEDDING.json. ``expectedStarts`` is ignored on purpose."""
    tz = fixture["zone"]
    day = fixture["date"]

    def at(hhmm: str) -> str:
        return f"{day}T{hhmm}"

    capacity = int(fixture.get("capacityPerResource", 1))
    planned = [i for i in fixture["items"] if i.get("baseline")]
    requested = [i for i in fixture["items"] if not i.get("baseline")]
    resource_keys = sorted({r for i in fixture["items"] for r in i["resources"]})
    first = min(i["baseline"] for i in planned)
    window_start = at(first)
    doc = {
        "format": FORMAT,
        "version": VERSION,
        "event": {"name": name, "timezone": tz, "windowStart": window_start, "windowEnd": at(fixture["end"])},
        "clock": {"simulatedNow": at(fixture["now"])},
        "resources": [{"key": r, "name": FIXTURE_RESOURCE_NAMES.get(r, (r, "person"))[0],
                       "kind": FIXTURE_RESOURCE_NAMES.get(r, (r, "person"))[1], "capacity": capacity,
                       "mobile": False} for r in resource_keys],
        "transfers": [],
        "activities": [{"key": i["id"], "title": FIXTURE_TITLES.get(i["id"], i["id"]), "start": at(i["baseline"]),
                        "minutes": i["minutes"], "minMinutes": i["minutes"], "fixed": bool(i["fixed"]),
                        "optional": False, "resources": [{"key": r, "units": 1} for r in i["resources"]],
                        "after": [{"key": p, "lagMinutes": 0} for p in i["after"]]} for i in planned],
        "execution": {"active": [{"key": fixture["active"],
                                  "actualStart": at(next(i["baseline"] for i in planned
                                                         if i["id"] == fixture["active"]))}], "done": []},
    }
    plan = parse_plan(doc)
    changes = fixture["changes"]
    req = next(i for i in requested if i["id"] == changes["insert"])
    blocked = fixture["blockedVariant"]
    scenario = FixtureScenario(
        now=parse_instant(at(fixture["now"]), tz),
        active=fixture["active"],
        remaining_minutes=int(changes["remainingMinutes"]),
        request=FixtureRequest(key=req["id"], title=FIXTURE_TITLES.get(req["id"], req["id"]), minutes=req["minutes"],
                               resources=tuple(req["resources"]), after=tuple(req["after"]),
                               before=(changes["before"],)),
        blocked_edge=(blocked["edge"][0], blocked["edge"][1], int(blocked["lagMinutes"])),
    )
    return plan, scenario


__all__ = [
    "FORMAT",
    "VERSION",
    "ActiveFact",
    "DoneFact",
    "FixtureRequest",
    "FixtureScenario",
    "PlanActivity",
    "PlanDocument",
    "PlanError",
    "PlanResource",
    "export_plan",
    "fixture_to_plan",
    "iso_utc",
    "parse_plan",
]
