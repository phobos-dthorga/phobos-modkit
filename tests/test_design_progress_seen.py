"""design-progress (1.286.0, phobos-rimworld's slice dp-s4): "seen in play" worked out from the owner's test-list verdicts (the
owner's card dp-seen: every test row a slice names has a passed verdict, with counts until then), read through the test-pass code.
Synthetic lists, test lists and verdict files only."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import design_progress as dp

TEST_LIST = """# Test list

## Things

| # | What | Passes when |
| --- | --- | --- |
| 1 | **The kettle** | It boils. **Passed: the owner, 17 Dec 2026, in conversation.** |
| 2 | **The tap** | It runs. |
| 3 | **The lid** | It shuts. |
| 4 | **The spout** | It pours. **Seen working by the game, 18 Dec 2026; awaiting the owner's word.** |
"""

LIST = {"schemaVersion": 1, "project": {"id": "ab", "title": "A made-up design"}, "slices": [
    {"id": "ab-s1", "name": "All passed", "go": {"date": "2026-12-18", "words": "Go"}, "tests": ["1", "2"]},
    {"id": "ab-s2", "name": "In pieces", "go": {"date": "2026-12-18", "words": "Go"}, "tests": ["1"], "pieces": [
        {"id": "ab-s2.1", "name": "One", "tests": ["3", "1"]},
        {"id": "ab-s2.2", "name": "Dropped", "state": "dropped", "why": "not wanted", "tests": ["4"]}]},
    {"id": "ab-s3", "name": "Seen, not passed", "tests": ["4", "9"]},
    {"id": "ab-s4", "name": "Names no rows"},
    {"id": "ab-s5", "name": "An idea", "state": "sketch", "tests": ["1"]},
]}


class SeenInPlayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "repo"
        (self.root / "config" / "designs").mkdir(parents=True)
        (self.root / "config" / "designs" / "ab.json").write_text(json.dumps(LIST), encoding="utf-8")
        self.verdicts = self.base / "verdicts.jsonl"
        self.environ = {"PHOBOS_COMPANION_GAMES": str(self.base / "no-games.json"), "PHOBOS_DECISIONS": str(self.base / "answers"),
                        "PHOBOS_PICKS": str(self.base / "picked"), "PHOBOS_SETTINGS": str(self.base / "no-settings.json"),
                        "PHOBOS_TEST_VERDICTS": str(self.verdicts)}

    def give(self, *verdicts):
        self.verdicts.write_text("".join(json.dumps({"row": r, "verdict": v, "time": f"2026-12-19T0{n}:00:00Z"}) + "\n"
                                         for n, (r, v) in enumerate(verdicts)), encoding="utf-8")

    def write_test_list(self):
        (self.root / "docs").mkdir()
        (self.root / "docs" / "tests.md").write_text(TEST_LIST, encoding="utf-8")
        (self.root / "config" / "test-evidence.json").write_text(json.dumps({"doc": "docs/tests.md", "rows": {}}), encoding="utf-8")

    def slices(self):
        [project] = dp.progress(dp.load(self.root), None, None, *dp.test_rows(self.root, self.environ))
        return {s["id"]: s for s in project["slices"]}

    def test_every_named_row_passed_is_seen_in_play(self):
        self.write_test_list()
        self.give(("2", "passed"))
        by = self.slices()
        self.assertTrue(by["ab-s1"]["steps"]["seenInPlay"], "row 1 passed in its cell, row 2 by the Companion's verdict")
        self.assertEqual({"named": 2, "passed": 2, "partial": 0, "failed": 0, "missing": []}, by["ab-s1"]["seen"])
        self.assertNotIn("seenInPlay", by["ab-s1"]["notYet"])

    def test_a_count_until_then_and_pieces_rows_counted_once(self):
        self.write_test_list()
        self.give(("3", "partial"))
        by = self.slices()
        self.assertFalse(by["ab-s2"]["steps"]["seenInPlay"])
        self.assertEqual({"named": 2, "passed": 1, "partial": 1, "failed": 0, "missing": []}, by["ab-s2"]["seen"],
                         "rows 1 and 3, row 1 once, and the dropped piece's row 4 left out")

    def test_seen_working_is_not_passed_and_an_unknown_row_is_missing(self):
        self.write_test_list()
        by = self.slices()
        self.assertFalse(by["ab-s3"]["steps"]["seenInPlay"], "only a verdict passes a row, never a sighting")
        self.assertEqual(["9"], by["ab-s3"]["seen"]["missing"])

    def test_a_later_verdict_stands_over_the_cell(self):
        self.write_test_list()
        self.give(("1", "failed"))
        by = self.slices()
        self.assertFalse(by["ab-s1"]["steps"]["seenInPlay"])
        self.assertEqual(1, by["ab-s1"]["seen"]["failed"])

    def test_no_rows_named_or_not_firm_is_null_with_the_reason(self):
        self.write_test_list()
        by = self.slices()
        self.assertIsNone(by["ab-s4"]["steps"]["seenInPlay"])
        self.assertEqual(dp.SEEN_NO_ROWS, by["ab-s4"]["notYet"]["seenInPlay"])
        self.assertIsNone(by["ab-s5"]["steps"]["seenInPlay"], "a sketch is never seen in play")
        self.assertIsNone(by["ab-s5"]["seen"])

    def test_an_unread_test_list_is_null_with_the_reason(self):
        by = self.slices()
        self.assertIsNone(by["ab-s1"]["steps"]["seenInPlay"])
        self.assertTrue(by["ab-s1"]["notYet"]["seenInPlay"].startswith(dp.SEEN_UNREAD))
        self.assertIn("test-evidence.json", by["ab-s1"]["notYet"]["seenInPlay"])

    def test_list_shows_yes_or_the_count(self):
        self.write_test_list()
        self.give(("2", "passed"))
        out = io.StringIO()
        self.assertEqual(0, dp.main(["list", "--root", str(self.root)], out=out, environ=self.environ))
        text = out.getvalue()
        self.assertIn("1 of 2 passed", text, "ab-s2")
        self.assertIn("0 of 2 passed", text, "ab-s3")
        out = io.StringIO()
        dp.main(["list", "--root", str(self.root), "--json"], out=out, environ=self.environ)
        [project] = json.loads(out.getvalue())["data"]["repositories"][0]["projects"]
        self.assertEqual(["ab-s1"], [s["id"] for s in project["slices"] if s["steps"]["seenInPlay"]])

    def test_check_notes_a_row_the_test_list_does_not_hold(self):
        self.write_test_list()
        self.assertEqual(["ab-s3 names test row '9', which the test list does not hold, so it can never be seen in play"],
                         dp.unknown_tests(self.root, dp.load(self.root), self.environ))

    def test_tests_must_be_a_list_of_words(self):
        bad = {**LIST, "slices": [{"id": "ab-s1", "name": "Bad", "tests": [1]}]}
        (self.root / "config" / "designs" / "ab.json").write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(dp.DesignError) as caught:
            dp.load(self.root)
        self.assertIn("'tests' must be a list of words", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
