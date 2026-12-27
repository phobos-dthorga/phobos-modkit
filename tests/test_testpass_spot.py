"""1.334.0: the owner's spot check on accepted test rows (phobos-rimworld's slice ta-s5). Every file and note here is made up."""
from datetime import datetime, timezone
import io
import json
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import testpass, testpass_cli, testpass_spot
from test_testpass import CONFIG, Repo
from test_testpass_accept import NAMES, claimed, row_of, runs

NOW = datetime(2026, 12, 24, 9, tzinfo=timezone.utc)      # a Thursday, in week 52


def answer(row, word, time="2026-12-23T08:00:00Z", way="often", **more):
    return json.dumps({"format": 1, "time": time, "row": row, "verdict": word, "note": "", "spot": way, **more})


def config(rows, **more):
    return dict(CONFIG, versionNames=NAMES, rows=rows, **more)


BOTH = config({"1": ["stack"], "4": ["stack"], "P1": ["other"]}, shared={"stack": "two rows on purpose"})


class Case(unittest.TestCase):
    def repo(self, notes, verdicts=(), given=BOTH):
        repo = Repo(seen=notes, verdicts=verdicts, config=given)
        self.addCleanup(repo.close)
        return repo

    def way(self, repo, number):
        return repo.evidence().standing[row_of(repo, number).line]


class TheDraw(Case):
    def draw(self, repo, now=NOW):
        return testpass_spot.draw(repo.evidence(), now)

    def test_a_few_accepted_rows_and_the_same_ones_all_week(self):
        repo = self.repo(runs("stack") + runs("other"), given={**BOTH, "spotCheck": {"week": 2}})
        week, rows, done = self.draw(repo)
        self.assertEqual(("2026-W52", 2, 0), (week, len(rows), done))
        self.assertEqual(rows, self.draw(repo, datetime(2026, 12, 21, 1, tzinfo=timezone.utc))[1])
        self.assertTrue(set(rows) <= {"1", "4", "P1"})

    def test_an_answered_row_counts_for_its_week_and_is_never_drawn_again(self):
        repo = self.repo(runs("stack") + runs("other"), [answer("1", "passed")])
        self.assertEqual((["4", "P1"], 1), (sorted(self.draw(repo)[1]), self.draw(repo)[2]))
        later = self.draw(repo, datetime(2027, 1, 5, tzinfo=timezone.utc))
        self.assertEqual((["4", "P1"], 0), (sorted(later[1]), later[2]))

    def test_a_row_that_is_not_accepted_is_never_drawn(self):
        self.assertEqual([], self.draw(self.repo(runs("stack", count=2)))[1])

    def test_a_row_left_for_a_look_is_not_drawn(self):
        parts = {"it moves": {"proof": "result", "evidence": ["stack"]}, "it looks right": {"owner": "look"}}
        repo = self.repo(runs("stack"), given=claimed(parts))
        found = self.way(repo, "1")
        self.assertEqual(("proof", {"it looks right": "look"}, {"it looks right": "look"}), (found.way, found.but_for, found.owner))
        self.assertEqual([], self.draw(repo)[1])


    def test_a_row_whose_wording_alone_is_left_is_drawn(self):
        parts = {"it moves": {"proof": "result", "evidence": ["stack"]}, "it reads well": {"owner": "words"}}
        repo = self.repo(runs("stack"), given=claimed(parts, checked=False))
        self.assertEqual("often", self.way(repo, "1").way)
        self.assertEqual(["1"], self.draw(repo)[1])


class ANo(Case):
    def test_it_takes_back_every_row_accepted_on_the_same_note(self):
        repo = self.repo(runs("stack") + runs("other"), [answer("1", "taken-back")])
        self.assertTrue(self.way(repo, "1").by_owner)
        other = self.way(repo, "4")
        self.assertEqual(("", True), (other.way, other.taken_back))
        self.assertIn("no to row 1 in the spot check", other.faults[0].text)
        self.assertEqual("often", self.way(repo, "P1").way, "accepted on a note of its own")

    def test_a_version_first_seen_after_it_answers_it_for_the_others(self):
        repo = self.repo(runs("stack") + runs("stack", version="0.119.0", first=24, days=4), [answer("1", "taken-back")])
        self.assertEqual("often", self.way(repo, "4").way)
        self.assertEqual("", self.way(repo, "1").way, "it waits for the owner's own word")

    def test_taking_the_no_back_undoes_it(self):
        repo = self.repo(runs("stack"), [answer("1", "taken-back"), answer("1", "cleared", "2026-12-23T09:00:00Z")])
        self.assertEqual(["often", "often"], [self.way(repo, n).way for n in ("1", "4")])

    def test_taking_a_row_back_outside_the_spot_check_touches_no_other(self):
        repo = self.repo(runs("stack"), [json.dumps({"time": "2026-12-23T08:00:00Z", "row": "1", "verdict": "taken-back"})])
        self.assertEqual("often", self.way(repo, "4").way)


class TheStop(Case):
    # Answers on rows of an older list: their numbers need not be in this one.
    NOES = [answer(f"9{n}", "taken-back" if n < 3 else "passed", f"2026-12-{10 + n}T08:00:00Z") for n in range(5)]

    def test_three_noes_stop_the_weaker_way(self):
        repo = self.repo(runs("stack"), self.NOES)
        found = self.way(repo, "1")
        self.assertEqual("", found.way)
        self.assertIn("spot check stopped this way: 3 no among the last 5", found.short["often"][0])
        self.assertIn("No more rows are accepted as seen often", repo.run("report")[1])

    def test_two_do_not_nor_noes_on_proven_rows(self):
        self.assertEqual("often", self.way(self.repo(runs("stack"), self.NOES[1:]), "1").way)
        proven = [line.replace('"often"', '"proof"') for line in self.NOES]
        self.assertEqual("often", self.way(self.repo(runs("stack"), proven), "1").way)

    def test_only_the_last_answers_count(self):
        after = [answer(f"8{n}", "passed", f"2026-12-20T{n:02d}:00:00Z") for n in range(10)]
        self.assertEqual("often", self.way(self.repo(runs("stack"), self.NOES + after), "1").way)

    def test_a_row_accepted_before_stays_so(self):
        repo = self.repo(runs("stack"))
        repo.run("apply", "--apply")
        repo.verdicts.write_text("\n".join(self.NOES) + "\n", encoding="utf-8")
        self.assertEqual("often", self.way(repo, "1").way)

    def test_the_owners_answer_starts_the_count_afresh(self):
        repo = self.repo(runs("stack"), self.NOES, {**BOTH, "spotCheck": {"since": "2026-12-24"}})
        self.assertEqual("often", self.way(repo, "1").way)

    def test_a_badly_written_rule_is_refused(self):
        for bad in ([], {"week": 0}, {"weeks": 3}, {"since": "soon"}, {"since": 3}):
            with self.assertRaises(testpass.TestPassError):
                testpass_spot.parse_spot({"spotCheck": bad})


class ForAProgram(Case):
    def test_the_report_gives_this_weeks_rows(self):
        repo, out = self.repo(runs("stack")), io.StringIO()
        testpass_cli.main(["report", "--root", str(repo.root), "--seen", str(repo.seen), "--verdicts", str(repo.verdicts), "--json"],
                          environ={}, out=out, now=NOW)
        data = json.loads(out.getvalue())["data"]
        self.assertEqual(["1", "4"], sorted(data["spot_check"]["rows"]))
        self.assertEqual((3, 0, False), tuple(data["spot_check"][k] for k in ("a_week", "answered", "stopped")))
        self.assertEqual({}, next(r for r in data["rows"] if r["id"] == "1")["standing"]["owner"])


if __name__ == "__main__":
    unittest.main()
