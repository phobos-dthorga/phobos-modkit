"""`claims files`: whose each changed file of a checkout is, on throwaway repositories, with the notes the owner's hook makes."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import checkout_state, claims

HOOK = Path(__file__).resolve().parent.parent / "claude-hooks" / "note-edit.js"
NODE = shutil.which("node")


def when(**ago):
    return (datetime.now(timezone.utc) - timedelta(**ago)).isoformat(timespec="seconds")


SEEN = when()                   # one time for all: of two sessions of one process, the one seen later is the one that runs


def session(name, pid=None):
    return {"program": "claude-code", "id": name, "pid": pid or os.getpid(), "seen": SEEN}


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.board = self.base / "companion" / "claims.json"
        self.board.parent.mkdir()
        self.repo = self.base / "phobos-example"
        self.git(self.base, "init", "-q", "--bare", "-b", "main", "origin.git")
        self.git(self.base, "init", "-q", "-b", "main", str(self.repo))
        for file in ("a.txt", "b.txt", "docs/c.md"):
            self.write(file, "one\n")
        self.git(self.repo, "add", ".")
        self.commit("first", at=when(days=1))
        self.git(self.repo, "remote", "add", "origin", str(self.base / "origin.git"))
        self.git(self.repo, "push", "-q", "origin", "main")

    def git(self, folder, *words, **env):
        return subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(folder), *words], check=True, capture_output=True, text=True,
                              env={**os.environ, **env}).stdout

    def commit(self, words, folder=None, at=None):
        dated = {"GIT_COMMITTER_DATE": at, "GIT_AUTHOR_DATE": at} if at else {}
        self.git(folder or self.repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=", "commit", "-q", "-m",
                 words, **dated)

    def write(self, file, text="two\n", ago=0):
        path = self.repo / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        if ago:
            stamp = datetime.now().timestamp() - ago
            os.utime(path, (stamp, stamp))

    def note(self, file, who, folder=None, **ago):
        path = checkout_state.notes_folder(self.board) / f"{who}.jsonl"
        path.parent.mkdir(exist_ok=True)
        with open(path, "a", encoding="utf-8") as out:
            out.write(json.dumps({"path": str((folder or self.repo) / file), "session": session(who), "at": when(**ago)}) + "\n")

    def hold(self, what, by, who=None):
        claims.take(self.board, what, by, session=session(who or by))

    def files(self):
        return {f["path"]: f for f in checkout_state.look(self.repo, self.board)["files"]}


class WhoseItIs(CheckoutTests):
    def test_each_kind(self):
        for file in ("a.txt", "b.txt", "docs/c.md", "new file.txt"):
            self.write(file)
        self.hold("phobos-example a.txt", "x")
        self.hold("phobos-example docs/", "y")
        self.note("docs/c.md", "z")
        self.hold("something else", "zed", "z")
        found = self.files()
        self.assertEqual((found["a.txt"]["whose"], found["a.txt"]["who"], found["a.txt"]["lastEdit"]), ("one", ["x"], None))
        self.assertEqual((found["b.txt"]["whose"], found["b.txt"]["who"]), ("nobody", []))
        self.assertEqual((found["docs/c.md"]["whose"], found["docs/c.md"]["who"]), ("two", ["y", "zed"]))
        self.assertEqual((found["new file.txt"]["whose"], found["new file.txt"]["change"]), ("nobody", "new"))
        self.assertEqual(found["a.txt"]["claims"][0]["state"], "running")

    def test_its_own_last_edit_leaves_it_one_sessions(self):
        self.write("a.txt")
        self.hold("phobos-example a.txt", "x", "s1")
        self.note("a.txt", "s1")
        self.assertEqual((self.files()["a.txt"]["whose"], self.files()["a.txt"]["lastEdit"]["by"]), ("one", "x"))

    def test_an_unclaimed_file_names_its_last_writer_and_is_nobodys(self):
        self.write("a.txt")
        self.note("a.txt", "0123456789")
        found = self.files()["a.txt"]
        self.assertEqual((found["whose"], found["who"]), ("nobody", ["a session the board does not know (01234567)"]))

    def test_two_claims_on_one_file(self):
        self.write("docs/c.md")
        claims._write_board(self.board, [{"what": "phobos-example docs/", "by": "x", "taken": when()},
                                         {"what": "phobos-example docs/c.md", "by": "y", "taken": when()}])
        self.assertEqual(self.files()["docs/c.md"]["whose"], "two")

    def test_several_paths_in_one_claim(self):
        """30 Dec 2026: "phobos-rimworld src/A and mods/A" matched no file, so all were shown as nobody's."""
        held = [{"what": "repo src/A and mods/A, docs/a.md", "by": "one"}, {"what": "other src/B and mods/B", "by": "two"}]

        def by(path):
            return [c["by"] for c in checkout_state._claims_on(held, "repo", path)]
        self.assertEqual([by(p) for p in ("src/A/x.cs", "mods/A/y.xml", "docs/a.md", "src/B/x.cs", "mods/B/y.xml", "and")],
                         [["one"], ["one"], ["one"], [], [], []])

    def test_another_repositorys_claim_is_not_this_ones(self):
        self.write("a.txt")
        self.hold("phobos-other a.txt", "x")
        self.assertEqual(self.files()["a.txt"]["whose"], "nobody")


class WhatANoteSays(CheckoutTests):
    def test_a_note_from_before_the_files_last_commit_is_left_out(self):
        self.note("a.txt", "s1", hours=2)
        self.write("a.txt", "two\n")
        self.git(self.repo, "add", "a.txt")
        self.commit("second", at=when(hours=1))
        self.write("a.txt", "three\n")
        self.assertIsNone(self.files()["a.txt"]["lastEdit"])

    def test_a_change_after_the_last_note_is_said(self):
        self.write("a.txt", ago=0)
        self.note("a.txt", "s1", minutes=10)
        self.write("b.txt", ago=600)
        self.note("b.txt", "s1", minutes=10)
        found = self.files()
        self.assertEqual((found["a.txt"]["changedLater"], found["b.txt"]["changedLater"]), (True, False))

    def test_the_latest_of_several_counts_and_old_or_broken_ones_do_not(self):
        self.write("a.txt")
        self.note("a.txt", "s1", minutes=5)
        self.note("a.txt", "s2", minutes=1)
        self.write("b.txt")
        self.note("b.txt", "s1", days=8)
        with open(checkout_state.notes_folder(self.board) / "s1.jsonl", "a", encoding="utf-8") as out:
            out.write('{"path": "cut sho\n[]\n{"path": 5, "at": "x"}\n')
        notes = checkout_state.read_notes(self.board)
        self.assertEqual([n["session"]["id"] for n in notes.values()], ["s2"])

    def test_no_notes_at_all(self):
        self.write("a.txt")
        self.assertEqual((checkout_state.read_notes(self.board), self.files()["a.txt"]["lastEdit"]), ({}, None))

    def test_a_deleted_and_a_renamed_file(self):
        (self.repo / "a.txt").unlink()
        self.git(self.repo, "mv", "b.txt", "d.txt")
        self.note("a.txt", "s1")
        found = self.files()
        self.assertEqual({p: f["change"] for p, f in found.items()}, {"a.txt": "deleted", "d.txt": "renamed"})
        self.assertFalse(found["a.txt"]["changedLater"])

    @unittest.skipUnless(NODE, "node is not on the PATH")
    def test_the_hooks_own_notes_are_read(self):
        def edit(file, who="hook-session", **more):
            done = subprocess.run([NODE, str(HOOK)], input=json.dumps({"session_id": who, "cwd": str(self.repo), "tool_input": {"file_path": file},
                                                                      **more}), capture_output=True, text=True, timeout=30,
                                  env={**os.environ, "PHOBOS_CLAIMS": str(self.board), "CLAUDE_PID": str(os.getpid()), "CLAUDE_CODE_SESSION_ID": who})
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        old = checkout_state.notes_folder(self.board) / "old.jsonl"
        old.parent.mkdir()
        old.write_text("{}\n", encoding="utf-8")
        os.utime(old, (1_700_000_000, 1_700_000_000))
        self.write("a.txt")
        self.hold("phobos-example a.txt", "x", "hook-session")
        edit(str(self.repo / "a.txt"))
        edit(str(self.base / "scratch.txt"))                    # in no checkout
        edit(str(self.repo / "a.txt"), who="../up")
        self.assertEqual([p.name for p in checkout_state.notes_folder(self.board).iterdir()], ["hook-session.jsonl"])
        kept = json.loads((checkout_state.notes_folder(self.board) / "hook-session.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(sorted(kept), ["at", "path", "session"])
        last = self.files()["a.txt"]["lastEdit"]
        self.assertEqual((last["by"], last["state"]), ("x", "running"))


class WhichIsMain(CheckoutTests):
    """What a repository's main branch is called, for people whose isn't origin/main."""

    def named(self):
        return checkout_state.main_branch(self.repo)

    def test_a_remote_by_another_name(self):
        self.git(self.repo, "remote", "rename", "origin", "github")
        self.assertEqual(self.named(), "github/main")

    def test_a_main_by_another_name(self):
        self.git(self.repo, "remote", "remove", "origin")
        self.git(self.repo, "branch", "-m", "main", "trunk")
        self.git(self.repo, "init", "-q", "--bare", "-b", "trunk", str(self.base / "other.git"))
        self.git(self.repo, "remote", "add", "origin", str(self.base / "other.git"))
        self.git(self.repo, "push", "-q", "origin", "trunk")
        self.assertEqual(self.named(), "origin/trunk")           # its one branch
        self.git(self.repo, "push", "-q", "origin", "trunk:side")
        self.assertIsNone(self.named())                          # of two, nobody can say
        self.git(self.repo, "config", "init.defaultBranch", "trunk")
        self.assertEqual(self.named(), "origin/trunk")

    def test_no_remote(self):
        self.git(self.repo, "remote", "remove", "origin")
        self.git(self.repo, "checkout", "-qb", "side")
        self.assertEqual(self.named(), "main")
        self.git(self.repo, "branch", "-D", "main")
        self.assertIsNone(self.named())                          # the branch that is merely checked out is not main

    def test_the_only_branch_pushed_is_not_main_beside_one_that_is(self):
        self.git(self.repo, "init", "-q", "--bare", "-b", "main", str(self.base / "other.git"))
        self.git(self.repo, "remote", "set-url", "origin", str(self.base / "other.git"))
        self.git(self.repo, "update-ref", "-d", "refs/remotes/origin/main")
        self.git(self.repo, "push", "-q", "origin", "main:feature")
        self.assertEqual(self.named(), "main")

    def test_of_several_remotes_the_one_main_follows_then_origin(self):
        origin = str(self.base / "origin.git")
        for name in ("fork", "upstream"):
            self.git(self.repo, "remote", "add", name, origin)
            self.git(self.repo, "fetch", "-q", name)
        self.git(self.repo, "branch", "-q", "--unset-upstream", "main") if self.tracks() else None
        self.assertEqual(self.named(), "origin/main")
        self.git(self.repo, "branch", "-q", "--set-upstream-to", "fork/main", "main")
        self.assertEqual(self.named(), "fork/main")
        self.git(self.repo, "branch", "-q", "--unset-upstream", "main")
        self.git(self.repo, "remote", "remove", "origin")
        self.assertEqual(self.named(), "upstream/main")          # and never this PC's own, which may be behind it
        for head in ("--delete", "main"):                       # from git 2.48 a fetch writes each remote's HEAD; before it, only a clone did
            for name in ("fork", "upstream"):
                self.git(self.repo, "remote", "set-head", name, head)
            self.assertEqual(self.named(), "upstream/main")
            self.assertEqual([checkout_state._git(self.repo, "rev-parse", "--symbolic-full-name", ref).strip() for ref in checkout_state.mains(self.repo)],
                             ["refs/remotes/upstream/main", "refs/remotes/fork/main", "refs/heads/main"])

    def tracks(self):
        return checkout_state._git(self.repo, "config", "branch.main.remote")

    def test_a_checkout_whose_store_lies_elsewhere(self):
        """A submodule, and a clone made with --separate-git-dir: git names the store first, which is no checkout."""
        self.git(self.repo, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(self.base / "origin.git"), "ext/lib")
        inner = self.repo / "ext" / "lib"
        self.assertEqual(checkout_state.trees(inner), [inner])
        apart = self.base / "apart"
        self.git(self.base, "clone", "-q", "--separate-git-dir", str(self.base / "store"), str(self.base / "origin.git"), str(apart))
        self.assertEqual(checkout_state.trees(apart), [apart])
        tree = self.base / "of-apart"
        self.git(apart, "worktree", "add", "-q", "--detach", str(tree))
        self.assertEqual(checkout_state.trees(apart), [apart, tree])
        self.assertEqual(checkout_state.trees(tree), [tree])     # git keeps nowhere where the first one is

    def test_a_bare_repository_is_no_checkout(self):
        self.git(self.base, "clone", "-q", "--bare", str(self.repo), "bare.git")
        tree = self.base / "first"
        self.git(self.base / "bare.git", "worktree", "add", "-q", str(tree), "main")
        self.assertEqual(checkout_state.trees(tree), [tree])


class Worktrees(CheckoutTests):
    def test_one_that_is_behind_with_unfinished_work(self):
        tree = self.base / "worktrees" / "w"
        self.git(self.repo, "worktree", "add", "-q", "--detach", str(tree), "main")
        self.write("b.txt")
        self.git(self.repo, "add", "b.txt")
        self.commit("second")
        self.git(self.repo, "push", "-q", "origin", "main")
        (tree / "a.txt").write_text("mine\n", encoding="utf-8")
        self.note("a.txt", "s1", folder=tree)
        here, other = checkout_state.look(self.repo, self.board)["worktrees"]
        self.assertEqual((here["behind"], here["ahead"], here["unfinished"]), (0, 0, 0))
        self.assertEqual((Path(other["folder"]).name, other["behind"], other["ahead"], other["unfinished"]), ("w", 1, 0, 1))
        self.assertIn("s1", other["lastEdit"]["by"])
        self.hold("phobos-example a.txt", "x", "s1")
        found = checkout_state.look(tree, self.board)
        self.assertEqual((found["repository"], found["files"][0]["who"]), ("phobos-example", ["x"]))
        out = io.StringIO()
        self.assertEqual(claims.main(["files", "--root", str(self.repo)], out, {"PHOBOS_CLAIMS": str(self.board)}), 0)
        self.assertIn("1 behind", out.getvalue())

    def test_a_submodules_files_go_by_the_repository_that_holds_it(self):
        inner = self.repo / "external" / "kit"
        self.git(self.base, "clone", "-q", str(self.base / "origin.git"), str(self.base / "kit"))
        self.git(self.repo, "-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(self.base / "kit"), "external/kit")
        (inner / "a.txt").write_text("mine\n", encoding="utf-8")
        self.hold("phobos-example external/kit/a.txt", "x")
        self.assertEqual({f["path"]: f["who"] for f in checkout_state.look(inner, self.board)["files"]}, {"a.txt": ["x"]})


class TheReport(CheckoutTests):
    def told(self, *more):
        out = io.StringIO()
        code = claims.main(["files", "--root", str(self.repo), *more], out, {"PHOBOS_CLAIMS": str(self.board)})
        return code, out.getvalue()

    def test_what_it_says(self):
        for file in ("a.txt", "b.txt", "docs/c.md"):
            self.write(file)
        self.hold("phobos-example a.txt", "x")
        self.hold("phobos-example docs/", "y")
        self.note("docs/c.md", "z")
        gone = subprocess.Popen(["git", "--version"], stdout=subprocess.DEVNULL)
        gone.wait()
        claims._write_board(self.board, [*claims.read_board(self.board), {"what": "PC heavy run", "by": "w", "taken": when(), "run": {
            "id": "1", "pid": gone.pid, "seen": when(hours=1), "began": when(hours=1), "command": "bash land.sh", "place": {}}}])
        code, said = self.told()
        self.assertEqual(code, 0)
        for words in ("two sessions'", "nobody's", "y; last edit by a session the board does not know (z)", "leaves no note", "PC heavy run", "left behind"):
            self.assertIn(words, said)
        self.assertNotIn("safe", said)

    def test_nothing_changed(self):
        self.assertIn("nothing changed", self.told()[1])

    def test_as_data(self):
        self.write("a.txt")
        data = json.loads(self.told("--json")[1])["data"]
        self.assertEqual(data["files"][0]["whose"], "nobody")

    def test_a_folder_in_no_checkout_is_refused(self):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as bare:
            self.assertEqual(claims.main(["files", "--root", bare], out, {"PHOBOS_CLAIMS": str(self.board)}), claims.EXIT_REFUSED)
        self.assertIn("no git checkout", out.getvalue())


if __name__ == "__main__":
    unittest.main()
