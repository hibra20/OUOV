"""What a view of the plan shows on the map: highlights, hidden equipment and hints.

All planning rules live here. The browser only draws the result.

* A measure is in a time window if the two overlap; ABN and IBN without an end are a point
  in time. Without a window everything is in view.
* Equipment does not exist at the end of the window if it is decommissioned (last ABN/IBN up
  to then is an ABN) or not yet commissioned (no such event yet and the next one is an IBN).
  Mode ``netzstand`` removes it. Mode ``massnahmen`` lists it as ``absent``, to be drawn grey,
  and what is decommissioned keeps its ABN highlight in every later window until an IBN.
* Hints are derived from the connections drawn on the map. They are no grid calculation.
"""

from __future__ import annotations

from datetime import date, datetime, time
from functools import lru_cache
from heapq import heappop, heappush
from itertools import combinations
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .model import (COLOURS, INACTIVE_STATUSES, MEASURE_STATUSES, RING_ORDER, TIMEZONE, Kind, Measure, Plan,
                    Project)
from .svg_map import MapIndex
from .model import planning_view


class ViewFilter(BaseModel):
    planning_state: Literal["original", "myop"] = "myop"
    start: Optional[date] = None  # first day of the window
    end: Optional[date] = None  # last day, inclusive
    mode: Literal["massnahmen", "netzstand"] = "massnahmen"
    kinds: list[Kind] = Field(default_factory=lambda: ["FS", "ABN", "IBN"])
    statuses: list[str] = Field(default_factory=lambda: [s for s in MEASURE_STATUSES if s not in INACTIVE_STATUSES])
    projects: Optional[list[str]] = None  # None: no restriction
    operators: Optional[list[str]] = None


class Ring(BaseModel):
    kind: Kind
    color: str
    sources: list[str]  # measure or project ids


class Highlight(BaseModel):
    element_id: str
    rings: list[Ring]  # from the inside out


class Hidden(BaseModel):
    element_id: str
    reason: Literal["decommissioned", "not_yet_commissioned"]
    measure_id: str
    since: datetime


class Hint(BaseModel):
    kind: Literal["overlap", "parallel_circuits", "station_isolated", "dangling"]
    message: str
    measure_ids: list[str]
    element_ids: list[str]
    start: Optional[date] = None
    end: Optional[date] = None


class Scene(BaseModel):
    highlights: list[Highlight]
    hidden: list[Hidden]  # removed from the picture (netzstand)
    absent: list[Hidden] = Field(default_factory=list)  # does not exist, but stays drawn (massnahmen)
    active: list[int]  # positions in plan.measures that are in view
    active_projects: list[str]
    hints: list[Hint]


def _window(view: ViewFilter) -> tuple[Optional[datetime], Optional[datetime]]:
    first = datetime.combine(view.start, time(0), TIMEZONE) if view.start else None
    last = datetime.combine(view.end, time(23, 59, 59), TIMEZONE) if view.end else None
    return first, last


def _overlaps(start: Optional[datetime], end: Optional[datetime], first, last) -> bool:
    return (last is None or start is None or start <= last) and (first is None or end is None or end >= first)


def _span(measure: Measure) -> tuple[datetime, datetime]:
    return measure.start, measure.end or measure.start


def _selected(measure: Measure, view: ViewFilter) -> bool:
    return (measure.type in view.kinds and measure.status in view.statuses
            and (view.projects is None or measure.project_id in view.projects))


@lru_cache(maxsize=1024)
def _names(operators: str) -> frozenset[str]:
    """Many elements share one text: it is split once."""
    return frozenset(name.strip() for name in operators.split(";"))


class _Scope:
    """The equipment restrictions of a view."""

    def __init__(self, index: MapIndex, view: ViewFilter) -> None:
        self.index, self.view = index, view

    def allows(self, element_id: str, tso: Optional[str] = None) -> bool:
        element = self.index.elements[element_id]
        if self.view.operators is not None:
            return not _names(tso or element.operator or "").isdisjoint(self.view.operators)
        return True


def compute(index: MapIndex, plan: Plan, view: ViewFilter) -> Scene:
    plan = planning_view(plan, view.planning_state == "myop")
    first, last = _window(view)
    scope = _Scope(index, view)
    in_view: list[tuple[int, Measure, list[str]]] = []
    for position, measure in enumerate(plan.measures):
        if not _selected(measure, view) or not _overlaps(*_span(measure), first, last):
            continue
        targets = [t.element_id for t in measure.targets
                   if t.element_id in index.elements and scope.allows(t.element_id, measure.tso)]
        if targets:
            in_view.append((position, measure, targets))

    projects = [p for p in plan.projects if _project_in_view(p, view, first, last)]
    lifecycle = _lifecycle(index, plan, view, last)
    hidden, absent = [], []
    if view.mode == "netzstand":
        hidden = [state for state, _ in lifecycle]
    else:
        absent = [state for state, _ in lifecycle]
    gone = {h.element_id for h in hidden}

    def visible(element_id: str) -> bool:
        return element_id not in gone and not gone.intersection(index.ancestors(element_id))

    rings: dict[str, dict[tuple[int, str], Ring]] = {}

    def mark(element_id: str, kind: str, color: str, group: str, source: str) -> None:
        if not visible(element_id):
            return
        key = (RING_ORDER.index(kind), group)
        ring = rings.setdefault(element_id, {}).setdefault(key, Ring(kind=kind, color=color, sources=[]))
        if source not in ring.sources:
            ring.sources.append(source)

    for _, measure, targets in in_view:
        for element_id in targets:
            mark(element_id, measure.type, COLOURS[measure.type], "", measure.id)
    if "ABN" in view.kinds:  # an ABN stays marked, also long after its own window
        for state, measure in lifecycle:
            if state.reason == "decommissioned" and scope.allows(state.element_id, measure.tso):
                mark(state.element_id, "ABN", COLOURS["ABN"], "", measure.id)
    shown_projects = []
    for project in projects:
        targets = [e for e in project.element_ids if e in index.elements and scope.allows(e)]
        if targets:
            shown_projects.append(project.id)
        for element_id in targets:
            mark(element_id, "PROJECT", project.color, project.id, project.id)

    highlights = [Highlight(element_id=e, rings=[found[k] for k in sorted(found)])
                  for e, found in sorted(rings.items())]
    hints = _overlap_hints(index, in_view) + _network_hints(index, in_view) + _dangling(index, gone)
    return Scene(highlights=highlights, hidden=hidden, absent=absent, active=[p for p, _, _ in in_view],
                 active_projects=shown_projects, hints=hints)


def _project_in_view(project: Project, view: ViewFilter, first, last) -> bool:
    return ("PROJECT" in view.kinds and project.status != "Cancelled"
            and (view.projects is None or project.id in view.projects)
            and _overlaps(project.start, project.end, first, last))


def _lifecycle(index: MapIndex, plan: Plan, view: ViewFilter,
               last: Optional[datetime]) -> list[tuple[Hidden, Measure]]:
    """Equipment that does not exist at the end of the window (without one: today), with the
    measure that says so. The status and project filters apply; the filters for kinds shown
    as highlight do not."""
    moment = last or datetime.combine(datetime.now(TIMEZONE).date(), time(23, 59, 59), TIMEZONE)
    events: dict[str, list[tuple[datetime, str, str, int]]] = {}
    for position, measure in enumerate(plan.measures):
        if measure.type == "FS" or measure.status not in view.statuses:
            continue
        if view.projects is not None and measure.project_id not in view.projects:
            continue
        for target in measure.targets:
            if target.element_id in index.elements:
                events.setdefault(target.element_id, []).append(
                    (measure.start, measure.type, measure.id, position))
    states = []
    for element_id, found in sorted(events.items()):
        found.sort()
        past = [e for e in found if e[0] <= moment]
        if past:
            when, kind, source, position = past[-1]
            reason = "decommissioned" if kind == "ABN" else None
        else:
            when, kind, source, position = found[0]
            reason = "not_yet_commissioned" if kind == "IBN" else None
        if reason:
            state = Hidden(element_id=element_id, reason=reason, measure_id=source, since=when)
            states.append((state, plan.measures[position]))
    return states


_ONE_BY_ONE = 25  # up to this many measures running into one another, every pair is named


def _chains(entries: list[tuple]):
    """Entries sorted by start, cut wherever nothing runs from the ones before into the next."""
    chain: list[tuple] = []
    reach = None
    for entry in entries:
        if chain and entry[0] > reach:
            yield chain
            chain = []
        reach = max(reach, entry[1]) if chain else entry[1]
        chain.append(entry)
    if chain:
        yield chain


def _overlap_hints(index: MapIndex, in_view) -> list[Hint]:
    """Measures that run at the same time on the same equipment, or on a part of it.

    Every pair gets a hint of its own. Where very many run into one another on the same
    equipment, the pairs would grow with the square of their number; those get one hint
    together that lists them all."""
    direct: dict[str, list[int]] = {}
    below: dict[str, list[tuple[int, str]]] = {}  # holder -> (measure, the part it takes)
    for position, (_, _, targets) in enumerate(in_view):
        for target in targets:
            direct.setdefault(target, []).append(position)
            for holder in index.ancestors(target):
                below.setdefault(holder, []).append((position, target))
    pairs: dict[tuple[int, int], set[str]] = {}
    gathered: list[Hint] = []
    for holder, own in sorted(direct.items()):
        entries = [(*_span(in_view[p][1]), p, holder, True) for p in own]
        entries += [(*_span(in_view[p][1]), p, part, False) for p, part in below.get(holder, ())]
        entries.sort(key=lambda e: (e[0], e[2]))
        for chain in _chains(entries):
            if not any(e[4] for e in chain) or len({in_view[e[2]][1].id for e in chain}) < 2:
                continue
            if len(chain) > _ONE_BY_ONE:
                names = list(dict.fromkeys(in_view[p][1].id for p in sorted({e[2] for e in chain})))
                gathered.append(Hint(
                    kind="overlap", measure_ids=names, element_ids=sorted({e[3] for e in chain}),
                    start=chain[0][0].date(), end=max(e[1] for e in chain).date(),
                    message=f"{len(names)} measures on {index.elements[holder].name} overlap in time between "
                            f"{chain[0][0]:%d.%m.%Y} and {max(e[1] for e in chain):%d.%m.%Y}"))
                continue
            for part_start, part_end, first, part, _ in chain:
                for start, end, second, _, held in chain:
                    if (held and in_view[first][1].id != in_view[second][1].id
                            and part_start <= end and start <= part_end):
                        pairs.setdefault(tuple(sorted((first, second))), set()).add(part)
    hints = []
    for (first, second), shared in sorted(pairs.items()):
        a, b = in_view[first][1], in_view[second][1]
        names = ", ".join(index.elements[e].name for e in sorted(shared)[:3])
        hints.append(Hint(kind="overlap", measure_ids=[a.id, b.id], element_ids=sorted(shared),
                          start=max(a.start, b.start).date(), end=min(_span(a)[1], _span(b)[1]).date(),
                          message=f"{a.type} {a.id} and {b.type} {b.id} overlap: {names}"))
    return hints + gathered


def _simultaneous(options: list[list[Measure]]) -> Optional[list[Measure]]:
    """One measure of every list such that all of them run at one common moment: the earliest
    such moment, and of every list the first measure in it that runs then."""
    queued = [sorted(range(len(group)), key=lambda i: _span(group[i])[0]) for group in options]
    begun = [0] * len(options)
    running: list[list[int]] = [[] for _ in options]  # heaps of positions in the list
    for moment in sorted({m.start for group in options for m in group}):
        chosen = []
        for n, group in enumerate(options):
            while begun[n] < len(group) and _span(group[queued[n][begun[n]]])[0] <= moment:
                heappush(running[n], queued[n][begun[n]])
                begun[n] += 1
            while running[n] and _span(group[running[n][0]])[1] < moment:
                heappop(running[n])  # moments only get later: it stays over
            if not running[n]:
                break
            chosen.append(group[running[n][0]])
        else:
            if chosen:
                return chosen
    return None


def _network_hints(index: MapIndex, in_view) -> list[Hint]:
    """Parallel circuits and whole stations that FS measures take out at the same time."""
    outages: dict[str, list[tuple[Measure, str]]] = {}  # circuit -> (FS, target)
    for _, measure, targets in in_view:
        if measure.type == "FS":
            for target in targets:
                circuit = index.elements[target].circuit
                if circuit in index.elements:
                    outages.setdefault(circuit, []).append((measure, target))
    circuits = [e for e in index.elements.values() if e.type == "SK"]
    hints = []

    parallel: dict[tuple, list[str]] = {}
    for circuit in circuits:
        if len(circuit.stations) == 2:
            parallel.setdefault((circuit.voltage, *circuit.stations), []).append(circuit.id)
    for key, members in sorted(parallel.items(), key=lambda item: item[1]):
        out = [c for c in members if c in outages]
        ends = " – ".join(index.elements[s].name for s in key[1:])
        if len(out) > _ONE_BY_ONE:  # as for overlaps: one hint instead of one per pair
            entries = sorted(((*_span(m), c, m.id) for c in out for m, _ in outages[c]), key=lambda e: e[0])
            for chain in _chains(entries):
                together = sorted({e[2] for e in chain})
                if len(together) > 1:
                    hints.append(Hint(
                        kind="parallel_circuits", element_ids=together, measure_ids=sorted({e[3] for e in chain}),
                        start=chain[0][0].date(), end=max(e[1] for e in chain).date(),
                        message=f"{len(together)} parallel circuits {ends} ({key[0]} kV) out of service at "
                                f"overlapping times between {chain[0][0]:%d.%m.%Y} and "
                                f"{max(e[1] for e in chain):%d.%m.%Y}"))
            continue
        for a, b in combinations(out, 2):
            both = _simultaneous([[m for m, _ in outages[a]], [m for m, _ in outages[b]]])
            if both:
                hints.append(Hint(kind="parallel_circuits", element_ids=[a, b],
                                  measure_ids=sorted({m.id for m in both}),
                                  start=max(m.start for m in both).date(), end=min(_span(m)[1] for m in both).date(),
                                  message=f"Parallel circuits {ends} ({key[0]} kV) out of service at the same time: "
                                          f"{index.elements[a].code} and {index.elements[b].code}"))

    at_station: dict[str, list[str]] = {}
    for circuit in circuits:
        for station in circuit.stations:
            at_station.setdefault(station, []).append(circuit.id)
    for station, members in sorted(at_station.items()):
        if len(members) < 2 or any(c not in outages for c in members):
            continue
        # a measure on one leg or section only counts where that part reaches the station
        options = [[m for m, target in outages[c] if station in index.elements[target].stations] for c in members]
        if all(options) and (found := _simultaneous(options)):
            hints.append(Hint(kind="station_isolated", element_ids=[station, *members],
                              start=max(m.start for m in found).date(), end=min(_span(m)[1] for m in found).date(),
                              measure_ids=sorted({m.id for m in found}),
                              message=f"{index.elements[station].name}: all {len(members)} circuits connected in "
                                      "the map are out of service at the same time"))
    return hints


def _dangling(index: MapIndex, gone: set[str]) -> list[Hint]:
    ending: dict[str, list[str]] = {}  # station -> circuits that still end there
    if gone:
        for element in index.elements.values():
            if element.type == "SK" and element.id not in gone:
                for station in element.stations:
                    ending.setdefault(station, []).append(element.id)
    hints = []
    for station in sorted(e for e in gone if index.elements[e].type == "UA"):
        left = sorted(ending.get(station, ()))
        if left:
            hints.append(Hint(kind="dangling", measure_ids=[], element_ids=[station, *left],
                              message=f"{index.elements[station].name} is hidden; circuits still ending "
                                      f"there: {len(left)}"))
    return hints
