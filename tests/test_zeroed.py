"""zeroed (1.81.0; power-cut's look since 1.193.0): files a crash left empty or filled with zeros, on a made-up repository in a temporary folder. Nothing reads a real one."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from datetime import datetime, timezone
import unittest

import support
from phobos_modkit import native, power_cut, zeroed


def git(repository, *arguments):
    subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(repository), *arguments], check=True, capture_output=True)


class Zeroed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q")
        # In the repository too, as the code under test runs plain git: a system-wide fsmonitor started a daemon per test
        # repository, and once hung the gate's `git add` (28 Nov 2026).
        git(self.repo, "config", "core.fsmonitor", "false")
        git(self.repo, "config", "user.email", "test@example.invalid")
        git(self.repo, "config", "user.name", "Test")
        (self.repo / "good.txt").write_text("hello", encoding="utf-8")
        (self.repo / "Cargo.toml").write_text('[package]\nversion = "1.0.0"\n', encoding="utf-8")
        (self.repo / "zeros.png").write_bytes(bytes(32))     # committed already zero-filled
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "first")
        # What a crash leaves: the file at its full size, every byte zero.
        (self.repo / "Cargo.toml").write_bytes(bytes(len('[package]\nversion = "1.0.0"\n')))
        (self.repo / "notes.txt").write_bytes(bytes(10))
        (self.repo / "empty.txt").write_bytes(b"")
        self.environ = support.isolated_environ(self.tmp.name, PHOBOS_MODKIT_BUILD=str(base / "build"))
        build = base / "build"
        build.mkdir()
        (build / "Tool.dll").write_bytes(bytes(100))
        self.build = build

    def tearDown(self):
        self.tmp.cleanup()

    def zero(self, path):
        return path.read_bytes().count(0) == path.stat().st_size

    def kinds(self, rows):
        return {Path(r["path"]).name: r["kind"] for r in rows}

    def test_each_zero_filled_file_is_found_and_said_what_it_is(self):
        rows = zeroed.survey([self.repo, self.build], self.environ)
        found = self.kinds(rows)
        self.assertEqual(found["Cargo.toml"], zeroed.TRACKED)
        self.assertEqual(found["zeros.png"], zeroed.COMMITTED)
        self.assertEqual(found["notes.txt"], zeroed.UNTRACKED)
        self.assertNotIn("good.txt", found)
        self.assertEqual(found["empty.txt"], zeroed.UNTRACKED)          # a text file can't be empty by design (power-cut's rule)
        self.assertEqual(next(r for r in rows if r["kind"] == zeroed.TRACKED)["what"], "all zero bytes (28 bytes)")
        self.assertTrue(next(r for r in rows if r["kind"] == zeroed.TRACKED)["restorable"])

    def test_the_build_folder_and_gits_store_are_named_as_such(self):
        rows = zeroed.survey(power_cut.other_places(self.environ, home=self.build.parent / "home"), self.environ)
        self.assertEqual(native.build_dir(self.environ), self.build)
        self.assertEqual(self.kinds(rows)["Tool.dll"], zeroed.BUILT)
        head = self.repo / ".git" / "HEAD"
        head.write_bytes(bytes(head.stat().st_size))
        self.assertEqual(self.kinds(zeroed.survey([self.repo], self.environ))["HEAD"], zeroed.GIT_STORE)

    def test_only_recent_files_are_opened_unless_all_are_asked_for(self):
        # Outside git: a file git sees as changed is read whatever its age.
        old = time.time() - 10 * 86400
        (self.build / "Old.dll").write_bytes(bytes(100))
        os.utime(self.build / "Old.dll", (old, old))
        recent = self.kinds(zeroed.survey([self.build], self.environ, since=time.time() - 3 * 86400))
        self.assertNotIn("Old.dll", recent)
        self.assertIn("Tool.dll", recent)
        self.assertIn("Old.dll", self.kinds(zeroed.survey([self.build], self.environ, since=0)))
        os.utime(self.repo / "notes.txt", (old, old))
        self.assertIn("notes.txt", self.kinds(zeroed.survey([self.repo], self.environ, since=time.time() - 86400)))

    def test_restore_writes_back_only_with_apply_and_only_tracked_files(self):
        out = io.StringIO()
        zeroed.main(["restore", "--root", str(self.repo), "--json"], self.environ, out, recorded=[])
        self.assertFalse(json.loads(out.getvalue())["data"]["applied"])
        self.assertTrue(self.zero(self.repo / "Cargo.toml"))
        out = io.StringIO()
        zeroed.main(["restore", "--root", str(self.repo), "--apply", "--json"], self.environ, out, recorded=[])
        data = json.loads(out.getvalue())["data"]
        self.assertEqual([Path(p).name for p in data["restored"]], ["Cargo.toml"])
        self.assertIn("1.0.0", (self.repo / "Cargo.toml").read_text(encoding="utf-8"))
        self.assertTrue(self.zero(self.repo / "notes.txt"))
        self.assertTrue(self.zero(self.repo / "zeros.png"))

    def test_with_a_cut_recorded_only_files_written_near_it_are_opened(self):
        # 1.212.0: a cut damages what was being written when the power went, so a file written long before it, or after the PC
        # came back, is not opened; git's changed files still are, whatever their time.
        now = time.time()
        cut = {"lastRunning": datetime.fromtimestamp(now - 86400, timezone.utc),
               "cameBack": datetime.fromtimestamp(now - 86400 + 120, timezone.utc)}
        for name, when in (("Near.dll", now - 86400 - 60), ("Before.dll", now - 86400 - 3 * 3600), ("After.dll", now - 3600)):
            (self.build / name).write_bytes(bytes(100))
            os.utime(self.build / name, (when, when))
        windows = power_cut.cut_windows([cut], now - 3 * 86400)
        self.assertEqual(windows, [(cut["lastRunning"].timestamp() - power_cut.BEFORE_MINUTES * 60, cut["cameBack"].timestamp())])
        self.assertEqual(power_cut.cut_windows([cut], now - 3600), [])        # came back before the look reaches
        found = self.kinds(zeroed.survey([self.build], self.environ, since=now - 3 * 86400, windows=windows))
        self.assertEqual(set(found), {"Near.dll"})
        out = io.StringIO()
        zeroed.main(["check", "--root", str(self.repo), "--root", str(self.build), "--json"], self.environ, out, recorded=[cut])
        data = json.loads(out.getvalue())["data"]
        self.assertEqual({Path(r["path"]).name for r in data["files"]}, {"Near.dll", "Cargo.toml", "notes.txt", "empty.txt"})
        self.assertEqual(len(data["windows"]), 1)
        out = io.StringIO()
        zeroed.main(["check", "--root", str(self.build), "--whole-days", "--json"], self.environ, out, recorded=[cut])
        data = json.loads(out.getvalue())["data"]
        self.assertEqual({Path(r["path"]).name for r in data["files"]}, {"Near.dll", "Before.dll", "After.dll", "Tool.dll"})
        self.assertIsNone(data["windows"])

    def test_the_check_says_when_nothing_is_found(self):
        out = io.StringIO()
        zeroed.main(["check", "--root", str(self.repo / ".git"), "--days", "1"], self.environ, out, recorded=[])
        self.assertIn("none in 1 places", out.getvalue())


if __name__ == "__main__":
    unittest.main()
