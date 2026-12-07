"""patch-watch against the made-up RimWorld install: the watch list, signs in a mod's XML and assemblies, and the states."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_mod_list import FakeRimWorld

from phobos_modkit import patch_watch


def watch(**more):
    one = {"id": "market-flag", "game": "rimworld", "mod": "example.market", "name": "Market", "ours": "src/Guard.cs",
           "waitsFor": "A flag to keep ours out", "retiresAs": "A Def flag", "checked": "2999-01-01",
           "signs": [{"kind": "text", "contains": "keepOut"}]}
    one.update(more)
    return one


class PatchWatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.game = FakeRimWorld(self.tmp.name, ["ludeon.rimworld", "example.market"])
        self.environ = self.game.environ(self.tmp.name)
        self.root = Path(self.tmp.name, "repo")
        (self.root / "config").mkdir(parents=True)
        self.market = self.game.workshop / "1000000001"

    def write(self, *watches, schema=1):
        (self.root / "config" / "patch-watch.json").write_text(json.dumps({"schemaVersion": schema, "watches": list(watches)}),
                                                               encoding="utf-8")

    def rows(self):
        return patch_watch.look(patch_watch.load(self.root), self.environ)

    def test_no_file_is_no_watches_and_a_bad_one_is_refused(self):
        self.assertEqual(patch_watch.load(self.root), [])
        self.write(watch(), schema=2)
        with self.assertRaises(patch_watch.WatchError):
            patch_watch.load(self.root)
        self.write(watch(), watch())
        with self.assertRaises(patch_watch.WatchError):
            patch_watch.load(self.root)
        self.write(watch(signs=[{"kind": "method", "contains": "x"}]))
        with self.assertRaises(patch_watch.WatchError):
            patch_watch.load(self.root)

    def test_waiting_until_a_text_sign_appears_and_ignoring_what_was_there(self):
        self.write(watch())
        self.assertEqual(self.rows()[0]["state"], patch_watch.WAITING)
        (self.market / "Defs").mkdir(exist_ok=True)
        (self.market / "Defs" / "Flags.xml").write_text("<Defs><KeepOutFlag /></Defs>", encoding="utf-8")
        row = self.rows()[0]
        self.assertEqual(row["state"], patch_watch.FOUND)
        self.assertEqual(row["signs"][0]["found"], ["Defs/Flags.xml"])
        self.write(watch(signs=[{"kind": "text", "contains": "keepOut", "ignore": ["Defs/Flags.xml"]}]))
        self.assertEqual(self.rows()[0]["state"], patch_watch.WAITING)

    def test_marking_as_read_moves_checked_and_sets_aside_what_was_seen(self):
        self.write(watch())
        (self.market / "Defs").mkdir(exist_ok=True)
        (self.market / "Defs" / "Flags.xml").write_text("<Defs><KeepOutFlag /></Defs>", encoding="utf-8")
        path = self.root / "config" / "patch-watch.json"
        row = self.rows()[0]
        path.write_text(patch_watch.mark(path.read_text(encoding="utf-8"), row["id"], "2099-01-02", row["signs"]), encoding="utf-8")
        again = self.rows()[0]
        self.assertEqual(again["state"], patch_watch.WAITING)
        self.assertEqual(again["checked"], "2099-01-02")
        text = path.read_text(encoding="utf-8")
        self.assertEqual(patch_watch.mark(text, row["id"], "2099-01-02", again["signs"]), text)
        for bad in (("nobody", "2099-01-02", None), (row["id"], "soon", None),
                    (row["id"], "2099-01-02", [{"kind": "type", "contains": "other", "found": []}])):
            with self.subTest(bad=bad), self.assertRaises(patch_watch.WatchError):
                patch_watch.mark(text, *bad)

    def test_type_and_field_signs_read_the_assemblies(self):
        (self.market / "Assemblies").mkdir(exist_ok=True)
        (self.market / "Assemblies" / "Market.dll").write_bytes(b"made up")
        types = {"Market.Settings": {"fields": {"excludeFromAutoFill": ("prim", "bool")}}, "Market.AutoFillExclusions": {"fields": {}}}
        self.write(watch(signs=[{"kind": "field", "contains": "autofill"}, {"kind": "type", "contains": "Exclusions"}]))
        with mock.patch.object(patch_watch, "read_assembly_types", return_value=types):
            row = self.rows()[0]
        self.assertEqual(row["signs"][0]["found"], ["Market.Settings.excludeFromAutoFill (Market.dll)"])
        self.assertEqual(row["signs"][1]["found"], ["Market.AutoFillExclusions (Market.dll)"])

    def test_a_change_after_checked_is_updated_and_a_missing_mod_says_so(self):
        self.write(watch(checked="2000-01-01"), watch(id="gone", mod="example.nowhere"), watch(id="other", game="no-such-game"))
        (self.market / "About" / "About.xml").touch()
        states = [r["state"] for r in self.rows()]
        self.assertEqual(states, [patch_watch.UPDATED, patch_watch.MISSING, patch_watch.MISSING])

    def test_the_command_prints_json_and_refuses_a_bad_list(self):
        self.write(watch())
        out = io.StringIO()
        self.assertEqual(patch_watch.main(["list", "--root", str(self.root), "--json"], out, self.environ), 0)
        self.assertEqual(json.loads(out.getvalue())["data"]["watches"][0]["id"], "market-flag")
        self.write(watch(checked="today"))
        out = io.StringIO()
        self.assertEqual(patch_watch.main(["list", "--root", str(self.root)], out, self.environ), 1)
        self.assertIn("checked must be a date", out.getvalue())


if __name__ == "__main__":
    unittest.main()
