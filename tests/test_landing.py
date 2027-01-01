"""land: where a landing goes from, what it refuses, what it makes again, and the whole command in its turn (landing_case.py)."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

import support
from landing_case import LONG, ME, OTHER, LandingTests as Case, changelog, rows
from phobos_modkit import claims, landing


class WhereItLandsFrom(Case):
    def test_from_the_checkout_when_nobody_else_has_work_there(self):
        self.edit("a.txt", "two\n")
        self.edit("gone.txt", None)
        self.edit("new file.txt", "new\n")
        code, said = self.start("a.txt", "gone.txt", "new file.txt")
        self.assertEqual((code, self.landings()[0].data["where"]), (0, "checkout"), said)
        self.assertEqual((self.on_main("a.txt"), self.on_main("new file.txt"), self.commits()), ("two\n", "new\n", ["My work", "first"]))
        self.assertEqual(self.git(self.repo, "log", "-1", "--format=%B").strip(), "My work\n\nIts second paragraph.")
        self.assertEqual((self.unfinished(), list((self.base / "copies").glob("land-*"))), ([], []))

    def test_from_a_clean_copy_when_another_has_and_theirs_stays_as_it_is(self):
        self.edit("a.txt", "two\n")
        self.edit(LONG, "mine\n")
        self.edit("gone.txt", None)
        self.edit("b.txt", "theirs, half done\n", OTHER)
        self.write("nobody.txt", "whose?\n")
        code, said = self.start("a.txt", "docs", "gone.txt")
        self.assertEqual((code, self.landings()[0].data["where"]), (0, "copy"), said)
        self.assertIn("2 unfinished files here are not this session's", said)
        self.assertEqual((self.on_main("a.txt"), self.on_main("b.txt"), self.on_main(LONG)), ("two\n", "one\n", "mine\n"))
        # The checkout is at main, with only what is not this session's left unfinished.
        self.assertEqual(self.unfinished(), [" M b.txt", "?? nobody.txt"])
        self.assertEqual((self.read("b.txt"), self.git(self.repo, "log", "-1", "--format=%s").strip()), ("theirs, half done\n", "My work"))

    def test_a_second_landing_uses_the_same_copy(self):
        self.theirs()
        for text in ("two\n", "three\n"):
            self.edit("a.txt", text)
            code, said = self.start("a.txt")
        self.assertEqual(code, 0, said)
        self.assertEqual(self.on_main("a.txt"), "three\n")
        self.assertEqual(len(list((self.base / "copies").glob("land-*/phobos-example"))), 1)

    def test_going_on_with_the_file_meanwhile_lands_what_was_taken(self):
        self.edit("a.txt", "taken\nend\n")
        self.theirs()
        self.at_gate = [lambda: self.edit("a.txt", "taken\nend\nand more since\n")]
        code, said = self.start("a.txt")
        self.assertEqual(code, 0, said)
        self.assertEqual((self.on_main("a.txt"), self.read("a.txt")), ("taken\nend\n", "taken\nend\nand more since\n"))
        self.assertEqual(self.unfinished(), [" M a.txt", " M b.txt"])

    def test_more_names_than_windows_takes_on_one_command_line(self):
        names = ["a.txt", *(f"many/{'a long name ' * 8}{n}.txt" for n in range(400))]    # over 32,767 letters together
        self.assertEqual(landing.known(self.repo, names), {"a.txt"})

    def test_a_worktree_of_its_own_brings_the_shared_checkout_along(self):
        tree = self.base / "tree"
        self.git(self.repo, "worktree", "add", "-q", "--detach", str(tree), "main")
        self.write("a.txt", "from the tree\n", tree)
        self.theirs()
        code, said = self.land("start", "--by", ME, "--root", str(tree), "-F", str(self.message), "--", "a.txt")
        self.assertEqual((code, self.on_main("a.txt"), self.read("a.txt"), self.read("b.txt")), (0, "from the tree\n", "from the tree\n", "theirs\n"),
                         said)


class WhatIsRefused(Case):
    def test_a_file_two_sessions_changed_is_never_split_by_guess(self):
        self.edit("a.txt", "mine\n")
        self.note("a.txt", OTHER)
        code, said = self.start("a.txt")
        self.assertEqual(code, 3)
        self.assertIn("never split by guess. a.txt:", said)
        self.assertEqual((self.commits(), self.landings()), (["first"], []))
        self.assertEqual(self.start(options=("--whole", "a.txt"))[0], 0)
        self.assertEqual(self.on_main("a.txt"), "mine\n")

    def test_a_copy_of_ones_own_leaves_the_others_lines_here(self):
        between = "between\n" * 5
        self.main_gets("a.txt", "one\n" + between)
        self.land("forward", "--root", str(self.repo))
        self.edit("a.txt", "mine\n" + between + "theirs\n")
        self.note("a.txt", OTHER)
        own = self.base / "own.txt"
        own.write_bytes(("mine\n" + between).encode())
        code, said = self.start(options=("--own", f"a.txt={own}"))
        self.assertEqual((code, self.on_main("a.txt")), (0, "mine\n" + between), said)
        self.assertEqual((self.read("a.txt"), self.unfinished()), ("mine\n" + between + "theirs\n", [" M a.txt"]))

    def test_only_ones_own_rows_of_a_list(self):
        self.edit("list.md", rows(1, 2, 3, 4, 5, r1="theirs"))
        self.note("list.md", OTHER)
        self.assertEqual(self.start("list.md")[0], 3)
        code, said = self.start("list.md", options=("--rows", "3,5"))
        self.assertEqual((code, self.on_main("list.md")), (0, rows(1, 2, 3, 5)), said)
        self.assertEqual(self.read("list.md"), rows(1, 2, 3, 4, 5, r1="theirs"))

    def test_rows_leave_a_changelog_whole(self):
        # The fault of 1 Jan 2027: a changelog is a numbered list too, and no version is among the rows, so its entry was put back and dropped.
        both = ("list.md", "CHANGELOG.md")
        self.edit("list.md", rows(1, 2, 3, 4))
        self.note("list.md", OTHER)
        self.edit("CHANGELOG.md", changelog("2.0.0", "1.0.0", v1="Said better"))
        said = self.land("look", "--by", ME, "--root", str(self.repo), "--rows", "3", "--", *both)[1]
        self.assertIn("2 files would land", said)
        code, said = self.start(*both, options=("--rows", "3"))
        self.assertEqual((code, self.on_main("list.md"), self.on_main("CHANGELOG.md")),
                         (0, rows(1, 2, 3), changelog("2.0.0", "1.0.0", v1="Said better")), said)

    def test_rows_never_take_another_sessions_changelog_entry(self):
        self.edit("list.md", rows(1, 2, 3))
        self.edit("CHANGELOG.md", changelog("3.0.0", "2.0.0", "1.0.0"))
        self.note("CHANGELOG.md", OTHER)
        code, said = self.start("list.md", "CHANGELOG.md", options=("--rows", "3"))
        self.assertEqual(code, 3, said)
        self.assertIn("never split by guess. CHANGELOG.md:", said)

    def test_a_named_file_of_which_nothing_would_land_is_refused(self):
        self.edit("a.txt", "mine\n")
        self.edit("list.md", rows(1, 2, 3))
        for report in (("start", "-F", str(self.message)), ("look",)):
            code, said = self.land(*report, "--by", ME, "--root", str(self.repo), "--rows", "7", "--", "a.txt", "./list.md")
            self.assertEqual(code, 3, said)
            self.assertIn("nothing would land of list.md (no row that --rows names is changed in it)", said)
        own = self.base / "own.txt"
        own.write_bytes(b"one\n")
        code, said = self.start("list.md", options=("--own", f"a.txt={own}"))
        self.assertEqual(code, 3, said)
        self.assertIn("nothing would land of a.txt (the copy --own gives for it is the same as the last commit)", said)
        self.assertEqual((self.commits(), self.landings()), (["first"], []))

    def test_one_in_a_named_folder_is_said_and_holds_nothing_up(self):
        self.config["items"].append({"path": "docs/*.md", "start": r"\| (\d+) \|"})
        self.edit("config/landing.json", json.dumps(self.config))
        self.edit("docs/rows.md", rows())
        self.assertEqual(self.start("config", "docs")[0], 0)
        self.edit("docs/rows.md", rows(1))
        self.edit("docs/new.txt", "mine\n")
        code, said = self.land("look", "--by", ME, "--root", str(self.repo), "--rows", "7", "--", "docs")
        self.assertEqual(code, 0, said)
        self.assertIn("docs/rows.md: no row that --rows names is changed in it", said)
        code, said = self.start("docs", options=("--rows", "7"))
        self.assertEqual((code, self.on_main("docs/new.txt"), self.on_main("docs/rows.md")), (0, "mine\n", rows()), said)
        self.assertIn("LEFT OUT. Nothing lands of docs/rows.md", said)
        self.assertNotIn("NOT NAMED", said)

    def test_nothing_changed_and_no_configuration(self):
        self.assertIn("nothing is changed at b.txt", self.start("b.txt")[1])
        (self.repo / "config" / "landing.json").unlink()
        self.assertIn("has no config/landing.json", self.start("b.txt")[1])

    def test_look_says_and_changes_nothing(self):
        self.edit("a.txt", "mine\n")
        self.theirs()
        code, said = self.land("look", "--by", ME, "--root", str(self.repo), "--", "a.txt")
        self.assertEqual((code, self.commits()), (0, ["first"]))
        self.assertIn("1 file would land, from a clean copy", said)
        self.assertEqual(self.land("list")[1].splitlines()[0], "# Landings: none")


class WhatIsMadeAgain(Case):
    def test_prepare_setup_and_lent_settings(self):
        self.config.update(prepare=[{"run": ["{python}", "tables.py"]}], setup=[{"run": ["{python}", "setup.py"], "when": ["b.txt"]}],
                           lend=[".local/own.json"], touch=["a.*"])
        self.edit("config/landing.json", json.dumps(self.config))
        self.edit("tables.py", "import pathlib\nn = len(list(pathlib.Path('.').glob('*.txt')))\npathlib.Path('table.md').write_text(f'{n} files\\n')\n")
        self.edit("setup.py", "open('.ignored', 'a').write('x')\n")
        self.edit(".gitignore", ".ignored\n.local/\n")
        self.edit("table.md", "3 files\n")
        self.write(".local/own.json", "{}")
        self.edit("list.md", rows(1), OTHER)
        code, said = self.start("config", "tables.py", "setup.py", ".gitignore", "table.md")
        self.assertEqual(code, 0, said)
        self.main_gets("c.txt", "x\n")
        self.edit("a.txt", "two\n")
        code, said = self.start("a.txt")
        self.assertEqual(code, 0, said)
        self.assertEqual(self.on_main("table.md"), "4 files\n")
        copy = next((self.base / "copies").glob("land-*/phobos-example"))
        self.assertEqual((self.read(".ignored", copy), self.read(".local/own.json", copy)), ("x", "{}"))    # set up once: b.txt is as it was

    def test_a_submodules_pin(self):
        self.git(self.repo, "submodule", "--quiet", "add", str(self.base / "origin.git"), "external/kit")
        self.git(self.repo, "commit", "-q", "-m", "kit")
        self.git(self.repo, "push", "-q", "origin", "main")
        new = self.git(self.repo, "rev-parse", "HEAD").strip()
        self.git(self.repo / "external" / "kit", "fetch", "-q")
        self.git(self.repo / "external" / "kit", "checkout", "-q", new)
        self.theirs()
        code, said = self.start("external/kit")
        self.assertEqual((code, self.unfinished()), (0, [" M b.txt"]), said)
        self.assertIn(new, self.git(self.repo, "ls-tree", "HEAD", "external/kit"))


class BeforeTheLine(Case):
    """The quick checks (1.384.0)."""

    def setUp(self):
        super().setUp()
        self.config["quick"] = {"run": ["{python}", "quick.py"]}
        self.write("config/landing.json", json.dumps(self.config))
        self.write("quick.py", "import pathlib, sys\nsys.exit('a.txt says wrong' if 'WRONG' in pathlib.Path('a.txt').read_text() else 0)\n")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-q", "-m", "quick")
        self.git(self.repo, "push", "-q", "origin", "main")
        self.lined = []
        inner = landing._in_the_line
        self.patched(mock.patch.object(landing, "_in_the_line", lambda *given: self.lined.append(1) or inner(*given)))

    def test_a_fault_stops_it_before_the_wait_and_mending_goes_on(self):
        self.edit("a.txt", "WRONG\n")
        code, said = self.start("a.txt")
        self.assertEqual((code, self.lined), (1, []), said)
        self.assertIn("Before the wait for the PC", said)
        self.assertIn("a.txt says wrong", said)
        self.assertIn("Before the wait", self.landings()[0].data["stopped"]["why"])
        self.edit("a.txt", "right\n")
        code, said = self.resume()
        self.assertEqual((code, self.lined, self.on_main("a.txt")), (0, [1], "right\n"), said)

    def test_a_clash_with_main_is_found_before_the_wait_too(self):
        self.edit("a.txt", "mine\n")
        self.main_gets("a.txt", "another's\n")
        code, said = self.start("a.txt")
        self.assertEqual((code, self.lined), (1, []), said)

    def test_a_fault_that_may_be_what_it_waits_for_is_only_said(self):
        self.edit("a.txt", "WRONG\n")
        code, said = self.start("a.txt", options=("--after", OTHER))
        self.assertEqual((code, self.lined), (0, [1]), said)
        self.assertIn("It may be what this landing waits for", said)

    def test_checks_that_cannot_be_made_ready_hold_nothing_up(self):
        self.edit("a.txt", "two\n")
        with mock.patch.object(landing, "lend", side_effect=OSError("no room")):
            code, said = self.start("a.txt")
        self.assertEqual((code, self.on_main("a.txt")), (0, "two\n"), said)
        self.assertIn("could not be made ready", said)


class WhatIsSaid(Case):
    def test_a_newer_version_of_a_pinned_submodule_in_the_line(self):
        self.git(self.repo, "tag", "v1.0.0")
        self.git(self.repo, "submodule", "--quiet", "add", str(self.base / "origin.git"), "external/kit")
        kit = self.repo / "external" / "kit"
        self.git(kit, "tag", "v1.0.0")
        pin = self.git(kit, "rev-parse", "HEAD").strip()
        known = claims.Known((("kit", ("kit",)),), (("kit", "kit", frozenset(["kit"])),))
        claims_line_file = self.board.with_name("claims-line.json")
        books = {"format": 1, "next": 2, "runs": [], "line": [{"id": "e1", "what": "PC heavy run", "by": OTHER, "joined": 1, "lands": ["kit 1.1.0"]}]}
        claims_line_file.write_text(json.dumps(books), encoding="utf-8")
        with mock.patch.object(claims, "known_names", return_value=known):
            said = landing.newer_pins(self.repo, {"external/kit": (("commit", pin), None)}, self.environ)
            self.assertEqual(said, [f'{OTHER} brings kit 1.1.0, and this pins 1.0.0. To take it along, wait for it: --after "kit 1.1.0"'])
            books["line"][0]["lands"] = ["kit 1.0.0"]
            claims_line_file.write_text(json.dumps(books), encoding="utf-8")
            self.assertEqual(landing.newer_pins(self.repo, {"external/kit": (("commit", pin), None)}, self.environ), [])

    def test_the_time_of_touch_files_is_renewed_in_the_checkout_too(self):
        self.config["touch"] = ["gone.*"]
        self.edit("config/landing.json", json.dumps(self.config))
        old = 1_000_000_000
        os.utime(self.repo / "gone.txt", (old, old))
        code, said = self.start("config")
        self.assertEqual((code, self.landings()[0].data["where"]), (0, "checkout"), said)
        self.assertGreater((self.repo / "gone.txt").stat().st_mtime, old + 1)


class ThroughTheLine(unittest.TestCase):
    """The whole command as a session runs it, each part in a process of its own."""

    def test_it_waits_its_turn_fails_and_goes_on(self):
        with mock.patch.object(landing, "_in_the_line", landing._in_the_line):
            case = Case("setUp")
            case.setUp()
            self.addCleanup(case.doCleanups)
        case.edit("a.txt", "BROKEN\n")
        env = {**{k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "PHOBOS_CLAIMS"))}, **case.environ,
               "PYTHONPATH": str(support.ROOT / "python")}

        def run(*more):
            return subprocess.run([sys.executable, "-m", "phobos_modkit", "land", *more], cwd=case.repo, env=env, capture_output=True, text=True,
                                  encoding="utf-8", timeout=120)
        failed = run("start", "--by", ME, "-F", str(case.message), "--", "a.txt")
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        case.edit("a.txt", "mended\n")
        landed = run("resume", "--by", ME)
        self.assertEqual((landed.returncode, case.on_main("a.txt")), (0, "mended\n"), landed.stdout + landed.stderr)
        self.assertEqual(claims.read_board(case.board), [])
        runs = json.loads(case.board.with_name("claims-line.json").read_text(encoding="utf-8"))["runs"]
        self.assertEqual([(r["by"], r["passed"], r["key"].split()[-2:]) for r in runs], [(ME, False, ["land", "go"]), (ME, True, ["land", "go"])])


if __name__ == "__main__":
    unittest.main()
