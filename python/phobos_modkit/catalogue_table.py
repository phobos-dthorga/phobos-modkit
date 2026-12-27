"""doc-tables' `catalogue` kind: every thing of the types named, as rows of picture, name and one plain line, in groups (1.343.0).

Nothing in a row is typed: the name and the picture come from the game's data files through its adapter (`games/<game>/def_facts.py`,
the facts `label`, `icon` and `field:description`), and the line is a sentence picked from the thing's own description by its number,
so a reworded description rewords the page. The config says only which group a thing sits in, and which sentence where the usual one
does not serve. A thing in no group, or in two, stops the table being written, so a new thing can never be missing unnoticed.

Core: no game is named here.
"""
from __future__ import annotations

from fnmatch import fnmatchcase
import html
import re

from .fact_cells import FactsRead, Text
from .generated_blocks import relative

NOTE = "<!-- Made from the files by `{run}`: change the thing's own files, or its group and sentence in config/doc-tables.json. -->"
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
PICK = re.compile(r"^\s*(\d+)(?:\s+(to|from)\s+([:;,]))?\s*$")
WIDTH = 48    # pixels; the column's heading keeps it from being squeezed narrower beside long words, as GitHub's tables do


class PickError(ValueError):
    pass


def sentences(text):
    return [s for s in SENTENCE_END.split(" ".join((text or "").split())) if s]


def pick(text, wanted, usual=False):
    """One line from a description: sentence `wanted` (a number, or words such as "2 to :" for the part before its first colon and
    "2 from ;" for the part after its first semicolon). usual: a description shorter than the usual sentence gives its last one."""
    found = PICK.match(str(wanted))
    if not found:
        raise PickError(f"`{wanted}` is no pick: give a sentence's number, or as \"2 to :\" or \"2 from ;\"")
    number, way, mark = int(found.group(1)), found.group(2), found.group(3)
    parts = sentences(text)
    if not parts:
        raise PickError("its files give it no description")
    if usual:
        number = min(number, len(parts))
    if not 1 <= number <= len(parts):
        raise PickError(f"its description has {len(parts)} sentence{'' if len(parts) == 1 else 's'}, so no sentence {number}")
    line = parts[number - 1]
    if way:
        before, at, after = line.partition(mark)
        if not at:
            raise PickError(f"sentence {number} has no \"{mark}\": {line}")
        line = (before if way == "to" else after).strip()
    line = line[:-1] if line.endswith(".") else line
    return line[:1].upper() + line[1:]


def _text(source, name, wanted):
    value = source.fact(name, wanted)
    return value.text if isinstance(value, Text) else ""


def _cell(text):
    return text.replace("|", "\\|")


def _grouped(options, things, problems):
    """[(group, its things in order)], each thing once; what is wrong goes to problems."""
    leave = options.get("leave") or {}
    where, out = {}, []
    for name in leave:
        if name not in things:
            problems.append(f"`leave` names `{name}`, which is not among the things read")
    for group in options.get("groups") or []:
        title, held = group.get("title", ""), []
        for wanted in group.get("things") or []:
            exact = wanted in things
            matched = [wanted] if exact else [n for n in things if fnmatchcase(n, wanted) and n not in leave]
            if not matched:
                problems.append(f"group \"{title}\": nothing is named `{wanted}` in the files read")
            for name in matched:
                if name in held:
                    continue
                if name in where:
                    problems.append(f"`{name}` is in two groups, \"{where[name]}\" and \"{title}\"")
                    continue
                where[name] = title
                held.append(name)
        out.append((group, held))
    for name in things:
        if name in leave and name in where:
            problems.append(f"`{name}` is in the group \"{where[name]}\" and in `leave`")
        elif name not in leave and name not in where:
            problems.append(f"in no group: {things[name][1] or name} (`{name}`); add it to a group, or to `leave` with the reason")
    return out


def build(options, doc, source: FactsRead | None, run):
    """(the block's lines, or None while anything is wrong; what was found)."""
    found = {"problems": [], "things": 0, "noPicture": []}
    problems = found["problems"]
    if source is None:
        problems.append(f"no game adapter reads {options.get('game') or 'this game'}'s data files yet (a next game needs a "
                        "def_facts(root, options) in games/<game>/def_facts.py, with the facts label, icon and field:description)")
        return None, found
    types = options.get("types") or []
    things = {n: v for n, v in source.items.items() if v[0] in types or v[0].split(".")[-1] in types}
    if not things:
        problems.append("no thing of the types named was read: " + (", ".join(types) or "give `types`"))
        return None, found
    usual, picks, notes = options.get("sentence", 1), options.get("lines") or {}, options.get("notes") or {}
    for option, given in (("lines", picks), ("notes", notes)):
        problems += [f"`{option}` names `{n}`, which is not among the things read" for n in given if n not in things]
    width = int(options.get("pictureWidth", WIDTH))
    level = "#" * int(options.get("level", 2))
    body = [NOTE.format(run=run)]
    for group, held in _grouped(options, things, problems):
        body += ["", f"{level} {group.get('title', '')}", ""]
        if group.get("words"):
            body += [group["words"], ""]
        body += [f"| {options.get('pictureHeading', 'Picture')} | {group.get('heading') or options.get('heading', 'Name')} | {options.get('lineHeading', 'What it does')} |",
                 "| --- | --- | --- |"]
        for name in held:
            label = _text(source, name, "label") or name
            try:
                line = pick(_text(source, name, "field:description"), picks.get(name, usual), usual=name not in picks)
            except PickError as wrong:
                problems.append(f"{label} (`{name}`): {wrong}")
                continue
            picture = _text(source, name, "icon")
            if not picture:
                found["noPicture"].append(label)
            shown = f'<img src="{html.escape(relative(picture, doc))}" width="{width}" alt="">' if picture else ""
            note = f" ({notes[name]})" if notes.get(name) else ""
            body.append(f"| {shown} | **{_cell(label[:1].upper() + label[1:])}**{_cell(note)} | {_cell(line)} |".replace("|  |", "| |"))
            found["things"] += 1
    return (None if problems else body + [""]), found
