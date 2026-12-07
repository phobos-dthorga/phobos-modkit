"""mod-review (1.215.0), on a made-up RimWorld install in a temporary folder. Nothing reads a real one."""
from datetime import datetime, timezone
import io
import json
import tempfile
import unittest

import support  # noqa: F401  (puts the kit on the path)
from phobos_modkit import mod_review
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
