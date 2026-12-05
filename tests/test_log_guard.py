"""The log guard (1.194.0): the player's own logs come back exactly as they were after a run the tools started."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import log_guard


class LogGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.logs, self.aside, self.kept = root / "Logs", root / "cache" / "aside", root / "cache" / "run" / "logs"
        self.logs.mkdir()
        (self.logs / "Player.log").write_text("the player's own log\n", encoding="utf-8")
        (self.logs / "Player-prev.log").write_text("the player's log before\n", encoding="utf-8")
        os.utime(self.logs / "Player.log", (1_700_000_000, 1_700_000_000))

    def tearDown(self):
        self.tmp.cleanup()

    def run_game(self):
        """What RimWorld does at start: the log before becomes Player-prev.log, and it writes a new Player.log."""
        os.replace(self.logs / "Player.log", self.logs / "Player-prev.log")
        (self.logs / "Player.log").write_text("the run's log\n", encoding="utf-8")
        (self.logs / "Extra.log").write_text("a file the run made\n", encoding="utf-8")

    def test_the_players_logs_come_back_and_the_runs_are_kept(self):
        with log_guard.LogGuard(self.logs, self.aside, self.kept) as guard:
            self.run_game()
        self.assertEqual((self.logs / "Player.log").read_text(encoding="utf-8"), "the player's own log\n")
        self.assertEqual((self.logs / "Player-prev.log").read_text(encoding="utf-8"), "the player's log before\n")
        self.assertEqual(int((self.logs / "Player.log").stat().st_mtime), 1_700_000_000)
        self.assertFalse((self.logs / "Extra.log").exists())
        self.assertEqual((self.kept / "Player.log").read_text(encoding="utf-8"), "the run's log\n")
        self.assertEqual((self.kept / "Extra.log").read_text(encoding="utf-8"), "a file the run made\n")
        self.assertEqual(sorted(Path(p).name for p in guard.taken), ["Extra.log", "Player-prev.log", "Player.log"])
        self.assertFalse((self.aside / log_guard.NOTE).exists())

    def test_a_guard_stopped_half_way_is_put_right_by_the_next(self):
        guard = log_guard.LogGuard(self.logs, self.aside, self.kept)
        guard.__enter__()
        self.run_game()                                   # the tools stop here: the PC lost power
        self.assertTrue((self.aside / log_guard.NOTE).is_file())
        self.assertEqual(json.loads((self.aside / log_guard.NOTE).read_text(encoding="utf-8"))["kept"],
                         ["Player-prev.log", "Player.log"])
        with log_guard.LogGuard(self.logs, self.aside, self.kept) as second:
            self.assertEqual(sorted(Path(p).name for p in second.recovered), ["Player-prev.log", "Player.log"])
            self.assertEqual((self.logs / "Player.log").read_text(encoding="utf-8"), "the player's own log\n")
        self.assertEqual((self.logs / "Player.log").read_text(encoding="utf-8"), "the player's own log\n")

    def test_recover_with_nothing_left_aside_does_nothing(self):
        self.assertEqual(log_guard.recover(self.aside), [])

    def test_an_unreadable_note_refuses_rather_than_guessing(self):
        self.aside.mkdir(parents=True)
        (self.aside / log_guard.NOTE).write_text("{", encoding="utf-8")
        with self.assertRaises(log_guard.LogGuardError):
            log_guard.recover(self.aside)


if __name__ == "__main__":
    unittest.main()
