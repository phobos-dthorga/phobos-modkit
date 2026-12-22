"""The third-party-sources table of doc-tables: the other authors' mods a repository's mods tie into, the most used first, and
where each one's source, guides and fault reports are (1.305.0).

Game-free. What ties into what comes from the game's `mod_requirements` adapter; where the source is comes from the repository's
source register (config/source-repos.json, which RimWorld's `rimworld-sources` writes). A next game needs those two: an adapter
function, and a register of the same shape, written by a tool or by hand.

A row's "notes" are the writer's own: `source` (a link to source found by hand), `guide`, `report` and `note`.
"""
from __future__ import annotations

import json
from pathlib import Path

REGISTER = "config/source-repos.json"
WORKSHOP = "https://steamcommunity.com/sharedfiles/filedetails/?id="
DOCUMENTS_NOTE = "documents only"
LINKED = ("About.xml", "Workshop page")   # where a candidate is the author's own word, not a search's guess
STATES = (("public", "with public source"), ("shipped", "with source only in the mod's own folder"),
          ("documents", "with a repository of documents only"), ("unconfirmed", "with a linked repository not confirmed as its source"),
          ("none", "with none found"), ("absent", "not installed here"), ("missing", "not looked up yet"))


def uses(read, exclude=()):
    """{package id, lower case: {"needs": {our mods}, "ties": {our mods}}} from [(folder, mod, tie-ins)]. Our own mods, and IDs
    starting with one of `exclude`, are left out; so is a tie-in that waits for a mod's absence. Load order alone is not a use."""
    own = {mod.id.lower() for _, mod, _ in read}
    skip = tuple(e.lower() for e in exclude)
    found = {}

    def add(package_id, kind, name):
        key = package_id.lower()
        if key not in own and not key.startswith(skip or ("\0",)):
            found.setdefault(key, {"needs": set(), "ties": set()})[kind].add(name)

    for _, mod, tie_ins in read:
        for need in mod.needs:
            for package_id in need.ids:
                add(package_id, "needs", mod.name)
        for tie_in in tie_ins:
            for rule, ids in tie_in.conditions:
                for package_id in ids if rule != "none" else ():
                    add(package_id, "ties", mod.name)
    return found


def _repository(address):
    return address.removeprefix("https://github.com/")


def _link(text, address):
    return f"[{text}]({address})"


def state_of(row):
    """(state, the Source cell) of a register row."""
    notes = row.get("notes") or {}
    if notes.get("source"):
        return "public", _link(_repository(notes["source"]), notes["source"]) + " (found by hand)"
    if row.get("confirmed"):
        return "public", _link(_repository(row["repository"]), row["repository"]) + (" (archived)" if row.get("archived") else "")
    linked = [c for c in row.get("candidates") or [] if c.get("found") in LINKED]
    documents = [c for c in linked if (c.get("note") or "").startswith(DOCUMENTS_NOTE)]
    also = "; documents: " + _link(documents[0]["repository"], "https://github.com/" + documents[0]["repository"]) if documents else ""
    if row.get("shipped"):
        return "shipped", "in the mod's own folder" + also
    if documents:
        return "documents", "documents only: " + _link(documents[0]["repository"], "https://github.com/" + documents[0]["repository"])
    if row.get("missing"):
        return "absent" if row["missing"].startswith("not installed") else "missing", row["missing"]
    unsure = [c for c in linked if "no About.xml" in (c.get("note") or "")]
    if unsure:
        return "unconfirmed", "not confirmed: " + _link(unsure[0]["repository"], "https://github.com/" + unsure[0]["repository"])
    return "none", "none found"


def licence_of(row, state):
    if state != "public" or not row.get("confirmed"):
        return "not known"
    return {"": "none stated", "NOASSERTION": "its own: read it"}.get(row.get("licence") or "", row.get("licence"))


def report_place(row):
    """Where to report a fault: by hand, else the confirmed repository's issues when it takes them, else the Workshop page."""
    notes = row.get("notes") or {}
    if notes.get("report"):
        return _link("report", notes["report"])
    if row.get("confirmed") and row.get("issues") and not row.get("archived"):
        return _link("GitHub issues", row["repository"].rstrip("/") + "/issues")
    return _link("Workshop comments", WORKSHOP + row["workshop_id"]) if row.get("workshop_id") else "not known"


def rows_of(found, mods, names=None):
    """(table rows, data, package IDs with no row in the register), the most used first."""
    names = {k.lower(): v for k, v in (names or {}).items()}
    rows, data, unrecorded = [], [], []

    def order(item):
        key, use = item
        return -len(use["needs"] | use["ties"]), -len(use["needs"]), (mods.get(key, {}).get("name") or key).lower()

    for key, use in sorted(found.items(), key=order):
        row = mods.get(key)
        if row is None:
            unrecorded.append(key)
            row = {"missing": "not recorded"}
        name = row.get("name") if row.get("name") and row.get("name") != key else names.get(key, key)
        ours = [f"{m} (needs it)" if m in use["needs"] else m for m in sorted(use["needs"] | use["ties"], key=str.lower)]
        state, source = state_of(row)
        notes = row.get("notes") or {}
        shown = _link(name, WORKSHOP + row["workshop_id"]) if row.get("workshop_id") else name
        extra = "; ".join(filter(None, [_link("guide", notes["guide"]) if notes.get("guide") else "", notes.get("note") or ""]))
        rows.append([shown, len(ours), ", ".join(ours), source, licence_of(row, state), row.get("updated") or "not known",
                     report_place(row), extra or "-"])
        data.append({"packageId": key, "name": name, "ours": ours, "state": state})
    return rows, data, unrecorded


HEADERS = ["Mod", "Used by", "Which of ours", "Its source", "Licence", "Last updated", "Report a fault", "Guides and notes"]


def read_register(root, path=REGISTER):
    """({package id: row}, the day it was last written)."""
    file = Path(root) / path
    if not file.is_file():
        return {}, ""
    data = json.loads(file.read_text(encoding="utf-8"))
    return {k.lower(): v for k, v in data.get("mods", {}).items()}, data.get("updated") or ""


def summary(data, day):
    counts = [(sum(1 for d in data if d["state"] == state), words) for state, words in STATES]
    return f"{len(data)} mods: " + ", ".join(f"{n} {words}" for n, words in counts if n) + "." + (
        f" The sources were last looked up on {day}." if day else "")
