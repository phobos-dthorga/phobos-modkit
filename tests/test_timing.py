"""timing: the blocks a game's own dev-mode timing writes to its log. The logs are written by hand here, in the shape
D'thorga Framework's timing report prints (docs/timing.md)."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import games, timing

LOG = """Some earlier line
[D'thorga Framework] Timing over 1000 ticks (dev mode on while the work ran):
machine look / chipper: 2.000 ms over 8 calls, average 250.0 us, worst 400.0 us
power-net ledger: 0.500 ms over 4 calls, average 125.0 us, worst 200.0 us
Counted: machine look / chipper = 2; power-net ledger = 1
UnityEngine.StackTraceUtility:ExtractStackTrace ()
Verse.Log:Message (string)

[D'thorga Framework] Timing over 2000 ticks (dev mode on while the work ran):
machine look / chipper: 10.000 ms over 16 calls, average 625.0 us, worst 900.0 us
machine look / computer: 1.000 ms over 16 calls, average 62.5 us, worst 80.0 us
Counted: machine look / chipper = 2; machine look / computer = 4
Vehicles with systems: 3 full, 1 lite, 0 off.
Verse.Log:Message (string)
After the block
"""


class Parsing(unittest.TestCase):
    def test_every_block_is_read_with_its_ticks_sections_and_counts(self):
        blocks = timing.parse(LOG)
        self.assertEqual([b.ticks for b in blocks], [1000, 2000])
        self.assertEqual([b.line for b in blocks], [2, 9])
        first = blocks[0]
        self.assertEqual([s.label for s in first.sections], ["machine look / chipper", "power-net ledger"])
        self.assertEqual([s.count for s in first.sections], [2, 1])
        self.assertEqual(first.sections[0].calls, 8)
        self.assertAlmostEqual(first.per_tick(first.sections[0]), 0.002)
        self.assertEqual(first.others, [])

    def test_a_mods_own_summary_is_kept_and_the_stack_and_later_lines_are_not(self):
        newest = timing.parse(LOG)[-1]
        self.assertEqual(newest.others, ["Vehicles with systems: 3 full, 1 lite, 0 off."])

    def test_a_block_without_ticks_gives_no_figure_a_tick(self):
        blocks = timing.parse("Timing (dev mode on while the work ran):\nradio net: 1.000 ms over 2 calls, average 500.0 us, worst 600.0 us\n")
        self.assertIsNone(blocks[0].ticks)
        self.assertIsNone(blocks[0].per_tick(blocks[0].sections[0]))
        self.assertIsNone(blocks[0].sections[0].count)

    def test_a_log_with_no_block_has_none(self):
        self.assertEqual(timing.parse("nothing here\nradio net: 1.000 ms over 2 calls, average 500.0 us, worst 600.0 us\n"), [])


class Command(unittest.TestCase):
    def run_it(self, *args, text=LOG):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "Player.log"
            log.write_text(text, encoding="utf-8")
            out = io.StringIO()
            code = timing.main(["read", "--log", str(log), *args], environ={}, out=out)
            return code, out.getvalue()

    def test_the_newest_block_is_shown_with_one_things_cost(self):
        code, text = self.run_it("--json")
        self.assertEqual(code, timing.EXIT_OK)
        data = json.loads(text)["data"]
        self.assertEqual(len(data["blocks"]), 1)
        chipper = data["blocks"][0]["sections"][0]
        self.assertEqual(chipper["label"], "machine look / chipper")
        self.assertAlmostEqual(chipper["msPerTick"], 0.005)
        self.assertFalse(chipper["over"])

    def test_the_budget_marks_what_is_over_it(self):
        code, text = self.run_it("--budget", "0.001", "--json")
        sections = json.loads(text)["data"]["blocks"][0]["sections"]
        self.assertEqual([s["over"] for s in sections], [True, False])
        code, markdown = self.run_it("--budget", "0.001")
        self.assertIn("machine look / chipper **over**", markdown)
        self.assertIn("**over it**", markdown)

    def test_all_shows_every_block_newest_first(self):
        code, text = self.run_it("--all", "--json")
        self.assertEqual([b["ticks"] for b in json.loads(text)["data"]["blocks"]], [2000, 1000])

    def test_a_log_with_no_block_says_how_one_is_written(self):
        code, text = self.run_it(text="nothing\n")
        self.assertEqual(code, timing.EXIT_OK)
        self.assertIn("no timing block", text)

    def test_a_missing_log_fails_and_names_it(self):
        out = io.StringIO()
        code = timing.main(["read", "--log", "no-such-folder/Player.log", "--no-redact"], environ={}, out=out)
        self.assertEqual(code, timing.EXIT_FAILED)
        self.assertIn("cannot read", out.getvalue())

    def test_a_game_the_kit_does_not_know_asks_for_the_log(self):
        out = io.StringIO()
        self.assertEqual(timing.main(["read", "--game-log", "nosuchgame"], environ={}, out=out), timing.EXIT_USAGE)
        self.assertIn("give --log", out.getvalue())


class GameLogs(unittest.TestCase):
    def test_rimworlds_log_comes_from_its_logs_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            found = games.log_file("rimworld", environ={"RIMWORLD_LOGS_PATH": tmp})
            self.assertEqual(Path(found), Path(tmp) / "Player.log")

    def test_an_unknown_game_has_none(self):
        self.assertIsNone(games.log_file("nosuchgame", environ={}))


if __name__ == "__main__":
    unittest.main()
