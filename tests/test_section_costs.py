"""section_costs (1.327.0): what each timed section of a mod costs, from a game meter's counters, game-free, on made-up counters;
and rimworld-perf's `sections` report over a made-up recording that holds them."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from support import FIXTURES
import test_rimworld_perf as rimworld
from phobos_modkit import section_costs as sc
from phobos_modkit.games.rimworld import perf, perf_cli

SPEC = sc.Spec("game.ms", "game.calls", "game.things", "section", "timing")
COUNTERS = {
    "game.ms": {"section=look / mill": (3.0, 4.0, 10), "section=look / a=b, c": (6.0, 6.0, 5), "section=net": (0.0, 0.0, 10),
                "section=timing": (0.5, 0.5, 10)},
    "game.calls": {"section=look / mill": (12.0, 12.0, 10), "section=look / a=b, c": (2.0, 2.0, 5), "section=net": (0.0, 0.0, 10)},
    "game.things": {"section=look / mill": (3.0, 3.0, 10)},
}


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.found, self.own = sc.sections(lambda name: COUNTERS.get(name, {}), SPEC)

    def test_costliest_first_and_the_timing_s_own_cost_apart(self):
        self.assertEqual(["look / a=b, c", "look / mill", "net"], [s.name for s in self.found])
        self.assertEqual(5.0, self.own.total_ms)

    def test_a_tick_a_call_and_for_one(self):
        mill = self.found[1]
        self.assertAlmostEqual(0.1, mill.ms_a_tick(30.0))
        self.assertAlmostEqual(250.0, mill.us_a_call)
        self.assertAlmostEqual(0.1 / 3, mill.for_one(30.0))
        self.assertEqual(30.0, mill.total_ms)

    def test_what_is_not_known_says_so(self):
        net = self.found[2]
        self.assertIsNone(net.us_a_call)                             # it never ran
        self.assertIsNone(net.for_one(30.0))                         # nothing counts its things
        self.assertIsNone(self.found[1].ms_a_tick(None))
        row = sc.rows([net], None)[0]
        self.assertEqual(("net", "-", "-", "-", "0", "-", "-", "0.0"), row)

    def test_a_row_marks_what_is_over_a_budget(self):
        rows = sc.rows(self.found, 30.0, tick_ms=2.0, budget=0.15)
        self.assertEqual("look / a=b, c **over**", rows[0][0])
        self.assertEqual("10.00%", rows[0][2])
        self.assertEqual("look / mill", rows[1][0])
        self.assertEqual(len(sc.HEADERS), len(rows[0]))

    def test_no_counters_no_sections(self):
        self.assertEqual(([], None), sc.sections(lambda name: {}, SPEC))

    def test_rimworld_s_names(self):
        spec = sc.load(perf.SECTIONS_FILE)
        self.assertEqual(("rimworld.section.ms", "rimworld.section.calls", "rimworld.section.things"),
                         (spec.milliseconds, spec.calls, spec.things))


def with_sections(folder):
    """The made-up game's counters, with two seconds of the Framework's section counters added."""
    kept = json.loads((FIXTURES / "rimworld" / "perf" / "counters-maps.json").read_text(encoding="utf-8"))
    stamps = sorted({e["timestamp"] for e in kept["Events"]})[:2]
    for stamp in stamps:
        for name, kind, values in (("rimworld.section.ms (ms / 1 sec)", "Rate", {"machine look / chipper": 6.0, "the timing itself": 0.2}),
                                   ("rimworld.section.calls ({call} / 1 sec)", "Rate", {"machine look / chipper": 12, "the timing itself": 12}),
                                   ("rimworld.section.things ({thing})", "Metric", {"machine look / chipper": 5})):
            for section, value in values.items():
                kept["Events"].append({"timestamp": stamp, "provider": "DThorga.RimWorld", "name": name, "tags": "section=" + section,
                                       "counterType": kind, "value": value})
    path = Path(folder) / "counters-sections.json"
    path.write_text(json.dumps(kept), encoding="utf-8")
    return path


class RimWorldReportTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="phobos-sections-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        mods = mock.patch.object(perf, "active_mod_assemblies", return_value=(rimworld.MODS, set()))
        mods.start()
        self.addCleanup(mods.stop)

    def cli(self, *argv):
        out = io.StringIO()
        code = perf_cli.main([*argv, "--cache", str(self.folder / "cache"), "--workshop", str(self.folder), "--game", str(self.folder),
                              "--config", str(self.folder)], environ={}, out=out)
        return code, out.getvalue()

    def test_a_recording_that_holds_them(self):
        code, text = self.cli("index", str(rimworld.TRACE), "--counters", str(with_sections(self.folder)), "--label", "sections")
        self.assertEqual(perf_cli.EXIT_OK, code, text)
        self.assertIn("## What our timed sections cost", text)
        code, text = self.cli("sections", "--budget", "0.005")
        self.assertEqual(perf_cli.EXIT_OK, code, text)
        self.assertIn("| machine look / chipper **over** | 0.0100 |", text)          # 6 ms a second at 600 ticks a second
        self.assertIn("| 500.0 | 24 | 5 | 0.00200 | 12.0 |", text)
        self.assertIn("The timing itself cost about 0.0003 ms a tick", text)
        self.assertNotIn("| the timing itself |", text)

    def test_a_recording_without_them_says_what_it_needs(self):
        self.cli("index", str(rimworld.TRACE), "--counters", str(rimworld.COUNTERS), "--label", "older")
        code, text = self.cli("sections")
        self.assertEqual(perf_cli.EXIT_OK, code, text)
        self.assertIn("D'thorga Framework 0.898.0 and newer", text)
        self.assertNotIn("timed sections cost", self.cli("report")[1])


if __name__ == "__main__":
    unittest.main()
