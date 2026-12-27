"""rimworld-update-check: the game or mods updated; what does it mean for ours?

    rimworld-update-check --root REPO                     all five answers, for updates the archive kept in the last 7 days
    rimworld-update-check --root REPO --since 2026-11-19T10:00:00Z   for updates kept since a moment (a last session)
    rimworld-update-check --root REPO --only names,xml    some of them

Five answers from one run, for an agent session and for D'thorga Companion's "Since you last played":

  names      does every member our C# names by string still exist in the game and the active mods (rimworld-targets' check)
  temporary  for each patch of ours for another author's fault, did an update change the members that fault lives in? A change
             is a reason to read whether the fault is fixed and the patch can come out; no change means it stays
  updates    how big each update the archive kept in the window was, and the new types it brought: a mod we tie into that
             gains a feature may now do something ours also does
  xml        whether each of our XML patches still finds the Def it names, and, where its xpath is simple, the node inside it,
             in the Defs as the active mods write them
  steam      whether the game's Steam library still has what uploading through the Steam client needs, read from its file
             (steam/library_check.py, 1.275.0): heard of here, after the game updates, rather than on Publish's press

Before temporary and updates compare anything, the archive keeps every build Steam brought since its last snapshot (1.300.0), so
an update nobody had kept yet is still seen; --no-keep leaves the archive as it is. That is all this writes besides the cache.

The repository says what is ours in config/update-check.json: {"ourPackageIds": ["Author.*"], "targets": {"sources": [...],
"assemblies": [...], "typeLookups": [...]}, "temporaryPatches": "config/temporary-patches.json"}. The temporary patches file
lists {"row", "patch", "mod", "file", "members": ["Type.Member"]} under "patches". Once an update to a row's members has been
read, the row may add "reviewed": {"build": "<the start of the newest build's SHA-256, as a row's build shows it>", "on":
"YYYY-MM-DD", "note": "what was found"}: while that build is the newest, the row is reviewed instead of changed. Never writes to the game,
the Workshop folder or the repository.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
import fnmatch
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET

from ... import __version__, cache as derived, pins, reviews
from ...assembly_archive import Archive, ArchiveError, archive_root
from ...code import compare as code_compare, index as code_index
from ...installs import version_tuple
from ...manifest import RUNS
from ...progress import Progress
from ...report import Report, Table, envelope_text, home_redactor, keep, render_markdown
from ...steam import client as steam_client, library_check
from . import archive_cli, defs, loading, patched_defs, paths
from .patches import PatchesError
from .targets_cli import check as check_targets

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
PARTS = ("names", "temporary", "updates", "xml", "steam")
CONFIG = "config/update-check.json"
DEFAULT_DAYS = 7
NEW_TYPES_SHOWN = 12
# An xpath this check can follow: Defs/Type[defName="Name"], then plain steps, each with at most one [child="text"] test.
SIMPLE_XPATH = re.compile(r"""^/?Defs/(?P<type>[\w.*]+)\[defName\s*=\s*(?P<q>["'])(?P<name>[^"']+)(?P=q)\]"""
                          r"""(?P<rest>(?:/[\w.]+(?:\[[\w.]+\s*=\s*(["'])[^"']*\5\])?)*)/?$""")
# Operations whose xpath is a question, not a target: finding nothing is an answer, not a fault.
CONDITIONAL = "PatchOperationConditional"
QUESTIONS = (CONDITIONAL, "PatchOperationTest", "PatchOperationFindMod")
# How much of a build's SHA-256 a temporary row shows, for its "reviewed" note to name.
BUILD_PREFIX = 12
# Operations whose value can make a node an xpath later names.
ADDS = ("PatchOperationAdd", "PatchOperationInsert", "PatchOperationAddModExtension")
# What the XML step says under its bar while it waits or builds (1.277.0).
WAITING_FOR_DEFS = "Waiting for another run to finish reading every active mod's Defs"
BUILDING_DEFS = "Reading every active mod's Defs again, as the game, a mod or the mod list changed"
WAITING_FOR_PATCHED = "Waiting for another run to finish reading the patched-Defs file"
BUILDING_PATCHED = "Reading the patched-Defs file the game last wrote"


class UpdateCheckError(RuntimeError):
    pass


# ---- the repository's configuration ----

def read_config(root, name=CONFIG):
    """The repository's update-check settings, or defaults when it has none."""
    path = Path(root) / name
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise UpdateCheckError(f"{path} is not valid JSON: {error}") from error


def read_temporary(root, config):
    """The temporary patches the repository lists, or [] with none."""
    name = config.get("temporaryPatches")
    if not name:
        return []
    path = Path(root) / name
    try:
        entries = json.loads(path.read_text(encoding="utf-8")).get("patches", [])
    except (OSError, ValueError) as error:
        raise UpdateCheckError(f"Cannot read the temporary patches list {path}: {error}") from error
    for entry in entries:
        if not entry.get("file") or not entry.get("members"):
            raise UpdateCheckError(f"{path}: row {entry.get('row', '?')} needs a file and its members.")
    return entries


def window_start(since, days, now):
    """The archive's "YYYY-MM-DD HH:MM" (UTC) from which an update counts."""
    if since:
        try:
            moment = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError as error:
            raise UpdateCheckError(f"--since {since!r} is not an ISO date and time.") from error
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
    else:
        moment = now - timedelta(days=days)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")


# ---- the archive: what an update changed ----

def chains(archive):
    """{(owner, file): [versions, oldest first]}."""
    found = defaultdict(list)
    for version in archive.versions():
        found[(version.owner, version.file)].append(version)
    return found


def _day(version):
    """When a build was kept, without the archive's own "UTC"."""
    return (version.seen_at or "").removesuffix(" UTC")


def baseline(chain, since):
    """The build to compare the newest against: the last one kept before the window, so two updates inside it both count; the
    oldest kept when every build is inside it."""
    before = [v for v in chain[:-1] if (v.seen_at or "") < since]
    return before[-1] if before else chain[0]


def _when(version):
    return version.version or version.seen_at


def _reviewed_for(reviewed, newer):
    """Whether a row's "reviewed" note is for this build: its "build" begins the build's SHA-256."""
    build = ((reviewed or {}).get("build") or "").strip().lower()
    return bool(build) and (newer.sha256 or "").lower().startswith(build)


def _kept_builds(entry, versions_by_file):
    """(the builds kept of a temporary row's file, oldest first; the mods the archive has that file from). A row's packageId, when
    it gives one, decides which mod's file it is, else its mod's name: a name changes when its author renames the mod."""
    file, mod, package = entry["file"].lower(), (entry.get("mod") or "").lower(), entry.get("packageId")
    builds, holders = [], []
    for (owner, name), chain in versions_by_file.items():
        if name.lower() != file:
            continue
        title = chain[-1].owner_name or owner
        holders.append({"mod": title, "packageId": owner})
        if loading.bare_id(owner) == loading.bare_id(package) if package else not mod or title.lower() == mod:
            builds.extend(chain)
    return sorted(builds, key=lambda v: (v.seen_at or "", v.id)), sorted(holders, key=lambda h: (h["mod"].lower(), h["packageId"]))


def _not_found(entry, holders):
    """Why a temporary row matched nothing in the archive, and what the archive has instead."""
    if not holders:
        return (f"never compared: the archive keeps no {entry['file']} from any mod. Check the row's file, and that its mod is "
                "active and one ours name")
    wanted = f"package ID {entry['packageId']}" if entry.get("packageId") else f'"{entry.get("mod", "")}"'
    names = ", ".join(f'"{h["mod"]}" ({h["packageId"]})' for h in holders)
    # The archive's own names come first: a table cuts a long cell at its end.
    return f"never compared: {entry['file']} is kept from {names}, not from {wanted}. Correct the row's mod or packageId"


def _patterns(members):
    """The wildcards that find the members a row names, by full name: inside any namespace, and in none (a type outside every
    namespace was never found before, so a row naming one always read as unchanged)."""
    return [p for m in members for p in (f"*.{m.lower()}", f"*.{m.lower()}(*", m.lower(), f"{m.lower()}(*")]


def absent_members(members, sources):
    """The members a row names that none of these builds declares: misspelt, or gone since an earlier update."""
    wanted = code_compare._wanted(_patterns(members))
    held = [item for source in sources for item in source.items if wanted(item)]
    return [m for m in members if not any(map(code_compare._wanted(_patterns([m])), held))]


def temporary_rows(entries, versions_by_file, since, compare, marks=None, absent=None):
    """[{row, patch, mod, file, status, members, detail, build}] for each listed patch. `compare(older, newer, patterns)` gives
    (changes, removed, added) for the members named: an added member counts as a change (a fix can be a new constructor).
    A row whose "reviewed" note names the newest build is `reviewed`, with no compare: someone read that update already. The note
    is the repository's own, else the owner's mark (`marks`: {row: note}, from the `reviews` command; 1.137.0), and `reviewedBy`
    says which. A row that matches no archived file is `not-found`, and `archiveHas` lists the mods the archive has that file from
    (1.337.0): six rows naming renamed mods had read as one-build, and an author's fix went unseen for 18 days.
    `absent(older, newer, members)` gives the members in neither build, kept as `missingMembers`: with nothing else changed the row
    is `not-found` too, as nothing can be said of a member that was not there to compare."""
    rows = []
    for entry in entries:
        chain, holders = _kept_builds(entry, versions_by_file)
        row = {"row": entry.get("row"), "patch": entry.get("patch", ""), "mod": entry.get("mod", ""), "file": entry["file"],
               "members": list(entry["members"])}
        if entry.get("packageId"):
            row["packageId"] = entry["packageId"]
        if not chain:
            rows.append({**row, "status": "not-found", "archiveHas": holders, "detail": _not_found(entry, holders)})
            continue
        if len(chain) < 2:
            rows.append({**row, "status": "one-build", "detail": "only one build kept, so nothing to compare yet"})
            continue
        newer = chain[-1]
        if (newer.seen_at or "") < since:
            rows.append({**row, "status": "no-update", "detail": f"no update in the window; last kept {_day(newer)} UTC"})
            continue
        own, marked = entry.get("reviewed"), (marks or {}).get(str(entry.get("row")))
        # From the last build before the window, or from a later one someone has read already.
        older = baseline(chain, since)
        for read in chain[chain.index(older):-1]:
            if _reviewed_for(own, read) or _reviewed_for(marked, read):
                older = read
        when = f"{_when(older)} to {_when(newer)}"
        row["build"] = (newer.sha256 or "")[:BUILD_PREFIX]
        seen = own if _reviewed_for(own, newer) else marked if _reviewed_for(marked, newer) else None
        if seen:
            rows.append({**row, "status": "reviewed", "reviewedBy": "repository" if seen is own else "owner",
                         "detail": f"the update of {when} was read on {seen.get('on', 'an unrecorded day')}"
                                   + (f": {seen['note']}" if seen.get("note") else "")
                                   + "; the patch stays until a newer build"})
            continue
        changes, removed, added = compare(older, newer, _patterns(entry["members"]))
        missing = absent(older, newer, entry["members"]) if absent else []
        unseen = ""
        if missing:
            row["missingMembers"] = missing
            unseen = (f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} in neither build of {when}: misspelt, or gone "
                      "since an earlier update. Correct the row's members")
        names = sorted({_member(c.right.full) for c in changes} | {_member(i.full) for i in added})
        gone = sorted({_member(i.full) for i in removed})
        if gone:
            rows.append({**row, "status": "removed", "changed": names, "removed": gone,
                         "detail": f"{', '.join(gone)} removed in {when}: the patch cannot reach it" + (f"; {unseen}" if unseen else "")})
        elif names:
            rows.append({**row, "status": "changed", "changed": names,
                         "detail": f"{', '.join(names)} changed in {when}: read whether the fault is fixed"
                                   + (f"; {unseen}" if unseen else "")})
        elif missing:
            rows.append({**row, "status": "not-found", "archiveHas": holders, "detail": unseen})
        else:
            rows.append({**row, "status": "unchanged", "detail": f"untouched by the update of {when}: the patch stays"})
    return rows


def _member(full):
    parts = full.split("(")[0].split(".")
    return ".".join(parts[-2:])


def update_rows(versions_by_file, since, compare_all, shown=NEW_TYPES_SHOWN):
    """[{mod, file, versions, added, removed, signatures, bodies, newTypes}] for each file updated in the window, largest first.
    `compare_all(older, newer)` gives (changes, removed, added)."""
    rows = []
    for (owner, file), chain in sorted(versions_by_file.items()):
        if len(chain) < 2 or (chain[-1].seen_at or "") < since:
            continue
        older, newer = baseline(chain, since), chain[-1]
        changes, removed, added = compare_all(older, newer)
        types = [i for i in code_compare._not_inside(added) if i.kind in code_compare.CONTAINER_KINDS]
        rows.append({"mod": newer.owner_name or owner, "file": file, "versions": f"{_when(older)} to {_when(newer)}",
                     "keptAt": newer.seen_at, "added": len(added), "removed": len(removed),
                     "signatures": sum(1 for c in changes if c.signature),
                     "bodies": sum(1 for c in changes if not c.signature),
                     "newTypes": [i.full.split(".")[-1] for i in types[:shown]], "newTypeCount": len(types)})
    rows.sort(key=lambda r: (-(r["added"] + r["removed"] + r["signatures"] + r["bodies"]), r["mod"].lower(), r["file"]))
    return rows


def _archive_comparer(decompiled, code_cache, find_tool):
    """(compare(archive, older, newer, patterns), absent(archive, older, newer, members)) over the archive's builds, decompiled
    once each and cached."""
    built = {}

    def side(archive, version):
        if version.sha256 not in built:
            folder, _ = code_compare.decompile(archive.extract(version), decompiled, find_tool)
            corpus = code_index.Corpus(f"{version.file}@{version.sha256[:8]}", folder)
            index, _ = code_index.ensure(corpus, code_cache, False)
            built[version.sha256] = code_compare.Source(corpus, index)
        return built[version.sha256]

    def compare(archive, older, newer, patterns=()):
        return code_compare.compare(side(archive, older), side(archive, newer), patterns)

    def absent(archive, older, newer, members):
        return absent_members(members, (side(archive, older), side(archive, newer)))

    return compare, absent


def keep_new_builds(archive, root, game, workshop, config, now):
    """Keep what changed since the last snapshot, before anything is compared (1.300.0): {watched, kept: [{mod, file, first}]}, or
    {error} when it could not, so the check still answers from what was kept and says what it may miss."""
    try:
        found, _, results = archive_cli.keep_builds(archive, root, game, workshop, config,
                                                    now.astimezone(timezone.utc).strftime(archive_cli.STAMP))
    except (ArchiveError, derived.CacheError, PatchesError, OSError, sqlite3.Error, ET.ParseError) as error:
        return {"error": str(error)}
    return {"watched": len(found), "kept": [{"mod": source.owner_name, "file": Path(source.path).name, "first": status == "first"}
                                            for source, status in results if status != "same"]}


# ---- our XML patches against the Defs as written ----

def _parse_file(path, cache):
    if path not in cache:
        try:
            cache[path] = [e for e in ET.parse(path).getroot() if isinstance(e.tag, str)]
        except (OSError, ET.ParseError):
            cache[path] = None
    return cache[path]


def _rest_found(rest, elements):
    """Whether the steps after the Def find a node in any of its definitions, as an ElementTree path."""
    path = "." + rest.rstrip("/")
    return any(element is not None and element.find(path) is not None for element in elements)


def patch_added_defs(conn, parsed):
    """{defName: mod name} for every Def a patch adds whole (an Add whose xpath is Defs itself), which the Def index, reading
    Defs folders only, cannot see."""
    found = {}
    rows = conn.execute("SELECT DISTINCT m.folder, p.load_folder, p.file, m.name FROM patch p JOIN mod m ON m.position = "
                        "p.mod_position WHERE trim(p.xpath, '/ ') = 'Defs'").fetchall()
    for folder, load_folder, file, mod_name in rows:
        path = Path(folder) / load_folder / file if load_folder else Path(folder) / file
        if path not in parsed:
            try:
                parsed[path] = ET.parse(path).getroot()
            except (OSError, ET.ParseError):
                parsed[path] = None
        root = parsed[path]
        if root is None:
            continue
        for element in root.iter():
            xpath = element.find("xpath")
            if xpath is None or (xpath.text or "").strip().strip("/ ") != "Defs":
                continue
            for value in element.findall("value"):
                for added in value:
                    name = added.findtext("defName")
                    if name:
                        found.setdefault(name.strip(), mod_name)
    return found


def _steps(rest):
    return [step for step in (rest or "").strip("/").split("/") if step]


def _patch_root(path, cache):
    key = ("patch", path)
    if key not in cache:
        try:
            cache[key] = ET.parse(path).getroot()
        except (OSError, ET.ParseError):
            cache[key] = None
    return cache[key]


def _added_by(earlier, name, rest, parsed):
    """The file of the first earlier patch whose value plainly adds the node `rest` to the Def `name`, or None.
    `earlier` is (operation, xpath, load folder, file, mod folder) for each earlier patch naming the Def, in load order. An Add
    puts its value under its target, an Insert beside it (so under its parent), and an AddModExtension under the Def's
    modExtensions, making that node when it is missing. A Conditional's nomatch Add counts: it adds the node only when it is not
    there already, so the node is there either way."""
    want = _steps(rest)
    for operation, xpath, load_folder, file, mod_folder in earlier:
        kind = (operation or "").split(".")[-1]
        if kind not in ADDS:
            continue
        simple = SIMPLE_XPATH.match(xpath)
        if not simple or simple.group("name") != name:
            continue
        have = _steps(simple.group("rest"))
        if kind == "PatchOperationInsert":
            if not have:
                continue
            have = have[:-1]
        if len(want) <= len(have) or want[:len(have)] != have:
            continue
        root = _patch_root(Path(mod_folder) / load_folder / file if load_folder else Path(mod_folder) / file, parsed)
        if root is None:
            continue
        for element in root.iter():
            if (element.get("Class") or "").split(".")[-1] != kind or (element.findtext("xpath") or "").strip() != xpath:
                continue
            for value in element.findall("value"):
                holder = ET.Element("holder")
                if kind == "PatchOperationAddModExtension":
                    ET.SubElement(holder, "modExtensions").extend(list(value))
                else:
                    holder.extend(list(value))
                if holder.find("./" + "/".join(want[len(have):])) is not None:
                    return f"{load_folder}/{file}".lstrip("/")
    return None


def _added_late(conn, name, position, pid, rest, parsed, inactive):
    """{mod, file} of the first patch loading after patch `pid` (of the mod at `position`) whose value adds the node `rest` to
    the Def `name`, when no patch before it does; else None. The order is the index's, which follows the game build's
    (loading.file_order): a game update that changes it can put a patch after the one that needed its node."""
    def rows(after):
        where = ("p.mod_position > ? OR (p.mod_position = ? AND p.id > ?)" if after else
                 "p.mod_position < ? OR (p.mod_position = ? AND p.id < ?)")
        return [r for r in conn.execute(
            "SELECT p.operation, p.xpath, p.load_folder, p.file, m.folder, p.find_mods, p.may_require, m.name FROM patch p "
            "JOIN patch_target t ON t.patch_id = p.id JOIN mod m ON m.position = p.mod_position WHERE t.def_name = ? AND ("
            + where + ") ORDER BY p.mod_position, p.id", (name, position, position, pid)).fetchall()
            if r[4] and not inactive(r[5], r[6])]

    if _added_by([r[:5] for r in rows(False)], name, rest, parsed):
        return None
    for row in rows(True):
        file = _added_by([row[:5]], name, rest, parsed)
        if file:
            return {"mod": row[7], "file": file}
    return None


def _answered_both_ways(root, kind, xpath):
    """Whether every `kind` operation at `xpath` in this patch file runs only once a Conditional has found that node, and the
    Conditional says what to do without it. Such an operation never runs on a missing node, and the nomatch branch, which has rows of
    its own, does the work instead. A Conditional with no nomatch does not count: without the node it quietly does nothing."""
    if root is None:
        return False

    def same(element):
        return ((element.get("Class") or "").split(".")[-1] == kind
                and (element.findtext("xpath") or "").strip().strip("/") == target)

    target = xpath.strip().strip("/")
    answered = set()
    for element in root.iter():
        match = element.find("match")
        if (element.get("Class") or "").split(".")[-1] != CONDITIONAL or match is None or element.find("nomatch") is None:
            continue
        question = (element.findtext("xpath") or "").strip().strip("/")
        if question == target or question.startswith(target + "/"):
            answered.update(e for e in match.iter() if same(e))
    return bool(answered) and all(e in answered for e in root.iter() if same(e))


def _patched_has(patched, name, def_type, rest):
    """Whether the patched-Defs file (every patch applied) holds the node: True, False, or None when it lacks the Def."""
    found = patched.execute("SELECT def_type, xml FROM pdef WHERE def_name = ? COLLATE NOCASE", (name,)).fetchall()
    if def_type and "*" not in def_type:
        found = [f for f in found if f[0] == def_type or f[0].split(".")[-1] == def_type.split(".")[-1]]
    if not found:
        return None
    return _rest_found(rest, [ET.fromstring(xml) for _, xml in found])


def xml_rows(conn, ours, patched=None):
    """{checked, skipped: {why: count}, rows: [{mod, file, operation, xpath, def, status, detail, definedBy}]} for our patches.
    Status: missing (no active mod defines the Def), node-missing (the Def, but not the node), loads-late (only a patch that
    loads after this one adds the node, named by `addedLate` and `addedLateBy`: in the game this one finds nothing, even though
    the patched-Defs file shows the node), patched (not in the Def as written, but there once every patch has run, by the
    patched-Defs file `patched`), found (with `addedBy` when an earlier patch's value adds the node, or when the patch asks
    first and its nomatch does the work without it), made (the game makes the Def in code, so only its name is checked)."""
    active_names = {r[0] for r in conn.execute("SELECT name FROM mod WHERE installed = 1") if r[0]}
    active_ids = {r[0].lower() for r in conn.execute("SELECT package_id FROM mod WHERE installed = 1") if r[0]}
    patches = conn.execute("SELECT p.id, p.mod_position, p.operation, p.xpath, p.def_type, p.find_mods, p.may_require, "
                           "p.load_folder, p.file, m.name, m.package_id FROM patch p JOIN mod m ON m.position = p.mod_position "
                           "ORDER BY p.mod_position, p.id").fetchall()
    targets = defaultdict(list)
    for patch_id, name in conn.execute("SELECT patch_id, def_name FROM patch_target"):
        targets[patch_id].append(name)
    patterns = [p.lower() for p in ours]
    skipped, rows, checked, parsed = defaultdict(int), [], 0, {}
    added_by_patch = patch_added_defs(conn, {})

    def inactive(find_mods, may_require):
        return bool((find_mods and any(name.strip() not in active_names for name in find_mods.split(", ")))
                    or (may_require and any(i.strip().lower() not in active_ids for i in may_require.split(","))))

    for pid, position, operation, xpath, def_type, find_mods, may_require, load_folder, file, mod_name, package_id in patches:
        if not package_id or not any(fnmatch.fnmatchcase(package_id.lower(), p) for p in patterns):
            continue
        where = f"{load_folder}/{file}".lstrip("/")
        if (operation or "").endswith(QUESTIONS):
            skipped["a question (Conditional, Test, FindMod): finding nothing is an answer"] += 1
            continue
        if inactive(find_mods, may_require):
            skipped["for a mod that is not active"] += 1
            continue
        names = targets.get(pid, [])
        if not names:
            skipped["names no Def by defName"] += 1
            continue
        simple = SIMPLE_XPATH.match(xpath)
        for name in names:
            checked += 1
            query = ("SELECT d.def_type, d.implied, d.load_folder, d.file, d.element_index, m.folder, m.name FROM def d "
                     "JOIN mod m ON m.position = d.mod_position WHERE d.def_name = ? AND d.loads = 1")
            found = conn.execute(query, (name,)).fetchall()
            if def_type and "*" not in def_type:
                found = [f for f in found if f[0] == def_type or f[0].split(".")[-1] == def_type.split(".")[-1]]
            row = {"mod": mod_name, "file": where, "operation": (operation or "").split(".")[-1], "xpath": xpath, "def": name,
                   "definedBy": sorted({f[6] for f in found if f[6]})}
            if not found and name in added_by_patch:
                rows.append({**row, "status": "found", "definedBy": [added_by_patch[name]],
                             "detail": f"a patch of {added_by_patch[name]} adds this Def; only its name is checked"})
                continue
            if not found:
                rows.append({**row, "status": "missing", "detail": "no active mod defines this Def, in its Defs or by a patch"})
                continue
            if any(f[1] for f in found):
                rows.append({**row, "status": "made", "detail": "the game makes this Def in code; only its name is checked"})
                continue
            if not simple or not simple.group("rest").strip("/"):
                rows.append({**row, "status": "found", "detail": "the Def exists" + ("" if simple else
                                                                                       "; the xpath is past this check")})
                continue
            elements = []
            for _, _, folder, def_file, index, mod_folder, _ in found:
                path = Path(mod_folder) / folder / def_file if folder else Path(mod_folder) / def_file
                all_elements = _parse_file(path, parsed)
                elements.append(all_elements[index] if all_elements and index < len(all_elements) else None)
            if _rest_found(simple.group("rest"), elements):
                rows.append({**row, "status": "found", "detail": "the Def and the node exist"})
                continue
            folder = conn.execute("SELECT folder FROM mod WHERE position = ?", (position,)).fetchone()[0]
            if folder and _answered_both_ways(_patch_root(Path(folder) / where, parsed), row["operation"], xpath):
                rows.append({**row, "status": "found", "detail": "not there, and the patch asks first and has another way for that "
                                                                 "(its Conditional's nomatch)"})
                continue
            late = _added_late(conn, name, position, pid, simple.group("rest"), parsed, inactive)
            if late:
                rows.append({**row, "status": "loads-late", "addedLate": late["file"], "addedLateBy": late["mod"],
                             "detail": f"not in the Def as written; a patch that loads after this one adds it ({late['mod']}, "
                                       f"{late['file']}), so this one finds nothing when it runs"})
                continue
            once_patched = _patched_has(patched, name, def_type, simple.group("rest")) if patched is not None else None
            if once_patched:
                rows.append({**row, "status": "patched", "detail": "not in the Def as written, but there once every patch has "
                                                                   "run (the patched-Defs file)"})
                continue
            earlier_rows = conn.execute("SELECT p.operation, p.xpath, p.load_folder, p.file, m.folder, p.find_mods, "
                                        "p.may_require FROM patch p JOIN patch_target t ON t.patch_id = p.id JOIN mod m ON "
                                        "m.position = p.mod_position WHERE t.def_name = ? AND (p.mod_position < ? OR "
                                        "(p.mod_position = ? AND p.id < ?)) ORDER BY p.mod_position, p.id",
                                        (name, position, position, pid)).fetchall()
            earlier = len(earlier_rows)
            adder = _added_by([r[:5] for r in earlier_rows if r[4] and not inactive(r[5], r[6])], name,
                              simple.group("rest"), parsed)
            if adder:
                rows.append({**row, "status": "found", "addedBy": adder,
                             "detail": f"not in the Def as written; an earlier patch adds it ({adder})"})
                continue
            rows.append({**row, "status": "node-missing", "earlierPatches": earlier,
                         "detail": f"the Def exists but not {simple.group('rest').strip('/')} in it as written"
                                   + (f"; {earlier} earlier {'patch names' if earlier == 1 else 'patches name'} this Def and may add it"
                                      if earlier else "; no earlier patch names this Def")
                                   + ("; not in the patched-Defs file either" if once_patched is False else "")})
    order = {"missing": 0, "node-missing": 1, "loads-late": 2, "patched": 3, "made": 4, "found": 5}
    rows.sort(key=lambda r: (order[r["status"]], r["mod"].lower(), r["file"], r["def"]))
    return {"checked": checked, "skipped": dict(sorted(skipped.items())), "rows": rows}


# ---- the command ----

def _parser():
    p = argparse.ArgumentParser(prog="rimworld-update-check", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("--root", default=".", help="the repository holding our C#, our mods and config/update-check.json")
    p.add_argument("--only", help="some of " + ", ".join(PARTS) + ", by commas (default: all five)")
    p.add_argument("--since", help="count updates the archive kept since this moment (ISO, UTC unless it says otherwise)")
    p.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"without --since: the last N days (default {DEFAULT_DAYS})")
    p.add_argument("--game", help="the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam's default)")
    p.add_argument("--workshop", help="the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game)")
    p.add_argument("--config", help="the folder holding ModsConfig.xml (else RIMWORLD_CONFIG_PATH, settings, default)")
    p.add_argument("--archive", help="the assembly archive (else PHOBOS_ASSEMBLY_ARCHIVE, the settings file, the default)")
    p.add_argument("--no-keep", action="store_true", help="compare only what the archive already holds, without keeping new builds first")
    p.add_argument("--decompiler", help="ilspycmd (else PHOBOS_MODKIT_ILSPYCMD, ilspycmdPath in the settings file, the PATH)")
    p.add_argument("--cache", help="the kit's cache folder")
    p.add_argument("--settings", help="a JSON settings file")
    p.add_argument("--top", type=int, default=25, help="rows per table (default 25)")
    p.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    p.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _parts(text):
    if not text:
        return PARTS
    chosen = tuple(p.strip() for p in text.split(",") if p.strip())
    unknown = [p for p in chosen if p not in PARTS]
    if unknown:
        raise UpdateCheckError(f"--only: {', '.join(unknown)} is not one of {', '.join(PARTS)}.")
    return chosen


def names_section(report, data, scan, findings, files):
    failing = [f for f in findings if f.fails]
    found = [f for f in findings if f.status in ("ok", "inherited")]
    unread = [f for f in findings if f.status == "type-missing"]
    data["names"] = {"found": len(found), "failing": [{"where": f"{f.file}:{f.line}", "target": f.label, "status": f.status,
                                                       "detail": f.detail or ""} for f in failing],
                     "notChecked": len(unread), "atRunTime": len(scan.unresolved), "assemblies": len(files)}
    summary = (f"{len(found)} of {len(found) + len(failing)} still found; {len(unread)} not checked (an optional mod not "
               f"active); {len(scan.unresolved)} worked out at run time.")
    if failing:
        report.section("Our patches' targets: some no longer match", summary,
                       Table(["Where", "Target", "Problem"], [[f"{f.file}:{f.line}", f.label, f.status + (": " + f.detail
                                                                                                         if f.detail else "")]
                                                               for f in failing]))
    else:
        report.section("Our patches' targets: every one found", summary)


def temporary_section(report, data, rows, top):
    data["temporary"] = rows
    if not rows:
        report.section("Temporary patches", "None listed (config/update-check.json names no temporaryPatches file).")
        return
    lost = [r for r in rows if r["status"] == "not-found"]
    act = [r for r in rows if r["status"] in ("changed", "removed")]
    read = sum(1 for r in rows if r["status"] == "reviewed")
    checked = f"the other {len(rows) - len(lost)}" if lost else str(len(rows))
    lead = ("" if len(lost) == len(rows) else
            f"{len(act)} of {checked} touched by an update: **read whether the fault is fixed** before taking a patch out."
            if act else f"None of {checked} touched by an update in the window: every one stays."
            if not read else f"None of {checked} waits to be read: every one stays.")
    if lost:
        which = ", ".join(str(r["patch"] or r["file"]) if r["row"] is None else str(r["row"]) for r in lost)
        # In the report's own lead too: a row nothing was compared for must not pass for one that is fine (1.337.0).
        report.lines.append(f"**{len(lost)} of {len(rows)} temporary patches could not be checked** ({which}): the archive has no "
                            "such file from the mod the row names, or the file no such member, so an update to it goes unseen "
                            "until the row is corrected.")
        lead = f"**{len(lost)} of {len(rows)} not checked**, listed first (not-found). {lead}".rstrip()
    if read:
        lead += f" {read} {'was' if read == 1 else 'were'} touched by an update already read (reviewed)."
    report.section("Temporary patches", lead, Table(["Row", "Patch", "Mod", "Status", "What"],
                                                    [[str(r["row"]), r["patch"], r["mod"], r["status"], r["detail"]]
                                                     for r in lost + [r for r in rows if r not in lost]][:top], len(rows)))


def kept_line(report, data, result):
    """What the archive kept before the comparing, or why it could not."""
    data["archive"] = result
    if result.get("error"):
        report.lines.append(f"**The newest builds could not be kept first, so an update since the last snapshot may be missing "
                            f"below**: {result['error']}")
        return
    kept = result["kept"]
    changed = sum(1 for k in kept if not k["first"])
    report.lines.append(f"Kept in the archive before comparing: {changed} changed and {len(kept) - changed} new to it, of "
                        f"{result['watched']} files watched." if kept else
                        f"The archive already held the newest build of all {result['watched']} files watched.")


def updates_section(report, data, rows, top):
    data["updates"] = rows
    if not rows:
        report.section("Updates kept in the window", "None: the archive kept no update in the window.")
        return
    report.section("Updates kept in the window", "Largest first. A mod we tie into that gains a feature may now do something "
                   "ours does too: read its new types before relying on our own.",
                   Table(["Mod", "File", "Versions", "Added", "Removed", "New signatures", "New bodies", "New types"],
                         [[r["mod"], r["file"], r["versions"], r["added"], r["removed"], r["signatures"], r["bodies"],
                           ", ".join(r["newTypes"]) + (f" and {r['newTypeCount'] - len(r['newTypes'])} more"
                                                       if r["newTypeCount"] > len(r["newTypes"]) else "")]
                          for r in rows][:top], len(rows)))


def xml_section(report, data, result, top):
    data["xml"] = result
    rows = result["rows"]
    problems = [r for r in rows if r["status"] in ("missing", "node-missing", "loads-late")]
    lead = (f"{result['checked']} Def names checked in our patches; {len(problems)} find nothing as the mods write them."
            if problems else f"{result['checked']} Def names checked in our patches; every one found.")
    patched = sum(1 for r in rows if r["status"] == "patched")
    late = sum(1 for r in rows if r["status"] == "loads-late")
    if late:
        lead += (f" **{late} {'needs a node' if late == 1 else 'need nodes'} that only a later patch adds**: the game runs "
                 f"{'it' if late == 1 else 'them'} too soon, and {'it finds' if late == 1 else 'they find'} nothing.")
    added = sum(1 for r in rows if r.get("addedBy"))
    if added:
        lead += (f" {added} of them {'is' if added == 1 else 'are'} not in the Def as written, but an earlier patch's value adds"
                 f" {'it' if added == 1 else 'them'}.")
    if result.get("patchedDefs"):
        lead += (f" The patched-Defs file (written {result['patchedDefs']} UTC) confirms {patched} more once every patch has run"
                 + (": **it was written before the window began, so it may miss what changed since**." if
                    result.get("patchedDefsStale") else " (the game writes the file again only when asked)."))
    else:
        lead += " No patched-Defs file was found to confirm rows against."
    if result.get("patchedDefsHow") and (result.get("patchedDefsStale") or not result.get("patchedDefs")):
        lead += f" To write it again: {result['patchedDefsHow']}"
    skipped = "; ".join(f"{count} {why}" for why, count in result["skipped"].items())
    blocks = [lead] + ([f"Not checked: {skipped}."] if skipped else [])
    if problems:
        blocks.append(Table(["Mod", "File", "Def", "Status", "What"],
                            [[r["mod"], r["file"], r["def"], r["status"], r["detail"]] for r in problems][:top], len(problems)))
    report.section("Our XML patches", *blocks)


def steam_section(report, data, result, since):
    """The game's Steam library, as an upload through the Steam client would meet it (1.275.0)."""
    if result.get("changed"):
        result["changedInWindow"] = result["changed"] >= since[:16].replace("T", " ")
    data["steam"] = result
    titles = {"ok": "Steam library: ready for uploads", "newer": "Steam library: newer than uploads were checked with",
              "none": "Steam library: Publish through the Steam client will stop",
              "missing": "Steam library: Publish through the Steam client will stop",
              "absent": "Steam library: not found"}
    lead = result["detail"]
    if result.get("changedInWindow"):
        lead = f"The game's Steam library changed on {result['changed']} UTC, in the window. " + lead
    blocks = [lead]
    if result.get("offered"):
        blocks.append(Table(["Interface", "The library offers", "Uploads use", "Checked with"],
                            [[family, ", ".join(f"v{n:03d}" for n in numbers) or "none",
                              f"v{result['chosen'][family]:03d}" if result["chosen"][family] else "none",
                              f"v{result['readWith'][family]:03d}"] for family, numbers in result["offered"].items()]))
    report.section(titles[result["status"]], *blocks)


def build_report(args, parts, config, environ, settings_file, now, progress, run=None):
    report, data = Report("rimworld-update-check"), {"since": None, "parts": list(parts)}
    since = window_start(args.since, args.days, now)
    data["since"] = since
    report.lines.append(f"Updates counted from {since} UTC. Assemblies are read as metadata or decompiled, never run.")
    # 1.137.0: D'thorga Companion ran the check with its own, older kit, so a fix the repository had already pinned was missing.
    pinned = pins.repository_kit(args.root)
    runs, pins_version = version_tuple(__version__), version_tuple(pinned)
    data["kit"] = {"runs": __version__, "repositoryPins": pinned, "older": bool(runs and pins_version and runs < pins_version)}
    if data["kit"]["older"]:
        report.lines.append(f"**This check ran with tool kit {__version__}, older than the {pinned} the repository pins**, so it "
                            "may lack fixes the repository already has: run the repository's own copy, or update the program "
                            "that ran it.")
    game = paths.game_path(args.game, environ, settings_file)
    workshop = paths.workshop_path(game, args.workshop, environ, settings_file)
    mods_config = paths.config_path(args.config, environ, settings_file)
    step, total = 0, len(parts)
    if "names" in parts:
        step += 1
        progress("Checking our patches' targets", step, total)
        targets = config.get("targets", {})
        scan, findings, files, _ = check_targets(args.root, targets.get("sources"), targets.get("assemblies"),
                                                 targets.get("typeLookups"), game, workshop, mods_config, environ, run)
        names_section(report, data, scan, findings, files)
    if "temporary" in parts or "updates" in parts:
        archive = Archive(archive_root(args.archive, environ, settings_file))
        decompiled = derived.folder(code_compare.CACHE_FOLDER, args.cache, environ, settings_file)
        code_cache = derived.folder(code_index.CACHE_FOLDER, args.cache, environ, settings_file)
        comparer, absent = _archive_comparer(decompiled, code_cache,
                                             lambda: code_compare._find_decompiler(args.decompiler, environ, settings_file))
        # 1.300.0: on 22 Dec 2026 this said every patch stays while nine tied mods' new builds had not been kept, so none was compared.
        if not args.no_keep:
            progress("Keeping the newest builds", step, total)
            kept_line(report, data, keep_new_builds(archive, args.root, game, workshop, mods_config, now))
        versions = chains(archive)
        if "temporary" in parts:
            step += 1
            progress("Reading the temporary patches' faults", step, total)

            def members(older, newer, patterns):
                changes, removed, added, *_ = comparer(archive, older, newer, patterns)
                return changes, removed, added
            marks = reviews.marks(args.root, reviews.TEMPORARY_PATCH, environ)
            temporary_section(report, data, temporary_rows(read_temporary(args.root, config), versions, since, members, marks,
                                                           lambda *asked: absent(archive, *asked)), args.top)
        if "updates" in parts:
            step += 1
            progress("Measuring each update", step, total)

            def whole(older, newer):
                changes, removed, added, *_ = comparer(archive, older, newer)
                return changes, removed, added
            updates_section(report, data, update_rows(versions, since, whole), args.top)
    if "xml" in parts:
        step += 1
        progress("Checking our XML patches", step, total)
        install = defs.Install(game, workshop, mods_config)
        # 1.277.0: said under the bar, which otherwise sat still for minutes while another run built the index (the owner's
        # screen note of 17 Dec 2026, "This seems to have stalled?").
        index, _ = defs.ensure(install, derived.folder(defs.CACHE_FOLDER, args.cache, environ, settings_file),
                               waiting=lambda: progress(detail=WAITING_FOR_DEFS),
                               building=lambda: progress(detail=BUILDING_DEFS))
        dump = paths.patched_defs_path(None, environ, settings_file, mods_config)
        patched_index = None
        if dump and Path(dump).is_file():
            patched_index, _ = patched_defs.ensure(dump, derived.folder(defs.CACHE_FOLDER, args.cache, environ, settings_file),
                                                   waiting=lambda: progress(detail=WAITING_FOR_PATCHED),
                                                   building=lambda: progress(detail=BUILDING_PATCHED))
        with closing(derived.open_read_only(index)) as conn:
            if patched_index:
                with closing(derived.open_read_only(patched_index)) as patched:
                    result = xml_rows(conn, config.get("ourPackageIds") or [], patched)
            else:
                result = xml_rows(conn, config.get("ourPackageIds") or [])
        if dump and Path(dump).is_file():
            written = datetime.fromtimestamp(Path(dump).stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M")
            result["patchedDefs"] = written
            # 1.137.0: written before the window began, it cannot hold what was patched since (the C-17's 8-day-old file).
            result["patchedDefsStale"] = written < since
        if config.get("patchedDefsHow"):
            result["patchedDefsHow"] = " ".join(str(config["patchedDefsHow"]).split())
        xml_section(report, data, result, args.top)
        report.lines.append("XML patches are checked against the Defs as written, then against what earlier patches add: a "
                            "node an earlier patch adds only by a path past the simple form still reads as missing, so read the "
                            "row before acting on it. Earlier and later follow the order the installed game reads files in, which "
                            "1.7.5041 changed: load folders from the last listed to the first, and in each, files fewer folders "
                            "deep first.")
    if "steam" in parts:
        step += 1
        progress("Reading the game's Steam library", step, total)
        steam_section(report, data, library_check.check(steam_client.library_path(game) if game else None), since)
    report.lines.append("A pass says names and nodes still exist, not that anything works in play; it is not a test in game.")
    return report, data


def main(argv=None, settings_file=None, environ=None, out=None, run=None, now=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    settings_file = args.settings or settings_file
    redact = keep if args.no_redact else home_redactor()
    code, data = EXIT_OK, None
    try:
        parts = _parts(args.only)
        config = read_config(args.root)
        report, data = build_report(args, parts, config, environ, settings_file, now or datetime.now(timezone.utc),
                                    Progress(environ), run)
    except (UpdateCheckError, PatchesError, ArchiveError, code_index.CodeError, defs.DefsError, patched_defs.PatchedError) as error:
        report, code = Report("rimworld-update-check: error", [str(error)]), EXIT_FAILED
    print(envelope_text("rimworld-update-check", report, redact, data) if args.json else render_markdown(report, redact),
          file=out)
    return code


# It runs ilspycmd on archived builds it has not decompiled yet, so a program runs it on a person's press, as the archive's
# compare; it needs a repository (--root), so it has no question of its own for a page of reports to offer.
MANIFEST = {"game": "rimworld", "parser": _parser, "effect": RUNS, "surface": "update-check",
            "note": "Runs ilspycmd on archived assemblies and the kit's assembly reader, reading them, never loading them. Keeps new "
                    "builds in the assembly archive first, never writing to the game or Workshop."}
