"""1.355.0: what saves showed a test list is remembered once newer saves have replaced them (the owner's card of 29 Dec 2026, "Remember
them"). The saves are stood in for by what a game's adapter gives of them, so nothing here needs a game or a compiled program."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest

import support
from phobos_modkit import cache as derived, records, testpass, testpass_cli, testpass_saved
from phobos_modkit.games.rimworld import saved_notes
from phobos_modkit.paths import companion_data
from phobos_modkit.testpass_saved import Answer, Answers, Memory, makers, together

MOD = "Example Widgets"
SAVED = {"ledger": "Ledger", "sources": [{"name": "log", "mod": MOD, "select": {"def": "Pot"}, "list": "Log", "tick": "tick",
                                          "keyBy": "kind", "keys": {"Stage": "saved.stage.{detail}"}}]}
CHECK = {"id": "heat", "title": "Heat", "source": "save", "select": {"def": "Pot"}, "read": {"heat": "heat"},
         "note": {"key": "check.heat", "mod": MOD, "figures": {"heat": "heat"}}, "row": "2", "why": "It shows the heat."}
FAULT = {"id": "cracked", "title": "A pot is cracked", "source": "save", "select": {"def": "Pot"}, "read": {"crack": "crack"},
         "fault": "crack > 0", "says": "It is cracked.", "row": "1"}
BEFORE = datetime(2026, 11, 1, tzinfo=timezone.utc)


def event(day, stage="boiling", on="Pot1", version="1.0.0", tick=None, save=None, **more):
    return {"key": f"saved.stage.{stage}", "time": f"2026-12-{day:02d}T10:00:00Z", "tick": day * 60000 if tick is None else tick, "mod": MOD,
            "version": version, "detail": f"Pot: {stage}", "on": on, "source": "save", "save": save or f"Day {day}", "list": "log", **more}


def figure(day, heat=90, on="Pot1", version="1.0.0", **more):
    return {"key": "check.heat", "time": f"2026-12-{day:02d}T10:00:00Z", "mod": MOD, "version": version, "detail": "Pot: hot", "on": on,
            "source": "check", "check": "heat", "save": f"Day {day}", "values": {"heat": heat}, **more}


def finding(day):
    return {"key": "check.cracked", "row": "1", "failed": True, "time": f"2026-12-{day:02d}T10:00:00Z", "detail": "Pot1: It is cracked.",
            "on": "Pot1", "source": "check", "check": "cracked", "save": f"Day {day}"}


def save(day, *found, figures=()):
    return Answer(f"Day {day}", list(found), list(figures), True)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.environ = support.isolated_environ(self.tmp.name)
        self.kept = companion_data(self.environ) / "test-saved-notes"
        self.made = makers(SAVED, [CHECK, FAULT])

    def memory(self, folder="Saves"):
        return Memory("a-game", folder, self.environ)

    def read(self, *saves, made=None, folder="Saves", now="2026-11-01T00:00:00Z"):
        return together(Answers(folder, list(saves)), made or self.made, self.memory(folder), now)


class Remembering(Case):
    def test_an_event_is_one_note_in_however_many_saves_and_stays_when_they_are_gone(self):
        first = self.read(save(1, event(1)), save(2, event(1, save="Day 2"), event(2)))
        self.assertEqual(([(n["tick"], n["save"]) for n in first.notes], first.read, first.events, first.earlier),
                         ([(60000, "Day 1"), (120000, "Day 2")], [("Day 1", 1, True), ("Day 2", 1, True)], 2, 0))
        later = self.read(save(3, event(2, save="Day 3"), event(3)))
        self.assertEqual([n["tick"] for n in later.notes], [60000, 120000, 180000])
        self.assertEqual((later.events, later.earlier, later.since), (2, 1, "2026-12-01T10:00:00Z"))
        self.assertEqual(self.read().earlier, 3)                    # no save left at all

    def test_each_saves_figure_is_a_reading_of_its_own_and_is_not_read_twice(self):
        self.read(save(1, figures=[figure(1)]), save(2, figures=[figure(2)]))
        found = self.read(save(2, figures=[figure(2)]), save(3, figures=[figure(3), figure(3, on="Pot2")]))
        self.assertEqual(sorted((n["save"], n["on"]) for n in found.notes),
                         [("Day 1", "Pot1"), ("Day 2", "Pot1"), ("Day 3", "Pot1"), ("Day 3", "Pot2")])
        self.assertEqual((found.events, found.earlier), (0, 1))

    def test_an_event_found_later_in_an_older_save_has_that_saves_time(self):
        self.read(save(5, event(1) | {"time": "2026-12-05T10:00:00Z", "save": "Day 5"}))
        found = self.read(save(1, event(1)))
        self.assertEqual([(n["time"], n["save"]) for n in found.notes], [("2026-12-01T10:00:00Z", "Day 1")])

    def test_notes_count_only_while_what_made_them_is_written_as_it_was(self):
        self.read(save(1, event(1), figures=[figure(1)]))
        reworded = makers(SAVED, [CHECK | {"title": "Warmth", "why": "Another reason.", "row": "9"}, FAULT])
        self.assertEqual(len(self.read(made=reworded).notes), 2)
        mended = makers(SAVED, [CHECK | {"when": "heat > 20"}, FAULT])
        self.assertEqual([n["key"] for n in self.read(made=mended).notes], ["saved.stage.boiling"])
        moved = makers(SAVED | {"sources": [SAVED["sources"][0] | {"variant": "{stage}"}]}, [CHECK, FAULT])
        self.assertEqual([n["key"] for n in self.read(made=moved).notes], ["check.heat"])
        self.assertEqual(len(self.read().notes), 2)                 # nothing was thrown away
        turned = makers(SAVED, [CHECK, FAULT | {"row": "2"}])        # a finding stands against the row its check named then
        self.assertNotEqual(turned[2].digest, self.made[2].digest)

    def test_another_folder_of_saves_is_remembered_apart(self):
        self.read(save(1, event(1)))
        self.assertEqual(self.read(folder="Copies").notes, [])

    def test_two_runs_at_once_both_keep_theirs(self):
        wrong = []

        def one(day):
            try:
                self.read(save(day, event(day)))
            except Exception as error:  # noqa: BLE001 - told below
                wrong.append(error)
        threads = [threading.Thread(target=one, args=(day,)) for day in range(1, 9)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        self.assertEqual((wrong, len(self.read().notes)), ([], 8))

    def test_a_month_another_run_is_making_is_waited_for(self):
        first = self.memory()
        path = first.path("2026-12")
        path.parent.mkdir(parents=True)
        making, made = threading.Event(), []
        with derived.one_builder(path):
            path.touch()                                            # what a reader finds until the first notes are written
            reader = threading.Thread(target=lambda: (making.set(), made.append(self.read(save(1, event(1))))))
            reader.start()
            making.wait(10)
            reader.join(0.5)
            self.assertEqual(made, [])
        reader.join(30)
        self.assertEqual(len(made[0].notes), 1)                     # and one left with nothing in it by a run that ended is only empty

    def test_since_when_a_key_is_remembered_is_the_first_time_and_never_moves(self):
        self.read(now="2026-12-01T00:00:00Z")
        self.assertEqual(self.read(now="2026-12-09T00:00:00Z").began, {"saved.stage.*": "2026-12-01T00:00:00Z", "check.heat": "2026-12-01T00:00:00Z"})
        began = {"saved.stage.*": "2026-12-01", "check.heat": "2026-12-05"}
        self.assertEqual([testpass_saved.began_for(keys, began) for keys in (["saved.stage.boiling"], ["saved.stage.x", "check.heat"], ["a.log"])],
                         ["2026-12-01", "2026-12-05", ""])

    def test_it_is_kept_by_the_month_where_the_companions_records_are_copied(self):
        self.read(save(1, event(1)))
        december = next(self.kept.glob("*.2026-12.v1.sqlite"))
        before = december.read_bytes()
        found = self.read(save(2, event(2) | {"time": "2027-01-02T10:00:00Z"}), now="2027-01-02T12:00:00Z")
        self.assertEqual([n["time"][:7] for n in found.notes], ["2026-12", "2027-01"])
        self.assertEqual(december.read_bytes(), before)              # a month that is over is not written again
        self.assertEqual(sorted(p.name.split(".", 1)[1] for p in self.kept.iterdir()), ["2026-11.v1.sqlite", "2026-12.v1.sqlite", "2027-01.v1.sqlite"])
        self.assertIn(("test-saved-notes", self.kept), records.sources(self.environ))
        other = Path(self.tmp.name) / "other"
        self.environ["PHOBOS_SAVED_NOTES"] = str(other)
        self.assertEqual(self.read(save(3, event(3))).earlier, 0)
        self.assertIn(("elsewhere-test-saved-notes", other), records.sources(self.environ))

    def test_a_month_that_cannot_be_read_says_how_it_comes_back(self):
        self.read(save(1, event(1)))
        next(self.kept.glob("*.2026-12.v1.sqlite")).write_bytes(bytes(4096))
        with self.assertRaisesRegex(testpass_saved.RememberedError, "2026-12.*Bring that file back from a copy of D'thorga Companion's records"):
            self.read(save(2, event(2)))


class Gaps(Case):
    """An order rule on a saved list: a list is trimmed from its oldest end, so the first event after a gap is never judged."""

    def problems(self, found):
        rule = {"name": "warns first", "row": "1", "first": "saved.stage.warned", "then": "saved.stage.boiling"}
        rules = testpass.parse_order({"order": [rule]})
        return [p.time[:10] for p in testpass.check_order(rules, [testpass.note_from(n) for n in found.notes])[0]]

    def test_a_break_inside_one_stretch_is_a_problem_and_one_after_a_gap_is_not(self):
        self.read(save(1, event(1, "warned", tick=10), event(1, tick=20)))
        joined = self.read(save(2, event(1, tick=20, save="Day 2"), event(2, tick=30)))     # still holds the last event: nothing was missed
        self.assertEqual(self.problems(joined), ["2026-12-02"])
        gap = self.read(save(4, event(4, tick=90), event(4, "warned", tick=95), event(4, tick=99)))   # holds none of them: some may be missing
        self.assertEqual(self.problems(gap), ["2026-12-02"])
        after = self.read(save(5, event(4, tick=99, save="Day 5"), event(5, tick=120)))
        self.assertEqual(self.problems(after), ["2026-12-02", "2026-12-05"])

    def test_each_list_has_its_own_stretches(self):
        other = makers(SAVED | {"sources": SAVED["sources"] + [SAVED["sources"][0] | {"name": "book"}]})
        found = self.read(save(1, event(1, "warned", tick=10), event(1, tick=30), event(1, "opened", tick=20, list="book"),
                               event(1, tick=40), event(1, "opened", tick=35, list="book")), made=other)
        self.assertEqual({n["run"] for n in found.notes}, {"list:log@10", "list:book@20"})
        self.assertEqual(self.problems(found), ["2026-12-01"])      # the second boiling, though the other list came between


class TestList(Case):
    """The whole of it: a test list, its evidence map, and saves that come and go."""

    def setUp(self):
        super().setUp()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "config").mkdir(parents=True)
        (self.repo / "docs").mkdir()
        self.doc = self.repo / "docs" / "tests.md"
        self.rows("1.0.0")
        (self.repo / "config" / "checks.json").write_text(json.dumps({"checks": [CHECK, FAULT]}), encoding="utf-8")
        self.map({"1": {"parts": {"it boils": ["saved.stage.boiling"], "it cools": ["saved.stage.cooled"]}},
                  "2": [{"key": "check.heat", "expect": {"heat": ">= 80"}}]})
        self.log = Path(self.tmp.name) / "seen.jsonl"
        self.log.write_text("", encoding="utf-8")
        original = saved_notes.for_test_pass
        self.addCleanup(setattr, saved_notes, "for_test_pass", original)
        self.asked = []
        saved_notes.for_test_pass = lambda *a: self.asked.append(a[-1]) or Answers("Saves", list(self.saves))

    def rows(self, version, marks=("", "")):
        self.doc.write_text("| # | What | What passes |\n| --- | --- | --- |\n"
                            f"| 1 | **A pot** (Widgets {version}) | It boils, then cools{marks[0]} |\n"
                            f"| 2 | **Its heat** (Widgets {version}) | It is hot{marks[1]} |\n", encoding="utf-8")

    def map(self, rows):
        (self.repo / "config" / "test-evidence.json").write_text(json.dumps(
            {"doc": "docs/tests.md", "game": "rimworld", "versionNames": {MOD: "Widgets"}, "rows": rows, "saved": SAVED}), encoding="utf-8")

    def apply(self, *saves, now=BEFORE, options=()):
        self.saves, out = saves, io.StringIO()
        code = testpass_cli.main(["apply", "--apply", "--json", "--root", str(self.repo), "--seen", str(self.log), "--verdicts",
                                  str(self.repo / "v.jsonl"), "--decisions", str(self.repo / "d.jsonl"), *options],
                                 environ=self.environ, out=out, now=now)
        self.assertEqual(code, 0)
        said = json.loads(out.getvalue())
        self.data, self.lines = said["data"], said["report"]["lines"]
        return self.line(1), self.line(2)

    def line(self, number):
        return self.doc.read_text(encoding="utf-8").splitlines()[number + 1]

    def test_parts_seen_in_different_saves_add_up_and_nothing_goes_with_them(self):
        one, two = self.apply(save(1, event(1), figures=[figure(1)]))
        self.assertIn("1 of 2 parts (it boils)", one)
        self.assertIn("Seen working by the game, 1 Dec 2026", two)
        one, again = self.apply(save(3, event(3, "cooled")))         # the save that showed the boiling and the heat is gone
        self.assertIn("2 of 2 parts (it boils, it cools)", one)
        self.assertEqual(again, two)
        self.assertEqual(self.data["remembered"], {"notes": 2, "since": "2026-12-01T10:00:00Z"})
        self.assertTrue(any("2 more are remembered from saves that have been replaced, since 1 Dec 2026." in l for l in self.lines), self.lines)

    def test_an_acceptance_stands_when_its_saves_are_gone(self):
        many = [save(day, figures=[figure(day, on=f"Pot{n}") for n in range(3)]) for day in range(1, 5)]
        self.assertIn("Accepted, seen often, 4 Dec 2026 (Example Widgets 1.0.0): 12 notes, 4 days", self.apply(*many)[1])
        self.assertIn("Accepted, seen often", self.apply(save(9, figures=[figure(9)]))[1])
        self.assertEqual(self.data["held"], {"back": [], "accepted": []})

    def test_a_fault_in_a_save_stands_when_that_save_is_gone_until_a_newer_version_works(self):
        self.map({"1": ["saved.stage.boiling"]})
        good = [save(day, *[event(day, on=f"Pot{n}") for n in range(3)]) for day in range(1, 5)]
        self.assertIn("Accepted, seen often", self.apply(*good)[0])
        self.assertNotIn("Accepted", self.apply(save(5, figures=[finding(5)]))[0])
        self.assertNotIn("Accepted", self.apply(save(6, event(6)))[0])                      # the fault's save is replaced: it still stands
        self.assertTrue(self.data["rows"][0]["standing"]["taken_back"])
        fixed = [save(day, *[event(day, on=f"Pot{n}", version="1.0.1") for n in range(3)]) for day in range(7, 11)]
        self.assertIn("Accepted, seen often, 10 Dec 2026 (Example Widgets 1.0.1)", self.apply(*fixed)[0])

    def test_changed_evidence_takes_a_sentence_back(self):
        self.apply(save(1, event(1), figures=[figure(1)]))
        self.map({"1": ["saved.stage.never"], "2": [{"key": "check.heat", "expect": {"heat": ">= 95"}}]})
        self.assertEqual([("Seen working" in l) for l in self.apply(save(2, event(2)))], [False, False])

    OLD = (" **Seen working by the game, 14 Nov 2026 (Example Widgets 1.0.0): 2 of 2 parts (it boils, it cools); awaiting the owner's word.**",
           " **Accepted, seen often, 14 Nov 2026 (Example Widgets 1.0.0): 11 notes, 4 days, no fault noted.**")

    def test_a_sentence_from_before_anything_was_remembered_stays(self):
        self.rows("1.0.0", self.OLD)
        before = self.line(1), self.line(2)
        self.assertEqual(self.apply(save(20, event(20, "warned")), now=datetime(2026, 12, 20, tzinfo=timezone.utc)), before)
        self.assertEqual(self.data["held"]["back"], ["1", "2"])
        self.assertTrue(any("2 rows keep a sentence from before the kit remembered" in l for l in self.lines), self.lines)

    def test_unless_the_row_names_a_newer_version_or_a_fault_stands(self):
        now = datetime(2026, 12, 20, tzinfo=timezone.utc)
        self.rows("1.1.0", self.OLD)
        self.assertEqual([("**Seen" in l, "**Accepted" in l) for l in self.apply(save(20, event(20, "warned")), now=now)], [(False, False)] * 2)
        self.rows("1.0.0", (self.OLD[1], self.OLD[1]))
        one, two = self.apply(save(21, figures=[finding(21)]), now=now)
        self.assertEqual(("Accepted" in one, "Accepted" in two), (False, True))

    def test_more_saves_can_be_read_once(self):
        self.apply(save(1, event(1)), options=("--saves", "20"))
        self.apply(save(1, event(1)))
        self.assertEqual(self.asked, [20, None])
        self.assertEqual(testpass_cli.main(["report", "--root", str(self.repo), "--seen", str(self.log), "--saves", "0"], environ=self.environ,
                                           out=io.StringIO()), testpass_cli.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
