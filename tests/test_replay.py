"""replay (1.227.0): a repository's own rule run over a history. The two programs a repository names are stood in for here."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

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


class Repository(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / "config").mkdir()
        (self.root / replay.CONFIG).write_text(json.dumps(CONFIG), encoding="utf-8")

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

    def test_a_config_without_its_commands_is_refused(self):
        (self.root / replay.CONFIG).write_text(json.dumps({"replays": [{"name": "x", "inputs": []}]}), encoding="utf-8")
        with self.assertRaises(replay.ReplayError):
            replay.load(self.root)


if __name__ == "__main__":
    unittest.main()
