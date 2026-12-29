"""RimWorld save indexes and reports, on the hand-written fixture save in temporary folders.

Tests that need the compiled xml-index program skip when it is not built; CI builds it and sets
PHOBOS_REQUIRE_NATIVE=1, which turns those skips into failures.
"""
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from types import SimpleNamespace

from support import FIXTURES
from phobos_modkit import cache as derived, native
from phobos_modkit.games.rimworld import save as saves
from phobos_modkit.games.rimworld import save_mods
from phobos_modkit.games.rimworld import save_parts
from phobos_modkit import xml_parts
from phobos_modkit.games.rimworld import save_thing
from phobos_modkit.games.rimworld import save_reports as reports
from phobos_modkit.games.rimworld import save_thing
from phobos_modkit.games.rimworld.save_cli import EXIT_OK, EXIT_USAGE, main
from phobos_modkit.report import render_markdown

FIXTURE = FIXTURES / "rimworld" / "Example.rws"
INDEXER = native.tool_path("xml-index")
HAVE_INDEXER = INDEXER.is_file()
if not HAVE_INDEXER and os.environ.get("PHOBOS_REQUIRE_NATIVE") == "1":
    raise RuntimeError(f"PHOBOS_REQUIRE_NATIVE=1 but {INDEXER} is not built")
needs_indexer = unittest.skipUnless(HAVE_INDEXER, "xml-index is not built (cargo build --release)")
# Command tests see no real environment, only the indexer the tests found.
ONLY_INDEXER = {"PHOBOS_XML_INDEX": str(INDEXER)}


class Folders(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saves = Path(self.tmp.name) / "Saves"
        self.cache = Path(self.tmp.name) / "cache"
        self.saves.mkdir()
        self.older = self.saves / "Older.rws"
        shutil.copyfile(FIXTURE, self.older)
        os.utime(self.older, (time.time() - 3600, time.time() - 3600))
        self.save = self.saves / "Example.rws"
        shutil.copyfile(FIXTURE, self.save)

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()


class ChoosingSaves(Folders):
    def test_the_newest_save_by_default_and_any_save_by_name(self):
        self.assertEqual(saves.find_save(self.saves), self.save)
        self.assertEqual(saves.find_save(self.saves, "older"), self.older)
        self.assertEqual(saves.find_save(self.saves, "Older.rws"), self.older)
        self.assertEqual(saves.find_save(self.saves, str(self.older)), self.older)

    def test_missing_saves_say_where_they_looked(self):
        with self.assertRaisesRegex(saves.SaveError, "No save named Nope"):
            saves.find_save(self.saves, "Nope")
        with self.assertRaisesRegex(saves.SaveError, "No saves"):
            saves.find_save(Path(self.tmp.name) / "empty")

    def test_no_index_is_never_current(self):
        self.assertFalse(saves.is_current(self.cache / "Example.sqlite", self.save))


class Patterns(unittest.TestCase):
    def test_underscores_and_percent_signs_are_literal_and_star_and_question_mark_are_wildcards(self):
        self.assertEqual(saves.like("Gun_Revolver"), "Gun\\_Revolver")
        self.assertEqual(saves.like("*Chunk?"), "%Chunk_")
        self.assertEqual(saves.like("50%"), "50\\%")


class Tools(unittest.TestCase):
    def test_a_missing_program_says_how_to_build_it(self):
        with self.assertRaisesRegex(native.ToolMissing, "cargo build --release --locked"):
            native.require_tool("xml-index", explicit=Path(tempfile.gettempdir()) / "no-such-xml-index.exe")

    def test_environment_variable_names_the_program(self):
        self.assertEqual(native.tool_path("xml-index", environ={"PHOBOS_XML_INDEX": "elsewhere"}), Path("elsewhere"))

    def test_a_failed_build_is_reported(self):
        calls = []

        def run(command, cwd):
            calls.append(command)
            return SimpleNamespace(returncode=101)

        with self.assertRaisesRegex(native.ToolMissing, "exit code 101"):
            native.build_tools(environ={"PHOBOS_MODKIT_BUILD": "build-here"}, run=run)
        self.assertEqual(calls[0][:4], ["cargo", "build", "--release", "--locked"])
        self.assertEqual(calls[0][-2:], ["--target-dir", "build-here"])

    def test_builds_go_outside_the_repository(self):
        self.assertEqual(native.build_dir({"LOCALAPPDATA": "L"}, "win32"), Path("L") / "phobos-modkit" / "target")
        self.assertEqual(native.build_dir({}, "linux", home="h"), Path("h") / ".cache" / "phobos-modkit" / "target")
        self.assertEqual(native.build_dir({"PHOBOS_MODKIT_BUILD": "b", "LOCALAPPDATA": "L"}, "win32"), Path("b"))
        with tempfile.TemporaryDirectory() as tmp:
            built = Path(tmp) / "release" / native.program_name("xml-index")
            built.parent.mkdir(parents=True)
            built.write_bytes(b"")
            self.assertEqual(native.tool_path("xml-index", environ={"PHOBOS_MODKIT_BUILD": tmp}), built)


class FailedBuilds(Folders):
    def test_a_failing_indexer_leaves_no_frozen_copy(self):
        fake = Path(self.tmp.name) / "xml-index-fake"
        fake.write_text("")

        def run(command, capture_output, text):
            self.assertTrue(Path(command[-1]).is_file(), "the frozen copy exists while indexing")
            return SimpleNamespace(returncode=1, stdout="", stderr="xml-index: broken on purpose")

        with self.assertRaisesRegex(saves.SaveError, "broken on purpose"):
            saves.build(self.save, self.cache, indexer=fake, run=run)
        self.assertEqual(list(self.cache.glob("*.frozen.rws*")), [])


class TwoRuns(Folders):
    """1.354.1: two test-pass runs met one new save at once, and one took the other's half-made index ("cannot move the index into
    place ... os error 32", phobos-rimworld, 29 Dec 2026). The indexer is stood in for by one that takes a moment."""

    def setUp(self):
        super().setUp()
        self.fake = Path(self.tmp.name) / "xml-index-fake"
        self.fake.write_text("")
        self.running, self.most, self.commands = 0, 0, []
        self.guard = threading.Lock()

    def index(self, command, capture_output=True, text=True):
        with self.guard:
            self.running += 1
            self.most = max(self.most, self.running)
            self.commands.append(command)
        out, meta = Path(command[command.index("--out") + 1]), {}
        for n, word in enumerate(command):
            if word == "--meta":
                key, _, value = command[n + 1].partition("=")
                meta[key] = value
        partial = out.with_suffix(".partial")
        with closing(sqlite3.connect(partial)) as conn, conn:
            derived.write_meta(conn, meta)
            time.sleep(0.3)
        self.assertTrue(Path(command[-1]).is_file(), "the copy is there until the index is built")
        os.replace(partial, out)
        with self.guard:
            self.running -= 1
        return SimpleNamespace(returncode=0, stdout='{"elements":1,"rows":{},"seconds":0.3}', stderr="")

    def at_once(self, *steps):
        found, wrong = [None] * len(steps), []

        def one(n):
            try:
                found[n] = steps[n]()
            except Exception as error:  # noqa: BLE001 - told by the test below
                wrong.append(error)
        threads = [threading.Thread(target=one, args=(n,)) for n in range(len(steps))]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual(wrong, [])
        return found

    def ensure(self, **more):
        return saves.ensure(self.save, self.cache, self.fake, run=self.index, **more)

    def test_the_second_waits_for_the_first_and_uses_its_index(self):
        found = self.at_once(*[self.ensure] * 3)
        self.assertEqual((len(self.commands), self.most), (1, 1))
        self.assertEqual(sorted(built is None for _, built in found), [False, True, True])
        self.assertTrue(saves.is_current(self.cache / "Example.sqlite", self.save))
        self.assertEqual([p.name for p in self.cache.iterdir()], ["Example.sqlite"])

    def test_a_rebuild_that_waited_for_another_uses_it_and_one_alone_builds(self):
        self.ensure()
        self.at_once(*[lambda: self.ensure(rebuild=True)] * 2)
        self.assertEqual(len(self.commands), 2)

    def test_runs_that_take_no_lock_still_make_their_files_apart(self):
        """D'thorga Companion's own kit, or a pin from before the lock, may be indexing the same save."""
        self.at_once(*[lambda: saves.build(self.save, self.cache, self.fake, run=self.index)] * 2)
        self.assertEqual(self.most, 2)
        self.assertEqual(len({c[c.index("--out") + 1] for c in self.commands} | {c[-1] for c in self.commands}), 4)
        self.assertEqual([p.name for p in self.cache.iterdir()], ["Example.sqlite"])

    def test_an_index_being_read_is_replaced_once_the_reading_ends(self):
        self.ensure()
        later = time.time() + 5
        os.utime(self.save, (later, later))
        reading = open(self.cache / "Example.sqlite", "rb")      # as SQLite holds one: another may read it, not move it
        self.addCleanup(reading.close)
        timer = threading.Timer(0.8, reading.close)
        timer.start()
        self.addCleanup(timer.join)
        self.assertIsNotNone(self.ensure()[1])
        self.assertTrue(saves.is_current(self.cache / "Example.sqlite", self.save))

    def test_what_a_stopped_run_left_half_made_goes_and_a_running_ones_stays(self):
        self.cache.mkdir()
        ended = subprocess.Popen([sys.executable, "-c", ""])
        ended.wait()
        gone = self.cache / f"Example.sqlite.{ended.pid}-7.partial"
        others = [self.cache / f"Example.sqlite.{os.getpid()}-7.partial", self.cache / f"Example 2.sqlite.{ended.pid}-7.partial",
                  self.cache / "Example.2-7.sqlite"]
        for path in (gone, *others):
            path.write_bytes(b"")
        self.assertEqual([saves.stale_index(p) is not None for p in (gone, *others)], [True, False, True, False])
        self.ensure()
        self.assertEqual([p.exists() for p in (gone, *others)], [False, True, True, True])


@needs_indexer
class Indexing(Folders):
    def test_built_once_then_reused_until_the_save_changes(self):
        index, built = saves.ensure(self.save, self.cache)
        self.assertEqual(built.rows["thing"], 10)
        self.assertEqual(list(self.cache.glob("*.frozen.rws")), [])
        self.assertIsNone(saves.ensure(self.save, self.cache)[1])
        later = time.time() + 5
        os.utime(self.save, (later, later))
        self.assertIsNotNone(saves.ensure(self.save, self.cache)[1])

    def test_a_changed_schema_rebuilds(self):
        saves.ensure(self.save, self.cache)
        changed = Path(self.tmp.name) / "schema.toml"
        changed.write_text(saves.SCHEMA.read_text(encoding="utf-8") + "\n# changed\n", encoding="utf-8")
        self.assertIsNotNone(saves.ensure(self.save, self.cache, schema=changed)[1])

    def test_a_read_only_save_still_indexes(self):
        os.chmod(self.save, stat.S_IREAD)
        index, built = saves.ensure(self.save, self.cache)
        self.assertTrue(index.is_file())
        self.assertEqual(list(self.cache.glob("*.frozen.rws")), [])

    def test_the_index_records_where_it_came_from(self):
        index, _ = saves.ensure(self.save, self.cache)
        meta = saves.read_meta(index)
        self.assertEqual(meta["source"], "Example.rws")
        self.assertEqual(meta["schema_sha"], saves.schema_digest())
        self.assertEqual(meta["indexer"], "xml-index")


@needs_indexer
class Reports(Folders):
    def setUp(self):
        super().setUp()
        self.index, _ = saves.ensure(self.save, self.cache)
        self.conn = saves.open_read_only(self.index)

    def tearDown(self):
        self.conn.close()
        super().tearDown()

    def rows(self, report, section=0):
        return report.sections[section].table.rows

    def test_summary(self):
        report = reports.summary(self.conn)
        text = render_markdown(report)
        self.assertIn('scenario "Example Landing". 62 in-game days (1.0 years)', text)
        self.assertIn("2 hours of play", text)
        self.assertEqual(self.rows(report, 0), [(0, "Base_Player", "8 x 8", 5, 1)])
        self.assertEqual(self.rows(report, 2), [("Human", 1)])

    def test_things_by_def_and_listed(self):
        by_def = {r[0]: r for r in self.rows(reports.things(self.conn))}
        self.assertEqual(by_def["Steel"][2], 75)
        held = self.rows(reports.things(self.conn, held=True, listing=True))
        self.assertEqual(sorted((r[0], r[7]) for r in held),
                         [("Apparel_Parka103", "Human200"), ("Human302", "Corpse_Human104"),
                          ("MealSimple102", "Human200")])
        self.assertEqual(len(self.rows(reports.things(self.conn, place="world pawn", listing=True))), 1)
        self.assertEqual(self.rows(reports.things(self.conn, def_="Filth_*"))[0][0], "Filth_Dirt")

    def test_pawns_by_faction(self):
        self.assertEqual([r[0] for r in self.rows(reports.pawns(self.conn, faction="player"))], ["Annie"])
        raiders = reports.pawns(self.conn, faction="Example Raiders")
        self.assertEqual([r[0] for r in self.rows(raiders)], ["Cora Example", "Dov", "Eli Example"])

    def test_hediffs_of_one_pawn_and_by_def(self):
        annie = self.rows(reports.hediffs(self.conn, pawn="Annie"))
        self.assertEqual([(r[2], r[5]) for r in annie], [("Gunshot", 12), ("Example_Addiction", None)])
        grouped = {r[0]: r for r in self.rows(reports.hediffs(self.conn, def_="*Addiction"))}
        self.assertEqual(grouped["Example_Addiction"][1:3], (1, 1))

    def test_find_walks_the_holders(self):
        (section,) = reports.find(self.conn, "Apparel_Parka103").sections
        self.assertEqual([r[0] for r in section.table.rows], ["Apparel_Parka103", "Human200"])
        self.assertIn("No thing has that ID", render_markdown(reports.find(self.conn, "Nothing1")))

    def thing(self, thing_id, **options):
        return save_thing.thing(self.conn, self.save, saves.read_meta(self.index), thing_id, **options)

    def test_one_things_saved_data_with_dictionaries_paired_and_held_things_left_out(self):
        report = self.thing("human200")
        self.assertIn("Human200: Human (Pawn), on map 0 at 20, 21.", report.lines[0])
        values = dict(self.thing("Human200", top=500).sections[-1].table.rows)
        self.assertEqual(values["ExampleSystems_Values[Cooling/coolantLevel]"], "0")
        self.assertEqual(values["ExampleSystems_Values[Electrical/charge]"], "0.993")
        self.assertEqual(values["ExampleSystems_History/li[1]/stage"], "boiling")
        self.assertEqual(values["ExampleSystems_History/li[0]@Class"], "Example.FaultEvent")
        self.assertEqual(values["name/nick"], "Annie")
        self.assertEqual(values["inventory/innerContainer/innerList/li[0]"], "held thing MealSimple102 (MealSimple), left out")
        self.assertNotIn("MealSimple", " ".join(k for k in values))
        held = [s for s in report.sections if s.heading.startswith("Things it holds")][0]
        self.assertEqual(held.table.rows, [("MealSimple102", "MealSimple"), ("Apparel_Parka103", "Apparel_Parka")])

    def test_one_thing_narrowed_and_with_what_it_holds(self):
        narrowed = self.thing("Human200", path="*charge*").sections[-1].table.rows
        self.assertEqual(narrowed, [("ExampleSystems_Values[Electrical/charge]", "0.993")])
        self.assertEqual(self.thing("Human200", value="burn*").sections[-1].table.rows,
                         [("ExampleSystems_History/li[0]/stage", "burning")])
        whole = dict(self.thing("Human200", include_held=True, top=500).sections[-1].table.rows)
        self.assertEqual(whole["apparel/wornApparel/innerList/li[0]/quality"], "Good")
        self.assertIn("No thing has that ID", self.thing("Nothing1").lines[0])

    def test_one_thing_in_a_save_that_begins_with_a_byte_order_mark(self):
        marked = self.saves / "Marked.rws"
        marked.write_bytes(b"\xef\xbb\xbf" + FIXTURE.read_bytes())
        index, _ = saves.ensure(marked, self.cache)
        with closing(saves.open_read_only(index)) as conn:
            report = save_thing.thing(conn, marked, saves.read_meta(index), "Human200", path="*charge*")
        self.assertEqual(report.sections[-1].table.rows, [("ExampleSystems_Values[Electrical/charge]", "0.993")])

    def test_one_thing_is_refused_once_the_save_has_changed(self):
        later = time.time() + 60
        os.utime(self.save, (later, later))
        with self.assertRaises(save_thing.ThingError):
            self.thing("Human200")

    def test_world_objects_counted_and_listed(self):
        counted = self.rows(reports.world(self.conn))
        self.assertIn(("Settlement", "Example Raiders", 1), counted)
        listed = self.rows(reports.world(self.conn, faction="Example Raiders"))
        self.assertEqual([(r[0], r[2]) for r in listed], [(3, None), (2, "Raider Camp")])
        self.assertEqual(self.rows(reports.world(self.conn, def_="Example.*"))[0][1], "Example_Site")
        camp = reports.world(self.conn, object_id=2)
        self.assertIn("Raider Camp, faction Example Raiders, tile 130,0", camp.lines[0])
        self.assertIn(("nameInt", "Raider Camp"), self.rows(camp))
        self.assertIn("No world object", reports.world(self.conn, object_id=99).lines[0])

    def test_components_and_their_values(self):
        listed = {r[0]: r for r in self.rows(reports.components(self.conn))}
        self.assertEqual(listed["Example.WorldComponent_Wars"][1:], ("world", None, 5))
        self.assertEqual(listed["Example.MapComponent_Alarm"][1:], ("map", 0, 1))
        values = self.rows(reports.components(self.conn, cls="*Wars"))
        self.assertEqual([(r[2], r[3]) for r in values], [("warActive", "True"), ("battle/attacker", "Faction_2"),
                                                           ("battle/stage", "3"), ("history/li/tick", "100"),
                                                           ("history/li/tick", "200")])
        self.assertEqual(self.rows(reports.components(self.conn, value="Faction_2"))[0][2], "battle/attacker")
        self.assertEqual(self.rows(reports.components(self.conn, path="armed", map_=0))[0][0],
                         "Example.MapComponent_Alarm")

    def test_schema_paths_with_counts(self):
        rows = self.rows(reports.schema(self.conn, under="savegame/meta", depth=1))
        self.assertIn((1, "savegame/meta/modIds"), rows)
        self.assertNotIn("savegame/meta/modIds/li", [r[1] for r in rows])

    def test_queries_cannot_change_the_index(self):
        self.assertEqual(self.rows(reports.sql(self.conn, "SELECT COUNT(*) FROM skill")), [(1,)])
        with self.assertRaises(sqlite3.OperationalError):
            reports.sql(self.conn, "DELETE FROM thing")

    def test_tables_say_when_rows_were_cut(self):
        text = render_markdown(reports.things(self.conn, top=2))
        self.assertIn("Showing 2 of", text)


@needs_indexer
class Command(Folders):
    def run_main(self, *args):
        out = io.StringIO()
        code = main([*args, "--saves", str(self.saves), "--cache", str(self.cache)], environ=ONLY_INDEXER, out=out)
        return code, out.getvalue()

    def test_first_run_builds_and_the_next_reuses(self):
        code, text = self.run_main()
        self.assertEqual(code, EXIT_OK)
        self.assertIn("Save: Example.rws; Read: now, from a frozen copy", text)
        self.assertIn("# Save summary", text)
        self.assertIn("Read: from the index already built", self.run_main("pawns")[1])

    def test_each_report_runs(self):
        for args in (["schema"], ["things", "--list", "--held"], ["pawns", "--faction", "player"], ["world"],
                     ["world", "--name", "Raider*"], ["world", "--id", "3"], ["components"], ["components", "--class", "*Alarm"],
                     ["hediffs", "--pawn", "Annie"], ["find", "ChunkA*"], ["thing", "Human200", "--path", "*Values*", "--no-defs"],
                     ["search", "Annie"], ["parts"], ["parts", "--under", "savegame/game/maps/li"],
                     ["sql", "SELECT 1"], ["index"]):
            code, text = self.run_main(*args)
            self.assertEqual(code, EXIT_OK, args)
            self.assertIn("Save: Example.rws", text)

    def test_json_and_reading_an_index_directly(self):
        code, text = self.run_main("pawns", "--json")
        data = json.loads(text)
        self.assertEqual(data["report"]["sections"][0]["blocks"][0]["headers"][0], "Name")
        self.assertEqual(data["report"]["facts"][0], {"label": "Save", "value": "Example.rws"})
        out = io.StringIO()
        index = self.cache / saves.CACHE_FOLDER / "Example.sqlite"
        self.assertEqual(main(["things", "--index", str(index)], environ={}, out=out), EXIT_OK)
        self.assertIn("Read: from the index already built", out.getvalue())

    def test_one_thing_needs_the_save_beside_an_index(self):
        self.run_main()
        index = self.cache / saves.CACHE_FOLDER / "Example.sqlite"
        out = io.StringIO()
        self.assertEqual(main(["thing", "Human200", "--index", str(index), "--no-defs"], environ={}, out=out), EXIT_USAGE)
        out = io.StringIO()
        self.assertEqual(main(["thing", "Human200", "--path", "*Values*", "--index", str(index), "--save", "Example",
                               "--saves", str(self.saves), "--no-defs"], environ={}, out=out), EXIT_OK)
        self.assertIn("ExampleSystems_Values[Electrical/charge] | 0.993", out.getvalue())

    def test_the_save_explorer_finds_anything_and_links_each_row(self):
        # Search (1.154.0): names, IDs, kinds and parts, each row saying what it is about.
        code, text = self.run_main("search", "Annie", "--json")
        self.assertEqual(code, EXIT_OK, text)
        found = json.loads(text)
        people = next(s for s in found["report"]["sections"] if s["heading"] == "People and animals")
        table = people["blocks"][0]
        self.assertIn("Annie", table["rows"][0][0])
        self.assertEqual("thing", table["refs"][0][0]["kind"])
        self.assertEqual(table["rows"][0][1], table["refs"][0][0]["id"])
        self.assertEqual("*Annie*", found["data"]["pattern"])
        code, text = self.run_main("search", "Nothing*Like*It", "--json")
        self.assertIn("Nothing in this save matches", json.loads(text)["report"]["lines"][0])
        # The tree: each path a place to open further, and the paths as data.
        code, text = self.run_main("schema", "--under", "savegame/game", "--depth", "1", "--json")
        found = json.loads(text)
        paths = found["data"]["paths"]
        self.assertTrue(paths)
        self.assertTrue(all(p["path"].startswith("savegame/game") for p in paths))
        table = found["report"]["sections"][0]["blocks"][0]
        self.assertEqual({"kind": "place", "id": table["rows"][0][1], "column": 1}, table["refs"][0][0])
        # Find links each thing in the chain.
        code, text = self.run_main("find", "ChunkA*", "--json")
        table = json.loads(text)["report"]["sections"][0]["blocks"][0]
        self.assertEqual("thing", table["refs"][0][0]["kind"])

    def test_each_mod_in_the_save_with_what_removing_it_would_lose(self):
        self.run_main()
        index = self.cache / saves.CACHE_FOLDER / "Example.sqlite"
        defs = sqlite3.connect(":memory:")
        defs.executescript("""CREATE TABLE mod (position INTEGER, name TEXT, package_id TEXT);
            CREATE TABLE def (mod_position INTEGER, def_type TEXT, def_name TEXT, label TEXT, wins INTEGER, abstract INTEGER);
            INSERT INTO mod VALUES (0, 'Core', 'ludeon.rimworld'), (5, 'Example Mod', 'example.mod'), (6, 'Patcher', 'pa.tcher');
            INSERT INTO def VALUES (0, 'ThingDef', 'Human', 'human', 0, 0), (6, 'ThingDef', 'Human', 'person', 1, 0),
                                   (0, 'ThingDef', 'Steel', 'steel', 1, 0), (0, 'ThingDef', 'ChunkA', 'chunk', 1, 0),
                                   (0, 'HediffDef', 'Gunshot', 'gunshot', 1, 0), (5, 'HediffDef', 'Example_Addiction', 'craving', 1, 0),
                                   (0, 'WorldObjectDef', 'Settlement', 'settlement', 1, 0),
                                   (5, 'WorldObjectDef', 'Example_Site', 'odd site', 1, 0),
                                   (0, 'FactionDef', 'PlayerColony', 'colony', 1, 0), (0, 'FactionDef', 'Pirate', 'pirates', 1, 0),
                                   (5, 'ThoughtDef', 'Example_Fading', 'fading', 1, 0);""")
        with closing(saves.open_read_only(index)) as conn:
            found, gone, sized = save_mods.footprint(conn, defs, {"example": "Example Mod"})
            report = save_mods.mods_report(conn, defs, {"example": "Example Mod"}, active=40)
            one = save_mods.mods_report(conn, defs, {"example": "Example Mod"}, mod="Example Mod")
        # A kind counts for the mod that first defines it, not a later one that changes it.
        self.assertEqual(4, found["RimWorld"]["people"])
        self.assertNotIn("Patcher", found)
        example = found["Example Mod"]
        self.assertEqual((1, 1, 1, 2), (example["conditions"], example["places"], example["memories"], example["state"]))
        self.assertEqual("example.mod", example["package"])
        # What no installed mod defines is what a removed mod left behind.
        self.assertIn(("Things", "Apparel_Parka", 1), gone)
        # A corpse is made from its kind as the game loads: it counts for the kind's mod, never as left behind.
        self.assertNotIn("Corpse_Human", [g[1] for g in gone])
        self.assertEqual("Human", save_mods.base_of("Corpse_Human"))
        self.assertIsNone(save_mods.base_of("Human"))
        # Techprints, psytrainers and neurotrainers are made from a research project, a psycast and a skill.
        self.assertEqual(("RefuseSuperconductor", "VPE_Bliss", "Animals"),
                         tuple(save_mods.base_of(n) for n in ("Techprint_RefuseSuperconductor", "Psytrainer_VPE_Bliss",
                                                              "Neurotrainer_Animals")))
        self.assertIn(("Factions", "OutlanderCivil", 1), gone)
        role, words = save_mods.verdict(example)
        self.assertEqual("risk", role)
        self.assertIn("1 place on the world map", words)
        # The game and its expansions are named as players know them, and the game itself is never "removed".
        self.assertEqual(("risk", "It adds 2 factions to this world: removing it can break the save."),
                         save_mods.verdict(found["RimWorld"]))
        self.assertEqual(("neutral", "The game itself."), save_mods.verdict(found["RimWorld"], "RimWorld"))
        self.assertEqual({}, {k: v for k, v in save_mods.owners_of(defs, ["FactionDef"]).items() if v[0] != "RimWorld"})
        self.assertEqual(("success", "Removing it leaves its saved state unread; usually safe."), save_mods.verdict({"state": 3}))
        data = report.extra_data
        self.assertEqual({"RimWorld", "Example Mod"}, {m["name"] for m in data["mods"]})
        self.assertIn({"label": "Active mods with nothing here", "value": "38"}, [vars(f) for f in report.facts])
        table = report.sections[-1].blocks[0]
        self.assertEqual(len(table.rows), len(table.refs))
        self.assertEqual("mod", table.refs[0][0].kind)
        self.assertIn("**Removing it loses", one.lines[0])
        kinds = one.sections[0].blocks[0]
        self.assertIn(("Health conditions", "craving", "Example_Addiction", "1", "", ""), kinds.rows)
        craving = next(i for i, row in enumerate(kinds.rows) if row[2] == "Example_Addiction")
        self.assertEqual("def", kinds.refs[craving][2].kind)
        self.assertEqual("type", kinds.refs[0][2].kind, "kept state, biggest here, is linked to its class")
        self.assertEqual("Example Mod", save_mods.state_owner("Example.MapComponent_Alarm", {"example": "Example Mod"}))
        self.assertIsNone(save_mods.state_owner("Verse.GameComponent_Thing", {"verse": "Nobody"}))
        code, text = self.run_main("mods", "--no-defs", "--json")
        self.assertEqual(code, EXIT_OK, text)
        self.assertIn("could not be read", json.loads(text)["report"]["lines"][0])

    def _sizes_defs(self):
        defs = sqlite3.connect(":memory:")
        defs.executescript("""CREATE TABLE mod (position INTEGER, name TEXT, package_id TEXT);
            CREATE TABLE def (mod_position INTEGER, def_type TEXT, def_name TEXT, label TEXT, wins INTEGER, abstract INTEGER);
            INSERT INTO mod VALUES (0, 'Core', 'ludeon.rimworld'), (5, 'Example Mod', 'example.mod');
            INSERT INTO def VALUES (0, 'ThingDef', 'Human', 'human', 1, 0), (0, 'ThingDef', 'Steel', 'steel', 1, 0),
                                   (0, 'ThingDef', 'ChunkA', 'chunk', 1, 0), (5, 'ThingDef', 'MealSimple', 'meal', 1, 0),
                                   (0, 'WorldObjectDef', 'Settlement', 'settlement', 1, 0),
                                   (5, 'WorldObjectDef', 'Example_Site', 'odd site', 1, 0);""")
        return defs

    def test_each_mods_size_counts_each_byte_once_with_storage_filters_apart(self):
        self.run_main()
        index = self.cache / saves.CACHE_FOLDER / "Example.sqlite"
        defs = self._sizes_defs()
        assemblies = {"example": "Example Mod"}
        with closing(saves.open_read_only(index)) as conn:
            found, _, sized = save_mods.footprint(conn, defs, assemblies)
            whole = xml_parts.total(conn)
            chunk_filter = conn.execute("""SELECT f."end" - f.start FROM storage_filter f JOIN thing t ON t.id = f.thing
                                           WHERE t.def = 'ChunkA'""").fetchone()[0]
            filters = conn.execute("SELECT COUNT(*) FROM storage_filter").fetchone()[0]
            corpse = conn.execute("""SELECT "end" - start FROM thing WHERE def = 'Corpse_Human'""").fetchone()[0]
            report = save_mods.mods_report(conn, defs, assemblies)
            one = save_mods.mods_report(conn, defs, assemblies, mod="Example Mod")
        self.assertTrue(sized)
        core, example = found["RimWorld"], found["Example Mod"]
        # Every byte counts once: the mods together hold no more than the save.
        self.assertLessEqual(sum(m["bytes"] for m in found.values()), whole)
        # A meal in a pawn's inventory counts in the pawn, and is said to be inside something.
        self.assertEqual(1, example["held"][("things", "MealSimple")])
        self.assertEqual(0, example["sizes"][("things", "MealSimple")])
        self.assertGreater(example["all"][("things", "MealSimple")], 0)
        # The dead pirate in the corpse counts in the corpse, for its base kind's mod.
        self.assertEqual(1, core["held"][("people", "Human")])
        self.assertEqual(corpse, core["sizes"][("things", "Corpse_Human")])
        # The chunk's storage filter counts for its mod; a stockpile zone's filter belongs to no thing.
        self.assertEqual(2, filters)
        self.assertEqual(chunk_filter, core["filters"])
        # Kept state and places on the world map count for their mod, less any thing inside them.
        self.assertEqual({"Example.MapComponent_Alarm", "Example.WorldComponent_Wars"}, set(example["state_kinds"]))
        self.assertGreater(example["sizes"][("places", "Example_Site")], 0)
        table = report.sections[-1].blocks[0]
        self.assertEqual(["Mod", "Size", "Share of the save", "Of it, storage filters"], table.headers[:4])
        self.assertEqual("RimWorld", table.rows[0][0], "the biggest first")
        self.assertIn("Size of the save", [f.label for f in report.facts])
        data = {m["name"]: m for m in report.extra_data["mods"]}
        self.assertEqual(core["bytes"], data["RimWorld"]["bytes"])
        self.assertEqual(whole, report.extra_data["total"])
        self.assertTrue(one.lines[1].startswith("It takes "))
        kinds = one.sections[0].blocks[0]
        self.assertEqual(["What", "Kind", "Saved as", "How many", "Size", "Size of one"], kinds.headers)
        self.assertIn("Kept state", [r[0] for r in kinds.rows])
        defs.close()

    def test_an_older_index_without_offsets_still_reads_without_sizes(self):
        self.run_main()
        old = Path(self.tmp.name) / "old.sqlite"
        shutil.copyfile(self.cache / saves.CACHE_FOLDER / "Example.sqlite", old)
        with closing(sqlite3.connect(old)) as conn:
            conn.execute("DROP TABLE storage_filter")
            conn.commit()
        defs = self._sizes_defs()
        with closing(sqlite3.connect(old)) as conn:
            report = save_mods.mods_report(conn, defs, {"example": "Example Mod"})
        self.assertIn("This index has no sizes", " ".join(report.lines))
        self.assertEqual("Mod", report.sections[-1].blocks[0].headers[0])
        self.assertNotIn("Size", report.sections[-1].blocks[0].headers)
        defs.close()

    def test_a_kind_a_mod_makes_in_code_counts_for_it_while_it_is_active(self):
        defs = sqlite3.connect(":memory:")
        defs.executescript("""CREATE TABLE mod (position INTEGER, name TEXT, package_id TEXT);
            CREATE TABLE def (mod_position INTEGER, def_type TEXT, def_name TEXT, label TEXT, wins INTEGER, abstract INTEGER);
            INSERT INTO mod VALUES (0, 'Core', 'ludeon.rimworld'), (7, 'Hospitality', 'Orion.Hospitality');
            INSERT INTO def VALUES (0, 'ThingDef', 'RoyalBed', 'royal bed', 1, 0);""")
        find = save_mods.owner_finder(defs, ["ThingDef"])
        self.assertEqual(("Hospitality", "Orion.Hospitality"), find("ThingDef", "RoyalBedGuest"))
        self.assertIsNone(find("ThingDef", "SomethingElse"))
        defs.execute("DELETE FROM mod WHERE position = 7")
        self.assertIsNone(save_mods.owner_finder(defs, ["ThingDef"])("ThingDef", "RoyalBedGuest"),
                          "with Hospitality gone, its guest beds are left behind")
        defs.close()

    def test_what_fills_the_save(self):
        index, _ = saves.ensure(self.save, self.cache)
        with closing(saves.open_read_only(index)) as conn:
            report = save_parts.parts_report(conn)
            deeper = save_parts.parts_report(conn, under="savegame/game/maps/li")
            with self.assertRaises(xml_parts.PartsError):
                save_parts.parts_report(conn, under="savegame/nowhere")
        named = {row[0]: row for row in report.sections[0].blocks[0].rows}
        self.assertIn("Storage filters", named)
        self.assertEqual("2", named["Storage filters"][3])
        self.assertEqual("Everything else", report.sections[0].blocks[0].rows[-1][0])
        self.assertEqual("savegame/game", report.extra_data["under"])
        self.assertIn("things", [row[0] for row in deeper.sections[1].blocks[0].rows])
        # Every part the data file names reads as a pattern.
        for part in xml_parts.load_parts(save_parts.PARTS_FILE):
            self.assertTrue(part.paths and part.whose and part.about, part.name)

    def test_a_kind_a_patch_adds_whole_counts_for_that_mod_not_as_left_behind(self):
        self.run_main()
        index = self.cache / saves.CACHE_FOLDER / "Example.sqlite"
        defs = sqlite3.connect(":memory:")
        defs.executescript("""CREATE TABLE mod (position INTEGER, name TEXT, package_id TEXT, listed_id TEXT);
            CREATE TABLE def (mod_position INTEGER, def_type TEXT, def_name TEXT, label TEXT, wins INTEGER, abstract INTEGER);
            CREATE TABLE patch_def (id INTEGER, mod_position INTEGER, def_type TEXT, def_name TEXT, label TEXT);
            INSERT INTO mod VALUES (0, 'Core', 'ludeon.rimworld', 'ludeon.rimworld'), (6, 'Patcher', 'pa.tcher', 'pa.tcher');
            INSERT INTO def VALUES (0, 'ThingDef', 'Human', 'human', 1, 0);
            INSERT INTO patch_def VALUES (1, 6, 'ThingDef', 'Apparel_Parka', 'patched parka');""")
        with closing(saves.open_read_only(index)) as conn:
            found, gone, _ = save_mods.footprint(conn, defs)
            one = save_mods.mods_report(conn, defs, mod="Patcher")
        self.assertNotIn("Apparel_Parka", [g[1] for g in gone])
        self.assertEqual(1, found["Patcher"]["things"])
        self.assertEqual(("Things", "patched parka", "Apparel_Parka", "1"), one.sections[0].blocks[0].rows[-1][:4])
        self.assertEqual(("patched parka", "Patcher", "pa.tcher"), save_thing.kind_of(defs, "Apparel_Parka"))
        defs.close()
        # An index without the table (before 1.185.0) still reads.
        with closing(sqlite3.connect(":memory:")) as old:
            self.assertEqual([], save_mods.patch_added_rows(old, "SELECT * FROM patch_def"))

    def test_one_things_kind_is_named_with_the_mod_that_defines_it(self):
        defs = sqlite3.connect(":memory:")
        defs.executescript("""CREATE TABLE mod (position INTEGER, name TEXT, package_id TEXT);
                              CREATE TABLE def (mod_position INTEGER, def_type TEXT, def_name TEXT, label TEXT, wins INTEGER);
                              INSERT INTO mod VALUES (0, 'Core', 'ludeon.rimworld'), (5, 'Sample Boats', 'sample.boats');
                              INSERT INTO def VALUES (0, 'ThingDef', 'Steel', 'steel', 1),
                                                     (5, 'ThingDef', 'Boat', 'boat', 1), (0, 'HediffDef', 'Boat', 'x', 1);""")
        self.assertEqual(("boat", "Sample Boats", "sample.boats"), save_thing.kind_of(defs, "Boat"))
        self.assertIsNone(save_thing.kind_of(defs, "Gone"))
        self.assertIsNone(save_thing.kind_of(None, "Boat"))

    def test_options_before_the_report_name_mean_summary(self):
        code, text = self.run_main("--top", "3")
        self.assertIn("# Save summary", text)

    def test_unknown_saves_and_indexes_are_usage_errors(self):
        self.assertEqual(self.run_main("--save", "Nope")[0], EXIT_USAGE)
        self.assertEqual(main(["things", "--index", str(Path(self.tmp.name) / "none.sqlite")], environ={},
                              out=io.StringIO()), EXIT_USAGE)

    def test_the_cache_is_closed_after_each_command(self):
        self.run_main()
        index = self.cache / saves.CACHE_FOLDER / "Example.sqlite"
        with closing(sqlite3.connect(index)) as conn:  # would fail to write on Windows if a handle stayed open
            conn.execute("PRAGMA user_version = 1")
        self.assertEqual(self.run_main("index")[0], EXIT_OK)


if __name__ == "__main__":
    unittest.main()
