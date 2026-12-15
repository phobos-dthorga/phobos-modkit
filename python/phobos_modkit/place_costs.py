"""Each place's own cost in a recording, from a game meter's counter timed per place (1.273.0), game-free.

Some games run several places at once (RimWorld's maps: the home, a pocket map such as a vehicle's cabin, a place left resting).
A sampler sees all of them together, so it cannot say what one of them costs. A game's own meter can: a counter in milliseconds,
read once a second, tagged with the place, the work it timed and, where the meter says so, what kind of place it is. This module
reads that counter from a recording's counters and gives one row for each place and kind, with its share of the ticking.

What a game names (the counter, its tag keys, which work is ticking and which is drawing, what each kind of place is called) is
data, from a file the game's adapter keeps (RimWorld's `games/rimworld/perf-maps.json`); nothing here names a game.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path


@dataclass(frozen=True)
class Spec:
    """What a game's per-place counter is called and how its tags read; from the adapter's data file."""
    counter: str
    place_tag: str
    work_tag: str
    kind_tag: str
    ticking: tuple[str, ...]
    drawing: tuple[str, ...]
    kinds: dict[str, str]
    no_kind: str
    place_word: str = "place"
    drawing_word: str = "drawing"
    source: str = ""

    @property
    def tag_keys(self):
        return tuple(k for k in (self.place_tag, self.work_tag, self.kind_tag) if k)


def load(path):
    """A Spec from a game's data file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Spec(counter=data["counter"], place_tag=data["placeTag"], work_tag=data["workTag"], kind_tag=data.get("kindTag", ""),
                ticking=tuple(data["ticking"]), drawing=tuple(data.get("drawing", ())), kinds=dict(data.get("kinds", {})),
                no_kind=data.get("noKind", "not said"), place_word=data.get("placeWord", "place"),
                drawing_word=data.get("drawingWord", "drawing"), source=data.get("source", ""))


def split_tags(tags, keys):
    """{key: value} from a counter's tags ("a=1,b=2"). A value may hold a comma or an equals sign (a place's name): a comma
    starts a new tag only where one of `keys` and "=" follows it."""
    text = tags or ""
    marks = sorted((at, k) for k in keys for at in _starts(text, k + "="))
    found = {}
    for i, (at, k) in enumerate(marks):
        end = marks[i + 1][0] - 1 if i + 1 < len(marks) else len(text)
        found.setdefault(k, text[at + len(k) + 1:end])
    return found


def _starts(text, needle):
    """Where `needle` begins a tag in `text`: at its start, or just after a comma."""
    at = text.find(needle)
    while at >= 0:
        if at == 0 or text[at - 1] == ",":
            yield at
        at = text.find(needle, at + 1)


@dataclass
class Place:
    """One place, as one kind, across the seconds the counter held it."""
    name: str
    kind: str                       # the meter's own word, or "" when it gives none
    work: dict[str, tuple[float, float, int]] = field(default_factory=dict)   # {work: (mean ms a second, most, seconds)}

    def total(self, works):
        """Milliseconds of the named work over the whole recording: each work's mean a second times its seconds."""
        return sum(mean * seconds for w, (mean, _, seconds) in self.work.items() if w in works)

    def per_second(self, works):
        return sum(mean for w, (mean, _, _) in self.work.items() if w in works)

    @property
    def seconds(self):
        return max((s for _, _, s in self.work.values()), default=0)


def places(named, spec):
    """[Place] from {tags: (mean, max, samples)} of the spec's counter, one for each place and kind, costliest ticking first.
    A place whose kind changed while recording (a place that went to rest) is two rows, one for each kind."""
    found: dict[tuple[str, str], Place] = {}
    for tags, (mean, most, samples) in named.items():
        parts = split_tags(tags, spec.tag_keys)
        name = parts.get(spec.place_tag)
        work = parts.get(spec.work_tag)
        if not name or not work:
            continue
        kind = parts.get(spec.kind_tag, "") if spec.kind_tag else ""
        place = found.setdefault((name, kind), Place(name, kind))
        place.work[work] = (float(mean), float(most), int(samples))
    return sorted(found.values(), key=lambda p: (-p.total(spec.ticking), -p.total(spec.drawing), p.name, p.kind))


def kind_text(place, spec):
    if not place.kind:
        return spec.no_kind
    return spec.kinds.get(place.kind, place.kind)


def headers(spec):
    """The columns of rows(), in its order."""
    return [spec.place_word.capitalize(), "What it is", "Ticking, ms a second", "Ticking, ms a tick",
            f"Share of every {spec.place_word}'s ticking", "Share of the sampled ticking",
            f"{spec.drawing_word.capitalize()}, ms a second", "Seconds seen"]


def rows(found, spec, ticks=None, sampled_tick_ms=None):
    """Table rows for each place, in headers()'s order. `ticks` is the ticks simulated over the recording (None without the
    game's tick count); `sampled_tick_ms` the sampler's milliseconds of ticking on the main thread (None or 0 without)."""
    every = sum(p.total(spec.ticking) for p in found)
    out = []
    for p in found:
        mine = p.total(spec.ticking)
        out.append((p.name, kind_text(p, spec),
                    f"{p.per_second(spec.ticking):,.2f}",
                    f"{mine / ticks:,.3f}" if ticks else "-",
                    f"{100 * mine / every:.1f}%" if every else "-",
                    f"{100 * mine / sampled_tick_ms:.1f}%" if sampled_tick_ms else "-",
                    f"{p.per_second(spec.drawing):,.2f}" if spec.drawing else "-",
                    f"{p.seconds:,}"))
    return out


def work_headers(spec):
    return [spec.place_word.capitalize(), "What it is", *spec.ticking, *spec.drawing]


def work_rows(found, spec):
    """Each place's work, ms a second, one column for each kind of work the spec names (work_headers()'s order)."""
    works = list(spec.ticking) + list(spec.drawing)
    return [(p.name, kind_text(p, spec), *[f"{p.work[w][0]:,.2f}" if w in p.work else "-" for w in works]) for p in found]
