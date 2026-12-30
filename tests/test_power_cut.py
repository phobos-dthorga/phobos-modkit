"""power-cut: Windows' record of a cut, what counts as damage, and how each damaged file comes back, on a made-up repository."""
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import stat
import shutil
import subprocess
import tempfile
import time
import unittest

import support  # noqa: F401  (puts the package on the path)
from support import isolated_environ
from phobos_modkit import power_cut

# The 6008 event Windows wrote on 6 Dec 2026, 06:37 local (19:37 UTC on the 5th), as wevtutil gives it: its binary data holds the last
# time the system noted it was running twice, local then UTC.
EVENT = ("<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='EventLog'/>"
         "<EventID Qualifiers='32768'>6008</EventID><TimeCreated SystemTime='2026-12-05T19:37:11.0362109Z'/></System><EventData>"
         "<Data>06:35:19</Data><Data>?06/?12/?2026</Data><Data></Data><Data></Data><Data>204047</Data><Data></Data><Data></Data>"
         "<Binary>EA070C00000006000600230013000A00EA070C00060005001300230013000A003C0000003C00000000000000000000000000000000000000"
         "0000000000000000</Binary></EventData></Event>")


def git(root, *args):
    subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True)


def _writable(func, path, _):
    os.chmod(path, stat.S_IWRITE)
    func(path)


class Ran:
    def __init__(self, stdout):
        self.stdout, self.returncode = stdout, 0


class TheCut(unittest.TestCase):
    def test_the_time_comes_from_the_binary_data_in_utc(self):
        found = power_cut.parse_events(EVENT)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["lastRunning"], datetime(2026, 12, 5, 19, 35, 19, 10000, tzinfo=timezone.utc))
        self.assertEqual(found[0]["cameBack"].replace(microsecond=0), datetime(2026, 12, 5, 19, 37, 11, tzinfo=timezone.utc))

    def test_other_events_and_broken_data_are_left_out(self):
        self.assertEqual(power_cut.parse_events(EVENT.replace(">6008<", ">41<")), [])
        self.assertEqual(power_cut.parse_events(EVENT.replace("EA070C00", "ZZ")), [])

    def test_the_cuts_listing(self):
        out = io.StringIO()
        code = power_cut.main(["--cuts"], out=out, runner=lambda *a, **k: Ran(EVENT))
        self.assertEqual(code, power_cut.EXIT_OK)
        self.assertIn("Power cuts: 1 recorded", out.getvalue())
        self.assertIn("| 2 min |", out.getvalue())


class Judging(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def judged(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return power_cut.judge(path)

    def test_damage(self):
        self.assertIn("all zero bytes", self.judged("Thing.dll", b"\0" * 2048)[0])
        self.assertEqual(self.judged("page.json", b"")[0], "empty (0 bytes)")
        random = bytes((n * 167 + n // 7 * 91 + 31) % 256 for n in range(5000))
        self.assertIn("random bytes", self.judged("page.json", random)[0])
        self.assertIsNone(self.judged("packed.cfg", random)[0])                       # may be packed on purpose
        self.assertIsNone(self.judged("old.cs", "// caf\u00e9\n".encode("cp1252") * 50)[0])
        self.assertIsNone(self.judged("wide.xml", "<Defs />".encode("utf-16"))[0])
        self.assertIsNone(self.judged("cut.md", b"x" + "\u2013".encode() * 60000)[0])  # the sample ends inside a letter
        self.assertIn("a run of zero bytes from byte 6", self.judged("notes.md", b"# Note" + b"\0" * 600 + b"rest")[0])
        self.assertIn("not a PNG", self.judged("icon.png", b"PNG?" + b"x" * 40)[0])
        self.assertIn("cut short", self.judged("cut.png", b"\x89PNG\r\n\x1a\n" + b"x" * 200)[0])

    def test_what_is_normal(self):
        for name, data in (("project.Up2Date", b""), ("x.lscache.stamp", b""), ("cache.zip.lock", b""), ("__init__.py", b""),
                           ("building.fire", b"\0\0\0\0"), ("fine.json", b'{"a": 1}'), ("whole.png", b"\x89PNG\r\n\x1a\n...IEND\xaeB`\x82")):
            self.assertEqual(self.judged(name, data), (None, None), name)

    def test_gits_own_small_files_are_never_zeros_by_design(self):
        (self.root / ".git").mkdir()
        self.assertIn("all zero bytes", self.judged(".git/HEAD", b"\0" * 23)[0])
        self.assertEqual(self.judged("HEAD", b"\0" * 23), (None, None))      # the same outside git: maybe zeros on purpose

    def test_a_binary_file_is_judged_by_its_first_bytes(self):
        self.assertEqual(self.judged("fine.dll", b"MZ" + b"\0" * 5000), (None, None))
        self.assertEqual(self.judged("late.dll", b"\0" * 600 + b"MZ")[0], "starts with zero bytes")

    def test_a_file_that_no_longer_reads_is_worth_a_look_not_damage(self):
        damage, look = self.judged("half.json", b'{"a": [1, 2')
        self.assertIsNone(damage)
        self.assertIn("does not read as JSON", look)
        self.assertIn("XML", self.judged("Defs.xml", b"<Defs><ThingDef>")[1])
        (self.root / ".vscode").mkdir()
        self.assertEqual(self.judged(".vscode/settings.json", b'{// comments allowed\n"a": 1}'), (None, None))


class OnARepository(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="power-cut-"))
        self.addCleanup(shutil.rmtree, self.base, onerror=_writable)
        self.repo = self.base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test")):
            git(self.repo, "config", key, value)
        (self.repo / ".gitignore").write_text("obj/\n", encoding="utf-8")
        (self.repo / "Defs.xml").write_text("<Defs />\n", encoding="utf-8")
        (self.repo / "old.md").write_text("old\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "first")
        (self.repo / "Defs.xml").write_bytes(b"\0" * 9)                    # tracked, zeroed by the cut
        (self.repo / "obj").mkdir()
        (self.repo / "obj" / "Mod.dll").write_bytes(b"\0" * 4096)          # a build output, zeroed
        (self.repo / "new.cs").write_bytes(b"")                            # new, never committed, emptied
        old = time.time() - 3 * 86400
        os.utime(self.repo / "old.md", (old, old))

    def run_it(self, *extra):
        out = io.StringIO()
        code = power_cut.main(["--root", str(self.repo), "--no-games", "--json", *extra], out=out,
                              environ=isolated_environ(self.base / "env"), runner=lambda *a, **k: Ran(""), home=self.base / "home")
        return code, json.loads(out.getvalue())["data"]

    def test_each_damaged_file_says_how_it_comes_back(self):
        code, data = self.run_it("--no-fsck")
        self.assertEqual(code, power_cut.EXIT_DAMAGED)
        found = {d["file"]: d["comesBack"] for d in data["damaged"]}
        self.assertEqual(set(found), {"Defs.xml", "obj/Mod.dll", "new.cs"})
        self.assertIn("git has the last committed copy", found["Defs.xml"])
        self.assertIn("`git restore -- Defs.xml`", found["Defs.xml"])
        kinds = {d["file"]: (d["kind"], d["restorable"]) for d in data["damaged"]}
        self.assertEqual(kinds, {"Defs.xml": ("tracked", True), "obj/Mod.dll": ("built", False), "new.cs": ("untracked", False)})
        self.assertIn("a build writes it: delete it, then build again", found["obj/Mod.dll"])
        self.assertIn("never restore it", found["obj/Mod.dll"])
        self.assertIn("never committed", found["new.cs"])

    def test_a_damaged_file_on_the_claims_board_names_who_was_writing_it(self):
        board = self.base / "env" / "claims.json"
        board.parent.mkdir(parents=True, exist_ok=True)
        board.write_text(json.dumps({"format": 1, "claims": [
            {"what": "repo new.cs", "by": "research-round", "taken": "2026-12-06T06:00:00+00:00"},
            {"what": "PhobosFramework 0.477.0", "by": "lm3", "taken": "2026-12-06T06:00:00+00:00"}]}), encoding="utf-8")
        out = io.StringIO()
        power_cut.main(["--root", str(self.repo), "--no-games", "--no-fsck", "--json"], out=out,
                       environ=isolated_environ(self.base / "env", PHOBOS_CLAIMS=str(board)), runner=lambda *a, **k: Ran(""),
                       home=self.base / "home")
        found = {d["file"]: d for d in json.loads(out.getvalue())["data"]["damaged"]}
        self.assertEqual(found["new.cs"]["claimedBy"], "research-round")
        self.assertTrue(found["new.cs"]["comesBack"].startswith("claimed by research-round on the claims board"))
        self.assertIsNone(found["Defs.xml"]["claimedBy"])

    def look_with_board(self, data):
        from phobos_modkit import claims
        environ = isolated_environ(self.base / "env")
        environ.pop("PHOBOS_CLAIMS", None)
        board = claims.board_file(environ)
        claims.take(board, "repo new.cs", "research-round")
        claims.take(board, "row 1", "lm3")
        board.write_bytes(data)
        os.utime(board, (1_700_000_000, 1_700_000_000))       # read whatever its age
        places = [power_cut.Place("companion", "data", board.parent), power_cut.Place("repository", "repo", self.repo, self.repo)]
        power_cut.scan(places, time.time() - 3600, fsck=False, claims=power_cut.board_claims(environ), board=board)
        return board, places

    def test_a_damaged_claims_board_is_damage_with_its_own_way_back(self):
        random = bytes((n * 167 + n // 7 * 91 + 31) % 256 for n in range(12633))
        for data, why in ((random, "not text any more"), (bytes(12633), "all zero bytes"), (b'{"format": 1, "cl', "JSON")):
            with self.subTest(why):
                board, (companion, repo) = self.look_with_board(data)
                found = {d["file"]: d for d in companion.damaged}
                self.assertIn(why, found["claims.json"]["what"])
                self.assertIn("puts back the last good copy", found["claims.json"]["comesBack"])
                self.assertEqual(companion.looks, [])
                self.assertEqual(next(d for d in repo.damaged if d["file"] == "new.cs")["claimedBy"], "research-round")
                self.assertEqual(board.read_bytes(), data)
                for path in board.parent.glob("claims.json*"):
                    path.unlink()

    def test_a_mended_board_is_only_worth_a_look(self):
        from phobos_modkit import claims
        board, _ = self.look_with_board(bytes(12633))
        claims.mend(board)
        for path in board.parent.glob("claims.json.damaged-*"):
            os.utime(path)
        place = power_cut.Place("companion", "data", board.parent)
        power_cut.scan([place], time.time() - 3600, fsck=False, board=board)
        self.assertEqual(place.damaged, [])
        self.assertEqual(len(place.looks), 1)
        self.assertIn("set aside", place.looks[0]["what"])

    def test_places_in_the_line_are_kept_and_a_damaged_line_says_its_way_back(self):
        from phobos_modkit import claims, claims_run
        environ = isolated_environ(self.base / "env", PHOBOS_CLAIMS=str(self.base / "env" / "claims.json"))
        board = claims.board_file(environ)
        claims.take(board, "row 1", "lm3")
        line = claims_run.line_file(board)
        line.write_text(json.dumps({"format": 1, "next": 2, "runs": [], "line": [
            {"id": "a", "what": "PC heavy run", "by": "lm3", "joined": 1, "command": "bash land.sh"}]}), encoding="utf-8")
        self.assertEqual([("PC heavy run", "lm3", "bash land.sh")],
                         [(w["what"], w["by"], w["command"]) for w in power_cut.kept_places(environ)])
        line.write_bytes(bytes(500))
        self.assertEqual([], power_cut.kept_places(environ))
        place = power_cut.Place("companion", "data", board.parent)
        power_cut.scan([place], time.time() - 3600, fsck=False, board=board)
        self.assertIn("sets it aside", {d["file"]: d["comesBack"] for d in place.damaged}[line.name])

    def test_only_claims_that_name_a_file_count(self):
        self.assertEqual(power_cut.claimed_paths([{"what": "phobos-rimworld docs/development/x.md", "by": "a"},
                                                  {"what": "phobos-rimworld test row 1948", "by": "b"},
                                                  {"what": "PhobosFramework 0.477.0", "by": "c"},
                                                  {"what": "phobos-rimworld AGENTS.md", "by": "d"},
                                                  {"what": "research-round", "by": "e"}]),
                         [("docs/development/x.md", "a"), ("AGENTS.md", "d")])

    def test_a_bare_file_name_matches_only_at_the_top(self):
        paths = [("README.md", "a"), ("Defs/Things.xml", "b")]
        self.assertEqual(power_cut._claimed_by("README.md", paths), "a")
        self.assertIsNone(power_cut._claimed_by("docs/README.md", paths))
        self.assertEqual(power_cut._claimed_by("mods/X/Defs/Things.xml", paths), "b")

    def test_it_reads_only(self):
        before = (self.repo / "obj" / "Mod.dll").read_bytes()
        self.run_it("--no-fsck")
        self.assertEqual((self.repo / "obj" / "Mod.dll").read_bytes(), before)
        self.assertTrue((self.repo / "new.cs").exists())

    def test_git_fsck_runs_and_passes_on_a_whole_repository(self):
        _, data = self.run_it()
        self.assertEqual(next(p for p in data["places"] if p["kind"] == "repository")["fsck"], "ok")

    def test_nothing_damaged_is_a_pass(self):
        (self.repo / "Defs.xml").write_text("<Defs />\n", encoding="utf-8")
        (self.repo / "obj" / "Mod.dll").write_bytes(b"MZ" + b"\x01" * 100)
        (self.repo / "new.cs").write_text("class New { }\n", encoding="utf-8")
        code, data = self.run_it("--no-fsck")
        self.assertEqual(code, power_cut.EXIT_OK)
        self.assertEqual(data["damaged"], [])

    def test_a_worktree_is_found_by_its_git_file(self):
        tree = self.base / "tree"
        git(self.repo, "worktree", "add", "-q", str(tree))
        kinds = {p.kind: p.folder for p in power_cut.repository_places(self.repo)}
        self.assertTrue((tree / ".git").is_file())
        self.assertEqual(Path(kinds["worktree"]).resolve(), tree.resolve())


if __name__ == "__main__":
    unittest.main()
