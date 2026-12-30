"""decisions: the owner's open questions from config/decisions.json, and their answers (1.45.0)."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import agent_setup, decisions, design_progress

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
        self.environ = {"PHOBOS_DECISIONS": str(Path(self.temp.name) / "answers"), "CLAUDE_CONFIG_DIR": str(Path(self.temp.name) / "claude"),
                        "PHOBOS_COMPANION_GAMES": str(Path(self.temp.name) / "none.json"), "PHOBOS_CLAIMS": str(Path(self.temp.name) / "claims.json")}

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

    def git(self, *words):
        subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "user.email=me@example.org", "-c", "user.name=Me", "-c", "commit.gpgsign=false",
                        "-C", str(self.root), *words], check=True, capture_output=True, stdin=subprocess.DEVNULL)

    def test_the_repositories_sessions_work_in(self):
        """No games list: the question is found where a session stands, in a worktree of its own too, and an old one of main's is not told again."""
        def ask():
            out = io.StringIO()
            code = decisions.main(["list", "--at-work", "--json", "--no-redact"], out, self.environ)
            return code, json.loads(out.getvalue())["data"]
        self.assertEqual(ask(), (0, {"waiting": 0, "repositories": []}))           # and never this folder's own
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "first")
        tree = Path(self.temp.name) / "swords"
        self.git("worktree", "add", "-q", "--detach", str(tree), "main")
        self.write({"schemaVersion": 1, "decisions": SAMPLE["decisions"][:1]})
        self.git("commit", "-qam", "one was acted on")
        new = {"id": "sword-name", "question": "What is it called?", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]}
        (tree / "config" / "decisions.json").write_text(json.dumps({"schemaVersion": 1, "decisions": [*SAMPLE["decisions"], new]}), encoding="utf-8")
        own = Path(self.temp.name) / "claude" / "sessions"
        own.mkdir(parents=True)
        (own / "1.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "s", "cwd": str(tree)}), encoding="utf-8")
        found = ask()[1]["repositories"]
        self.assertEqual([(r["repository"], r.get("worktree"), [d["id"] for d in r["decisions"]], r["told"]) for r in found],
                         [("sample-repo", None, ["page-keys"], False), ("sample-repo", "swords", ["sword-name"], False)])
        out = io.StringIO()
        decisions.main(["list", "--at-work"], out, self.environ)
        self.assertIn("## sample-repo, in the worktree swords", out.getvalue())
        # A worktree that is on the list itself is told once, whole.
        out = io.StringIO()
        decisions.main(["list", "--root", str(self.root), "--root", str(tree), "--at-work", "--json", "--no-redact"], out, self.environ)
        roots = [r["root"] for r in json.loads(out.getvalue())["data"]["repositories"]]
        self.assertEqual(len(roots), 2)
        self.assertEqual(len(set(roots)), 2)
        # Another commit brought the question to main, and it was settled and taken out there since: the worktree's copy is an old one.
        self.write({"schemaVersion": 1, "decisions": [SAMPLE["decisions"][0], new]})
        self.git("commit", "-qam", "the sword, by another way")
        self.write({"schemaVersion": 1, "decisions": SAMPLE["decisions"][:1]})
        self.git("commit", "-qam", "settled")
        self.assertEqual([r.get("worktree") for r in ask()[1]["repositories"]], [None])
        self.git("branch", "-m", "main", "trunk")                                   # and where nothing says which branch is main
        self.assertEqual([r.get("worktree") for r in ask()[1]["repositories"]], [None])
        Path(self.environ["PHOBOS_COMPANION_GAMES"]).write_text("{ cut", encoding="utf-8")
        self.assertEqual(ask()[0], decisions.EXIT_REFUSED)

    def test_every_worktree_of_a_bare_repository_shares_its_answers(self):
        """A bare repository has no folder of its own to be named by: each layout people keep one in, and an answer given in one worktree is
        told in the other."""
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-qm", "first")
        base = Path(self.temp.name)
        for store, name in ((base / "swords.git", "swords"), (base / "shields" / ".bare", "shields")):
            self.git("clone", "-q", "--bare", str(self.root), str(store))
            trees = [store.parent / f"{name}-{word}" for word in ("main", "work")]
            for tree in trees:
                subprocess.run(["git", "-C", str(store), "worktree", "add", "-q", "--detach", str(tree), "main"], check=True, capture_output=True,
                               stdin=subprocess.DEVNULL)
            self.assertEqual({decisions.answers_file(tree, self.environ).name for tree in trees}, {f"{name}.jsonl"})
            decisions.answer(trees[0], "page-keys", "keep", environ=self.environ)
            self.assertEqual(decisions.to_act_on(trees[1], self.environ) != {}, True)

    def test_from_a_submodule_the_checkout_that_holds_it_is_asked(self):
        inner = self.root / "lib"
        inner.mkdir()
        (self.root / ".git").mkdir()
        (inner / ".git").write_text("gitdir: ../.git/modules/lib\n", encoding="utf-8")
        with mock.patch.object(Path, "cwd", return_value=inner):
            self.assertEqual(decisions._here(), self.root)
            (inner / ".git").write_text("gitdir: elsewhere/.git/worktrees/lib\n", encoding="utf-8")
            self.assertEqual(decisions._here(), inner)          # a repository of its own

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
        decisions.answer(self.root, "stale-days", "other", "ten days,\nnot fewer", environ=self.environ)
        self.assertEqual(decisions.to_act_on(self.root, self.environ),
                         {"docs/design-record.md": ["page-keys"], "no record named": ["stale-days"]})
        out = io.StringIO()
        decisions.main(["brief", "--root", str(self.root)], out, self.environ)
        self.assertIn("2 answered", out.getvalue())
        self.assertIn("docs/design-record.md, page-keys: Renumber the page keys? ANSWERED Keep them\n", out.getvalue())
        self.assertIn("no record named, stale-days: ", out.getvalue())
        self.assertIn("ANSWERED in their own words: ten days, not fewer\n", out.getvalue())
        self.assertEqual(out.getvalue().splitlines()[2] + "\n", agent_setup.begins())
        self.assertLess(out.getvalue().index("## What to do"), out.getvalue().index("ANSWERED"))
        decisions.raise_question(self.root, "family-ab12", "Put it right?", environ=self.environ)
        self.assertEqual(decisions.to_act_on(self.root, self.environ)["raised in the Companion"], ["family-ab12"])
        out = io.StringIO()
        decisions.main(["brief", "--root", str(self.root), "--json"], out, self.environ)
        self.assertEqual(json.loads(out.getvalue())["data"]["toActOn"], 3)

    def test_the_brief_is_cut_short_and_says_so(self):
        many = [{"id": f"card-{n}", "question": "Which? " * 80, "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]} for n in range(23)]
        self.write({"schemaVersion": 1, "decisions": many})
        for card in many:
            decisions.answer(self.root, card["id"], "a", "word " * 700, environ=self.environ)
        lines = decisions._brief_lines(self.root, self.environ)
        self.assertEqual(lines[-1], f"and {23 - len(lines) + 1} more: decisions list --root REPO")
        self.assertGreater(len(lines), 4)
        for roots in (["--root", str(self.root)], ["--root", str(self.root)] * 3):
            out = io.StringIO()
            decisions.main(["brief", *roots], out, self.environ)
            self.assertLess(len(out.getvalue()), 9500)              # Claude Code shows a session 10,000 characters of a hook, and of more only 2,000
            self.assertLess(out.getvalue().index("decisions settle"), 2000)
        self.assertLess(max(map(len, lines)), 1500)
        self.assertEqual(lines[0].count("cut short"), 2)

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


def utc(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


class ReusedIdTests(unittest.TestCase):
    """An answer counts only for the card it was given to (1.348.0; phobos-rimworld's yd-raid-aim, 28 Dec 2026)."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "sample-repo"
        (self.root / "config").mkdir(parents=True)
        self.environ = {"PHOBOS_DECISIONS": str(Path(self.temp.name) / "answers")}

    def card(self, *options, asked="2026-12-28", **more):
        card = {"id": "raid-aim", "question": "What does the raid go for?", "options": [{"id": o, "label": o} for o in options],
                "from": "docs/yard.md", **({"asked": asked} if asked else {}), **more}
        (self.root / "config" / "decisions.json").write_text(json.dumps({"schemaVersion": 1, "decisions": [card]}), encoding="utf-8")

    def answered(self, option, time, words=""):
        """An answer as an earlier card left it in the Companion's folder."""
        path = decisions.answers_file(self.root, self.environ)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({"format": 1, "id": "raid-aim", "option": option, "words": words, "time": time}) + "\n")

    def one(self):
        return decisions.listed(self.root, self.environ)[0]

    def run_main(self, *argv, root=None):
        out = io.StringIO()
        code = decisions.main([*argv, "--root", str(root or self.root)], out, self.environ)
        return code, out.getvalue()

    def test_an_option_the_card_never_offered_leaves_it_open_and_the_list_says_so(self):
        self.answered("as-any-building", "2026-12-18T03:00:00+00:00")
        self.card("her-first", "the-yard", lean="her-first")
        found = self.one()
        self.assertIsNone(found["answer"])
        self.assertEqual("as-any-building", found["setAside"]["option"])
        code, out = self.run_main("list")
        self.assertEqual(0, code)
        self.assertIn("Decisions: 1 waiting", out)
        self.assertIn("(waiting; lean: her-first) [an older answer under this id was set aside: 'as-any-building' on 2026-12-18 UTC, "
                      "not one of this card's options]", out)
        self.assertNotIn("ANSWERED", out)
        self.assertEqual({}, decisions.to_act_on(self.root, self.environ), "a session's start says nothing of it")

    def test_the_option_rule_holds_for_a_card_with_no_asked_day(self):
        self.answered("as-any-building", "2026-12-18T03:00:00+00:00")
        self.card("her-first", "the-yard", asked=None)
        self.assertIsNone(self.one()["answer"])
        self.assertEqual(decisions.EXIT_FAILED, self.run_main("check")[0])

    def test_an_answer_from_before_the_card_was_asked_is_set_aside_even_with_the_same_option(self):
        for option, words in (("keep", ""), ("other", "neither of them")):
            with self.subTest(option=option):
                self.answered(option, "2026-12-18T03:00:00+00:00", words)
                self.card("keep", "change")
                self.assertIsNone(self.one()["answer"])
                self.assertEqual("from before this card was asked", self.one()["setAside"]["why"])

    def test_an_answer_on_the_day_it_was_asked_counts_wherever_that_day_began(self):
        # Asked and answered on the morning of the 28th in Victoria (UTC+11): the answer's UTC day is the 27th.
        self.card("keep", "change")
        for time, counts in (("2026-12-27T13:05:00+00:00", True), ("2026-12-27T10:00:00+00:00", True),
                             ("2026-12-27T09:59:59+00:00", False), ("2026-12-29T04:00:00+00:00", True)):
            with self.subTest(time=time):
                self.answered("keep", time)
                self.assertEqual(counts, self.one()["answer"] is not None)
                self.assertEqual(counts, self.one()["setAside"] is None)
                self.assertEqual(0 if counts else decisions.EXIT_FAILED, self.run_main("check")[0])

    def test_an_asked_time_with_a_zone_is_taken_as_it_is(self):
        self.card("keep", "change", asked="2026-12-28T09:00:00+11:00")
        self.answered("keep", "2026-12-27T21:59:00+00:00")
        self.assertIsNone(self.one()["answer"])
        self.answered("keep", "2026-12-27T22:01:00+00:00")
        self.assertEqual("keep", self.one()["answer"]["option"])

    def test_the_owners_own_words_count_and_so_does_a_day_or_time_nobody_can_read(self):
        self.card("keep", "change")
        self.answered("other", "2026-12-28T04:00:00+00:00", "both, one after the other")
        self.assertEqual("both, one after the other", self.one()["answer"]["words"])
        self.assertEqual(0, self.run_main("check")[0])
        self.card("keep", "change", asked="last week")
        self.answered("keep", "2026-12-01T04:00:00+00:00")
        self.assertEqual("keep", self.one()["answer"]["option"])
        self.card("keep", "change")
        self.answered("keep", "no time")
        self.assertEqual("keep", self.one()["answer"]["option"])

    def test_a_new_answer_counts_after_an_old_one_was_set_aside(self):
        self.answered("as-any-building", "2026-12-18T03:00:00+00:00")
        self.card("her-first", "the-yard")
        decisions.answer(self.root, "raid-aim", "the-yard", environ=self.environ, now=utc("2026-12-28T01:00:00"))
        found = self.one()
        self.assertEqual("the-yard", found["answer"]["option"])
        self.assertIsNone(found["setAside"])

    def test_the_check_refuses_every_such_card_and_says_to_choose_a_new_id(self):
        self.answered("as-any-building", "2026-12-18T03:00:00+00:00")
        self.card("her-first", "the-yard")
        code, out = self.run_main("check")
        self.assertEqual(decisions.EXIT_FAILED, code)
        self.assertIn("raid-aim was answered before ('as-any-building' on 2026-12-18 UTC), and that answer is not one of this card's "
                      "options: choose a new id", out)
        self.assertNotIn("refuses the whole of it", out, "the Decisions page still reads this file")

    def test_a_day_not_begun_is_refused_by_the_check_and_when_answering(self):
        self.card("keep", "change", asked="2027-12-28")
        with self.assertRaises(decisions.CardError) as refused:
            decisions.check(self.root, self.environ, now=utc("2026-12-28T04:00:00"))
        self.assertIn("raid-aim's asked day, 2027-12-28, has not begun", str(refused.exception))
        with self.assertRaises(decisions.DecisionError):
            decisions.answer(self.root, "raid-aim", "keep", environ=self.environ, now=utc("2026-12-28T04:00:00"))
        self.assertFalse(decisions.answers_file(self.root, self.environ).exists(), "nothing recorded")
        self.card("keep", "change")
        self.assertEqual(1, decisions.check(self.root, self.environ, now=utc("2026-12-27T13:05:00"))[0], "its morning in Victoria")

    def test_a_worktree_reads_its_repositorys_answers(self):
        self.answered("as-any-building", "2026-12-18T03:00:00+00:00")
        self.card("her-first", "the-yard")
        tree = Path(self.temp.name) / "worktrees" / "slice-nine"
        (tree / "config").mkdir(parents=True)
        (tree / ".git").write_text(f"gitdir: {(self.root / '.git' / 'worktrees' / 'slice-nine').as_posix()}\n", encoding="utf-8")
        (tree / "config" / "decisions.json").write_text((self.root / "config" / "decisions.json").read_text(encoding="utf-8"),
                                                        encoding="utf-8")
        self.assertEqual("sample-repo.jsonl", decisions.answers_file(tree, self.environ).name)
        self.assertEqual(decisions.EXIT_FAILED, self.run_main("check", root=tree)[0])

    def test_an_answer_to_a_raised_question_carries_over_to_the_card_a_later_session_writes(self):
        raised = utc("2026-12-06T05:00:00")
        decisions.raise_question(self.root, "raid-aim", "Put it right?", environ=self.environ, now=raised)
        decisions.answer(self.root, "raid-aim", "fix", environ=self.environ, now=raised + timedelta(hours=1))
        self.assertEqual("fix", self.one()["answer"]["option"])
        self.card("fix", "leave", asked="2026-12-09")
        self.assertEqual("fix", self.one()["answer"]["option"], "written in, not settled yet")
        decisions.settle(self.root, "raid-aim", self.environ, now=raised + timedelta(days=3))
        self.assertEqual("fix", self.one()["answer"]["option"])
        self.assertEqual(0, self.run_main("check")[0])
        self.card("fix", "leave", asked="2026-12-28")
        self.assertIsNone(self.one()["answer"], "a later card under the raised question's id is another question")

    def test_a_finding_raised_again_is_asked_again(self):
        raised = utc("2026-12-06T05:00:00")
        decisions.raise_question(self.root, "raid-aim", "Put it right?", environ=self.environ, now=raised)
        decisions.answer(self.root, "raid-aim", "leave", environ=self.environ, now=raised + timedelta(hours=1))
        decisions.settle(self.root, "raid-aim", self.environ, now=raised + timedelta(hours=2))
        decisions.raise_question(self.root, "raid-aim", "Put it right?", environ=self.environ, now=raised + timedelta(hours=3))
        self.assertIsNone(self.one()["answer"])
        self.assertIn("RAISED raid-aim: Put it right? [an older answer", self.run_main("list")[1])

    def test_a_design_list_waits_on_the_card_again(self):
        self.answered("as-any-building", "2026-12-18T03:00:00+00:00")
        self.card("her-first", "the-yard")
        cards, _ = design_progress.cards_and_picks(self.root, self.environ)
        self.assertEqual([None], [c["answer"] for c in cards])


if __name__ == "__main__":
    unittest.main()
