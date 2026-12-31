"""The shared lock file (1.70.2), and the C# tools built under it: two runs starting together build a tool once."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import __version__, dotnet_tools, file_lock, native, progress, this_pc


class Held(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lock = Path(self.tmp.name) / "deep" / "x.lock"

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_lock_is_there_while_held_and_gone_after(self):
        with file_lock.held(self.lock, 0, 60):
            self.assertTrue(self.lock.is_file())
        self.assertFalse(self.lock.exists())

    def test_a_lock_another_run_holds_is_busy_once_the_wait_is_over(self):
        with file_lock.held(self.lock, 0, 60):
            with self.assertRaises(file_lock.LockBusy):
                with file_lock.held(self.lock, 0.1, 60, poll_s=0.01):
                    pass
            self.assertTrue(self.lock.is_file(), "a run that gave up leaves the holder's lock alone")

    def test_a_lock_left_by_a_run_that_stopped_is_broken(self):
        self.lock.parent.mkdir(parents=True)
        self.lock.write_text("")
        old = time.time() - 120
        os.utime(self.lock, (old, old))
        with file_lock.held(self.lock, 0, 60):
            pass
        self.assertFalse(self.lock.exists())

    def ended(self):
        """The number of a process that has just ended."""
        done = subprocess.Popen([sys.executable, "-c", "pass"])
        done.wait()
        return done.pid

    def test_a_lock_whose_process_has_ended_is_broken_at_once(self):
        """1.175.1: the Companion ends its own reading tools as it closes, and the next run must not wait an hour for one."""
        self.lock.parent.mkdir(parents=True)
        self.lock.write_text(f"{file_lock.HOLDER}{self.ended()}\n", encoding="utf-8")
        with file_lock.held(self.lock, 0, 3600):
            self.assertEqual(json.loads(self.lock.read_text(encoding="utf-8")), {"pid": os.getpid(), "pc": this_pc.identity()})

    def test_another_pcs_lock_is_never_broken_for_a_process_that_is_not_here(self):
        self.lock.parent.mkdir(parents=True)
        self.lock.write_text(json.dumps({"pid": self.ended(), "pc": "another"}), encoding="utf-8")
        with self.assertRaises(file_lock.LockBusy):
            with file_lock.held(self.lock, 0.1, 3600, poll_s=0.01):
                pass

    def test_a_lock_whose_process_still_runs_is_kept(self):
        other = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        try:
            self.lock.parent.mkdir(parents=True)
            for said in (f"{file_lock.HOLDER}{other.pid}\n", f'{{"purpose": "a gate", "pid": {other.pid}}}'):
                self.lock.write_text(said, encoding="utf-8")
                with self.assertRaises(file_lock.LockBusy):
                    with file_lock.held(self.lock, 0.1, 3600, poll_s=0.01):
                        pass
        finally:
            other.communicate(b"\n")

    def test_a_lock_that_names_no_process_is_judged_by_its_age(self):
        self.lock.parent.mkdir(parents=True)
        for said in ("", '{"purpose": "a gate"}', "process x"):
            self.lock.write_text(said, encoding="utf-8")
            with self.assertRaises(file_lock.LockBusy):
                with file_lock.held(self.lock, 0, 3600):
                    pass

    @unittest.skipUnless(sys.platform == "win32", "only Windows says here when a process began")
    def test_a_number_given_to_a_later_process_is_not_the_holder(self):
        other = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
        try:
            self.assertTrue(file_lock.running(other.pid, time.time() + 5))
            self.assertFalse(file_lock.running(other.pid, time.time() - 3600))
        finally:
            other.communicate(b"\n")

    def test_what_a_run_that_ended_left_is_told_from_what_one_is_making(self):
        folder = Path(self.tmp.name)
        mine = file_lock.own_name(folder / "Thing.7-abc")
        theirs = folder / f"Thing.{self.ended()}-5.building"
        older = folder / "Thing.7-abc.building"                              # named as before 1.175.1: only its age says
        for path in (mine, theirs, older):
            path.mkdir()
        self.assertEqual([file_lock.abandoned(p, 60) for p in (mine, theirs, older)], [False, True, False])
        os.utime(older, (time.time() - 120,) * 2)
        self.assertTrue(file_lock.abandoned(older, 60))
        self.assertFalse(file_lock.abandoned(folder / "gone.building", 60))

    def test_a_run_waits_for_another_to_let_go(self):
        order = []

        def first():
            with file_lock.held(self.lock, 5, 60):
                order.append("first in")
                time.sleep(0.2)
                order.append("first out")

        thread = threading.Thread(target=first)
        thread.start()
        while not self.lock.exists():
            time.sleep(0.01)
        with file_lock.held(self.lock, 5, 60, poll_s=0.01):
            order.append("second in")
        thread.join()
        self.assertEqual(order, ["first in", "first out", "second in"])

    def test_a_run_that_waits_says_so_once_and_one_that_does_not_never(self):
        # 1.277.0: the owner's screen note of 17 Dec 2026, a bar that sat still while another run held the Def index's lock.
        said = []
        with file_lock.held(self.lock, 5, 60, busy=lambda: said.append("free")):
            pass
        self.assertEqual(said, [])

        def first():
            with file_lock.held(self.lock, 5, 60):
                time.sleep(0.2)

        thread = threading.Thread(target=first)
        thread.start()
        while not self.lock.exists():
            time.sleep(0.01)
        with file_lock.held(self.lock, 5, 60, poll_s=0.01, busy=lambda: said.append("waiting")):
            pass
        thread.join()
        self.assertEqual(said, ["waiting"])

    def test_a_run_that_waits_says_whom_it_waits_for_again_and_again_and_when_it_is_over(self):
        # 1.309.0: a program that ends a reading gone silent must hear that this one only waits, and which run is in the way.
        self.lock.parent.mkdir(parents=True)
        self.lock.write_text(f"{file_lock.HOLDER}{os.getpid()}\n", encoding="utf-8")
        at, stream = [0.0], io.StringIO()

        def sleep(seconds):
            at[0] += seconds
            if at[0] >= 7:
                self.lock.unlink(missing_ok=True)

        say = progress.Progress({progress.ENV: "1"}, stream)
        with file_lock.held(self.lock, 60, 3600, poll_s=0.5, clock=lambda: at[0], sleep=sleep, say=say):
            pass
        heard = [json.loads(line) for line in stream.getvalue().splitlines()]
        self.assertEqual([line["holder"] for line in heard], [os.getpid(), os.getpid(), None])
        self.assertIn("waited 3 s", heard[0]["detail"])

    def test_a_run_that_does_not_wait_long_says_nothing(self):
        stream = io.StringIO()
        with file_lock.held(self.lock, 5, 60, say=progress.Progress({progress.ENV: "1"}, stream)):
            pass
        self.assertEqual(stream.getvalue(), "")

    def test_the_holder_is_read_however_the_lock_names_it(self):
        self.lock.parent.mkdir(parents=True)
        for said, pid in (("process 12\n", 12), ('{"purpose": "a gate", "pid": 34}', 34), ("", None), ("process x", None), ("[1]", None)):
            self.lock.write_text(said, encoding="utf-8")
            self.assertEqual(file_lock.holder(self.lock), pid, said)
        self.assertIsNone(file_lock.holder(self.lock.with_name("none")))


class ToolBuilds(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        (base / "bundled").mkdir()
        self.environ = {native.BUILD_ENV: str(base / "build"), native.BUNDLED_ENV: str(base / "bundled")}
        self.tool = dotnet_tools.DotnetTool("Sample.Tool", "sample", "test the lock")
        self.builds, self.objects = [], []

    def tearDown(self):
        self.tmp.cleanup()

    def run_build(self, command, **kwargs):
        self.builds.append(command)
        self.objects.append(kwargs["env"][native.BUILD_ENV])
        time.sleep(0.3)     # long enough for a second run to arrive while this one builds
        folder = Path(command[command.index("-o") + 1])
        folder.mkdir(parents=True, exist_ok=True)
        (folder / native.program_name("Sample.Tool")).write_bytes(b"")
        return subprocess.CompletedProcess(command, 0, "", "")

    def test_two_runs_after_an_update_build_once(self):
        found = []
        threads = [threading.Thread(target=lambda: found.append(self.tool.ensure(self.environ, self.run_build)))
                   for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(self.builds), 1)
        self.assertEqual(found, [self.tool.built_path(self.environ)] * 2)
        self.assertEqual((self.tool.build_folder(self.environ) / dotnet_tools.STAMP).read_text(encoding="utf-8"), __version__)

    def test_each_build_keeps_its_half_made_files_where_its_own_lock_covers_them(self):
        other = {**self.environ, native.BUILD_ENV: str(Path(self.tmp.name) / "another")}
        for environ in (self.environ, other):
            self.tool.ensure(environ, self.run_build)
        self.assertEqual(self.objects, [str(self.tool.build_folder(e)) for e in (self.environ, other)])

    def test_a_current_build_is_not_built_again_and_takes_no_lock(self):
        self.tool.ensure(self.environ, self.run_build)
        self.tool.ensure(self.environ, self.run_build)
        self.assertEqual(len(self.builds), 1)
        folder = self.tool.build_folder(self.environ)
        self.assertFalse(folder.with_name(folder.name + ".lock").exists())

    def test_another_versions_build_is_built_again(self):
        self.tool.ensure(self.environ, self.run_build)
        (self.tool.build_folder(self.environ) / dotnet_tools.STAMP).write_text("0.0.1", encoding="utf-8")
        self.tool.ensure(self.environ, self.run_build)
        self.assertEqual(len(self.builds), 2)


if __name__ == "__main__":
    unittest.main()
