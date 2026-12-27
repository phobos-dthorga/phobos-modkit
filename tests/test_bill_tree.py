"""bills (1.347.0): a great work's stages opened down to raw goods and bench work, game-free; and RimWorld's adapter on hand-written Defs."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the tests' own folders)
from phobos_modkit import bill_tree
from phobos_modkit.games.rimworld import bill_tree as rimworld

GOODS = {"Section": {"name": "hull section", "bench": "Shop", "benchName": "hull shop", "days": 3.0, "needs": {"Plate": 2, "Steel": 10}},
         "Plate": {"name": "plate", "bench": "Rolls", "benchName": "plate rolls", "days": 0.5, "makes": 3, "needs": {"Steel": 9}},
         "Steel": {"name": "steel"}}
SHIP = {"id": "Ship", "name": "a great hull", "stages": [{"name": "laying down", "days": 10, "needs": {"Section": 1}},
                                                         {"name": "her hull", "days": 40, "needs": {"Section": 2, "Steel": 5}}]}


def snapshot(works=(SHIP,), goods=None):
    return {"format": 1, "works": list(works), "goods": goods or GOODS, "notes": []}


class BillsTests(unittest.TestCase):
    def test_goods_are_opened_down_to_raw_in_whole_batches_over_the_whole_work(self):
        found = bill_tree.open_up(GOODS, bill_tree.total(bill_tree.read_snapshot(snapshot())["works"][0]))
        self.assertEqual(found["made"], {"Section": 3, "Plate": 6})
        self.assertEqual(found["batches"], {"Section": 3, "Plate": 2})      # six plates, three a batch
        self.assertEqual(found["raw"], {"Steel": 5 + 30 + 18})
        self.assertEqual(found["days"], {"Shop": 9.0, "Rolls": 1.0})

    def test_the_slowest_bench_and_the_days_for_so_many_people_are_worked_out(self):
        sums = bill_tree.figures(bill_tree.read_snapshot(snapshot()), bill_tree.read_snapshot(snapshot())["works"][0], people=6)
        self.assertEqual((sums["siteDays"], sums["benchDays"], sums["daysWithPeople"]), (50, 10, 10.0))
        self.assertEqual(sums["slowestBench"], {"bench": "hull shop", "days": 9.0})

    def test_a_good_that_needs_itself_is_left_raw_and_said_so(self):
        loop = {**GOODS, "Plate": {**GOODS["Plate"], "needs": {"Section": 1}}}
        rep = bill_tree.report_tree(snapshot(goods=loop))
        self.assertIn("Left unopened", bill_tree.render_markdown(rep))

    def test_one_work_is_picked_by_part_of_its_name_and_two_are_refused_with_their_names(self):
        two = [SHIP, {**SHIP, "id": "Barge", "name": "a barge"}]
        self.assertIn("a barge", bill_tree.report_tree(snapshot(two), "barge").title)
        for name in (None, "hull or barge", "a *"):
            with self.assertRaises(bill_tree.BillsError) as caught:
                bill_tree.report_tree(snapshot(two), name)
            self.assertIn("a great hull", str(caught.exception))

    def test_a_snapshot_or_a_file_that_is_not_one_is_refused_in_words(self):
        for bad in ({"format": 2}, snapshot([{"id": "x", "stages": []}]), snapshot(goods={"Bolt": {"days": 1, "makes": 0}})):
            with self.assertRaises(bill_tree.BillsError):
                bill_tree.read_snapshot(bad)


DEFS = """<Defs>
  <ThingDef Name="PartBase" Abstract="True"><category>Item</category></ThingDef>
  <ThingDef ParentName="PartBase"><defName>Ex_Section</defName><label>hull section</label><statBases><WorkToMake>90000</WorkToMake></statBases>
    <costList><Steel>40</Steel><Ex_Plate>2</Ex_Plate></costList><recipeMaker><recipeUsers><li>Ex_Shop</li></recipeUsers></recipeMaker></ThingDef>
  <ThingDef ParentName="PartBase"><defName>Ex_Plate</defName><label>plate</label></ThingDef>
  <RecipeDef><defName>Ex_RollPlate</defName><workAmount>30000</workAmount><products><Ex_Plate>4</Ex_Plate></products>
    <ingredients><li><filter><thingDefs><li>Steel</li></thingDefs></filter><count>12</count></li></ingredients><recipeUsers><li>Ex_Rolls</li></recipeUsers></RecipeDef>
  <ThingDef><defName>Ex_Shop</defName><label>hull shop</label></ThingDef>
  <ThingDef><defName>Ex_Rolls</defName><label>plate rolls</label></ThingDef>
  <ThingDef><defName>Ex_Frame</defName><label>great hull on the blocks</label><modExtensions><li Class="Example.Stages"><becomes>Ex_Hull</becomes><stages>
    <li><label>laying down</label><personDays>10</personDays><cost><Steel>100</Steel></cost></li>
    <li><label>her hull</label><personDays>50</personDays></li></stages></li></modExtensions></ThingDef>
  <Example.HullDef><defName>Ex_Hull</defName><label>great hull</label><comps><li Class="Example.Yard"><stagesBefore>2</stagesBefore><stages>
    <li><label>her machinery</label><personDays>30</personDays><cost><Steel>5</Steel></cost></li></stages></li></comps></Example.HullDef>
  <Example.SupplyDef><defName>Ex_Supply_Section</defName><roles><li>HullSection</li></roles><item>Ex_Section</item><itemCount>2</itemCount></Example.SupplyDef>
  <Example.StageBillDef><defName>Ex_Bill</defName><target>Ex_Frame</target><stage>2</stage><parts><HullSection>3</HullSection><Rope>4</Rope></parts></Example.StageBillDef>
</Defs>"""
FILE = {"schemaVersion": 1, "game": "rimworld", "benchWorkPerDay": 30000, "goodNames": {"Steel": "steel"},
        "works": [{"id": "blocks", "defs": "ThingDef", "stages": "modExtensions/li/stages/li", "then": {"path": "modExtensions/li/becomes", "work": "afloat"},
                   "save": {"select": {"class": "Example.Building_Staged"}, "done": "Ex_Done", "share": "Ex_Share", "brought": "Ex_Brought"}},
                  {"id": "afloat", "name": "her last stage", "defs": "Example.HullDef", "stages": "comps/li/stages/li", "before": "comps/li/stagesBefore",
                   "save": {"select": {"class": "Example.Hull"}, "when": "Ex_Building", "done": "Ex_YardDone", "share": "Ex_YardShare",
                            "brought": "Ex_YardBrought"}}],
        "bills": {"types": ["Example.StageBillDef"], "supplies": ["Example.SupplyDef"]}}


def repository(folder, table=None):
    """A repository of one mod with the Defs above and its works file."""
    mod = Path(folder) / "mods" / "Example"
    (mod / "About").mkdir(parents=True)
    (mod / "About" / "About.xml").write_text("<ModMetaData><packageId>Example.Hulls</packageId></ModMetaData>", encoding="utf-8")
    (mod / "Defs").mkdir()
    (mod / "Defs" / "Hulls.xml").write_text(DEFS, encoding="utf-8")
    (Path(folder) / "config").mkdir()
    (Path(folder) / "config" / "works.json").write_text(json.dumps(table or FILE), encoding="utf-8")
    return Path(folder)


class RimWorldBillsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = repository(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_stages_take_their_cost_and_what_they_ask_for_by_role_and_a_frame_goes_on_to_what_it_becomes(self):
        found = rimworld.read(self.root, FILE)
        self.assertEqual([w["name"] for w in found["works"]], ["great hull on the blocks"])       # the hull's stage is the frame's last
        self.assertEqual(found["works"][0]["stages"],
                         [{"name": "laying down", "days": 10.0, "needs": {"Steel": 100}}, {"name": "her hull", "days": 50.0, "needs": {"Ex_Section": 6, "Rope": 4}},
                          {"name": "her machinery", "days": 30.0, "needs": {"Steel": 5}}])
        self.assertTrue(any("Rope" in note for note in found["notes"]))

    def test_goods_are_made_by_their_own_recipe_or_by_a_recipe_def(self):
        goods = rimworld.read(self.root, FILE)["goods"]
        self.assertEqual(goods["Ex_Section"], {"name": "hull section", "bench": "Ex_Shop", "benchName": "hull shop", "days": 3.0, "makes": 1,
                                               "needs": {"Steel": 40, "Ex_Plate": 2}})
        self.assertEqual((goods["Ex_Plate"]["makes"], goods["Ex_Plate"]["days"], goods["Ex_Plate"]["needs"]), (4, 1.0, {"Steel": 12}))
        self.assertEqual(goods["Steel"], {"name": "steel"})

    def test_the_command_prints_the_tree_and_says_in_words_what_is_missing(self):
        out = io.StringIO()
        self.assertEqual(bill_tree.main(["tree", "--root", str(self.root)], out=out), bill_tree.EXIT_OK)
        self.assertIn("6 hull section  (hull shop, 18.0 days)", out.getvalue())
        self.assertEqual(bill_tree.main(["list", "--root", str(self.root), "--json"], out=io.StringIO()), bill_tree.EXIT_OK)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(bill_tree.main(["list", "--root", str(self.root / "mods")], out=out), bill_tree.EXIT_USAGE)
        self.assertIn("names no works built in stages", said.getvalue())

    def test_a_work_that_goes_on_to_one_not_named_is_refused(self):
        broken = {**FILE, "works": [{**FILE["works"][0], "then": {"path": "modExtensions/li/becomes", "work": "nowhere"}}]}
        with self.assertRaises(bill_tree.BillsError):
            rimworld.read(self.root, broken)


if __name__ == "__main__":
    unittest.main()
