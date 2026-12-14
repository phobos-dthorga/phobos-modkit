"""workshop-cards check: which of a repository's Workshop page pictures no longer match their card lists (1.242.0).

The owner's cards of 14 Dec 2026 (D'thorga Companion's Pictures tab, step 2 of its plan): pictures drawn on 8 Dec 2026 went
unredrawn while the mods grew, with 35 tiles still blank, and nothing said so. This reads each card list against its pictures'
records and says, card by card, what has moved since it was drawn. A report, never a gate failure.

What it finds, card by card:

- never-drawn: the card has no picture; no-record: a picture with no record beside it;
- edited-after-drawing: the picture is not the one its record names (changed by hand, or drawn without a record);
- source-missing: a file the card names is not in the repository;
- source-changed: a source's SHA-256 is not the one recorded, so the picture shows an older version of it;
- sources-differ: the card now names other files than it was drawn from (a tile added, removed or given another picture);
- words-changed: the card's entry in its list is not the one drawn (records from 1.242.0 on keep its SHA-256);
- empty-tile: a grid tile with no picture, only words;
- count-differs: a facts figure that names a count, whose count is now another number;
- versions-since: the list names its mod's `changelog`, and versions are dated after the picture was drawn (a hint, not proof);
- no-card: a picture in the list's folder that no card names;
- text-differs, text-missing: a grid's or facts card's text twin on its page (`workshop_cards_text`, 1.252.0) is not its card's
  words, or is not under its picture; not-on-page: the page does not show the picture; lead-too-long: a bold lead the twin
  carries is longer than a setup card shows unwrapped. These are about the page's text, not the picture.

Typed facts figures (with no count) cannot be checked, and are counted as typed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil

from . import workshop_cards as cards_module
from . import workshop_cards_text as text_module
from .release import changelog

DRAWN_ON = re.compile(r"(?:workshop-cards draw`|workshop_cards\.py`), (\d{4}-\d{2}-\d{2})\)")
CARD_LINE = re.compile(r"Its card in the list: SHA-256 `([0-9a-f]{64})`")
SOURCE_LINE = re.compile(r"^- `([^`]+)`: SHA-256 `([0-9a-f]{64})`$", re.MULTILINE)
PICTURES = (".png", ".jpg")
SKIPPED_FOLDERS = {"external", "node_modules"}
TEXT = ("text-differs", "text-missing", "not-on-page", "lead-too-long")  # About the page's text, not the picture (1.252.0).
HINTS = ("versions-since", "empty-tile") + TEXT  # Findings that say a card may want work, not that its picture is out of date.
ORDER = ("never-drawn", "no-record", "edited-after-drawing", "source-missing", "source-changed", "sources-differ", "words-changed",
         "count-differs", "text-differs", "text-missing", "not-on-page", "lead-too-long", "empty-tile", "versions-since", "no-card")


def find_lists(root):
    """Every cards.json below a repository, outside hidden folders, external/ and node_modules, in path order."""
    root = Path(root).resolve()
    found = []
    for folder, folders, files in os.walk(root):
        folders[:] = sorted(f for f in folders if not f.startswith(".") and f not in SKIPPED_FOLDERS)
        if "cards.json" in files:
            found.append((Path(folder) / "cards.json").relative_to(root).as_posix())
    return found


def read_record(path):
    """What a picture's record says: the date drawn, the card's hash (None before 1.242.0) and {path: sha256} of every line."""
    text = path.read_text(encoding="utf-8", errors="replace")
    drawn = DRAWN_ON.search(text)
    card = CARD_LINE.search(text)
    counted = {}
    for line in text.splitlines():
        if line.startswith(cards_module.COUNTED_LINE):
            try:
                counted = json.loads(line[len(cards_module.COUNTED_LINE):])
            except ValueError:
                counted = {}
    return {"drawn": drawn.group(1) if drawn else None, "card": card.group(1) if card else None,
            "lines": dict(SOURCE_LINE.findall(text)), "counted": counted if isinstance(counted, dict) else {}}


def _versions_since(spec, root, drawn):
    """(count, newest version) of the changelog's versions dated after `drawn`, or a finding's detail when it can't be read."""
    name = spec.get("changelog")
    if not name or not drawn:
        return None
    try:
        releases = changelog.parse((Path(root) / name).read_text(encoding="utf-8"))
    except (OSError, changelog.ChangelogError) as error:
        return f"its changelog {name} can't be read: {error}"
    later = [r for r in releases.values() if r.date > drawn]
    if not later:
        return None
    newest = max(later, key=lambda r: changelog.version_key(r.version))
    return len(later), newest.version


def check_list(root, listing):
    """One card list's cards, each with its findings; raises CardError when the list itself is not whole."""
    cards = cards_module.Cards(root, listing, strict=False)
    folder = cards.listing.parent / cards.spec.get("folder", "images")
    missing = {}
    for card_name, path in cards.missing:
        missing.setdefault(card_name, []).append(path)
    result, typed, untracked = [], 0, 0
    preview = cards_module.preview_folder(cards.root, cards.listing)
    twins = text_module.read(cards) if not cards.missing else {}
    page = text_module.page_path(cards)
    named = set()
    for card in cards.spec["cards"]:
        layout = card["layout"]
        target = folder / (card["name"] + (".png" if layout in cards_module.SHARP else ".jpg"))
        named.add(target.name)
        findings = []

        def note(kind, detail):
            findings.append({"kind": kind, "detail": detail})

        for path in missing.get(card["name"], []):
            note("source-missing", f"{path} is not in the repository")
        if layout == "grid":
            for tile in card["tiles"]:
                if not (tile.get("icon") or tile.get("paint")):
                    note("empty-tile", f"{tile.get('label', '(no label)')} has no picture")
        if layout == "facts":
            for fact in card["facts"]:
                if not fact.get("count"):
                    typed += 1
                elif fact.get("figure") and str(fact["figure"]) != str(cards_module.count_files(cards.root, fact["count"])):
                    note("count-differs", f"{fact['label']}: the card says {fact['figure']}, the count is now "
                                          f"{cards_module.count_files(cards.root, fact['count'])}")
        record = target.with_suffix(".record.md")
        drawn = None
        if not target.is_file():
            note("never-drawn", f"{target.name} is not in {folder.relative_to(cards.root).as_posix()}")
        elif not record.is_file():
            note("no-record", f"{record.name} is missing, so nothing says what it was drawn from")
        else:
            said = read_record(record)
            drawn = said["drawn"]
            lines = dict(said["lines"])
            own = lines.pop(target.name, None)
            if own != cards_module.sha(target):
                note("edited-after-drawing", f"{target.name} is not the picture its record names")
            wanted = list(cards.sources(card))
            if layout == "header" and cards.spec.get("crest"):
                wanted.append(cards.spec["crest"])
            added = [p for p in wanted if p not in lines]
            removed = [p for p in lines if p not in wanted]
            if added or removed:
                note("sources-differ", "; ".join(filter(None, (
                    ("now also " + ", ".join(added)) if added else "", ("no longer " + ", ".join(removed)) if removed else ""))))
            for path in wanted:
                if path in lines and (cards.root / path).is_file() and cards_module.sha(cards.root / path) != lines[path]:
                    note("source-changed", f"{path} changed since the picture was drawn")
            if layout == "facts":
                for fact in card["facts"]:
                    if fact.get("count") and not fact.get("figure") and fact["label"] in said["counted"]:
                        now = str(cards_module.count_files(cards.root, fact["count"]))
                        if str(said["counted"][fact["label"]]) != now:
                            note("count-differs", f"{fact['label']}: drawn as {said['counted'][fact['label']]}, the count is "
                                                  f"now {now}")
            if said["card"] is None:
                untracked += 1
            elif said["card"] != cards_module.card_hash(card):
                note("words-changed", "the card's entry in the list changed since the picture was drawn")
            since = _versions_since(cards.spec, cards.root, drawn)
            if isinstance(since, str):
                note("versions-since", since)
            elif since:
                note("versions-since", f"{since[0]} version{'s' if since[0] != 1 else ''} dated after {drawn}, the newest "
                                       f"{since[1]}")
        twinned = twins.get(card["name"])
        if twinned:
            where = page.relative_to(cards.root).as_posix()
            if twinned["state"] == "differs":
                note("text-differs", f"the words under the picture on {where} are not the card's")
            elif twinned["state"] == "missing":
                note("text-missing", f"{where} shows the picture with no text of its words under it")
            elif twinned["state"] == "no-picture":
                note("not-on-page", f"{where} does not show {target.name}")
            for lead in twinned["longLeads"]:
                note("lead-too-long", f"{lead!r} is {len(lead)} characters, over the {text_module.longest_lead(cards)} a setup "
                                      "card shows unwrapped")
        findings.sort(key=lambda f: ORDER.index(f["kind"]))
        previewed = preview / target.name
        result.append({"card": card["name"], "layout": layout, "title": card.get("headline") or card.get("title"),
                       "file": target.relative_to(cards.root).as_posix(), "drawn": drawn,
                       "stale": any(f["kind"] not in HINTS for f in findings), "findings": findings,
                       "preview": str(previewed) if previewed.is_file() else None,
                       "text": ({"wanted": twinned["wanted"], "onPage": twinned["onPage"], "state": twinned["state"]}
                                if twinned else None)})
    orphans = sorted(p.name for p in folder.glob("*") if p.suffix in PICTURES and p.name not in named) if folder.is_dir() else []
    for name in orphans:
        result.append({"card": None, "layout": None, "title": None, "file": (folder / name).relative_to(cards.root).as_posix(),
                       "drawn": None, "stale": True,
                       "findings": [{"kind": "no-card", "detail": f"no card in the list is named {Path(name).stem}"}],
                       "preview": None, "text": None})
    return {"list": cards.name, "changelog": cards.spec.get("changelog"), "cards": result, "typedFigures": typed,
            "untrackedWords": untracked}


def accept_list(root, listing, only=None):
    """Put a list's previewed pictures in place (1.249.0), with their records: every chosen one is checked first, and nothing is
    copied unless all of them still match their card's words and sources and are the pictures their records name.

    The text twin of each grid and facts card put in place is written under its picture on the page too (1.252.0), so the
    picture and its words change together.

    Returns {accepted: one entry per picture put in place, text: what was written on the page, or None with no page}. Raises
    CardError naming what does not match."""
    cards = cards_module.Cards(root, listing)
    preview = cards_module.preview_folder(cards.root, cards.listing)
    folder = cards.listing.parent / cards.spec.get("folder", "images")
    by_name = {card["name"]: card for card in cards.spec["cards"]}
    unknown = [name for name in (only or []) if name not in by_name]
    if unknown:
        raise cards_module.CardError(f"no card in {cards.name} is named {', '.join(unknown)}")
    chosen, problems = [], []
    for name in (only or list(by_name)):
        card = by_name[name]
        picture = preview / (name + (".png" if card["layout"] in cards_module.SHARP else ".jpg"))
        record = picture.with_suffix(".record.md")
        if not picture.is_file() or not record.is_file():
            if only:
                problems.append(f"{name} has no preview: draw it with --preview first")
            continue
        said = read_record(record)
        lines = dict(said["lines"])
        if lines.pop(picture.name, None) != cards_module.sha(picture):
            problems.append(f"{name}: the preview is not the picture its record names")
        if said["card"] != cards_module.card_hash(card):
            problems.append(f"{name}: its card changed since the preview was drawn")
        for path, digest in lines.items():
            source = cards.root / path
            if not source.is_file() or cards_module.sha(source) != digest:
                problems.append(f"{name}: {path} changed since the preview was drawn")
        chosen.append((name, picture, record))
    if problems:
        raise cards_module.CardError("; ".join(problems) + ". Nothing was put in place: draw the preview again")
    if not chosen:
        raise cards_module.CardError(f"nothing is previewed for {cards.name}: draw it with --preview first")
    twinned = [name for name, _, _ in chosen if by_name[name]["layout"] in text_module.TWINNED]
    page = text_module.page_path(cards)
    limit = text_module.longest_lead(cards)
    too_long = [f"{name}: {lead!r}" for name in twinned for lead in text_module.leads(by_name[name], cards.root)
                if len(lead) > limit] if page.is_file() else []
    if too_long:
        raise cards_module.CardError(f"a bold lead is longer than {limit} characters ({'; '.join(too_long)}), so the text under "
                                     "the picture would wrap on the setup card: shorten it in the card list. Nothing was put in "
                                     "place")
    folder.mkdir(parents=True, exist_ok=True)
    accepted = []
    for name, picture, record in chosen:
        for source in (picture, record):
            shutil.copyfile(source, folder / source.name)
        accepted.append({"card": name, "file": (folder / picture.name).relative_to(cards.root).as_posix(),
                         "sha256": cards_module.sha(folder / picture.name)})
    text = text_module.write(cards.root, cards.listing, twinned) if twinned and page.is_file() else None
    return {"accepted": accepted, "text": text}


def summary(lists):
    pictures = [c for entry in lists for c in entry["cards"]]
    return {"pictures": len(pictures), "stale": sum(1 for c in pictures if c["stale"]),
            "emptyTiles": sum(1 for c in pictures for f in c["findings"] if f["kind"] == "empty-tile"),
            "typedFigures": sum(entry["typedFigures"] for entry in lists),
            "textToWrite": sum(1 for c in pictures for f in c["findings"] if f["kind"] in ("text-differs", "text-missing")),
            "untrackedWords": sum(entry["untrackedWords"] for entry in lists)}
