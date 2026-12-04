"""Products: one fixed ID for each mod, tool and program, whatever it is called (1.177.0). Every repository here is a stand-in."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import install_checks, installs, products, products_cli, testpass

BOATS = {"id": "game-boats", "kind": "mod", "names": ["D'thorga Boats", "Phobos Boats"], "folder": "PhobosBoats",
         "changelog": "mods/PhobosBoats/CHANGELOG.md", "packageIds": ["Example.Boats"], "workshopItem": "123456",
         "inRows": ["Boats"]}
RADIO_BOATS = {"id": "game-radio-boats", "kind": "mod", "names": ["D'thorga Radio Boats"], "folder": "PhobosRadioBoats",
               "changelog": "mods/PhobosRadioBoats/CHANGELOG.md", "inRows": ["Radio Boats"]}
OARS = {"id": "game-oars", "kind": "mod", "names": ["D'thorga Oars"], "changelog": "mods/PhobosOars/CHANGELOG.md",
        "mergedInto": "game-boats"}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.repository("first-mods", [BOATS, RADIO_BOATS, OARS])

    def tearDown(self):
        self.tmp.cleanup()

    def repository(self, name, entries, changelogs=True):
        root = Path(self.tmp.name) / name
        (root / "config").mkdir(parents=True)
        (root / "config" / "products.json").write_text(json.dumps({"schemaVersion": 1, "products": entries}), encoding="utf-8")
        for entry in entries:
            if changelogs and not entry.get("mergedInto"):
                path = root / entry["changelog"]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"# {entry['names'][0]} changelog\n", encoding="utf-8")
        return root

    def cli(self, *argv):
        out = io.StringIO()
        code = products_cli.main([*argv, "--json"], out, {"PHOBOS_COMPANION_GAMES": str(self.games())})
        return code, json.loads(out.getvalue())["data"] if out.getvalue() else None

    def games(self):
        path = Path(self.tmp.name) / "games.json"
        path.write_text(json.dumps({"root": self.tmp.name, "games": [
            {"id": "game", "name": "Game", "repositories": [p.name for p in sorted(Path(self.tmp.name).iterdir()) if p.is_dir()]}]}),
            encoding="utf-8")
        return path


class Declared(Fixture):
    def test_a_product_is_found_by_everything_it_goes_by_or_went_by(self):
        found = products.load(self.root)
        for words in ("game-boats", "D'thorga Boats", "phobos boats", "PhobosBoats", "example.BOATS", "123456"):
            self.assertEqual([p.id for p in products.find(found, words)], ["game-boats"], words)
        self.assertEqual(products.find(found, "Boats"), [])

    def test_a_repository_with_no_list_has_none_and_a_wrong_one_is_said(self):
        self.assertEqual(products.load(self.tmp.name), [])
        for wrong in ({**BOATS, "id": "Boats"}, {**BOATS, "kind": "boat"}, {**BOATS, "names": []}, {**BOATS, "colour": "red"}):
            path = self.root / "config" / "products.json"
            path.write_text(json.dumps({"schemaVersion": 1, "products": [wrong]}), encoding="utf-8")
            with self.assertRaises(products.ProductsError):
                products.load(self.root)
            self.assertEqual(products.load_or_none(self.root), [])

    def test_a_whole_list_has_no_problems(self):
        self.assertEqual(products.problems(self.root), [])

    def test_what_is_wrong_is_named(self):
        (self.root / BOATS["changelog"]).write_text("# D'thorga Ships changelog\n", encoding="utf-8")
        (self.root / RADIO_BOATS["changelog"]).unlink()
        extra = self.root / "mods" / "PhobosSails" / "CHANGELOG.md"
        extra.parent.mkdir()
        extra.write_text("# D'thorga Sails changelog\n", encoding="utf-8")
        found = "\n".join(products.problems(self.root))
        self.assertIn("titled D'thorga Ships", found)
        self.assertIn("no changelog at mods/PhobosRadioBoats", found)
        self.assertIn("mods/PhobosSails/CHANGELOG.md belongs to no product", found)

    def test_two_games_may_share_a_name_and_a_folder_but_never_an_id_or_a_package(self):
        other = self.repository("second-mods", [{**BOATS, "id": "other-boats", "packageIds": [], "workshopItem": ""}])
        self.assertEqual(products.repeated([*products.load(self.root), *products.load(other)]), [])
        clash = self.repository("third-mods", [{**BOATS, "workshopItem": ""}])
        found = "\n".join(products.problems(clash, products.load(self.root)))
        self.assertIn("share the ID game-boats", found)
        self.assertIn("share the package ID Example.Boats", found)

    def test_an_ending_names_a_product_somewhere(self):
        root = self.repository("fourth-mods", [{**OARS, "mergedInto": "game-rafts"}])
        self.assertIn("which no repository declares", products.problems(root)[0])


class Commands(Fixture):
    def test_list_gathers_the_games_list_and_which_finds_a_former_name(self):
        code, data = self.cli("list")
        self.assertEqual((code, [p["id"] for p in data["products"]]), (0, ["game-boats", "game-radio-boats", "game-oars"]))
        code, data = self.cli("which", "Phobos Boats")
        self.assertEqual((code, data["products"][0]["name"], data["products"][0]["repository"]), (0, "D'thorga Boats", "first-mods"))
        self.assertEqual(self.cli("which", "Phobos Rafts")[0], 1)

    def test_check_fails_when_something_is_wrong(self):
        self.assertEqual(self.cli("check", "--root", str(self.root))[0], 0)
        (self.root / RADIO_BOATS["changelog"]).unlink()
        self.assertEqual(self.cli("check", "--root", str(self.root))[0], 1)

    def test_a_worktree_is_not_another_repository(self):
        tree = self.repository("lines", [BOATS, RADIO_BOATS, OARS])
        self.assertEqual(self.cli("check", "--root", str(tree))[0], 1)
        (tree / ".git").write_text(f"gitdir: {self.root.as_posix()}/.git/worktrees/lines\n", encoding="utf-8")
        self.assertEqual(self.cli("check", "--root", str(tree))[0], 0)
        self.assertEqual(self.cli("check", "--root", str(self.root))[0], 0)


class Installed(Fixture):
    def test_each_copy_says_its_version_by_its_record_or_its_own_files(self):
        game = Path(self.tmp.name) / "Game"
        (game / "PhobosBoats").mkdir(parents=True)
        (game / "PhobosRadioBoats").mkdir()
        (game / "PhobosBoats" / installs.RECORD).write_text(json.dumps({"format": installs.RECORD_FORMAT, "version": "0.3.0"}),
                                                            encoding="utf-8")

        class Game:
            @staticmethod
            def identity(folder):
                return Path(folder).name, "0.2.0"
        place, real = installs.Place(self.root, {}, Game, game, game), installs.place
        installs.place = lambda root, settings=None, environ=None: place
        try:
            self.assertEqual(products.installed(self.root), {"game-boats": "0.3.0", "game-radio-boats": "0.2.0"})
        finally:
            installs.place = real

    def test_a_repository_that_installs_nothing_has_none(self):
        self.assertEqual(products.installed(self.root), {})


class InTheTestList(Fixture):
    def setUp(self):
        super().setUp()
        (self.root / "docs").mkdir()
        (self.root / "config" / "test-evidence.json").write_text(json.dumps({"doc": "docs/tests.md", "rows": {}}), encoding="utf-8")
        (self.root / "docs" / "tests.md").write_text(
            "| # | What | Passes |\n| --- | --- | --- |\n| 1 | **Sails** (Boats 0.3.0) | Sail |\n"
            "| 2 | **Calls** (Radio Boats 0.3.0) | Call |\n", encoding="utf-8")

    def test_rows_name_products_with_no_names_of_the_lists_own(self):
        evidence = testpass.gather(self.root, [], [])
        self.assertEqual([evidence.versions[r.line] for r in evidence.rows],
                         [{"D'thorga Boats": (0, 3, 0)}, {"D'thorga Radio Boats": (0, 3, 0)}])

    def test_rows_to_look_out_for_are_the_mods_own(self):
        for name, row in (("D'thorga Boats", "1"), ("D'thorga Radio Boats", "2")):
            self.assertEqual([r["id"] for r in install_checks.look_out(self.root, name, "0.2.0", "0.4.0")], [row])


class ThisRepository(unittest.TestCase):
    def test_the_kits_own_products_are_whole(self):
        self.assertEqual(products.problems(Path(__file__).resolve().parents[1]), [])


if __name__ == "__main__":
    unittest.main()
