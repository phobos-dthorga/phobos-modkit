"""fact-cells: chosen columns of a hand-written table in a doc, filled from the repository's own files (1.183.0).

The table is written by hand, wrapped in doc-tables' marks; the config names the columns a script fills, or single cells of a
"Fact | Figure" table or one laid on its side (1.184.0), and where their facts come from: a game's data files, read through its adapter (`games/<game>/def_facts.py`, `def_facts(root, options)`), or the mods'
settings windows, read as the `mod-settings` kind reads them. Each row is matched to the things it describes, by the text of its
key column or by the config's `rows`; every other cell stays as written. In a filled cell, words after the first "; " are the
writer's own and are kept, so a cost can carry "; 60 for two".

Core: no game is named here. What a fact means is the adapter's; how it is worded is this module's.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from fnmatch import fnmatchcase
import json
from pathlib import Path
import re

TAIL = "; "
NOTE = "<!-- Filled from the files by `{run}`: {columns}. Write the rest by hand; in a filled cell, words after \"; \" are kept. -->"
STUFF = "@stuff"
LIST = re.compile(r"\s+/\s+|,\s+(?:and\s+)?|\s+and\s+")   # a key naming several things: "A / B", "A, B and C"


@dataclass
class Amounts:
    items: list            # [(count, name)]
    kind: str = ""         # the type of thing the names are, when the files name several types alike


@dataclass
class Refs:
    items: list            # [name]
    kind: str = ""


@dataclass
class Number:
    value: float
    unit: str = ""


@dataclass
class Text:
    text: str


@dataclass
class FactsRead:
    items: dict                          # name -> (type, label, file)
    fact: object                         # fact(name, wanted) -> Amounts | Refs | Number | Text | None; KeyError if unknown
    facts: dict = field(default_factory=dict)       # fact name -> what it reads, in words
    unresolved: list = field(default_factory=list)


# ---- Words ----

def plain(text):
    """A cell's or a label's text for matching: links to their words, the first bold part if any, no marks, no trailing
    bracket, lower case."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text or "")
    bold = re.search(r"\*\*(.+?)\*\*", text)
    if bold:
        text = bold.group(1)
    text = re.sub(r"[*_`\\]", "", text)
    text = re.sub(r"\s*\([^()]*\)\s*$", "", text)
    return " ".join(text.lower().split())


def number(value, unit=""):
    whole = float(value).is_integer()
    shown = f"{int(value):,}" if whole else f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{shown} {unit}".strip()


def _capital(text):
    return text[:1].upper() + text[1:] if text else text


class Names:
    """A thing's name for a reader: the config's names (a label, or [one, many]), then the files' labels."""

    def __init__(self, labels, given):
        self.labels, self.given, self.unknown = labels, given, []

    def forms(self, name, kind=""):
        if name in self.given:
            value = self.given[name]
            return (value, value) if isinstance(value, str) else (value[0], value[1])
        if name == STUFF:
            return ("material", "material")
        if name.startswith("@"):
            parts = [self.forms(n) for n in name[1:].split("|")]
            return (" or ".join(p[0] for p in parts), " or ".join(p[1] for p in parts))
        label = self.labels.get(f"{kind}/{name}") or self.labels.get(name)
        if label:
            return (label, label)
        self.unknown.append(name)
        return (f"`{name}`", f"`{name}`")

    def one(self, name, kind=""):
        return self.forms(name, kind)[0]

    def amount(self, count, name, kind=""):
        one, many = self.forms(name, kind)
        return f"{number(count)} {one if count == 1 else many}"


def words(value, names, empty="none"):
    """One fact as a cell's words."""
    if value is None:
        return None
    if isinstance(value, Amounts):
        return ", ".join(names.amount(c, n, value.kind) for c, n in value.items) or empty
    if isinstance(value, Refs):
        return ", ".join(_capital(names.one(n, value.kind)) for n in value.items) or empty
    if isinstance(value, Number):
        return number(value.value, value.unit)
    return value.text


def combine(values, names, own, empty="none"):
    """A row's facts from several things as one cell: one value when they agree, a range for one counted thing or a number,
    a list of names without the row's own, else each different value joined with " / "."""
    values = [v for v in values if v is not None]
    if not values:
        return None
    if all(isinstance(v, Refs) for v in values):
        merged = [n for v in values for n in v.items if n not in own]
        return words(Refs(list(dict.fromkeys(merged)), values[0].kind), names, empty)
    shown = [words(v, names, empty) for v in values]
    if len(set(shown)) == 1:
        return shown[0]
    if all(isinstance(v, Number) for v in values) and len({v.unit for v in values}) == 1:
        low, high = min(v.value for v in values), max(v.value for v in values)
        return f"{number(low)} to {number(high, values[0].unit)}"
    if all(isinstance(v, Amounts) and len(v.items) == 1 for v in values) and len({v.items[0][1] for v in values}) == 1:
        counts = [v.items[0][0] for v in values]
        return f"{number(min(counts))} to {names.amount(max(counts), values[0].items[0][1], values[0].kind)}"
    return " / ".join(dict.fromkeys(shown))


# ---- The table ----

def split_row(line):
    body = line.strip()
    body = body[1:] if body.startswith("|") else body
    body = body[:-1] if body.endswith("|") and not body.endswith("\\|") else body
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def join_row(cells):
    return ("| " + " | ".join(cells) + " |").replace("|  |", "| |").replace("|  |", "| |")


def find_table(lines):
    """(first line, last line + 1) of the first Markdown table in lines, or None."""
    for i in range(len(lines) - 1):
        if lines[i].lstrip().startswith("|") and re.match(r"^\s*\|?[\s:|-]+\|?\s*$", lines[i + 1]) and "-" in lines[i + 1]:
            end = i + 2
            while end < len(lines) and lines[end].lstrip().startswith("|"):
                end += 1
            return i, end
    return None


def wrap(text, key, find):
    """text with the table whose heading row starts with find wrapped in key's marks, and whether it was found. A table already
    between another block's marks is never taken."""
    from .generated_blocks import END, start
    lines = text.split("\n")
    target = plain(find) if find else None
    opening = start("\0").split("\0")[0]
    inside = False
    for i in range(len(lines) - 1):
        if lines[i].startswith(opening):
            inside = True
        elif lines[i].startswith(END):
            inside = False
        if inside or not lines[i].lstrip().startswith("|"):
            continue
        heading = " | ".join(split_row(lines[i]))
        if target is None or plain(heading).startswith(target):
            span = find_table(lines[i:])
            if span is None or span[0] != 0:
                continue
            end = i + span[1]
            return "\n".join(lines[:i] + [start(key)] + lines[i:end] + [END] + lines[end:]), True
    return text, False


def current_body(text, key):
    from .generated_blocks import END, start
    at = text.find(start(key))
    if at < 0:
        return None
    end = text.find(END, at)
    if end < 0:
        return None
    return text[at + len(start(key)):end].strip("\n").split("\n")


def _resolve(name, items):
    """An item's id: the name itself, or the one "Type/name" id that ends with it."""
    if name in items:
        return name
    found = [i for i in items if i.endswith("/" + name)]
    labelled = [i for i in found if items[i][1]]
    return (labelled or found or [name])[0]


def _names_given(root, option):
    if isinstance(option, dict):
        return dict(option)
    given = {}
    for path in [option] if isinstance(option, str) else (option or []):
        data = json.loads((Path(root) / path).read_text(encoding="utf-8"))
        given.update(data.get("names", data))
    return given


def fill(root, options, config, body, source, run):
    """(the block's lines with the bound cells filled, what was found). source: FactsRead, or None when no adapter reads them."""
    found = {"problems": [], "cells": 0, "changed": 0, "rows": 0}
    problems = found["problems"]
    cells_given = options.get("cells") or {}
    filled = [f"the {h} column" for h in options.get("columns", {})]
    if cells_given:
        filled.append("cells in the rows " + ", ".join(cells_given))
    note = NOTE.format(run=run, columns=", ".join(filled))
    if body is None:
        problems.append("no table between the marks: write it by hand, or give `find` to wrap it")
        return None, found
    lines = [line for line in body if not line.startswith("<!-- Filled from the files")]
    span = find_table(lines)
    if span is None:
        problems.append("no table between the marks")
        return None, found
    if source is None:
        problems.append(f"no game adapter reads {options.get('game') or 'this game'}'s data files yet, so no cell can be filled "
                        "(a next game needs a def_facts(root, options) in games/<game>/def_facts.py)")
        return [note] + lines, found
    first, end = span
    headings = split_row(lines[first])
    columns = options.get("columns") or {}
    key_heading = options.get("key") or headings[0]
    wanted_columns = [key_heading, *columns, *(c for row in cells_given.values() for c in row)]
    missing = [h for h in dict.fromkeys(wanted_columns) if _heading(headings, h) is None]
    if missing:
        problems.append("no column " + ", ".join(f"`{h}`" for h in missing) + " (the table has " + ", ".join(headings) + ")")
        return [note] + lines, found
    key_at = _heading(headings, key_heading)
    cells_given = {plain(k): v for k, v in cells_given.items()}
    labels = {}
    for name, (kind, label, _) in source.items.items():
        if label:
            labels[name] = label
            labels[f"{kind}/{name.split('/', 1)[-1]}"] = label
            labels.setdefault(name.split("/", 1)[-1], label)
    names = Names(labels, _names_given(root, options.get("names")))
    types = options.get("types")
    candidates = {n: v for n, v in source.items.items() if not types or v[0] in types or v[0].split(".")[-1] in types}
    by_label = {}
    for name, (_, label, _) in candidates.items():
        if label:
            by_label.setdefault(plain(label), []).append(name)
    rows_given = {plain(k): ([v] if isinstance(v, str) else list(v)) for k, v in (options.get("rows") or {}).items()}
    skip = {plain(k) for k in options.get("skip") or []}
    empty = options.get("empty", "none")
    bound = set()
    out = lines[:first + 2]
    for line in lines[first + 2:end]:
        cells = split_row(line)
        cells += [""] * (len(headings) - len(cells))
        key = plain(cells[key_at])
        if key in skip or (not columns and key not in cells_given):
            out.append(line)
            continue
        found["rows"] += 1
        if key in cells_given:
            changed = False
            for heading, spec in cells_given[key].items():
                spec = dict(spec)
                things = [_resolve(t, source.items) for t in ([spec["thing"]] if "thing" in spec else spec.get("things", []))]
                unknown = [t for t in things if t not in source.items]
                if unknown or not things:
                    problems.append(f"row \"{cells[key_at]}\", column {heading}: " + (
                        "nothing named " + ", ".join(f"`{t}`" for t in unknown) + " in the files read" if unknown
                        else "no `thing` named for the cell"))
                    continue
                bound.update(things)
                changed |= _fill_cell(cells, _heading(headings, heading), spec, source, things, names, empty, problems,
                                      f"row \"{cells[key_at]}\", column {heading}", found)
            out.append(join_row(cells) if changed else line)
            continue
        if key in rows_given:
            things = [_resolve(t, source.items) for t in rows_given[key]]
            unknown = [t for t in things if t not in source.items]
            if unknown:
                problems.append(f"row \"{cells[key_at]}\": nothing named " + ", ".join(f"`{t}`" for t in unknown) +
                                " in the files read")
                out.append(line)
                continue
        else:
            things, listed = by_label.get(key), False
            for template in options.get("labels") or []:
                things = things or by_label.get(plain(template.replace("{}", key)))
            if not things:
                parts = [plain(p) for p in LIST.split(re.sub(r"\*\*", "", cells[key_at]))]
                if len(parts) > 1 and all(p in by_label and len(by_label[p]) == 1 for p in parts):
                    things, listed = [by_label[p][0] for p in parts], True
            if not things:
                problems.append(f"row \"{cells[key_at]}\": no thing of that name; name it in `rows`, or list the row in `skip`")
                out.append(line)
                continue
            if len(things) > 1 and not listed and not options.get("together"):
                problems.append(f"row \"{cells[key_at]}\": several things have that name (" + ", ".join(things) +
                                "); name the one meant in `rows`")
                out.append(line)
                continue
        bound.update(things)
        changed = False
        for heading, spec in columns.items():
            spec = {"fact": spec} if isinstance(spec, str) else spec
            changed |= _fill_cell(cells, _heading(headings, heading), spec, source, things, names, empty, problems,
                                  f"row \"{cells[key_at]}\", column {heading}", found)
        out.append(join_row(cells) if changed else line)
    out += lines[end:]
    covers = options.get("covers")
    if covers:
        kinds, pattern = covers.get("types"), covers.get("match", "*")
        left = [n for n, (t, _, _) in source.items.items() if n not in bound and fnmatchcase(n, pattern)
                and (not kinds or t in kinds or t.split(".")[-1] in kinds)]
        for name in sorted(left):
            problems.append(f"not in the table: {labels.get(name) or name} (`{name}`); add a row for it")
    for name in dict.fromkeys(names.unknown):
        problems.append(f"no name for `{name}`: give it in `names` (a label, or [one, many])")
    found["unresolved"] = list(source.unresolved)
    return [note] + out, found


def _heading(headings, name):
    """The column named: its heading as written, or the same plain words ("**Great dish**" for "Great dish")."""
    if name in headings:
        return headings.index(name)
    plains = [plain(h) for h in headings]
    return plains.index(plain(name)) if plain(name) in plains else None


def _fill_cell(cells, at, spec, source, things, names, empty, problems, where, found):
    """Fill cells[at] from spec's facts of things, keeping the writer's tail; whether the cell changed.

    spec: `fact` or `facts`; `format` ("{} chemfuel tank, {} a day"), one {} for each fact, in order; `each`: each thing's
    value in turn, joined with ", ", where several would otherwise be combined; `missing`: "keep" leaves a cell the files say
    nothing for."""
    wanted_all = spec.get("facts") or [spec.get("fact")]
    try:
        parts = [cell_text(source, things, wanted, names, empty, spec.get("each")) for wanted in wanted_all]
    except KeyError as unknown:
        problems.append(f"{where}: no fact `{unknown.args[0]}` (known: " + ", ".join(source.facts) + ")")
        return False
    found["cells"] += 1
    shape = spec.get("format")
    if all(p is None for p in parts) or (shape and any(p is None for p in parts)):
        if spec.get("missing") != "keep":
            problems.append(f"{where}: the files do not say (" + ", ".join(wanted_all) + " of " + ", ".join(things) +
                            "); or give the column \"missing\": \"keep\"")
        return False
    if shape:
        if shape.count("{}") != len(parts):
            problems.append(f"{where}: the format `{shape}` has {shape.count('{}')} {{}}, for {len(parts)} facts")
            return False
        text = shape.replace("{}", "\0")
        for part in parts:
            text = text.replace("\0", part, 1)
    else:
        text = ", ".join(p for p in parts if p)
    tail = cells[at][cells[at].index(TAIL):] if TAIL in cells[at] else ""
    new = text.replace("|", "\\|") + tail
    if new == cells[at]:
        return False
    cells[at] = new
    found["changed"] += 1
    return True


def cell_text(source, things, wanted, names, empty, each=False):
    """One fact of a row's things as words; KeyError when the source has no such fact."""
    values = [source.fact(t, wanted) for t in things]
    if (wanted == "default" or each) and len(things) > 1:
        return ", ".join(words(v, names, empty) or "?" for v in values) if each else \
            " / ".join(words(v, names, empty) or "?" for v in values)
    return combine(values, names, set(things), empty)


# ---- Settings as a source ----

def settings_source(settings):
    """A FactsRead over settings read by a game's mod-settings adapter: each shown setting by its key, its label, its default."""
    items, defaults = {}, {}
    for s in settings:
        if s.shown and s.label:
            items[s.key] = ("setting", s.label, s.file)
            shown = re.sub(r"\s*\(default\)\s*$", "", s.default or "")
            defaults[s.key] = None if shown.startswith("`") else shown

    def fact(name, wanted):
        if wanted == "default":
            return Text(defaults[name]) if defaults.get(name) else None
        if wanted == "label":
            return Text(items[name][1])
        raise KeyError(wanted)

    return FactsRead(items=items, fact=fact, facts={"default": "the setting's default, as a player sees it",
                                                    "label": "its label in the settings window"})
