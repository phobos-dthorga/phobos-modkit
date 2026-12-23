"""test-pass's seen-often step and its short list for a session's end (1.293.0). Every file here is written by hand."""
import json
import subprocess
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import testpass, testpass_brief
from test_testpass import CONFIG, Repo


def seen(key, day, on="Vehicle_1", save=""):
    line = {"format": 1, "time": f"2026-12-{day:02d}T10:00:00Z", "key": key, "mod": "D'thorga Framework", "version": "0.118.0",
            "detail": "M1A2", "on": on}
    if save:
        line["save"] = save
    return json.dumps(line)


def many(key, count, days, things=2):
    return [seen(key, 1 + n % days, on=f"Vehicle_{n % things}") for n in range(count)]


class SeenOften(unittest.TestCase):
    def test_a_row_seen_often_reaches_the_bar(self):
        repo = Repo(seen=many("vehicles.track-thrown", 10, 3))
        try:
            steady = repo.evidence().steadiness("1")
            self.assertEqual((steady.notes, steady.days, steady.things), (10, 3, 2))
            self.assertTrue(steady.often)
        finally:
            repo.close()

    def test_each_shortfall_is_said(self):
        repo = Repo(seen=many("vehicles.track-thrown", 4, 2, things=1))
        try:
            steady = repo.evidence().steadiness("1")
            self.assertFalse(steady.often)
            self.assertEqual(steady.short, ("4 of 10 notes", "2 of 3 days", "1 of 2 saves or things"))
        finally:
            repo.close()

    def test_saves_count_as_spread(self):
        notes = [seen("vehicles.track-thrown", 1 + n % 3, on="Vehicle_1", save=f"Save{n % 2}") for n in range(10)]
        repo = Repo(seen=notes)
        try:
            steady = repo.evidence().steadiness("1")
            self.assertEqual((steady.saves, steady.things), (2, 1))
            self.assertTrue(steady.often)
        finally:
            repo.close()

    def test_notes_naming_nothing_are_not_asked_for_spread(self):
        notes = [seen("vehicles.track-thrown", 1 + n % 3, on="") for n in range(10)]
        repo = Repo(seen=notes)
        try:
            self.assertTrue(repo.evidence().often("1"))
        finally:
            repo.close()

    def test_a_row_in_parts_needs_every_part(self):
        config = dict(CONFIG, rows={"1": {"parts": {"thrown": ["vehicles.track-thrown"], "mended": ["vehicles.track-mended"]}}})
        repo = Repo(seen=many("vehicles.track-thrown", 12, 4), config=config)
        try:
            steady = repo.evidence().steadiness("1")
            self.assertFalse(steady.often)
            self.assertIn("1 of 2 parts", steady.short)
        finally:
            repo.close()

    def test_the_map_sets_its_own_bar(self):
        repo = Repo(seen=many("vehicles.track-thrown", 3, 1), config=dict(CONFIG, seenOften={"notes": 3, "days": 1}))
        try:
            self.assertTrue(repo.evidence().often("1"))
        finally:
            repo.close()

    def test_a_bad_bar_is_refused(self):
        for bar in ({"notes": 0}, {"weeks": 2}, {"days": "3"}, [3]):
            with self.assertRaises(testpass.TestPassError):
                testpass.parse_bar({"seenOften": bar})

    def test_a_row_with_no_counting_note_has_no_steadiness(self):
        repo = Repo()
        try:
            self.assertIsNone(repo.evidence().steadiness("1"))
            self.assertFalse(repo.evidence().often("1"))
        finally:
            repo.close()

    def test_the_report_shows_seen_often_apart(self):
        repo = Repo(seen=many("vehicles.track-thrown", 10, 3) + [seen("harrier.sortie", 2)])
        doc = repo.root / "docs" / "test-pass.md"       # a row asking for a look: seen often, and never accepted for it (1.315.0)
        doc.write_text(repo.doc().replace("The tank stops |", "The tank looks right |"), encoding="utf-8")
        try:
            code, text = repo.run("report")
            self.assertEqual(code, 0)
            self.assertIn("1 seen often, 1 seen working, 0 accepted", text)
            self.assertIn("## Seen often, awaiting your word", text)
            self.assertIn("10 notes, 3 days, 2 things", text)
            self.assertNotIn("untested", text.lower())
            code, text = repo.run("report", "--json")
            rows = {r["id"]: r for r in json.loads(text)["data"]["rows"]}
            self.assertTrue(rows["1"]["steady"]["often"])
            self.assertFalse(rows["P1"]["steady"]["often"])
            self.assertIsNone(rows["4"]["steady"])
        finally:
            repo.close()

    def test_seen_often_never_writes_a_verdict(self):
        repo = Repo(seen=many("vehicles.track-thrown", 10, 3))
        try:
            repo.run("apply", "--apply")
            self.assertNotIn("Passed", repo.doc().splitlines()[6])
        finally:
            repo.close()


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, stdin=subprocess.DEVNULL)


class Brief(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(seen=many("vehicles.track-thrown", 10, 3))
        root = self.repo.root
        git(root, "init", "-q")
        git(root, "config", "core.fsmonitor", "false")  # Git's file watcher can hang the add that follows
        git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "add", "docs/test-pass.md")
        git(root, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "start")
        doc = root / "docs" / "test-pass.md"
        text = doc.read_text(encoding="utf-8").replace(
            "| 1 | **A thrown track** (Framework 0.115.0) | Destroy a track | The tank stops |",
            "| 1 | **A thrown track** (Framework 0.116.0) | Destroy a track | The tank looks right |\n"
            "| 5 | **A new winch** (Framework 0.116.0) | Winch a truck out | It comes out of the mud |")
        doc.write_text(text, encoding="utf-8")

    def tearDown(self):
        self.repo.close()

    def test_the_rows_a_session_changed_come_seen_first(self):
        code, text = self.repo.run("brief", "--since", "HEAD")
        self.assertEqual(code, 0, text)
        self.assertIn("# Short list: 2 rows from this work for your word", text)
        self.assertLess(text.index("**1. A thrown track**: seen often"), text.index("**5. A new winch**"))
        self.assertIn("What passes: It comes out of the mud", text)
        self.assertIn('"1 yes"', text)
        self.assertNotIn("Headlights", text)
        self.assertNotIn("untested", text.lower())

    def test_named_rows_and_top(self):
        code, text = self.repo.run("brief", "--rows", "P1,4", "--top", "1")
        self.assertEqual(code, 0, text)
        self.assertIn("Short list: 1 row", text)

    def test_a_row_with_a_verdict_is_left_out(self):
        code, text = self.repo.run("brief", "--rows", "2")
        self.assertEqual(code, 0)
        self.assertIn("No row named waits for your word.", text)

    def test_since_or_rows_is_needed(self):
        code, _ = self.repo.run("brief")
        self.assertEqual(code, 2)

    def test_changed_lines_read_a_diff(self):
        diff = "@@ -3,0 +4,2 @@ x\n+a\n+b\n@@ -9 +11 @@\n-c\n+d\n"
        self.assertEqual(testpass_brief.changed_lines(diff), {3, 4, 10})

    def test_plain_cuts_on_a_word(self):
        self.assertEqual(testpass_brief.plain("**Bold** [a link](x) and `code` words here", 21), "Bold a link and code…")


if __name__ == "__main__":
    unittest.main()
