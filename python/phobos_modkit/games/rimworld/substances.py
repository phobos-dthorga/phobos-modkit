"""RimWorld's adapter for substance-estimate: a repository's substance Defs, and an estimate written as one.

A substance is a Def of the class the repository's table names (`defClass`), in any Defs folder of its mods (`mods`, a glob,
`mods/*` unless said). Its shape is the one phobos-rimworld's process plants read:

    <defName>, <invented>, <structure> (SMILES), <source> (one older line for every figure)
    <figures>: <formula>, <phase> (Gas, Liquid, Solid), <formationKj>, <entropy>, <density>, <airShare>, <heat> (a list of ranges)
    <sources>: one element for each figure (formation, entropy, heat, density, airShare), each with
               <kind> (Measured, Estimated, Authored), <source>, and for an estimate <method> and <library>

The Defs are read as written: no patches and no inheritance, which a substance has no use for. It only reads.
"""
from __future__ import annotations

from pathlib import Path
import xml.etree.ElementTree as ET

from ...substances import Entry, Reading, Source, SubstanceError

# A figure's name here, and its element under <figures>.
FIGURES = {"formation": "formationKj", "entropy": "entropy", "heat": "heat", "density": "density", "airShare": "airShare"}
RANGE = ("from", "to", "a", "b", "c", "d", "e")


def _text(element, tag):
    found = element.find(tag) if element is not None else None
    return (found.text or "").strip() if found is not None else ""


def _number(element, tag, where):
    text = _text(element, tag)
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        raise SubstanceError(f"{where}: <{tag}> is {text!r}, which is no number")


def _entry(node, file):
    name = _text(node, "defName")
    figures = node.find("figures")
    entry = Entry(name, file, _text(figures, "formula"), (_text(figures, "phase") or "Gas").lower(),
                  _text(node, "invented").lower() == "true", _text(node, "structure"), overall=_text(node, "source"))
    for figure, tag in FIGURES.items():
        if figure == "heat":
            ranges = [{k: (_number(li, k, name) or 0.0) for k in RANGE} for li in (figures.findall("heat/li") if figures is not None else [])]
            if ranges:
                entry.figures[figure] = ranges
        elif (value := _number(figures, tag, name)) is not None:
            entry.figures[figure] = value
    sources = node.find("sources")
    for source in (list(sources) if sources is not None else []):
        entry.sources[source.tag] = Source(_text(source, "kind").lower(), _text(source, "source"), _text(source, "method"),
                                           _text(source, "library"))
    return entry


def read(root: Path, table: dict) -> Reading:
    wanted = table.get("defClass")
    if not isinstance(wanted, str) or not wanted:
        raise SubstanceError("for RimWorld the table names the substances' Def class under \"defClass\"")
    entries, files = [], 0
    for mod in sorted(root.glob(table.get("mods", "mods/*"))):
        for path in sorted(mod.rglob("*.xml")):
            relative = path.relative_to(root)
            if "Defs" not in relative.parts:
                continue
            try:
                tree = ET.parse(path)
            except ET.ParseError as fault:
                raise SubstanceError(f"{relative.as_posix()} is not XML: {fault}")
            found = [node for node in tree.getroot() if node.tag == wanted]
            files += bool(found)
            entries.extend(_entry(node, relative.as_posix()) for node in found)
    return Reading(entries, [f"{len(entries):,} substances of the class {wanted} in {files:,} files, read as written."])


def _g(value):
    return f"{value:.6g}"


def paste(phase: str, figures: dict) -> str:
    """Figures and their sources as the two elements of a Def. `figures` maps a figure to (value, Source); a heat capacity's
    value is one range."""
    lines, sources = ["<figures>", f"  <phase>{phase.capitalize()}</phase>"], ["<sources>"]
    for figure, (value, source) in figures.items():
        if figure == "heat":
            lines.append("  <heat>")
            lines.append("    <li>" + "".join(f"<{k}>{_g(value[k])}</{k}>" for k in RANGE if value.get(k)) + "</li>")
            lines.append("  </heat>")
        else:
            digits = 2 if figure in ("formation", "entropy") else 3
            lines.append(f"  <{FIGURES[figure]}>{value:.{digits}f}</{FIGURES[figure]}>")
        inside = f"<kind>{source.kind.capitalize()}</kind><source>{_escape(source.text)}</source>"
        if source.kind == "estimated":
            inside += f"<method>{_escape(source.method)}</method><library>{_escape(source.library)}</library>"
        sources.append(f"  <{figure}>{inside}</{figure}>")
    return "\n".join(lines + ["</figures>"] + sources + ["</sources>"])


def _escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
