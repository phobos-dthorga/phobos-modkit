"""1.315.0: a test row accepted without the owner's word, by proof or as seen often, and taken back by a fault (phobos-rimworld's
slice ta-s2). Every file and note here is made up."""
import json
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import testpass, testpass_accept, testpass_cli
from test_testpass import CONFIG, Repo, verdict

MOD = "D'thorga Framework"
NAMES = {MOD: "Framework"}
WATCH = {"errors": "mod.error", "sessions": "mod.session"}


def seen(key, day, version="0.118.0", values=None, on="Thing1", **more):
    line = {"format": 1, "time": f"2026-12-{day:02d}T10:00:00Z", "key": key, "mod": MOD, "version": version, "detail": "it", "on": on, **more}
    if values is not None:
        line["values"] = values
    return json.dumps(line)


def runs(key, count=12, version="0.118.0", first=1, days=4, **more):
    return [seen(key, first + n % days, version, on=f"Thing{n % 3}", **more) for n in range(count)]


def row_of(repo, number="1"):
    return next(r for r in testpass.parse_rows(repo.doc()) if r.id == number)


def claimed(parts, number="1", checked=True, read="Session A", by="Session B"):
    """A map giving row <number> these claims, read and checked against the test list's words."""
    repo = Repo()
    try:
        row = row_of(repo, number)
        entry = {"claims": testpass_accept.fingerprint(row), "read": read, "parts": parts}
        if checked:
            entry["checked"] = {"by": by, "as": testpass_accept.agreed(row, parts)}
    finally:
        repo.close()
    return dict(CONFIG, versionNames=NAMES, watch=WATCH, rows={number: entry})


LOST = {"nothing is lost": {"proof": "figure", "evidence": [{"key": "stack", "must": {"lost": "= 0"}}]}}


class Case(unittest.TestCase):
    def repo(self, notes, config=None, verdicts=()):
        repo = Repo(seen=notes, verdicts=verdicts, config=config or dict(CONFIG, versionNames=NAMES))
        self.addCleanup(repo.close)
        return repo

    def standing(self, notes, config=None, verdicts=(), number="1", methods=None):
        repo = self.repo(notes, config, verdicts)
        evidence = testpass.gather(repo.root, [repo.seen], [repo.verdicts], methods=methods)
        return evidence.standing.get(row_of(repo, number).line)


class SeenOften(Case):
    def test_a_row_seen_often_with_no_fault_is_accepted_and_never_passed(self):
        repo = self.repo(runs("vehicles.track-thrown"))
        evidence = repo.evidence()
        row = row_of(repo)
        self.assertEqual(evidence.accepted(row).way, "often")
        self.assertFalse(evidence.waits(row))
        text = evidence.pending(row)
        self.assertEqual(text, "**Accepted, seen often, 4 Dec 2026 (D'thorga Framework 0.118.0): 12 notes, 4 days, no fault noted.**")
        repo.run("apply", "--apply")
        row = row_of(repo)
        self.assertIn(text, row.cells[-1])
        self.assertNotIn(row.status, ("passed", "partial"))
        _, again = repo.run("apply")
        self.assertIn("Nothing to write", again)

    def test_its_sentence_changes_neither_its_versions_nor_its_fingerprint(self):
        repo = self.repo(runs("vehicles.track-thrown"))
        before = testpass_accept.fingerprint(row_of(repo)), testpass.row_versions(row_of(repo), {MOD: "D'thorga Framework"})
        repo.run("apply", "--apply")
        self.assertEqual(before, (testpass_accept.fingerprint(row_of(repo)), testpass.row_versions(row_of(repo), {MOD: "D'thorga Framework"})))

    def test_the_bracket_after_a_title_is_in_the_fingerprint(self):
        # "the owner's card" between a title's closing marks and a bold word took the bracket out of the words read (until 1.353.1).
        title = "**Fault signs** (Framework 0.785.0; the owner's card; now **Building effects**)"
        row, later = (testpass.Row("9", "", ["#", "What", "What passes"], ["9", words, "It smokes"], 0)
                      for words in (title, title.replace("0.785.0", "0.786.0")))
        self.assertEqual(testpass_accept.words_of(row), title + "\nIt smokes")
        self.assertNotEqual(testpass_accept.fingerprint(row), testpass_accept.fingerprint(later))

    def test_a_row_asking_for_a_look_waits(self):
        self.assertIsNone(testpass_accept.LOOK.search("The tank stops"))
        for words in ("The picture is right", "You hear it", "with its flame", "say if it reads oddly", "you see it"):
            self.assertIsNotNone(testpass_accept.LOOK.search(words), words)
        repo = self.repo(runs("harrier.sortie"))
        doc = repo.root / "docs" / "test-pass.md"
        doc.write_text(repo.doc().replace("It flies |", "It looks right |"), encoding="utf-8")
        evidence = repo.evidence()
        found = evidence.standing[row_of(repo, "P1").line]
        self.assertEqual(found.way, "")
        self.assertIn("eyes or ears", found.short["often"][0])
        self.assertTrue(evidence.waits(row_of(repo, "P1")))

    def test_the_owners_word_stands_over_it(self):
        for given in ("passed", "failed", "partial"):
            self.assertIsNone(self.standing(runs("vehicles.track-thrown"), verdicts=[verdict("1", given, "2026-12-05T10:00:00Z")]), given)
        config = dict(CONFIG, rows={"3": ["lights"]})                       # row 3 holds the owner's word on a part of it
        self.assertIsNone(self.standing(runs("lights"), config, number="3"))

    def test_the_owner_takes_a_row_back(self):
        notes = runs("vehicles.track-thrown")
        found = self.standing(notes, verdicts=[verdict("1", "taken-back", "2026-12-05T10:00:00Z")])
        self.assertEqual((found.way, found.by_owner), ("", True))
        repo = self.repo(notes)
        repo.run("apply", "--apply")
        code, _ = repo.run("apply", "--verdict", "1:taken-back:it never stopped", "--apply")
        self.assertEqual(code, 0)
        cell = row_of(repo).cells[-1]
        self.assertIn("**Taken back: the owner", cell)
        self.assertNotIn("Accepted", cell)
        self.assertIsNone(repo.evidence().accepted(row_of(repo)))           # said in conversation, it is kept by the test list alone
        verdicts, bad = testpass.read_verdicts([self.repo([], verdicts=[verdict("1", "taken-back", "2026-12-05")]).verdicts])
        self.assertEqual((verdicts, bad), ({}, 0))


class ButForItsWords(Case):
    """1.338.0 (slice ta-s11): the owner's card ta-often-words, "Accept them but for their words"."""
    READS = {"it moves": {"proof": "result", "evidence": ["stack"]}, "it reads well": {"owner": "words"}}

    def test_wording_alone_is_kept_as_what_is_left(self):
        repo = self.repo(runs("stack"), claimed(self.READS, checked=False))
        evidence, row = repo.evidence(), row_of(repo)
        found = evidence.accepted(row)
        self.assertEqual((found.way, found.but_for, found.looks), ("often", {"it reads well": "words"}, {}))
        self.assertFalse(evidence.waits(row))
        self.assertIn("12 notes, 4 days, no fault noted; its words left for the owner.**", evidence.pending(row))
        repo.run("apply", "--apply")
        self.assertIn("Nothing to write", repo.run("apply")[1])
        data = json.loads(repo.run("report", "--json")[1])["data"]
        self.assertEqual((data["accepted"]["often"], data["accepted"]["for_a_look"], data["accepted"]["for_words"]), (1, 0, 1))

    def test_by_proof_it_leaves_the_list_too(self):
        repo = self.repo(runs("stack", values={"lost": 0}), claimed({**LOST, "it reads well": {"owner": "words"}}))
        evidence = repo.evidence()
        self.assertEqual(evidence.accepted(row_of(repo)).way, "proof")
        self.assertFalse(evidence.waits(row_of(repo)))

    def test_a_look_a_sound_or_a_feel_still_stops_it(self):
        for kind in ("look", "sound", "feel"):
            with self.subTest(kind=kind):
                found = self.standing(runs("stack"), claimed({**self.READS, "more": {"owner": kind}}, checked=False))
                self.assertEqual((found.way, found.but_for, found.short["often"]), ("", {}, [f"asks for your own {kind}"]))

    def test_words_changed_since_they_were_read_still_stop_it(self):
        config = claimed(self.READS)
        config["rows"]["1"]["claims"] = "0000000000"
        self.assertEqual(self.standing(runs("stack"), config).way, "")

    def test_a_row_nobody_has_read_is_held_by_the_word_search(self):
        repo = self.repo(runs("harrier.sortie"))
        doc = repo.root / "docs" / "test-pass.md"
        doc.write_text(repo.doc().replace("It flies |", "The letter is readable |"), encoding="utf-8")
        self.assertEqual(repo.evidence().standing[row_of(repo, "P1").line].way, "")

    def test_a_fault_takes_it_back(self):
        found = self.standing(runs("stack") + [seen("stack", 5, failed=True)], claimed(self.READS))
        self.assertEqual((found.way, found.taken_back), ("", True))

    def test_the_sentence_is_written_again_when_what_is_left_changes(self):
        repo = self.repo(runs("stack"), claimed({"it moves": self.READS["it moves"]}, checked=False))
        repo.run("apply", "--apply")
        cell = row_of(repo).cells[-1]
        self.assertNotIn("left for the owner", cell)
        found = repo.evidence().accepted(row_of(repo))
        self.assertTrue(found.written_in(cell))
        found.but_for = {"it reads well": "words"}
        self.assertFalse(found.written_in(cell))
        self.assertTrue(found.written_in(testpass.ACCEPTED_MARK.sub(" " + found.text(), cell)))


class ByProof(Case):
    def test_claims_read_checked_and_shown_are_accepted_by_proof(self):
        found = self.standing(runs("stack", values={"lost": 0}), claimed(LOST))
        self.assertEqual((found.way, found.claims), ("proof", 1), found.short)
        self.assertIn("**Accepted by proof, 4 Dec 2026 (D'thorga Framework 0.118.0): 1 of 1 claims; 12 notes, 4 days.**", found.text())

    def test_the_one_who_wrote_the_claims_never_confirms_them(self):
        notes = runs("stack", values={"lost": 0})
        for config in (claimed(LOST, checked=False), claimed(LOST, by="Session A")):
            found = self.standing(notes, config)
            self.assertEqual(found.way, "often")
            self.assertEqual(found.state, "unchecked")

    def test_changed_words_wait_to_be_read_again(self):
        config = claimed(LOST)
        config["rows"]["1"]["claims"] = "0000000000"
        found = self.standing(runs("stack", values={"lost": 0}), config)
        self.assertEqual((found.way, found.state), ("", "changed"))

    def test_changed_evidence_undoes_the_second_readers_word(self):
        config = claimed(LOST)
        config["rows"]["1"]["parts"] = {"nothing is lost": {"proof": "figure", "evidence": [{"key": "stack", "must": {"lost": "<= 5"}}]}}
        self.assertEqual(self.standing(runs("stack", values={"lost": 0}), config).state, "unchecked")

    def test_each_claim_needs_its_own_showings(self):
        parts = {**LOST, "one is worn": {"proof": "result", "evidence": ["worn"]}}
        notes = runs("stack", values={"lost": 0}) + [seen("worn", 1), seen("worn", 1)]
        found = self.standing(notes, claimed(parts))
        self.assertEqual(found.way, "often")
        self.assertEqual(found.short["proof"], ["one is worn: shown 2 of 3 times, on 1 of 2 days"])

    def test_a_look_is_left_for_the_owner(self):
        parts = {**LOST, "it sits level": {"owner": "look"}}
        repo = self.repo(runs("stack", values={"lost": 0}), claimed(parts))
        evidence, row = repo.evidence(), row_of(repo)
        self.assertEqual(evidence.accepted(row).but_for, {"it sits level": "look"})
        self.assertTrue(evidence.waits(row))
        self.assertIn("its look left for the owner", evidence.pending(row))
        few = self.standing(runs("stack", values={"lost": 0}), claimed(parts, checked=False))
        self.assertEqual(few.way, "")                                       # never as seen often: a look is asked for

    def test_a_claim_nothing_shows_yet_keeps_it_from_proof(self):
        found = self.standing(runs("stack", values={"lost": 0}), claimed({**LOST, "a sleeper wakes": {"needs": "a note as they wake"}}))
        self.assertEqual(found.way, "often")
        self.assertIn("a sleeper wakes: nothing shows it yet", found.short["proof"])

    def test_nothing_red_needs_sessions_that_watched(self):
        parts = {**LOST, "nothing red": {"proof": "clean"}}
        notes = runs("stack", values={"lost": 0})
        self.assertIn("0 of 3 sessions", self.standing(notes, claimed(parts)).short["proof"][0])
        starts = [seen("mod.session", day, on="") for day in (1, 2, 3)]
        self.assertEqual(self.standing(notes + starts, claimed(parts)).way, "proof")


class Faults(Case):
    """TA7: a proof must be able to fail. Each kind of fault, fed to the tool, takes the row back; only a newer version answers it."""

    def back(self, bad, config, good, **more):
        found = self.standing(good + bad, config, **more)
        self.assertEqual((found.way, found.taken_back), ("", True), found.short)
        return found

    def test_every_form_of_must_can_fail(self):
        for bound, held, missed in (("= 0", 0, 1), (">= 3", 3, 2), ("> 0", 1, 0), ("<= 5", 5, 6), ("< 5", 4, 5), ("0.9..1", 1, 0.5)):
            parts = {"holds": {"proof": "figure", "evidence": [{"key": "stack", "must": {"n": bound}}]}}
            with self.subTest(bound=bound):
                good = runs("stack", values={"n": held})
                self.assertEqual(self.standing(good, claimed(parts)).way, "proof")
                found = self.back([seen("stack", 5, values={"n": missed})], claimed(parts), good)
                self.assertEqual(found.faults[-1].kind, "figure")

    def test_only_a_newer_version_answers_a_fault(self):
        config, good = claimed(LOST), runs("stack", values={"lost": 0})
        bad = [seen("stack", 5, values={"lost": 1})]
        self.back(bad + runs("stack", first=6, values={"lost": 0}), config, good)              # the same version, afterwards: no
        few = self.back(bad + runs("stack", 2, "0.119.0", first=6, values={"lost": 0}), config, good)
        self.assertIn("2 of 10 notes", few.short["proof"])
        found = self.standing(good + bad + runs("stack", version="0.119.0", first=6, values={"lost": 0}), config)
        self.assertEqual((found.way, found.steady.notes, found.version), ("proof", 12, "0.119.0"))

    def test_a_fault_older_than_the_row_is_nothing(self):
        found = self.standing([seen("stack", 1, "0.114.0", {"lost": 1})] + runs("stack", values={"lost": 0}), claimed(LOST))
        self.assertEqual((found.way, found.faults), ("proof", []))

    def test_expect_picks_the_notes_and_a_missing_figure_shows_nothing(self):
        item = testpass.parse_item({"key": "gain", "expect": {"stages": "> 0"}, "must": {"dB": ">= 10"}})
        said = {name: item.judge(testpass.note_from(json.loads(seen("gain", 1, values=values)))) for name, values in
                {"another case": {"stages": 0, "dB": 0}, "good": {"stages": 1, "dB": 12}, "fault": {"stages": 1, "dB": 3},
                 "no figure": {"stages": 1}}.items()}
        self.assertEqual(said, {"another case": "off", "good": "good", "fault": "fault", "no figure": "off"})

    def test_a_note_saying_it_failed_takes_back_a_row_seen_often(self):
        config = dict(CONFIG, versionNames=NAMES)
        found = self.back([seen("vehicles.track-thrown", 5, failed=True)], config, runs("vehicles.track-thrown"))
        self.assertEqual(found.faults[-1].kind, "failed")

    def test_a_broken_order_rule(self):
        config = dict(CONFIG, versionNames=NAMES, rows={"1": ["then"]},
                      order=[{"name": "warned first", "row": "1", "first": "warn", "then": "then"}])
        good = [note for n in range(12) for note in (seen("warn", 1 + n % 4, on=f"T{n}"), seen("then", 1 + n % 4, on=f"T{n}"))]
        self.assertEqual(self.standing(good, config).way, "often")
        self.assertEqual(self.back([seen("then", 5, on="T99")], config, good).faults[-1].kind, "order")
        fixed = [seen(key, 6 + n % 4, "0.119.0", on=f"U{n}") for n in range(12) for key in ("warn", "then")]
        self.assertEqual(self.standing(good + [seen("then", 5, on="T99")] + fixed, config).way, "often")

    def test_an_error_of_our_own_finds_the_row_it_came_through(self):
        config = dict(CONFIG, versionNames=NAMES, watch=WATCH)
        good = runs("vehicles.track-thrown")
        error = seen("mod.error", 5, on="Tracks.Mend", through=["Tracks.Mend", "Tracks.Throw"])
        asked = []

        def methods():
            asked.append(1)
            return {"Tracks.Throw": {"1"}}
        self.assertEqual(self.back([error], config, good, methods=methods).faults[-1].kind, "error")
        self.assertEqual(self.standing(good, config, methods=methods).way, "often")
        self.assertEqual(len(asked), 1)                                     # the code is read only when there is an error
        repo = self.repo(good + [error], config)
        evidence = testpass.gather(repo.root, [repo.seen], [repo.verdicts], methods=dict)
        self.assertEqual([e.method for e in evidence.errors], ["Tracks.Mend"])    # fits no row: listed, and takes nothing back
        self.assertEqual(evidence.accepted(row_of(repo)).way, "often")
        self.assertEqual(evidence.unmapped, [])

    def test_a_save_checks_finding_stands_until_a_version_that_began_after_it(self):
        config, good = dict(CONFIG, versionNames=NAMES), runs("vehicles.track-thrown")
        finding = {"key": "check.beyond", "row": "1", "failed": True, "time": "2026-12-05T10:00:00Z", "detail": "a truck: 975 steel"}
        for notes, way in ((good, ""), (good + runs("vehicles.track-thrown", version="0.119.0", first=6), "often")):
            repo = self.repo(notes, config)
            evidence = testpass.gather(repo.root, [repo.seen], [repo.verdicts], extra_notes=[finding])
            found = evidence.standing[row_of(repo).line]
            self.assertEqual((found.way, found.taken_back, evidence.unmapped), (way, not way, []))

    def test_another_mods_notes_never_answer_for_the_one_that_failed(self):
        config = dict(CONFIG, versionNames=NAMES, rows={"1": ["vehicles.track-thrown", "other"]})
        other = [seen("other", 6 + n % 4, "9.0.0", on=f"T{n}", mod="Other Mod") for n in range(12)]
        self.back([seen("vehicles.track-thrown", 5, failed=True)] + other, config, runs("vehicles.track-thrown"))

    def test_notes_under_a_mods_former_name_do_not_outlive_its_fault(self):
        config, bad = dict(CONFIG, versionNames=NAMES), [seen("vehicles.track-thrown", 5, failed=True)]
        former = runs("vehicles.track-thrown", mod="Old Name", version="0.90.0")
        few = runs("vehicles.track-thrown", 2, "0.119.0", first=6)
        self.assertIn("2 of 10 notes", self.back(bad + few, config, former).short["often"])

    def test_the_list_says_so_and_its_sentence_goes(self):
        good = runs("vehicles.track-thrown")
        repo = self.repo(good)
        repo.run("apply", "--apply")
        self.assertEqual(repo.run("brief", "--taken-back"), (0, ""))
        repo.seen.write_text("\n".join(good + [seen("vehicles.track-thrown", 5, failed=True)]) + "\n", encoding="utf-8")
        code, text = repo.run("report")
        self.assertEqual(code, 0)
        self.assertLess(text.index("## Taken back by a fault"), text.index("## Still waiting"))
        self.assertIn("taken back by a fault: 1", repo.run("brief", "--taken-back")[1])
        repo.run("apply", "--apply")
        self.assertNotIn("Accepted", repo.doc())
        _, text = repo.run("report", "--json")
        data = json.loads(text)["data"]
        self.assertEqual(data["accepted"], {"proof": 0, "often": 0, "for_a_look": 0, "for_words": 0, "taken_back": 1, "by_owner": 0})


class TheMap(Case):
    def test_a_badly_written_claim_is_refused(self):
        good = {"claims": "x", "parts": LOST}
        self.assertEqual(testpass.parse_claims("1", good).parts, LOST)
        for parts in ({"a": {"proof": "figure", "evidence": ["k"]}}, {"a": {"proof": "hope", "evidence": ["k"]}}, {"a": {"owner": "smell"}},
                      {"a": {"needs": ""}}, {"a": {"proof": "result", "evidence": []}}, {"a": {"proof": "result"}}):
            with self.subTest(parts=parts), self.assertRaises(testpass.TestPassError):
                testpass.parse_parts("1", dict(good, parts=parts))
                testpass.parse_claims("1", dict(good, parts=parts))
        for entry in ({"parts": {"a": {"owner": "look"}}}, {"parts": LOST, "more": 1}):
            with self.assertRaises(testpass.TestPassError):
                testpass.parse_parts("1", entry)
        with self.assertRaises(testpass.TestPassError):                     # a part with claims beside it says how it is settled
            testpass.parse_claims("1", {"claims": "x", "parts": {"a": ["k"]}})
        for config in ({"watch": {"moods": "k"}}, {"claimShown": {"notes": 0}}):
            with self.assertRaises(testpass.TestPassError):
                testpass_accept.parse_watch(config) and testpass_accept.parse_shown(config)
                testpass_accept.parse_shown(config)

    def test_new_rows_come_with_their_claims(self):
        config = claimed(LOST)
        rows = testpass.parse_rows(self.repo([]).doc())
        self.assertEqual(testpass_accept.new_row_problems(config, rows), [])
        found = testpass_accept.new_row_problems(dict(config, claimsFrom=1), rows)
        self.assertEqual([problem.split()[1].rstrip(":") for problem in found], ["2", "3", "4"])
        config["rows"]["1"]["claims"] = "0000000000"
        self.assertIn(testpass_accept.fingerprint(rows[0]), testpass_accept.new_row_problems(dict(config, claimsFrom=1), rows)[0])
        needs = claimed({**LOST, "more": {"needs": "a note"}})
        self.assertIn("nothing shows more", testpass_accept.new_row_problems(dict(needs, claimsFrom=1), rows)[0])

    def test_claims_prints_the_fingerprints(self):
        repo = self.repo([], claimed(LOST, checked=False))
        import io
        out = io.StringIO()
        self.assertEqual(testpass_cli.main(["claims", "--root", str(repo.root), "--rows", "1,99", "--json"], environ={}, out=out), 0)
        data = json.loads(out.getvalue())["data"]
        self.assertEqual((data["rows"][0]["state"], data["missing"]), ("unchecked", ["99"]))
        self.assertEqual(data["rows"][0]["checked_as"], testpass_accept.agreed(row_of(repo), LOST))


if __name__ == "__main__":
    unittest.main()
