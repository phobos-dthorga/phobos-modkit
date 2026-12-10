"""replay (1.227.0): a repository's own rule run over a history. The two programs a repository names are stood in for here."""
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import replay

CONFIG = {"replays": [{"name": "lamps", "title": "lamps over a year", "inputs": ["{python}", "inputs.py"],
                       "runner": ["runner"], "build": ["build-it"], "place": "lamp", "period": "month", "group": "room",
                       "whole": "house"}]}
INPUTS = {"facts": [["From", "a test"]], "notes": ["Made up."], "periods": ["Jan", "Feb", "Mar", "Apr"],
          "places": [{"key": "a", "name": "Attic lamp", "group": "Attic", "measures": {}},
                     {"key": "b", "name": "Hall lamp", "group": "Hall", "measures": {}}]}


def answer(figures):
    """What the stand-in rule says: lamp b is Dim once the figure "dim" is at least 2."""
    dim = figures.get("dim", 1) >= 2
    return {"states": ["Lit", "Bright", "Dim"], "causes": ["None", "Draught"], "figures": {"dim": figures.get("dim", 1)},
            "defaults": {"dim": 1},
            "places": [{"key": "a", "values": [10, 10, 10, 10], "trends": [10, 10, 10, 10], "states": [0, 0, 0, 0],
                        "causes": [0, 0, 0, 0], "series": {"glow": [1, 1, 1, 1]}},
                       {"key": "b", "values": [10, 8, 10, None], "trends": [10, 10, 10, None],
                        "states": [0, 2 if dim else 0, 0, None], "causes": [0, 1, 0, 0], "series": {"glow": [1, 0.5, 1, None]}}],
            "groups": [{"key": "Attic", "name": "Attic", "values": [10] * 4, "trends": [10] * 4, "states": [0] * 4},
                       {"key": "Hall", "name": "Hall", "values": [10, 8, 10, None], "trends": [10, 10, 10, None],
                        "states": [0, 0, 0, None]}],
            "whole": {"values": [20, 18, 20, 10], "trends": [20, 20, 20, 20], "states": [0, 0, 0, 0]}}


class Done:
    def __init__(self, stdout="", returncode=0, stderr=""):
        self.stdout, self.returncode, self.stderr = stdout, returncode, stderr


class StandIn:
    """Stands in for subprocess.run: answers the inputs program, the build and the runner, and keeps what each was handed."""

    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def __call__(self, command, cwd=None, input=None, **_):
        self.calls.append((command, input))
        if self.fail and self.fail in command:
            return Done(returncode=3, stderr="it broke")
        if "inputs.py" in command:
            return Done(json.dumps(INPUTS))
        if command == ["runner"]:
            return Done(json.dumps(answer(json.loads(input)["figures"])))
        return Done()


class Owned(StandIn):
    """As StandIn, with an own program that keeps dim at 5 and answers the file it would write."""

    def __init__(self, path="own/lamps.json"):
        super().__init__()
        self.path = path

    def __call__(self, command, cwd=None, input=None, **kw):
        if command == ["own-it"]:
            self.calls.append((command, input))
            asked = json.loads(input)
            figures = {"dim": 5.0, **asked["figures"]}
            for name in asked["remove"]:
                figures.pop(name, None)
            return Done(json.dumps({"path": self.path, "figures": figures, "text": json.dumps(figures)}))
        return super().__call__(command, cwd, input, **kw)


class Repository(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "config").mkdir()
        (self.root / replay.CONFIG).write_text(json.dumps(CONFIG), encoding="utf-8")
        self.cache = self.root / "cache"
        patched = mock.patch.dict(os.environ, {"PHOBOS_MODKIT_CACHE": str(self.cache)})
        patched.start()
        self.addCleanup(patched.stop)

    def run_it(self, *words, run=None):
        out = io.StringIO()
        run = run or StandIn()
        code = replay.main([*words, "--root", str(self.root)], out=out, run=run)
        return code, out.getvalue(), run


class Parts(unittest.TestCase):
    def test_figures_and_sweeps_are_read_from_words(self):
        self.assertEqual(replay.parse_figures(["a=1.5", "b = -2"]), {"a": 1.5, "b": -2.0})
        self.assertEqual(replay.parse_sweep("a=1,2,3"), ("a", [1.0, 2.0, 3.0]))
        for wrong in (["a"], ["=1"], ["a=x"]):
            with self.assertRaises(replay.ReplayError):
                replay.parse_figures(wrong)
        with self.assertRaises(replay.ReplayError):
            replay.parse_sweep("a=")

    def test_changes_of_state_skip_periods_not_measured(self):
        self.assertEqual(replay.flips([0, None, 0, 2, 2, None, 0]), 2)
        self.assertEqual(replay.counts([0, 2, None, 2, 7], 3), [1, 0, 2])

    def test_stays_in_a_state_are_measured_in_periods(self):
        self.assertEqual(replay.spells([0, 2, 2, 0, None, 2, 1, 1, 1], 3), [[1, 1], [3], [2, 1]])
        found = replay.summary(answer({"dim": 2}))
        self.assertEqual(found["stays"][2], {"times": 1, "middle": 1, "longest": 1})
        self.assertEqual(found["wholeStays"][2]["times"], 0)

    def test_a_run_in_a_few_figures(self):
        found = replay.summary(answer({"dim": 2}))
        self.assertEqual((found["still"], found["places"], found["flips"], found["whole"]), (1, 2, 1.0, [4, 0, 0]))
        self.assertAlmostEqual(found["shares"][2], 1 / 7)

    def test_a_cause_is_said_in_words(self):
        self.assertEqual([replay.words(n) for n in ("PoorHarvest", "trade_down", "War", "")], ["Poor harvest", "Trade down", "War", ""])

    def test_each_stay_outside_the_first_state_is_found(self):
        self.assertEqual(replay.episodes([0, 2, 2, 0, None, 1, 1, 2], 3), [(2, 1, 2), (1, 5, 6), (2, 7, 7)])
        self.assertEqual(replay.episodes([0, 0, None], 3), [])

    def test_a_spread_is_by_rank(self):
        self.assertEqual(replay.spread(range(1, 12)), [1, 2, 6, 10, 11])
        self.assertIsNone(replay.spread([]))


class Commands(Repository):
    def test_list_names_the_repositorys_replays(self):
        code, text, _ = self.run_it("list")
        self.assertEqual(code, replay.EXIT_OK)
        self.assertIn("| lamps | lamps over a year |", text)

    def test_no_config_is_said_in_words(self):
        (self.root / replay.CONFIG).unlink()
        self.assertIn("has none", self.run_it("list")[1])
        self.assertEqual(self.run_it("run", "lamps")[0], replay.EXIT_FAILED)

    def test_a_run_joins_the_two_programs_and_reports(self):
        code, text, run = self.run_it("run", "lamps", "--set", "dim=2", "--pass", "--save \"My Save\"")
        self.assertEqual(code, replay.EXIT_OK)
        self.assertEqual(run.calls[0][0][1:], ["inputs.py", "--save", "My Save"])
        self.assertEqual(run.calls[1][0], ["build-it"])
        self.assertEqual(json.loads(run.calls[2][1])["figures"], {"dim": 2.0})
        self.assertIn("From: a test", text)
        self.assertIn("2 lamps over 4 months", text)
        self.assertIn("**1 of 2 never left Lit**", text)
        self.assertIn("| dim | 1 | 2 |", text)
        self.assertIn("| Hall lamp | Hall | 2 | 0 | 1 | 2 | -20.0% | +0.0% | Draught |", text)
        self.assertIn("| House | 4 | 0 | 0 | 0 | -50.0% | +0.0% |", text)
        self.assertIn("| glow | 0.50 |", text)
        self.assertIn("## How long each state lasts, in months", text)
        self.assertIn("| Dim | 0 | - | - | - | 1 | 1 | 1 |", text)
        self.assertIn("Made up.", text)

    def test_a_sweep_gives_a_line_a_value(self):
        code, text, run = self.run_it("run", "lamps", "--sweep", "dim=1,2")
        self.assertEqual(code, replay.EXIT_OK)
        self.assertEqual(sum(command == ["runner"] for command, _ in run.calls), 2)
        self.assertIn("| 1 | 100.0% | 0.0% | 0.0% | 2 of 2 |", text)
        self.assertIn("| 2 | 85.7% | 0.0% | 14.3% | 1 of 2 |", text)
        self.assertIn("| never / never |", text)

    def test_a_kept_history_is_run_without_the_inputs_program(self):
        kept = self.root / "kept.json"
        code, _, _ = self.run_it("run", "lamps", "--keep", str(kept))
        self.assertEqual((code, json.loads(kept.read_text(encoding="utf-8"))["periods"]), (replay.EXIT_OK, INPUTS["periods"]))
        code, _, run = self.run_it("run", "lamps", "--inputs", str(kept))
        self.assertEqual(code, replay.EXIT_OK)
        self.assertFalse(any("inputs.py" in command for command, _ in run.calls))

    def test_json_carries_the_whole_answer(self):
        code, text, _ = self.run_it("run", "lamps", "--json")
        found = json.loads(text)
        self.assertEqual((code, found["tool"], found["data"]["replay"]), (replay.EXIT_OK, "replay", "lamps"))
        self.assertEqual(len(found["data"]["result"]["places"]), 2)

    def test_a_program_that_fails_is_reported_not_raised(self):
        for broken in ("inputs.py", "build-it", "runner"):
            with self.subTest(broken=broken):
                self.assertEqual(self.run_it("run", "lamps", run=StandIn(fail=broken))[0], replay.EXIT_FAILED)

    def test_an_answer_of_the_wrong_length_is_refused(self):
        def short(command, cwd=None, input=None, **_):
            if command == ["runner"]:
                wrong = answer({})
                wrong["places"][0]["states"] = [0]
                return Done(json.dumps(wrong))
            return StandIn()(command, cwd, input)
        self.assertEqual(self.run_it("run", "lamps", run=short)[0], replay.EXIT_FAILED)

    def test_a_run_is_kept_and_history_shows_it_whole(self):
        self.assertEqual(self.run_it("history")[0], replay.EXIT_FAILED)
        code, text, _ = self.run_it("run", "lamps", "--set", "dim=2")
        self.assertIn("Kept for `replay history lamps`", text)
        kept = json.loads((self.cache / replay.KEPT / "lamps.json").read_text(encoding="utf-8"))
        self.assertEqual((kept["figures"], kept["fromFile"], kept["places"][1]["name"]), ({"dim": 2.0}, False, "Hall lamp"))
        self.assertNotIn("measures", kept["places"][0])
        code, text, run = self.run_it("history")
        self.assertEqual((code, run.calls), (replay.EXIT_OK, []))
        self.assertIn("# History: lamps over a year", text)
        self.assertIn("Figures: changed: dim 2", text)
        self.assertIn("**The house's output against its trend**", text)
        self.assertIn("The house never left Lit in this history.", text)
        self.assertIn("## What put lamps in Dim", text)
        self.assertIn("| Draught | 1 |", text)
        self.assertIn("| Hall | 3 | 0 | 0 | 0 | 0 | 0 | Draught (1) |", text)
        self.assertNotIn("## What put lamps in Bright", text)

    def test_history_names_the_whole_s_stays_and_their_causes(self):
        whole = {"values": [20, 18, 18, 20], "trends": [20, 20, 20, 20], "states": [0, 2, 2, 0]}
        result = {**answer({"dim": 2}), "whole": whole}
        kept = {"replay": replay.load(self.root)[0], "result": result, "periods": INPUTS["periods"], "places": INPUTS["places"],
                "figures": {}, "kept": "2026-12-10T00:00:00+00:00", "repository": "r"}
        text = replay.render_markdown(replay.report_history(kept))
        self.assertIn("| Dim | Feb | Mar | 2 | 50.0% | Draught (1) |", text)
        self.assertIn("Figures: the rule's own", text)

    def test_history_is_offered_to_any_game_and_only_reads(self):
        found = {r["name"]: r for r in __import__("phobos_modkit.manifest", fromlist=["x"]).describe(
            "replay", "phobos_modkit.replay", "")["reports"]}
        self.assertEqual((found["history"]["effect"], found["history"]["scope"]), ("reads", "machine"))
        self.assertTrue(found["history"]["question"])
        self.assertFalse(any(o["required"] for o in found["history"]["options"]))

    def test_figures_list_the_rule_s_own_the_owner_s_and_the_steps(self):
        self.offer()
        code, text, run = self.run_it("figures", "lamps", "--json", run=Owned())
        found = json.loads(text)["data"]
        self.assertEqual(code, replay.EXIT_OK)
        self.assertFalse(any("inputs.py" in command for command, _ in run.calls))
        self.assertEqual(json.loads(next(i for c, i in run.calls if c == ["runner"]))["inputs"], replay.EMPTY)
        row = found["figures"][0]
        self.assertEqual((row["name"], row["default"], row["own"], row["now"], row["steps"]), ("dim", 1.0, 5.0, 5.0, [1.0, 2.0, 3.0]))
        self.assertEqual(found["own"], "own/lamps.json")
        self.assertIn("**dim at 5 is outside the range anyone swept** (1 to 3)", self.run_it("figures", "lamps", run=Owned())[1])

    def test_compare_runs_the_kept_figures_against_the_changed_ones(self):
        self.offer()
        code, text, run = self.run_it("compare", "lamps", "--set", "dim=2", "--rule-own", "--json")
        found = json.loads(text)["data"]
        self.assertEqual(code, replay.EXIT_OK)
        sent = [json.loads(i)["figures"] for c, i in run.calls if c == ["runner"]]
        self.assertEqual(sent, [{}, {"dim": 2.0}])
        self.assertEqual(found["turnedPlaces"], 1)
        feb = found["periods"][1]
        self.assertEqual((feb["kept"], feb["changed"]), ([2, 0, 0], [1, 0, 1]))
        self.assertEqual(feb["turned"], [{"key": "b", "name": "Hall lamp", "group": "Hall", "from": 0, "to": 2}])
        text = self.run_it("compare", "lamps", "--set", "dim=2", "--rule-own")[1]
        self.assertIn("| Feb | 0 / 0 | 0 / 1 | Lit | Lit | 1 |", text)
        self.assertIn("| Hall lamp | Hall | 1 | Lit to Dim (1) |", text)

    def test_compare_starts_from_the_owner_s_own_figures(self):
        self.offer()
        code, text, run = self.run_it("compare", "lamps", "--set", "dim=4", "--json", run=Owned())
        sent = [json.loads(i)["figures"] for c, i in run.calls if c == ["runner"]]
        self.assertEqual((code, sent), (replay.EXIT_OK, [{"dim": 5.0}, {"dim": 4.0}]))
        self.assertEqual(json.loads(text)["data"]["outside"][0]["value"], 4.0)

    def test_own_shows_then_writes_only_inside_the_repository(self):
        self.offer()
        code, text, _ = self.run_it("own", "lamps", "--set", "dim=2", run=Owned())
        self.assertEqual(code, replay.EXIT_OK)
        self.assertIn("Add --write to write it.", text)
        self.assertFalse((self.root / "own").exists())
        code, text, _ = self.run_it("own", "lamps", "--set", "dim=2", "--write", run=Owned())
        self.assertEqual(json.loads((self.root / "own/lamps.json").read_text(encoding="utf-8")), {"dim": 2.0})
        self.assertEqual(self.run_it("own", "lamps", "--set", "nope=2", "--write", run=Owned())[0], replay.EXIT_FAILED)
        self.assertEqual(self.run_it("own", "lamps", "--set", "dim=2", "--write", run=Owned("../away.json"))[0],
                         replay.EXIT_FAILED)
        self.assertEqual(self.run_it("own", "lamps", "--set", "dim=2", "--write", run=Owned(".git/x"))[0], replay.EXIT_FAILED)

    def test_own_needs_an_own_program(self):
        self.assertEqual(self.run_it("own", "lamps")[0], replay.EXIT_FAILED)
        self.assertEqual(json.loads(self.run_it("figures", "lamps", "--json")[1])["data"]["keeps"], False)

    def test_figures_say_no_own_file_while_it_keeps_nothing(self):
        self.offer()
        class Nothing(Owned):
            def __call__(self, command, cwd=None, input=None, **kw):
                if command == ["own-it"]:
                    return Done(json.dumps({"path": "own/lamps.json", "figures": {}, "text": ""}))
                return super().__call__(command, cwd, input, **kw)
        code, text, _ = self.run_it("figures", "lamps", run=Nothing())
        self.assertIn("The owner has kept no figure of their own.", text)
        self.assertNotIn("are kept in", text)

    def offer(self):
        config = json.loads(json.dumps(CONFIG))
        config["replays"][0]["own"] = ["own-it"]
        config["replays"][0]["figures"] = [{"name": "dim", "label": "Dimness", "steps": [3, 1, 2]}]
        (self.root / replay.CONFIG).write_text(json.dumps(config), encoding="utf-8")

    def test_an_offered_figure_needs_steps(self):
        (self.root / replay.CONFIG).write_text(json.dumps({"replays": [{**CONFIG["replays"][0], "figures": [{"name": "dim"}]}]}),
                                               encoding="utf-8")
        with self.assertRaises(replay.ReplayError):
            replay.load(self.root)

    def test_a_config_without_its_commands_is_refused(self):
        (self.root / replay.CONFIG).write_text(json.dumps({"replays": [{"name": "x", "inputs": []}]}), encoding="utf-8")
        with self.assertRaises(replay.ReplayError):
            replay.load(self.root)


if __name__ == "__main__":
    unittest.main()
