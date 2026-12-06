"""One report model for every tool, rendered as Markdown for people and agent sessions, or as JSON for programs.

A report has a title, facts (short labelled values saying where it came from, such as the save it read), intro lines
(one paragraph, one line each), further opening blocks, and sections. A block is a
paragraph (a plain string), Bullets, a Table, Code, a Chart (text bars in Markdown, a spec a program can draw in
JSON), a Globe (a planet of tiles a program can draw; a line saying what it holds in Markdown) or Findings (the few things
that matter most, ranked; bullets in Markdown). A table's rows and a finding may carry Refs (1.152.0): what a cell or a
finding is about, by kind and id, so a program can link it to its own pages without reading the words. Redaction, such as hiding the home folder, applies to every
piece of text when the report is rendered, so no tool can forget a field.

    report = Report("Things")
    report.lines.append("1,878 things match.")
    report.section("By def", Table(["Def", "Things"], rows, total=1878))
    print(render_markdown(report, redact=home_redactor()))
"""
from __future__ import annotations

from array import array
import base64
from dataclasses import dataclass, field
import json
import os
import re
from pathlib import Path
import sys

from . import __version__
from .markdown import CELL_LIMIT, cell

JSON_FORMAT = 1
ENVELOPE_FORMAT = 1
NOTHING = "None."
# A cell a program can sort as a number: 1,234 or -5.5, with an optional unit.
_NUMBER = re.compile(r"^([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s?(%|ms|s|KB|MB|GB)?$")


# What a Ref may be about (1.152.0). A program links each kind to its own page, and ignores a kind it has no page for.
# signature: a log message's group (1.153.0); thing: a thing in a save, by its ID, and place: a part of a save, by its element
# path (1.154.0); def: a Def by its name, such as Steel (1.158.0)
REF_KINDS = ("mod", "method", "type", "thread", "recording", "day", "signature", "thing", "place", "def")


@dataclass(frozen=True)
class Ref:
    """What a table cell or a finding is about: `kind` (REF_KINDS) and `id`, its full name as the tool knows it (a mod's name,
    a method's Namespace.Type.Method, a type's full name, a recording's ID, a day as YYYY-MM-DD). `of` and `of_kind` say who
    owns a method or a type (a mod's name and "mod", or "game", "engine", "runtime", "library"); `package` is a mod's package
    ID where the tool knows it."""
    kind: str
    id: str
    of: str = ""
    of_kind: str = ""
    package: str = ""

    def __post_init__(self):
        if self.kind not in REF_KINDS:
            raise ValueError(f"a ref's kind must be one of {', '.join(REF_KINDS)}, not {self.kind!r}")


@dataclass
class Table:
    headers: list
    rows: list
    total: int = None                             # rows in all, when more exist than are shown
    widths: dict = field(default_factory=dict)    # column position -> character limit for its cells
    more: str = "raise --top to see more"         # what to do when rows were cut
    refs: list = None                             # per row, {column position: Ref} (1.152.0); None when no row has any


@dataclass
class Bullets:
    items: list


@dataclass
class Code:
    lines: list
    language: str = "text"


@dataclass
class Finding:
    """One thing that matters, in a sentence: `role` as for charts (risk, observed, success...), `value` and `unit` the
    figure it was ranked by, where it has one, and `refs` what it is about."""
    text: str
    role: str = "observed"
    value: float = None
    unit: str = ""
    refs: list = field(default_factory=list)

    def __post_init__(self):
        if self.role not in CHART_ROLES:
            raise ValueError(f"a finding's role must be one of {', '.join(CHART_ROLES)}, not {self.role!r}")


@dataclass
class Findings:
    """The few things that matter most, most important first (1.152.0): a program shows them first and links each by its
    refs; Markdown shows bullets. Every finding should also be in a table or a line of the report."""
    items: list


# What a chart's series or line means, so a program can colour it from its own theme. Never a colour itself.
CHART_ROLES = ("accent", "observed", "comparison", "risk", "success", "neutral")
CHART_KINDS = ("bar", "line", "area")            # area: a line with the room under it filled (1.173.0)
BAR_WIDTH = 30                                    # characters in the longest text bar


@dataclass
class ChartSeries:
    label: str
    values: list                                  # one number, or None, per category
    role: str = "accent"


@dataclass
class ChartLine:
    """A reference line across the value axis, such as a threshold."""
    label: str
    value: float
    role: str = "neutral"


@dataclass
class Chart:
    """A picture of numbers a report already states: a program draws it, and Markdown shows text bars.

    Every figure in a chart should also be in a table or a line of the report, so nothing depends on seeing it.
    Bars run sideways, one per category; a line or area chart runs along the categories in order.
    """
    title: str
    description: str                              # one sentence saying what it shows, read in place of the picture
    categories: list
    series: list
    kind: str = "bar"
    unit: str = ""                                # shown after each value, such as % or ms
    value_label: str = ""                         # what the value axis measures
    lines: list = field(default_factory=list)     # ChartLine
    stacked: bool = False

    def __post_init__(self):
        if self.kind not in CHART_KINDS:
            raise ValueError(f"chart kind must be one of {', '.join(CHART_KINDS)}, not {self.kind!r}")
        for part in [*self.series, *self.lines]:
            if part.role not in CHART_ROLES:
                raise ValueError(f"chart role must be one of {', '.join(CHART_ROLES)}, not {part.role!r}")
        for series in self.series:
            if len(series.values) != len(self.categories):
                raise ValueError(f"series {series.label!r} has {len(series.values)} values for "
                                 f"{len(self.categories)} categories")


# ---- Flame graphs ----
#
# A flame graph (1.204.0) shows call paths from a thread's start as stacked boxes, each as wide as the time spent in it and in
# everything it called. It travels as a chart of kind "flame" whose `root` is a tree of boxes; Markdown shows the widest paths as
# an indented list. As for every chart, each box's figure should also be in a table or a line of the report.

FLAME_MARKDOWN_DEPTH = 8                          # levels of boxes Markdown shows
FLAME_MARKDOWN_WIDTH = 3                          # the widest boxes Markdown shows under each box


@dataclass
class FlameBox:
    """One box: a call path's last method (`label`), its time including everything it called (`value`), how a program colours
    it (`role`, CHART_ROLES), what it is about (`ref`, a Ref), and the boxes for what it called, widest first. `smaller` marks
    the one box that gathers those too narrow to show apart, so a box's children never add up to less than they hold."""
    label: str
    value: float
    role: str = "neutral"
    ref: Ref = None
    children: list = field(default_factory=list)
    smaller: bool = False


def flame_boxes(box):
    """Every box of a tree, the root first, depth first."""
    stack = [box]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


@dataclass
class Flame:
    """A flame graph: `root` holds every path; `unit` is shown after each value and `value_label` says what it measures."""
    title: str
    description: str
    root: FlameBox
    unit: str = "ms"
    value_label: str = ""

    def __post_init__(self):
        for box in flame_boxes(self.root):
            if box.role not in CHART_ROLES:
                raise ValueError(f"chart role must be one of {', '.join(CHART_ROLES)}, not {box.role!r}")
            within = sum(child.value for child in box.children)
            if within > box.value + 0.001 * max(len(box.children), 1):
                raise ValueError(f"box {box.label!r} holds {box.value} but its boxes add up to {within}")


# ---- Globes ----
#
# A globe is a planet of tiles for a program to draw: every tile's point on the unit sphere (y up; longitude is
# atan2(x, -z) and latitude asin(y), as RimWorld reckons them), each tile's neighbours in order round it, and layers
# of one value per tile. A tile's outline joins the centres of the triangles it makes with each pair of neighbours
# next to each other, so a program needs no other geometry. Arrays travel as little-endian base64 in JSON.

GLOBE_DTYPES = {"B": "u8", "H": "u16", "i": "i32", "f": "f32"}   # array typecode -> name in JSON
GLOBE_LAYER_KINDS = ("categories", "measure", "names")            # names: a label per tile, never a colour
GLOBE_RAMPS = ("temperature", "rainfall", "elevation", "sequential", "pollution")
GLOBE_LINE_STYLES = ("river", "road")
GLOBE_HANDEDNESS = ("left", "right")
HEX_COLOUR = re.compile(r"^#[0-9a-f]{6}$")


@dataclass
class GlobeCategory:
    label: str
    colour: str = ""                              # "#rrggbb": the map's own colour for it (a biome's look), not a theme's
    description: str = ""
    water: bool = False                           # (1.161.0) a sea or lake: drawn as water, its depth from elevation
    texture: str = ""                             # (1.161.0) the game's picture for it, by the game's own path; "" none


@dataclass
class GlobeBand:
    """A named range of a measure, in shown units, such as the game's pollution bands."""
    label: str
    low: float
    high: float


@dataclass
class GlobeLayer:
    """One value per tile. A category layer's value is an index into categories; a measure's shown value is
    raw * scale + offset, in unit; a names layer's value is an index into categories, shown only as text."""
    key: str
    label: str
    description: str
    values: object                                # array.array, one per tile
    kind: str = "measure"
    categories: list = field(default_factory=list)   # GlobeCategory
    unit: str = ""
    scale: float = 1.0
    offset: float = 0.0
    precision: int = 0                            # decimals to show
    ramp: str = "sequential"
    missing: int = None                           # a raw value meaning "nothing here"
    missing_label: str = ""                       # what a missing value means, such as water
    overlay: bool = False                         # drawn over the chosen view; a raw 0 or missing value is clear
    bands: list = field(default_factory=list)     # GlobeBand


@dataclass
class GlobePlace:
    tile: int
    label: str
    kind: str                                     # what it is, such as Settlement
    group: str                                    # which list it belongs in, such as Your colonies
    role: str = "neutral"                         # CHART_ROLES: how a program colours it
    detail: str = ""                              # such as the faction's name
    priority: int = 0                             # higher is labelled first when labels crowd
    colour: str = ""                              # (1.161.0) "#rrggbb": the map's own colour for it, such as its faction's
    icon: str = ""                                # (1.161.0) the game's icon for it, by the game's own path; "" none
    icon_size: float = 1.0                        # (1.161.0) the icon's size, 1 for the game's usual size


@dataclass
class GlobePass:
    """(1.161.0) One pass of a line's ribbon: its colour and its half-width, as a share of the edge it crosses (0.5 fills
    the edge). Passes are drawn in order, so a wide dark one first makes an outline."""
    colour: str
    width: float
    layer: int = 0                                # passes of every kind of line are drawn lowest layer first


@dataclass
class GlobeLineStyle:
    """(1.161.0) How one kind of line is drawn: ribbons from a tile's centre to the middle of each edge it crosses, soft at
    their sides. Bending is noise added to each point: `bend_frequency` waves per planet radius, `bend` at most, in planet
    radii; `bend_squashed` squeezes the noise so it never passes `bend` (else it is added as it comes)."""
    passes: list = field(default_factory=list)    # GlobePass
    bend_frequency: float = 0.0
    bend: float = 0.0
    bend_squashed: bool = False
    pointed: bool = False                         # where a line ends, it narrows to a point at the tile's centre
    group: str = ""                               # two kinds in different groups meeting in a tile never blend into one
    over_water: bool = True                       # False: not drawn in water tiles


@dataclass
class GlobeLines:
    """Lines from tile centre to tile centre, such as roads, with a width from 1 to 4 for each piece."""
    key: str
    label: str
    description: str
    style: str
    pairs: object                                 # array.array("i"): two tiles per piece
    widths: object                                # array.array("B"): one per piece
    names: list = field(default_factory=list)     # what each piece is, by index in kinds
    kinds: object = None                          # array.array("H"): one per piece, an index into names
    styles: list = field(default_factory=list)    # (1.161.0) GlobeLineStyle, one per name, or none


@dataclass
class GlobeTags:
    """Short notes on some tiles, several per tile allowed, such as Caves or Coast."""
    key: str
    label: str
    names: list
    tiles: object                                 # array.array("i")
    tags: object                                  # array.array("H"): an index into names, one per entry in tiles


@dataclass
class GlobeLabel:
    """A named region's label where the game draws it: a point on the unit sphere and a size in tiles."""
    label: str
    kind: str
    position: tuple
    size: float = 1.0


@dataclass
class GlobeSprites:
    """(1.161.0) Pictures scattered over the tiles of a category layer, one per tile whose category has a texture, as the
    game scatters hills: each texture a sheet of `cells` x `cells` pictures, one chosen per tile; `size` the smallest
    and largest across, in tiles; `nudge` per category, how far off the tile's centre it may sit, in tiles. Placement
    comes from `seed`, so it never moves between readings."""
    key: str
    label: str
    layer: str                                    # the key of a categories layer
    textures: list                                # one per category of that layer, the game's path, "" none
    nudge: list                                   # one per category
    cells: int = 1
    size: tuple = (1.0, 1.0)
    seed: int = 0


@dataclass
class GlobeLight:
    """(1.161.0) Light on the planet: `sun` points from the planet to the sun, or None for even light; `day_night` says
    whether the game shows the night side (a person may still turn it either way); `surface` is a picture laid over all
    land at a large scale, by the game's own path, or ""."""
    sun: tuple = None
    day_night: bool = False
    surface: str = ""


@dataclass
class Globe:
    """A planet a program can draw and explore. Markdown cannot draw one: it says what the globe holds, and every
    figure a person needs should also be in a table of the report."""
    title: str
    description: str
    positions: object                             # array.array("f"): x, y, z for each tile
    ring_start: object                            # array.array("i"): tiles + 1 offsets into ring
    ring: object                                  # array.array("i"): each tile's neighbours, in order round it
    layers: list = field(default_factory=list)    # GlobeLayer; the first category layer is the default view
    places: list = field(default_factory=list)    # GlobePlace
    lines: list = field(default_factory=list)     # GlobeLines
    tags: list = field(default_factory=list)      # GlobeTags
    labels: list = field(default_factory=list)    # GlobeLabel
    sprites: list = field(default_factory=list)   # (1.161.0) GlobeSprites
    light: GlobeLight = None                      # (1.161.0)
    handedness: str = "right"                     # (1.161.0) "left": positions are a left-handed game's, as Unity's are
    labels_shown: bool = True                     # (1.161.0) whether the game shows region names, as the save says
    textures: dict = field(default_factory=dict)  # (1.162.0) the game's path -> a file on this PC that draws it

    @property
    def tiles(self):
        return len(self.positions) // 3

    def __post_init__(self):
        tiles = self.tiles
        problems = []
        if len(self.positions) != 3 * tiles or len(self.ring_start) != tiles + 1:
            problems.append("positions and ring_start do not agree on the number of tiles")
        for layer in self.layers:
            if layer.kind not in GLOBE_LAYER_KINDS:
                problems.append(f"layer {layer.key!r} has kind {layer.kind!r}")
            if layer.ramp not in GLOBE_RAMPS:
                problems.append(f"layer {layer.key!r} has ramp {layer.ramp!r}")
            if len(layer.values) != tiles:
                problems.append(f"layer {layer.key!r} has {len(layer.values)} values for {tiles} tiles")
        for place in self.places:
            if place.role not in CHART_ROLES:
                problems.append(f"place {place.label!r} has role {place.role!r}")
        for lines in self.lines:
            if lines.style not in GLOBE_LINE_STYLES:
                problems.append(f"lines {lines.key!r} have style {lines.style!r}")
            if len(lines.pairs) != 2 * len(lines.widths):
                problems.append(f"lines {lines.key!r} need two tiles and one width per piece")
            if lines.styles and len(lines.styles) != len(lines.names):
                problems.append(f"lines {lines.key!r} have {len(lines.styles)} styles for {len(lines.names)} names")
            for style in lines.styles:
                problems += [f"lines {lines.key!r} have a pass coloured {p.colour!r}" for p in style.passes
                             if not HEX_COLOUR.match(p.colour)]
        for place in self.places:
            if place.colour and not HEX_COLOUR.match(place.colour):
                problems.append(f"place {place.label!r} is coloured {place.colour!r}")
        keys = {layer.key: layer for layer in self.layers}
        for sprites in self.sprites:
            layer = keys.get(sprites.layer)
            if layer is None or layer.kind != "categories":
                problems.append(f"sprites {sprites.key!r} need a categories layer, not {sprites.layer!r}")
            elif not len(sprites.textures) == len(sprites.nudge) == len(layer.categories):
                problems.append(f"sprites {sprites.key!r} need a texture and a nudge per category")
        if self.handedness not in GLOBE_HANDEDNESS:
            problems.append(f"handedness {self.handedness!r}")
        if problems:
            raise ValueError("; ".join(problems))


@dataclass
class Section:
    heading: str
    blocks: list = field(default_factory=list)
    level: int = 2

    @property
    def table(self):
        """The section's first table, or None."""
        return next((b for b in self.blocks if isinstance(b, Table)), None)


@dataclass
class Fact:
    """A short labelled value about where a report came from or what it covers ("Save", "PG16.rws"): a program shows these
    as a strip above the opening lines, Markdown as one line (1.48.0)."""
    label: str
    value: str


@dataclass
class Report:
    title: str
    lines: list = field(default_factory=list)     # the opening paragraph, one line each
    blocks: list = field(default_factory=list)    # further opening blocks, before the first section
    sections: list = field(default_factory=list)
    facts: list = field(default_factory=list)     # Fact: shown before the opening lines

    def section(self, heading, *blocks, level=2):
        found = Section(heading, list(blocks), level)
        self.sections.append(found)
        return found


# ---- Redaction ----

def home_redactor(home=None):
    """A function that replaces the user's home folder with ~ in any text, whichever slashes the text uses."""
    home = str(Path.home() if home is None else home).rstrip("\\/")
    if len(home) < 3:
        return keep
    variants = {home, home.replace("\\", "/"), home.replace("/", "\\")}
    pattern = re.compile("|".join(re.escape(v) for v in sorted(variants, key=len, reverse=True)), re.IGNORECASE)
    return lambda text: pattern.sub("~", text)


def keep(text):
    return text


def _scrub(value, redact):
    return redact(value) if isinstance(value, str) else value


# ---- Markdown ----

def _table_lines(table, redact):
    if not table.rows:
        return [NOTHING]
    limit = lambda i: table.widths.get(i, CELL_LIMIT)
    lines = ["| " + " | ".join(cell(redact(str(h)), limit(i)) for i, h in enumerate(table.headers)) + " |",
             "| " + " | ".join("---" for _ in table.headers) + " |"]
    lines += ["| " + " | ".join(cell(_scrub(v, redact), limit(i)) for i, v in enumerate(row)) + " |"
              for row in table.rows]
    if table.total is not None and table.total > len(table.rows):
        lines += ["", f"Showing {len(table.rows):,} of {table.total:,}; {table.more}."]
    return lines


def _chart_value(value, unit):
    if value is None:
        return ""
    text = f"{value:,.0f}" if float(value).is_integer() or abs(value) >= 100 else f"{value:,.1f}"
    return f"{text}{unit}" if unit == "%" else f"{text} {unit}".rstrip()


def _chart_lines(chart, redact):
    """Text bars when each category has one value; otherwise a table of every series."""
    title = f"**{redact(chart.title)}**: {redact(chart.description)}"
    if not chart.categories:
        return [title, "", NOTHING]
    single = all(sum(s.values[i] is not None for s in chart.series) <= 1 for i in range(len(chart.categories)))
    if not single or chart.kind != "bar":
        headers = [chart.value_label or "Category", *(s.label for s in chart.series)]
        rows = [(c, *(_chart_value(s.values[i], chart.unit) for s in chart.series))
                for i, c in enumerate(chart.categories)]
        return [title, "", *_table_lines(Table(headers, rows), redact)]
    picked = [next(((s.values[i], s) for s in chart.series if s.values[i] is not None), (None, None))
              for i in range(len(chart.categories))]
    scale = max([abs(v) for v, _ in picked if v is not None] + [abs(line.value) for line in chart.lines] + [0])
    names = [redact(str(c)) for c in chart.categories]
    width = min(max(len(n) for n in names), 32)
    several = len(chart.series) > 1
    out = []
    for name, (value, series) in zip(names, picked):
        bar = "" if value is None or not scale else "█" * max(1, round(abs(value) / scale * BAR_WIDTH))
        note = f"  ({redact(series.label)})" if several and series is not None else ""
        out.append(f"{name[:width]:<{width}} {bar:<{BAR_WIDTH}} {_chart_value(value, chart.unit)}{note}".rstrip())
    marks = "; ".join(f"{redact(line.label)} {_chart_value(line.value, chart.unit)}" for line in chart.lines)
    return [title, "", "```text", *out, "```", *([f"Lines: {marks}."] if marks else [])]


def _flame_lines(flame, redact):
    """The widest paths as an indented list: FLAME_MARKDOWN_WIDTH boxes under each, FLAME_MARKDOWN_DEPTH levels down."""
    out = []
    stack = [(flame.root, 0)]
    while stack:
        box, depth = stack.pop()
        out.append(f"{'  ' * depth}- {redact(box.label)}: {_chart_value(box.value, flame.unit)}")
        if depth + 1 < FLAME_MARKDOWN_DEPTH:
            shown = box.children[:FLAME_MARKDOWN_WIDTH]
            stack.extend((child, depth + 1) for child in reversed(shown))
    return [f"**{redact(flame.title)}**: {redact(flame.description)}", "", *out]


def _flame_json(box, redact):
    found = {"label": redact(box.label), "value": float(box.value), "role": box.role}
    if box.ref is not None:
        found["ref"] = _ref_json(box.ref, redact)
    if box.smaller:
        found["smaller"] = True
    if box.children:
        found["children"] = [_flame_json(child, redact) for child in box.children]
    return found


def _globe_lines(globe, redact):
    views = [layer.label for layer in globe.layers if layer.kind != "names" and not layer.overlay]
    overlays = [layer.label for layer in globe.layers if layer.overlay]
    parts = [f"{globe.tiles:,} tiles", f"views: {', '.join(views) or 'none'}"]
    if overlays:
        parts.append(f"overlays: {', '.join(overlays)}")
    parts.append(f"{len(globe.places):,} places")
    parts += [f"{len(lines.widths):,} pieces of {lines.label.lower()}" for lines in globe.lines]
    return [f"**{redact(globe.title)}**: {redact(globe.description)}", "",
            redact(f"A globe for a program to draw ({'; '.join(parts)}). The tables in this report list what it shows.")]


def _block_lines(block, redact):
    if isinstance(block, Findings):
        return [f"- {redact(str(item.text))}" for item in block.items] or [NOTHING]
    if isinstance(block, Chart):
        return _chart_lines(block, redact)
    if isinstance(block, Flame):
        return _flame_lines(block, redact)
    if isinstance(block, Globe):
        return _globe_lines(block, redact)
    if isinstance(block, str):
        return [redact(block)]
    if isinstance(block, Bullets):
        return [f"- {redact(str(item))}" for item in block.items]
    if isinstance(block, Table):
        return _table_lines(block, redact)
    if isinstance(block, Code):
        return [f"```{block.language}", *(redact(str(line)) for line in block.lines), "```"]
    raise TypeError(f"not a report block: {type(block).__name__}")


def render_markdown(report, redact=None):
    redact = redact or keep
    out = [f"# {redact(report.title)}", ""]
    if report.facts:
        out += ["; ".join(f"{redact(f.label)}: {redact(f.value)}" for f in report.facts), ""]
    if report.lines:
        out += [*(redact(line) for line in report.lines), ""]
    for block in report.blocks:
        out += [*_block_lines(block, redact), ""]
    for section in report.sections:
        out += [f"{'#' * section.level} {redact(section.heading)}", ""]
        for block in section.blocks or [NOTHING]:
            out += [*_block_lines(block, redact), ""]
    return "\n".join(out)


# ---- JSON ----

def _number(value):
    """(the number, its unit) in a cell, or None when it holds no number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value, ""
    match = _NUMBER.match(value.strip()) if isinstance(value, str) else None
    return (float(match.group(1).replace(",", "")), match.group(2) or "") if match else None


def _empty(value):
    return value is None or value == ""


def _column_values(cells):
    """Each cell's number, or all None unless every filled cell is a number in the same unit: a column to sort as text."""
    numbers = [None if _empty(cell) else _number(cell) for cell in cells]
    filled = [number for cell, number in zip(cells, numbers) if not _empty(cell)]
    if not filled or None in filled or len({unit for _, unit in filled}) > 1:
        return [None] * len(cells)
    return [number[0] if number else None for number in numbers]


def _table_values(table):
    """For each row, the number each cell sorts by, or None."""
    columns = [_column_values(list(column)) for column in zip(*table.rows)]
    return [list(row) for row in zip(*columns)]


def _array_json(values):
    """An array.array as {"dtype", "count", "data"}: little-endian bytes in base64."""
    if values is None:
        return None
    if values.typecode not in GLOBE_DTYPES:
        raise TypeError(f"a globe array cannot have typecode {values.typecode!r}")
    if sys.byteorder == "big" and values.itemsize > 1:
        values = array(values.typecode, values)
        values.byteswap()
    return {"dtype": GLOBE_DTYPES[values.typecode], "count": len(values),
            "data": base64.b64encode(values.tobytes()).decode("ascii")}


def _globe_json(globe, redact):
    text = lambda value: redact(str(value))
    return {"type": "globe", "title": text(globe.title), "description": text(globe.description), "tiles": globe.tiles,
            "positions": _array_json(globe.positions), "ring_start": _array_json(globe.ring_start),
            "ring": _array_json(globe.ring),
            "layers": [{"key": layer.key, "label": text(layer.label), "description": text(layer.description),
                        "kind": layer.kind, "values": _array_json(layer.values),
                        "categories": [{"label": text(c.label), "colour": c.colour, "description": text(c.description),
                                        "water": c.water, "texture": c.texture}
                                       for c in layer.categories],
                        "unit": layer.unit, "scale": layer.scale, "offset": layer.offset, "precision": layer.precision,
                        "ramp": layer.ramp, "missing": layer.missing,
                        "missing_label": text(layer.missing_label), "overlay": layer.overlay,
                        "bands": [{"label": text(b.label), "low": b.low, "high": b.high} for b in layer.bands]}
                       for layer in globe.layers],
            "places": [{"tile": p.tile, "label": text(p.label), "kind": text(p.kind), "group": text(p.group),
                        "role": p.role, "detail": text(p.detail), "priority": p.priority, "colour": p.colour,
                        "icon": p.icon, "icon_size": float(p.icon_size)} for p in globe.places],
            "lines": [{"key": lines.key, "label": text(lines.label), "description": text(lines.description),
                       "style": lines.style, "pairs": _array_json(lines.pairs), "widths": _array_json(lines.widths),
                       "names": [text(n) for n in lines.names], "kinds": _array_json(lines.kinds),
                       "styles": [_line_style_json(style) for style in lines.styles]}
                      for lines in globe.lines],
            "tags": [{"key": tags.key, "label": text(tags.label), "names": [text(n) for n in tags.names],
                      "tiles": _array_json(tags.tiles), "tags": _array_json(tags.tags)} for tags in globe.tags],
            "labels": [{"label": text(label.label), "kind": text(label.kind),
                        "position": [float(v) for v in label.position], "size": float(label.size)}
                       for label in globe.labels],
            "sprites": [{"key": s.key, "label": text(s.label), "layer": s.layer, "textures": list(s.textures),
                         "nudge": [float(n) for n in s.nudge], "cells": s.cells,
                         "size": [float(v) for v in s.size], "seed": s.seed} for s in globe.sprites],
            "light": None if globe.light is None else {
                "sun": None if globe.light.sun is None else [float(v) for v in globe.light.sun],
                "day_night": globe.light.day_night, "surface": globe.light.surface},
            "handedness": globe.handedness, "labels_shown": globe.labels_shown,
            "textures": {path: redact(str(file)) for path, file in sorted(globe.textures.items())}}


def _line_style_json(style):
    return {"passes": [{"colour": p.colour, "width": float(p.width), "layer": p.layer} for p in style.passes],
            "bend_frequency": float(style.bend_frequency), "bend": float(style.bend),
            "bend_squashed": style.bend_squashed, "pointed": style.pointed, "group": style.group,
            "over_water": style.over_water}


def _ref_json(ref, redact, column=None):
    found = {"kind": ref.kind, "id": redact(ref.id)}
    if column is not None:
        found["column"] = column
    for key in ("of", "of_kind", "package"):
        if getattr(ref, key):
            found[key] = redact(getattr(ref, key))
    return found


def finding_json(finding, redact=None):
    """One Finding as the JSON a findings block holds, for a tool that keeps findings of its own (1.152.0)."""
    redact = redact or keep
    return {"text": redact(str(finding.text)), "role": finding.role,
            "value": None if finding.value is None else float(finding.value), "unit": finding.unit,
            "refs": [_ref_json(r, redact) for r in finding.refs]}


def _block_json(block, redact):
    if isinstance(block, Findings):
        return {"type": "findings", "items": [finding_json(f, redact) for f in block.items]}
    if isinstance(block, Globe):
        return _globe_json(block, redact)
    if isinstance(block, str):
        return {"type": "text", "text": redact(block)}
    if isinstance(block, Bullets):
        return {"type": "bullets", "items": [redact(str(i)) for i in block.items]}
    if isinstance(block, Table):
        found = {"type": "table", "headers": [redact(str(h)) for h in block.headers],
                 "rows": [[_scrub(v, redact) for v in row] for row in block.rows],
                 "values": _table_values(block),
                 "total": block.total if block.total is not None else len(block.rows)}
        if block.refs is not None:
            if len(block.refs) != len(block.rows):
                raise ValueError(f"a table has {len(block.rows)} rows but refs for {len(block.refs)}")
            found["refs"] = [[_ref_json(ref, redact, column) for column, ref in sorted((row or {}).items())]
                             for row in block.refs]
        return found
    if isinstance(block, Code):
        return {"type": "code", "language": block.language, "lines": [redact(str(l)) for l in block.lines]}
    if isinstance(block, Flame):
        # A chart of its own kind: the empty categories and series keep an older program's chart reader whole.
        return {"type": "chart", "kind": "flame", "title": redact(block.title), "description": redact(block.description),
                "unit": block.unit, "value_label": redact(block.value_label), "stacked": False, "categories": [],
                "series": [], "lines": [], "root": _flame_json(block.root, redact)}
    if isinstance(block, Chart):
        return {"type": "chart", "kind": block.kind, "title": redact(block.title),
                "description": redact(block.description), "unit": block.unit, "value_label": redact(block.value_label),
                "stacked": block.stacked, "categories": [redact(str(c)) for c in block.categories],
                "series": [{"label": redact(s.label), "role": s.role,
                            "values": [None if v is None else float(v) for v in s.values]} for s in block.series],
                "lines": [{"label": redact(l.label), "value": float(l.value), "role": l.role} for l in block.lines]}
    raise TypeError(f"not a report block: {type(block).__name__}")


def render_json(report, redact=None):
    redact = redact or keep
    return {"format": JSON_FORMAT, "title": redact(report.title),
            "facts": [{"label": redact(f.label), "value": redact(f.value)} for f in report.facts],
            "lines": [redact(l) for l in report.lines],
            "blocks": [_block_json(b, redact) for b in report.blocks],
            "sections": [{"heading": redact(s.heading), "level": s.level,
                          "blocks": [_block_json(b, redact) for b in s.blocks]} for s in report.sections]}


# ---- The envelope: what every command's --json prints ----

def _scrub_tree(value, redact):
    if isinstance(value, os.PathLike):
        value = os.fspath(value)
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {key: _scrub_tree(item, redact) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub_tree(item, redact) for item in value]
    return value


def envelope(tool, report, redact=None, data=None):
    """One shape for every command: which tool and kit made it, its report, and any data of its own."""
    redact = redact or keep
    return {"envelope": ENVELOPE_FORMAT, "tool": tool, "kit_version": __version__, "report": render_json(report, redact),
            "data": _scrub_tree(data or {}, redact)}


def envelope_text(tool, report, redact=None, data=None):
    return json.dumps(envelope(tool, report, redact, data), indent=1, ensure_ascii=False, default=str)
