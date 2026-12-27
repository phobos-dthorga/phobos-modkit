"""works (1.347.0): what is built in stages in a save and what wears, from a game-free snapshot; and RimWorld's adapter on the hand-written
fixture save, with a repository's works file and Defs. Nothing starts a game."""
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from support import FIXTURES
from test_bill_tree import FILE, repository
from phobos_modkit import bill_tree, native, works
from phobos_modkit.games.rimworld import save_works
from phobos_modkit.games.rimworld.save_cli import EXIT_OK, EXIT_USAGE, main as save_main
from phobos_modkit.report import render_markdown

HAVE_INDEXER = native.tool_path("xml-index").is_file()
needs_indexer = unittest.skipUnless(HAVE_INDEXER, "xml-index is not built (cargo build --release)")
ONLY_INDEXER = {"PHOBOS_XML_INDEX": str(native.tool_path("xml-index"))}
STAGES = [{"name": "laying down", "days": 10, "needs": {"Section": 2}}, {"name": "her hull", "days": 50, "needs": {"Section": 16, "Steel": 200}},
          {"name": "her machinery", "days": 30, "needs": {"Motor": 4}}]


def work(ident="Frame1", done=1, share=0.0, brought=None, **own):
    return {"id": ident, "name": "a great hull", "place": "Home", "ours": True, "done": done, "share": share, "brought": brought or {},
            "stages": STAGES, **own}


def snapshot(works_=(), wear=()):
    return {"format": 1, "works": list(works_), "wear": list(wear), "goods": {"Section": "hull section", "Steel": "steel", "Motor": "motor"}, "notes": []}


class WorksTests(unittest.TestCase):
    def test_a_stage_waits_for_its_goods_then_for_its_builders(self):
        rep = works.report(snapshot([work(brought={"Section": 9, "Steel": 200}), work("Frame2", brought={"Section": 16, "Steel": 200}, share=0.4)]))
        first, second = rep.extra_data["works"]
        self.assertEqual((first["waits"], first["missing"], first["later"]), ("goods", {"Section": 7}, {"Motor": 4}))
        self.assertEqual((second["waits"], second["daysLeft"]), ("builders", 60.0))
        text = render_markdown(rep)
        self.assertIn("| a great hull | Home | 2 of 3: her hull | 209 of 216 | 0% | 80 | goods | Frame1 |", text)
        self.assertIn("a great hull waits for 7 hull section for her hull", text)

    def test_a_finished_work_and_one_whose_goods_were_paid_at_once_wait_for_no_goods(self):
        rep = works.report(snapshot([work(done=3), work("Frame2", paid=True, before=2)]))
        self.assertEqual([w["waits"] for w in rep.extra_data["works"]], ["nothing", "builders"])
        self.assertIn("4 of 5: her hull | all taken", render_markdown(rep))
        self.assertEqual(rep.extra_data["counts"]["finished"], 1)

    def test_states_that_should_not_be_are_worth_a_look(self):
        found = works.looks(works.read_snapshot(snapshot([work(share=0.2, brought={"Section": 3}), work("Frame2", brought={"Section": 40, "Steel": 200}),
                                                          work("Frame3", done=5, spot="map 0 at 1, 2"), {**work("Frame4"), "stages": []},
                                                          work("Hull5", done=2, spot="map 0 at 1, 2")],
                                                         [{"id": "Hull1", "name": "Audeamus", "parts": [{"id": "m", "name": "motors", "worn": 1.4}]}])))
        self.assertEqual([look["what"] for look in found], ["worked-early", "too-much", "done", "no-stages", "same-spot", "worn"])

    def test_wear_is_listed_by_how_near_its_refit(self):
        rep = works.report(snapshot(wear=[{"id": "Hull1", "name": "Audeamus", "place": "Home", "parts": [
            {"id": "s", "name": "sonar", "worn": 0.2, "due": 0.5, "days": 6}, {"id": "p", "name": "shaft seals", "worn": 0.6, "due": 0.5, "dock": True,
                                                                              "days": 8, "needs": {"Steel": 20}}]}]))
        text = render_markdown(rep)
        self.assertIn("| Audeamus | Home | shaft seals | 60% | due now | in the dock | 20 steel | 8 |", text)
        self.assertLess(text.index("shaft seals"), text.index("sonar"))
        self.assertEqual(rep.extra_data["counts"]["refitsDue"], 1)

    def test_a_snapshot_that_is_not_one_is_refused_in_words(self):
        for bad in ({"format": 3}, {"format": 1, "works": ["x"]}, {"format": 1, "wear": ["x"]}):
            with self.assertRaises(works.WorksError):
                works.read_snapshot(bad)

    def test_what_was_brought_is_read_from_a_dictionary_or_a_list(self):
        self.assertEqual(save_works.brought([("Ex[Steel]", "40"), ("Other[Steel]", "9")], "Ex"), {"Steel": 40})
        self.assertEqual(save_works.brought([("Ex/li/thingDef", "Steel"), ("Ex/li/count", "150"), ("Ex/li/thingDef", "Motor")], "Ex"), {"Steel": 150, "Motor": 1})


FRAME = """        <things>
          <thing Class="Example.Building_Staged">
            <def>Ex_Frame</def>
            <id>Ex_Frame900</id>
            <map>0</map>
            <pos>(3, 0, 3)</pos>
            <faction>Faction_1</faction>
            <Ex_Done>1</Ex_Done>
            <Ex_Share>0.25</Ex_Share>
            <Ex_Brought><keys><li>Ex_Section</li><li>Rope</li></keys><values><li>6</li><li>1</li></values></Ex_Brought>
          </thing>
          <thing Class="Example.Hull">
            <def>Ex_Hull</def>
            <id>Ex_Hull901</id>
            <map>0</map>
            <pos>(5, 0, 5)</pos>
            <faction>Faction_1</faction>
            <name Class="NameSingle"><name>Audeamus</name></name>
            <Ex_Building>True</Ex_Building>
          </thing>
          <thing Class="Example.Hull">
            <def>Ex_Hull</def>
            <id>Ex_Hull902</id>
            <map>0</map>
            <pos>(6, 0, 5)</pos>
          </thing>
"""


@needs_indexer
class RimWorldWorksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saves, self.cache = root / "Saves", root / "cache"
        self.saves.mkdir()
        text = (FIXTURES / "rimworld" / "Example.rws").read_text(encoding="utf-8")
        self.assertIn("        <things>\n", text)
        (self.saves / "Yard.rws").write_text(text.replace("        <things>\n", FRAME, 1), encoding="utf-8")
        self.root = repository(root / "repo", {**FILE, "wear": []})

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def run_main(self, *args):
        out = io.StringIO()
        code = save_main([*args, "--saves", str(self.saves), "--cache", str(self.cache)], environ=ONLY_INDEXER, out=out)
        return code, out.getvalue()

    def test_a_staged_build_is_read_with_its_stage_goods_and_place(self):
        code, text = self.run_main("works", "--works", str(self.root / "config" / "works.json"), "--json")
        self.assertEqual(code, EXIT_OK)
        data = json.loads(text)["data"]
        frame, hull = data["snapshot"]["works"]                          # the third hull is not being built
        self.assertEqual((frame["id"], frame["name"], frame["place"], frame["ours"], frame["done"], frame["share"]),
                         ("Ex_Frame900", "great hull on the blocks", "Example Home", True, 1, 0.25))
        self.assertEqual((frame["spot"], hull["spot"]), ("map 0 at 3, 3", "map 0 at 5, 5"))
        self.assertEqual((frame["brought"], len(frame["stages"])), ({"Ex_Section": 6, "Rope": 1}, 3))
        self.assertEqual((hull["name"], hull["before"], hull["done"]), ("Audeamus: her last stage", 2, 0))
        self.assertEqual(data["works"][0]["missing"], {"Rope": 3})
        self.assertEqual([look["what"] for look in data["looks"]], ["worked-early"])

    def test_no_works_file_is_said_in_words(self):
        code, _ = self.run_main("works", "--works", str(Path(self.tmp.name) / "config" / "none.json"))
        self.assertEqual(code, EXIT_USAGE)
        with self.assertRaises(bill_tree.BillsError):
            save_works.works_files(None, {"PHOBOS_GAMES": str(Path(self.tmp.name) / "none.json")}, cwd=self.tmp.name)


if __name__ == "__main__":
    unittest.main()
