"""phone_summary: what may leave the PC. No path, no words of a conversation, a size at most, and one count of what needs the person."""
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import types
import unittest
from unittest import mock

import support
from phobos_modkit import agent_programs, night_story, phone_summary as phone, sessions_report

NOW = datetime(2026, 12, 31, 3, 0, tzinfo=timezone.utc)
FIGURES = lambda: types.SimpleNamespace(free_ram=10, total_ram=64)


def session(name, doing, state=agent_programs.RUNNING, **more):
    return {"name": name, "typed": [name], "doing": doing, "state": state, "since": None, "program": "Claude Code", "place": None, "holds": [], "words": "has C:\\x", **more}


class PhoneTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "my-mods"
        (self.root / "config").mkdir(parents=True)
        self.environ = support.isolated_environ(self.base, PHOBOS_DECISIONS=str(self.base / "answers"), PHOBOS_CLAIMS=str(self.base / "claims.json"),
                                                PHOBOS_COMPANION_GAMES=str(self.base / "none.json"))
        self.told = {"sessions": [], "landings": [], "lines": [], "counts": {}, "away": {"away": False, "idleSeconds": 4}}
        story = {"window": {"from": "a", "to": "b"}, "counts": {"landed": 2}, "events": [{"subject": "never shown"}]}
        for patch in (mock.patch.object(sessions_report, "show", lambda *a, **k: self.told), mock.patch.object(night_story, "tell", lambda *a, **k: story),
                      mock.patch.object(phone.work_folders, "everywhere", lambda *a, **k: [self.root])):
            patch.start()
            self.addCleanup(patch.stop)

    def cards(self, *questions):
        listed = [{"id": f"q{n}", "question": q, "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]} for n, q in enumerate(questions)]
        (self.root / "config" / "decisions.json").write_text(json.dumps({"schemaVersion": 1, "decisions": listed}), encoding="utf-8")

    def show(self):
        return phone.show(self.environ, NOW, figures=FIGURES)

    def test_paths_are_taken_out_and_other_words_stay(self):
        for given, wanted in (("see C:\\Users\\me\\a.txt now", "see (a path) now"), ("in ~/notes/x.md.", "in (a path)"), ("at /home/me/x, then", "at (a path), then"),
                              ("either/or, 3/4 and and/or", "either/or, 3/4 and and/or"), ("\\\\server\\share\\x", "(a path)"),
                              ("https://example.org/a/b", "https://example.org/a/b")):
            self.assertEqual(phone.plain(given), wanted)
        self.assertEqual(len(phone.plain("x" * 999)), phone.WORDS)

    def test_nothing_needs_them(self):
        found = self.show()
        self.assertEqual((found["needs"]["count"], found["format"], found["machine"]["memory"]), (0, 1, {"freeBytes": 10, "totalBytes": 64}))
        self.assertNotIn("never shown", json.dumps(found))

    def test_what_needs_them_is_counted_once_in_one_place(self):
        self.cards("Which picture, of D:\\art\\one.png?", "Second?")
        self.told["sessions"] = [session("asks", sessions_report.YOU), session("works", sessions_report.WORKING), session("ended", sessions_report.OFF, agent_programs.NOT_RUNNING)]
        self.told["landings"] = [{"what": "One", "repository": "my-mods", "by": by, "at": None, "stopped": stopped}
                                 for by, stopped in (("works", "at C:\\x"), ("ended", "why"), ("nobody", "why"), ("ended", None))]
        found = self.show()
        self.assertEqual(found["needs"]["counts"], {"sessions": 1, "questions": 2, "stopped": 2})        # the one that works mends its own
        self.assertEqual(phone.needs(self.environ, NOW)["count"], found["needs"]["count"])
        self.assertTrue(all(q["onlyAtPc"] for q in found["needs"]["questions"]["shown"]))
        self.assertEqual([s["name"] for s in found["sessions"]["shown"]], ["asks", "works"])
        self.assertNotRegex(json.dumps(found), r"[A-Z]:\\\\|\"has C")
        self.assertNotIn("Second?", json.dumps(phone.needs(self.environ, NOW)))                              # a count, and no words

    def test_too_much_is_cut_and_said(self):
        self.cards(*(f"Question {n}? " + "long " * 400 for n in range(60)))
        self.told["sessions"] = [session(f"s{n} " + "x" * 200, sessions_report.YOU) for n in range(90)]
        found = self.show()
        self.assertEqual((found["needs"]["questions"]["more"], found["sessions"]["more"]), (40, 60))
        self.assertLess(len(json.dumps(found)), 64_000)

    def test_a_project_that_does_not_read_is_said(self):
        (self.root / "config" / "decisions.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.show()["needs"]["unread"], 1)
        out = io.StringIO()
        self.assertEqual(phone.main(["show"], out, self.environ), 0)
        self.assertIn("could not be read", out.getvalue())


if __name__ == "__main__":
    unittest.main()
