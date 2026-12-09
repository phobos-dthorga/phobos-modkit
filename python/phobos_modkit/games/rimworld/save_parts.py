"""What fills a RimWorld save, by size (1.225.0; D'thorga Companion's Save explorer, "What fills this save", the owner's choice
of 6 Dec 2026). The core's xml_parts reads the sizes; this adapter names a save's parts from save-parts.json.
"""
from __future__ import annotations

from pathlib import Path

from ... import sizes
from ... import xml_parts
from ...report import Fact, Report

PARTS_FILE = Path(__file__).with_name("save-parts.json")


def parts_report(conn, under="", top=30, parts_file=PARTS_FILE):
    """The parts report: the save's named parts by size with what each is, then one level of its paths."""
    xml_parts.require_bytes(conn)
    whole, sections, opened = xml_parts.sections(conn, xml_parts.load_parts(parts_file), under, top, "save")
    report = Report("What fills this save")
    report.facts = [Fact("Size of the save", sizes.size(whole))]
    report.lines.append("The save's biggest parts, each with whose it is and what it holds, then the save a level at a time. "
                        "A part's size holds everything inside it; each byte is counted once.")
    report.sections = sections
    report.extra_data = {"total": whole, "under": opened}
    return report
