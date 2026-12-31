"""this_pc: which PC wrote a record (1.384.0)."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import agent_programs, claims, this_pc


class ThisPc(unittest.TestCase):
    def test_the_id_stays_the_same_and_gives_the_systems_number_away_nowhere(self):
        self.addCleanup(this_pc._own.cache_clear)
        for number, same in (("a-number", True), ("another", False)):
            this_pc._own.cache_clear()
            with mock.patch.multiple(this_pc, _windows=lambda n=number: n, _mac=lambda n=number: n, _linux=lambda n=number: n):
                found = this_pc.identity({})
            self.assertRegex(found, "^[0-9a-f]{12}$")
            self.assertNotIn(number, found)
            first = found if same else first  # noqa: F821  (set in the first round)
        self.assertNotEqual(found, first)

    def test_a_system_without_a_number_still_has_an_id(self):
        self.addCleanup(this_pc._own.cache_clear)
        this_pc._own.cache_clear()
        with mock.patch.multiple(this_pc, _windows=mock.Mock(side_effect=OSError), _mac=mock.Mock(side_effect=OSError), _linux=lambda: ""):
            self.assertRegex(this_pc.identity({}), "^[0-9a-f]{12}$")

    def test_linux_reads_the_first_file_there_is(self):
        with tempfile.TemporaryDirectory() as folder:
            second = Path(folder) / "second"
            second.write_text("abc\n", encoding="ascii")
            self.assertEqual(this_pc._linux((Path(folder) / "none", second)), "abc")
            self.assertEqual(this_pc._linux((Path(folder) / "none",)), "")

    def test_a_record_without_a_pc_is_this_ones(self):
        here = {this_pc.VARIABLE: "here"}
        for pc, elsewhere in ((None, False), ("here", False), ({"id": "here"}, False), ({}, False), ("there", True), ({"id": "there"}, True)):
            self.assertEqual(this_pc.elsewhere(pc, here), elsewhere, pc)
        self.assertEqual(this_pc.other_name({"id": "there", "name": "SERVER"}, here), "SERVER")
        self.assertEqual(this_pc.other_name("there", here), "another PC")
        self.assertIsNone(this_pc.other_name(this_pc.record(here), here))


class OnTheBoard(unittest.TestCase):
    def test_a_claim_of_another_pc_names_it_and_its_session_is_not_called_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            environ = {**support.isolated_environ(Path(folder)), "PHOBOS_CLAIMS": str(Path(folder) / "claims.json"), "PHOBOS_COMPANION_GAMES": "none",
                       "CLAUDE_CODE_SESSION_ID": "s1", "CLAUDE_PID": str(os.getpid()), "PATH": os.environ["PATH"]}
            there = {**environ, this_pc.VARIABLE: "there"}
            self.assertEqual(claims.main(["take", "a thing", "--by", "me"], io.StringIO(), there), 0)
            held = json.loads(Path(environ["PHOBOS_CLAIMS"]).read_text(encoding="utf-8"))["claims"][0]
            self.assertEqual((held["pc"]["id"], held["session"]["pc"]), ("there", "there"))
            out = io.StringIO()
            claims.main(["list"], out, environ)
            self.assertIn(f"on {this_pc.name()}", out.getvalue())
            self.assertEqual(agent_programs.state(held["session"], []), agent_programs.UNKNOWN)


if __name__ == "__main__":
    unittest.main()
