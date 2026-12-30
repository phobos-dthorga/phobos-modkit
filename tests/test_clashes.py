"""clashes: which places are found between two sessions' unfinished work, which join and are not told, who changes theirs, and what a
stranger with git alone is told. Throwaway repositories (landing_case.py); no agent program runs."""
import io
import json
import os
import unittest
from unittest import mock

from landing_case import ME, OTHER, SEEN, LandingTests as Case, rows
from phobos_modkit import agent_programs, checkout_state, claims, clashes, landing, work_folders

BETWEEN = "between\n" * 6


class Clashes(Case):
    def tree(self, name="tree"):
        folder = self.base / name
        self.git(self.repo, "worktree", "add", "-q", "--detach", str(folder), "main")
        return folder

    def look(self, **more):
        return clashes.look(self.repo, self.board, environ=self.environ, titles={}, **more)

    def found(self):
        """[(kind, path, each side's names, whose turn to change)]."""
        return [(c["kind"], c["path"], [" and ".join(w["name"] for w in s["who"]) or s["name"] for s in c["sides"]], c["changes"])
                for c in self.look()["clashes"]]

    def named(self, *names):
        for name in names:
            claims.take(self.board, f"phobos-example {name}.txt", name, session={"program": "claude-code", "id": f"s-{name}", "pid": os.getpid(),
                                                                                  "seen": SEEN})

    def ask(self, *words):
        out = io.StringIO()
        return clashes.main(list(words), out, self.environ), out.getvalue()


class ForAStranger(Clashes):
    """Git alone: each agent in a worktree of its own, no claims, no notes, no landing.json."""

    def test_two_worktrees_are_told_apart_by_their_folders(self):
        (self.repo / "config" / "landing.json").unlink()
        self.git(self.repo, "commit", "-qam", "none")
        self.git(self.repo, "push", "-q")
        for name, text in (("sword", "sharp\n"), ("shield", "round\n")):
            self.write("a.txt", text, self.tree(name))
        self.assertEqual([f[:3] for f in self.found()], [("clash", "a.txt", ["shield", "sword"])])
        code, said = self.ask("show", "--root", str(self.repo))
        self.assertEqual(code, 0)
        self.assertIn("1 place where two sessions' work would clash", said)
        self.assertIn("nobody known, in the worktree sword", said)

    def test_with_no_games_list_it_looks_where_a_session_stands(self):
        own = self.base / "claude" / "sessions"
        own.mkdir(parents=True)
        tree = self.tree()
        (own / f"{os.getpid()}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": "s-me", "cwd": str(tree), "name": "me"}), encoding="utf-8")
        self.environ["CLAUDE_CONFIG_DIR"] = str(self.base / "claude")
        self.edit("a.txt", "mine\n", OTHER)
        self.write("a.txt", "theirs\n", tree)
        self.assertEqual(work_folders.everywhere(self.environ), [self.repo])          # its first checkout, wherever the session stands
        self.assertEqual(work_folders.worktrees(self.environ), [(tree, self.repo)])
        said = self.ask("show")[1]
        self.assertIn("1 place where", said)
        self.assertIn("me (works in that folder), in the worktree tree", said)         # a guess, and said as one
        clash, = clashes.look(self.repo, self.board, environ=self.environ, titles={})["clashes"]
        self.assertFalse(clashes.of_session(clash, {"id": "s-me"}))                      # so it is told nothing for it

    def stands(self, *who):
        own = self.base / "claude" / "sessions"
        own.mkdir(parents=True, exist_ok=True)
        for old in own.iterdir():
            old.unlink()
        for name, folder in who:
            (own / f"{name}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": f"s-{name}", "cwd": str(folder), "name": name}), encoding="utf-8")
        self.environ["CLAUDE_CONFIG_DIR"] = str(self.base / "claude")

    def test_a_session_does_not_clash_with_itself_for_standing_somewhere(self):
        """Started in the shared checkout and at work in a worktree, as many are: who changed the shared one is not known, and not guessed."""
        tree = self.tree()
        self.write("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", tree)
        self.note("a.txt", OTHER, tree)
        self.stands((OTHER, self.repo))
        clash, = self.look()["clashes"]
        self.assertEqual([bool(side["who"]) for side in clash["sides"]].count(False), 1)

    def test_who_merely_stands_there_changes_nothing_of_what_was_said(self):
        tree = self.tree()
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", tree)
        said = []
        for who in ((), (("Bystander", tree),), (("Third", tree),)):
            self.stands(*who)
            clash, = self.look()["clashes"]
            said.append(clashes._said_before(clash, str(self.repo), f"s-{ME}"))
        self.assertEqual(len(set(said)), 1)

    def test_a_games_list_that_does_not_read_is_refused_in_words(self):
        file = self.base / "broken.json"
        file.write_text("{ cut", encoding="utf-8")
        self.environ["PHOBOS_COMPANION_GAMES"] = str(file)
        code, said = self.ask("show", "--json")
        self.assertEqual((code, json.loads(said)["data"]["ok"]), (3, False))

    def test_from_the_folder_above_a_bare_repositorys_worktrees(self):
        project = self.base / "project"
        project.mkdir()
        self.git(self.base, "clone", "-q", "--bare", str(self.repo), str(project / ".bare"))
        (project / ".git").write_text("gitdir: ./.bare\n", encoding="utf-8")
        for name in ("one", "two"):
            self.git(project, "worktree", "add", "-q", "--detach", name, "main")
            self.write("a.txt", f"by {name}\n", project / name)
        self.assertEqual([c["path"] for c in clashes.look(project, self.board, environ=self.environ, titles={})["clashes"]], ["a.txt"])

    def test_the_way_on_where_main_is_not_lands_own(self):
        """`land` lands on origin/main alone, so elsewhere git's own merge is named, and it works."""
        self.assertIn("land forward", landing.brought_forward())
        said = landing.brought_forward("main")
        self.assertNotIn("land forward", said)
        self.assertIn("git show main:FILE), then git merge --ff-only main,", said)

    def test_commits_of_its_own_count_as_unfinished(self):
        one, two = self.tree("one"), self.tree("two")
        self.write("a.txt", "committed\n", one)
        self.git(one, "commit", "-qam", "mine")
        self.write("a.txt", "not yet\n", two)
        self.assertEqual([f[1:3] for f in self.found()], [("a.txt", ["one", "two"])])

    def test_with_no_remote_the_main_of_this_pc_is_what_they_join(self):
        self.git(self.repo, "remote", "remove", "origin")
        for name, text in (("sword", "sharp\n"), ("shield", "round\n")):
            self.write("a.txt", text, self.tree(name))
        self.assertEqual([f[:3] for f in self.found()], [("clash", "a.txt", ["shield", "sword"])])
        self.git(self.repo, "branch", "-m", "main", "work")
        self.assertIn("no main branch", self.look()["refusal"])

    def test_two_sessions_in_one_folder_are_not_guessed_between(self):
        own = self.base / "claude" / "sessions"
        own.mkdir(parents=True)
        self.environ["CLAUDE_CONFIG_DIR"] = str(self.base / "claude")
        for number, name in enumerate(("one", "two"), 1):
            (own / f"{number}.json").write_text(json.dumps({"pid": os.getpid(), "sessionId": name, "cwd": str(self.repo), "name": name}), encoding="utf-8")
        self.write("a.txt", "mine\n", self.repo)
        self.write("a.txt", "theirs\n", self.tree())
        clash, = self.look()["clashes"]
        self.assertEqual([s["who"] for s in clash["sides"]], [[], []])


class WhatClashes(Clashes):
    def test_what_joins_is_not_told(self):
        self.main_gets("a.txt", "one\n" + BETWEEN + "end\n")
        self.land("forward", "--root", str(self.repo))
        self.edit("a.txt", "mine\n" + BETWEEN + "end\n")
        self.write("a.txt", "one\n" + BETWEEN + "theirs\n", self.tree())
        self.assertEqual(self.found(), [])
        self.assertEqual(self.look()["pieces"], 2)

    def test_one_number_given_to_two_things(self):
        """What a line-by-line look cannot see: both added row 3, in files that join as text."""
        self.edit("list.md", rows(1, 2, 3, r3="a sword"))
        self.write("list.md", rows(1, 2, 3, r3="a shield"), self.tree())
        clash, = self.look()["clashes"]
        self.assertIn("3 is new on both sides", clash["place"])
        self.write("list.md", rows(1, 2, 4, r4="a shield"), self.base / "tree")
        self.assertEqual(self.found(), [])

    def test_the_higher_version_stands_so_two_bumps_do_not_clash(self):
        self.edit("README.md", "# A\n\nVersion 0.2.0, built 2 December.\n\nWords.\n")
        self.write("README.md", "# A\n\nVersion 0.3.0, built 3 December.\n\nWords.\n", self.tree())
        self.assertEqual(self.found(), [])

    def test_with_main_one_row_for_a_piece(self):
        self.edit("a.txt", "mine\n")
        self.edit("b.txt", "mine\n")
        self.main_gets("a.txt", "theirs\n")
        self.main_gets("b.txt", "theirs\n")
        self.git(self.repo, "fetch", "-q")
        clash, = self.look()["clashes"]
        self.assertEqual((clash["kind"], clash["files"]), ("main", ["a.txt", "b.txt"]))
        said = self.ask("show", "--root", str(self.repo))[1]
        self.assertIn("| a.txt, and also b.txt |", said)
        self.assertIn("so that it holds both |", said)          # the way out is never cut short

    def test_with_main_each_session_hears_of_its_own_files(self):
        """Two sessions in one checkout, and main went past a file of each."""
        self.edit("a.txt", "mine\n")
        self.edit("b.txt", "theirs\n", OTHER)
        for file in ("a.txt", "b.txt"):
            self.main_gets(file, "main's\n")
        self.git(self.repo, "fetch", "-q")
        for who, file in ((ME, "a.txt"), (OTHER, "b.txt")):
            said, = clashes.told(self.repo, self.board, self.environ, {"program": "claude-code", "id": f"s-{who}"})
            self.assertTrue(said.startswith(f"{file}: "), said)
            self.assertIn("until the other session's files here join too", said)
        self.assertIn("# 1 piece would clash with main", self.ask("show", "--root", str(self.repo))[1])

    def test_a_landing_hears_of_every_file_main_went_past(self):
        for file in ("a.txt", "b.txt", "gone.txt"):
            self.edit(file, "mine\n")
            self.main_gets(file, "theirs\n")
        self.git(self.repo, "fetch", "-q")
        said, = json.loads(self.land("look", "--by", ME, "--root", str(self.repo), "--json", "--", "a.txt", "b.txt", "gone.txt")[1])["data"]["clashes"]
        self.assertTrue(said.startswith("a.txt, and also b.txt, gone.txt: "), said)

    def test_two_in_one_file_of_one_checkout(self):
        self.edit("a.txt", "mine\n")
        self.note("a.txt", OTHER)
        self.edit("list.md", rows(1, 2, 3))
        self.note("list.md", OTHER)
        self.assertEqual([(c["kind"], c["path"], clashes.next_words(c)[:19]) for c in self.look()["clashes"]],
                         [("shared", "a.txt", "Whoever lands first"), ("shared", "list.md", "Each lands its own ")])

    def test_ones_own_worktree_is_no_clash(self):
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "mine too\n", self.tree())
        self.note("a.txt", ME, self.base / "tree")
        self.assertEqual(self.found(), [])

    def test_what_nobody_touched_for_a_week_is_left_out(self):
        self.edit("a.txt", "mine\n")
        tree = self.tree()
        self.write("a.txt", "old\n", tree)
        os.utime(tree / "a.txt", (1_700_000_000, 1_700_000_000))
        told = self.look()
        self.assertEqual((told["clashes"], told["old"], told["pieces"]), ([], 1, 1))


class WhatHidOne(Clashes):
    """Each of these once kept a real clash from being told, or told one that was none (1.375.0)."""

    def two(self, clash=True):
        self.assertEqual([f[:2] for f in self.found()], [("clash", "a.txt")] if clash else [])

    def test_a_kept_landing_whose_worktree_is_gone(self):
        self.patched(mock.patch.object(landing, "_in_the_line", lambda *given: 0))
        gone = self.tree("gone")
        self.write("b.txt", "mine\n", gone)
        self.land("start", "--by", ME, "--root", str(gone), "-F", str(self.message), "--", "b.txt")
        self.git(self.repo, "worktree", "remove", "--force", str(gone))
        self.write("a.txt", "one\n1\n", self.tree("one"))
        self.write("a.txt", "one\n2\n", self.tree("two"))
        self.two()

    def test_a_file_taken_away(self):
        tree = self.tree()
        (tree / "a.txt").unlink()
        self.edit("a.txt", "mine\n")
        self.two()
        self.assertEqual(self.found()[0][3], None)              # nobody can say when it went

    def test_a_file_given_another_name(self):
        self.git(self.tree(), "mv", "a.txt", "moved.txt")
        self.edit("a.txt", "mine\n")
        self.two()

    def test_committed_files_with_unusual_names(self):
        for name, text in (("one", "sharp\n"), ("two", "round\n")):
            tree = self.tree(name)
            for file in ("@types/x.txt", "\u7adc\u7a74.txt"):
                self.write(file, text, tree)
            self.git(tree, "add", "-A")
            self.git(tree, "commit", "-qm", "names")
        self.assertEqual([f[1] for f in self.found()], ["@types/x.txt", "\u7adc\u7a74.txt"])

    def test_a_worktree_made_from_anothers_commit_holds_it_already(self):
        one = self.tree("one")
        self.write("a.txt", "step one\n", one)
        self.git(one, "commit", "-qam", "one")
        two = self.base / "two"
        self.git(one, "worktree", "add", "-q", "--detach", str(two), "HEAD")
        self.write("a.txt", "step two\n", two)
        self.git(two, "commit", "-qam", "two")
        self.two(False)
        self.write("a.txt", "step one, again\n", one)
        self.two()

    def stacked(self):
        """Two worktrees with commits of their own, the second made from the first's, and main gone on in the same file since."""
        lines = [f"line {n}\n" for n in range(1, 21)]
        self.main_gets("a.txt", "".join(lines))
        self.land("forward", "--root", str(self.repo))
        one, two = self.tree("one"), self.base / "two"
        self.write("b.txt", "step one\n", one)
        self.git(one, "commit", "-qam", "one")
        self.git(one, "worktree", "add", "-q", "--detach", str(two), "HEAD")
        return one, two, lines

    def change(self, tree, lines, **at):
        self.write("a.txt", "".join(at.get(f"l{n}", text) for n, text in enumerate(lines, 1)), tree)
        self.git(tree, "commit", "-qam", "more")

    def test_what_one_of_them_took_in_of_main_is_not_that_sessions_work(self):
        one, two, lines = self.stacked()
        self.change(one, lines, l1="ONE\n")
        self.main_gets("a.txt", "".join(["MAIN\n", *lines[1:]]))
        self.git(two, "fetch", "-q")
        self.git(two, "merge", "-q", "origin/main")
        self.write("b.txt", "step two\n", two)
        self.assertEqual([f[:2] for f in self.found()], [("main", "a.txt")])
        self.change(one, lines, l1="ONE\n", l15="FIRST\n")
        self.change(two, ["MAIN\n", *lines[1:]], l15="SECOND\n")
        clash = next(c for c in self.look()["clashes"] if c["kind"] == "clash")
        self.assertIn("line 15", clash["place"])
        self.assertNotIn("MAIN", clash["place"])

    def test_both_took_main_in(self):
        one, two, lines = self.stacked()
        self.write("b.txt", "step one, and two\n", two)
        self.git(two, "commit", "-qam", "two")
        self.main_gets("a.txt", "".join(["MAIN\n", *lines[1:]]))
        for tree in (one, two):
            self.git(tree, "fetch", "-q")
            self.git(tree, "merge", "-q", "origin/main")
        self.assertEqual(self.found(), [])

    def test_much_held_by_both_is_asked_of_git_once(self):
        one = self.tree("one")
        for number in range(40):
            self.write(f"many/{number}.txt", "same\n", one)
        self.git(one, "add", "-A")
        self.git(one, "commit", "-qm", "many")
        two = self.base / "two"
        self.git(one, "worktree", "add", "-q", "--detach", str(two), "HEAD")
        self.write("b.txt", "more\n", two)
        self.git(two, "commit", "-qam", "two")
        with mock.patch.object(landing, "tree_side", side_effect=AssertionError("a file at a time")), mock.patch.object(
                clashes, "_asked", side_effect=lambda top, wanted: {w: None for w in wanted}) as asked:
            self.assertEqual(self.found(), [])
        self.assertLessEqual(asked.call_count, 2)

    def test_what_was_not_looked_at_is_said_in_the_first_line(self):
        self.git(self.second, "remote", "remove", "origin")
        self.git(self.second, "branch", "-m", "main", "work")
        self.assertIn("1 repository not looked at", self.ask("show", "--root", str(self.repo), "--root", str(self.second))[1].splitlines()[0])
        self.assertIn("Nothing could be looked at", self.ask("show", "--root", str(self.second))[1])

    def test_others_clashes_are_not_said_to_join(self):
        self.write("a.txt", "one\n1\n", self.tree("one"))
        self.write("a.txt", "one\n2\n", self.tree("two"))
        self.assertIn("Nothing of this session's would clash", self.ask("show", "--root", str(self.repo), "--by", ME)[1])

    def test_what_to_do_about_main_can_be_done(self):
        """`land forward` refuses while the two cannot be joined, so the file is made to read as main has it first."""
        self.edit("a.txt", "mine\n")
        self.main_gets("a.txt", "theirs\n")
        self.git(self.repo, "fetch", "-q")
        clash, = self.look()["clashes"]
        self.assertEqual(self.look()["main"], "origin/main")    # by its own name, whatever the checkout calls it by
        self.assertIn("make the file there read as main has it (git show origin/main:FILE), then land forward", clashes.next_words(clash))
        self.assertEqual(self.land("forward", "--root", str(self.repo))[0], 3)
        self.write("a.txt", self.git(self.repo, "show", "origin/main:a.txt"))
        self.assertEqual(self.land("forward", "--root", str(self.repo))[0], 0)


class WhoChangesTheirs(Clashes):
    def pair(self):
        """Both changed a.txt: this session in the checkout, the other in a worktree."""
        self.named(ME, OTHER)
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        self.note("a.txt", OTHER, self.base / "tree")

    def times(self, mine, theirs):
        for folder, at in ((self.repo, mine), (self.base / "tree", theirs)):
            os.utime(folder / "a.txt", (at, at))

    def test_whoever_changed_it_last(self):
        self.pair()
        now = claims._now().timestamp()
        self.times(now - 100, now)
        self.assertEqual(self.found(), [("clash", "a.txt", [ME, OTHER], 1)])
        self.times(now, now - 100)
        self.assertEqual(self.found()[0][3], 0)
        self.times(now, now)
        self.assertEqual((self.found()[0][3], clashes.next_words(self.look()["clashes"][0])), (None, "Agree which of you changes it, by a message"))

    def test_one_that_does_not_run_is_not_asked(self):
        self.pair()
        now = claims._now().timestamp()
        self.times(now - 100, now)
        real = agent_programs.state
        with mock.patch.object(agent_programs, "state", lambda session, others=(): agent_programs.NOT_RUNNING if session["id"] == "s-other" else real(session, others)):
            self.assertEqual(self.found()[0][3], 0)

    def test_a_landing_that_took_its_files_already_stands(self):
        """The files a landing holds are kept apart from the checkout, so the other session is told before it waits in the line for nothing."""
        self.pair()
        self.patched(mock.patch.object(landing, "_in_the_line", lambda *given: 0))
        code, said = self.start("a.txt")
        self.assertEqual(code, 0)
        self.assertIn("land: WOULD CLASH. a.txt: other, in the worktree tree and me, landing ", said)
        self.assertEqual(said.count("WOULD CLASH"), 1)
        clash, = self.look()["clashes"]                         # told once: not again of the checkout the landing came from
        self.assertEqual(clash["sides"][clash["changes"]]["who"][0]["name"], OTHER)
        self.assertIn("the other's landing has its files already", clashes.next_words(clash))

    def test_a_landing_of_some_rows_speaks_for_nobody_elses(self):
        """One checkout's list.md holds a row of each session; the landing takes one, and a third session gave both numbers again."""
        self.patched(mock.patch.object(landing, "_in_the_line", lambda *given: 0))
        self.edit("list.md", rows(1, 2, 3, 4, r3="mine", r4="theirs"))
        self.note("list.md", OTHER)
        self.write("list.md", rows(1, 2, 3, 4, r3="third", r4="third"), self.tree())
        hears = lambda: [said for said in clashes.told(self.repo, self.board, self.environ, {"program": "claude-code", "id": f"s-{OTHER}"}) if "worktree tree" in said]
        self.assertEqual(len(hears()), 1)
        self.assertEqual(self.start("list.md", options=("--rows", "3"))[0], 0)
        self.assertEqual(len(hears()), 1)

    def test_a_claim_alone_is_not_said_to_have_changed_it(self):
        self.write("a.txt", "a script's\n")
        claims.take(self.board, "phobos-example a.txt", OTHER, session={"program": "claude-code", "id": "s-other", "pid": os.getpid(), "seen": SEEN})
        self.write("a.txt", "theirs\n", self.tree())
        now = claims._now().timestamp()
        self.times(now, now - 100)
        clash, = self.look()["clashes"]
        self.assertEqual(clashes.next_words(clash), f"{OTHER} changes it: it holds a claim on the file, and nobody knows who changed it last")

    def test_where_nobody_is_known_nobody_is_said_not_to_run(self):
        self.named(ME)
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        now = claims._now().timestamp()
        self.times(now - 100, now)
        clash, = self.look()["clashes"]
        self.assertEqual((clash["changes"], clash["why"]), (1, "it changed the file last"))

    def test_a_file_only_claimed_is_not_said_to_be_changed(self):
        self.edit("a.txt", "mine\n")
        claims.take(self.board, "phobos-example a.txt", OTHER, session={"program": "claude-code", "id": "s-other", "pid": os.getpid(),
                                                                          "seen": SEEN})
        clash, = self.look()["clashes"]
        self.assertEqual(clash["kind"], "shared")
        self.assertIn("other holds a claim on it, and nothing shows", clashes.place_words(clash))

    def test_a_claim_hides_no_clash_with_what_a_script_changed(self):
        self.pair()
        claims.release(self.board, "phobos-example me.txt", ME)
        claims.take(self.board, "phobos-example a.txt", OTHER, session={"program": "claude-code", "id": "s-other", "pid": os.getpid(),
                                                                          "seen": SEEN})
        for file in checkout_state.notes_folder(self.board).glob("s-me*"):
            file.unlink()
        self.assertIn(("clash", "a.txt", ["the shared checkout", OTHER]), [f[:3] for f in self.found()])

    def test_a_landing_and_the_checkout_it_came_from_are_one_work(self):
        self.patched(mock.patch.object(landing, "_in_the_line", lambda *given: 0))
        self.write("a.txt", "mine\n")                           # by a script, so no note says whose
        self.start("a.txt")
        self.write("a.txt", "mine, and more since\n")
        self.assertEqual(self.found(), [])


class Told(Clashes):
    def test_a_session_hears_only_of_its_own(self):
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        self.note("a.txt", OTHER, self.base / "tree")
        for who, count in ((ME, 1), (OTHER, 1), ("third", 0)):
            self.assertEqual(len(clashes.told(self.repo, self.board, self.environ, {"program": "claude-code", "id": f"s-{who}"})), count, who)
        self.assertIn("1 place", self.ask("show", "--root", str(self.repo), "--mine")[1])

    def test_at_a_sessions_start_and_silence_when_there_is_nothing(self):
        def start():
            out = io.StringIO()
            self.assertEqual(claims.main(["mine", "--session-start"], out, self.environ, str(self.repo)), 0)
            return out.getvalue()
        self.assertEqual(start(), "")
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        self.note("a.txt", OTHER, self.base / "tree")
        self.assertIn("## Would clash", start())

    def test_a_hook_run_from_another_folder_looks_where_the_session_works(self):
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        self.note("a.txt", OTHER, self.base / "tree")
        stood = os.getcwd()
        self.addCleanup(os.chdir, stood)
        os.chdir(self.base)
        for folder, said in ((None, False), (str(self.repo), True)):
            out = io.StringIO()
            self.assertEqual(claims.main(["mine", "--session-start"], out, {**self.environ, **({"CLAUDE_PROJECT_DIR": folder} if folder else {})}), 0)
            self.assertEqual("Would clash" in out.getvalue(), said)

    def test_land_look_says_it(self):
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        code, said = self.land("look", "--by", ME, "--root", str(self.repo), "--json", "--", "a.txt")
        self.assertEqual((code, len(json.loads(said)["data"]["clashes"])), (0, 1))

    def test_land_look_speaks_of_its_own_files_alone(self):
        """Not of the session's other work; and of a file a script changed too, which no note names."""
        self.named(ME, OTHER)
        self.edit("a.txt", "mine\n")
        self.write("b.txt", "mine\n")
        tree = self.tree()
        for file in ("a.txt", "b.txt"):
            self.write(file, "theirs\n", tree)
            self.note(file, OTHER, tree)
        for file in ("a.txt", "b.txt"):
            said, = json.loads(self.land("look", "--by", ME, "--root", str(self.repo), "--json", "--", file)[1])["data"]["clashes"]
            self.assertTrue(said.startswith(f"{file}: other, in the worktree tree and me, this landing."), said)
        self.edit("list.md", rows(1, 2, 3))
        self.assertEqual(json.loads(self.land("look", "--by", ME, "--root", str(self.repo), "--json", "--", "list.md")[1])["data"]["clashes"], [])

    def test_a_landing_hears_that_main_went_past_it(self):
        self.edit("a.txt", "mine\n")
        self.main_gets("a.txt", "theirs\n")
        self.git(self.repo, "fetch", "-q")
        said, = json.loads(self.land("look", "--by", ME, "--root", str(self.repo), "--json", "--", "a.txt")[1])["data"]["clashes"]
        self.assertIn("main changed it too: both sides changed line 1. This work: \"mine\". Main's: \"theirs\". Keep a copy of the change", said)

    def test_the_way_out_of_that_can_be_followed_to_the_end(self):
        """The same words where `land` stops, each step tried: the mended file alone would be stopped again."""
        self.edit("a.txt", "mine\n")
        self.theirs()
        self.main_gets("a.txt", "theirs\n")
        code, said = self.start("a.txt")
        self.assertEqual(code, 1)
        self.assertIn(landing.brought_forward(), said)
        self.write("a.txt", "mine and theirs\n")
        self.assertEqual(self.resume()[0], 1)
        self.write("a.txt", self.git(self.repo, "show", "origin/main:a.txt"))
        self.assertEqual(self.land("forward", "--root", str(self.repo))[0], 0)
        self.write("a.txt", "mine and theirs\n")
        self.assertEqual(self.resume()[0], 0)
        self.assertEqual(self.on_main("a.txt"), "mine and theirs\n")

    def test_and_from_a_worktree_with_commits_of_its_own(self):
        tree = self.tree()
        self.write("b.txt", "a commit of its own\n", tree)
        self.git(tree, "commit", "-qam", "own")
        self.write("a.txt", "mine\n", tree)
        self.main_gets("a.txt", "theirs\n")
        go = lambda *words, more=(): self.land(*words, "--by", ME, "--root", str(tree), *more)
        code, said = go("start", more=("-F", str(self.message), "--", "a.txt"))
        self.assertEqual(code, 1)
        self.assertIn(landing.brought_forward(ahead=True), said)
        self.assertIn("git show HEAD:FILE", clashes.next_words(next(c for c in self.look()["clashes"] if c["sides"][0]["where"] == "landing")))
        self.write("a.txt", self.git(tree, "show", "HEAD:a.txt"), tree)
        self.git(tree, "merge", "-q", "origin/main")
        self.write("a.txt", "mine and theirs\n", tree)
        self.assertEqual(go("resume")[0], 0)
        self.assertEqual(self.on_main("a.txt"), "mine and theirs\n")

    def test_a_worktree_with_commits_and_more_unfinished(self):
        """`git merge` refuses while an unfinished file stands in its way, so it is committed first."""
        tree = self.tree()
        self.write("b.txt", "a commit of its own\n", tree)
        self.git(tree, "commit", "-qam", "own")
        self.write("a.txt", "mine\n", tree)
        self.main_gets("a.txt", "theirs\n")
        self.git(self.repo, "fetch", "-q")
        clash, = self.look()["clashes"]
        self.assertIn("Commit there what is unfinished in the files main changed too, then merge origin/main into it", clashes.next_words(clash))

    def test_no_fault_of_it_stops_the_command_around_it(self):
        with mock.patch.object(checkout_state, "main_branch", side_effect=OSError("gone")):
            self.assertEqual(clashes.told(self.repo, self.board, self.environ, {"id": "s-me"}), [])
        self.assertEqual(clashes.told(self.base, self.board, self.environ, {"id": "s-me"}), [])
        self.write("config/landing.json", json.dumps({**self.config, "items": [{"path": "list.md", "start": "("}]}))
        self.edit("a.txt", "mine\n")
        self.write("a.txt", "theirs\n", self.tree())
        self.assertEqual(len(clashes.told(self.repo, self.board, self.environ, {"id": "s-me"})), 1)     # joined as text alone
        self.assertIn("does not read", self.start("a.txt")[1])


if __name__ == "__main__":
    unittest.main()
