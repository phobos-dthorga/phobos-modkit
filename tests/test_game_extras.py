"""game-files extras and crashes: what only some games have, from made-up starts, things made and dumps (1.394.0)."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
import zipfile

import support  # noqa: F401  (puts the package on the path)
from test_crashdump import minidump
from phobos_modkit import crashdump, game_crashes, game_extras, game_files, game_packages

MANIFEST = '"AppState"\n{\n\t"appid"\t\t"4242"\n\t"name"\t\t"Sample Colony"\n\t"installdir"\t\t"Sample Colony"\n}\n'
TABLE = {
    "game": {"title": "Sample Colony", "appId": 4242, "installFolder": "Sample Colony"},
    "starts": {"log": {"place": "install:game.log", "time": r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", "begins": "hello", "ready": "main menu"},
               "measures": "From the log's first line to the menu.", "source": "The game's own log."},
    "crashes": [{"place": "data:Crashes", "files": "*.zip"}],
    "made": [{"id": "ship", "kind": "Ship", "place": "data:Ships", "files": "*.xml", "name": "<name>([^<]+)</name>"},
             {"id": "own", "kind": "Own item", "place": "install:wip", "holds": "item.ini", "name": r'^NAME "([^"]+)"', "picture": "preview.png"}],
}
SESSION = ("<saveData><sessionData><loadingTime>90000</loadingTime><timeToMenu>{menu}</timeToMenu><earlyLaunchTime>30500</earlyLaunchTime>"
           "<modsLoaded>12</modsLoaded></sessionData></saveData>")
#: The time every made-up dump carries.
DUMPED = datetime.fromtimestamp(1_700_000_000, timezone.utc)


class Home(unittest.TestCase):
    """One game Steam has, with its data folder and the kit's cache, all in a temporary folder."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = base = Path(temp.name)
        self.install = base / "Steam" / "steamapps" / "common" / "Sample Colony"
        self.data = base / "home" / "AppData" / "LocalLow" / "Sample Colony"
        for folder in (self.install, self.data):
            folder.mkdir(parents=True)
        (base / "Steam" / "steamapps" / "appmanifest_4242.acf").write_text(MANIFEST, encoding="utf-8")
        self.tables = base / "games"
        self.say(TABLE)
        self.environ = {"PHOBOS_STEAM": str(base / "Steam"), "USERPROFILE": str(base / "home"), "HOME": str(base / "home"),
                        "PHOBOS_SETTINGS": str(base / "none.json"), "PHOBOS_MODKIT_CACHE": str(base / "cache"),
                        "PHOBOS_CRASH_DUMPS": str(base / "dumps"), "PHOBOS_MODKIT_GAMES": ""}

    def say(self, table, game="sample"):
        (self.tables / game).mkdir(parents=True, exist_ok=True)
        (self.tables / game / "extras.json").write_text(json.dumps(table), encoding="utf-8")

    def extras(self, **more):
        return game_extras.extras("Sample Colony", None, self.data, self.install, environ=self.environ, root=self.tables, **more)[1]

    def crashes(self, cuts=(), **more):
        return game_crashes.crashes("Sample Colony", None, self.data, self.install, environ=self.environ, root=self.tables,
                                    cuts=lambda: list(cuts), **more)[1]["crashes"]

    def log(self, began, ready=None):
        (self.install / "game.log").write_text("not dated\n" + f"{began} hello\n" + (f"{ready} main menu\n{ready} main menu\n" if ready else ""),
                                               encoding="utf-8")


class StartTests(Home):
    def test_each_start_a_log_tells_of_is_kept_after_the_game_writes_over_it(self):
        self.log("2026-10-18 01:37:03", "2026-10-18 01:37:45")
        self.extras()
        self.log("2026-10-19 09:00:00", "2026-10-19 09:01:10")
        starts = self.extras()["starts"]
        self.assertEqual([one["seconds"] for one in starts["list"]], [70.0, 42.0])
        self.assertEqual(starts["since"], starts["list"][-1]["ready"])
        self.assertEqual(starts["median"], 56.0)
        self.assertEqual(self.extras()["starts"]["count"], 2)

    def test_a_start_not_finished_is_said_to_be_so_and_timed_once_it_is(self):
        self.log("2026-10-18 01:37:03")
        only = self.extras()["starts"]["list"]
        self.assertEqual((only[0]["seconds"], only[0]["why"]), (None, "the log ends before it was ready"))
        self.log("2026-10-18 01:37:03", "2026-10-18 01:37:45")
        self.assertEqual([one["seconds"] for one in self.extras()["starts"]["list"]], [42.0])

    def test_the_chart_draws_two_timed_starts_or_more_and_leaves_a_gap_for_one_that_was_not(self):
        at = 1_790_000_000
        starts = [{"id": str(n), "ready": at + n, "seconds": seconds, "why": "", "mods": None} for n, seconds in enumerate((60, None, 245))]
        chart = game_extras.start_chart("Sample Colony", starts)
        self.assertEqual(chart.series[0].values, [60, None, 245])
        self.assertIn("from 1 min 0 s to 4 min 5 s", chart.description)
        self.assertIn("could not be timed (1)", chart.description)
        self.assertEqual(chart.lines[0].value, 152.5)
        self.assertIsNone(game_extras.start_chart("Sample Colony", starts[:2]))

    def test_a_game_with_no_row_has_no_extra_and_a_game_passed_over_has_none_either(self):
        self.log("2026-10-18 01:37:03", "2026-10-18 01:37:45")
        self.assertEqual(self.extras(without=("sample",)), {"name": "Sample Colony", "game": None, "starts": None, "made": None})
        none = game_extras.extras("Another Game", environ=self.environ, root=self.tables)[1]
        self.assertEqual((none["starts"], none["made"]), (None, None))

    def test_rimworlds_sessions_are_the_whole_start_and_a_damaged_one_says_so(self):
        try:
            from phobos_modkit.games.rimworld import startup
        except ImportError:
            self.skipTest("this kit came without RimWorld's own tools")
        folder = self.base / "sessions"
        folder.mkdir()
        (folder / "index.xml").write_text("<index/>", encoding="utf-8")
        (folder / "20261230-044500.xml").write_text(SESSION.format(menu=89500), encoding="utf-8")
        (folder / "20261230-054500.xml").write_text(SESSION.format(menu=0), encoding="utf-8")
        (folder / "20261230-064500.xml").write_bytes(b"\0" * 64)
        starts = startup.starts(folder)
        self.assertEqual([(one["seconds"], one["why"], one["mods"]) for one in starts],
                         [(120.0, "", 12), (None, "the main menu was not reached", 12), (None, "its record is damaged", None)])
        self.assertEqual(starts[0]["ready"], int(datetime(2026, 12, 30, 4, 45, tzinfo=timezone.utc).timestamp()))
        self.assertEqual(startup.starts(folder, {one["id"] for one in starts}), [])


class MadeTests(Home):
    def test_things_made_carry_their_own_name_kind_time_size_and_a_picture_only_where_there_is_one(self):
        ships = self.data / "Ships"
        ships.mkdir()
        (ships / "a1b2.xml").write_text("<ship><name>Blue &amp; &lt;color=red&gt;Gold&lt;/color&gt;</name></ship>", encoding="utf-8-sig")
        (ships / "Unnamed.xml").write_text("<ship/>", encoding="utf-8")
        (ships / "notes.txt").write_text("not a ship", encoding="utf-8")
        os.utime(ships / "a1b2.xml", (3000, 3000))
        os.utime(ships / "Unnamed.xml", (2000, 2000))
        for name, picture in (("one", True), ("two", False)):
            folder = self.install / "wip" / name
            folder.mkdir(parents=True)
            (folder / "item.ini").write_text(f'ID 1\nNAME "Item {name}"\n', encoding="utf-8")
            if picture:
                (folder / "preview.png").write_bytes(b"x" * 9)
            for file in folder.iterdir():
                os.utime(file, (1000, 1000))
        (self.install / "wip" / "empty").mkdir()
        made = self.extras()["made"]
        self.assertEqual([(one["name"], one["kind"]) for one in made["list"]],
                         [("Blue & Gold", "Ship"), ("Unnamed", "Ship"), ("Item two", "Own item"), ("Item one", "Own item")])
        self.assertEqual(made["list"][0]["saved"], "1970-01-01T00:50:00+00:00")
        pictures = {one["name"]: one["picture"] for one in made["list"]}
        self.assertEqual(pictures["Item one"], str(self.install / "wip" / "one" / "preview.png"))
        self.assertIsNone(pictures["Item two"])
        self.assertEqual(set(made["folders"]), {str(ships), str(self.install / "wip")})

    def test_a_folder_with_nothing_in_it_is_no_extra(self):
        (self.data / "Ships").mkdir()
        self.assertIsNone(self.extras()["made"])


class CrashTests(Home):
    def dump(self, name="a.zip", code=0xC0000005, folder=None, program=None, report=None):
        place = folder or self.data / "Crashes"
        place.mkdir(exist_ok=True)
        blob = minidump([1, 2, 3], code, **({"module": (program, 0x7FFE00000000, 0x1000)} if program else {}))
        if name.endswith(".zip"):
            with zipfile.ZipFile(place / name, "w") as archive:
                archive.writestr("crash.dmp", blob)
                if report:
                    archive.writestr("crash.dmp.crashreport.json", json.dumps(report))
        else:
            (place / name).write_bytes(blob)
        return place / name

    def test_a_crash_is_a_time_and_a_sentence_and_is_opened_once(self):
        self.dump()
        first = self.crashes()
        self.assertEqual(first[0]["time"], DUMPED.isoformat(timespec="seconds"))
        self.assertEqual(first[0]["says"], "Sample Colony crashed: it used memory that was not its own (access violation).")
        kept = game_crashes.read_crash
        self.addCleanup(setattr, game_crashes, "read_crash", kept)
        game_crashes.read_crash = lambda path: self.fail("read again")
        self.assertEqual(self.crashes(), first)

    def test_the_method_named_is_the_games_own(self):
        frames = [{"is_managed": "true", "method_name": name, "filename": "x.dll"}
                  for name in ("System.Environment.FailFast(System.String)", "Sample.Engine.Start[[System.__Canon]](Int32)")]
        self.dump(report={"payload": {"process_name": "x", "threads": [{"crashed": "true", "stack_frames": frames}]}})
        self.assertIn("while in Sample.Engine.Start.", self.crashes()[0]["says"])

    def test_windows_own_dump_counts_only_when_the_program_ran_from_the_games_folder(self):
        dumps = self.base / "dumps"
        self.dump("game.exe.1.dmp", folder=dumps, program=str(self.install / "bin" / "game.exe"))
        self.dump("other.exe.2.dmp", folder=dumps, program="C:\\Elsewhere\\game.exe")
        self.assertEqual([one["file"] for one in self.crashes()], ["game.exe.1.dmp"])
        self.assertEqual(len(self.crashes(without=("sample",))), 1)      # not one of the game's rows: any game has it

    def test_two_files_of_one_crash_are_one_crash_and_the_fuller_is_kept(self):
        self.dump("game.exe.1.dmp", folder=self.base / "dumps", program=str(self.install / "game.exe"))
        self.dump("own.zip")
        self.assertEqual([one["file"] for one in self.crashes()], ["own.zip"])

    def test_a_crash_beside_an_unexpected_shutdown_says_so(self):
        self.dump()
        cut = {"lastRunning": DUMPED - timedelta(seconds=50), "cameBack": DUMPED + timedelta(hours=1)}
        near = self.crashes([cut])[0]
        self.assertEqual(near["nearShutdown"], cut["lastRunning"].isoformat(timespec="seconds"))
        self.assertIn("the PC may be the cause and not the game", near["says"])
        far = {"lastRunning": DUMPED - timedelta(minutes=5), "cameBack": DUMPED + timedelta(hours=1)}
        self.assertIsNone(self.crashes([far])[0]["nearShutdown"])

    def test_a_file_that_cannot_be_read_is_still_a_crash_with_a_time(self):
        place = self.data / "Crashes"
        place.mkdir()
        (place / "broken.zip").write_bytes(b"not a zip")
        os.utime(place / "broken.zip", (5000, 5000))
        self.assertEqual(self.crashes()[0]["time"], "1970-01-01T01:23:20+00:00")
        self.assertIn("could not be read", self.crashes()[0]["says"])

    def test_what_failed_is_plain_whatever_the_code(self):
        self.assertEqual(game_crashes.says(crashdump.STACK_OVERFLOW, True), game_crashes.RAN_AWAY)
        self.assertIn("0xC0001234", game_crashes.says(0xC0001234))
        self.assertEqual(game_crashes.says(None), game_crashes.NOT_SAID)


class TableTests(Home):
    def test_every_games_own_table_reads_and_names_only_places_there_are(self):
        found = game_extras.tables({"PHOBOS_MODKIT_GAMES": ""})
        self.assertTrue(found)
        for game, table in found.items():
            with self.subTest(game=game):
                self.assertEqual(set(table) - {"schemaVersion", "description", "game", "starts", "crashes", "made"}, set())
                self.assertTrue(table["game"]["title"] and table["game"]["appId"])
                starts = table.get("starts")
                rows = [*table.get("crashes", ()), *table.get("made", ()), *([starts.get("log", starts)] if starts else [])]
                for row in rows:
                    game_extras.place_of(row["place"], self.data, self.install, self.environ)
                if starts:
                    self.assertTrue(starts["measures"].endswith(".") and starts["source"].endswith("."))
                for row in table.get("made", ()):
                    re.compile(row.get("name") or "")
                    self.assertTrue(row["kind"] and ("files" in row) != ("holds" in row))
                self.assertEqual(len({row["id"] for row in table.get("made", ())}), len(table.get("made", ())))

    def test_a_place_outside_the_homes_is_refused(self):
        for said in ("C:/Windows", "data:../up", "elsewhere:Folder", "nothing"):
            with self.subTest(said=said), self.assertRaises(game_extras.ExtrasError):
                game_extras.place_of(said, self.data)

    def test_a_game_whose_tools_came_apart_is_read_from_its_package(self):
        package = self.base / "package"
        self.tables = package / "games"
        self.say({**TABLE, "game": {"title": "Apart", "appId": 7}}, "apart")
        (package / "games" / "apart" / "commands.py").write_text("", encoding="utf-8")
        kept = game_packages.folders
        self.addCleanup(setattr, game_packages, "folders", kept)
        game_packages.folders = lambda environ=None: [package]
        self.assertEqual(game_extras.table_for("apart")[0], "apart")
        self.assertEqual(game_extras.table_for("no name", 7, ("apart",)), (None, {}))


class CommandTests(Home):
    def run_it(self, *given):
        out = io.StringIO()
        code = game_files.main([*given, "--json", "--no-redact"], out, self.environ)
        return code, json.loads(out.getvalue())

    def setUp(self):
        super().setUp()
        kept = game_packages.GAMES
        self.addCleanup(setattr, game_packages, "GAMES", kept)
        game_packages.GAMES = self.tables
        apart = game_packages.folders
        self.addCleanup(setattr, game_packages, "folders", apart)
        game_packages.folders = lambda environ=None: []

    def test_both_reports_find_the_game_by_name_and_answer_as_one_envelope(self):
        self.log("2026-10-18 01:37:03", "2026-10-18 01:37:45")
        code, answer = self.run_it("extras", "--name", "Sample Colony")
        self.assertEqual((code, answer["data"]["starts"]["count"], answer["data"]["made"]), (0, 1, None))
        code, answer = self.run_it("crashes", "--name", "Sample Colony", "--without", "sample")
        self.assertEqual((code, answer["data"]["crashes"]), (0, []))

    def test_a_game_steam_lists_no_longer_is_read_where_it_was_left(self):
        (self.base / "Steam" / "steamapps" / "appmanifest_4242.acf").unlink()
        self.log("2026-10-18 01:37:03", "2026-10-18 01:37:45")
        self.assertEqual(self.run_it("extras", "--name", "Sample Colony")[1]["data"]["starts"]["count"], 1)

    def test_the_page_about_the_game_keeps_its_starts_too(self):
        self.log("2026-10-18 01:37:03", "2026-10-18 01:37:45")
        self.run_it("report", "--name", "Sample Colony")
        self.log("2026-10-19 09:00:00", "2026-10-19 09:01:10")
        self.assertEqual(self.run_it("extras", "--name", "Sample Colony")[1]["data"]["starts"]["count"], 2)


if __name__ == "__main__":
    unittest.main()
