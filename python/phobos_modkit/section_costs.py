"""What each timed section of a mod costs in a recording, from a game meter's counters (1.327.0), game-free.

A sampler sees methods. Where many kinds of thing run the same method (every machine of a mod's), it cannot say what one kind
costs. The mod can: it times named sections of its own work while a tool listens, and publishes three counters tagged with the
section: milliseconds, calls, and how many things the section ran for. This module joins the three into one row a section.

The timing has a cost of its own, which the mod works out and publishes as a section with a name the spec gives; it is kept out of
the rows and said on a line of its own (the shared rule: a measuring tool states its own cost apart).

What a game calls the counters, the tag and that section is data, from a file the game's adapter keeps (RimWorld's
`games/rimworld/perf-sections.json`); nothing here names a game.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class Spec:
    """What a game's section counters are called; from the adapter's data file."""
    milliseconds: str
    calls: str
    things: str
    tag: str
    own: str                       # the section holding what the timing itself cost
    source: str = ""


def load(path):
    """A Spec from a game's data file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Spec(data["milliseconds"], data["calls"], data["things"], data["tag"], data["own"], data.get("source", ""))


@dataclass
class Section:
    """One section over a recording. Rates are a second, as a counter reads; `things` is None where the mod counts none."""
    name: str
    ms_a_second: float
    seconds: int
    calls_a_second: float | None = None
    things: float | None = None

    @property
    def total_ms(self):
        return self.ms_a_second * self.seconds

    @property
    def us_a_call(self):
        return 1000 * self.ms_a_second / self.calls_a_second if self.calls_a_second else None

    def ms_a_tick(self, ticks_a_second):
        """By rates, not totals: a section's counter may begin a second or two after the game's tick count."""
        return self.ms_a_second / ticks_a_second if ticks_a_second else None

    def for_one(self, ticks_a_second):
        tick = self.ms_a_tick(ticks_a_second)
        return tick / self.things if tick is not None and self.things else None


def _named(counters, tag):
    """{section: (mean, max, samples)} from {tags: ...}. A section's name may hold any mark: the tag is the counter's only one."""
    start = tag + "="
    return {tags[len(start):]: value for tags, value in counters.items() if (tags or "").startswith(start)}


def sections(named, spec):
    """([Section], own) from `named(counter name)`, which gives {tags: (mean, max, samples)}. Costliest first; own is the timing's
    own Section, or None. A section that did not run while recording is kept: nothing is what it cost."""
    milliseconds, calls, things = (_named(named(name), spec.tag) for name in (spec.milliseconds, spec.calls, spec.things))
    found, own = [], None
    for name, (mean, _, samples) in milliseconds.items():
        one = Section(name, float(mean), int(samples), float(calls[name][0]) if name in calls else None,
                      float(things[name][0]) if name in things else None)
        if name == spec.own:
            own = one
        else:
            found.append(one)
    return sorted(found, key=lambda s: (-s.ms_a_second, s.name)), own


HEADERS = ["Section", "ms a tick", "Share of ticking", "µs a call", "Calls", "Things", "ms a tick for one", "Total ms"]
NONE = "-"


def rows(found, ticks_a_second=None, tick_ms=None, budget=None):
    """Table rows in HEADERS' order. `tick_ms` is the main thread's milliseconds of ticking a tick; None leaves the share out."""
    def number(value, places):
        return NONE if value is None else f"{value:,.{places}f}"
    out = []
    for s in found:
        tick = s.ms_a_tick(ticks_a_second)
        over = budget is not None and tick is not None and tick > budget
        out.append((s.name + (" **over**" if over else ""), number(tick, 4),
                    f"{100 * tick / tick_ms:.2f}%" if tick is not None and tick_ms else NONE, number(s.us_a_call, 1),
                    NONE if s.calls_a_second is None else f"{s.calls_a_second * s.seconds:,.0f}", number(s.things, 0),
                    number(s.for_one(ticks_a_second), 5), number(s.total_ms, 1)))
    return out


def data(found, own, ticks_a_second=None):
    """The same, for a program."""
    def one(s):
        return {"name": s.name, "msPerTick": s.ms_a_tick(ticks_a_second), "usPerCall": s.us_a_call,
                "calls": None if s.calls_a_second is None else round(s.calls_a_second * s.seconds), "things": s.things,
                "msPerTickForOne": s.for_one(ticks_a_second), "totalMs": s.total_ms}
    return {"sections": [one(s) for s in found], "own": one(own) if own else None}
