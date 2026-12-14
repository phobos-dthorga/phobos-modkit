"""Trade stock: which of a repository's goods a trader can sell, against its table. A stand-in game (Data/Core with a few trader kinds,
categories and parents) and a stand-in repository are written by hand in temporary folders; nothing reads an install."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import trade_stock, trade_stock_cli
from phobos_modkit.games.rimworld import trade_stock as rimworld


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


GAME_DEFS = """<Defs>
  <ThingCategoryDef><defName>Root</defName></ThingCategoryDef>
  <ThingCategoryDef><defName>Medicine</defName><parent>Root</parent></ThingCategoryDef>
  <ThingCategoryDef><defName>Drugs</defName><parent>Medicine</parent></ThingCategoryDef>
  <ThingDef Name="ResourceBase" Abstract="True"><category>Item</category></ThingDef>
  <TraderKindDef>
    <defName>Bulk</defName>
    <stockGenerators>
      <li Class="StockGenerator_Category"><categoryDef>Medicine</categoryDef><excludedThingDefs><li>My_Excluded</li></excludedThingDefs></li>
    </stockGenerators>
  </TraderKindDef>
  <TraderKindDef>
    <defName>Tribal</defName>
    <stockGenerators>
      <li Class="StockGenerator_Tag"><tradeTag>MyRadio</tradeTag><maxTechLevelGenerate>Neolithic</maxTechLevelGenerate></li>
    </stockGenerators>
  </TraderKindDef>
  <TraderKindDef>
    <defName>Orbital</defName>
    <stockGenerators>
      <li Class="StockGenerator_MarketValue"><tradeTag>MyRadio</tradeTag></li>
      <li Class="StockGenerator_BuySingleDef"><thingDef>My_Story</thingDef></li>
    </stockGenerators>
  </TraderKindDef>
</Defs>"""

MY_DEFS = """<Defs>
  <ThingDef ParentName="ResourceBase"><defName>My_Pill</defName><label>pill</label><thingCategories><li>Drugs</li></thingCategories></ThingDef>
  <ThingDef ParentName="ResourceBase"><defName>My_Excluded</defName><thingCategories><li>Drugs</li></thingCategories></ThingDef>
  <ThingDef ParentName="ResourceBase"><defName>My_Radio</defName><techLevel>Industrial</techLevel><tradeTags><li>MyRadio</li></tradeTags></ThingDef>
  <ThingDef ParentName="ResourceBase"><defName>My_Seed</defName></ThingDef>
  <ThingDef ParentName="ResourceBase"><defName>My_Story</defName><tradeability>None</tradeability><thingCategories><li>Drugs</li></thingCategories></ThingDef>
  <ThingDef><defName>My_Desk</defName><category>Building</category><minifiedDef>MinifiedThing</minifiedDef></ThingDef>
  <ThingDef><defName>My_Wall</defName><category>Building</category></ThingDef>
</Defs>"""

MY_PATCH = """<Patch>
  <Operation Class="PatchOperationAdd">
    <xpath>Defs/TraderKindDef[defName="Tribal"]/stockGenerators</xpath>
    <value><li Class="StockGenerator_SingleDef"><thingDef>My_Seed</thingDef></li></value>
  </Operation>
</Patch>"""


class TradeStockTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        base = Path(self.temp.name)
        self.game, self.repo = base / "game", base / "repo"
        write(self.game / "Data/Core/About/About.xml", "<ModMetaData><packageId>Ludeon.RimWorld</packageId></ModMetaData>")
        write(self.game / "Data/Core/Defs/Things.xml", GAME_DEFS)
        mod = self.repo / "mods/MyMod"
        write(mod / "About/About.xml", "<ModMetaData><packageId>Me.MyMod</packageId></ModMetaData>")
        write(mod / "Defs/Things.xml", MY_DEFS)
        write(mod / "Patches/Traders.xml", MY_PATCH)

    def tearDown(self):
        self.temp.cleanup()

    def reading(self, game=True):
        return {g.name: g for g in rimworld.read(self.repo, {}, self.game if game else None).goods}

    def test_goods_and_who_can_stock_them(self):
        goods = self.reading()
        self.assertEqual(sorted(goods), ["My_Desk", "My_Excluded", "My_Pill", "My_Radio", "My_Seed", "My_Story"])
        self.assertEqual(goods["My_Desk"].kind, "machine")
        self.assertEqual(goods["My_Pill"].reached_by, ["Bulk"])          # by a category above its own
        self.assertEqual(goods["My_Excluded"].reached_by, [])            # excluded by name
        self.assertEqual(goods["My_Radio"].reached_by, ["Orbital"])      # by tag; the tribal one is below its tech level
        self.assertEqual(goods["My_Seed"].reached_by, ["Tribal"])        # by our own patch
        self.assertFalse(goods["My_Story"].tradeable)
        self.assertEqual(goods["My_Story"].reached_by, [])               # a buy-only line never sells it
        self.assertEqual((goods["My_Radio"].tech, goods["My_Radio"].tags), ("Industrial", ["MyRadio"]))
        self.assertEqual(goods["My_Pill"].groups, ["Drugs"])
        self.assertEqual(goods["My_Pill"].tech, "")                      # none written, none inherited

    def table(self, entries):
        return {"game": "rimworld", "entries": entries}

    def test_judging_the_table(self):
        reading = rimworld.read(self.repo, {}, self.game)
        judged = trade_stock.judge(reading, self.table({
            "My_Pill": {"sellers": ["Bulk", "Orbital"]}, "My_Radio": {"nobody": "a story item"},
            "My_Seed": {"sellers": ["Tribal"]}, "My_Story": {"sellers": ["Orbital"]}, "My_Desk": {"undecided": True},
            "My_Excluded": {"nobody": "made only"}, "My_Gone": {"undecided": True}}))
        problems = {r.good.name if r else None: p for r, p in judged.problems}
        self.assertEqual(problems["My_Pill"], "Orbital cannot stock it")
        self.assertIn("Orbital can", problems["My_Radio"])
        self.assertIn("tradeability None", problems["My_Story"])
        self.assertIn("My_Gone", problems[None])
        self.assertNotIn("My_Seed", problems)
        self.assertEqual(judged.count("undecided"), 1)

    def test_a_table_may_require_tech_levels(self):
        reading = rimworld.read(self.repo, {}, self.game)
        entries = {"My_Pill": {"undecided": True}, "My_Radio": {"undecided": True}, "My_Story": {"nobody": "a story item"}}
        judged = trade_stock.judge(reading, self.table(entries))
        self.assertFalse(any("tech level" in p for _, p in judged.problems))      # not asked
        table = dict(self.table(entries), requireTech=True)
        problems = {r.good.name: p for r, p in trade_stock.judge(reading, table).problems if r}
        self.assertIn("no tech level", problems["My_Pill"])
        self.assertNotIn("My_Radio", problems)                                    # writes Industrial
        self.assertNotIn("My_Story", problems)                                    # nobody sells it

    def test_without_the_game_only_rows_are_checked(self):
        reading = rimworld.read(self.repo, {}, None)
        self.assertFalse(reading.game_read)
        judged = trade_stock.judge(reading, self.table({"My_Pill": {"sellers": ["Orbital"]}}))
        self.assertEqual(sum(1 for r, _ in judged.problems if r and r.good.name == "My_Pill"), 0)
        self.assertTrue(any(r.form == "missing" for r in judged.rows))
        # My_Pill's parent is the game's, so without the game it is not found as a good, yet its row is no row for nothing
        self.assertNotIn("My_Pill", {g.name for g in reading.goods})
        self.assertEqual(judged.gone, [])
        judged = trade_stock.judge(reading, self.table({"My_NoSuchThing": {"undecided": True}}))
        self.assertEqual(judged.gone, ["My_NoSuchThing"])

    def test_table_shapes_refused(self):
        for entry in ({}, {"sellers": []}, {"nobody": " "}, {"sellers": ["A"], "nobody": "x"}):
            write(self.repo / "config/trade-stock.json", json.dumps(self.table({"X": entry})))
            with self.assertRaises(trade_stock.TradeStockError):
                trade_stock.load_table(self.repo)

    def run_cli(self, entries, report="check"):
        write(self.repo / "config/trade-stock.json", json.dumps(self.table(entries)))
        out = io.StringIO()
        code = trade_stock_cli.main([report, "--root", str(self.repo), "--game", str(self.game), "--json"], environ={}, out=out)
        return code, json.loads(out.getvalue())

    def test_the_gate(self):
        every = {"My_Pill": {"sellers": ["Bulk"]}, "My_Radio": {"sellers": ["Orbital"]}, "My_Seed": {"sellers": ["Tribal"]},
                 "My_Story": {"nobody": "a story item"}, "My_Excluded": {"nobody": "made only"}, "My_Desk": {"undecided": True}}
        code, envelope = self.run_cli(every)
        self.assertEqual(code, 0)
        self.assertEqual(envelope["data"]["waiting"], 1)
        del every["My_Desk"]
        code, envelope = self.run_cli(every, "list")
        self.assertEqual(code, 1)
        self.assertEqual([g["name"] for g in envelope["data"]["goods"] if g["problems"]], ["My_Desk"])

    def test_an_unknown_game_says_so(self):
        write(self.repo / "config/trade-stock.json", json.dumps({"game": "nosuchgame", "entries": {}}))
        out = io.StringIO()
        self.assertEqual(trade_stock_cli.main(["check", "--root", str(self.repo)], environ={}, out=out), 1)
        self.assertIn("no trade-stock adapter", out.getvalue())


if __name__ == "__main__":
    unittest.main()
