"""doc-tables' fact-cells: chosen columns of a hand-written table filled from a made-up mod's Defs, patches and settings."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import doc_tables, fact_cells
from phobos_modkit.mod_settings import Setting

ABOUT = """<?xml version="1.0" encoding="utf-8"?>
<ModMetaData><name>Example</name><packageId>Example.Mod</packageId><supportedVersions><li>1.7</li></supportedVersions></ModMetaData>
"""
LOAD_FOLDERS = """<?xml version="1.0" encoding="utf-8"?>
<loadFolders><v1.7><li>Common</li><li IfModActive="Other.Mod">Mods/Other</li></v1.7></loadFolders>
"""
DEFS = """<?xml version="1.0" encoding="utf-8"?>
<Defs>
  <ThingDef Name="MachineBase" Abstract="True"><costList><Steel>10</Steel></costList></ThingDef>
  <ThingDef ParentName="MachineBase">
    <defName>Example_Radio</defName>
    <label>radio desk</label>
    <costList><ComponentIndustrial>3</ComponentIndustrial></costList>
    <researchPrerequisites><li>Example_Radio</li><li MayRequire="other.mod">OtherResearch</li></researchPrerequisites>
    <comps><li Class="CompProperties_Power"><basePowerConsumption>150</basePowerConsumption></li></comps>
  </ThingDef>
  <SoundDef><defName>Example_Radio</defName></SoundDef>
  <ResearchProjectDef><defName>Example_Radio</defName><label>local radio</label><prerequisites><li>Electricity</li></prerequisites></ResearchProjectDef>
  <ThingDef><defName>Example_WireA</defName><label>fan wires</label><costList><Steel>5</Steel></costList></ThingDef>
  <ThingDef><defName>Example_WireB</defName><label>fan wires</label><costList><Steel>30</Steel></costList></ThingDef>
</Defs>
"""
TIE_IN = """<?xml version="1.0" encoding="utf-8"?>
<Patch>
  <Operation Class="PatchOperationSequence"><operations>
    <li Class="PatchOperationReplace">
      <xpath>Defs/ThingDef[defName="Other_Bomb" or defName="Other_BigBomb"]/costList</xpath>
      <value><costList><Steel>280</Steel><Example_Fill>8</Example_Fill></costList></value>
    </li>
    <li Class="PatchOperationAdd">
      <xpath>Defs</xpath>
      <value><ThingDef><defName>Example_Fill</defName><label>bomb fill</label><costList><Chemfuel>50</Chemfuel></costList></ThingDef></value>
    </li>
  </operations></Operation>
</Patch>
"""
GUIDE = """# Guide

Words of its own.

| Thing | Cost | Power | Research |
| --- | --- | --- | --- |
| **Radio desk** (the desk) | 1 steel; built by anyone | 9 W | Old research |
| Fan wires | 1 steel | | |

## Bombs

| Bomb | Made from |
| --- | --- |
| Small bomb | 1 steel |
| Big bomb | 1 steel |

Words after.
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


class Repo:
    def __init__(self, root):
        self.root = Path(root)
        write(self.root / "mods/Example/About/About.xml", ABOUT)
        write(self.root / "mods/Example/LoadFolders.xml", LOAD_FOLDERS)
        write(self.root / "mods/Example/Common/Defs/Things.xml", DEFS)
        write(self.root / "mods/Example/Mods/Other/Patches/Bombs.xml", TIE_IN)
        write(self.root / "docs/guide.md", GUIDE)
        write(self.root / "config/names.json", json.dumps({"names": {
            "Steel": "steel", "ComponentIndustrial": ["component", "components"], "Electricity": "electricity",
            "Chemfuel": "chemfuel", "Example_Fill": ["bomb fill", "bomb fills"],
            "OtherResearch": "other research"}}))
        self.config = {"schemaVersion": 1, "run": "python scripts/doc-tables.py --write", "factNames": "config/names.json",
                       "tables": [
                           {"doc": "docs/guide.md", "kind": "fact-cells", "name": "things",
                            "options": {"game": "rimworld", "find": "Thing | Cost", "types": ["ThingDef"], "together": True,
                                        "columns": {"Cost": "cost", "Power": {"fact": "power", "missing": "keep"},
                                                    "Research": "research"}}},
                           {"doc": "docs/guide.md", "kind": "fact-cells", "name": "bombs",
                            "options": {"game": "rimworld", "find": "Bomb | Made from", "with": ["Other.Mod"],
                                        "rows": {"Small bomb": "Other_Bomb", "Big bomb": "Other_BigBomb"},
                                        "columns": {"Made from": "cost"}}}]}
        self.save()

    def save(self):
        write(self.root / "config/doc-tables.json", json.dumps(self.config))

    def run(self, *args):
        out = io.StringIO()
        code = doc_tables.main(["--root", str(self.root), "--json", *args], out=out)
        return code, json.loads(out.getvalue())

    def text(self, path):
        return (self.root / path).read_text(encoding="utf-8")


class FactCellsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_check_fails_then_write_fills_only_the_named_columns(self):
        self.assertEqual(self.repo.run()[0], doc_tables.EXIT_FAILED)
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_OK, data["data"]["problems"])
        text = self.repo.text("docs/guide.md")
        self.assertIn("<!-- generated: table things -->\n<!-- Filled from the files by", text)
        # The parent's steel and the Def's own components; the tail after "; " stays; the hand-written key stays.
        self.assertIn("| **Radio desk** (the desk) | 10 steel, 3 components; built by anyone | 150 W | Local radio |", text)
        # Two things of one name, together: a range; no power anywhere, so the cell is kept.
        self.assertIn("| Fan wires | 5 to 30 steel | | none |", text)
        self.assertTrue(text.startswith("# Guide\n\nWords of its own.\n"))
        self.assertTrue(text.endswith("Words after.\n"))
        self.assertEqual(self.repo.run()[0], doc_tables.EXIT_OK)

    def test_tie_in_folders_load_only_when_the_table_names_their_mod(self):
        self.repo.run("--write")
        text = self.repo.text("docs/guide.md")
        self.assertIn("| Small bomb | 280 steel, 8 bomb fills |", text)
        self.assertIn("| Big bomb | 280 steel, 8 bomb fills |", text)
        # Without Other.Mod the MayRequire prerequisite is dropped (above); with every tie-in it is kept.
        self.repo.config["tables"][0]["options"]["with"] = ["*"]
        self.repo.save()
        code, data = self.repo.run("--write")
        self.assertIn("Local radio, Other research", self.repo.text("docs/guide.md"))
        self.repo.config["tables"][1]["options"]["with"] = []
        self.repo.save()
        code, data = self.repo.run()
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertTrue(any("nothing named `Other_Bomb`" in p for p in data["data"]["problems"]))

    def test_problems_fail_and_name_what_to_do(self):
        options = self.repo.config["tables"][0]["options"]
        options.pop("together")
        options["names"] = {"Steel": "steel"}
        self.repo.save()
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        problems = "\n".join(data["data"]["problems"])
        self.assertIn("several things have that name (Example_WireA, Example_WireB)", problems)
        self.assertIn("no name for `ComponentIndustrial`", problems)

    def test_a_table_not_found_is_a_problem(self):
        self.repo.config["tables"][0]["options"]["find"] = "Nothing | Here"
        self.repo.save()
        code, data = self.repo.run()
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertTrue(any("no table whose heading row starts `Nothing | Here`" in p for p in data["data"]["problems"]))


ROUND_TWO_DEFS = """<?xml version="1.0" encoding="utf-8"?>
<Defs>
  <ThingDef><defName>Example_Truck</defName><label>truck</label><size>(3, 7)</size>
    <vehicleStats><CargoCapacity>5600</CargoCapacity><Range>6800</Range></vehicleStats>
    <comps><li Class="Fuel"><fuelCapacity>1500</fuelCapacity><fuelConsumptionRate>200</fuelConsumptionRate></li></comps>
    <statBases><Mass>30.6</Mass></statBases></ThingDef>
  <ThingDef><defName>Example_Desk</defName><label>desk</label><statBases><Mass>52</Mass></statBases></ThingDef>
  <WorldObjectDef><defName>Example_Dam</defName><label>dam</label>
    <modExtensions><li Class="Place"><research>WatermillGenerator</research></li></modExtensions></WorldObjectDef>
  <ProcessDef><defName>Example_Soup</defName><label>cook soup</label><ticks>6000</ticks>
    <ingredients><li><thingCategory>MeatRaw</thingCategory><countNeeded>20</countNeeded></li></ingredients></ProcessDef>
  <UpgradeTreeDef><defName>Example_Tree</defName>
    <nodes>
      <li><key>Plates</key><label>Cab plates</label>
        <upgrades><li><vehicleStats><li><def>KitKilograms</def><value>850</value></li></vehicleStats></li></upgrades></li>
    </nodes>
  </UpgradeTreeDef>
</Defs>
"""
ROUND_TWO_GUIDE = """# Guide

| Fact | Figure |
| --- | --- |
| Cargo | 1 kg |
| Fuel | 1 tank; then it walks |
| Reach | 1 |
| Paint | Grey |

| Place | Research |
| --- | --- |
| Dam | |

| | **Truck** | **Desk** |
| --- | --- | --- |
| **Size** | 1 x 1 | |
| **Weighs** | 1 kg | 1 kg |

| What | Weighs |
| --- | --- |
| Truck, desk | 1 kg |

| Kit | Weight |
| --- | --- |
| Cab plates | 1 kg |

| Bill | Raw food |
| --- | --- |
| Cook soup | 1 |
"""


class RoundTwoTests(unittest.TestCase):
    """1.184.0: cells, format, each, plain headings, field units, refs, size, upgrade nodes, thing categories."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.root = root
        write(root / "mods/Example/About/About.xml", ABOUT)
        write(root / "mods/Example/Defs/Things.xml", ROUND_TWO_DEFS)
        write(root / "docs/guide.md", ROUND_TWO_GUIDE)
        names = {"WatermillGenerator": "watermill generator", "MeatRaw": "meat"}

        def table(name, find, **options):
            return {"doc": "docs/guide.md", "kind": "fact-cells", "name": name,
                    "options": dict({"game": "rimworld", "find": find, "names": names}, **options)}
        truck = "Example_Truck"
        self.config = {"schemaVersion": 1, "run": "python scripts/doc-tables.py --write", "tables": [
            table("figures", "Fact | Figure", cells={
                "Cargo": {"Figure": {"thing": truck, "fact": "field:vehicleStats/CargoCapacity|kg"}},
                "Fuel": {"Figure": {"thing": truck, "facts": ["field:comps/li/fuelCapacity|", "field:comps/li/fuelConsumptionRate|"],
                                    "format": "{} chemfuel tank, {} a day"}},
                "Reach": {"Figure": {"thing": truck, "fact": "field:.//Range|km/1000"}}}),
            table("places", "Place | Research", types=["WorldObjectDef"], columns={"Research": "refs:modExtensions/li/research"}),
            table("sideways", "**Truck** | **Desk**", cells={
                "Size": {"Truck": {"thing": truck, "fact": "size"}},
                "Weighs": {"Truck": {"thing": truck, "fact": "mass"}, "Desk": {"thing": "Example_Desk", "fact": "mass"}}}),
            table("weights", "What | Weighs", types=["ThingDef"], columns={"Weighs": {"fact": "mass", "each": True}}),
            table("kits", "Kit | Weight", types=["UpgradeNode"],
                  columns={"Weight": "field:upgrades/li/vehicleStats/li[def='KitKilograms']/value|kg"}),
            table("soup", "Bill | Raw food", types=["ProcessDef"], columns={"Raw food": "ingredients"})]}
        write(root / "config/doc-tables.json", json.dumps(self.config))

    def tearDown(self):
        self.temp.cleanup()

    def run_tables(self, *args):
        out = io.StringIO()
        code = doc_tables.main(["--root", str(self.root), "--json", *args], out=out)
        return code, json.loads(out.getvalue())

    def test_every_new_way_of_filling(self):
        code, data = self.run_tables("--write")
        self.assertEqual(code, doc_tables.EXIT_OK, data["data"]["problems"])
        text = (self.root / "docs/guide.md").read_text(encoding="utf-8")
        self.assertIn("| Cargo | 5,600 kg |", text)
        self.assertIn("| Fuel | 1,500 chemfuel tank, 200 a day; then it walks |", text)    # format, then the writer's tail
        self.assertIn("| Reach | 6.8 km |", text)
        self.assertIn("| Paint | Grey |", text)                                             # a row with no cells stays
        self.assertIn("| Dam | Watermill generator |", text)
        self.assertIn("| **Size** | 3 x 7 | |", text)                                        # bold headings, by their words
        self.assertIn("| **Weighs** | 30.6 kg | 52 kg |", text)
        self.assertIn("| Truck, desk | 30.6 kg, 52 kg |", text)                              # each, not a range
        self.assertIn("| Cab plates | 850 kg |", text)                                       # an upgrade tree's node
        self.assertIn("| Cook soup | 20 meat |", text)                                       # a thing category
        self.assertIn("cells in the rows Cargo, Fuel, Reach", text)
        self.assertEqual(self.run_tables()[0], doc_tables.EXIT_OK)

    def test_nodes_are_things_only_when_asked_for(self):
        self.config["tables"][4]["options"]["types"] = ["ThingDef"]
        write(self.root / "config/doc-tables.json", json.dumps(self.config))
        code, data = self.run_tables("--write")
        self.assertTrue(any('row "Cab plates": no thing of that name' in p for p in data["data"]["problems"]))

    def test_a_format_must_have_a_place_for_each_fact(self):
        self.config["tables"][0]["options"]["cells"]["Fuel"]["Figure"]["format"] = "{} tank"
        write(self.root / "config/doc-tables.json", json.dumps(self.config))
        code, data = self.run_tables("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertTrue(any("has 1 {}, for 2 facts" in p for p in data["data"]["problems"]))

    def test_a_table_already_marked_is_never_wrapped_again(self):
        self.run_tables("--write")
        self.config["tables"].append({"doc": "docs/guide.md", "kind": "fact-cells", "name": "again",
                                      "options": {"game": "rimworld", "find": "Fact | Figure", "cells": {}}})
        write(self.root / "config/doc-tables.json", json.dumps(self.config))
        code, data = self.run_tables("--write")
        self.assertTrue(any("no table whose heading row starts `Fact | Figure`" in p for p in data["data"]["problems"]))


class WordsTests(unittest.TestCase):
    def test_plain_keys(self):
        self.assertEqual(fact_cells.plain("**Radio desk** (the desk)"), "radio desk")
        self.assertEqual(fact_cells.plain("[Mk. 82](x.md) (227 kg)"), "mk. 82")

    def test_combine(self):
        names = fact_cells.Names({"A": "steel"}, {"B": ["case", "cases"]})
        amounts = [fact_cells.Amounts([(5, "A")]), fact_cells.Amounts([(30, "A")])]
        self.assertEqual(fact_cells.combine(amounts, names, set()), "5 to 30 steel")
        self.assertEqual(fact_cells.combine([fact_cells.Amounts([(1, "B"), (2, "B")])], names, set()), "1 case, 2 cases")
        self.assertEqual(fact_cells.combine([fact_cells.Number(1000, "W"), fact_cells.Number(3000, "W")], names, set()),
                         "1,000 to 3,000 W")
        refs = [fact_cells.Refs(["X", "A"]), fact_cells.Refs(["A", "Y"])]
        self.assertEqual(fact_cells.combine(refs, fact_cells.Names({"A": "steel"}, {"Y": "why"}), {"X"}), "Steel, Why")

    def test_settings_defaults(self):
        source = fact_cells.settings_source([Setting(key="a", label="A thing", default="Full (default)"),
                                             Setting(key="b", label="B thing", default="`Unread`"),
                                             Setting(key="c", label="Hidden", default="On", shown=False)])
        self.assertEqual(source.fact("a", "default").text, "Full")
        self.assertIsNone(source.fact("b", "default"))
        self.assertNotIn("c", source.items)


if __name__ == "__main__":
    unittest.main()
