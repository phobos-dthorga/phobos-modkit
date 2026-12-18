"""decisions: the owner's open questions from config/decisions.json, and their answers (1.45.0)."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import decisions

SAMPLE = {"schemaVersion": 1, "decisions": [
    {"id": "page-keys", "question": "Renumber the page keys?", "context": "The bar is grouped now.",
     "options": [{"id": "renumber", "label": "Renumber them"}, {"id": "keep", "label": "Keep them"}],
     "lean": "renumber", "why": "They would match the bar", "from": "docs/design-record.md", "asked": "2026-11-19"},
    {"id": "stale-days", "question": "How old before Home speaks up?",
     "options": [{"id": "seven", "label": "Seven days"}, {"id": "three", "label": "Three days"}]}]}


class DecisionsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "sample-repo"
        (self.root / "config").mkdir(parents=True)
        self.write(SAMPLE)
        self.environ = {"PHOBOS_DECISIONS": str(Path(self.temp.name) / "answers")}

    def tearDown(self):
        self.temp.cleanup()

    def write(self, data):
        (self.root / "config" / "decisions.json").write_text(json.dumps(data), encoding="utf-8")

    def test_answers_go_to_one_file_per_repository(self):
        self.assertEqual(decisions.answers_file(self.root, self.environ).name, "sample-repo.jsonl")

    def test_open_first_and_the_last_answer_decides(self):
        self.assertEqual([d["answer"] for d in decisions.listed(self.root, self.environ)], [None, None])
        decisions.answer(self.root, "page-keys", "keep", environ=self.environ)
        decisions.answer(self.root, "page-keys", "renumber", "but keep G for Logs", environ=self.environ)
        found = decisions.listed(self.root, self.environ)
        self.assertEqual(found[0]["id"], "stale-days")
        self.assertEqual(found[1]["answer"]["option"], "renumber")
        self.assertEqual(found[1]["answer"]["words"], "but keep G for Logs")

    def test_other_needs_words_and_unknowns_are_refused(self):
        with self.assertRaises(decisions.DecisionError):
            decisions.answer(self.root, "page-keys", "other", environ=self.environ)
        decisions.answer(self.root, "page-keys", "other", "letters only", environ=self.environ)
        with self.assertRaises(decisions.DecisionError):
            decisions.answer(self.root, "page-keys", "maybe", environ=self.environ)
        with self.assertRaises(decisions.DecisionError):
            decisions.answer(self.root, "no-such", "keep", environ=self.environ)

    def test_a_malformed_config_is_refused_with_its_reason(self):
        for broken in ({"decisions": [{"id": "Bad Id", "question": "q", "options": [{"id": "a"}, {"id": "b"}]}]},
                       {"decisions": [{"id": "one", "question": "q", "options": [{"id": "a"}]}]},
                       {"decisions": [{"id": "one", "question": "q", "options": [{"id": "a"}, {"id": "b"}], "lean": "c"}]},
                       {"decisions": [{"id": "one", "question": "", "options": [{"id": "a"}, {"id": "b"}]}]}):
            self.write(broken)
            with self.assertRaises(decisions.DecisionError):
                decisions.read_config(self.root)

    def test_one_refused_file_is_its_own_repositorys_and_the_others_are_listed(self):
        # 1.281.0, the owner's card decisions-page-refusal: one bad card emptied the whole Decisions page.
        bad = Path(self.temp.name) / "bad-repo"
        (bad / "config").mkdir(parents=True)
        (bad / "config" / "decisions.json").write_text(json.dumps({"decisions": [
            {"id": "ls-collapse", "question": "q", "options": [{"id": "x1.5"}, {"id": "keep"}]}]}), encoding="utf-8")
        for report in ("list", "brief"):
            out = io.StringIO()
            code = decisions.main([report, "--root", str(bad), "--root", str(self.root), "--json"], out, self.environ)
            self.assertEqual(decisions.EXIT_OK, code)
            first, second = json.loads(out.getvalue())["data"]["repositories"]
            self.assertIn("'x1.5'", first["refusal"])
            self.assertNotIn("refusal", second)
            if report == "list":
                self.assertEqual(([], 2), (first["decisions"], len(second["decisions"])))
        out = io.StringIO()
        decisions.main(["list", "--root", str(bad), "--root", str(self.root)], out, self.environ)
        self.assertIn("bad-repo: its decisions file is refused", out.getvalue())
        self.assertIn("page-keys", out.getvalue())

    def test_no_config_is_no_decisions(self):
        (self.root / "config" / "decisions.json").unlink()
        self.assertEqual(decisions.listed(self.root, self.environ), [])

    def test_the_brief_is_silent_until_an_answer_waits_then_names_its_record(self):
        out = io.StringIO()
        self.assertEqual(decisions.main(["brief", "--root", str(self.root)], out, self.environ), 0)
        self.assertEqual(out.getvalue(), "")
        decisions.answer(self.root, "page-keys", "keep", environ=self.environ)
        decisions.answer(self.root, "stale-days", "three", environ=self.environ)
        self.assertEqual(decisions.to_act_on(self.root, self.environ),
                         {"docs/design-record.md": ["page-keys"], "no record named": ["stale-days"]})
        out = io.StringIO()
        decisions.main(["brief", "--root", str(self.root)], out, self.environ)
        self.assertIn("2 answered", out.getvalue())
        self.assertIn("docs/design-record.md: page-keys (1)", out.getvalue())
        decisions.raise_question(self.root, "family-ab12", "Put it right?", environ=self.environ)
        self.assertEqual(decisions.to_act_on(self.root, self.environ)["raised in the Companion"], ["family-ab12"])
        out = io.StringIO()
        decisions.main(["brief", "--root", str(self.root), "--json"], out, self.environ)
        self.assertEqual(json.loads(out.getvalue())["data"]["toActOn"], 3)

    def test_command_line(self):
        out = io.StringIO()
        self.assertEqual(decisions.main(["list", "--root", str(self.root), "--json"], out, self.environ), 0)
        data = json.loads(out.getvalue())["data"]
        self.assertEqual(data["waiting"], 2)
        out = io.StringIO()
        code = decisions.main(["answer", "--root", str(self.root), "--id", "page-keys", "--option", "nope", "--json"],
                              out, self.environ)
        self.assertEqual(code, decisions.EXIT_REFUSED)
        self.assertFalse(json.loads(out.getvalue())["data"]["ok"])
        out = io.StringIO()
        decisions.main(["answer", "--root", str(self.root), "--id", "page-keys", "--option", "keep"], out, self.environ)
        out = io.StringIO()
        decisions.main(["list", "--root", str(self.root)], out, self.environ)
        self.assertIn("ANSWERED Keep them", out.getvalue())

    def test_a_raised_question_is_listed_answered_and_settled_without_touching_the_repository(self):
        before = (self.root / "config" / "decisions.json").read_text(encoding="utf-8")
        decisions.raise_question(self.root, "family-ab12", "Bring Foo and Bar together?", "two copies drifted",
                                 "Code health", self.environ)
        self.assertEqual((self.root / "config" / "decisions.json").read_text(encoding="utf-8"), before)
        self.assertTrue(decisions.raised_file(self.root, self.environ).is_file())
        raised = [d for d in decisions.listed(self.root, self.environ) if d["raised"]]
        self.assertEqual([d["id"] for d in raised], ["family-ab12"])
        self.assertEqual([o["id"] for o in raised[0]["options"]], ["fix", "leave"])
        with self.assertRaises(decisions.DecisionError):
            decisions.raise_question(self.root, "family-ab12", "again?", environ=self.environ)
        with self.assertRaises(decisions.DecisionError):
            decisions.raise_question(self.root, "page-keys", "already the repository's", environ=self.environ)
        decisions.answer(self.root, "family-ab12", "fix", environ=self.environ)
        # A session writes it into the repository with the same id, then settles the raised copy: the answer carries over.
        data = json.loads(before)
        data["decisions"].append({"id": "family-ab12", "question": "Bring Foo and Bar together?",
                                  "options": [{"id": "fix", "label": "Put it right"}, {"id": "leave", "label": "Leave it"}],
                                  "lean": "fix"})
        self.write(data)
        listed = {d["id"]: d for d in decisions.listed(self.root, self.environ)}
        self.assertTrue(listed["family-ab12"]["raised"], "still raised until it is settled")
        decisions.settle(self.root, "family-ab12", self.environ)
        listed = {d["id"]: d for d in decisions.listed(self.root, self.environ)}
        self.assertFalse(listed["family-ab12"]["raised"])
        self.assertEqual(listed["family-ab12"]["answer"]["option"], "fix")
        with self.assertRaises(decisions.DecisionError):
            decisions.settle(self.root, "family-ab12", self.environ)

    def test_raising_refuses_a_bad_id_or_no_question(self):
        for bad_id, question in (("Bad Id", "q"), ("ok-id", "  ")):
            with self.assertRaises(decisions.DecisionError):
                decisions.raise_question(self.root, bad_id, question, environ=self.environ)

    def test_raise_and_settle_on_the_command_line(self):
        out = io.StringIO()
        code = decisions.main(["raise", "--root", str(self.root), "--id", "guard-x", "--question", "Keep guard x?",
                               "--from", "Code health", "--json"], out, self.environ)
        self.assertEqual(code, 0)
        out = io.StringIO()
        decisions.main(["list", "--root", str(self.root)], out, self.environ)
        self.assertIn("RAISED guard-x", out.getvalue())
        self.assertIn("decisions settle", out.getvalue())
        out = io.StringIO()
        decisions.main(["list", "--root", str(self.root), "--json"], out, self.environ)
        self.assertEqual(json.loads(out.getvalue())["data"]["waiting"], 3)
        self.assertEqual(decisions.main(["settle", "--root", str(self.root), "--id", "guard-x"], io.StringIO(), self.environ), 0)
        self.assertEqual(decisions.main(["settle", "--root", str(self.root), "--id", "guard-x"], io.StringIO(), self.environ),
                         decisions.EXIT_REFUSED)


if __name__ == "__main__":
    unittest.main()
