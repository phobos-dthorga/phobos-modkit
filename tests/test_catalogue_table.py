"""doc-tables' catalogue kind: every thing of a type, with its picture, name and a line picked from its description, from a made-up mod."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import catalogue_table, doc_tables

ABOUT = """<?xml version="1.0" encoding="utf-8"?>
<ModMetaData><name>Example</name><packageId>Example.Mod</packageId><supportedVersions><li>1.7</li></supportedVersions></ModMetaData>
"""
DEFS = """<?xml version="1.0" encoding="utf-8"?>
<Defs>
  <Example.KettleFittingDef>
    <defName>Fit_Spout</defName><label>long spout</label><iconPath>Example/Spout</iconPath>
    <description>A longer spout. It pours
      without a drip.</description>
  </Example.KettleFittingDef>
  <Example.KettleFittingDef>
    <defName>Fit_Whistle</defName><label>whistle | loud</label>
    <description>A brass whistle: it calls the cook, once; then it stops.</description>
  </Example.KettleFittingDef>
  <Example.KettleFittingDef>
    <defName>Fit_Lid</defName><label>lid</label><overlay><texPath>Example/Lid</texPath></overlay>
    <description>A lid. It keeps the heat in.</description>
  </Example.KettleFittingDef>
</Defs>
"""
PAGE = "# Kettles\n\nWords of its own.\n\n<!-- generated: table kettles -->\n<!-- end generated -->\n\nWords after.\n"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        write(self.root / "mods/Example/About/About.xml", ABOUT)
        write(self.root / "mods/Example/Defs/Fittings.xml", DEFS)
        write(self.root / "mods/Example/Textures/Example/Spout.png", "not really")
        write(self.root / "mods/Example/Textures/Example/Lid_south.png", "not really")
        write(self.root / "docs/guide/kettles.md", PAGE)
        self.options = {"game": "rimworld", "types": ["KettleFittingDef"], "heading": "Fitting", "sentence": 2,
                        "groups": [{"title": "Pouring", "words": "For the table.", "things": ["Fit_Spout"]},
                                   {"title": "The rest", "heading": "Part", "things": ["Fit_*"]}]}

    def tearDown(self):
        self.temp.cleanup()

    def run_it(self, *args):
        write(self.root / "config/doc-tables.json", json.dumps({"schemaVersion": 1, "tables": [
            {"doc": "docs/guide/kettles.md", "kind": "catalogue", "name": "kettles", "options": self.options}]}))
        out = io.StringIO()
        code = doc_tables.main(["--root", str(self.root), "--json", *args], out=out)
        return code, json.loads(out.getvalue())["data"]

    def page(self):
        return (self.root / "docs/guide/kettles.md").read_text(encoding="utf-8")

    def test_check_fails_until_written_and_rows_come_from_the_files(self):
        self.options["groups"][1]["things"] = ["Fit_Whistle", "Fit_Lid"]
        self.assertEqual(self.run_it()[0], doc_tables.EXIT_FAILED)
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_OK, data["problems"])
        text = self.page()
        self.assertIn("## Pouring\n\nFor the table.\n\n| Picture | Fitting | What it does |\n| --- | --- | --- |\n"
                      '| <img src="../../mods/Example/Textures/Example/Spout.png" width="48" alt=""> | **Long spout** | '
                      "It pours without a drip |\n", text)
        # One sentence only: the usual second gives way to it. No picture named: an empty cell, and it is reported.
        self.assertIn("| Picture | Part | What it does |", text)
        self.assertIn("| | **Whistle \\| loud** | A brass whistle: it calls the cook, once; then it stops |", text)
        self.assertIn('Lid_south.png" width="48" alt=""> | **Lid** | It keeps the heat in |', text)
        self.assertEqual(data["tables"][0]["found"]["noPicture"], ["whistle | loud"])
        self.assertTrue(text.startswith("# Kettles\n\nWords of its own.\n"))
        self.assertTrue(text.endswith("Words after.\n"))
        self.assertEqual(self.run_it()[0], doc_tables.EXIT_OK)

    def test_a_thing_in_two_groups_is_refused_and_the_page_left_alone(self):
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertIn("`Fit_Spout` is in two groups", data["problems"][0])
        self.assertEqual(self.page(), PAGE)

    def test_a_new_thing_in_no_group_fails_until_it_is_placed_or_left_out(self):
        self.options["groups"] = [{"title": "Pouring", "things": ["Fit_Spout", "Fit_Lid"]}]
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertIn("in no group: whistle | loud (`Fit_Whistle`)", data["problems"][0])
        self.options["leave"] = {"Fit_Whistle": "never offered"}
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_OK, data["problems"])
        self.assertNotIn("histle", self.page())

    def test_names_that_are_not_there_are_said(self):
        self.options["groups"][1]["things"] = ["Fit_Whistle", "Fit_Lid", "Fit_Gone"]
        self.options.update(lines={"Fit_Old": 1}, notes={"Fit_Older": "x"}, leave={"Fit_Oldest": "x"})
        said = " ".join(self.run_it()[1]["problems"])
        for name in ("Fit_Gone", "Fit_Old`", "Fit_Older`", "Fit_Oldest`"):
            self.assertIn(name, said)

    def test_a_pick_past_the_description_is_said_not_guessed(self):
        self.options["groups"][1]["things"] = ["Fit_Whistle", "Fit_Lid"]
        self.options["lines"] = {"Fit_Lid": 3}
        self.assertIn("lid (`Fit_Lid`): its description has 2 sentences, so no sentence 3", self.run_it()[1]["problems"][0])

    def test_picks(self):
        text = "First one. The bell rings: it calls, loudly; then stops. Is it 1.5 m?"
        for wanted, line in ((1, "First one"), ("2 to :", "The bell rings"), ("2 from :", "It calls, loudly; then stops"),
                             ("2 from ;", "Then stops"), (3, "Is it 1.5 m?")):
            self.assertEqual(catalogue_table.pick(text, wanted), line)
        self.assertEqual(catalogue_table.pick("Only one.", 2, usual=True), "Only one")
        for wanted in ("two", "1 to :", 0, 4):
            with self.assertRaises(catalogue_table.PickError):
                catalogue_table.pick(text, wanted)
        with self.assertRaises(catalogue_table.PickError):
            catalogue_table.pick("", 1)

    def trees(self):
        """Two trucks with a tree each, a parts bill with keyed `nodes` that are no upgrades, and a second mod whose picture they use."""
        def tree(truck, extra=""):
            return f"""<Example.TruckDef><defName>{truck}</defName><label>{truck.lower()} truck</label></Example.TruckDef>
  <Example.UpgradeTreeDef><defName>{truck}_Tree</defName><nodes>
    <li><key>Cab</key><label>armoured cab</label><icon>Example/Plate</icon><description>Plates. Bullets stop at the cab.</description></li>
    <li><key>Skirts</key><label>skirts</label><description>Plates along the {truck}. They show.</description></li>{extra}
  </nodes></Example.UpgradeTreeDef>
  <Example.BillDef><defName>Bill_{truck}</defName><label>parts</label><nodes><li><key>Cab</key></li></nodes></Example.BillDef>"""
        write(self.root / "mods/Example/Defs/Trucks.xml", '<?xml version="1.0" encoding="utf-8"?>\n<Defs>' + tree("Tipper") + tree(
            "Tanker", "<li><key>Tank</key><label>tank</label><description>It holds water.</description><goesOn><li>Tanker</li>"
                      "<li>Tipper</li></goesOn></li>") + "</Defs>")
        write(self.root / "mods/Library/About/About.xml", ABOUT.replace("Example.Mod", "Example.Library"))
        write(self.root / "mods/Library/Textures/Example/Plate.png", "not really")
        write(self.root / "mods/Library/Defs/Tree.xml", '<?xml version="1.0" encoding="utf-8"?>\n<Defs><UpgradeTreeDef><defName>Lib_Tree'
              "</defName><nodes><li><key>Own</key><label>own</label></li></nodes></UpgradeTreeDef></Defs>")
        self.options = {"game": "rimworld", "types": ["UpgradeNode"], "folders": ["mods/Library", "mods/Example"], "from": ["mods/Example"],
                        "holders": {"Tanker_Tree.*": "Tanker", "Tipper_Tree.*": "Tipper"}, "lines": {"*.Cab": 2, "Tanker_Tree.Skirts": 2},
                        "notes": {"*.Cab": "with Other Mod"},
                        "groups": [{"title": "Shared", "fits": "Goes on", "things": ["*.Cab", "*.Skirts"]},
                                   {"title": "The tanker", "things": ["Tanker_Tree.*"]}]}
        self.options["groups"][1]["things"] = ["Tanker_Tree.Tank"]

    def test_one_upgrade_many_things_offer_is_one_row_naming_them(self):
        self.trees()
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_OK, data["problems"])     # and so neither the bills' nodes nor the library's were read
        text = self.page()
        self.assertIn("| Picture | Name | What it does | Goes on |\n| --- | --- | --- | --- |\n"
                      '| <img src="../../mods/Library/Textures/Example/Plate.png" width="48" alt=""> | **Armoured cab** (with Other Mod) | '
                      "Bullets stop at the cab | Tanker truck, Tipper truck |\n", text)     # in the order of `holders`
        # A line of their own keeps them apart; the exact name's pick is taken before a pattern's would be.
        self.assertIn("| | **Skirts** | Plates along the Tipper | Tipper truck |\n| | **Skirts** | They show | Tanker truck |", text)
        self.assertIn("## The tanker\n\n| Picture | Name | What it does |\n| --- | --- | --- |\n| | **Tank** | It holds water |", text)
        self.assertEqual({k: data["tables"][0]["found"][k] for k in ("things", "rows", "noPicture")},
                         {"things": 5, "rows": 4, "noPicture": ["skirts", "tank"]})

    def test_what_it_goes_on_may_be_a_fact_of_its_own(self):
        self.trees()
        self.options.update(holders="refs:goesOn", leave={"*.Cab": "another page", "*.Skirts": "another page"}, lines={}, notes={})
        self.options["groups"] = [{"title": "All", "fits": "Goes on", "things": ["Tanker_Tree.*"]}]
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_OK, data["problems"])
        self.assertIn("| | **Tank** | It holds water | Tanker truck, Tipper truck |", self.page())
        self.options["leave"].pop("*.Skirts")
        self.options["groups"][0]["things"] = ["*.Skirts", "Tanker_Tree.*"]
        self.assertIn("its files say nothing at `refs:goesOn`", self.run_it()[1]["problems"][0])

    def test_a_shared_row_must_say_what_it_goes_on(self):
        self.trees()
        self.options["holders"] = {"Tipper_Tree.*": "Gone", "Old_*": "Tipper"}
        said = " ".join(self.run_it("--write")[1]["problems"])
        for words in ("armoured cab (`Tipper_Tree.Cab`): it goes on `Gone`, which has no name", "`holders` names `Old_*`",
                      "armoured cab (`Tanker_Tree.Cab`): its group says what each goes on, and `holders` has no match for it"):
            self.assertIn(words, said)
        self.assertEqual(self.page(), PAGE)

    def test_from_names_a_folder_with_nothing_in_it(self):
        self.trees()
        self.options["from"] = ["mods/Exam"]          # a folder, never the start of another's name
        self.assertIn("(from mods/Exam)", self.run_it()[1]["problems"][0])

    def test_a_game_with_no_reader_says_so(self):
        self.options["game"] = "nogame"
        code, data = self.run_it("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertIn("no game adapter reads nogame's data files yet", data["problems"][0])


if __name__ == "__main__":
    unittest.main()
