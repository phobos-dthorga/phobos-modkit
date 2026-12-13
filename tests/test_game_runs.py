"""game-runs (1.194.0): the game started by the tools to check itself, on synthetic installs and a fake game. Nothing starts a real one."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import game_runs
from phobos_modkit.games.rimworld.mod_list import RimWorld
from phobos_modkit.logs.model import Entry, Evidence, LogFile
from test_mod_list import FakeRimWorld, about, need

CONFIG = {"game": "somegame", "argument": "-dthorga-run={kind}:{folder}", "always": ["example.loader"], "fullEveryDays": 7,
          "marks": {"namespace": ["Phobos"], "assembly": ["Phobos*"], "headline": ["[D'thorga *"]},
          "kinds": [{"name": "startup", "what": "The game reaches its main menu."}]}
PRODUCTS = {"schemaVersion": 1, "products": [
    {"id": "game-framework", "kind": "mod", "names": ["D'thorga Framework"], "changelog": "mods/PhobosFramework/CHANGELOG.md",
     "folder": "PhobosFramework", "packageIds": ["PhobosDthorga.Framework"]}]}


def entry(level, headline, *clues):
    return Entry(line=1, level=level, category="", headline=headline, evidence=[Evidence(*c.split(" ", 1)) for c in clues])


class FakeGame:
    """A game adapter as game-runs asks of one; its log is lines of LEVEL|headline|kind value."""
    name, game, processes = "Some Game", "somegame", ("SomeGame.exe",)

    def __init__(self, root):
        self.root = Path(root)
        self.logs = self.root / "Logs"
        self.logs.mkdir(parents=True, exist_ok=True)
        (self.logs / "Player.log").write_text("the player's own log\n", encoding="utf-8")
        self.build = "1.7.5028 rev893"

    def program(self):
        return self.root / "game" / "SomeGame.exe"

    def game_build(self):
        return self.build

    def log_folder(self):
        return self.logs

    def run_mods(self, ours, always=()):
        return ["ludeon.rimworld", *always, *ours], []

    def prepare_run(self, data, ids=None):
        self.prepared = (Path(data), ids)

    def run_arguments(self, data):
        return [f"-data={data}"]

    def run_logs(self, kept, data):
        path = Path(kept) / "Player.log"
        return path if path.is_file() else None

    def parse_log(self, text, name="Player.log"):
        entries = []
        for number, line in enumerate(text.splitlines(), 1):
            level, headline, *clues = line.split("|")
            entries.append(Entry(line=number, level=level, category="", headline=headline,
                                 evidence=[Evidence(*c.split(" ", 1)) for c in clues if c]))
        return LogFile(name=name, layout="fake", entries=entries)


class FindingsTests(unittest.TestCase):
    def setUp(self):
        self.marks = {"namespace": ["Phobos"], "assembly": ["Phobos*"], "headline": ["[D'thorga *"], "category": ["D'thorga *"],
                      "source": [], "file": [], "caller": []}

    def found(self, entries, mods):
        log = LogFile(name="Player.log", layout="fake", entries=entries)
        return game_runs.findings(log, self.marks, {"PhobosFramework"}, {"3500000000"}, {"phobosradio": "PhobosRadioFramework"})

    def test_only_messages_with_our_marks_are_findings_with_the_whole_list(self):
        found, others = self.found([
            entry("ERROR", "Exception in Tick", "namespace Phobos", "file mods:PhobosFramework"),
            entry("ERROR", "Someone else's fault", "namespace SomeoneElse"),
            entry("WARN", "[D'thorga Framework] a warning of ours"),
            entry("ERROR", "Patched by us only", "patch PhobosDthorga.Framework"),
            entry("INFO", "Loaded", "namespace Phobos"),
        ], game_runs.ALL)
        self.assertEqual([f["headline"] for f in found], ["Exception in Tick", "[D'thorga Framework] a warning of ours"])
        self.assertEqual(found[0]["mods"], ["PhobosFramework"])
        self.assertEqual(others, 2)

    def test_with_ours_alone_an_unmarked_error_is_still_not_ours(self):
        found, others = self.found([entry("ERROR", "Someone else's fault", "namespace SomeoneElse"),
                                    entry("WARN", "A warning of someone else's", "namespace SomeoneElse")], game_runs.OURS)
        self.assertEqual(found, [])
        self.assertEqual(others, 1)

    def test_the_mod_is_worked_out_from_the_assembly_that_failed(self):
        found, _ = self.found([entry("ERROR", "Exception in a radio job", "assembly PhobosRadio.dll", "namespace Phobos")], game_runs.ALL)
        self.assertEqual(found[0]["mods"], ["PhobosRadioFramework"])
        found, _ = self.found([entry("ERROR", "From our code, its assembly unknown", "namespace Phobos")], game_runs.ALL)
        self.assertEqual(found[0]["mods"], [])

    def test_a_package_id_of_ours_in_the_message_names_its_mod(self):
        log = LogFile(name="Player.log", layout="fake", entries=[
            entry("ERROR", "Mod PhobosDthorga.Framework has multiple ThoughtDefs named Phobos_X. Skipping.")])
        self.marks["headline"] = ["*PhobosDthorga.*"]
        found, _ = game_runs.findings(log, self.marks, {"PhobosFramework"}, set(), {}, {"PhobosDthorga.Framework": "PhobosFramework"})
        self.assertEqual(found[0]["mods"], ["PhobosFramework"])

    def test_a_name_of_ours_in_the_message_names_its_mod(self):
        """1.233.1: a mod's own note about an error, naming the mod only by its name, held every mod's upload before (the
        owner's report of 13 Dec 2026: PhobosVehicles refused for a Radio Framework fault)."""
        names = {"D'thorga Framework": "PhobosFramework", "D'thorga Radio Framework": "PhobosRadioFramework",
                 "D'thorga Medical": "PhobosMedical", "D'thorga Medical Equipment": "PhobosMedicalEquipment"}
        log = LogFile(name="Player.log", layout="fake", entries=[
            entry("WARN", "The error \"Could not instantiate a GameComponent\" passed through D'thorga code: "
                          "Phobos.Radio.Services.DataChannels.Begin (D'thorga Radio Framework). D'thorga may have caused it",
                  "caller Phobos"),
            entry("ERROR", "A fault in D'thorga Medical Equipment's monitor", "namespace Phobos"),
            entry("ERROR", "D'thorga Frameworks of old", "namespace Phobos")])
        self.marks["caller"] = ["Phobos*"]
        found, _ = game_runs.findings(log, self.marks, {"PhobosFramework"}, set(), {}, {}, names)
        # The longer name wins its words: "D'thorga Framework" is not in "D'thorga Radio Framework", nor Medical in Medical
        # Equipment; and a name is a whole phrase, so "Frameworks" names nothing.
        by_start = {f["headline"][:12]: f["mods"] for f in found}
        self.assertEqual(by_start, {"The error \"C": ["PhobosRadioFramework"], "A fault in D": ["PhobosMedicalEquipment"],
                                    "D'thorga Fra": []})

    def test_our_loggers_category_is_ours(self):
        mine = Entry(line=1, level="WARN", category="D'thorga Medical", headline="a part could not be found")
        found, _ = self.found([mine], game_runs.ALL)
        self.assertEqual(len(found), 1)

    def test_a_workshop_copy_of_ours_is_ours(self):
        found, _ = self.found([entry("ERROR", "Bad texture", "file workshop:3500000000")], game_runs.ALL)
        self.assertEqual(len(found), 1)


class TakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        (self.root / "config" / "game-runs.json").write_text(json.dumps(CONFIG), encoding="utf-8")
        (self.root / "config" / "products.json").write_text(json.dumps(PRODUCTS), encoding="utf-8")
        self.environ = {"PHOBOS_MODKIT_CACHE": str(Path(self.tmp.name) / "cache")}
        self.game = FakeGame(Path(self.tmp.name) / "game-place")
        self.installed = {"PhobosFramework": "0.478.0 installed 2026-12-06T10:00:00+00:00"}
        patcher = mock.patch.object(game_runs, "installed_now", side_effect=lambda root, environ=None: dict(self.installed))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def fake_run(self, log_lines, write_run=True):
        def runner(command, **options):
            self.started = command
            value = next(a for a in command if a.startswith("-dthorga-run="))[len("-dthorga-run="):]
            kind, folder = value.split(":", 1)
            (self.game.logs / "Player.log").replace(self.game.logs / "Player-prev.log")
            (self.game.logs / "Player.log").write_text("\n".join(log_lines) + "\n", encoding="utf-8")
            if write_run:
                Path(folder, "run.json").write_text(json.dumps({"kind": kind, "reachedMainMenu": True, "mods": ["a", "b"]}))
        return runner

    def take(self, lines, mods=game_runs.OURS, write_run=True, apply=True):
        return game_runs.take(self.root, "startup", mods, apply, self.environ, runner=self.fake_run(lines, write_run),
                              running=lambda names: set(), adapter=self.game)

    def test_without_apply_it_only_says_what_it_would_do(self):
        plan = self.take([], apply=False)
        self.assertFalse(plan["applied"])
        self.assertEqual(plan["loads"], 3)
        self.assertTrue(plan["arguments"][1].startswith("-dthorga-run=startup:"))
        self.assertFalse(hasattr(self.game, "prepared"))

    def test_a_clean_run_has_no_findings_and_puts_the_players_log_back(self):
        result = self.take(["INFO|Loaded"])
        self.assertTrue(result["reachedMainMenu"])
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["loaded"], 2)
        self.assertEqual(self.game.prepared[1], ["ludeon.rimworld", "example.loader", "PhobosDthorga.Framework"])
        self.assertEqual((self.game.logs / "Player.log").read_text(encoding="utf-8"), "the player's own log\n")
        self.assertFalse((self.game.logs / "Player-prev.log").exists())
        self.assertTrue(Path(result["log"]).is_file())
        self.assertEqual(game_runs.state(self.root, game_runs.load(self.root), "startup", game_runs.OURS, self.game, self.environ)[0],
                         game_runs.FRESH)

    def test_a_run_is_due_again_once_ours_is_installed_or_the_game_updates(self):
        self.take(["INFO|Loaded"])
        config = game_runs.load(self.root)
        self.installed["PhobosFramework"] = "0.479.0 installed 2026-12-07T10:00:00+00:00"
        self.assertEqual(game_runs.state(self.root, config, "startup", game_runs.OURS, self.game, self.environ)[0], game_runs.DUE)
        self.take(["INFO|Loaded"])
        self.game.build = "1.7.6000 rev1"
        self.assertIn("1.7.6000", game_runs.state(self.root, config, "startup", game_runs.OURS, self.game, self.environ)[1])

    def test_the_whole_list_is_due_weekly(self):
        self.take(["INFO|Loaded"], mods=game_runs.ALL)
        config = game_runs.load(self.root)
        finished = game_runs._time(game_runs.last(self.root, "startup", game_runs.ALL, self.environ)["finished"])
        late = finished + game_runs.timedelta(days=8)
        self.assertEqual(game_runs.state(self.root, config, "startup", game_runs.ALL, self.game, self.environ, late)[0], game_runs.DUE)
        self.assertIsNone(self.game.prepared[1])

    def test_findings_refuse_a_release_of_that_version_only(self):
        result = self.take(["ERROR|Exception in Tick|namespace Phobos|file mods:PhobosFramework"])
        self.assertEqual(len(result["findings"]), 1)
        blockers = game_runs.release_blockers(self.root, "PhobosFramework", "0.478.0", self.environ)
        self.assertEqual(len(blockers), 1)
        self.assertIn("Exception in Tick", blockers[0])
        self.assertEqual(game_runs.release_blockers(self.root, "PhobosFramework", "0.479.0", self.environ), [])
        self.assertEqual(game_runs.release_blockers(self.root, "PhobosRadio", "0.478.0", self.environ), [])

    def changelog(self, version):
        path = self.root / "mods" / "PhobosFramework" / "CHANGELOG.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# Changelog\n\n## [Unreleased]\n\n## [{version}] - 2026-12-13 - Draft\n", encoding="utf-8")

    def test_a_finding_holds_commits_to_its_mod_until_its_version_is_raised(self):
        self.take(["ERROR|Exception in Tick|namespace Phobos|file mods:PhobosFramework"])
        self.changelog("0.478.0")
        holds = game_runs.commit_holds(self.root, ["mods/PhobosFramework/About/About.xml"], environ=self.environ)
        self.assertEqual([("PhobosFramework", "0.478.0")], [(h["mod"], h["version"]) for h in holds])
        self.assertEqual([], game_runs.commit_holds(self.root, ["docs/elsewhere.md"], environ=self.environ), "another file is free")
        self.changelog("0.478.1")
        self.assertEqual([], game_runs.commit_holds(self.root, ["mods/PhobosFramework/CHANGELOG.md"], environ=self.environ),
                         "the commit that raises the version, as a fix does, goes through")

    def test_a_products_paths_are_its_files_too(self):
        products = json.loads(json.dumps(PRODUCTS))
        products["products"][0]["paths"] = ["src/PhobosFramework/**", "src/PhobosFramework.*/**"]
        (self.root / "config" / "products.json").write_text(json.dumps(products), encoding="utf-8")
        self.take(["ERROR|Exception in Tick|namespace Phobos|file mods:PhobosFramework"])
        self.changelog("0.478.0")
        for path, held in (("src/PhobosFramework/Thing.cs", True), ("src/PhobosFramework.Vehicles/Deep/A.cs", True),
                           ("src/PhobosFrameworkOther/A.cs", False)):
            self.assertEqual(held, bool(game_runs.commit_holds(self.root, [path], environ=self.environ)), path)

    def test_a_finding_that_names_no_mod_or_is_accepted_holds_nothing(self):
        result = self.take(["ERROR|Exception in Tick|namespace Phobos|file mods:PhobosFramework", "ERROR|[D'thorga X] it broke"])
        self.changelog("0.478.0")
        self.assertEqual(1, len(game_runs.commit_holds(self.root, ["mods/PhobosFramework/a.xml"], environ=self.environ)[0]["findings"]))
        named = next(f for f in result["findings"] if f["mods"])
        config = dict(CONFIG, accepted=[{"id": named["id"], "mod": "PhobosFramework", "why": "a known fault of the game's"}])
        (self.root / "config" / "game-runs.json").write_text(json.dumps(config), encoding="utf-8")
        self.assertEqual([], game_runs.commit_holds(self.root, ["mods/PhobosFramework/a.xml"], environ=self.environ))
        blockers = game_runs.release_blockers(self.root, "PhobosFramework", "0.478.0", self.environ)
        self.assertEqual(1, len(blockers), "the finding naming no mod still holds the upload; the accepted one does not")
        (self.root / "config" / "game-runs.json").write_text(json.dumps(dict(CONFIG, accepted=[{"id": "x", "mod": "PhobosFramework"}])),
                                                             encoding="utf-8")
        with self.assertRaises(game_runs.GameRunsError):
            game_runs.load(self.root)

    def test_a_run_that_never_reached_the_menu_is_a_finding(self):
        result = self.take(["INFO|Loading"], write_run=False)
        self.assertFalse(result["reachedMainMenu"])
        self.assertEqual(result["findings"][0]["id"], "no-run-file")

    def test_refused_while_the_game_runs(self):
        with self.assertRaisesRegex(game_runs.GameRunsError, "is running"):
            game_runs.take(self.root, "startup", game_runs.OURS, True, self.environ, runner=self.fake_run([]),
                           running=lambda names: {"SomeGame.exe"}, adapter=self.game)

    def test_the_gate_lines_name_each_finding_and_exit_one(self):
        self.take(["ERROR|Exception in Tick|namespace Phobos"])
        out = io.StringIO()
        with mock.patch.object(game_runs, "_adapter", return_value=(self.game, self.game.program())):
            code = game_runs.main(["list", "--root", str(self.root), "--gate"], out, self.environ)
        self.assertEqual(code, game_runs.EXIT_FINDINGS)
        self.assertIn("Game run startup (ours", out.getvalue())
        self.assertIn("Exception in Tick", out.getvalue())

    def test_an_unknown_kind_or_a_missing_list_is_refused(self):
        out = io.StringIO()
        self.assertEqual(game_runs.main(["take", "--root", str(self.root), "--kind", "nothing"], out, self.environ), game_runs.EXIT_REFUSED)
        self.assertIn("no kind of run is named nothing", out.getvalue())
        (self.root / "config" / "game-runs.json").unlink()
        self.assertEqual(game_runs.main(["list", "--root", str(self.root)], io.StringIO(), self.environ), game_runs.EXIT_REFUSED)


class RimWorldRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeRimWorld(self.tmp.name, ["ludeon.rimworld", "example.loader", "example.hostel", "example.ours",
                                                 "example.library", "example.market"])
        about(self.fake.game / "Mods" / "Ours", "example.ours", "Ours", "<modDependencies>" + need("example.library") + "</modDependencies>")
        about(self.fake.game / "Mods" / "Loader", "example.loader", "Loader")
        (self.fake.config / "Mod_1_SomeMod.xml").write_text("<SettingsBlock><thirst>True</thirst></SettingsBlock>", encoding="utf-8")
        (self.fake.config / "Prefs.xml").write_bytes(b"<PrefsData>\r\n  <volumeMaster>0.8</volumeMaster>\r\n"
                                                    b"  <resetModsConfigOnCrash>True</resetModsConfigOnCrash>\r\n</PrefsData>\r\n")
        self.adapter = RimWorld(self.fake.environ(self.tmp.name))

    def test_ours_alone_keeps_the_players_order_with_what_ours_needs(self):
        picked, left_out = self.adapter.run_mods(["Example.Ours", "example.absentmod"], ["example.loader"])
        self.assertEqual(picked, ["ludeon.rimworld", "example.loader", "example.ours", "example.library"])
        self.assertEqual(left_out, ["example.absentmod"])

    def test_the_runs_data_folder_has_its_own_mod_list_and_quiet_settings(self):
        data = Path(self.tmp.name) / "run-data"
        self.adapter.prepare_run(data, ["ludeon.rimworld", "example.ours"])
        written = (data / "Config" / "ModsConfig.xml").read_bytes().decode("utf-8")
        self.assertIn("<li>example.ours</li>", written)
        self.assertNotIn("example.market", written)
        self.assertIn("<knownExpansions>", written)
        self.assertIn("\r\n", written)
        prefs = (data / "Config" / "Prefs.xml").read_bytes().decode("utf-8")
        self.assertIn("<volumeMaster>0</volumeMaster>", prefs)
        self.assertIn("<resetModsConfigOnCrash>False</resetModsConfigOnCrash>", prefs)
        self.assertIn("example.market", (self.fake.config / "ModsConfig.xml").read_text(encoding="utf-8"))
        self.assertIn("<thirst>True</thirst>", (data / "Config" / "Mod_1_SomeMod.xml").read_text(encoding="utf-8"))

    def test_the_data_folder_argument_refuses_what_the_game_cannot_read(self):
        self.assertEqual(self.adapter.run_arguments(Path("K:/cache/run")), [f"-savedatafolder={Path('K:/cache/run')}"])
        with self.assertRaises(ValueError):
            self.adapter.run_arguments(Path("K:/a=b"))

    def test_the_standard_save_is_copied_into_the_runs_own_saves_once(self):
        standard = Path(self.tmp.name) / "standard.rws"
        standard.write_text("<savegame/>", encoding="utf-8")
        data = Path(self.tmp.name) / "run-data"
        self.assertEqual(self.adapter.place_run_save(data, standard), "DthorgaRun")
        placed = data / "Saves" / "DthorgaRun.rws"
        self.assertEqual(placed.read_text(encoding="utf-8"), "<savegame/>")
        stamp = placed.stat().st_mtime_ns
        self.adapter.place_run_save(data, standard)
        self.assertEqual(placed.stat().st_mtime_ns, stamp)


if __name__ == "__main__":
    unittest.main()
