"""RimWorld's sources for Search (1.214.0, `search_cli`): Defs as patched, the save, and the log, each from the kit's own reader.

- **Defs, as patched**: every Def the game keeps (the Def index's winners, and those the game makes in code), by defName, label and
  description, in the mod that defines it, with the mods whose patches change it. Labels and descriptions come from the
  patched-Defs file a running game wrote (D'thorga Framework's dev setting) where there is one, so they are as the game reads them;
  without it, labels as written and no descriptions, said in the source's words.
- **The save**: the newest save, or the one named: its pawns by name, its things by kind (one row a kind, with how many), its
  factions and its world objects, each in the mod whose Def it is, where the Def index knows.
- **The log**: Player.log's messages, grouped as rimworld-log groups them, in the mod the strongest clue names.
- **Recordings** (1.255.0): every method in each kept `rimworld-perf` recording, by mod (`search.recordings_source`).

The mods' settings are a source no game owns (`search.doc_tables_settings`). Building a source may build the index it reads first
(the Def index takes minutes on a large mod list; the save index a minute on a large save): that is what building ahead is for.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import xml.etree.ElementTree as ET

from ... import cache as derived
from ... import search
from ...search import Entry, Missing, Source
from ...textfile import read_text_shared
from . import defs, patched_defs, paths
from . import log as rimworld_log
from . import save as saves

# The Def type each kind of row in the save is of, for `def:` and for finding its mod.
SAVE_DEF_TYPES = {"thing": "ThingDef", "pawn": "PawnKindDef", "faction": "FactionDef", "world": "WorldObjectDef"}


def sources(options):
    """{source id: Source} of RimWorld's own."""
    environ, settings_file = options.environ, options.settings_file
    game = paths.game_path(None, environ, settings_file)
    install = defs.Install(game, paths.workshop_path(game, None, environ, settings_file),
                           paths.config_path(None, environ, settings_file))
    defs_cache = derived.folder(defs.CACHE_FOLDER, None, environ, settings_file)
    return {search.DATA: _defs_source(install, defs_cache, environ, settings_file),
            search.SAVE: _save_source(options, defs_cache, install),
            search.LOG: _log_source(environ, settings_file, install),
            search.RECORDINGS: _recordings_source(environ, settings_file)}


def _recordings_source(environ, settings_file):
    """The kept performance recordings, where `rimworld-perf record` keeps them."""
    from .perf_cli import CACHE_FOLDER, INDEX_NAME
    return search.recordings_source(derived.folder(CACHE_FOLDER, None, environ, settings_file), INDEX_NAME,
                                    "Make one on the Performance page, or with: rimworld-perf record")


# ---- Defs, as patched ----

def _dump(install, environ, settings_file):
    found = paths.patched_defs_path(None, environ, settings_file, install.config)
    return Path(found) if found and Path(found).is_file() else None


def _defs_source(install, cache, environ, settings_file):
    def stamp():
        try:
            keys = {f"defs_{k}": v for k, v in defs.provenance(install).items()}
        except defs.DefsError as why:
            raise Missing(str(why)) from None
        dump = _dump(install, environ, settings_file)
        keys.update(derived.file_stamp(dump, "dump") if dump else {"dump": "none"})
        return keys

    def rows(progress):
        progress("Reading every active mod's Defs (minutes, the first time)")
        index, _ = defs.ensure(install, cache)
        dump = _dump(install, environ, settings_file)
        patched = {}
        if dump is not None:
            progress("Reading the Defs as the game patched them")
            patched_index, _ = patched_defs.ensure(dump, cache)
            with closing(derived.open_read_only(patched_index)) as conn:
                for def_type, def_name, xml in conn.execute(
                        "SELECT def_type, def_name, xml FROM pdef WHERE def_name IS NOT NULL AND abstract = 0"):
                    patched[(def_type, def_name)] = _label_and_description(xml)
        progress("Indexing the Defs")
        with closing(derived.open_read_only(index)) as conn:
            changed_by = {}
            for def_type, def_name, mod in conn.execute(
                    "SELECT DISTINCT p.def_type, p.def_name, COALESCE(m.name, m.listed_id) FROM patch_def p "
                    "JOIN mod m ON m.position = p.mod_position"):
                changed_by.setdefault((def_type, def_name), []).append(mod)
            numbers = {package: number for package, number in conn.execute(
                "SELECT package_id, workshop_id FROM mod WHERE workshop_id IS NOT NULL")}
            seen = set()
            for def_type, def_name, label, mod, package, implied in conn.execute(
                    "SELECT def_type, def_name, label, COALESCE(mod_name, ''), COALESCE(package_id, ''), implied FROM def_view "
                    "WHERE wins = 1 AND def_name IS NOT NULL ORDER BY mod_position, id"):
                key = (def_type, def_name)
                seen.add(key)
                shown_label, description = patched.get(key, (label or "", ""))
                yield Entry(name=def_name, label=shown_label or label or "", description=description, group=mod,
                            mods=tuple(m for m in changed_by.get(key, ()) if m != mod), package=package,
                            workshop=numbers.get(package, ""), kind=def_type,
                            def_type=def_type, target={"kind": "def", "name": def_name, "type": def_type,
                                                       "patched": dump is not None})
        for (def_type, def_name), (label, description) in patched.items():
            if (def_type, def_name) not in seen:      # a Def a patch added, which no file of a mod defines
                adders = changed_by.get((def_type, def_name), [])
                yield Entry(name=def_name, label=label, description=description, group=adders[0] if adders else "",
                            mods=tuple(adders[1:]), kind=def_type, def_type=def_type,
                            target={"kind": "def", "name": def_name, "type": def_type, "patched": True})

    return Source(search.DATA, "Defs, as patched",
                  "the Def index of the active mods, and the patched-Defs file a running game wrote, where there is one",
                  stamp, rows)


def _label_and_description(xml):
    try:
        element = ET.fromstring(xml)
    except ET.ParseError:
        return "", ""
    return (element.findtext("label") or "").strip(), " ".join((element.findtext("description") or "").split())


# ---- The save ----

def _def_mods(defs_cache):
    """{(Def type, defName): (mod name, package ID, label)} from the Def index as it stands, when there is one; never built here."""
    index = defs.index_path(defs_cache)
    if not index.is_file():
        return {}
    try:
        with closing(derived.open_read_only(index)) as conn:
            return {(t, n): (m or "", p or "", label or "") for t, n, m, p, label in conn.execute(
                "SELECT def_type, def_name, mod_name, package_id, label FROM def_view WHERE wins = 1 AND def_name IS NOT NULL")}
    except sqlite3.Error:
        return {}


def _save_source(options, defs_cache, install):
    environ, settings_file = options.environ, options.settings_file

    def found():
        try:
            return saves.find_save(paths.saves_path(None, environ, settings_file), options.save)
        except saves.SaveError as why:
            raise Missing(str(why)) from None

    def stamp():
        save = found()
        keys = {"save": save.name, **derived.file_stamp(save, "save")}
        index = defs.index_path(defs_cache)
        keys.update(derived.file_stamp(index, "defs") if index.is_file() else {"defs": "none"})
        return keys

    def rows(progress):
        save = found()
        progress(f"Reading {save.stem} (a minute on a large save, the first time)")
        index, _ = saves.ensure(save, derived.folder(saves.CACHE_FOLDER, None, environ, settings_file), None, environ)
        mods = _def_mods(defs_cache)
        name = save.stem

        def owner(kind, def_name):
            return mods.get((SAVE_DEF_TYPES[kind], def_name), ("", "", ""))

        progress("Indexing the save")
        with closing(derived.open_read_only(index)) as conn:
            for thing_id, pawn, kind_def, race, faction, place in conn.execute(
                    "SELECT thing_id, name, kind_def, race, faction_name, place FROM pawn_view ORDER BY id"):
                mod, package, label = owner("pawn", kind_def)
                yield Entry(name=pawn or thing_id, label=label or kind_def or "",
                            description=" · ".join(p for p in (race, faction, place) if p), group=mod, package=package,
                            kind="Pawn", def_type=SAVE_DEF_TYPES["pawn"],
                            target={"kind": "save", "save": name, "thing": thing_id})
            for def_name, count, stuff in conn.execute(
                    "SELECT t.def, COUNT(*), GROUP_CONCAT(DISTINCT t.stuff) FROM thing t LEFT JOIN pawn p ON p.id = t.id "
                    "WHERE p.id IS NULL GROUP BY t.def ORDER BY t.def"):
                mod, package, label = owner("thing", def_name)
                made = f", made of {', '.join(sorted(stuff.split(','))[:6])}" if stuff else ""
                yield Entry(name=def_name, label=label, description=f"{count:,} in the save{made}", group=mod,
                            package=package, kind="Things", def_type=SAVE_DEF_TYPES["thing"],
                            target={"kind": "save", "save": name, "search": def_name})
            for faction, def_name in conn.execute("SELECT name, def FROM faction ORDER BY load_id"):
                mod, package, label = owner("faction", def_name)
                yield Entry(name=faction or def_name, label=label or def_name or "", group=mod, package=package,
                            kind="Faction", def_type=SAVE_DEF_TYPES["faction"],
                            target={"kind": "save", "save": name, "search": faction or def_name})
            for place, def_name, tile in conn.execute("SELECT name, def, tile FROM world_object ORDER BY object_id"):
                mod, package, label = owner("world", def_name)
                yield Entry(name=place or label or def_name, label=label or def_name or "",
                            description=f"on tile {tile}" if tile is not None else "", group=mod, package=package,
                            kind="World object", def_type=SAVE_DEF_TYPES["world"],
                            target={"kind": "save", "save": name, "search": place or def_name})

    return Source(search.SAVE, "The save", "the newest save, or the one chosen on Game files, through the save index", stamp,
                  rows)


# ---- The log ----

def _log_source(environ, settings_file, install):
    def found():
        log = paths.logs_path(None, environ, settings_file) / paths.LOG_NAME
        if not log.is_file():
            raise Missing(f"No {paths.LOG_NAME} was found: RimWorld writes one each time it runs.")
        return log

    def stamp():
        return derived.file_stamp(found(), "log")

    def rows(progress):
        from ...logs.triage import group
        from .mods import ModIndex, default_roots
        log = found()
        progress("Reading the installed mods, to name them in the log")
        index = ModIndex.scan(default_roots(install.game, install.workshop))
        progress(f"Reading {log.name}")
        parsed = rimworld_log.parse(read_text_shared(log), log.name)
        if index.mods:
            index.annotate(parsed.entries)
        yield from search.log_entries(group(parsed.entries))

    return Source(search.LOG, "The log", "Player.log, the log of the game's last run", stamp, rows)
