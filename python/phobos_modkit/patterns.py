"""patterns: surfaces that repeat (a floor, deck plate, matting), drawn from a short description and seamless because they are built that way (1.329.0).

    patterns check --file FILE [--name NAME] [--pictures DIR]             each description: whether it can be drawn, and why not
    patterns draw --file FILE --out DIR [--name NAME] [--pictures DIR]    draws each as NAME.png, and NAME-laid.png with copies side by side to look at
    patterns seams PICTURE [PICTURE ...] [--tile WxH]                     whether a picture meets itself at its edges, whoever made it

FILE is JSON: a list of entries, or an object with one under `entries`. An entry has a `name` and a `pattern`, its own or under
`art_plan`, as an art request keeps it. A pattern says its `kind` (stripes, planks, tread), its `tile` in finished pixels, its
spacing, its colours and a `seed`. The same description always draws the same picture.

A pattern may take its colours and grain from a picture, named under `from`: a colour given as a number from 0 to 100 is
that picture's tone so far up from its darkest, and `grain` lays patches of its boards or ribs along the drawn ones. The spacing
stays the description's, so the tile still meets itself.

Everything is drawn four times larger on a canvas that wraps round: what crosses one edge comes back in at the other. It is then
averaged down in whole blocks of pixels, never with a filter that reaches past the edge. A spacing that does not divide the tile
is refused, with the nearest ones that do. No game is known here: how many pixels a cell of floor takes, how large a picture the
game wants and where it ships are its repository's.
"""
from __future__ import annotations

import argparse
from array import array
import json
from pathlib import Path
import random
import sys

from .manifest import READS, WRITES
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
FINE = 4            # canvas pixels to a finished one, each way
LARGEST = 2048      # finished pixels a tile may have on a side: the canvas is sixteen times its area
LAID = 3            # copies each way in NAME-laid.png
STEP_ALLOWED = 1.0  # of 255: a step at the edges this much over the largest inside is still no seam
TONE_REACH = 2      # a tone taken from a picture is the mean of its pixels this much of 100 either side
SEAM_SHARE = 0.5    # in a source, a line darker than this far from its darkest line to its lightest is a seam or a groove
CLEAR_OF_SEAM = 0.15     # of a source's board, left off each side: its lit and shaded edges are not its grain
SIDE_BY_SIDE, UP_AND_DOWN = "side by side", "up and down"


class PatternError(ValueError):
    """A description that cannot be drawn, or a file that cannot be read, with the reason in words."""


def _number(pattern, key, default=None, least=0.0):
    value = pattern.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PatternError(f"{key} must be a number" + ("" if value is not None else ", and is missing"))
    if value < least:
        raise PatternError(f"{key} is {value:g}, and must be {least:g} or more")
    return value


def _pair(pattern, key, default=None):
    value = pattern.get(key, default)
    if not (isinstance(value, (list, tuple)) and len(value) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 for v in value)):
        raise PatternError(f"{key} must be two numbers above 0, across and down")
    return value[0], value[1]


def _choice(pattern, key, choices, default):
    value = pattern.get(key, default)
    if value not in choices:
        raise PatternError(f"{key} is {value!r}, and must be one of: {', '.join(choices)}")
    return value


def _times(length, spacing, what, even=False):
    """How often a spacing fits the tile exactly, or a refusal naming the nearest spacings that do. `even`: the pattern alternates, so
    an odd count would put two alike side by side where the tile meets itself."""
    count = round(length / spacing)
    if count >= 1 and abs(count * spacing - length) < 1e-6 and not (even and count % 2):
        return count
    step = 2 if even else 1
    below = max(step, int(length / spacing) // step * step)
    near = " or ".join(f"{length / n:g}" for n in (below + step, below))
    raise PatternError(f"{what} of {spacing:g} px does not fit the tile's {length} px "
                       + ("an even number of times" if even else "a whole number of times") + f": {near} would")


def colour(value, what):
    """A colour as (red, green, blue), from "#RRGGBB" or three numbers from 0 to 255."""
    if isinstance(value, str) and len(value) == 7 and value.startswith("#"):
        try:
            return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))
        except ValueError:
            pass
    if isinstance(value, (list, tuple)) and len(value) == 3 and all(isinstance(v, int) and 0 <= v <= 255 for v in value):
        return tuple(value)
    raise PatternError(f"the colour {what} must be \"#RRGGBB\" or three whole numbers from 0 to 255")


def lighter(tone, share):
    """A colour made lighter (or, with a negative share, darker) by a share of itself. The share is moved to the nearest that shifts the
    strongest channel by a whole tone, so near-equal channels move together and a grey keeps no tint from rounding."""
    share = round(max(tone) * share) / max(tone) if max(tone) else 0
    return tuple(max(0, min(255, round(v * (1 + share)))) for v in tone)


def _pillow():
    """Pillow's Image, ImageChops and ImageDraw, or a refusal saying how to get them: the kit's other commands run without it."""
    try:
        from PIL import Image, ImageChops, ImageDraw
    except ImportError:
        raise PatternError("this needs Pillow: python -m pip install Pillow") from None
    return Image, ImageChops, ImageDraw


class Canvas:
    """The tile, FINE times larger, wrapping round at its edges. Its measures are finished pixels."""

    def __init__(self, tile, ground):
        image, _, draw_on = _pillow()
        self.width, self.height = tile[0] * FINE, tile[1] * FINE
        self.image = image.new("RGB", (self.width, self.height), ground)
        self.pen = draw_on.Draw(self.image)

    def _copies(self, left, top, right, bottom):
        """The offsets at which a shape between these canvas pixels shows on the tile."""
        for dy in range(-(bottom // self.height) * self.height, -top + self.height, self.height):
            for dx in range(-(right // self.width) * self.width, -left + self.width, self.width):
                if left + dx < self.width and right + dx > 0 and top + dy < self.height and bottom + dy > 0:
                    yield dx, dy

    def box(self, left, top, right, bottom, fill):
        left, top, right, bottom = (round(v * FINE) for v in (left, top, right, bottom))
        if right <= left or bottom <= top:
            return
        for dx, dy in self._copies(left, top, right, bottom):
            self.pen.rectangle((left + dx, top + dy, right + dx - 1, bottom + dy - 1), fill=fill)

    def shape(self, points, fill):
        points = [(round(x * FINE), round(y * FINE)) for x, y in points]
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        for dx, dy in self._copies(min(xs), min(ys), max(xs) + 1, max(ys) + 1):
            self.pen.polygon([(x + dx, y + dy) for x, y in points], fill=fill)

    def dot(self, x, y, radius, fill):
        left, top, size = round((x - radius) * FINE), round((y - radius) * FINE), round(2 * radius * FINE)
        for dx, dy in self._copies(left, top, left + size, top + size):
            self.pen.ellipse((left + dx, top + dy, left + dx + size - 1, top + dy + size - 1), fill=fill)

    def lay(self, patch, left, top):
        """A picture already at the canvas's own scale, laid with its corner here, given in finished pixels."""
        left, top = round(left * FINE), round(top * FINE)
        for dx, dy in self._copies(left, top, left + patch.width, top + patch.height):
            self.image.paste(patch, (left + dx, top + dy))

    def finished(self):
        return self.image.reduce(FINE)


class Turned:
    """A canvas whose across is down and down is across, so a kind is written once and runs either way."""

    def __init__(self, canvas):
        self.canvas = canvas

    def box(self, left, top, right, bottom, fill):
        self.canvas.box(top, left, bottom, right, fill)

    def lay(self, patch, left, top):
        self.canvas.lay(patch.transpose(_pillow()[0].Transpose.TRANSPOSE), top, left)


class Source:
    """The picture a pattern takes its tones and its grain from: another picture's box, turned so that its boards or ribs run across."""

    def __init__(self, said, folder):
        image = _pillow()[0]
        if not isinstance(said, dict) or not isinstance(said.get("picture"), str) or not said["picture"]:
            raise PatternError("from must name a picture")
        strange = sorted(set(said) - {"picture", "box", "runs"})
        if strange:
            raise PatternError("from has nothing named " + ", ".join(strange))
        try:
            with image.open(Path(folder or ".") / said["picture"]) as opened:
                picture = opened.convert("RGB")
        except OSError:
            raise PatternError(f"the picture {said['picture']} is not there, or cannot be read") from None
        box = said.get("box", [0, 0, *picture.size])
        if not (isinstance(box, (list, tuple)) and len(box) == 4 and all(isinstance(v, int) and not isinstance(v, bool) for v in box)
                and 0 <= box[0] < box[2] <= picture.width and 0 <= box[1] < box[3] <= picture.height):
            raise PatternError(f"the box {box} is not left, top, right, bottom inside {said['picture']}, {picture.width} by {picture.height}")
        picture = picture.crop(tuple(box))
        self.picture = picture.transpose(image.Transpose.TRANSPOSE) if _choice(said, "runs", ("across", "down"), "across") == "down" else picture
        self.light = self.picture.convert("L")
        self.boards = None

    def tone(self, share):
        """The mean colour of the pixels this far up its tones, from 0 for its darkest to 100 for its lightest."""
        from PIL import ImageStat
        counts = self.light.histogram()
        total = sum(counts)

        def level(part):
            wanted, passed = max(0, min(100, part)) / 100 * total, 0
            for value, count in enumerate(counts):
                passed += count
                if count and passed >= wanted:
                    return value
            return 255

        low, high = level(share - TONE_REACH), level(share + TONE_REACH)
        inside = self.light.point([255 if low <= value <= high else 0 for value in range(256)])
        return tuple(round(v) for v in ImageStat.Stat(self.picture, inside).mean)

    def found(self):
        """The boards or ribs in it, as (top, bottom) rows clear of the seams between them."""
        if self.boards is None:
            image = _pillow()[0]
            lines = array("f", self.light.convert("F").resize((1, self.light.height), image.Resampling.BOX).tobytes())
            cut = min(lines) + (max(lines) - min(lines)) * SEAM_SHARE
            runs, start = [], None
            for y, line in enumerate([*lines, -1]):
                if line >= cut and start is None:
                    start = y
                elif line < cut and start is not None:
                    runs.append((start, y))
                    start = None
            tallest = max((b - a for a, b in runs), default=0)
            clear = [(a + max(1, round((b - a) * CLEAR_OF_SEAM)), b - max(1, round((b - a) * CLEAR_OF_SEAM)))
                     for a, b in runs if (b - a) * 2 > tallest]     # one cut by the box's edge is left out
            self.boards = [(a, b) for a, b in clear if b - a >= 3]
        if not self.boards:
            raise PatternError("no boards or ribs were found in the picture to take grain from: check its box, and which way it runs")
        return self.boards

    def grain(self, size, tone, strength, rng, loop=False):
        """A patch of one of its boards at this many canvas pixels, its mean moved to the tone. `loop`: it meets itself end to end."""
        image, chops, _ = _pillow()
        wide, high = size
        top, bottom = rng.choice(self.found())
        most = self.picture.width
        parts = max(1, -(-round(wide * (bottom - top) / high) // (2 * most))) if loop else 1
        part = -(-wide // (2 * parts)) if loop else wide
        taken = max(3, min(most, round(part * (bottom - top) / high)))
        left = rng.randrange(most - taken + 1)
        patch = self.picture.crop((left, top, left + taken, bottom))
        for way in (image.Transpose.FLIP_LEFT_RIGHT, image.Transpose.FLIP_TOP_BOTTOM):
            if rng.random() < 0.5:
                patch = patch.transpose(way)
        patch = patch.resize((part, high), image.Resampling.BICUBIC)
        mean = patch.resize((1, 1), image.Resampling.BOX).getpixel((0, 0))
        patch = image.merge("RGB", [band.point([max(0, min(255, round(tone[n] + (value - mean[n]) * strength))) for value in range(256)])
                                    for n, band in enumerate(patch.split())])
        if not loop:
            return patch
        whole = image.new("RGB", (part * 2 * parts, high))
        for n in range(2 * parts):
            whole.paste(patch.transpose(image.Transpose.FLIP_LEFT_RIGHT) if n % 2 else patch, (n * part, 0))
        return whole if whole.width == wide else whole.resize((wide, high), image.Resampling.BICUBIC)


def _run(pattern, tile, default):
    """Which way a pattern runs, as (whether it is turned, the tile's length along the run, its length across the run)."""
    runs = _choice(pattern, "runs", ("across", "down"), default)
    return runs == "down", *(tile if runs == "across" else (tile[1], tile[0]))


def _strength(pattern, source):
    """How strongly a source's grain is laid: 0 for none, 1 as it is in the picture."""
    strength = _number(pattern, "grain", 0)
    if strength and source is None:
        raise PatternError("grain is taken from a picture, and from names none")
    return strength


def _stripes(pattern, tile, tones, rng, source):
    """Raised ribs with grooves between them, each rib lit along one edge and shaded along the other."""
    turned, along, over = _run(pattern, tile, "down")
    pitch = _number(pattern, "pitch", least=1)
    raised = _number(pattern, "raised", pitch / 2, least=0.25)
    edge, strength = _number(pattern, "edge", 0), _strength(pattern, source)
    if raised >= pitch:
        raise PatternError(f"raised is {raised:g} px, and must be less than the pitch of {pitch:g} px")
    if 2 * edge > raised:
        raise PatternError(f"edge is {edge:g} px, and both edges must fit on a rib of {raised:g} px")
    count = _times(over, pitch, "a pitch")
    canvas = Canvas(tile, tones("groove"))
    pen = Turned(canvas) if turned else canvas
    for n in range(count):
        top = n * pitch + (pitch - raised) / 2
        if strength:
            high = round((top + raised) * FINE) - round(top * FINE)
            pen.lay(source.grain((along * FINE, high), tones("raised"), strength, rng, loop=True), 0, top)
        else:
            pen.box(0, top, along, top + raised, tones("raised"))
        if edge:
            pen.box(0, top, along, top + edge, tones("light"))
            pen.box(0, top + raised - edge, along, top + raised, tones("shade"))
    return canvas


def _planks(pattern, tile, tones, rng, source):
    """Boards laid end to end in rows, the ends of one row clear of the next one's."""
    turned, along, over = _run(pattern, tile, "across")
    width, length = _number(pattern, "width", least=1), _number(pattern, "length", least=2)
    seam, edge = _number(pattern, "seam", 1), _number(pattern, "edge", 0)
    vary, streaks = _number(pattern, "vary", 0), int(_number(pattern, "streaks", 0))
    strength = _strength(pattern, source)
    if seam + 2 * edge >= width:
        raise PatternError(f"a board {width:g} px wide has no room for a seam of {seam:g} px and its edges")
    rows, boards = _times(over, width, "a width"), _times(along, length, "a length")
    canvas = Canvas(tile, tones("seam"))
    pen = Turned(canvas) if turned else canvas
    starts = _starts(rows, length, _choice(pattern, "stagger", ("random", "half", "third", "none"), "random"), rng)
    for row in range(rows):
        top = row * width
        for board in range(boards):
            left = starts[row] + board * length
            right, bottom = left + length - seam, top + width - seam
            shift = rng.uniform(-vary, vary) / 100
            if strength:
                size = (round(right * FINE) - round(left * FINE), round(bottom * FINE) - round(top * FINE))
                pen.lay(source.grain(size, lighter(tones("plank"), shift), strength, rng), left, top)
            else:
                pen.box(left, top, right, bottom, lighter(tones("plank"), shift))
            for _ in range(streaks):
                size = rng.uniform(0.15, 0.5) * length
                x, y = rng.uniform(left, right - size), rng.uniform(top + edge, bottom - edge - 0.5)
                pen.box(x, y, x + size, y + 0.5, lighter(tones("streak"), shift))
            if edge:
                pen.box(left, top, right, top + edge, lighter(tones("light"), shift))
    return canvas


def _starts(rows, length, stagger, rng):
    """Where each row's first joint is. Random ones keep a fifth of a board clear of the row before, and the last row of the first."""
    if stagger != "random":
        every = {"none": 1, "half": 2, "third": 3}[stagger]
        if rows % every:
            raise PatternError(f"a stagger of {stagger} needs a number of rows that divides by {every}, and the tile has {rows}")
        return [row % every * length / every for row in range(rows)]

    def clear(a, b):
        apart = abs(a - b) % length
        return min(apart, length - apart) >= length / 5

    found = []
    for row in range(rows):
        for _ in range(200):
            start = rng.randrange(int(length))     # whole pixels, so every joint is as sharp as the next
            if (not found or clear(start, found[-1])) and (row < rows - 1 or row == 0 or clear(start, found[0])):
                break
        found.append(start)
    return found


def _tread(pattern, tile, tones, rng, source):
    """Steel plates with raised bars leaning left and right by turns, seams between the plates and a rivet in each corner."""
    pitch = _number(pattern, "pitch", least=1)
    long, wide = _pair(pattern, "bar")
    seam, rivet, vary = _number(pattern, "seam", 1), _number(pattern, "rivet", 0), _number(pattern, "vary", 0)
    edge = _number(pattern, "edge", 0)
    across, down = _times(tile[0], pitch, "a pitch", even=True), _times(tile[1], pitch, "a pitch", even=True)
    plate = _pair(pattern, "plate", tile)
    columns, rows = _times(tile[0], plate[0], "a plate's width"), _times(tile[1], plate[1], "a plate's height")
    stagger = _choice(pattern, "stagger", ("half", "none"), "none")
    if stagger == "half" and rows % 2:
        raise PatternError(f"a stagger of half needs an even number of rows of plates, and the tile has {rows}")
    canvas = Canvas(tile, tones("seam"))
    shifts = [plate[0] / 2 if stagger == "half" and row % 2 else 0 for row in range(rows)]
    corner = seam / 2 + edge + rivet * 2
    for row in range(rows):
        for column in range(columns):
            left, top = column * plate[0] + shifts[row] + seam / 2, row * plate[1] + seam / 2
            right, bottom = left + plate[0] - seam, top + plate[1] - seam
            shift = rng.uniform(-vary, vary) / 100
            canvas.box(left, top, right, bottom, lighter(tones("plate"), shift))
            if edge:
                canvas.box(left, top, right, top + edge, tones("light"))
                canvas.box(left, bottom - edge, right, bottom, tones("shade"))
    reach = (long + wide) / 2 * 0.7072     # how far a bar leaning at 45 degrees goes from its middle, each way
    for j in range(down):
        for i in range(across):
            x, y = (i + 0.5) * pitch, (j + 0.5) * pitch
            row = int(y // plate[1])
            dx, dy = (x - shifts[row]) % plate[0], y % plate[1]
            gap_x, gap_y = min(dx, plate[0] - dx), min(dy, plate[1] - dy)
            if min(gap_x, gap_y) < reach + seam / 2 + edge or (rivet and max(gap_x, gap_y) < reach + corner + rivet):
                continue
            lean = 1 if (i + j) % 2 else -1
            for off, tone in (((0.5, 0.5), "shade"), ((0, 0), "bar")):
                canvas.shape(_bar(x + off[0], y + off[1], long, wide, lean), tones(tone))
    if rivet:
        for row in range(rows):
            for column in range(columns):
                left, top = column * plate[0] + shifts[row], row * plate[1]
                for x in (left + corner, left + plate[0] - corner):
                    for y in (top + corner, top + plate[1] - corner):
                        canvas.dot(x + 0.5, y + 0.5, rivet, tones("shade"))
                        canvas.dot(x, y, rivet, tones("light"))
    return canvas


def _bar(x, y, long, wide, lean):
    """A bar's outline: pointed at both ends, leaning at 45 degrees, to the right (1) or the left (-1)."""
    half, side, slope = long / 2, wide / 2, 0.7071
    points = [(-half, 0), (-half + side, -side), (half - side, -side), (half, 0), (half - side, side), (-half + side, side)]
    return [(x + (a * slope + b * slope) * lean, y - a * slope + b * slope) for a, b in points]


# Each kind: what draws it, its own measures, the colours it needs, and those it needs only when a measure is above 0.
KINDS = {
    "stripes": (_stripes, ("pitch", "raised", "edge", "runs", "grain"), ("raised", "groove"), {"light": ("edge",), "shade": ("edge",)}),
    "planks": (_planks, ("width", "length", "seam", "edge", "vary", "streaks", "stagger", "runs", "grain"), ("plank", "seam"),
               {"light": ("edge",), "streak": ("streaks",)}),
    "tread": (_tread, ("pitch", "bar", "plate", "seam", "edge", "rivet", "vary", "stagger"), ("plate", "bar", "shade", "seam"),
              {"light": ("edge", "rivet")}),
}
EVERY = ("kind", "tile", "colours", "seed", "from")     # what every pattern may say


def tile_of(pattern):
    """The size of the pattern's tile, in finished pixels."""
    width, height = _pair(pattern, "tile")
    if width != int(width) or height != int(height) or max(width, height) > LARGEST:
        raise PatternError(f"tile must be whole pixels, {LARGEST} at most each way")
    return int(width), int(height)


def draw(pattern, pictures=None):
    """The tile a description draws, as an RGB Pillow picture that meets itself at every edge. Refuses one that cannot repeat exactly.
    `pictures`: the folder a picture named under `from` is looked for in."""
    if not isinstance(pattern, dict):
        raise PatternError("a pattern must be an object with a kind, a tile, its spacing and its colours")
    kind = pattern.get("kind")
    if kind not in KINDS:
        raise PatternError(f"the kind {kind!r} is not one this can draw: {', '.join(KINDS)}")
    maker, measures, always, when = KINDS[kind]
    strange = sorted(set(pattern) - set(EVERY) - set(measures))
    if strange:
        raise PatternError(f"{kind} has no measure named " + ", ".join(strange))
    tile, given = tile_of(pattern), pattern.get("colours") or {}
    needed = set(always) | {name for name, keys in when.items() if any(pattern.get(key) for key in keys)}
    missing = sorted(needed - set(given))
    if missing:
        raise PatternError("the colours are missing " + ", ".join(missing))
    unknown = sorted(set(given) - set(always) - set(when))
    if unknown:
        raise PatternError(f"{kind} has no colour named " + ", ".join(unknown))
    source = Source(pattern["from"], pictures) if pattern.get("from") is not None else None
    found = {name: _toned(value, name, source) for name, value in given.items()}
    return maker(pattern, tile, found.__getitem__, random.Random(f"{pattern.get('seed', 0)}"), source).finished()


def _toned(value, what, source):
    """A colour as it is given, or the source's tone when it is given as a number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return colour(value, what)
    if source is None:
        raise PatternError(f"the colour {what} is a number, a tone of a picture, and from names none")
    if not 0 <= value <= 100:
        raise PatternError(f"the colour {what} is {value:g}, and a tone runs from 0, the darkest, to 100, the lightest")
    return source.tone(value)


def laid(tile, across=LAID, down=LAID):
    """The tile laid side by side, as a game lays it."""
    sheet = _pillow()[0].new(tile.mode, (tile.width * across, tile.height * down))
    for y in range(down):
        for x in range(across):
            sheet.paste(tile, (x * tile.width, y * tile.height))
    return sheet


def seam(picture):
    """How a picture meets itself: for each way, the step in tone from its last line of pixels to its first, and the largest step
    between two neighbouring lines inside it, both of 255. A step at the edge well above any inside shows as a grid when it is laid."""
    image, chops, _ = _pillow()
    flat = picture.convert("RGB")
    found = {}
    for way, offset, size in ((SIDE_BY_SIDE, (1, 0), (flat.width, 1)), (UP_AND_DOWN, (0, 1), (1, flat.height))):
        if flat.width * offset[0] + flat.height * offset[1] < 3:
            raise PatternError("a picture must be at least 3 pixels each way")
        apart = chops.difference(flat, chops.offset(flat, *offset))
        lines = [sum(p) / 3 for p in _means(apart, size, image)]
        found[way] = {"edge": round(lines[0], 2), "inside": round(max(lines[1:]), 2),
                      "meets": lines[0] <= max(lines[1:]) + STEP_ALLOWED}
    return found


def _means(apart, size, image):
    """The mean of each line of a picture, channel by channel, to a fraction of a tone (a resize of whole numbers would round it)."""
    parts = [part.convert("F").resize(size, image.Resampling.BOX).tobytes() for part in apart.split()]
    return list(zip(*(array("f", part) for part in parts)))


def entries(path, name=None):
    """A file's patterns, as (name, description): each entry's own `pattern`, or the one under its `art_plan`. Entries with none are
    passed over, since an art request file holds other requests too."""
    try:
        with open(path, encoding="utf-8") as handle:
            listed = json.load(handle)
    except OSError as problem:
        raise PatternError(f"{path} cannot be read: {problem.strerror}") from None
    except ValueError as problem:
        raise PatternError(f"{path} is not JSON: {problem}") from None
    if isinstance(listed, dict):
        listed = listed.get("entries")
    if not isinstance(listed, list):
        raise PatternError(f"{path} must hold a list of entries, or an object with one under entries")
    found = []
    for entry in listed:
        if not isinstance(entry, dict):
            continue
        plan = entry.get("art_plan")
        pattern = entry.get("pattern", plan.get("pattern") if isinstance(plan, dict) else None)
        if pattern is None:
            continue
        called = entry.get("name")
        if not isinstance(called, str) or not called or any(c in called for c in '/\\:*?"<>|') or called.startswith("."):
            raise PatternError(f"a pattern's name must be usable as a file's: {called!r}")
        if name is None or called == name:
            found.append((called, pattern))
    if not found:
        raise PatternError(f"no pattern is named {name} in {path}" if name else f"{path} holds no pattern")
    return found


def _drawn(args):
    """Each pattern of the file with its tile, or why it has none."""
    rows, tiles = [], {}
    pictures = args.pictures or Path(args.file).parent
    for name, pattern in entries(args.file, args.name):
        row = {"name": name, "kind": pattern.get("kind") if isinstance(pattern, dict) else None, "refusal": None}
        try:
            tiles[name] = draw(pattern, pictures)
            row.update(tile=list(tiles[name].size), seams=seam(tiles[name]))
        except PatternError as refused:
            row["refusal"] = str(refused)
        rows.append(row)
    return rows, tiles


def _step(seams):
    return "; ".join(f"{way} {found['edge']:g} (inside, {found['inside']:g})" for way, found in seams.items())


def _patterns_report(rows, written):
    good = [r for r in rows if not r["refusal"]]
    shown = Report(f"Patterns: {len(good)} of {len(rows)} can be drawn")
    if good:
        shown.section("Drawn" if written else "Can be drawn",
                      Table(["Pattern", "Kind", "Tile", "Step at the edges, of 255"],
                            [[r["name"], r["kind"], f"{r['tile'][0]} by {r['tile'][1]}", _step(r["seams"])] for r in good]))
    if len(good) < len(rows):
        shown.section("Cannot be drawn", Bullets([f"**{r['name']}**: {r['refusal']}." for r in rows if r["refusal"]]))
    if written:
        shown.section("Written", Bullets(written))
    shown.section("Limits", Bullets(["It says a tile repeats without a seam, never that it looks right: that is judged by eye, in the game."]))
    return shown


def _seams_report(rows):
    shown = Report(f"Seams: {sum(r['meets'] for r in rows)} of {len(rows)} meet themselves at the edges")
    shown.section("Pictures", Table(["Picture", "Meets itself", "Step at the edges, of 255"],
                                    [[r["picture"], "yes" if r["meets"] else "**no**", _step(r["seams"])] for r in rows]))
    shown.section("Limits", Bullets([
        "It compares the step across the edge with the largest step inside. A line drawn round a tile is a step inside too, so a grid "
        "made that way passes: lay the picture and look.",
        "A picture holding many tiles hides a seam between them: give one tile's size with --tile."]))
    return shown


def _seams(args):
    image = _pillow()[0]
    size = None
    if args.tile:
        try:
            size = tuple(int(v) for v in args.tile.lower().split("x"))
        except ValueError:
            size = ()
        if len(size) != 2 or min(size) < 3:
            raise PatternError(f"--tile is {args.tile!r}, and must be a width and a height, as 64x64")
    rows = []
    for name in args.pictures:
        try:
            with image.open(name) as opened:
                picture = opened.convert("RGB")
        except OSError:
            raise PatternError(f"{name} is not a picture that can be read") from None
        if size:
            if size[0] > picture.width or size[1] > picture.height:
                raise PatternError(f"{name} is {picture.width} by {picture.height}, smaller than the tile")
            picture = picture.crop((0, 0, *size))
        seams = seam(picture)
        rows.append({"picture": str(name), "seams": seams, "meets": all(found["meets"] for found in seams.values())})
    return rows


def _parser():
    p = argparse.ArgumentParser(prog="patterns", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    c = sub.add_parser("check", help="each description in a file: whether it can be drawn, and why not")
    d = sub.add_parser("draw", help="draws each description as NAME.png, and NAME-laid.png with copies side by side to look at")
    for s in (c, d):
        s.add_argument("--file", required=True, help="the JSON file whose entries hold the patterns")
        s.add_argument("--name", help="only the pattern of this name")
        s.add_argument("--pictures", metavar="DIR", help="the folder the pictures named under from are in; the file's own by default")
    d.add_argument("--out", required=True, help="the folder to write the pictures in, made if it is missing")
    m = sub.add_parser("seams", help="whether a picture meets itself at its edges, whoever made it")
    m.add_argument("pictures", nargs="+", metavar="PICTURE", help="the pictures to look at")
    m.add_argument("--tile", metavar="WxH", help="look only at the first tile of this size, in a picture that holds many")
    for s in (c, d, m):
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    written = []
    try:
        if args.report == "seams":
            rows = _seams(args)
            shown, data = _seams_report(rows), {"ok": True, "pictures": rows}
            found = not all(r["meets"] for r in rows)
        else:
            rows, tiles = _drawn(args)
            if args.report == "draw":
                folder = Path(args.out)
                folder.mkdir(parents=True, exist_ok=True)
                for name, tile in tiles.items():
                    tile.save(folder / f"{name}.png", optimize=True)
                    laid(tile).save(folder / f"{name}-laid.png")     # only to look at, so not worth packing small
                    written += [str(folder / f"{name}.png"), str(folder / f"{name}-laid.png")]
            shown, data = _patterns_report(rows, written), {"ok": True, "patterns": rows, "written": written}
            found = any(r["refusal"] for r in rows)
    except (PatternError, OSError) as refused:
        out.write((envelope_text("patterns", Report("Refused"), redact, {"ok": False, "refusal": str(refused)})
                   if args.json else redact(f"Refused: {refused}")) + "\n")
        return EXIT_REFUSED
    out.write((envelope_text("patterns", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_FOUND if found else EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"check": {"question": "Can each pattern of a file be drawn so that it repeats exactly?"},
                        "draw": {"effect": WRITES, "note": "writes only into the folder named with --out"},
                        "seams": {"question": "Does this picture meet itself at its edges when it is laid side by side?"}}}
