"""picture-budget: the graphics memory a plan's pictures would hold, reckoned before any of them is drawn (1.361.0).

    picture-budget --file PLAN.json --game NAME         by a game's own rule
    picture-budget --file PLAN.json --rule RULE.json    by a rule of your own, for a game the kit has none for

The plan is a JSON list of pieces, each one picture file: its pixels wide and high, and where they differ from the usual, whether it
has alpha, how many facings and copies of the file ship, and how many cells it is drawn over. The answer is what each holds packed
and unpacked, the total, the canvas each should have, the pixels a cell, and one line to paste into the design's record.

**How a game packs a picture is data**, never this module: `games/<game>/picture-budget.json`, or the file named with --rule. The sums
are those `rimworld-textures` reads real files with (`dds.py`). Reads only.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

from . import __version__
from .dds import BLOCK_PIXELS, DdsLayout, full_chain, levels_in_step, plain_bytes
from .manifest import READS
from .report import Bullets, Code, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_REFUSED = 0, 2
RULE_FILE = "picture-budget.json"
MIB = 1024 * 1024
SIDES = {"height": ("height",), "width": ("width",), "both": ("width", "height")}
PIECE_FIELDS = ("name", "width", "height", "alpha", "facings", "copies", "cells")


class BudgetError(ValueError):
    """A plan or a rule that cannot be reckoned with, in words."""


def _json(path, what):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as problem:
        raise BudgetError(f"{what} {path} could not be read ({problem.strerror})") from None
    except ValueError as problem:
        raise BudgetError(f"{what} {path} is not JSON: {problem}") from None


def _whole(value, what, least=1):
    if not isinstance(value, int) or isinstance(value, bool) or value < least:
        raise BudgetError(f"{what} must be a whole number of {least} or more, not {value!r}")
    return value


# ---------------------------------------------------------------- the rule

def checked_rule(raw, where):
    """A rule as read from JSON, once every figure the sums need is there; refused in words otherwise."""
    def part(holder, field, within=""):
        found = holder.get(field)
        if not isinstance(found, dict):
            raise BudgetError(f"{where} needs an object under {within}{field}")
        return found

    if not isinstance(raw, dict):
        raise BudgetError(f"{where} must be one object")
    packed = part(raw, "packed")
    for kind in ("alpha", "opaque"):
        _whole(part(packed, kind, "packed.").get("blockBytes"), f"{where}: packed.{kind}.blockBytes")
    _whole(raw.get("plainPixelBytes"), f"{where}: plainPixelBytes")
    _whole(raw.get("canvasStep"), f"{where}: canvasStep")
    if raw.get("staysPacked") is not None:
        stays = part(raw, "staysPacked")
        if stays.get("side") not in SIDES:
            raise BudgetError(f"{where}: staysPacked.side must be one of {', '.join(SIDES)}, not {stays.get('side')!r}")
        for field in ("multipleOf", "fromPixels", "leastLevels"):
            _whole(stays.get(field), f"{where}: staysPacked.{field}")
    return raw


def _plain(text):
    return "".join(ch for ch in str(text or "").lower() if ch.isalnum())


def rule_for(game, folder=None):
    """A game's own rule, by its folder's name or one of the ids its file gives."""
    folder = Path(folder) if folder else Path(__file__).parent / "games"
    known = []
    for path in sorted(folder.glob(f"*/{RULE_FILE}")):
        raw = _json(path, "the rule")
        known.append(path.parent.name)
        if _plain(game) in {_plain(i) for i in raw.get("ids", [])} | {_plain(path.parent.name)}:
            return checked_rule(raw, f"{path.parent.name}'s {RULE_FILE}")
    raise BudgetError(f"no rule says how {game} holds a picture; there is one for {', '.join(known) or 'no game'}. "
                      "Name a file of your own with --rule")


# ---------------------------------------------------------------- the plan

def pieces(raw, where="the plan"):
    """A plan's pieces, each with every field filled in. A field nobody reads is refused, since a misspelt one would be lost."""
    if isinstance(raw, dict):
        raw = raw.get("pieces")
    if not isinstance(raw, list) or not raw:
        raise BudgetError(f"{where} must hold a list of pieces, or an object with one under pieces")
    found = []
    for at, piece in enumerate(raw, 1):
        if not isinstance(piece, dict):
            raise BudgetError(f"piece {at} of {where} is no object")
        name = piece.get("name", f"piece {at}")
        if not isinstance(name, str) or not name.strip():
            raise BudgetError(f"piece {at} of {where} needs its name as text, not {name!r}")
        unknown = sorted(set(piece) - set(PIECE_FIELDS))
        if unknown:
            raise BudgetError(f"{name}: nothing reads {', '.join(unknown)}; a piece has {', '.join(PIECE_FIELDS)}")
        alpha = piece.get("alpha", True)
        if not isinstance(alpha, bool):
            raise BudgetError(f"{name}: alpha must be true or false, not {alpha!r}")
        cells = piece.get("cells")
        if cells is not None and not (isinstance(cells, list) and len(cells) == 2 and all(
                isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) and c > 0 for c in cells)):
            raise BudgetError(f"{name}: cells must be two numbers above 0, across and up, not {cells!r}")
        found.append({"name": name, "width": _whole(piece.get("width"), f"{name}: width"),
                      "height": _whole(piece.get("height"), f"{name}: height"), "alpha": alpha,
                      "facings": _whole(piece.get("facings", 1), f"{name}: facings"),
                      "copies": _whole(piece.get("copies", 1), f"{name}: copies"), "cells": cells})
    return found


# ---------------------------------------------------------------- the sums

def _up(value, step):
    return -(-value // step) * step


def reckon(width, height, alpha, rule):
    """What one picture file of this size holds: bytes packed and unpacked with its zoom levels, how many levels stay, and whether
    the game keeps it packed at all. A packed picture's sides go up to whole blocks first, as every encoder makes them."""
    kind = rule["packed"]["alpha" if alpha else "opaque"]
    sides = {"width": _up(width, BLOCK_PIXELS), "height": _up(height, BLOCK_PIXELS)}
    levels = kept = full_chain(**sides)
    stays = rule.get("staysPacked")
    packs = True
    if stays:
        kept = min(levels_in_step(sides[side], levels, stays["multipleOf"], stays["fromPixels"]) for side in SIDES[stays["side"]])
        packs = kept == levels or kept >= stays["leastLevels"]
    layout = DdsLayout(sides["width"], sides["height"], levels, kind["blockBytes"])
    packed = layout.data_bytes(kept if packs else levels)
    plain = plain_bytes(width, height, full_chain(width, height), rule["plainPixelBytes"])
    return {"format": kind.get("format", ""), "packed": packed, "unpacked": plain, "levels": levels, "levelsKept": kept,
            "staysPacked": packs, "held": packed if packs else plain}


def _a_cell(width, height, cells):
    return [round(width / cells[0], 1), round(height / cells[1], 1)] if cells else None


def _times(one, files):
    return {field: one[field] * files for field in ("packed", "unpacked", "held")}


def budget(plan, rule):
    """Every piece of a plan (`pieces`) reckoned by a rule (`checked_rule`), as planned and on the canvas it should have, and the
    totals of both. All sizes are bytes, for all of a piece's files together."""
    step, rows = rule["canvasStep"], []
    for piece in plan:
        files = piece["facings"] * piece["copies"]
        one = reckon(piece["width"], piece["height"], piece["alpha"], rule)
        canvas = [_up(piece["width"], step), _up(piece["height"], step)]
        there = reckon(*canvas, piece["alpha"], rule)
        rows.append({**piece, "files": files, **one, **_times(one, files),
                     "pixelsACell": _a_cell(piece["width"], piece["height"], piece["cells"]),
                     "canvas": {"width": canvas[0], "height": canvas[1], **there, **_times(there, files),
                                "pixelsACell": _a_cell(*canvas, piece["cells"]),
                                "asPlanned": canvas == [piece["width"], piece["height"]]}})
    fields = ("packed", "unpacked", "held")
    return {"pieces": rows, "files": sum(r["files"] for r in rows), **{f: sum(r[f] for r in rows) for f in fields},
            "canvas": {f: sum(r["canvas"][f] for r in rows) for f in fields}}


# ---------------------------------------------------------------- the report

def mib(size):
    """Bytes as MiB (1,048,576 bytes), with a second decimal place where one would show next to nothing."""
    value = size / MIB
    return f"{value:,.1f} MiB" if value >= 10 else f"{value:,.2f} MiB"


def _count(number, word):
    return f"{number:,} {word}" + ("" if number == 1 else "s")


def _pixels(width, height):
    return f"{width:,} x {height:,}"


def _cell_text(found):
    if found is None:
        return ""
    across, up = (f"{v:,.1f}".removesuffix(".0") for v in found)
    return across if across == up else f"{across} x {up}"


def record_line(found, rule, game):
    """The one line a design's record states its budget with, so nobody works it out by hand."""
    line = (f"Picture budget (picture-budget, kit {__version__}, {game}'s rule): {_count(len(found['pieces']), 'piece')}, "
            f"{_count(found['files'], 'file')}; {mib(found['packed'])} packed, {mib(found['unpacked'])} unpacked")
    if found["held"] != found["packed"]:
        line += f"; {mib(found['held'])} held, as some would not stay packed"
    return line + ". Arithmetic, not read from a graphics card."


def _report(found, rule, game):
    rows = found["pieces"]
    shown = Report(f"Picture budget: {mib(found['packed'])} packed, {mib(found['unpacked'])} unpacked")
    shown.facts += [Fact("Rule", game), Fact("Pieces", f"{len(rows):,}"), Fact("Files", f"{found['files']:,}")]
    shown.section("As planned", Table(
        ["Piece", "Pixels", "Format", "Files", "Packed", "Unpacked", "Zoom levels", "Pixels a cell"],
        [[r["name"], _pixels(r["width"], r["height"]), r["format"], r["files"], mib(r["packed"]), mib(r["unpacked"]),
          f"{r['levelsKept']} of {r['levels']}", _cell_text(r["pixelsACell"])] for r in rows]))
    loose = [r for r in rows if not r["staysPacked"]]
    if loose:
        stays = rule["staysPacked"]
        shown.section("Would not stay packed", Bullets(
            [f"**{r['name']}**: only {_count(r['levelsKept'], 'zoom level')} of {r['levels']} would stay, and {stays['leastLevels']} are "
             f"needed, so the game holds it unpacked: {mib(r['held'])}." for r in loose]
            + [f"With {'it' if len(loose) == 1 else 'them'} unpacked, the plan holds **{mib(found['held'])}**."]))
    moved = [r for r in rows if not r["canvas"]["asPlanned"]]
    step = rule["canvasStep"]
    if moved:
        shown.section(f"The canvas each should have, in steps of {step} pixels", Table(
            ["Piece", "Canvas", "Packed", "Unpacked", "Zoom levels", "Pixels a cell"],
            [[r["name"], _pixels(r["canvas"]["width"], r["canvas"]["height"]), mib(r["canvas"]["packed"]), mib(r["canvas"]["unpacked"]),
              f"{r['canvas']['levelsKept']} of {r['canvas']['levels']}", _cell_text(r["canvas"]["pixelsACell"])] for r in moved]),
            Bullets([f"With every piece on its canvas: **{mib(found['canvas']['packed'])} packed**, "
                     f"{mib(found['canvas']['unpacked'])} unpacked."]))
    else:
        shown.section("The canvas each should have", Bullets([f"Every piece is already in steps of {step} pixels."]))
    shown.section("For the design's record", Code([record_line(found, rule, game)]))
    shown.section("Limits", Bullets([
        "It is arithmetic on the rule's figures: nothing here was read from a graphics card.",
        "Each picture file counts once, however many things in the game are drawn with it.",
        "Pixels a cell on a canvas are for the drawing filling it. With a clear border instead, they stay as planned and the picture is "
        "drawn over more cells."]))
    return shown


def _parser():
    p = argparse.ArgumentParser(prog="picture-budget", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--file", required=True, help="the plan: a JSON list of pieces, or an object with one under pieces")
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--game", metavar="NAME", help="the game whose own rule says how a picture is held, as rimworld")
    how.add_argument("--rule", help="a rule file of your own, for a game the kit has none for")
    p.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    p.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_REFUSED if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        rule = rule_for(args.game) if args.game else checked_rule(_json(args.rule, "the rule"), Path(args.rule).name)
        found = budget(pieces(_json(args.file, "the plan")), rule)
    except BudgetError as refused:
        out.write((envelope_text("picture-budget", Report("Refused"), redact, {"ok": False, "refusal": str(refused)})
                   if args.json else redact(f"Refused: {refused}")) + "\n")
        return EXIT_REFUSED
    game = str(rule.get("name") or args.game or Path(args.rule).stem)
    shown = _report(found, rule, game)
    data = {"ok": True, "rule": game, "recordLine": record_line(found, rule, game), **found}
    out.write((envelope_text("picture-budget", shown, redact, data) if args.json else render_markdown(shown, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "question": "How much graphics memory would a plan's pictures hold, before any is drawn?"}


if __name__ == "__main__":
    sys.exit(main())
