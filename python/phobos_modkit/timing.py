"""timing: the timing blocks a game's own dev-mode timing wrote to its log, as a cost line for each section.

    timing read --log PATH            the newest timing block in the log: each section's cost a tick and a call
    timing read --game-log rimworld       the same, from the game's own log where the kit knows it
    timing read ... --all             every block in the log, newest first
    timing read ... --budget 0.05     marks the sections, and the sum, over 0.05 ms a tick

A timing block is plain text a mod writes when the player asks (D'thorga Framework's "Machines: timing report" is one):

    Timing over 15000 ticks (dev mode on while the work ran):
    machine look / chipper: 12.345 ms over 60 calls, average 205.7 us, worst 400.0 us
    Counted: machine look / chipper = 2; machine look / computer = 5

The first line may leave out "over N ticks"; without it no figure a tick can be given. "Counted" says how many things each section
ran for, so a line also reads as the cost of one. Each section is timed inclusive of what runs inside it, so a section inside another
is counted in both, and the sum says so. It only reads.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import sys

from .manifest import READS
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2

HEADER = re.compile(r"Timing(?: over (?P<ticks>\d+) ticks)? \(dev mode on while the work ran\):\s*$")
LINE = re.compile(r"^(?P<label>.+?): (?P<total>\d+(?:\.\d+)?) ms over (?P<calls>\d+) calls, average (?P<average>\d+(?:\.\d+)?) us, "
                  r"worst (?P<worst>\d+(?:\.\d+)?) us\s*$")
COUNTED = re.compile(r"^Counted: (?P<pairs>.*)$")
PAIR = re.compile(r"^(?P<label>.+?) = (?P<count>\d+)$")
# A stack frame as Unity's logs print one after a message ("Verse.Log:Message (string)"): a name with no space before its colon.
STACK_FRAME = re.compile(r"^\S+:\S+ ?\(")


@dataclass
class Section:
    label: str
    total_ms: float
    calls: int
    average_us: float
    worst_us: float
    count: int | None = None


@dataclass
class Block:
    line: int                      # where its first line is in the log, counted from 1
    ticks: int | None
    sections: list = field(default_factory=list)
    others: list = field(default_factory=list)   # lines inside the block that are not sections, kept as they are

    def per_tick(self, section):
        return section.total_ms / self.ticks if self.ticks else None


def _header_at(text):
    """The header's match in a line that may carry a game's or a mod's prefix before it ("[D'thorga Framework] Timing ...")."""
    index = text.find("Timing")
    while index >= 0:
        found = HEADER.match(text[index:])
        if found:
            return found
        index = text.find("Timing", index + 1)
    return None


def parse(text):
    """Every timing block in the text, in the order written."""
    blocks, current = [], None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        header = _header_at(line)
        if header:
            current = Block(number, int(header["ticks"]) if header["ticks"] else None)
            blocks.append(current)
            continue
        if current is None:
            continue
        found = LINE.match(line)
        if found:
            current.sections.append(Section(found["label"].strip(), float(found["total"]), int(found["calls"]),
                                            float(found["average"]), float(found["worst"])))
            continue
        counted = COUNTED.match(line)
        if counted:
            counts = {}
            for part in counted["pairs"].split(";"):
                pair = PAIR.match(part.strip())
                if pair:
                    counts[pair["label"].strip()] = int(pair["count"])
            for section in current.sections:
                if section.label in counts:
                    section.count = counts[section.label]
            continue
        if line and current.sections and not STACK_FRAME.match(line):
            # A plain line after the sections (a mod's own summary, "Vehicles with systems: 3 full"): kept as it is. The block ends at
            # a blank line, or at the stack a game's log may print after each message.
            current.others.append(line)
            continue
        current = None
    return blocks


def game_log(game, environ=None):
    """The game's own log, or None when the kit does not know where the game keeps it."""
    from . import games
    found = games.log_file(game, environ)
    return Path(found) if found else None


def _ms(value, places=4):
    return "–" if value is None else f"{value:.{places}f}"


def block_table(block, budget=None):
    rows = []
    for s in sorted(block.sections, key=lambda one: (-one.total_ms, one.label)):
        tick = block.per_tick(s)
        one = tick / s.count if tick is not None and s.count else None
        over = budget is not None and tick is not None and tick > budget
        rows.append([s.label + (" **over**" if over else ""), f"{s.calls:,}", _ms(s.total_ms, 3), _ms(tick), f"{s.average_us:.1f}",
                     f"{s.worst_us:.1f}", "–" if s.count is None else f"{s.count:,}", _ms(one, 5)])
    return Table(["Section", "Calls", "Total ms", "ms a tick", "µs a call", "Worst µs", "Counted", "ms a tick for one"], rows)


def block_data(block, budget=None):
    return {"line": block.line, "ticks": block.ticks, "others": block.others,
            "sections": [{"label": s.label, "totalMs": s.total_ms, "calls": s.calls, "averageUs": s.average_us, "worstUs": s.worst_us,
                          "count": s.count, "msPerTick": block.per_tick(s),
                          "over": bool(budget is not None and block.per_tick(s) is not None and block.per_tick(s) > budget)}
                         for s in block.sections]}


def read_report(log, blocks, every=False, budget=None):
    if not blocks:
        report = Report("Timing: no timing block in the log")
        report.lines.append(f"Read {log}. A block starts with a line \"Timing over N ticks (dev mode on while the work ran):\", "
                            "written when the player asks a mod for its timing report with dev mode on.")
        return report, {"log": str(log), "blocks": []}
    shown = list(reversed(blocks)) if every else [blocks[-1]]
    newest = shown[0]
    report = Report(f"Timing: {len(newest.sections):,} section{'' if len(newest.sections) == 1 else 's'}"
                    + (f" over {newest.ticks:,} ticks" if newest.ticks else ", ticks not given"))
    report.lines.append(f"From {log}, {len(blocks):,} block{'' if len(blocks) == 1 else 's'} in it; "
                        + ("every one shown, newest first." if every else "the newest shown (--all for every one)."))
    for block in shown:
        heading = f"The block at line {block.line:,}" + (f", {block.ticks:,} ticks" if block.ticks else "")
        notes = []
        if block.ticks:
            total = sum(block.per_tick(s) for s in block.sections)
            notes.append(f"All sections together: {total:.4f} ms a tick, counting a section inside another twice"
                         + (f"; the budget is {budget} ms a tick" + (", **over it**" if budget is not None and total > budget else "")
                            if budget is not None else "; no budget given (--budget)"))
        else:
            notes.append("The block gives no ticks, so no figure a tick: reset the timing and report it again with a mod that says them.")
        notes += [f"Also in the block: {line}" for line in block.others]
        report.section(heading, block_table(block, budget), Bullets(notes))
    report.section("Read with care", Bullets([
        "Each section is real time inclusive of everything inside it, waits included: a section inside another counts in both.",
        "The figures are the game's own timing with dev mode on, on this computer, for the things on the map while it ran.",
        "\"ms a tick for one\" divides by the count the block gave; a section with no count has none."]))
    return report, {"log": str(log), "blocks": [block_data(b, budget) for b in shown]}


def _parser():
    p = argparse.ArgumentParser(prog="timing", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("read", help="the newest timing block in a log, a cost line for each section")
    where = s.add_mutually_exclusive_group(required=True)
    where.add_argument("--log", help="the log to read")
    where.add_argument("--game-log", metavar="GAME", help="read the game's own log, where the kit knows it (rimworld)")
    s.add_argument("--all", action="store_true", help="every block in the log, newest first")
    s.add_argument("--budget", type=float, help="mark sections, and the sum, over this many ms a tick")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, environ=None, out=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    log = Path(args.log) if args.log else game_log(args.game_log, environ)
    if log is None:
        out.write(f"timing: the kit does not know where {args.game_log} keeps its log; give --log\n")
        return EXIT_USAGE
    try:
        with open(log, encoding="utf-8", errors="replace") as handle:     # a game may hold its log open: read it shared
            text = handle.read()
    except OSError as error:
        out.write(redact(f"timing: cannot read {log}: {error.strerror or error}") + "\n")
        return EXIT_FAILED
    report, data = read_report(log, parse(text), args.all, args.budget)
    out.write((envelope_text("timing", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"read": {"question": "What does each timed section of my mods cost a tick, from the game's own timing?"}}}
