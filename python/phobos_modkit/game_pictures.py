"""game-runs' pictures run (1.362.0): the largest picture a game takes, and what each size holds in the graphics card's own memory.

A kind of run lists them under `pictures`:

    {"sizes": [4096, 8192, 16384], "forms": ["png", "packed", "raw"], "cells": 16, "settle": 8, "hold": 10}

Every size is drawn once by the tools (a numbered grid with a clear edge) and kept in each form the game's adapter knows: `png` as a
mod ships a picture, `packed` encoded beforehand as the owner's textures are, `raw` a PNG the engine is told to leave unpacked. Each
stands in a folder of its own, laid out as a mod's, in the kit's cache: outside every mod, never in a repository, gone after the run.

The game is asked for each in the run's `request.txt` (`picture KEY folder=... path=... cells=N`, `measure settle=S hold=S`, apart by
tabs) and answers in `pictures.jsonl`, one JSON object a line, by `event`: `engine` (what runs, and the largest side the card and the
game state), `trying` a key before anything else is done with it, `held` (width, height, format, zoomLevels), `refused` with why,
`reading` (a stretch from one UTC time to another in which one key, or none, was held) and `done`. Meanwhile `graphics_memory` reads
the game's graphics memory from outside, and `collect` puts the two together by the clock: a picture's cost is what the counter
showed while it was held, less what it showed just before and just after.

It measures; it checks nothing of ours. So a picture the game refuses is an answer, never a finding.
"""
from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import shutil

from .dds import DdsLayout, plain_bytes
from .report import Bullets, Table

FILE, MEMORY_FILE, FOLDERS = "pictures.jsonl", "graphics-memory.tsv", "test-pictures"
SIZES, CELLS, SETTLE, HOLD = (4096, 8192, 16384), 16, 8, 10
LEAST_SIDE, MOST_SIDE, SQUARES = 64, 65536, 16
HELD, REFUSED, STOPPED, NOT_REACHED = "held", "refused", "the game stopped", "not reached"
# Bytes of a block of four by four pixels, or of one plain pixel, by the format's name as engines give it, in lower case.
BLOCK_BYTES = {"bc1": 8, "dxt1": 8, "bc4": 8, "bc2": 16, "dxt3": 16, "bc3": 16, "dxt5": 16, "bc5": 16, "bc6h": 16, "bc7": 16}
PIXEL_BYTES = {"alpha8": 1, "r8": 1, "rgb24": 3, "rgba32": 4, "argb32": 4, "bgra32": 4, "rgbahalf": 8, "rgbafloat": 16}


class PicturesError(ValueError):
    """A list of test pictures that cannot be run, or tools that are missing, in words."""


def _whole(value, least, most, words):
    if not isinstance(value, int) or isinstance(value, bool) or not least <= value <= most:
        raise PicturesError(f"{words} is a whole number from {least} to {most}, not {value!r}")
    return value


def pictures_of(run_kind, adapter=None):
    """A kind's test pictures, checked: {settle, hold, pictures: [{key, size, form, cells}]}, small to large; None when it lists none."""
    asked = run_kind.get("pictures")
    if asked is None:
        return None
    name = run_kind.get("name")
    if not isinstance(asked, dict):
        raise PicturesError(f"{name}'s pictures is an object with sizes and forms")
    if adapter is not None and not hasattr(adapter, "picture_forms"):
        raise PicturesError(f"the tools cannot make test pictures for {adapter.name} yet: its adapter has no picture_forms")
    known = list(adapter.picture_forms()) if adapter is not None else None
    sizes, forms = asked.get("sizes", list(SIZES)), asked.get("forms", known or ["png"])
    if not isinstance(sizes, list) or not isinstance(forms, list) or not sizes or not forms:
        raise PicturesError(f"{name}'s pictures needs a list of sizes and a list of forms")
    if len(set(map(str, sizes))) != len(sizes) or len(set(map(str, forms))) != len(forms):
        raise PicturesError(f"{name}'s pictures names a size or a form twice")
    for form in forms:
        if not isinstance(form, str) or not re.fullmatch(r"[a-z]+", form) or (known is not None and form not in known):
            raise PicturesError(f"{name}'s pictures: {form!r} is no form of picture" + (f"; there are {', '.join(known)}" if known else ""))
    cells = _whole(asked.get("cells", CELLS), 1, 40, f"{name}'s cells")
    return {"settle": _whole(asked.get("settle", SETTLE), 1, 120, f"{name}'s settle"),
            "hold": _whole(asked.get("hold", HOLD), 1, 120, f"{name}'s hold"),
            "pictures": [{"key": f"{form}-{size}", "size": size, "form": form, "cells": cells}
                         for size in sorted(_whole(s, LEAST_SIDE, MOST_SIDE, f"each size of {name}") for s in sizes) for form in forms]}


def draw(path, side):
    """One test picture: a grid of numbered squares with a clear edge, so a tile left out, turned over or shrunk shows at a glance."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise PicturesError("drawing the test pictures needs Pillow: python -m pip install Pillow") from None
    square = side // SQUARES
    picture = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    pen, font = ImageDraw.Draw(picture), ImageFont.load_default(max(8, square // 4))
    for row in range(SQUARES):
        for column in range(SQUARES):
            left, top, edge = column * square, row * square, max(1, square // 16)
            tone = (40 + column * 13, 60 + row * 11, 150 if (row + column) % 2 else 90, 255)
            pen.rectangle((left + edge, top + edge, left + square - edge - 1, top + square - edge - 1), fill=tone)
            pen.text((left + square // 2, top + square // 2), f"{row + 1}.{column + 1}", fill=(255, 255, 255, 255), font=font, anchor="mm")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    picture.save(path, compress_level=1)


def request_lines(asked, folders):
    return [f"measure\tsettle={asked['settle']}\thold={asked['hold']}",
            *(f"picture\t{p['key']}\tfolder={folders[p['key']][0]}\tpath={folders[p['key']][1]}\tcells={p['cells']}" for p in asked["pictures"])]


def clear(place, written):
    """Takes away the last run's test pictures, its answers and its readings."""
    shutil.rmtree(Path(place) / FOLDERS, ignore_errors=True)
    for old in [Path(written) / FILE, Path(written) / MEMORY_FILE, *Path(written).glob("*.png")]:
        old.unlink(missing_ok=True)


def prepare(asked, adapter, place, written):
    """Draws the test pictures, each in its own mod-shaped folder; returns the request's lines."""
    clear(place, written)
    masters, folders = {}, {}
    try:
        for picture in asked["pictures"]:
            key, side = picture["key"], picture["size"]
            if side not in masters:
                masters[side] = Path(place) / FOLDERS / f"{side}.png"
                draw(masters[side], side)
            folder = Path(place) / FOLDERS / key
            if any(c in str(folder) for c in "\t\r\n"):
                raise PicturesError(f"the folder {folder} holds a tab or a line break")
            path, refused = adapter.place_test_picture(folder, key, picture["form"], masters[side])
            if refused:
                raise PicturesError(f"the test picture {key} could not be made: {refused}")
            folders[key] = (folder, path)
    except BaseException:
        clear(place, written)
        raise
    for master in masters.values():
        master.unlink()
    return request_lines(asked, folders)


def _seconds(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def reckoned(width, height, form, levels):
    """The bytes a picture of this size, format and number of zoom levels should come to, or None for a format not known here."""
    name = str(form or "").lower()
    if name in BLOCK_BYTES:
        return DdsLayout(width, height, levels, BLOCK_BYTES[name]).data_bytes()
    return plain_bytes(width, height, levels, PIXEL_BYTES[name]) if name in PIXEL_BYTES else None


def _events(written):
    try:
        lines = (Path(written) / FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        try:
            one = json.loads(line)
        except ValueError:       # the last line, when the game stopped as it wrote it
            continue
        if isinstance(one, dict):
            found.append(one)
    return found


def _costs(readings, key):
    """What one key's reading showed against the readings with nothing held just before and just after it."""
    at = next((i for i, r in enumerate(readings) if r["key"] == key), None)
    if at is None:
        return {}
    here, found = readings[at], {}
    before = next((r for r in reversed(readings[:at]) if not r["key"]), None)
    after = next((r for r in readings[at + 1:] if not r["key"]), None)
    for name, beside in (("rose", before), ("fell", after)):
        if beside and here["seen"] and beside["seen"]:
            found[name] = here["seen"]["dedicated"] - beside["seen"]["dedicated"]
            found[name + "Shared"] = here["seen"]["shared"] - beside["seen"]["shared"]
    if before and isinstance(here["engine"], int) and isinstance(before["engine"], int):
        found["engineSays"] = here["engine"] - before["engine"]
    return found


def collect(place, written, asked, watch, closed=True):
    """The run's answers with the counter's: {engine, pictures: [...], memory: {...}, finished}. Takes the test pictures away again."""
    events, readings = _events(written), []
    for one in events:
        if one.get("event") == "reading":
            start, end = _seconds(one.get("from")), _seconds(one.get("to"))
            seen = watch.between(start, end) if start is not None and end is not None else None
            readings.append({"key": one.get("key") or "", "seen": seen, "engine": one.get("engineTextureBytes")})
    trying, held, refused = ({one.get("key"): one for one in events if one.get("event") == e} for e in ("trying", "held", "refused"))
    rows = []
    for picture in asked["pictures"]:
        key = picture["key"]
        row = {**picture, "state": NOT_REACHED, "why": ""}
        if key in held:
            row |= {"state": HELD} | {f: held[key].get(f) for f in ("width", "height", "format", "zoomLevels", "inSystemMemory",
                                                                   "loadSeconds", "readySeconds")}
            row["reckoned"] = reckoned(row["width"], row["height"], row["format"], row["zoomLevels"])
        elif key in refused:
            row |= {"state": REFUSED, "why": str(refused[key].get("why") or "")}
        elif key in trying:
            row |= {"state": STOPPED, "why": "the game closed before it answered" if closed else "no answer before the run's time ran out"}
        rows.append(row | _costs(readings, key))
    if watch.samples:
        (Path(written) / MEMORY_FILE).write_text(watch.lines(), encoding="utf-8", newline="\n")
    shutil.rmtree(Path(place) / FOLDERS, ignore_errors=True)
    engine = next((one for one in events if one.get("event") == "engine"), {})
    return {"engine": {k: v for k, v in engine.items() if k != "event"}, "pictures": rows,
            "finished": any(one.get("event") == "done" for one in events),
            "memory": {"readings": watch.readings, "costSeconds": round(watch.cost, 3), "whyNot": watch.why_not}}


# -------------------------------------------------- the report

def _mib(value):
    return "" if value is None else f"{value / 2**20:,.1f}"


def _whole_side(row):
    return row["state"] == HELD and (row["width"], row["height"]) == (row["size"], row["size"])


def _state(row):
    if row["state"] != HELD:
        return row["state"]
    return "held whole" if _whole_side(row) else f"held at {row['width']:,} x {row['height']:,}"


def summary(told):
    """One line for a run's own report."""
    whole, why_not = [r["size"] for r in told["pictures"] if _whole_side(r)], told["memory"]["whyNot"]
    return (f"Pictures: {len(whole)} of {len(told['pictures'])} held whole" + (f", the largest {max(whole):,} pixels a side" if whole else "")
            + (f"; graphics memory not read: {why_not}" if why_not else "") + " (game-runs pictures shows them).")


def sections(told, finished):
    """The report's parts, [(heading, part)], from a result's `pictures`."""
    engine, memory = told["engine"], told["memory"]
    first = [f"Finished {finished}" + ("." if told["finished"] else "; **it never came to the end of its list**.")]
    if engine:
        first += [f"Engine: {engine.get('engine')} {engine.get('engineVersion') or ''}".rstrip()
                  + f". Card: {engine.get('card')}, {engine.get('cardMegabytes') or 0:,} MB.",
                  f"Largest side: the card states {engine.get('cardMostPixels') or 0:,} pixels, the game {engine.get('gameMostPixels') or 0:,}."]
    rows = [[r["key"], _state(r), r.get("format") or "", str(r.get("zoomLevels") or ""), _mib(r.get("reckoned")), _mib(r.get("rose")),
             _mib(r.get("fell")), _mib(r.get("roseShared")), _mib(r.get("engineSays")),
             "" if r.get("loadSeconds") is None else f"{r['loadSeconds']:.1f} + {r.get('readySeconds') or 0:.1f}", r["why"]]
            for r in told["pictures"]]
    cost = (f"not read: {memory['whyNot']}." if memory["whyNot"] else
            f"{memory['readings']:,} readings took {memory['costSeconds']:.2f} s, outside the game. Nothing of it runs in the game.")
    return [("The run", Bullets(first)),
            ("Each picture, sizes in MiB", Table(["Picture", "What happened", "Format", "Zoom levels", "Reckoned", "Rose by", "Fell by",
                                                  "Shared rose by", "Engine says", "Seconds to load + to show", "Why"], rows)),
            ("What this means", Bullets([
                "Rose by and Fell by are the card's own memory by Windows' counter: while held, less just before, and less just after. "
                "The counter counts the whole game, so where the two differ something else was kept or let go in between.",
                "Reckoned is arithmetic from the size, format and zoom levels; Engine says is the engine's own account.",
                "Seconds to load may be shorter in a later run, where the engine keeps what it packed.",
                "The measuring's own cost: " + cost]))]
