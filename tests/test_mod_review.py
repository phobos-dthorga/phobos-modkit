"""mod-review (1.215.0), on a made-up RimWorld install in a temporary folder. Nothing reads a real one."""
from datetime import datetime, timezone
import io
import json
import pathlib
import tempfile
import unittest

import support  # noqa: F401  (puts the kit on the path)
from phobos_modkit import mod_review
from phobos_modkit.games.rimworld import mod_review as rimworld_review
from phobos_modkit.manifest import describe
from test_mod_list import FakeRimWorld, mods_config
from test_rimworld_patches import HAVE_DOTNET, REQUIRE, fixture_dll
import shutil

NOW = datetime(2026, 12, 8, tzinfo=timezone.utc)
LATER = datetime(2026, 12, 9, tzinfo=timezone.utc)


def run(environ, *argv, now=NOW):
    out = io.StringIO()
    code = mod_review.main(list(argv) + ["--json"], out=out, environ=environ, now=now)
    return code, json.loads(out.getvalue())


class ModReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.game = FakeRimWorld(self.tmp.name, ["Ludeon.RimWorld", "example.market", "example.hostel"])
        self.environ = self.game.environ(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def changes(self, data):
        return {c["id"]: c for c in data["data"]["changes"]}

    def test_first_review_counts_new_by_first_seen_and_judges_off_mods_as_on(self):
        code, data = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01")
        self.assertEqual(code, 0)
        found = self.changes(data)
        self.assertEqual(found["example.market"]["kind"], mod_review.NEW_ON)
        self.assertEqual(found["example.rival"]["kind"], mod_review.NEW_OFF)
        # Rival is off; switched on, it clashes with Market, which names it incompatible.
        self.assertTrue(any(p["kind"] == "clash" for p in found["example.rival"]["health"]))
        # Needy is off and needs Library, also off: judged alone, it lacks its need.
        self.assertTrue(any(p["kind"] == "needs" for p in found["example.needy"]["health"]))
        self.assertTrue(data["data"]["seeded"])

    def test_accept_writes_only_with_apply_then_switches_show(self):
        run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01")
        code, data = run(self.environ, "accept", "--name", "RimWorld")
        self.assertFalse(data["data"]["applied"])
        self.assertIsNone(run(self.environ, "baseline", "--name", "RimWorld")[1]["data"]["baseline"])
        run(self.environ, "accept", "--name", "RimWorld", "--apply")
        _, data = run(self.environ, "review", "--name", "RimWorld", now=LATER)
        self.assertEqual(data["data"]["changes"], [])
        mods_config(self.game.config / "ModsConfig.xml", ["Ludeon.RimWorld", "example.market", "example.library"])
        _, data = run(self.environ, "review", "--name", "RimWorld", now=LATER)
        found = self.changes(data)
        self.assertEqual(found["example.library"]["kind"], mod_review.SWITCHED_ON)
        self.assertEqual(found["example.hostel"]["kind"], mod_review.SWITCHED_OFF)
        self.assertFalse(data["data"]["seeded"])

    def test_ours_are_listed_apart(self):
        _, data = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01", "--ours", "example.")
        self.assertEqual([c["id"] for c in data["data"]["changes"]], ["ludeon.rimworld"])
        self.assertTrue(data["data"]["ours"])

    @unittest.skipUnless(HAVE_DOTNET or REQUIRE, "needs the .NET SDK")
    def test_harmony_names_the_methods_an_off_mod_shares_with_ours(self):
        dll = fixture_dll()
        for folder in (self.game.workshop / "1000000005", self.game.game / "Mods" / "LocalThing"):
            (folder / "Assemblies").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dll, folder / "Assemblies" / "Fixture.dll")
        _, data = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01", "--ours", "example.local",
                      "--harmony")
        rival = self.changes(data)["example.rival"]["harmony"]
        self.assertGreater(rival["patches"], 0)
        kill = [s for s in rival["shared"] if s["target"] == "Game.Pawn.Kill" and s["canSkip"]]
        self.assertTrue(kill)
        self.assertEqual(kill[0]["ours"], ["Local Thing"])
        self.assertEqual(self.changes(data)["ludeon.rimworld"]["harmony"]["patches"], 0)   # Core has no assemblies of its own
        self.assertFalse([n for n in data["data"]["notes"] if "could not be read" in n])
        # One of ours half written: what it patches is missing from every mod's shared methods, and the review says so (1.344.1).
        held = self.game.game / "Mods" / "LocalThing" / "Assemblies" / "Fixture.dll"
        held.write_bytes(dll.read_bytes()[:2048])
        _, data = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01", "--ours", "example.local",
                      "--harmony")
        self.assertEqual(self.changes(data)["example.rival"]["harmony"]["shared"], [])
        said = [n for n in data["data"]["notes"] if "1 of the 2 assemblies looked at could not be read" in n]
        self.assertEqual(len(said), 1)
        self.assertIn("Local Thing's Fixture.dll (", said[0])

    def test_defs_name_clashes_patches_both_ways_topics_and_ties_without_touching_the_game(self):
        def write(path, text):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

        ours = self.game.game / "Mods" / "LocalThing"
        rival = self.game.workshop / "1000000005"
        write(ours / "Defs" / "Things.xml", '<Defs><ThingDef><defName>Lamp</defName></ThingDef>'
              '<ThingDef><defName>Set</defName><comps><li Class="Phobos.CompRadio" /></comps></ThingDef>'
              '<Example.RadioDef><defName>Band</defName></Example.RadioDef></Defs>')
        write(ours / "Patches" / "Rival.xml", '<Patch><Operation Class="PatchOperationAdd">'
              '<xpath>Defs/ThingDef[defName="Helicopter_Blue"]/comps</xpath><value /></Operation></Patch>')
        write(rival / "Defs" / "Things.xml", '<Defs><ThingDef><defName>Lamp</defName></ThingDef>'
              '<ThingDef><defName>Helicopter_Blue</defName><comps><li Class="Phobos.CompRadio" /></comps></ThingDef>'
              '<Example.RadioDef><defName>Band2</defName></Example.RadioDef></Defs>')
        write(rival / "Patches" / "Ours.xml", '<Patch><Operation Class="PatchOperationReplace">'
              '<xpath>Defs/ThingDef[defName="Set"]/label</xpath><value /></Operation></Patch>')
        repo = pathlib.Path(self.tmp.name, "repo")
        write(repo / "config" / "mod-review.json", json.dumps({"ourNamespaces": ["Phobos"], "topics": {
            "aircraft": {"words": ["Helicopter"]}, "weather": {"defTypes": ["WeatherDef"]}}}))
        write(repo / "mods" / "Ours" / "About" / "About.xml", "<ModMetaData><packageId>example.local</packageId>"
              "<loadAfter><li>example.rival</li></loadAfter></ModMetaData>")
        config = self.game.config / "ModsConfig.xml"
        mods_config(config, ["Ludeon.RimWorld", "example.market", "example.local"])
        before = config.read_bytes()
        _, data = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01", "--ours", "example.local",
                      "--defs", "--repo", str(repo), "--dump", str(pathlib.Path(self.tmp.name, "none.xml")))
        self.assertEqual(config.read_bytes(), before)            # the game's own list is only read
        found = self.changes(data)["example.rival"]["defs"]
        self.assertEqual(found["defs"], 3)
        self.assertEqual([(c["def"], c["ours"], c["wins"]) for c in found["clashes"]], [("Lamp", "Local Thing", True)])
        self.assertEqual([p["def"] for p in found["patchesOurs"]], ["Set"])
        self.assertEqual([p["def"] for p in found["oursPatch"]], ["Helicopter_Blue"])
        self.assertEqual([t["topic"] for t in found["topics"]], ["aircraft"])
        self.assertEqual(found["usesOurs"], ["Example.RadioDef", "Phobos.CompRadio"])
        self.assertTrue(found["tied"])
        self.assertNotIn("patched", found)
        self.assertTrue(any("patched-Defs" in n for n in data["data"]["notes"]))

    def test_defs_say_how_many_of_a_mods_defs_the_game_wrote_and_warn_of_an_old_file(self):
        rival = self.game.workshop / "1000000005" / "Defs"
        rival.mkdir(parents=True)
        (rival / "Things.xml").write_text('<Defs><ThingDef><defName>Lamp</defName></ThingDef>'
                                          '<ThingDef><defName>Chair</defName></ThingDef></Defs>', encoding="utf-8")
        dump = pathlib.Path(self.tmp.name, "PatchedDefs.xml")
        dump.write_text('<Defs><ThingDef><defName>Lamp</defName></ThingDef></Defs>', encoding="utf-8")
        found, notes, _ = rimworld_review.defs(self.adapter(), [self.mod("example.rival")], ["Ludeon.RimWorld"], [], self.environ,
                                               dump=str(dump), newest=dump.stat().st_mtime + 60)
        self.assertEqual(found["example.rival"]["patched"], {"defs": 2, "seen": 1})
        self.assertTrue(any("older than the newest mod" in n for n in notes))
        self.assertNotIn("topics", found["example.rival"])              # no repository named, no hints

    def adapter(self):
        from phobos_modkit.games import mod_list_adapter, mod_list_game
        return mod_list_adapter(mod_list_game("RimWorld"), self.environ)

    def mod(self, package_id):
        return next(m for m in self.adapter().installed() if m.id.lower() == package_id)

    @unittest.skipUnless(HAVE_DOTNET or REQUIRE, "needs the .NET SDK")
    def test_defs_find_types_our_code_reads_by_name_and_their_namesakes(self):
        rival = self.game.workshop / "1000000005"
        (rival / "Assemblies").mkdir(parents=True)
        shutil.copyfile(fixture_dll(), rival / "Assemblies" / "Fixture.dll")
        repo = pathlib.Path(self.tmp.name, "repo")
        (repo / "src").mkdir(parents=True)
        (repo / "src" / "Tie.cs").write_text(
            'class Tie { static object a = AccessTools.TypeByName("Game.Map");\n'
            '  static object b = AccessTools.Method("Other.Pawn:Kill"); }\n', encoding="utf-8")
        (repo / "config").mkdir()
        (repo / "config" / "mod-review.json").write_text("{}", encoding="utf-8")
        _, data = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01", "--defs", "--repo", str(repo))
        checked = {"namesakesChecked": {"Game.Pawn": "swapped in at start-up for one we read"}}
        (repo / "config" / "mod-review.json").write_text(json.dumps(checked), encoding="utf-8")
        _, later = run(self.environ, "review", "--name", "RimWorld", "--since", "2026-12-01", "--defs", "--repo", str(repo))
        self.assertEqual(self.changes(later)["example.rival"]["defs"]["namesakes"][0]["checked"],
                         "swapped in at start-up for one we read")
        found = self.changes(data)["example.rival"]["defs"]
        self.assertEqual([r["type"] for r in found["readsByName"]], ["Game.Map"])
        self.assertEqual(found["readsByName"][0]["where"], "src/Tie.cs:1")
        self.assertTrue(found["tied"])                                   # tied by code, though no About.xml names it
        self.assertEqual([(n["type"], n["ours"], n["handled"]) for n in found["namesakes"]],
                         [("Game.Pawn", ["Other.Pawn"], False)])

    def test_record_writes_a_skeleton_only_with_apply_and_never_over_a_file(self):
        out = pathlib.Path(self.tmp.name, "docs", "review.md")
        _, data = run(self.environ, "record", "--name", "RimWorld", "--since", "2026-12-01", "--out", str(out))
        self.assertFalse(data["data"]["applied"])
        self.assertFalse(out.exists())
        code, data = run(self.environ, "record", "--name", "RimWorld", "--since", "2026-12-01", "--out", str(out), "--apply")
        self.assertEqual(code, 0)
        text = out.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# New mods since 2026-12-01"))
        for heading in ("## Read this first", "## The review", "### New, switched off", "## Questions for the owner",
                        "## Who chose what", "## Sources"):
            self.assertIn(heading, text)
        self.assertIn("`mod-review review --name RimWorld --since 2026-12-01`", text)
        code, data = run(self.environ, "record", "--name", "RimWorld", "--since", "2026-12-01", "--out", str(out), "--apply")
        self.assertEqual(code, mod_review.EXIT_REFUSED)

    def test_manifest_says_record_writes(self):
        described = describe("mod-review", "phobos_modkit.mod_review", "")
        effects = {r["name"]: (r["effect"], r["when"]) for r in described["reports"]}
        self.assertEqual(effects["record"], ("writes", "--apply"))
        self.assertEqual(effects["review"], ("reads-online", "--online"))

    def test_diff_sees_updates_and_removals(self):
        was = {"mods": {"a": {"id": "A", "name": "A", "on": True, "updated": 1}, "b": {"id": "B", "name": "B", "on": False}}}
        now = {"mods": {"a": {"id": "A", "name": "A", "on": True, "updated": 2}}}
        kinds = {c.id: c.kind for c in mod_review.diff(was, now)}
        self.assertEqual(kinds, {"A": mod_review.UPDATED, "B": mod_review.REMOVED})

    def test_unknown_game_is_refused(self):
        code, data = run(self.environ, "review", "--name", "Not A Game")
        self.assertEqual(code, mod_review.EXIT_REFUSED)
        self.assertFalse(data["data"]["ok"])

    def test_manifest_says_accept_writes(self):
        described = describe("mod-review", "phobos_modkit.mod_review", "")
        self.assertTrue(described)


if __name__ == "__main__":
    unittest.main()
