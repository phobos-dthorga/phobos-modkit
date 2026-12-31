"""story: what is told of a night from each source and from any one of them alone, and that no word of a conversation is handed on. Everything
is written here: throwaway repositories, a made-up line and made-up session files; no agent program runs."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import agent_setup, away, claims, claims_run, landing, messages, night_story, session_records

NOW = datetime(2026, 12, 30, 20, 0, tzinfo=timezone.utc)
PRIVATE = "a private sentence nobody else should read"


def at(minutes):
    """So many minutes before NOW."""
    return (NOW - timedelta(minutes=minutes)).isoformat(timespec="seconds")


def git(folder, *words, when=None):
    dated = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
    done = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(folder), *words], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                          env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **dated})
    if done.returncode:
        raise AssertionError(done.stderr)
    return done.stdout.strip()


class StoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.board, self.projects = self.base / "claims.json", self.base / "claude" / "projects" / "my-mods"
        self.projects.mkdir(parents=True)
        self.games = self.base / "games.json"
        self.environ = support.isolated_environ(self.base, PHOBOS_CLAIMS=str(self.board), CLAUDE_CONFIG_DIR=str(self.base / "claude"),
                                                PHOBOS_CLEAN_COPIES=str(self.base / "copies"), PHOBOS_COMPANION_GAMES=str(self.games))
        main = mock.patch.object(claims_run.Main, "of", lambda environ=None: claims_run.Main({}))
        main.start()
        self.addCleanup(main.stop)

    def repository(self, name="my-mods", remote=True):
        top = self.base / name
        top.mkdir()
        git(top, "init", "-q", "-b", "main")
        for key, value in (("user.email", "me@example.org"), ("user.name", "Me"), ("core.fsmonitor", "false"), ("commit.gpgsign", "false")):
            git(top, "config", key, value)
        self.commit(top, "The beginning", 5000)
        if remote:
            git(self.base, "init", "-q", "--bare", "-b", "main", f"{name}.git")
            git(top, "remote", "add", "origin", str(self.base / f"{name}.git"))
            self.push(top)
        return top

    def commit(self, top, subject, minutes, *more, text=None):
        (top / "a.txt").write_text((text or subject) + "\n", encoding="utf-8")
        git(top, "add", "-A")
        git(top, *more, "commit", "-q", "-m", subject, when=at(minutes))
        return git(top, "rev-parse", "HEAD")

    def push(self, top):
        git(top, "push", "-q", "origin", "main")

    def listed(self, *tops):
        self.games.write_text(json.dumps({"games": [{"id": "g", "name": "G", "repositories": [str(t) for t in tops]}]}), encoding="utf-8")

    def runs(self, *runs):
        """(session, repository, from, to, passed) of each run that ended, in the line's own file."""
        told = [{"id": f"r{n}", "what": "PC heavy run", "by": by, "began": at(a), "ended": at(b), "passed": passed, "repository": where,
                 "session": {"program": "claude-code", "id": f"id-{by}"}} for n, (by, where, a, b, passed) in enumerate(runs)]
        self.board.with_name("claims-line.json").write_text(json.dumps({"format": 1, "next": 9, "line": [], "runs": told, "left": []}))

    def record(self, name, *lines, title=None, cwd=None):
        """One of Claude Code's session files: (minutes ago, kind, more) for each line."""
        told = [{"type": "ai-title", "aiTitle": title or f"{name} in full"}]
        for minutes, kind, more in lines:
            told.append({"type": kind, "timestamp": at(minutes), "sessionId": f"id-{name}", "cwd": str(cwd or self.base), **more})
        file = self.projects / f"id-{name}.jsonl"
        file.write_text("\n".join(map(json.dumps, told)) + "\n{ cut short", encoding="utf-8")
        os.utime(file, (NOW.timestamp(), NOW.timestamp()))

    def tell(self, **more):
        return night_story.tell(self.environ, NOW, idle=lambda: 0, boot=lambda: None, **more)

    @staticmethod
    def of(told, kind):
        return [e for e in told["events"] if e["kind"] == kind]


def asks(minutes, human=True):
    return minutes, "user", {"message": {"content": PRIVATE}, "origin": {"kind": "human" if human else "task-notification"}}


def answers(minutes, stop="end_turn"):
    return minutes, "assistant", {"message": {"content": [{"type": "text", "text": PRIVATE}], "stop_reason": stop}}


def opened_again(minutes):
    """The line Claude Code writes itself when a session is opened again."""
    return minutes, "assistant", {"message": {"model": "<synthetic>", "content": [{"type": "text", "text": "No response requested."}], "stop_reason": "stop_sequence"}}


def fault(minutes, **more):
    return minutes, "assistant", {"isApiErrorMessage": True, "message": {"content": [{"type": "text", "text": PRIVATE}]}, **more}


def types(minutes, tool, **given):
    return minutes, "assistant", {"message": {"content": [{"type": "tool_use", "name": tool, "input": given}], "stop_reason": "tool_use"}}


def tool(minutes, text):
    return minutes, "user", {"message": {"content": [{"type": "tool_result", "content": text}]}}


class ForAStranger(StoryTests):
    """No repository of ours, no games list, no line: one agent program and git."""

    def test_a_session_and_its_commit_are_found_without_any_list(self):
        top = self.repository()
        done = self.commit(top, "A sword that glows", 60)
        self.record("one", asks(90), tool(60, f"[main {done[:7]}] A sword that glows\n 1 file changed"), answers(55), cwd=top)
        told = self.tell()
        self.assertEqual([(e["subject"], e["where"], e["how"]) for e in self.of(told, "commit")], [("A sword that glows", "here", "record")])
        self.assertEqual([(s["name"], s["elsewhere"], s["landed"], s["asked"]) for s in told["sessions"]], [("one in full", 1, 0, 1)])
        self.push(top)
        self.assertEqual(self.tell()["counts"]["landed"], 1)

    def test_a_repository_with_nowhere_to_push(self):
        top = self.repository(remote=False)
        self.commit(top, "Kept here", 30)
        self.listed(top)
        told = self.tell()
        self.assertEqual((told["counts"]["landed"], told["events"][0]["session"], told["programs"]), (1, None, ["Claude Code"]))

    def test_a_branch_checked_out_is_not_main(self):
        top = self.repository(remote=False)
        git(top, "checkout", "-qb", "try-sync")
        self.commit(top, "Not there yet", 30)
        self.listed(top)
        self.assertEqual([e["where"] for e in self.of(self.tell(), "commit")], ["here"])

    def test_work_merged_with_a_press_on_github_is_theirs_and_told_once(self):
        top = self.repository()
        git(top, "checkout", "-qb", "swords")
        done = self.commit(top, "A sword that glows", 60)
        git(top, "push", "-q", "origin", "swords")
        self.record("one", asks(90), tool(60, f"[swords {done[:7]}] A sword that glows\n 1 file changed"), answers(55), cwd=top)
        self.commit(top, "Not merged yet", 50)
        git(top, "checkout", "-q", "main")
        # Written by their name at GitHub's own address for them, and committed by GitHub.
        self.commit(top, "A sword that glows (#12)", 40, "-c", "author.email=1+me@users.noreply.github.com", "-c", "committer.email=noreply@github.com",
                    text="A sword that glows")
        self.commit(top, "A shield (#13)", 39, "-c", "author.name=Another", "-c", "author.email=other@example.org", "-c", "committer.email=noreply@github.com")
        self.push(top)
        told = self.tell()
        self.assertEqual([(e["subject"], e["where"], e["how"]) for e in self.of(told, "commit")],
                         [("Not merged yet", "here", None), ("A sword that glows (#12)", "main", "record")])
        self.assertEqual(told["repositories"][0]["others"], 1)

    def test_the_same_words_are_not_the_same_work(self):
        """Pushed as branches or kept here under a subject main has too: only what main truly holds is left out."""
        top = self.repository()
        self.listed(top)
        for n in (1, 2):
            git(top, "checkout", "-qb", f"notes-{n}", "main")
            self.commit(top, "Update README.md", 60 - n, text=f"notes {n}")
        git(top, "checkout", "-q", "main")
        self.commit(top, "Update README.md", 40, "-c", "committer.email=noreply@github.com", text="something else")
        self.push(top)
        self.assertEqual([e["where"] for e in self.of(self.tell(), "commit")], ["here", "here", "main"])

    def test_any_remotes_main_is_arrived(self):
        """The project beside someone's own copy of it, whichever of the two is called origin."""
        top = self.repository()
        self.listed(top)
        git(self.base, "clone", "-q", "--bare", str(top), "project.git")
        git(top, "remote", "add", "upstream", str(self.base / "project.git"))
        self.commit(top, "Taken by the project", 60)
        git(top, "push", "-q", "upstream", "main")
        self.assertEqual([e["where"] for e in self.of(self.tell(), "commit")], ["main"])
        git(top, "remote", "remove", "origin")
        self.assertEqual([e["where"] for e in self.of(self.tell(), "commit")], ["main"])

    def test_the_only_branch_pushed_is_not_main_beside_one_that_is(self):
        top = self.repository(remote=False)
        self.listed(top)
        git(self.base, "init", "-q", "--bare", "-b", "main", "origin.git")
        git(top, "remote", "add", "origin", str(self.base / "origin.git"))
        git(top, "checkout", "-qb", "feature")
        self.commit(top, "Not on main", 30)
        git(top, "push", "-q", "origin", "feature")
        self.assertEqual([e["where"] for e in self.of(self.tell(), "commit")], ["branch"])

    def test_a_press_on_github_is_no_runs(self):
        top = self.repository()
        self.listed(top)
        self.commit(top, "A sword (#12)", 60, "-c", "committer.email=noreply@github.com")
        self.push(top)
        self.runs(("bee", "my-mods", 70, 60, True))
        commit, = self.of(self.tell(), "commit")
        self.assertIsNone(commit["session"])

    def test_a_session_in_a_submodule_and_one_above_its_worktrees(self):
        top, inner = self.repository(), self.repository("lib")
        git(top, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(self.base / "lib.git"), "ext/lib")
        self.assertEqual(night_story._repository(top / "ext" / "lib")[1], top)
        project = self.base / "project"
        project.mkdir()
        git(self.base, "clone", "-q", "--bare", str(inner), str(project / ".bare"))
        (project / ".git").write_text("gitdir: ./.bare\n", encoding="utf-8")
        self.assertIsNone(night_story._repository(project))     # it holds no work yet
        git(project, "worktree", "add", "-q", "--detach", "one", "main")
        self.assertEqual(night_story._repository(project)[1], project / "one")

    def test_nothing_at_all(self):
        self.projects.rmdir()
        self.projects.parent.rmdir()
        out = io.StringIO()
        with mock.patch.object(night_story.tell, "__defaults__", (*night_story.tell.__defaults__[:-2], lambda: claims._now().timestamp() - 600,
                                                                  night_story.tell.__defaults__[-1])):       # the PC was started ten minutes ago
            self.assertEqual(night_story.main(["show"], out, self.environ, lambda: 0), 0)
        self.assertIn("Nothing happened", out.getvalue())
        self.assertIn("was started", out.getvalue())
        self.assertIn("No agent program's own records", out.getvalue())

    def test_no_word_of_a_conversation_is_handed_on(self):
        self.record("one", asks(90), answers(80), fault(70, error="rate_limit"))
        self.assertNotIn("private", json.dumps(self.tell()))


class WhatEachSourceSays(StoryTests):
    def test_other_peoples_commits_are_counted_and_not_told(self):
        top = self.repository()
        self.commit(top, "Mine", 50)
        self.commit(top, "Theirs", 40, "-c", "user.email=other@example.org")
        self.listed(top)
        told = self.tell()
        self.assertEqual([e["subject"] for e in self.of(told, "commit")], ["Mine"])
        self.assertEqual(told["repositories"], [{"name": "my-mods", "root": str(top), "commits": 1, "landed": 0, "others": 1}])

    def test_a_commit_is_a_runs_only_as_that_run_ends_and_passes(self):
        top = self.repository()
        self.commit(top, "As one began", 60)
        self.commit(top, "As it ended", 41)
        self.listed(top)
        self.runs(("one", "my-mods", 60, 40, True), ("two", "elsewhere", 45, 41, True))
        told = self.tell()
        names = {s["key"]: s["name"] for s in told["sessions"]}
        self.assertEqual([(e["subject"], names.get(e["session"])) for e in self.of(told, "commit")], [("As one began", None), ("As it ended", "one")])

    def test_a_commit_is_whose_alone_wrote_its_subject_before_it(self):
        """A session that commits from a script shows no commit in its own record: the message it wrote names it."""
        top = self.repository()
        for minutes, subject in ((60, "A sword that glows in the dark"), (50, "A shield with a dent in its middle"), (40, "Both of them wrote this line"),
                                 (30, "Only spoken of after it was made"), (20, "Short")):
            self.commit(top, subject, minutes)
        self.listed(top)
        self.record("one", types(70, "Write", file_path="m.txt", content="A sword that glows in the dark\n\nMore of it"),
                    types(65, "Write", content="Both of them wrote this line\nShort"), types(10, "Bash", command="echo 'Only spoken of after it was made'"))
        self.record("two", types(55, "Bash", command='git add a.txt && git commit -m "A shield with a dent in its middle" -- a.txt'),
                    types(45, "Bash", command="Both of them wrote this line"), types(66, "Agent", prompt="A sword that glows in the dark"))
        told = self.tell()
        names = {s["key"]: s["name"] for s in told["sessions"]}
        self.assertEqual([(names.get(e["session"]), e["how"]) for e in self.of(told, "commit")],
                         [("one in full", "words"), ("two in full", "words"), (None, None), (None, None), (None, None)])
        self.assertNotIn("More of it", json.dumps(told))

    def names(self, told):
        by = {s["key"]: s["name"].split()[0] for s in told["sessions"]}
        return [(e["repository"], by.get(e["session"])) for e in self.of(told, "commit")]

    def test_a_subject_is_known_however_it_was_written(self):
        long = "A sword that glows in the dark, " * 14
        top = self.repository()
        for minutes, subject in ((60, long.strip()), (50, "A shield that is wrapped over two of the message's lines"), (40, 'The sword called "Dawn" glows in the dark')):
            self.commit(top, subject, minutes)
        (top / "a.txt").write_text("x", encoding="utf-8")
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "In the very second it was written", when=at(30))
        self.listed(top)
        self.record("one", types(61, "Write", content=long.strip() + "\n\nMore"),
                    types(51, "Bash", command="git commit -q -m \"$(cat <<'EOF'\nA shield that is wrapped over\ntwo of the message's lines\n\nMore\nEOF\n)\""),
                    types(41, "Bash", command='git commit -q -m "The sword called \\"Dawn\\" glows in the dark"'),
                    types(30 - 0.3 / 60, "Bash", command="git commit -q -m 'In the very second it was written'"))
        self.assertEqual([who for _, who in self.names(self.tell())], ["one"] * 4)

    def test_a_subject_read_or_written_for_something_else_names_nobody(self):
        one, two = self.repository("one-repo"), self.repository("two-repo")
        self.commit(one, "Bump the shared kit to 1.2.3", 60)
        self.commit(two, "Bump the shared kit to 1.2.3", 50)
        self.commit(two, "Something looked for days ago", 40)
        self.commit(two, "Something that stood there already", 30)
        self.listed(one, two)
        self.record("one", types(49 * 60, "Bash", command="git log --grep \\\nSomething looked for days ago"),
                    types(61, "Bash", command="Bump the shared kit to 1.2.3"), types(35, "Edit", old_string="Something that stood there already", new_string="x"),
                    cwd=one)
        self.assertEqual(self.names(self.tell()), [("one-repo", "one"), ("two-repo", None), ("two-repo", None), ("two-repo", None)])

    def test_a_later_quoter_is_not_named_for_the_author(self):
        """A landing can wait all night, so its message is written long before its commit. Nobody else may have written it, however long ago."""
        top = self.repository()
        self.commit(top, "Written a night before it was made", 10)
        self.commit(top, "Written two days before it was made", 5)
        self.listed(top)
        lines = [types(10 + 14 * 60, "Write", content="Written a night before it was made"), types(48 * 60, "Write", content="Written two days before it was made")]
        self.record("one", *lines)
        self.assertEqual([who for _, who in self.names(self.tell())], ["one", None])
        self.record("two", types(60, "Write", content="Written a night before it was made\nWritten two days before it was made"))
        self.assertEqual([who for _, who in self.names(self.tell())], [None, None])

    def two_repositories(self):
        """One subject committed in both, the first from a worktree that lies outside it."""
        one, two, tree = self.repository("one-repo"), self.repository("two-repo"), self.base / "elsewhere"
        git(one, "worktree", "add", "-q", "--detach", str(tree))
        self.commit(tree, "Bump the shared kit to 1.2.3", 60)
        self.commit(two, "Bump the shared kit to 1.2.3", 50)
        self.listed(one, two)
        return one, two, tree

    def test_a_session_in_a_worktree_worked_in_that_repository(self):
        one, _, tree = self.two_repositories()
        self.record("one", types(61, "Write", content="Bump the shared kit to 1.2.3"), cwd=tree)
        self.assertEqual(self.names(self.tell()), [("one-repo", "one"), ("two-repo", None)])
        self.record("two", types(62, "Write", content="Bump the shared kit to 1.2.3"), cwd=one)
        self.assertEqual(self.names(self.tell()), [("one-repo", None), ("two-repo", None)])

    def test_a_short_path_is_read_from_the_sessions_own_folder(self):
        """Not from the folder this command runs in: the same records give the same story everywhere."""
        one, two, _ = self.two_repositories()
        self.record("one", types(61, "Write", content="Bump the shared kit to 1.2.3"), (60, "file-history-delta", {"trackingPath": "src/a.txt"}), cwd=one)
        self.addCleanup(os.chdir, os.getcwd())
        for folder in (self.base, one, two):
            os.chdir(folder)
            self.assertEqual(self.names(self.tell()), [("one-repo", "one"), ("two-repo", None)], folder)
        os.chdir(self.base)

    def test_every_commit_of_a_long_stretch_is_told(self):
        with mock.patch.object(night_story.checkout_state, "_git", side_effect=lambda top, *words, **more: (
                "".join(f"\x1e{n:040x}\x1f{n:07x}\x1f{int(NOW.timestamp())}\x1fme@example.org\x1fme@example.org\x1fMe\x1f\x1fSubject {n}\x1f\n" for n in range(450))
                if "--shortstat" in words else "")):
            self.assertEqual(len(night_story._commits(self.base, 0, NOW.timestamp())[0]), 450)

    def test_an_interrupted_session_that_went_on_after_the_night_is_not_left_for_the_person(self):
        self.record("one", asks(330), fault(320, error="rate_limit"), answers(100))
        away.press(True, self.environ, NOW - timedelta(minutes=400))
        away.press(False, self.environ, NOW - timedelta(minutes=200))
        told = self.tell()
        self.assertEqual((self.of(told, "stop")[0]["again"], told["needs"], told["sessions"][0]["last"]), (at(100), [], at(320)))

    def test_a_session_only_opened_again_has_not_gone_on(self):
        self.record("one", asks(330), fault(320, error="rate_limit", message={"model": "<synthetic>", "content": []}), opened_again(300), opened_again(100))
        away.press(True, self.environ, NOW - timedelta(minutes=400))
        away.press(False, self.environ, NOW - timedelta(minutes=200))
        told = self.tell()
        self.assertEqual(([n["kind"] for n in told["needs"]], told["sessions"][0]["turns"]), (["stop"], 0))

    def waiting(self, name, since):
        """A session that runs now and waits for an answer, as its own program says."""
        own = self.base / "claude" / "sessions"
        own.mkdir(exist_ok=True)
        (own / f"{os.getpid()}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": f"id-{name}", "cwd": str(self.base), "name": name, "status": "waiting",
                                                               "statusUpdatedAt": (NOW - timedelta(minutes=since)).timestamp() * 1000}), encoding="utf-8")

    def test_one_that_asked_before_the_time_told_of_still_waits(self):
        self.record("early", asks(700), answers(690))
        self.waiting("early", 690)
        away.press(True, self.environ, NOW - timedelta(minutes=540))
        away.press(False, self.environ, NOW - timedelta(minutes=60))
        told = self.tell()
        self.assertEqual((told["sessions"], told["waitingKnown"]), ([], True))
        self.assertEqual(told["needs"], [{"kind": "waits", "session": None, "name": "early", "at": at(690)}])
        out = io.StringIO()
        with mock.patch.object(claims, "_now", lambda now=None: now or NOW):
            night_story.main(["show"], out, self.environ, lambda: 0)
        self.assertIn("early: waits for your answer", out.getvalue())

    def test_where_no_program_says_which_waits_it_is_said(self):
        self.assertFalse(self.tell()["waitingKnown"])

    def test_what_does_not_read_is_passed_over(self):
        self.record("one", asks(90), fault(80, error={"type": "new"}), (70, "assistant", {"cwd": 7, "message": {"content": "x"}}), answers(60))
        self.runs(("one", "a", 60, 58, True))
        file = self.board.with_name("claims-line.json")
        line = json.loads(file.read_text(encoding="utf-8"))
        file.write_text(json.dumps({**line, "runs": [*line["runs"], {"id": "r9", "began": at(50), "ended": at(49), "passed": True}]}), encoding="utf-8")
        (landing.landings_folder(self.environ) / "cc").mkdir(parents=True)
        (landing.landings_folder(self.environ) / "cc" / "landing.json").write_text("{}", encoding="utf-8")
        told = self.tell()
        self.assertEqual((told["counts"]["passed"], len(told["sessions"]), told["sessions"][0]["id"]), (1, 1, "id-one"))

    def test_a_long_stretch_gives_the_day_with_each_time(self):
        self.record("one", asks(3000), answers(90))
        out = io.StringIO()
        with mock.patch.object(claims, "_now", lambda now=None: now or NOW):
            night_story.main(["show", "--hours", "120"], out, self.environ, lambda: 0)
        self.assertRegex(out.getvalue(), r"\| one in full \| \w{3} \d+ Dec, ")

    def test_a_time_before_the_stretch_has_its_day_too(self):
        self.runs(("one", "a", 24 * 60 + 200, 24 * 60 - 30, True))
        out = io.StringIO()
        with mock.patch.object(claims, "_now", lambda now=None: now or NOW):
            night_story.main(["show", "--hours", "24"], out, self.environ, lambda: 0)
        self.assertRegex(out.getvalue(), r"\| one \| \w{3} \d+ Dec, [^|]+ \| \d+:\d+ [ap]m \|")

    def test_a_landing_says_whose(self):
        top = self.repository()
        done = self.commit(top, "Landed", 41)
        self.listed(top)
        self.runs(("one", "my-mods", 60, 40, True))
        landing.Landing(landing.landings_folder(self.environ) / "aa", {
            "id": "aa", "root": str(top), "repository": "my-mods", "by": "two", "session": {"program": "codex", "id": "id-two"}, "stage": "done",
            "message": "Landed", "commit": done}).save()
        told = self.tell()
        self.assertEqual([(s["name"], s["program"], s["elsewhere"]) for s in told["sessions"] if s["elsewhere"]], [("two", "Codex", 1)])

    def test_a_failure_is_put_right_only_by_the_same_session_there(self):
        self.runs(("one", "a", 60, 58, False), ("two", "a", 58, 55, True), ("one", "b", 55, 50, True))
        told = self.tell()
        self.assertEqual((told["counts"]["failed"], told["counts"]["mended"]), (1, 0))
        self.assertEqual([n["kind"] for n in told["needs"]], ["failed"])
        self.runs(("one", "a", 60, 58, False), ("one", "a", 55, 50, True))
        told = self.tell()
        self.assertEqual((told["counts"]["mended"], told["needs"], self.of(told, "run")[0]["mended"]), (1, [], at(50)))

    def test_a_landing_that_stopped_is_left_for_the_person_once(self):
        self.runs(("one", "a", 60, 58, False))
        landing.Landing(landing.landings_folder(self.environ) / "bb", {
            "id": "bb", "root": "x", "repository": "a", "by": "one", "session": {"program": "claude-code", "id": "id-one"}, "stage": "taken",
            "message": "A thing\n\nmore", "stopped": {"at": at(58), "why": "the gate failed\nand all it said"}}).save()
        told = self.tell()
        self.assertEqual([(n["kind"], n["why"]) for n in told["needs"]], [("stopped", "the gate failed")])

    def test_what_stops_an_answer(self):
        self.record("one", asks(90), fault(80, apiError="connection_failed", error="server_error"), fault(79, apiError="connection_failed"),
                    answers(60), fault(50, error="rate_limit"),
                    (70, "system", {"subtype": "model_refusal_fallback", "fallbackModel": "a-model"}))
        told = self.tell()
        self.assertEqual([(e["why"], e["times"], e["again"]) for e in self.of(told, "stop")],
                         [("offline", 2, at(60)), ("model", 1, at(70)), ("limit", 1, None)])
        self.assertEqual([n["why"] for n in told["needs"]], ["limit"])

    def test_stretches_of_work_and_what_was_edited(self):
        self.record("one", asks(700), answers(100), answers(90), answers(40, "tool_use"), (45, "file-history-delta", {"trackingPath": "a.txt"}),
                    (44, "file-history-delta", {"trackingPath": "a.txt"}))
        one, = self.tell(hours=4)["sessions"]
        self.assertEqual(one["spans"], [[at(100), at(90)], [at(40), at(40)]])
        self.assertEqual((one["edits"], one["began"], one["midway"], one["turns"]), (1, False, True, 2))

    def test_the_pc_started_in_it(self):
        told = night_story.tell(self.environ, NOW, idle=lambda: 0, boot=lambda: (NOW - timedelta(hours=3)).timestamp())
        self.assertEqual([e["at"] for e in told["events"]], [at(180)])
        self.assertIsInstance(night_story.pc_began(), (int, float))


class MessagesLeft(StoryTests):
    """1.382.0, phobos-rimworld's slice cc-s6."""

    def left(self, minutes, to, by=None):
        sender = {"kind": "session", "program": "claude-code", "id": f"id-{by}", "name": by} if by else {"kind": "person"}
        with mock.patch.object(agent_setup, "set_up", lambda *a: True), mock.patch.dict(messages.agent_programs.programs()[0], hookSession="session_id"):
            return messages._keep(self.environ, sender, {"program": "claude-code", "id": f"id-{to}", "name": to}, PRIVATE, NOW - timedelta(minutes=minutes))["id"]

    def test_who_left_whom_one_and_whether_it_was_read_and_never_a_word_of_it(self):
        self.record("one", asks(90), answers(50))
        self.left(80, "two", by="one")
        self.left(70, "one")
        messages.read(None, {**self.environ, "CLAUDE_CODE_SESSION_ID": "id-one"}, NOW - timedelta(minutes=60))
        messages.take_back(self.left(65, "two"), self.environ)
        self.left(9000, "two", by="one")
        told = self.tell()
        first, second = self.of(told, "message")
        names = {s["key"]: s["name"] for s in told["sessions"]}
        self.assertEqual((names[first["session"]], first["toName"], first["read"]), ("one in full", "two", None))
        self.assertEqual((second["from"], names[second["session"]], second["read"]), (None, "one in full", at(60)))
        self.assertEqual((told["counts"]["messages"], [(n["kind"], n["count"]) for n in told["needs"] if n["kind"] == "unread"]), (2, [("unread", 1)]))
        self.assertNotIn(PRIVATE, str(told))

    def test_the_report_tells_of_them(self):
        self.record("one", asks(90), answers(50))
        self.left(80, "two", by="one")
        out = io.StringIO()
        with mock.patch.object(claims, "_now", lambda now=None: NOW):
            night_story.main(["show", "--hours", "12"], out, self.environ, lambda: 0)
        for wanted in ("1 message left for sessions was never read", "Left a message", "for two; not shown yet"):
            self.assertIn(wanted, out.getvalue())


class WhichNight(StoryTests):
    def look(self, minutes, idle):
        """What a look so many minutes before NOW found, the last key then being `idle` minutes old."""
        return away.look(self.environ, NOW - timedelta(minutes=minutes), lambda: idle * 60)

    def test_the_last_time_away_is_told(self):
        for minutes in range(600, 119, -5):
            self.look(minutes, 640 - minutes)
        self.look(110, 5)
        told = self.tell()["window"]
        self.assertEqual((told["from"], told["to"], told["why"], told["going"], told["after"]), (at(640), at(115), "away", False, None))

    def test_nobody_looked_for_long_before_the_first_key(self):
        self.look(600, 40)
        self.look(110, 5)
        told = self.tell()["window"]
        self.assertEqual((told["to"], told["after"]), (at(115), at(600)))

    def test_back_only_briefly_is_one_night(self):
        self.look(600, 40)
        self.look(400, 240)
        self.look(385, 0)
        self.look(300, 80)
        self.look(110, 5)
        self.assertEqual([(n["from"], n["to"]) for n in night_story.nights(self.environ, NOW)], [(at(640), at(115))])

    def test_the_list_says_an_end_as_the_story_does(self):
        self.look(600, 40)
        self.look(300, 340)
        out = io.StringIO()
        with mock.patch.object(claims, "_now", lambda now=None: now or NOW):
            night_story.main(["nights"], out, self.environ, lambda: 0)
        self.assertNotIn("still going", out.getvalue())

    def test_a_press_begins_and_ends_one(self):
        away.press(True, self.environ, NOW - timedelta(minutes=300))
        self.look(299, 0)
        going = night_story.window(self.environ, NOW)
        self.assertEqual((going["from"], going["going"], going["by"]), (at(300), True, "press"))
        away.press(False, self.environ, NOW - timedelta(minutes=60))
        ended = night_story.window(self.environ, NOW)
        self.assertEqual((ended["to"], ended["going"]), (at(60), False))

    def test_a_short_quiet_is_no_night_and_an_old_one_only_when_asked_for(self):
        self.look(3 * 1440, 300)
        self.look(3 * 1440 - 60, 0)
        self.look(60, 40)
        self.look(30, 0)
        old = night_story.nights(self.environ, NOW)
        self.assertEqual(night_story.window(self.environ, NOW)["why"], "hours")
        self.assertEqual(night_story.window(self.environ, NOW, night=old[0]["from"])["to"], old[0]["to"])
        with self.assertRaises(night_story.NoSuchNight):
            night_story.window(self.environ, NOW, night="2020-01-01T00:00:00+00:00")


class ItsLastWords(StoryTests):
    def said(self, minutes, text, stop="end_turn", **more):
        return minutes, "assistant", {"message": {"content": [{"type": "text", "text": text}], "stop_reason": stop, **more}}

    def ask(self, *words):
        out = io.StringIO()
        code = night_story.main(["last-words", "--session", "id-one", "--json", *words], out, self.environ, lambda: 0)
        return code, json.loads(out.getvalue())["data"]

    def words(self, *words):
        return [one["text"] for one in self.ask(*words)[1]["messages"]]

    def test_the_last_message_and_those_before_a_short_one(self):
        whole = "The sword glows now. " * 20
        self.record("one", self.said(300, "Long ago"), self.said(90, whole.strip(), id="m1"), self.said(80, "Looking.", "tool_use"), self.said(70, "Nothing more to do."),
                    opened_again(60), fault(50))
        self.assertEqual(self.words(), [whole.strip(), "Nothing more to do."])
        self.assertTrue(self.ask()[1]["finished"])
        self.assertEqual(self.words("--until", at(85)), [whole.strip()])
        self.assertEqual(self.words("--until", at(400)), [])

    def test_an_answer_of_several_parts_is_one_and_one_going_on_is_said(self):
        self.record("one", self.said(90, "First part.", id="m1"), self.said(90, "Second part.", id="m1"), self.said(40, "On my way", "tool_use"))
        self.assertEqual(self.words(), ["First part.\n\nSecond part."])
        self.assertFalse(self.ask()[1]["finished"])
        self.record("one", self.said(40, "On my way", "tool_use"))
        self.assertEqual((self.words(), self.ask()[1]["finished"]), (["On my way"], False))

    def test_work_that_went_on_without_a_word_is_said_too(self):
        silent = 40, "assistant", {"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {}}], "stop_reason": "tool_use"}}
        self.record("one", self.said(90, "All done."), silent)
        self.assertEqual((self.words(), self.ask()[1]["finished"]), (["All done."], False))
        self.assertTrue(self.ask("--until", at(60))[1]["finished"])

    def test_what_is_refused(self):
        self.assertEqual(self.ask()[0], 3)
        for wrong in ("../id-one", "*"):
            self.assertEqual(night_story.main(["last-words", "--session", wrong], io.StringIO(), self.environ, lambda: 0), 3)
        self.record("one", self.said(90, "x"))
        self.assertEqual(self.ask("--until", "yesterday")[0], 3)

    def test_no_ai_program_is_offered_it(self):
        from phobos_modkit import mcp
        offered = [(e["command"], e["report"]) for e in mcp.catalogue(online=True)]
        self.assertIn(("story", "show"), offered)
        self.assertNotIn(("story", "last-words"), offered)


class RunsAreKept(StoryTests):
    def run_ends(self, number, minutes):
        with claims_run.change(self.board) as books:
            books.line["runs"].append({"id": f"r{number}", "what": "x", "by": "one", "began": at(minutes + 1), "ended": at(minutes), "passed": True})

    def test_past_what_the_line_keeps(self):
        with mock.patch.object(claims, "_now", lambda now=None: now or NOW):
            for number in range(claims_run.RUNS_KEPT + 7):
                self.run_ends(number, 500 - number)
            self.assertEqual(len(claims_run.read_line(self.board)["runs"]), claims_run.RUNS_KEPT)
            self.assertEqual(len(claims_run.kept_runs(self.board)), claims_run.RUNS_KEPT + 7)
            self.assertEqual(len(claims_run.kept_runs(self.board, NOW - timedelta(minutes=460))), 16)
            with open(claims_run.runs_file(self.board), "a", encoding="utf-8") as file:
                file.write('{"id": "cut sho')
            self.assertEqual(len(claims_run.kept_runs(self.board)), claims_run.RUNS_KEPT + 7)

    def test_old_ones_go(self):
        old = {"id": "old", "began": at(20 * 1440), "ended": at(20 * 1440), "passed": True}
        claims_run.runs_file(self.board).write_text(json.dumps(old) + "\n", encoding="utf-8")
        with mock.patch.object(claims, "_now", lambda now=None: now or NOW), mock.patch.object(claims_run, "_since", lambda when, now=None: 20 * 86400):
            self.run_ends(1, 5)
        self.assertEqual([json.loads(x)["id"] for x in claims_run.runs_file(self.board).read_text(encoding="utf-8").splitlines()], ["r1"])


class Records(StoryTests):
    def test_a_quiet_no_longer_than_a_check_is_one_stretch(self):
        self.record("one", answers(60), answers(46), answers(20))
        found, programs, left = session_records.read(NOW - timedelta(hours=2), NOW, self.environ)
        self.assertEqual((found[0]["spans"], programs, left), ([[at(60), at(46)], [at(20), at(20)]], ["claude-code"], 0))


if __name__ == "__main__":
    unittest.main()
