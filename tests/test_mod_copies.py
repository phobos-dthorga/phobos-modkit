"""One mod, its copies and its IDs (1.335.0; phobos-rimworld's slice cg-s2.1), on synthetic installs in a temporary folder."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support
from test_mod_list import FakeRimWorld, about, mods_config
from phobos_modkit import mod_list as core
from phobos_modkit import mod_list_cli as cli
from phobos_modkit import mod_review
from phobos_modkit.games.rimworld import loading
from phobos_modkit.games.rimworld.mod_list import RimWorld
from phobos_modkit.games.zomboid.mod_list import Zomboid

HOSTEL = "1000000002"


class Copies(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fake = FakeRimWorld(self.tmp.name, ["ludeon.rimworld", "example.hostel"])
        self.own = self.fake.game / "Mods" / "MyHostel"
        about(self.own, "Example.Hostel", "Hostel, my own", "<url>https://example.org/hostel</url>")
        self.environ = self.fake.environ(self.tmp.name)

    def active(self, *ids):
        mods_config(self.fake.config / "ModsConfig.xml", ids)

    def row(self, key="example.hostel"):
        data = cli.mods_data(RimWorld(self.environ), self.environ)
        return next(m for m in data["mods"] if m["key"] == key)

    def found(self):
        adapter = RimWorld(self.environ)
        installed = core.Installed(adapter, adapter.installed())
        problems = [core.problem_data(p) for p in core.check(adapter, adapter.lists()[0], installed, {})]
        return [p for p in problems if p["kind"] == "copies"]

    def test_the_one_rule_tells_which_copy_an_entry_loads(self):
        def workshop(copy):
            return copy.startswith("w")
        for listed, copies, loaded in (("x", ["w1", "own"], "own"), ("x_steam", ["own", "w1"], "w1"), ("X_Steam ", ["own"], None),
                                       ("x", ["w1", "w2"], "w1"), ("x", [], None), ("x_steam", [], None)):
            self.assertEqual(loading.copy_loaded(listed, copies, workshop), loaded, (listed, copies))

    def test_one_row_a_mod_with_every_copy_and_the_one_that_loads(self):
        row = self.row()
        self.assertEqual((row["source"], row["name"]), ("local", "Hostel, my own"))
        self.assertEqual([(c["source"], c["workshop_id"], c["loads"], c["listed"]) for c in row["copies"]],
                         [("local", "", True, "example.hostel"), ("workshop", HOSTEL, False, "example.hostel_steam")])
        self.active("ludeon.rimworld", "example.hostel_steam")
        row = self.row()
        self.assertEqual((row["source"], row["workshop_id"]), ("workshop", HOSTEL))
        self.assertEqual([c["loads"] for c in row["copies"]], [False, True])
        self.assertEqual(len(self.row("example.library")["copies"]), 1)

    def test_a_list_that_says_which_copy_gets_a_note_and_one_that_cannot_a_warning(self):
        (note,) = self.found()
        self.assertEqual(note["severity"], core.NOTE)
        self.assertIn(str(self.own), note["why"])
        self.assertIn(HOSTEL, note["why"])
        self.assertIn("It loads your own copy", note["why"])
        about(self.fake.game / "Mods" / "MyHostelAgain", "example.hostel", "Hostel, again")
        (warning,) = self.found()
        self.assertEqual((warning["severity"], warning["id"]), (core.WARNING, "example.hostel"))
        self.assertIn("3 times", warning["title"])

    def test_several_named_copies_share_one_note(self):
        about(self.fake.game / "Mods" / "MyLibrary", "example.library", "Library, my own")
        self.active("ludeon.rimworld", "example.hostel", "example.library_steam")
        (note,) = self.found()
        self.assertEqual((note["severity"], note["title"]), (core.NOTE, "2 mods have more than one copy on this PC."))

    def test_unsubscribing_leaves_a_mod_on_when_its_own_copy_is_the_one_that_loads(self):
        def switched_off():
            out = io.StringIO()
            cli.main(["unsubscribe", "--name", "RimWorld", "--list", "active", "--item", HOSTEL, "--json"], self.environ, out)
            return json.loads(out.getvalue())["data"]["switched_off"]
        self.assertEqual(switched_off(), [])
        self.active("ludeon.rimworld", "example.hostel_steam")
        self.assertEqual(switched_off(), ["example.hostel"])

    def test_the_memory_keeps_every_copy_in_the_same_format(self):
        path = Path(self.tmp.name) / "remembered.json"
        adapter = RimWorld(self.environ)
        path.write_text(json.dumps({"format": 1, "mods": {"old.mod": {"id": "old.mod", "first_seen": "2026-01-01"}}}),
                        encoding="utf-8")
        known = core.remember(path, adapter, adapter.installed())
        self.assertIn("old.mod", known)
        self.assertEqual([c["source"] for c in known["example.hostel"]["copies"]], ["local", "workshop"])
        self.assertEqual(known["example.hostel"]["workshop_id"], HOSTEL)

    def test_links_are_the_workshop_page_and_another_page_of_its_own(self):
        item = "https://steamcommunity.com/sharedfiles/filedetails/?id="

        def mod(url, number=""):
            return core.Mod("a", "A", "local", workshop_id=number, url=url)
        self.assertEqual(self.row()["links"], [{"kind": "own", "url": "https://example.org/hostel"}])
        self.assertEqual(self.row("example.library")["links"], [{"kind": "workshop", "url": item + "1000000004"}])
        self.assertEqual(len(core.links_of(mod(item + "1000000004&searchtext=a", "1000000004"))), 1)
        self.assertEqual(len(core.links_of(mod(item + "10000000041", "1000000004"))), 2)
        for refused in ("", "example.org", "javascript:alert(1)", "file:///C:/x", "https://a:b@example.org",
                        "https://example.org/a b"):
            self.assertEqual(core.links_of(mod(refused)), [], refused)

    def test_two_copies_never_read_as_an_update(self):
        adapter = RimWorld(self.environ)
        mods = adapter.installed()

        def entry(ids, time):
            return mod_review.snapshot(adapter, mods, ids, {HOSTEL: time})

        def kinds(before, after):
            return [c.kind for c in mod_review.diff(before, after)]
        mine, theirs = ["example.hostel"], ["example.hostel_steam"]
        self.assertEqual(kinds(entry(mine, 1), entry(mine, 2)), [])            # the Workshop's copy is not the one that loads
        self.assertEqual(kinds(entry(mine, 1), entry(theirs, 1)), [])
        self.assertEqual(kinds(entry(theirs, 1), entry(theirs, 2)), [mod_review.UPDATED])
        self.assertEqual(kinds(entry(mine, 1), entry(theirs, 2)), [mod_review.UPDATED])
        old = entry(theirs, 1)
        for kept in old["mods"].values():
            kept.pop("copies")                                                  # a baseline from before
        self.assertEqual(kinds(old, entry(theirs, 2)), [mod_review.UPDATED])
        self.assertEqual(kinds(old, entry(mine, 2)), [])


class ZomboidItems(unittest.TestCase):
    def test_an_item_with_several_mods_names_them_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            steam, data = Path(tmp) / "steam", Path(tmp) / "Zomboid"
            apps = steam / "steamapps"
            for name in ("Boats", "Oars"):
                folder = apps / "workshop" / "content" / "108600" / "2000000001" / "mods" / name
                folder.mkdir(parents=True)
                (folder / "mod.info").write_text(f"name={name}\nid={name}\n", encoding="utf-8")
            (apps / "appmanifest_108600.acf").write_text('"AppState" {}', encoding="utf-8")
            data.mkdir()
            environ = support.isolated_environ(tmp, PHOBOS_MOD_LIST=str(Path(tmp) / "list"))
            adapter = Zomboid(environ, None, data, steam)
            here = cli._by_number(adapter.installed())
            self.assertEqual(cli._item_words(here["2000000001"])["name"], "Boats, Oars")
            rows = cli.mods_data(adapter, environ)["mods"]
            self.assertEqual({r["name"]: r["item_mods"] for r in rows}, {"Boats": ["Oars"], "Oars": ["Boats"]})


if __name__ == "__main__":
    unittest.main()
