"""Saved histories as seen-in-play notes (1.121.0): RimWorld's reader on copies of the hand-written fixture save, and test-pass
reading them beside the game's notes. The fixture's pawn keeps a history list (ExampleSystems_History: burning at tick 100, boiling at
tick 200); the tests plant a version ledger in the game's components.

Tests that index a save need the compiled xml-index program and skip when it is not built, as test_rimworld_save's do.
"""
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile
import time
import unittest

import support
from support import FIXTURES
from phobos_modkit import native, testpass, testpass_cli, testpass_saved
from phobos_modkit.games.rimworld import save as saves, saved_notes

FIXTURE = FIXTURES / "rimworld" / "Example.rws"
INDEXER = native.tool_path("xml-index")
needs_indexer = unittest.skipUnless(INDEXER.is_file(), "xml-index is not built (cargo build --release)")
LEDGER = """    <components>
      <li Class="Example.VersionLedger">
        <Example_VersionLedger>
          <li>50|Example Widgets|1.0.0</li>
          <li>150|Example Widgets|1.1.0</li>
        </Example_VersionLedger>
      </li>
    </components>
"""
SOURCE = {"name": "history", "mod": "Example Widgets", "select": {"def": "Human"}, "list": "ExampleSystems_History", "tick": "tick",
          "key": "saved.example.{stage}", "detail": "{stage} at {tick}"}
SAVED = {"saves": 2, "ledger": "Example_VersionLedger", "sources": [SOURCE]}


def together(answers, saved=SAVED, memory=None, now=""):
    return testpass_saved.together(answers, testpass_saved.makers(saved), memory, now)


class Pieces(unittest.TestCase):
    def test_a_lists_items_by_field_in_save_order(self):
        rows = [("H/li[1]/tick", "200"), ("H/li[0]/tick", "100"), ("H/li[0]/stage", "burning"), ("Other/li[0]/tick", "5")]
        self.assertEqual(saved_notes.items_of(rows, "H"), [{"tick": "100", "stage": "burning"}, {"tick": "200"}])

    def test_the_version_that_ran_at_a_tick(self):
        ledger = {"Example Widgets": [(50, "1.0.0"), (150, "1.1.0")]}
        self.assertEqual([saved_notes.version_at(ledger, "Example Widgets", t) for t in (10, 50, 149, 150, 900)],
                         ["0", "1.0.0", "1.0.0", "1.1.0", "1.1.0"])
        self.assertEqual(saved_notes.version_at(ledger, "Other", 900), "0")

    def test_the_saved_section_is_checked(self):
        for broken, words in (({"sources": []}, "sources"), ({"sources": [dict(SOURCE, select={})]}, "select"),
                              ({"sources": [{k: v for k, v in SOURCE.items() if k != "key"}]}, "key"),
                              ({"sources": [dict(SOURCE, keys={"a": "b"})]}, "keyBy"),
                              ({"sources": [SOURCE], "saves": 0}, "saves"), ({"sources": [SOURCE, SOURCE]}, "both named")):
            with self.assertRaises(saved_notes.SavedError, msg=broken) as raised:
                saved_notes.check_config(broken)
            self.assertIn(words, str(raised.exception))


@needs_indexer
class FromSaves(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.saves, self.cache = base / "Saves", base / "cache"
        self.saves.mkdir()
        text = FIXTURE.read_text(encoding="utf-8").replace("    </scenario>\n", "    </scenario>\n" + LEDGER, 1)
        # The older save holds the first event only; the newer both, so the first is counted once, from the older save.
        older = text.replace("""              <li Class="Example.FaultEvent">
                <tick>200</tick>
                <stage>boiling</stage>
              </li>
""", "")
        self.older, self.newer = self.saves / "Older.rws", self.saves / "Newer.rws"
        self.older.write_text(older, encoding="utf-8")
        os.utime(self.older, (time.time() - 3600, time.time() - 3600))
        self.newer.write_text(text, encoding="utf-8")
        self.environ = {"PHOBOS_XML_INDEX": str(INDEXER), "RIMWORLD_SAVES_PATH": str(self.saves),
                        "PHOBOS_MODKIT_CACHE": str(self.cache)}

    def tearDown(self):
        for path in Path(self.tmp.name).rglob("*"):
            if path.is_file():
                os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
        self.tmp.cleanup()

    def test_each_item_once_with_its_version_tick_and_save(self):
        answers = saved_notes.for_test_pass(SAVED, self.environ)
        self.assertEqual((answers.missing, answers.folder), ([], str(self.saves)))
        found = together(answers)
        notes, read = found.notes, found.read
        self.assertEqual([(n["key"], n["tick"], n["version"], n["save"]) for n in notes],
                         [("saved.example.burning", 100, "1.0.0", "Older.rws"), ("saved.example.boiling", 200, "1.1.0", "Newer.rws")])
        self.assertEqual(notes[0]["on"], "Human200")
        self.assertEqual(notes[0]["detail"], "Human: burning at 100")
        self.assertEqual(read, [("Older.rws", 1, True), ("Newer.rws", 1, True)])

    def test_without_a_ledger_every_note_is_version_nought(self):
        found = together(saved_notes.for_test_pass(dict(SAVED, ledger="Nothing_Saved"), self.environ))
        self.assertEqual({n["version"] for n in found.notes}, {"0"})
        self.assertFalse(any(ledger for _, _, ledger in found.read))

    def test_more_saves_than_the_map_names_when_asked(self):
        for count, names in ((None, ["Newer.rws"]), (2, ["Older.rws", "Newer.rws"])):
            answers = saved_notes.for_test_pass(dict(SAVED, saves=1), self.environ, count=count)
            self.assertEqual([a.save for a in answers.saves], names)

    def test_each_saves_answer_is_kept_and_used_again_until_something_changes(self):
        """1.147.1: a save's answer is kept beside its index; the same save and rules give it back without reading the save."""
        first = saved_notes.for_test_pass(SAVED, self.environ, checks_sha="")
        cache = self.cache / "rimworld-saves"
        kept = sorted(p.name for p in cache.glob(f"*{saved_notes.ANSWER_SUFFIX}"))
        self.assertEqual(kept, ["Newer.notes.sqlite", "Older.notes.sqlite"])
        original = saved_notes._read_save
        try:
            saved_notes._read_save = lambda *a, **k: self.fail("a kept answer was not used")
            self.assertEqual(saved_notes.for_test_pass(SAVED, self.environ, checks_sha=""), first)
        finally:
            saved_notes._read_save = original
        # Other rules, or a save saved again, read the save afresh.
        read = []
        saved_notes._read_save = lambda *a, **k: read.append(a[0].name) or original(*a, **k)
        try:
            saved_notes.for_test_pass(SAVED, self.environ, checks_sha="another check file")
            self.assertEqual(read, ["Older.rws", "Newer.rws"])
            read.clear()
            os.utime(self.newer, (time.time() + 5, time.time() + 5))
            saved_notes.for_test_pass(SAVED, self.environ, checks_sha="another check file")
            self.assertEqual(read, ["Newer.rws"])
        finally:
            saved_notes._read_save = original

    def test_figure_checks_with_no_digest_of_their_file_are_never_kept(self):
        """Without the check file's digest a changed check could not be told from the kept answer, so nothing is kept."""
        cache = self.cache / "rimworld-saves"
        original = saved_notes._read_save
        saved_notes._read_save = lambda *a, **k: ((), (), False)
        try:
            saved_notes.gather(SAVED, self.saves, cache, None, self.environ, None, figure_checks=["a stand-in check"],
                               checks_sha=None)
        finally:
            saved_notes._read_save = original
        self.assertEqual(list(cache.glob(f"*{saved_notes.ANSWER_SUFFIX}")), [])

    def test_a_save_that_cannot_be_read_is_named_and_the_others_still_count(self):
        """1.354.1: one unreadable save used to lose every save's notes."""
        original = saved_notes._read_save
        self.addCleanup(setattr, saved_notes, "_read_save", original)

        def read(save, *rest):
            if save == self.older:
                raise saves.SaveError("Indexing Older.rws failed: held by another program")
            return original(save, *rest)
        saved_notes._read_save = read
        answers = saved_notes.for_test_pass(SAVED, self.environ)
        self.assertEqual([(n["key"], n["save"]) for n in together(answers).notes],
                         [("saved.example.burning", "Newer.rws"), ("saved.example.boiling", "Newer.rws")])
        self.assertEqual([a.save for a in answers.saves], ["Newer.rws"])
        self.assertEqual(answers.missing, ["Older.rws: Indexing Older.rws failed: held by another program"])

    def test_an_index_taken_away_while_it_is_read_is_built_and_read_once_more(self):
        """A kit from before 1.354.1 deletes the index before it puts its own there."""
        original, tries = saved_notes._read_one, []

        def once(*rest):
            tries.append(1)
            if len(tries) == 1:
                raise sqlite3.OperationalError("unable to open database file")
            return original(*rest)
        self.addCleanup(setattr, saved_notes, "_read_one", original)
        saved_notes._read_one = once
        answers = saved_notes.for_test_pass(dict(SAVED, saves=1), self.environ)
        self.assertEqual((len(answers.saves[0].found), answers.missing, len(tries)), (2, [], 2))

    def test_no_saves_at_all_is_said(self):
        empty = Path(self.tmp.name) / "Nothing"
        answers = saved_notes.for_test_pass(SAVED, {**self.environ, "RIMWORLD_SAVES_PATH": str(empty)})
        self.assertEqual((answers.saves, answers.missing), ([], [f"there are no saves in {empty}"]))

    def test_test_pass_reads_them_judges_their_age_and_orders_them_by_tick(self):
        repo = Path(self.tmp.name) / "repo"
        (repo / "config").mkdir(parents=True)
        (repo / "docs").mkdir()
        (repo / "docs" / "tests.md").write_text(
            "| # | What | What passes |\n| --- | --- | --- |\n"
            "| 1 | **Boils** (Widgets 1.1.0) | It boils |\n| 2 | **Burns** (Widgets 1.1.0) | It burns |\n", encoding="utf-8")
        config = {"doc": "docs/tests.md", "game": "rimworld", "versionNames": {"Example Widgets": "Widgets"},
                  "rows": {"1": ["saved.example.boiling"], "2": ["saved.example.burning"]},
                  "order": [{"name": "boiling before burning", "row": "2", "first": "saved.example.boiling",
                             "then": "saved.example.burning"}],
                  "saved": SAVED}
        (repo / "config" / "test-evidence.json").write_text(json.dumps(config), encoding="utf-8")
        out = io.StringIO()
        code = testpass_cli.main(["report", "--root", str(repo), "--seen", str(repo / "none.jsonl"), "--verdicts",
                                  str(repo / "v.jsonl"), "--decisions", str(repo / "d.jsonl"), "--json"],
                                 environ=self.environ, out=out)
        self.assertEqual(code, 0)
        data = json.loads(out.getvalue())["data"]
        rows = {r["id"]: r for r in data["rows"]}
        self.assertEqual(rows["1"]["parts"][0]["state"], "seen")     # boiling ran on 1.1.0, the version the row names
        self.assertEqual(rows["2"]["parts"][0]["state"], "stale")    # burning ran on 1.0.0, older than the row's 1.1.0
        self.assertEqual(rows["2"]["parts"][0]["stale_version"], "1.0.0")
        # burning is the first event its history kept, so its missing boiling may have been trimmed away (1.218.1): not judged.
        self.assertEqual([o["rule"] for o in data["order_problems"]], [])
        self.assertEqual([s["save"] for s in data["saves_read"]], ["Older.rws", "Newer.rws"])
        out = io.StringIO()
        testpass_cli.main(["report", "--root", str(repo), "--seen", str(repo / "none.jsonl"), "--verdicts", str(repo / "v.jsonl"),
                           "--decisions", str(repo / "d.jsonl"), "--no-saves"], environ=self.environ, out=out)
        self.assertIn("left out (--no-saves)", out.getvalue())

    def test_figure_checks_note_each_saves_figures_for_test_pass(self):
        """1.129.0: a save check with a note gives one note per thing in each save, judged by the row's expect."""
        repo = Path(self.tmp.name) / "repo"
        (repo / "config").mkdir(parents=True)
        (repo / "docs").mkdir()
        (repo / "docs" / "tests.md").write_text(
            "| # | What | What passes |\n| --- | --- | --- |\n"
            "| 1 | **Ann shoots** (Widgets 1.1.0) | Level 8 |\n| 2 | **Ann shoots well** (Widgets 1.1.0) | Level 12 |\n",
            encoding="utf-8")
        figure = {"id": "shooting", "title": "Ann's shooting", "source": "save", "select": {"def": "Human", "class": "Pawn"},
                  "read": {"skills": "skills/skills/li[*]/def", "levels": "skills/skills/li[*]/level"},
                  "when": "contains(skills, 'Shooting')",
                  "note": {"key": "check.example.shooting", "mod": "Example Widgets", "figures": {"level": "max(levels)"}}}
        (repo / "config" / "checks.json").write_text(json.dumps({"checks": [figure]}), encoding="utf-8")
        config = {"doc": "docs/tests.md", "game": "rimworld", "versionNames": {"Example Widgets": "Widgets"},
                  "rows": {"1": [{"key": "check.example.shooting", "expect": {"level": "8..10"}}],
                           "2": [{"key": "check.example.shooting", "expect": {"level": ">= 12"}}]},
                  "saved": SAVED}
        (repo / "config" / "test-evidence.json").write_text(json.dumps(config), encoding="utf-8")
        out = io.StringIO()
        code = testpass_cli.main(["report", "--root", str(repo), "--seen", str(repo / "none.jsonl"), "--verdicts",
                                  str(repo / "v.jsonl"), "--decisions", str(repo / "d.jsonl"), "--json"],
                                 environ=self.environ, out=out)
        self.assertEqual(code, 0)
        envelope = json.loads(out.getvalue())
        rows = {r["id"]: r for r in envelope["data"]["rows"]}
        self.assertEqual(rows["1"]["parts"][0]["state"], "expected")    # level 8 in both saves, on 1.1.0
        self.assertEqual(rows["2"]["parts"][0]["state"], "off")         # never 12
        self.assertEqual([s["notes"] for s in envelope["data"]["saves_read"]], [2, 2])    # each save: its new history item and its own figure
        self.assertTrue(any("figures noted by 1 save checks" in line for line in envelope["report"]["lines"]))

    def test_a_broken_check_file_leaves_the_figures_out_and_says_why(self):
        repo = Path(self.tmp.name) / "repo"
        (repo / "config").mkdir(parents=True)
        (repo / "config" / "checks.json").write_text('{"checks": [{"id": "x"}]}', encoding="utf-8")
        figures, problem = testpass_cli.figure_checks(repo, "rimworld")
        self.assertEqual(figures, [])
        self.assertIn("left out", problem)


class Unread(unittest.TestCase):
    """1.354.1: `apply` took back what the saves had shown whenever the saves could not be read (phobos-rimworld, 29 Dec 2026: five
    rows' sentences and one row's acceptance would have gone). The saves are stood in for, so these run without xml-index."""
    SAVED_KEY, LOG_KEY = "saved.example.boiling", "example.log"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "config").mkdir(parents=True)
        (self.repo / "docs").mkdir()
        self.doc = self.repo / "docs" / "tests.md"
        self.doc.write_text("| # | What | What passes |\n| --- | --- | --- |\n"
                            "| 1 | **Boils** (Widgets 1.1.0) | It boils |\n| 2 | **Runs** (Widgets 1.1.0) | It runs |\n"
                            "| 3 | **Boils often** (Widgets 1.1.0) | It boils |\n", encoding="utf-8")
        self.map({"1": [{"key": self.SAVED_KEY, "variant": "once"}], "2": [self.LOG_KEY], "3": [{"key": self.SAVED_KEY, "variant": "often"}]})
        self.log = Path(self.tmp.name) / "seen.jsonl"
        self.log.write_text(json.dumps(self.note(self.LOG_KEY, 1)) + "\n", encoding="utf-8")
        self.saves = [self.note(self.SAVED_KEY, 1, variant="once")] + [self.note(self.SAVED_KEY, 1 + n % 4, variant="often", on=f"Pot{n}") for n in range(12)]
        self.memory = Path(self.tmp.name) / "remembered"
        self.environ = support.isolated_environ(self.tmp.name, PHOBOS_SAVED_NOTES=str(self.memory))
        original = saved_notes.for_test_pass
        self.addCleanup(setattr, saved_notes, "for_test_pass", original)
        saved_notes.for_test_pass = lambda *a, **k: self.answer()

    def map(self, rows):
        (self.repo / "config" / "test-evidence.json").write_text(json.dumps(
            {"doc": "docs/tests.md", "game": "rimworld", "versionNames": {"Example Widgets": "Widgets"}, "rows": rows, "saved": SAVED}),
            encoding="utf-8")

    @staticmethod
    def note(key, day, version="1.1.0", on="Pot1", **more):
        return {"key": key, "time": f"2026-12-{day:02d}T10:00:00Z", "tick": day * 60000, "mod": "Example Widgets", "version": version,
                "detail": "it", "on": on, "source": "save", "save": f"{day}.rws", "list": "history", **more}

    def answer(self, missing=()):
        return testpass_saved.Answers("Saves", [testpass_saved.Answer("A.rws", list(self.saves), [], True)], list(missing))

    def run_it(self, *args):
        out = io.StringIO()
        code = testpass_cli.main([args[0], "--root", str(self.repo), "--seen", str(self.log), "--verdicts", str(self.repo / "v.jsonl"),
                                  "--decisions", str(self.repo / "d.jsonl"), *args[1:]], environ=self.environ, out=out,
                                 now=datetime(2026, 11, 1, tzinfo=timezone.utc))      # remembered from before every note here
        self.assertEqual(code, 0)
        return out.getvalue()

    def written(self):
        self.run_it("apply", "--apply")
        text = self.doc.read_text(encoding="utf-8")
        self.assertEqual((text.count("Seen working by the game"), text.count("Accepted, seen often")), (2, 1))
        return text

    def test_saves_that_could_not_be_read_take_nothing_back(self):
        before = self.written()

        def fails():
            raise RuntimeError("xml-index: cannot move the index into place (os error 32)")
        whole = self.answer
        for how, answer in (("the reading fails", fails),
                            ("no save is left", lambda: testpass_saved.Answers("Saves", [], ["there are no saves in Saves"])),
                            ("one of them cannot be read", lambda: testpass_saved.Answers(
                                "Saves", [testpass_saved.Answer("A.rws", [], [], True)], ["B.rws: in use"]))):
            with self.subTest(how):
                self.answer = answer
                shutil.rmtree(self.memory, ignore_errors=True)       # what was remembered would stand in for them
                said = self.run_it("apply", "--apply")
                self.assertEqual(self.doc.read_text(encoding="utf-8"), before)
                self.assertIn("nothing is taken back", said)
                self.assertIn("2 rows keep a sentence that nothing read stands for: 1, 3.", said)
        with self.subTest("what was remembered cannot be read"):
            self.answer = lambda: testpass_saved.Answers("Saves", [testpass_saved.Answer("A.rws", [], [], True)])
            self.memory.mkdir(parents=True, exist_ok=True)
            for month in list(self.memory.iterdir()) or [testpass_saved.Memory("rimworld", "Saves", self.environ).path("2026-12")]:
                month.write_bytes(b"not a database, though long enough to be taken for one" * 40)
            self.assertIn("What earlier saves showed could not be read", self.run_it("apply", "--apply"))
            self.assertEqual(self.doc.read_text(encoding="utf-8"), before)
            shutil.rmtree(self.memory)
        self.answer = whole
        with self.subTest("--no-saves"):
            self.assertIn("nothing is taken back", self.run_it("apply", "--apply", "--no-saves"))
            self.assertEqual(self.doc.read_text(encoding="utf-8"), before)

    def test_nor_a_notes_file_that_is_gone_while_the_saves_still_answer(self):
        before = self.written()
        self.log.unlink()
        self.assertIn("There is no notes file at", self.run_it("apply", "--apply"))
        self.assertEqual(self.doc.read_text(encoding="utf-8"), before)

    def test_no_row_is_newly_accepted_while_a_fault_may_be_in_what_was_not_read(self):
        whole, self.answer = self.answer, lambda: whole(["B.rws: in use"])
        said = json.loads(self.run_it("apply", "--apply", "--json"))["data"]
        self.assertEqual((said["unread"], said["held"]),
                         (["The saves' histories could not all be read (B.rws: in use)."], {"back": [], "accepted": ["3"]}))
        text = self.doc.read_text(encoding="utf-8")
        self.assertEqual((text.count("Seen working by the game"), text.count("Accepted")), (3, 0))
        self.answer = whole                                      # read again whole: now it is accepted
        self.run_it("apply", "--apply")
        self.assertIn("Accepted, seen often", self.doc.read_text(encoding="utf-8"))

    def test_the_owners_word_is_written_all_the_same(self):
        self.written()
        self.answer = lambda: testpass_saved.Answers("Saves", [], ["there are no saves in Saves"])
        self.run_it("apply", "--apply", "--verdict", "1:passed", "--verdict", "3:taken-back:it never boiled")
        text = self.doc.read_text(encoding="utf-8")
        self.assertIn("**Passed: the owner", text)
        self.assertIn("**Taken back: the owner", text)
        self.assertNotIn("Accepted, seen often", text)

    def test_with_everything_read_a_sentence_no_note_stands_for_still_goes(self):
        self.written()
        self.map({"1": [{"key": self.SAVED_KEY, "variant": "never"}], "2": [self.LOG_KEY], "3": [{"key": self.SAVED_KEY, "variant": "often"}]})
        said = json.loads(self.run_it("apply", "--apply", "--json"))["data"]
        self.assertEqual((said["unread"], said["held"]), ([], {"back": [], "accepted": []}))
        self.assertEqual(self.doc.read_text(encoding="utf-8").count("Seen working by the game"), 1)


class NotesFromObjects(unittest.TestCase):
    def test_a_note_object_keeps_its_tick_and_source(self):
        found = testpass.note_from({"key": "k", "time": "2026-11-25T00:00:00Z", "tick": 5, "source": "save"})
        self.assertEqual((found.tick, found.source), (5, "save"))
        self.assertIsNone(testpass.note_from({"key": "k"}))
        self.assertIsNone(testpass.note_from({"key": "k", "time": "t", "tick": True}).tick)


if __name__ == "__main__":
    unittest.main()
