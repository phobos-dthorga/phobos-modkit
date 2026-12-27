"""doc-tables' `catalogue` kind: every thing of the types named, as rows of picture, name and one plain line, in groups (1.343.0).

Nothing in a row is typed: the name and the picture come from the game's data files through its adapter (`games/<game>/def_facts.py`,
the facts `label`, `icon` and `field:description`), and the line is a sentence picked from the thing's own description by its number,
so a reworded description rewords the page. The config says only which group a thing sits in, and which sentence where the usual one
does not serve. A thing in no group, or in two, stops the table being written, so a new thing can never be missing unnoticed.

Many things may offer one upgrade: a group with `fits` shows those with the same name, picture and line as one row, naming what each
goes on (1.345.0). What a thing goes on is another thing in the files (`holders`: a fact of its own that names it, or a list by
pattern), so its name is never typed either.

Core: no game is named here.
"""
from __future__ import annotations

from fnmatch import fnmatchcase
import html
import re

from .fact_cells import FactsRead, Refs, Text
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


def _capital(text):
    return text[:1].upper() + text[1:]


def _chosen(options, option, things, problems):
    """thing -> what `option` gives it: by its own name, or else by the first pattern (with `*`) in the config that matches it."""
    given, chosen = options.get(option) or {}, {}
    for wanted in sorted(given, key=lambda w: w not in things):     # exact names first; the sort keeps the config's order otherwise
        matched = [wanted] if wanted in things else [n for n in things if fnmatchcase(n, wanted)]
        if not matched:
            problems.append(f"`{option}` names `{wanted}`, which is not among the things read")
        for name in matched:
            chosen.setdefault(name, given[wanted])
    return chosen


def _fits(name, holders, source):
    """(the names of what one thing goes on, what is wrong or None)."""
    if isinstance(holders, str):
        value = source.fact(name, holders)
        on = list(value.items) if isinstance(value, Refs) else []
        if not on:
            return [], f"its files say nothing at `{holders}`, which `holders` reads for what it goes on"
    elif name not in holders:
        return [], "its group says what each goes on, and `holders` has no match for it"
    else:
        on = [holders[name]]
    labels = [_text(source, o, "label") for o in on]
    unnamed = [o for o, label in zip(on, labels) if not label]
    return labels, f"it goes on `{unnamed[0]}`, which has no name in the files read" if unnamed else None


def _under(file, folders):
    return any(file == folder or file.startswith(folder.rstrip("/") + "/") for folder in folders)


def _grouped(options, things, problems):
    """[(group, its things in order)], each thing once; what is wrong goes to problems."""
    leave = _chosen(options, "leave", things, problems)
    where, out = {}, []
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


def _rows(group, held, options, source, chosen, found):
    """[{picture, label, note, line, fits}] of one group; with `fits`, things alike in all but what they go on are one row."""
    rows, order = {}, []
    if isinstance(options.get("holders"), dict):      # named in the order `holders` lists them, not the order the files were read
        order = list(dict.fromkeys(_text(source, h, "label") for h in options["holders"].values()))
    for name in held:
        label = _text(source, name, "label") or name
        own = name in chosen["lines"]
        try:
            line = pick(_text(source, name, "field:description"), chosen["lines"][name] if own else options.get("sentence", 1), usual=not own)
        except PickError as wrong:
            found["problems"].append(f"{label} (`{name}`): {wrong}")
            continue
        picture = _text(source, name, "icon")
        fits, wrong = _fits(name, chosen["holders"], source) if group.get("fits") else ([], None)
        if wrong:
            found["problems"].append(f"{label} (`{name}`): {wrong}")
            continue
        note = chosen["notes"].get(name, "")
        found["things"] += 1
        key = (label, picture, line, note) if fits else name
        row = rows.setdefault(key, {"picture": picture, "label": label, "note": note, "line": line, "fits": []})
        row["fits"] += [f for f in fits if f not in row["fits"]]
        row["fits"].sort(key=lambda f: order.index(f) if f in order else len(order))
    return list(rows.values())


def build(options, doc, source: FactsRead | None, run):
    """(the block's lines, or None while anything is wrong; what was found)."""
    found = {"problems": [], "things": 0, "rows": 0, "noPicture": []}
    problems = found["problems"]
    if source is None:
        problems.append(f"no game adapter reads {options.get('game') or 'this game'}'s data files yet (a next game needs a "
                        "def_facts(root, options) in games/<game>/def_facts.py, with the facts label, icon and field:description)")
        return None, found
    types, only = options.get("types") or [], options.get("from") or []
    things = {n: v for n, v in source.items.items()
              if (v[0] in types or v[0].split(".")[-1] in types) and (not only or _under(v[2], only))}
    if not things:
        problems.append("no thing of the types named was read: " + (", ".join(types) or "give `types`")
                        + (" (from " + ", ".join(only) + ")" if only else ""))
        return None, found
    by_fact = isinstance(options.get("holders"), str)
    chosen = {o: _chosen(options, o, things, problems) for o in ("lines", "notes") + (() if by_fact else ("holders",))}
    if by_fact:
        chosen["holders"] = options["holders"]
    width = int(options.get("pictureWidth", WIDTH))
    level = "#" * int(options.get("level", 2))
    body = [NOTE.format(run=run)]
    for group, held in _grouped(options, things, problems):
        body += ["", f"{level} {group.get('title', '')}", ""]
        if group.get("words"):
            body += [group["words"], ""]
        headings = [options.get("pictureHeading", "Picture"), group.get("heading") or options.get("heading", "Name"),
                    options.get("lineHeading", "What it does")] + ([group["fits"]] if group.get("fits") else [])
        body += ["| " + " | ".join(headings) + " |", "| " + " | ".join(["---"] * len(headings)) + " |"]
        for row in _rows(group, held, options, source, chosen, found):
            if not row["picture"] and row["label"] not in found["noPicture"]:
                found["noPicture"].append(row["label"])
            shown = f'<img src="{html.escape(relative(row["picture"], doc))}" width="{width}" alt="">' if row["picture"] else ""
            note = f" ({row['note']})" if row["note"] else ""
            cells = [shown, f"**{_cell(_capital(row['label']))}**{_cell(note)}", _cell(row["line"])]
            if group.get("fits"):
                cells.append(_cell(", ".join(_capital(f) for f in row["fits"])))
            body.append(("| " + " | ".join(cells) + " |").replace("|  |", "| |"))
            found["rows"] += 1
    return (None if problems else body + [""]), found
