"""plans (1.290.0): plans of attack and what each side knows, from a game-free snapshot; RimWorld's adapter on the hand-written fixture
save, with a repository's operations file; and the check language's worldObjects and factions. Nothing starts a game."""
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from support import FIXTURES
from phobos_modkit import native, plans
from phobos_modkit.games.rimworld import save_plans
from phobos_modkit.games.rimworld.save_cli import EXIT_OK, EXIT_USAGE, main as save_main
from phobos_modkit.report import render_markdown

HAVE_INDEXER = native.tool_path("xml-index").is_file()
needs_indexer = unittest.skipUnless(HAVE_INDEXER, "xml-index is not built (cargo build --release)")
ONLY_INDEXER = {"PHOBOS_XML_INDEX": str(native.tool_path("xml-index"))}
DAY = 60000


def named(kind, ident, name=None, standing=True):
    return {"kind": kind, "id": str(ident), "name": name or f"{kind} {ident}", "standing": standing}


def plan(ident, state="afoot", stage="Gather", stages=(("Look", 0), ("Gather", 2 * DAY)), sender=None, from_=None, target=None, **own):
    return {"id": ident, "sender": sender or named("faction", 2, "Raiders"), "from": from_ or named("place", 20, "Camp"),
            "target": target or named("map", 0, "Home"), "reason": "Raiding", "cause": "they live by raiding", "stage": stage,
            "state": state, "since": stages[-1][1] if stages else None, "tiles": 40.0, "stages": [list(s) for s in stages], **own}


def snapshot(plans_=(), facts=(), tick=5 * DAY):
    return {"format": 1, "tick": tick, "ticksPerDay": DAY, "plans": list(plans_), "facts": list(facts)}


class SnapshotTests(unittest.TestCase):
    def test_a_snapshot_that_is_not_one_is_refused_in_words(self):
        for bad, words in (({"format": 2}, "format 1"), (snapshot([{**plan(1), "state": "asleep"}]), "state"),
                           ({"format": 1, "plans": []}, "ticksPerDay"),
                           (snapshot([{**plan(1), "sender": "Raiders"}]), "sender")):
            with self.assertRaises(plans.PlansError) as caught:
                plans.read_snapshot(bad)
            self.assertIn(words, str(caught.exception))

    def test_plans_are_counted_by_state_and_shown_with_their_stages_by_day(self):
        rep = plans.report(snapshot([plan(1), plan(2, state="ended", stage="StoodDown",
                                                   stages=(("Look", 0), ("Gather", DAY), ("Ripe", 2 * DAY), ("StoodDown", 4 * DAY)))]))
        self.assertEqual(rep.extra_data["counts"]["afoot"], 1)
        self.assertEqual(rep.extra_data["counts"]["ended"], 1)
        text = render_markdown(rep)
        self.assertIn("Look (day 0) → Gather (day 1) → Ripe (day 2) → StoodDown (day 4)", text)
        self.assertIn("| 1 | Raiders | Camp | Gather | 3.0 days ago | Home | they live by raiding | 40 |", text)
        self.assertIn("| 2 | Raiders | Camp | came to nothing | 1.0 days ago | 4.0 | Home |", text)

    def test_a_plan_afoot_whose_sender_place_or_target_is_gone_is_worth_a_look(self):
        found = plans.looks(plans.read_snapshot(snapshot([
            plan(1, sender=named("faction", 9, standing=False)), plan(2, from_=named("place", 8, "Razed", standing=False)),
            plan(3, target=named("map", 4, standing=None)), plan(4, state="ended", stage="StoodDown", from_=named("place", 8, standing=False),
                                                                 stages=(("Look", 0), ("StoodDown", DAY)))])))
        self.assertEqual([(f["plan"], f["what"]) for f in found], [(1, "sender-gone"), (2, "from-gone")])

    def test_a_stage_not_the_last_reached_and_stages_backwards_are_worth_a_look(self):
        found = plans.looks(plans.read_snapshot(snapshot([plan(1, stage="Ripe"), plan(2, stages=(("Look", 3 * DAY), ("Gather", DAY)))])))
        self.assertEqual([(f["plan"], f["what"]) for f in found], [(1, "stage"), (2, "order")])

    def test_a_fact_about_a_plan_not_kept_or_by_a_knower_gone_is_worth_a_look(self):
        facts = [{"knower": named("colony", 0, "Us"), "subject": named("plan", 1), "way": "Overheard", "learned": DAY},
                 {"knower": named("colony", 0, "Us"), "subject": named("plan", 7), "way": "Overheard", "learned": DAY},
                 {"knower": named("faction", 9, standing=False), "subject": named("map", 0, "Home"), "way": "Pictured", "learned": 0}]
        rep = plans.report(snapshot([plan(1)], facts))
        self.assertEqual([f["what"] for f in rep.extra_data["looks"]], ["plan-gone", "knower-gone"])
        text = render_markdown(rep)
        self.assertIn("| Us | plan 1 (Raiders from Camp) | Overheard | 4.0 days ago |", text)
        self.assertIn("until replaced", text)

    def test_nothing_kept_says_so_in_words(self):
        text = render_markdown(plans.report(snapshot()))
        self.assertIn("No plan is afoot.", text)
        self.assertIn("No fact is kept.", text)


OPERATIONS = {"schemaVersion": 1,
              "plans": {"select": {"component": "Example.GameComponent_Operations", "list": "Ops_Plans"},
                        "read": {"id": "PlanId", "sender": "PlanFaction", "from": "PlanTown", "fromName": "PlanTownName",
                                 "targetKind": "PlanTargetKind", "target": "PlanTarget", "reason": "PlanReason", "cause": "PlanCause",
                                 "stage": "PlanStage", "since": "PlanSince", "tiles": "PlanTiles", "stages": "PlanStages/li[*]",
                                 "stageTicks": "PlanStageTicks/li[*]"},
                        "defaults": {"stage": "Look", "targetKind": "Map"},
                        "states": {"Look": "afoot", "Gather": "afoot", "Ripe": "afoot", "Struck": "struck", "StoodDown": "ended"}},
              "facts": {"select": {"component": "Example.GameComponent_Knowledge", "list": "Know_Facts"},
                        "read": {"knowerKind": "KnowerKind", "knower": "Knower", "subjectKind": "SubjectKind", "subject": "Subject",
                                 "way": "Way", "learned": "Learned", "until": "Until"},
                        "defaults": {"knowerKind": "Faction", "subjectKind": "Thing", "knower": 0, "subject": 0, "learned": 0, "until": -1},
                        "never": -1},
              "kinds": {"Faction": "faction", "Colony": "colony", "Map": "map", "Plan": "plan", "Thing": "thing"}}
COMPONENTS = """    </maps>
    <components>
      <li Class="Example.GameComponent_Operations">
        <Ops_Plans>
          <li>
            <PlanId>1</PlanId>
            <PlanFaction>Faction_2</PlanFaction>
            <PlanTown>2</PlanTown>
            <PlanTownName>Raider Camp</PlanTownName>
            <PlanTarget>0</PlanTarget>
            <PlanReason>Raiding</PlanReason>
            <PlanStage>Gather</PlanStage>
            <PlanSince>3600000</PlanSince>
            <PlanTiles>10</PlanTiles>
            <PlanStages><li>Look</li><li>Gather</li></PlanStages>
            <PlanStageTicks><li>3480000</li><li>3600000</li></PlanStageTicks>
          </li>
          <li>
            <PlanId>2</PlanId>
            <PlanFaction>Faction_2</PlanFaction>
            <PlanTown>9</PlanTown>
            <PlanTownName>Burnt Camp</PlanTownName>
            <PlanTarget>0</PlanTarget>
            <PlanReason>Raiding</PlanReason>
            <PlanSince>3700000</PlanSince>
            <PlanStages><li>Look</li></PlanStages>
            <PlanStageTicks><li>3700000</li></PlanStageTicks>
          </li>
        </Ops_Plans>
      </li>
      <li Class="Example.GameComponent_Knowledge">
        <Know_Facts>
          <li>
            <Knower>2</Knower>
            <SubjectKind>Map</SubjectKind>
            <Way>Pictured</Way>
            <Learned>3000000</Learned>
          </li>
          <li>
            <KnowerKind>Colony</KnowerKind>
            <SubjectKind>Plan</SubjectKind>
            <Subject>7</Subject>
            <Way>Overheard</Way>
            <Learned>3500000</Learned>
            <Until>3900000</Until>
          </li>
        </Know_Facts>
      </li>
    </components>
  </game>"""


@needs_indexer
class RimWorldPlansTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.saves, self.cache = root / "Saves", root / "cache"
        self.saves.mkdir()
        text = (FIXTURES / "rimworld" / "Example.rws").read_text(encoding="utf-8")
        (self.saves / "Ops.rws").write_text(text.replace("    </maps>\n  </game>", COMPONENTS), encoding="utf-8")
        self.operations = root / "operations.json"
        self.operations.write_text(json.dumps(OPERATIONS), encoding="utf-8")

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def run_main(self, *args):
        out = io.StringIO()
        code = save_main([*args, "--saves", str(self.saves), "--cache", str(self.cache)], environ=ONLY_INDEXER, out=out)
        return code, out.getvalue()

    def test_plans_and_facts_are_read_with_defaults_and_named_from_the_save(self):
        code, text = self.run_main("plans", "--operations", str(self.operations), "--json")
        self.assertEqual(code, EXIT_OK)
        data = json.loads(text)["data"]
        first, second = data["snapshot"]["plans"]
        self.assertEqual((first["sender"]["name"], first["from"]["name"], first["target"]["name"], first["stage"], first["state"]),
                         ("Example Raiders", "Raider Camp", "Example Home", "Gather", "afoot"))
        self.assertEqual((second["stage"], second["from"]["standing"], second["from"]["name"]), ("Look", False, "Burnt Camp"))
        faction_fact, colony_fact = data["snapshot"]["facts"]
        self.assertEqual((faction_fact["knower"]["kind"], faction_fact["knower"]["name"], faction_fact["until"]),
                         ("faction", "Example Raiders", None))
        self.assertEqual((colony_fact["knower"]["kind"], colony_fact["knower"]["name"], colony_fact["until"]),
                         ("colony", "Example Colony", 3900000))
        self.assertEqual(sorted(look["what"] for look in data["looks"]), ["from-gone", "plan-gone"])

    def test_no_operations_file_is_said_in_words(self):
        code, _ = self.run_main("plans", "--operations", str(Path(self.tmp.name) / "none.json"))
        self.assertEqual(code, EXIT_USAGE)
        with self.assertRaises(save_plans.OperationsError):
            save_plans.operations_files(None, {"PHOBOS_GAMES": str(Path(self.tmp.name) / "none.json")}, cwd=self.tmp.name)

    def test_an_operations_file_must_say_where_and_what_states(self):
        broken = dict(OPERATIONS, plans={**OPERATIONS["plans"], "states": None})
        self.operations.write_text(json.dumps(broken), encoding="utf-8")
        with self.assertRaises(save_plans.OperationsError) as caught:
            save_plans.load_operations([self.operations])
        self.assertIn("states", str(caught.exception))

    def test_a_check_knows_the_world_objects_and_factions_the_save_holds(self):
        """1.290.0: worldObjects and factions, so a record naming a place or a faction can be held to those there are."""
        checks = Path(self.tmp.name) / "checks.json"
        checks.write_text(json.dumps({"checks": [
            {"id": "town", "title": "A plan's town stands", "source": "save", "select": OPERATIONS["plans"]["select"],
             "read": {"plan": "PlanId", "town": "PlanTown", "sender": "PlanFaction"},
             "fault": "not contains(worldObjects, town) or not contains(factions, sender)", "says": "plan {plan} from {town}"}]}),
            encoding="utf-8")
        code, text = self.run_main("checks", "--checks", str(checks), "--json")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual([f["text"] for f in json.loads(text)["data"]["checks"][0]["findings"]], ["plan 2 from 9"])


if __name__ == "__main__":
    unittest.main()
