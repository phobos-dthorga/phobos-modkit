"""doc-tables' `catalogue` kind: every thing of the types named, as rows of picture, name and one plain line, in groups (1.343.0).

Nothing in a row is typed: the name and the picture come from the game's data files through its adapter (`games/<game>/def_facts.py`,
the facts `label`, `icon` and `field:description`), and the line is a sentence picked from the thing's own description by its number,
so a reworded description rewords the page. The config says only which group a thing sits in, and which sentence where the usual one
does not serve. A thing in no group, or in two, stops the table being written, so a new thing can never be missing unnoticed.

Many things may offer one upgrade: a group with `fits` shows those with the same name, picture and line as one row, naming what each
goes on (1.345.0). What a thing goes on is another thing in the files (`holders`: a fact of its own that names it, or a list by
pattern, which may give several things that share it: 1.351.0), so its name is never typed either.

A picture may be named in the config where only a mod's code ties it to a thing (`pictures`), and a small part on a large see-through
picture is cut out to be seen (`cuts`; catalogue_pictures.py). A group where nothing has a picture has no column for one (1.346.0).

Core: no game is named here.
"""
from __future__ import annotations

from fnmatch import fnmatchcase
import html
from pathlib import Path
import re

from . import catalogue_pictures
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


def _listed(value):
    return [value] if isinstance(value, str) else list(value)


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
        on = _listed(holders[name])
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


def _pictures(options, things, source, root, problems, found):
    """thing -> (its picture's file, that picture's size or None): the config's own choice before the files', and a cut of it where the
    config asks for one. A cut that is missing or older than its source goes to found["cuts"], to be written."""
    named, out = _chosen(options, "pictures", things, problems), {}
    cuts = options.get("cuts") or {}
    cut = _chosen({"cuts": dict.fromkeys(cuts.get("things") or [], True)}, "cuts", things, problems)
    if root is None:
        return {name: (named.get(name) or _text(source, name, "icon"), None) for name in things}
    root, folder = Path(root), cuts.get("folder", "").rstrip("/")
    if cut and not folder:
        problems.append("`cuts` needs a `folder` to keep the pictures in")
        cut = {}
    for name in things:
        file = named.get(name) or _text(source, name, "icon")
        if name in named and not (root / file).is_file():
            problems.append(f"`pictures` gives `{name}` a file that is not there: {file}")
            file = ""
        if name in cut and file:
            kept = f"{folder}/{name}.png"
            try:
                size = catalogue_pictures.cut_size(root / file, root / kept)
            except (OSError, catalogue_pictures.CutError) as wrong:
                problems.append(f"`{name}`: {file} cannot be cut: {wrong}")
                continue
            if not catalogue_pictures.current(root / file, root / kept):
                found["cuts"].append({"source": file, "file": kept})
            out[name] = (kept, size)
        elif name in cut:
            problems.append(f"`cuts` names `{name}`, which has no picture to cut")
        else:
            out[name] = (file, catalogue_pictures.size(root / file) if file else None)
    if cut and (root / folder).is_dir():
        kept = {f"{name}.png" for name in cut}
        problems += [f"{folder}/{p.name} is no cut this page uses; delete it" for p in sorted((root / folder).glob("*.png")) if p.name not in kept]
    return out


def _rows(group, held, options, source, chosen, found):
    """[{picture, label, note, line, fits}] of one group; with `fits`, things alike in all but what they go on are one row."""
    rows, order = {}, []
    if isinstance(options.get("holders"), dict):      # named in the order `holders` lists them, not the order the files were read
        order = list(dict.fromkeys(_text(source, h, "label") for given in options["holders"].values() for h in _listed(given)))
    for name in held:
        label = _text(source, name, "label") or name
        own = name in chosen["lines"]
        try:
            line = pick(_text(source, name, "field:description"), chosen["lines"][name] if own else options.get("sentence", 1), usual=not own)
        except PickError as wrong:
            found["problems"].append(f"{label} (`{name}`): {wrong}")
            continue
        picture = chosen["pictures"].get(name) or ("", None)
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


def build(options, doc, source: FactsRead | None, run, root=None):
    """(the block's lines, or None while anything is wrong; what was found, with the cut pictures to write)."""
    found = {"problems": [], "things": 0, "rows": 0, "noPicture": [], "cuts": []}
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
    chosen["pictures"] = _pictures(options, things, source, root, problems, found)
    width = int(options.get("pictureWidth", WIDTH))
    level = "#" * int(options.get("level", 2))
    body = [NOTE.format(run=run)]
    for group, held in _grouped(options, things, problems):
        body += ["", f"{level} {group.get('title', '')}", ""]
        if group.get("words"):
            body += [group["words"], ""]
        rows = _rows(group, held, options, source, chosen, found)
        pictured = any(row["picture"][0] for row in rows)
        headings = ([options.get("pictureHeading", "Picture")] if pictured else []) + [group.get("heading") or options.get("heading", "Name"),
                    options.get("lineHeading", "What it does")] + ([group["fits"]] if group.get("fits") else [])
        body += ["| " + " | ".join(headings) + " |", "| " + " | ".join(["---"] * len(headings)) + " |"]
        for row in rows:
            picture, size = row["picture"]
            if not picture and row["label"] not in found["noPicture"]:
                found["noPicture"].append(row["label"])
            shown = f'<img src="{html.escape(relative(picture, doc))}" {catalogue_pictures.shown_at(size, width)} alt="">' if picture else ""
            note = f" ({row['note']})" if row["note"] else ""
            cells = ([shown] if pictured else []) + [f"**{_cell(_capital(row['label']))}**{_cell(note)}", _cell(row["line"])]
            if group.get("fits"):
                cells.append(_cell(", ".join(_capital(f) for f in row["fits"])))
            body.append(("| " + " | ".join(cells) + " |").replace("|  |", "| |"))
            found["rows"] += 1
    return (None if problems else body + [""]), found
