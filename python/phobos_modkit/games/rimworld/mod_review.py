"""RimWorld's part of mod-review (1.216.0; Defs, 1.217.0): the Harmony patches of each mod under review, switched on or off, and the methods it
patches that a mod of the person's own patches too.

Each mod's assemblies are the ones the game would load with the active list plus that mod (its LoadFolders.xml read so), and they are
read through their metadata by the kit's .NET reader, never loaded. A reviewed mod's prefix that may skip the original is the one to
read first: on a method ours patches, it may stop our patch from running.
"""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import xml.etree.ElementTree as ET

from . import patches
from .loading import bare_id

MAX_SHARED = 200     # methods listed for one mod (agent default)


def _target(patch):
    return (patch.get("targetType") or "", patch.get("targetMember") or "")


def harmony(adapter, reviewed, active_ids, ours, environ=None, run=subprocess.run):
    """({mod key: {"assemblies", "patches", "skipping", "shared": [...], "error"}}, notes). `reviewed` and `ours` are mod-list
    Mods; `active_ids` the active list's ids. Raises patches.PatchesError when the reader cannot be built."""
    active = {adapter.key(i) for i in active_ids}
    owner = {}
    for mod in list(reviewed) + list(ours):
        for key, files in adapter.assemblies_of([mod], active | {adapter.key(mod.id)}).items():
            for path in files:
                if Path(path).stem.lower() in patches.SHARED_ASSEMBLIES:
                    continue
                owner.setdefault(path, key)
    if not owner:
        return {}, []
    tool = patches.ensure_reader(environ, run)
    records = patches.read_assemblies(tool, sorted(owner), run)
    our_keys = {adapter.key(m.id) for m in ours}
    names = {adapter.key(m.id): m.name for m in list(reviewed) + list(ours)}
    by_target = {}
    errors = {}
    found = {}
    for record in records:
        key = owner.get(record.get("path"))
        if key is None:
            continue
        if record.get("error"):
            errors.setdefault(key, record["error"])
        for patch in record.get("patches", []):
            patch["mod"] = key
            if key in our_keys and all(_target(patch)):
                by_target.setdefault(_target(patch), []).append(patch)
            found.setdefault(key, []).append(patch)
    result = {}
    for mod in reviewed:
        key = adapter.key(mod.id)
        own = found.get(key, [])
        shared = []
        for patch in own:
            theirs = by_target.get(_target(patch))
            if not theirs or not all(_target(patch)):
                continue
            shared.append({"target": ".".join(_target(patch)), "kind": patch["kind"], "canSkip": bool(patch["canSkip"]),
                           "patch": f"{patch['patchClass']}.{patch['patchMethod']}".strip("."),
                           "ours": sorted({names.get(p["mod"], p["mod"]) for p in theirs})})
        shared.sort(key=lambda s: (not s["canSkip"], s["target"]))
        result[key] = {"assemblies": sum(1 for k in owner.values() if k == key), "patches": len(own),
                       "skipping": sum(1 for p in own if p["kind"] == "prefix" and p["canSkip"]),
                       "shared": shared[:MAX_SHARED], "error": errors.get(key, ""),
                       "types": sorted({p["targetType"] for p in own if p.get("targetType")})[:MAX_TYPES]}
    return result, []


# ---------------------------------------------------------------- Defs (1.217.0)

DEFS_FOLDER = "mod-review-defs"   # the scratch Config folder and its own defs index, in the kit's cache; never the game's
MAX_ROWS = 100                    # clashes or patches listed for one mod (agent default)
MAX_TYPES = 400                   # Harmony target types kept for one mod, for the topic hints (agent default)
CLASS_IN_XML = re.compile(r"""(?:\bClass\s*=\s*["']|<\w*[cC]lass>\s*)([A-Za-z_][\w.+]*)""")


def scratch_config(config, ids, folder):
    """Write a ModsConfig.xml listing `ids` (the active list plus the mods under review) into `folder`, a copy in the kit's
    cache of `config`, the game's own file, which is only read. Rewritten only when its text changes, so the index stays current."""
    root = ET.parse(config).getroot()
    active = root.find("activeMods")
    if active is None:
        active = ET.SubElement(root, "activeMods")
    for li in list(active):
        active.remove(li)
    for listed in ids:
        ET.SubElement(active, "li").text = listed
    text = ET.tostring(root, encoding="unicode")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "ModsConfig.xml"
    if not target.is_file() or target.read_text(encoding="utf-8") != text:
        target.write_text(text, encoding="utf-8")
    return folder


def _positions(conn, ids):
    wanted = {bare_id(i).lower() for i in ids}
    return {p for p, package in conn.execute("SELECT position, package_id FROM mod WHERE installed = 1")
            if (package or "").lower() in wanted}


def _in(column, positions):
    return f"{column} IN ({','.join(str(int(p)) for p in positions) or 'NULL'})"


def _classes(conn, position):
    """Every class name a mod's Defs name (Class="", compClass, thingClass, workerClass and the like)."""
    found = set()
    for folder, load_folder, file in conn.execute(
            "SELECT DISTINCT m.folder, d.load_folder, d.file FROM def d JOIN mod m ON m.position = d.mod_position "
            "WHERE d.mod_position = ? AND d.implied = 0", (position,)):
        path = Path(folder, load_folder, file) if load_folder else Path(folder, file)
        try:
            found |= set(CLASS_IN_XML.findall(path.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
    return found


def _patches_on(conn, by, on):
    """(patching mod, operation, xpath, Def name, Def's mod) for each XML patch of a mod in `by` naming a Def of a mod in `on`."""
    return conn.execute(
        "SELECT DISTINCT p.mod_position, p.operation, p.xpath, t.def_name, d.mod_position FROM patch p "
        "JOIN patch_target t ON t.patch_id = p.id JOIN def d ON d.def_name = t.def_name "
        "AND (p.def_type IS NULL OR p.def_type = '*' OR p.def_type = d.def_type) "
        f"WHERE {_in('p.mod_position', by)} AND {_in('d.mod_position', on)} AND d.implied = 0 "
        "ORDER BY p.mod_position, t.def_name").fetchall()


def topic_hints(topics, def_types, classes, def_names, targets):
    """[{topic, why}]: each topic tag whose Def types, class words, Def-name words or Harmony target words this mod meets."""
    hits = []
    pools = {"classes": [c.lower() for c in classes], "Defs": [n.lower() for n in def_names],
             "patches": [t.lower() for t in targets]}
    for topic, rule in sorted((topics or {}).items()):
        if not isinstance(rule, dict):
            continue
        why = []
        types = sorted(set(rule.get("defTypes") or []) & set(def_types))
        if types:
            why.append("Defs of " + ", ".join(types[:5]))
        for label, key in (("classes", "classes"), ("Defs", "words"), ("patches", "harmony")):
            met = sorted({w for w in rule.get(key) or [] if any(w.lower() in item for item in pools[label])})
            if met:
                why.append(f"{label} naming " + ", ".join(met[:5]))
        if why:
            hits.append({"topic": topic, "why": "; ".join(why)})
    return hits


def defs(adapter, reviewed, active_ids, ours, environ=None, settings=None, repo=None, dump=None, targets=None, newest=0):
    """({mod key: {...}}, notes): steps 3 to 5 of the review for each mod under review, from a defs index of the active list plus
    every reviewed mod, built from a scratch ModsConfig.xml in the kit's cache (the game's own is only read).

    Per mod: its Defs and XML patches; the Defs it defines that a mod of the person's own defines too, and whether it wins; its
    patches on their Defs, and theirs on its; how many Defs of mods before it it replaces; with a patched-Defs file, how many of
    its Defs the running game wrote (none: it was off then); with a repository (`repo`), the topic tags its
    `config/mod-review.json` names (`topics`) that the mod meets, the Def types and classes of theirs it names, and whether their
    mods already name it (About.xml or LoadFolders.xml). A hint is a lead to read, never a verdict."""
    from . import defs as index_defs
    from . import patched_defs
    from .archive_cli import tied_mods
    from ...cache import folder as cache_folder

    from .paths import patched_defs_path

    notes = []
    if dump is None:
        dump = patched_defs_path(None, environ, settings, Path(adapter.config).parent)
    active_keys = {adapter.key(i) for i in active_ids}
    listed = list(active_ids) + [adapter.listed_id(m) for m in reviewed if adapter.key(m.id) not in active_keys]
    base = Path(cache_folder(DEFS_FOLDER, None, environ, settings))
    config = scratch_config(adapter.config, listed, base / "Config")
    install = index_defs.Install(adapter.game_folder, adapter.workshop, config)
    index, built = index_defs.ensure(install, base / "index")
    if built is not None:
        notes.append(f"The Defs of {built.mods} mods were read afresh ({built.seconds:.0f} s), the mods under review switched on "
                     "in a copy of the list kept in the tools' cache.")
    patched = None
    if dump and Path(dump).is_file():
        patched, _ = patched_defs.ensure(dump, base / "patched")
        if newest and Path(dump).stat().st_mtime < newest:
            notes.append("The patched-Defs file is older than the newest mod here, so it may not show what that mod changes: "
                         "have the game write it again.")
    elif dump:
        notes.append("No patched-Defs file was found, so whether the running game saw each mod's Defs is not shown.")
    topics, tied, spaces = {}, set(), ()
    if repo:
        try:
            told = json.loads((Path(repo) / "config" / "mod-review.json").read_text(encoding="utf-8"))
            topics = told.get("topics") or {}
            spaces = tuple(f"{n}." for n in told.get("ourNamespaces") or [] if isinstance(n, str) and n)
        except (OSError, ValueError, AttributeError):
            notes.append(f"No topic tags could be read from {Path(repo) / 'config' / 'mod-review.json'}.")
        tied = tied_mods(repo)[1]
    with closing(sqlite3.connect(f"file:{Path(index).as_posix()}?mode=ro", uri=True)) as conn:
        names = {p: n or i for p, i, n in conn.execute("SELECT position, listed_id, name FROM mod")}
        own = _positions(conn, [m.id for m in ours])
        under_review = set().union(*(_positions(conn, [m.id]) for m in reviewed)) if reviewed else set()
        # A Def type is theirs when only their mods (and those under review) define Defs of it; a class, when its namespace
        # starts with one the repository names (`ourNamespaces`).
        our_types = {t for t, in conn.execute(f"SELECT DISTINCT def_type FROM def WHERE {_in('mod_position', own)}")}
        our_types = {t for t in our_types if "." in t} - {t for t, in conn.execute(
            f"SELECT DISTINCT def_type FROM def WHERE NOT {_in('mod_position', own | under_review)}")}
        our_classes = set()
        if spaces:
            for position in own:
                our_classes |= {c for c in _classes(conn, position) if c.startswith(spaces)}
        pdb = sqlite3.connect(f"file:{Path(patched).as_posix()}?mode=ro", uri=True) if patched else None
        try:
            result = {}
            for mod in reviewed:
                key = adapter.key(mod.id)
                found = _positions(conn, [mod.id])
                if not found:
                    result[key] = {"error": "not in the Defs index (its folder could not be read)"}
                    continue
                position = min(found)
                rows = conn.execute("SELECT def_type, def_name FROM def WHERE mod_position = ? AND loads = 1 AND implied = 0",
                                    (position,)).fetchall()
                clashes = [{"type": t, "def": n, "ours": names.get(o, ""), "wins": bool(w)}
                           for t, n, w, o in conn.execute(
                               "SELECT DISTINCT r.def_type, r.def_name, r.wins, o.mod_position FROM def r JOIN def o "
                               "ON o.def_type = r.def_type AND o.def_name = r.def_name "
                               f"WHERE r.mod_position = ? AND r.loads = 1 AND o.loads = 1 AND {_in('o.mod_position', own)} "
                               "ORDER BY r.def_type, r.def_name", (position,))]
                replaces = conn.execute(
                    "SELECT COUNT(DISTINCT r.id) FROM def r JOIN def o ON o.def_type = r.def_type AND o.def_name = r.def_name "
                    "AND o.mod_position < r.mod_position WHERE r.mod_position = ? AND r.loads = 1 AND o.loads = 1",
                    (position,)).fetchone()[0]
                on_ours = [{"operation": op or "", "xpath": x, "def": d, "ours": names.get(o, "")}
                           for _, op, x, d, o in _patches_on(conn, {position}, own)]
                ours_on = [{"operation": op or "", "xpath": x, "def": d, "ours": names.get(p, "")}
                           for p, op, x, d, _ in _patches_on(conn, own, {position})]
                patches = conn.execute("SELECT COUNT(*) FROM patch WHERE mod_position = ?", (position,)).fetchone()[0]
                entry = {"defs": len(rows), "patches": patches, "replaces": replaces, "clashes": clashes[:MAX_ROWS],
                         "patchesOurs": on_ours[:MAX_ROWS], "oursPatch": ours_on[:MAX_ROWS], "error": ""}
                if pdb is not None:
                    pairs = {(t, n) for t, n in rows if n}
                    seen = sum(1 for t, n in pairs if pdb.execute(
                        "SELECT 1 FROM pdef WHERE def_type = ? AND def_name = ? COLLATE NOCASE LIMIT 1", (t, n)).fetchone())
                    entry["patched"] = {"defs": len(pairs), "seen": seen}
                if repo:
                    classes = _classes(conn, position)
                    types = {t for t, _ in rows}
                    entry["topics"] = topic_hints(topics, types, classes, [n for _, n in rows if n],
                                                  (targets or {}).get(key, []))
                    entry["usesOurs"] = sorted({c for c in classes if c in our_classes or c.startswith(spaces or ("\0",))}
                                               | (types & our_types))[:MAX_ROWS]
                    entry["tied"] = bare_id(mod.id).lower() in tied
                result[key] = entry
        finally:
            if pdb is not None:
                pdb.close()
    return result, notes
