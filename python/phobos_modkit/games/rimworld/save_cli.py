"""rimworld-save: answer questions about a RimWorld save from an index, without reading the 300 MB file.

    python -m phobos_modkit rimworld-save                          summary of the newest save
    python -m phobos_modkit rimworld-save pawns --faction player   the colony's pawns
    python -m phobos_modkit rimworld-save things --def "Chunk*" --list
    python -m phobos_modkit rimworld-save hediffs --pawn Abbeson
    python -m phobos_modkit rimworld-save find ChunkA8061017       one thing and what holds it
    python -m phobos_modkit rimworld-save thing VVE_Dirtbike30494987 --path "*Phobos*"   everything one thing saved
    python -m phobos_modkit rimworld-save schema --under savegame/game/maps/li --depth 1
    python -m phobos_modkit rimworld-save parts                       what fills the save, by size
    python -m phobos_modkit rimworld-save parts --under savegame/game/maps/li/things   one part, a level deeper
    python -m phobos_modkit rimworld-save mods --mod "Dubs Bad Hygiene"   one mod's kinds, by size
    python -m phobos_modkit rimworld-save grid --map 0                every grid layer of a map, counted
    python -m phobos_modkit rimworld-save grid --kind gas --render    one layer, with a text picture
    python -m phobos_modkit rimworld-save grid --at 120,85            every layer at one cell, and what stands there
    python -m phobos_modkit rimworld-save world --faction "Example*"   one faction's settlements and sites
    python -m phobos_modkit rimworld-save components --class "*Wars*"  a mod's saved state, value by value
    python -m phobos_modkit rimworld-save planet --near "Red Brook"   world-map pollution, patch by patch and around one place
    python -m phobos_modkit rimworld-save planet --near 1234 --history "Autosave-*"   when it arrived, save by save
    python -m phobos_modkit rimworld-save terrain --near "Red Brook"  how high the land stands, at your places and around one
    python -m phobos_modkit rimworld-save atlas                       the whole world map, for a program to draw
    python -m phobos_modkit rimworld-save climate                     how crops would have grown at each town, quadrum by quadrum
    python -m phobos_modkit rimworld-save diff Autosave-3             what changed since another save
    python -m phobos_modkit rimworld-save mood                        where the colony's mood suffers, and who may break
    python -m phobos_modkit rimworld-save mood --pawn Annie           one pawn's remembered events and needs
    python -m phobos_modkit rimworld-save checks --checks config/checks.json   wrong states a repository's rules name
    python -m phobos_modkit rimworld-save places --history "PG*"     closed rooms and resting places followed save by save
    python -m phobos_modkit rimworld-save plans                      plans of attack afoot, and what each side knows
    python -m phobos_modkit rimworld-save lists waits                any list a repository's mods keep, by its name in their file
    python -m phobos_modkit rimworld-save works                      what is built in stages, what it waits for, and what wears
    python -m phobos_modkit rimworld-save sql "SELECT def, COUNT(*) FROM thing GROUP BY def"

The first question about a save indexes a frozen copy of it (about a second and a half for 300 MB with the
xml-index program built); later questions reuse the index until the save changes. The save is only ever read.
Options go after the report's name.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import fnmatch
from pathlib import Path
import sqlite3
import sys

from ... import cache as derived
from ...native import ToolMissing, build_tools
from ...progress import Progress
from ...report import Fact, envelope_text, home_redactor, keep, render_markdown
from . import def_lookup
from . import defs as def_index
from . import grids
from . import mood_file as mood_files
from . import mood_reports
from . import patched_defs
from . import paths
from . import perf
from . import save_mods
from . import save_parts
from ... import xml_parts
from . import atlas
from . import climate_reports
from . import game_art
from . import planet
from . import planet_reports
from . import terrain_reports
from . import save as saves
from . import save_diff
from . import save_maps
from . import save_reports as reports
from . import save_checks
from . import save_places
from . import save_lists
from . import save_plans
from . import save_works
from . import save_thing
from ... import bill_tree
from ... import checks as check_engine
from ...manifest import READS

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
REPORTS = ("summary", "index", "schema", "things", "pawns", "hediffs", "find", "thing", "search", "mods", "parts", "world", "components", "grid", "planet", "terrain",
           "climate", "atlas", "mood", "diff", "checks", "places", "plans", "works", "lists", "sql")


def _parser():
    common = argparse.ArgumentParser(add_help=False)
    c = common.add_argument_group("which save and where")
    c.add_argument("--save", help="a save's name (PG2) or path (default: the newest save)")
    c.add_argument("--saves", help="the Saves folder (else RIMWORLD_SAVES_PATH, the settings file, the default)")
    c.add_argument("--index", help="read this index file directly; no save needed")
    c.add_argument("--cache", help="where indexes are kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder)")
    c.add_argument("--indexer", help="the xml-index program (else PHOBOS_XML_INDEX, this kit's release build)")
    c.add_argument("--build-indexer", action="store_true", help="build xml-index with cargo first")
    c.add_argument("--rebuild", action="store_true", help="index the save again even if the index is current")
    c.add_argument("--settings", help="a JSON settings file with rimworldSavesPath and modkitCachePath")
    o = common.add_argument_group("output")
    o.add_argument("--top", type=int, default=30, help="rows per table (default 30)")
    o.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    o.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")

    p = argparse.ArgumentParser(prog="rimworld-save", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", metavar="report")
    sub.add_parser("summary", parents=[common], help="game, maps, where things are, the colony, commonest things")
    sub.add_parser("index", parents=[common], help="index the save again now and say what the index holds")
    s = sub.add_parser("schema", parents=[common], help="element paths in the save, with counts")
    s.add_argument("--under", default="", help="only paths below this one, e.g. savegame/game/maps/li")
    s.add_argument("--depth", type=int, help="levels to show (default 3 from the root, 2 below --under)")
    t = sub.add_parser("things", parents=[common], help="things by def, or a list of them")
    t.add_argument("--def", dest="def_", help="def name; * and ? are wildcards")
    t.add_argument("--class", dest="cls", help="thing class, e.g. Pawn or *Building*")
    t.add_argument("--map", type=int, help="map position (0 is the first map)")
    t.add_argument("--place", help="map, world pawn, dead world pawn, mothballed world pawn, world object, elsewhere")
    held = t.add_mutually_exclusive_group()
    held.add_argument("--held", dest="held", action="store_const", const=True, help="only things another holds")
    held.add_argument("--loose", dest="held", action="store_const", const=False, help="only things nothing holds")
    t.add_argument("--list", action="store_true", help="one row per thing instead of counts by def")
    w = sub.add_parser("pawns", parents=[common], help="pawns with their faction, place and health")
    w.add_argument("--faction", help="player, or a faction's name or def")
    w.add_argument("--name", help="a pawn's name or ID")
    w.add_argument("--kind", help="pawn kind or race def")
    w.add_argument("--place", help="as for things")
    h = sub.add_parser("hediffs", parents=[common], help="hediffs by def, or one pawn's")
    h.add_argument("--pawn", help="a pawn's name or ID")
    h.add_argument("--def", dest="def_", help="hediff def; * and ? are wildcards")
    mo = sub.add_parser("mods", parents=[common], help="what each mod has in the save, and what removing it would lose")
    mo.add_argument("--mod", help="one mod's kinds in full, by its name")
    for option, text in (("--game", "the RimWorld folder, for reading Defs"),
                         ("--workshop", "the Workshop content folder, for reading Defs"),
                         ("--config", "the folder holding ModsConfig.xml, for reading Defs")):
        mo.add_argument(option, help=text)
    mo.add_argument("--no-defs", action="store_true", help="read no Defs: nothing is put down to a mod")
    pa = sub.add_parser("parts", parents=[common], help="what fills the save, by size: its named parts and its paths a level "
                                                       "at a time")
    pa.add_argument("--under", default="", help="list the paths directly below this one (default: the first level with a "
                                                "choice, below savegame/game)")
    se = sub.add_parser("search", parents=[common], help="anything whose ID, kind or name matches: things, people and "
                                                        "animals, kinds, places on the world map, parts of the save")
    se.add_argument("text", help="words or an ID, e.g. Steel or Sophie; * and ? are wildcards")
    f = sub.add_parser("find", parents=[common], help="a thing by its ID, with what holds it")
    f.add_argument("thing_id", help="e.g. ChunkA8061017; * and ? are wildcards")
    th = sub.add_parser("thing", parents=[common], help="one thing's saved data in full: every value its comps and mods "
                                                        "wrote, read from the save")
    th.add_argument("thing_id", help="its ID, e.g. VVE_Dirtbike30494987 (find gives IDs)")
    th.add_argument("--path", help="only values whose path matches, e.g. *Phobos* or *coolant*")
    th.add_argument("--value", help="only values that match, e.g. Faction_12")
    th.add_argument("--held", action="store_true", help="include the things it holds (crew, inventory, apparel)")
    for option, text in (("--game", "the RimWorld folder, for its kind's name and mod"),
                         ("--workshop", "the Workshop content folder, for its kind's name and mod"),
                         ("--config", "the folder holding ModsConfig.xml, for its kind's name and mod")):
        th.add_argument(option, help=text)
    th.add_argument("--no-defs", action="store_true", help="read no Defs: its kind as saved, without its name or mod")
    o = sub.add_parser("world", parents=[common], help="world objects: settlements, sites, caravans, by faction")
    o.add_argument("--def", dest="def_", help="world object def or class, e.g. Settlement; * and ? are wildcards")
    o.add_argument("--faction", help="a faction's name or def")
    o.add_argument("--name", help="a world object's name")
    o.add_argument("--id", type=int, help="one world object's values in full, by its ID")
    k = sub.add_parser("components", parents=[common], help="the game's, world's and maps' components (mods' saved "
                                                           "state) and the values inside them")
    k.add_argument("--class", dest="cls", help="component class, e.g. *RimPacts*; lists its values")
    k.add_argument("--path", help="path inside the component, e.g. spectate/*")
    k.add_argument("--value", help="a value, e.g. Faction_12")
    k.add_argument("--map", type=int, help="map position, for map components")
    g = sub.add_parser("grid", parents=[common], help="a map's grids: terrain, roofs, gas, fog, snow, pollution, "
                                                     "deep resources")
    g.add_argument("--map", type=int, help="map position (default: the map the save was on)")
    g.add_argument("--kind", choices=sorted(grids.KINDS), help="one layer in full")
    g.add_argument("--render", action="store_true", help="with --kind: a text picture of the layer, north up")
    g.add_argument("--gas", choices=[n for n, _ in grids.GAS_TYPES], help="with --kind gas --render: one gas only")
    g.add_argument("--columns", type=int, default=100, help="width of the picture in characters (default 100)")
    g.add_argument("--at", metavar="X,Z", help="every layer at one cell, and the things standing there")
    g.add_argument("--area", metavar="X1,Z1,X2,Z2", help="count only cells inside this rectangle")
    for option, text in (("--game", "the RimWorld folder, for naming terrain and roofs"),
                         ("--workshop", "the Workshop content folder, for naming"),
                         ("--config", "the folder holding ModsConfig.xml, for naming")):
        g.add_argument(option, help=text)
    g.add_argument("--no-names", action="store_true", help="show Defs as numbers; do not read the installed mods")
    l = sub.add_parser("planet", parents=[common], help="pollution on the world map: patch by patch, around a place, "
                                                        "against another save, or across saves")
    l.add_argument("--near", help="a world object's name, or a tile number: rings of tiles around it")
    l.add_argument("--hops", type=int, default=8, help="with --near or --history: tiles out from the place (default 8)")
    l.add_argument("--compare", metavar="SAVE", help="what changed against another save, usually an earlier one")
    l.add_argument("--history", metavar="PATTERN", nargs="?", const="*", help="with --near: every save of this world "
                   "by in-game day, optionally only saves matching a pattern such as Autosave-*")
    te = sub.add_parser("terrain", parents=[common], help="how high the land stands and how rough it is: across the world, "
                                                          "at your places and around one")
    te.add_argument("--near", help="a world object's name, or a tile number: the heights in rings of tiles around it")
    te.add_argument("--hops", type=int, default=8, help="with --near: tiles out from the place (default 8)")
    cl = sub.add_parser("climate", parents=[common], help="how the game's ordinary crop would have grown at each place on "
                        "the world map, quadrum by quadrum since the game began: in the temperatures its tile really had, against "
                        "the season's alone")
    cl.add_argument("--def", dest="def_", default="Settlement", help="world object def or class (default Settlement); * and ? "
                                                                     "are wildcards")
    cl.add_argument("--faction", help="only a faction's places, by its name or def")
    cl.add_argument("--hour", default="12", help="the hour of play each day's one sample is taken at, 0 to 23 (default 12), or "
                                                 "own: each place's own number, so places are spread over the day")
    cl.add_argument("--days", type=int, default=0, help="in the JSON, also each place's newest daily samples, this many: its "
                                                        "temperatures and growth day by day (default none)")
    cl.add_argument("--daily", action="store_true", help="in the JSON, also every day of every quadrum: the season's degrees and "
                                                         "the real ones, a pair a day, so a rule that works by the day (a frost's "
                                                         "harm) can be run over the whole past")
    cl.add_argument("--game", help="the RimWorld folder: the day-to-day weather is worked out with the installed game's own "
                                   "noise table, read from its assembly")
    at = sub.add_parser("atlas", parents=[common], help="the whole world map for a program to draw: biomes, climate, "
                                                        "terrain, pollution, places, roads and rivers")
    for option, text in (("--game", "the RimWorld folder, for naming modded biomes, roads and places"),
                         ("--workshop", "the Workshop content folder, for naming"),
                         ("--config", "the folder holding ModsConfig.xml, for naming")):
        at.add_argument(option, help=text)
    at.add_argument("--no-defs", action="store_true", help="read no Defs: name only the game's own biomes, roads and "
                                                           "rivers")
    md = sub.add_parser("mood", parents=[common], help="where the colony's mood suffers: who may break, what hurts and "
                                                       "helps most, low needs and addictions")
    md.add_argument("--who", choices=mood_reports.WHO, default="all", help="whose mood: all (default), colonists, "
                                                                            "slaves or prisoners")
    md.add_argument("--pawn", help="one pawn's remembered events and needs, by name")
    md.add_argument("--patched-defs", help="the patched-Defs file a running game wrote (else RIMWORLD_PATCHED_DEFS, "
                                           "settings, where D'thorga Framework writes it); used when it exists")
    for option, text in (("--game", "the RimWorld folder, for reading Defs"),
                         ("--workshop", "the Workshop content folder, for reading Defs"),
                         ("--config", "the folder holding ModsConfig.xml, for reading Defs")):
        md.add_argument(option, help=text)
    md.add_argument("--no-defs", action="store_true", help="read no Defs: mood levels and needs only")
    md.add_argument("--mood-file", help="the colony mood file a running game wrote at a save (else RIMWORLD_COLONY_MOOD, "
                                        "settings, where D'thorga Framework writes it); used when it matches the save")
    md.add_argument("--no-mood-file", action="store_true", help="ignore the colony mood file: the save alone")
    d = sub.add_parser("diff", parents=[common], help="what changed between this save and another")
    d.add_argument("other", help="the save to compare with (a name or path), usually an earlier one")
    d.add_argument("--faction", default="player", help="whose pawns and hediffs to compare: player (default), any, "
                                                       "or a faction's name or def")
    d.add_argument("--component", help="compare only components whose class matches, e.g. *RimPacts*")
    ck = sub.add_parser("checks", parents=[common], help="a repository's save checks run over the save: states its rules say "
                                                         "should never be")
    ck.add_argument("--checks", dest="checks_file",
                    help="the check file (default: config/checks.json here, else in RimWorld's repositories on the games list)")
    ck.add_argument("--check", help="only checks whose id matches; * and ? are wildcards")
    for option, text in (("--game", "the RimWorld folder, for a factions check's Defs"),
                         ("--workshop", "the Workshop content folder, for a factions check's Defs"),
                         ("--config", "the folder holding ModsConfig.xml, for a factions check's Defs")):
        ck.add_argument(option, help=text)
    ck.add_argument("--no-defs", action="store_true", help="read no Defs: a factions check then cannot run, and says so")
    pl = sub.add_parser("places", parents=[common], help="places a repository puts away (closed rooms, resting places) followed "
                                                          "through a series of saves: their states, and every thing they held")
    pl.add_argument("--places", dest="places_file",
                    help="the places file (default: config/place-trips.json here, else in RimWorld's repositories on the games list)")
    pl.add_argument("--history", metavar="PATTERN", default="*",
                    help="the saves to follow, by name with * and ? (default every save of the chosen save's world)")
    po = sub.add_parser("plans", parents=[common], help="plans of attack a repository's mods keep, afoot and lately ended, and what "
                                                         "each side knows: since when, how and how sure")
    po.add_argument("--operations", dest="operations_file",
                    help="the operations file (default: config/operations.json here, else in RimWorld's repositories on the games list)")
    wo = sub.add_parser("works", parents=[common], help="what a repository's mods build in stages: each one's stage, its goods and what it "
                                                         "waits for, and what wears and waits for a refit")
    wo.add_argument("--works", dest="works_file",
                    help="the works file (default: config/works.json here, else in RimWorld's repositories on the games list)")
    li = sub.add_parser("lists", parents=[common], help="any list a repository's mods keep, as a table: which there are, or one by name")
    li.add_argument("name", nargs="?", help="the list to show (default: which lists there are, and how many each holds)")
    li.add_argument("--lists", dest="lists_file",
                    help="the lists file (default: config/save-lists.json here, else in RimWorld's repositories on the games list)")
    q = sub.add_parser("sql", parents=[common], help="any read-only SQL query over the index")
    q.add_argument("query", help="one read-only SQL statement, in quotes")
    return p


def _numbers(text, count, option):
    try:
        values = tuple(int(v) for v in text.split(","))
    except ValueError:
        values = ()
    if len(values) != count:
        raise saves.SaveError(f"{option} takes {count} whole numbers separated by commas, such as "
                              + ",".join(str(10 * (i + 1)) for i in range(count)) + ".")
    return values


def _names(args, environ, settings_file):
    """Def names for grids from the Def index of the installed game, or none (with the reason)."""
    if args.no_names:
        return grids.Names(), None
    try:
        game = paths.game_path(args.game, environ, settings_file)
        install = def_index.Install(game, paths.workshop_path(game, args.workshop, environ, settings_file),
                                    paths.config_path(args.config, environ, settings_file))
        index, _ = def_index.ensure(install, derived.folder(def_index.CACHE_FOLDER, args.cache, environ, settings_file))
    except (def_index.DefsError, OSError) as problem:
        return grids.Names(), f"Defs are shown as numbers: the installed mods could not be read ({problem})."
    return grids.Names(derived.open_read_only(index)), None


def _written_defs(args, environ, settings_file):
    """(a read-only connection to the installed mods' Def index, or None; notes)."""
    cache = derived.folder(def_index.CACHE_FOLDER, args.cache, environ, settings_file)
    try:
        game = paths.game_path(args.game, environ, settings_file)
        install = def_index.Install(game, paths.workshop_path(game, args.workshop, environ, settings_file),
                                    paths.config_path(args.config, environ, settings_file))
        index, _ = def_index.ensure(install, cache)
        return derived.open_read_only(index), []
    except (def_index.DefsError, OSError) as problem:
        return None, [f"The installed mods' Defs could not be read ({problem})."]


def _def_source(args, environ, settings_file):
    """Defs for the mood report: (DefSource, connections to close, notes). The patched file wins where it has a Def."""
    if args.no_defs:
        return def_lookup.DefSource(), [], ["No Defs were read (--no-defs): remembered events are not counted."]
    cache = derived.folder(def_index.CACHE_FOLDER, args.cache, environ, settings_file)
    written, notes = _written_defs(args, environ, settings_file)
    patched = None
    conns = [written] if written is not None else []
    dump = paths.patched_defs_path(args.patched_defs, environ, settings_file)
    if dump is not None and dump.is_file():
        try:
            patched_index, _ = patched_defs.ensure(dump, cache)
            patched = derived.open_read_only(patched_index)
            conns.append(patched)
        except (patched_defs.PatchedError, OSError) as problem:
            notes.append(f"The patched-Defs file could not be read ({problem}).")
    return def_lookup.DefSource(written, patched), conns, notes


def _mods(conn, args, environ, settings_file, top):
    """What each mod has in the save (1.158.0), with the installed mods' Defs and assemblies; best effort without them."""
    defs, notes = (None, []) if args.no_defs else _written_defs(args, environ, settings_file)
    assemblies, active = {}, None
    try:
        if defs is not None:
            active = defs.execute("SELECT COUNT(*) FROM mod").fetchone()[0]
            game = paths.game_path(args.game, environ, settings_file)
            assemblies, _ = perf.active_mod_assemblies(game, paths.workshop_path(game, args.workshop, environ, settings_file),
                                                       paths.config_path(args.config, environ, settings_file))
    except Exception:  # noqa: BLE001 - kept state is then put down to no mod, and the report says the rest
        assemblies = {}
    try:
        report = save_mods.mods_report(conn, defs, assemblies, args.mod, top, active)
    finally:
        if defs is not None:
            defs.close()
    report.lines += notes
    return report


def _mood_file(args, environ, settings_file):
    """(the colony mood file or None, a note or None)."""
    if args.no_mood_file:
        return None, None
    try:
        return mood_files.read(paths.colony_mood_path(args.mood_file, environ, settings_file)), None
    except mood_files.MoodFileError as problem:
        return None, str(problem)


def _mood(conn, args, environ, settings_file, top):
    lookup, conns, notes = _def_source(args, environ, settings_file)
    found, note = _mood_file(args, environ, settings_file)
    if note:
        notes.append(note)
    advice = mood_files.Advice()
    try:
        report = (mood_reports.pawn_mood(conn, lookup, args.pawn, top, found, advice) if args.pawn
                  else mood_reports.mood(conn, lookup, args.who, top, found, advice))
    finally:
        for opened in conns:
            opened.close()
    report.lines += notes
    return report


def _atlas(conn, args, environ, settings_file, top):
    cache = derived.folder(planet.CACHE_FOLDER, args.cache, environ, settings_file)
    written, notes = (None, []) if args.no_defs else _written_defs(args, environ, settings_file)
    art = None
    if written is not None:
        try:
            art = game_art.GameArt(paths.game_path(args.game, environ, settings_file),
                                   game_art.mods_from_index(written),
                                   derived.folder(game_art.CACHE_FOLDER, args.cache, environ, settings_file))
        except (OSError, ValueError) as problem:
            notes.append(f"The game's pictures could not be looked for ({problem}).")
    try:
        report = atlas.atlas(conn, cache, written, top, art=art)
    except planet.PlanetError as problem:
        raise saves.SaveError(str(problem)) from None
    finally:
        if written is not None:
            written.close()
    report.lines += notes
    return report


def _planet(conn, args, environ, settings_file, cache, top):
    folder = paths.saves_path(args.saves, environ, settings_file)
    try:
        if args.history is not None:
            if not args.near:
                raise saves.SaveError("--history needs --near, the place to follow.")
            tile, name = planet_reports.find_place(conn, args.near)
            source = saves.find_save(folder, args.save)
            _, seed, _ = planet.read_save(source)
            chosen = [p for p in saves.saves_in(folder) if fnmatch.fnmatch(p.stem.lower(), args.history.lower())]
            return planet_reports.report_history(chosen, tile, name, args.hops, cache, seed, top)
        compare = None
        if args.compare:
            other = saves.find_save(folder, args.compare)
            values = planet.read_save(other)[2]
            if values is None:
                raise saves.SaveError(f"{other.name} holds no planet pollution layer.")
            compare = (values, other.name)
        return planet_reports.report_planet(conn, cache, args.near, args.hops, compare, top)
    except planet.PlanetError as problem:
        raise saves.SaveError(str(problem)) from None


def _checks(conn, args, save, meta, environ=None, settings_file=None):
    """The save checks' report; its findings ride along for the JSON envelope's data."""
    if save is None:
        raise saves.SaveError("Checks read the save itself, which an index read with --index alone does not give. Name the save "
                              "with --save.")
    try:
        chosen, files = check_engine.load_files(check_engine.check_files("rimworld", args.checks_file, environ),
                                                "save", save_checks.KINDS)
    except check_engine.CheckError as problem:
        raise saves.SaveError(str(problem)) from None
    if args.check:
        chosen = [c for c in chosen if fnmatch.fnmatch(c.id.lower(), args.check.lower())]
    faction_types, notes = None, []
    if any(c.kind == "factions" for c in chosen) and not args.no_defs:
        faction_types, notes = _faction_types(args, environ, settings_file)
    results = save_checks.run(conn, save, meta or {}, chosen, faction_types)
    report = check_engine.report("Save checks", results,
                                 caveat="Read from the save, from a frozen copy. A finding is a state the rules say should not "
                                        "happen; it is not an in-game test, and a check can be wrong.")
    report.facts.append(Fact("Checks", ", ".join(files)))
    report.lines += notes
    report.check_data = check_engine.data(results)
    return report


def _places(conn, args, environ=None, settings_file=None):
    """The places' history across saves of the chosen save's world (1.274.0)."""
    try:
        kinds = save_places.load_places(save_places.places_files(args.places_file, environ))
    except save_places.PlacesError as problem:
        raise saves.SaveError(str(problem)) from None
    row = conn.execute("SELECT world_seed FROM game").fetchone()
    folder = paths.saves_path(args.saves, environ, settings_file)
    chosen = save_places.chosen_saves(folder, args.history)
    if not chosen:
        raise saves.SaveError(f"No save in {folder} matches {args.history}.")
    cache = derived.folder(saves.CACHE_FOLDER, args.cache, environ, settings_file)
    return save_places.report(chosen, kinds, cache, args.indexer, environ, row[0] if row else None, args.top)


def _works(conn, args, save, meta, environ=None):
    """What is built in stages in this save, what each waits for, and what wears (1.347.0)."""
    try:
        return save_works.report(conn, save, meta or {}, save_works.works_files(args.works_file, environ), args.top)
    except (bill_tree.BillsError, ValueError) as problem:
        raise saves.SaveError(str(problem)) from None


def _lists(conn, args, save, meta, environ=None):
    """One of the lists a repository's mods keep, or which there are (1.353.0)."""
    try:
        return save_lists.report(conn, save, meta or {}, save_lists.lists_files(args.lists_file, environ), args.name, args.top)
    except (save_lists.ListsError, ValueError) as problem:
        raise saves.SaveError(str(problem)) from None


def _plans(conn, args, save, meta, environ=None):
    """The plans of attack and what each side knows, from this save (1.290.0)."""
    try:
        files = save_plans.operations_files(args.operations_file, environ)
        return save_plans.report(conn, save, meta or {}, save_plans.load_operations(files), args.top)
    except (save_plans.OperationsError, ValueError) as problem:
        raise saves.SaveError(str(problem)) from None


def _faction_types(args, environ, settings_file):
    """({FactionDef name: (mod name, package ID)} from the installed mods' Defs, or None; notes), for a factions check (1.237.0)."""
    defs, notes = _written_defs(args, environ, settings_file)
    if defs is None:
        return None, notes
    try:
        return {name: owner for (_, name), owner in save_mods.owners_of(defs, ["FactionDef"]).items()}, notes
    finally:
        defs.close()


def _report(conn, args, environ=None, settings_file=None, other=None, save=None, meta=None):
    top = args.top
    if args.report == "thing":
        defs, _ = (None, []) if getattr(args, "no_defs", False) else _written_defs(args, environ, settings_file)
        try:
            return save_thing.thing(conn, save, meta or {}, args.thing_id, args.path, args.value, args.held, top, defs)
        except save_thing.ThingError as problem:
            raise saves.SaveError(str(problem)) from None
        finally:
            if defs is not None:
                defs.close()
    if args.report == "search":
        return reports.search(conn, args.text, top)
    if args.report == "mods":
        return _mods(conn, args, environ, settings_file, top)
    if args.report == "parts":
        try:
            return save_parts.parts_report(conn, args.under, top)
        except xml_parts.PartsError as problem:
            raise saves.SaveError(str(problem)) from None
    if args.report == "grid":
        names, note = _names(args, environ, settings_file)
        try:
            report = save_maps.grid(conn, args.map, args.kind, names, args.render,
                                    _numbers(args.at, 2, "--at") if args.at else None,
                                    _numbers(args.area, 4, "--area") if args.area else None,
                                    args.gas, args.columns, top)
        except grids.GridError as problem:
            raise saves.SaveError(str(problem)) from None
        finally:
            if names.conn is not None:
                names.conn.close()
        if note:
            report.lines.append(note)
        return report
    if args.report == "planet":
        cache = derived.folder(planet.CACHE_FOLDER, args.cache, environ, settings_file)
        return _planet(conn, args, environ, settings_file, cache, top)
    if args.report == "terrain":
        cache = derived.folder(planet.CACHE_FOLDER, args.cache, environ, settings_file)
        try:
            return terrain_reports.report_terrain(conn, cache, args.near, args.hops, top)
        except planet.PlanetError as problem:
            raise saves.SaveError(str(problem)) from None
    if args.report == "atlas":
        return _atlas(conn, args, environ, settings_file, top)
    if args.report == "climate":
        if args.hour != "own" and not (args.hour.isdigit() and int(args.hour) < 24):
            raise saves.SaveError("--hour takes 0 to 23, or own.")
        cache = derived.folder(planet.CACHE_FOLDER, args.cache, environ, settings_file)
        try:
            return climate_reports.report_climate(conn, cache, paths.game_path(args.game, environ, settings_file), args.def_,
                                                  args.faction, args.hour, top, days=max(0, args.days),
                                                  every_day=args.daily)
        except planet.PlanetError as problem:
            raise saves.SaveError(str(problem)) from None
    if args.report == "mood":
        return _mood(conn, args, environ, settings_file, top)
    if args.report == "checks":
        return _checks(conn, args, save, meta, environ, settings_file)
    if args.report == "places":
        return _places(conn, args, environ, settings_file)
    if args.report == "plans":
        return _plans(conn, args, save, meta, environ)
    if args.report == "works":
        return _works(conn, args, save, meta, environ)
    if args.report == "lists":
        return _lists(conn, args, save, meta, environ)
    if args.report == "diff":
        other_index, other_name, this_name = other
        return save_diff.diff(conn, Path(other_index).resolve().as_uri() + "?mode=ro", other_name, this_name,
                              args.faction, top, args.component)
    if args.report in ("summary", "index"):
        return reports.summary(conn, top=min(top, 10) if args.report == "summary" else 10)
    if args.report == "schema":
        return reports.schema(conn, args.under, args.depth, top)
    if args.report == "things":
        return reports.things(conn, args.def_, args.cls, args.map, args.place, args.held, args.list, top)
    if args.report == "pawns":
        return reports.pawns(conn, args.faction, args.name, args.kind, args.place, top)
    if args.report == "hediffs":
        return reports.hediffs(conn, args.pawn, args.def_, top)
    if args.report == "find":
        return reports.find(conn, args.thing_id, top)
    if args.report == "world":
        return reports.world(conn, args.def_, args.faction, args.name, top, args.id)
    if args.report == "components":
        return reports.components(conn, args.cls, args.path, args.value, args.map, top)
    return reports.sql(conn, args.query, top)


def main(argv=None, settings_file=None, environ=None, out=None):
    out = out or sys.stdout
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or (argv[0].startswith("-") and argv[0] not in ("-h", "--help")):
        argv.insert(0, "summary")
    args = _parser().parse_args(argv)
    settings_file = args.settings or settings_file
    redact = keep if args.no_redact else home_redactor()
    progress = Progress(environ)

    try:
        if args.build_indexer:
            build_tools()
        built = None
        save = None
        if args.index:
            index = Path(args.index)
            if not index.is_file():
                raise saves.SaveError(f"No index at {index}.")
            source = saves.read_meta(index).get("source", index.name)
            if args.save:
                save = saves.find_save(paths.saves_path(args.saves, environ, settings_file), args.save)
        else:
            progress("Finding the save", 1, 3)
            folder = paths.saves_path(args.saves, environ, settings_file)
            save = saves.find_save(folder, args.save)
            cache = derived.folder(saves.CACHE_FOLDER, args.cache, environ, settings_file)
            progress(f"Reading {save.name}: a save read for the first time takes about a minute", 2, 3)
            index, built = saves.ensure(save, cache, args.indexer, environ, args.rebuild or args.report == "index")
            source = save.name
        other = None
        if args.report == "diff":
            folder = paths.saves_path(args.saves, environ, settings_file)
            other_save = saves.find_save(folder, args.other)
            cache = derived.folder(saves.CACHE_FOLDER, args.cache, environ, settings_file)
            other_index, _ = saves.ensure(other_save, cache, args.indexer, environ, args.rebuild)
            other = (other_index, other_save.name, source)
        progress("Working out the answer", 3, 3)
        with closing(saves.open_read_only(index)) as conn:
            report = _report(conn, args, environ, settings_file, other, save, saves.read_meta(index))
    except (saves.SaveError, ToolMissing) as problem:
        print(redact(str(problem)), file=sys.stderr)
        return EXIT_USAGE
    except sqlite3.Error as problem:
        print(f"The query failed: {problem}", file=sys.stderr)
        return EXIT_FAILED

    # Where the answer came from, as facts a program shows in a strip (1.48.0; it was one long opening sentence). How many of
    # each kind of element the index holds goes in the data, for a program or session that wants it.
    provenance = [Fact("Save", source)]
    if built is not None:
        provenance += [Fact("Read", f"now, from a frozen copy, in {built.seconds:.1f} s"),
                       Fact("Index", f"{built.elements:,} elements")]
    else:
        provenance.append(Fact("Read", "from the index already built; the save has not changed since"))
    report.facts[:0] = provenance
    counts = {} if built is None else {t: n for t, n in built.rows.items() if n and not t.startswith("mod_")}

    if args.json:
        extra = {"save": source, "index": str(index), "built": built is not None, "elements": counts}
        extra.update(getattr(report, "check_data", {}))     # the checks report's findings, for a program
        extra.update(getattr(report, "extra_data", {}))     # a report's own data for a program (1.154.0)
        out.write(envelope_text("rimworld-save", report, redact, extra) + "\n")
    else:
        out.write(render_markdown(report, redact) + "\n")
    return EXIT_OK


CACHE_POLICIES = [saves.CACHE_POLICY]

MANIFEST = {"game": "rimworld", "parser": _parser, "effect": READS,
            "reports": {
    "summary": {"question": "What's in my newest save?"},
    "things": {"question": "What things are in my save?"},
    "schema": {"question": "What parts does my save hold, and how many of each?", "surface": "save"},
    "find": {"question": "Where is a thing in my save, and what holds it?", "surface": "save"},
    "pawns": {"question": "Who is on my maps?"},
    "hediffs": {"question": "What injuries and conditions does everyone have?"},
    "thing": {"question": "What has one thing saved: its comps' and mods' values?", "surface": "save"},
    "search": {"question": "Where is something in my save?", "surface": "save"},
    "mods": {"question": "What has each mod left in my save, how much room does it take, and is it safe to remove?",
             "surface": "save"},
    "parts": {"question": "What fills my save, and which parts are biggest?", "surface": "save"},
    "diff": {"question": "What changed between two of my saves?", "surface": "save"},
    "world": {"question": "What is on the world map?"},
    "components": {"question": "What have mods stored in my save?"},
    "grid": {"question": "What map grids can I look at?"},
    "planet": {"question": "Where is the world map polluted?"},
    "terrain": {"question": "How high do my places stand, and how rough is the land around them?"},
    "atlas": {"question": "What does my world look like?", "surface": "globe"},
    "climate": {"question": "How would crops have grown at each town, quadrum by quadrum?",
                "note": "reads the installed game's assembly for its noise table"},
    "mood": {"question": "Where is my colony's mood suffering?"},
    "checks": {"question": "Is anything in my save in a state it should never be?", "waits": "waiting"},
    "places": {"question": "Has any closed room or resting place lost what it held, save by save?", "waits": "waiting"},
    "plans": {"question": "Which plans of attack are afoot in my save, and what does each side know of the other?", "surface": "plans"},
    "lists": {"question": "What do my mods keep in this list of theirs, such as the letters that wait for something?"},
    "works": {"question": "What is being built in stages in my save, what does it wait for, and what is due a refit?", "surface": "works"},
}}
