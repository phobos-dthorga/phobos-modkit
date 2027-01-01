"""next-work: what can be started now, in which groups, and why the rest is held back. The rules are those of phobos-companion's drawing of its What
next page, and so are the three thousand random evenings. Synthetic lists, queues, sessions and claims only."""
import io
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import agent_programs, claims, design_progress as dp, design_queue, next_work, sessions_report
from test_design_plan import Base, Repo, one, project

RUNNING, NOT_RUNNING = agent_programs.RUNNING, agent_programs.NOT_RUNNING


def piece(sid, *files, project="ab", **more):
    return {"repository": "repo", "project": project, "projectTitle": project, "id": sid, "name": f"Slice {sid}", "go": {"date": "2026-12-19", "words": "Go"},
            "touches": [{"repository": None, "path": f, "record": False} for f in files], "waitingPieces": [], **more}


def plan(*slices, after=(), held=()):
    return {"slices": list(slices), "after": list(after), "heldBack": list(held)}


def at_work(name, *files, state=RUNNING, **more):
    """The sessions' report with one session that has claimed these."""
    return {"sessions": [{"id": f"s-{name}", "name": name, "typed": [name], "state": state, "doing": sessions_report.WORKING, "since": None, **more}],
            "claims": [{"what": f, "by": name, "session": {"id": f"s-{name}"}, "state": state, "hours": 1} for f in files], "landings": []}


NOBODY = {"sessions": [], "claims": [], "landings": []}


def handoff(sid, taken=None, **more):
    return {"format": 1, "id": f"20270101-080000-{sid}", "repository": "repo", "listRepository": "repo", "slice": sid, "name": sid, "queued": "2027-01-01T08:00:00+00:00",
            "queuedBy": "me", "taken": taken, **more}


class Sorting(unittest.TestCase):
    def sort(self, told, marks=None, shown=NOBODY, queue=(), **more):
        return next_work.arrange(told, {f"repo {k}": v for k, v in (marks or {}).items()}, shown, list(queue), **more)

    def waves(self, found):
        return {g["id"]: g["wave"] for g in found["groups"]}

    def test_slices_of_one_project_that_change_the_same_files_are_one_group_and_say_which_file(self):
        told = plan(piece("ab-s1", "src/a/"), piece("ab-s2", "docs/x.md"), piece("ab-s3", "src/a/b.py"), piece("cd-s1", "src/a/c.py", project="cd"))
        found = self.sort(told)
        self.assertEqual({"ab-s1+ab-s3": 1, "ab-s2": 1, "cd-s1": 2}, self.waves(found))
        self.assertEqual(["src/a/b.py"], found["groups"][0]["joinedBy"])
        self.assertEqual([{"kind": "group", "name": "Slice ab-s1", "id": "ab-s1", "file": "src/a/c.py"}], found["groups"][-1]["comesAfter"])
        self.assertEqual({"ab-s1": 1, "ab-s2": 1, "ab-s3": 2, "cd-s1": 2}, self.waves(self.sort(told, groups=False)))

    def test_slices_joined_through_a_third_are_one_group_in_the_lists_order(self):
        found = self.sort(plan(piece("ab-s1", "a.py"), piece("ab-s2", "b.py"), piece("ab-s3", "a.py", "b.py")))
        self.assertEqual(["ab-s1+ab-s2+ab-s3"], list(self.waves(found)))
        self.assertEqual(["b.py", "a.py"], found["groups"][0]["joinedBy"])

    def test_a_running_session_s_file_puts_a_group_after_it_and_one_that_may_not_run_only_says_so(self):
        told = plan(piece("ab-s1", "src/a/"), piece("ab-s2", "src/b/"))
        found = self.sort(told, shown=at_work("Busy", "repo src/a/x.py", "repo docs/y.md", "src/b/"))["groups"]
        self.assertEqual([(2, ["repo src/a/x.py"]), (2, ["src/b/"])], [(g["wave"], [c["file"] for c in g["comesAfter"]]) for g in found])
        self.assertEqual("Busy", found[0]["comesAfter"][0]["name"])
        found = self.sort(told, shown=at_work("Gone", "repo src/a/x.py", state=NOT_RUNNING))["groups"]
        self.assertEqual([(1, [], ["Gone"]), (1, [], [])], [(g["wave"], g["comesAfter"], [c["name"] for c in g["alsoHeld"]]) for g in found])
        self.assertEqual(1, self.sort(told, shown=at_work("Busy", "other src/a/x.py"))["groups"][0]["wave"])     # the same path of another repository

    def test_a_list_or_a_version_somebody_claimed_moves_nothing(self):
        found = self.sort(plan(piece("ab-s1", "src/a/")), shown=at_work("Busy", "repo config/designs/ab.json", "repo 1.2.0", "repo test rows 4 to 9"))
        self.assertEqual((1, []), (found["groups"][0]["wave"], found["groups"][0]["alsoHeld"]))

    def test_what_the_person_put_first_is_first_the_newest_on_top_and_takes_the_first_turn(self):
        told = plan(piece("ab-s1", "a"), piece("cd-s1", "a", project="cd"), piece("ef-s1", "e", project="ef"))
        found = self.sort(told, {"ef-s1": {"first": "2027-01-01T08:00:00"}, "cd-s1": {"first": "2027-01-01T09:00:00"}})
        self.assertEqual([("cd-s1", 1, True), ("ef-s1", 1, True), ("ab-s1", 2, False)], [(g["id"], g["wave"], g["first"]) for g in found["groups"]])

    def test_a_slice_with_no_files_is_unknown_until_the_person_names_them(self):
        told = plan(piece("ab-s1"), piece("ab-s2", "src/"))
        found = self.sort(told)
        self.assertEqual((["ab-s2"], ["ab-s1"]), ([g["id"] for g in found["groups"]], [s["id"] for s in found["unknown"]]))
        found = self.sort(told, {"ab-s1": {"files": {"touches": [{"repository": None, "path": "src/x", "record": False}], "at": "t"}}})
        self.assertEqual((["ab-s1+ab-s2"], [], True), ([g["id"] for g in found["groups"]], found["unknown"], found["groups"][0]["slices"][0]["filesYours"]))

    def test_held_back_says_why_and_whose_word_it_is(self):
        told = plan(piece("ab-s1", "a"), piece("ab-s2", "b"), after=[piece("ab-s3", after=["ab-s1"])], held=[piece("ab-s4", waitsOn=["a letter", "a card"])])
        found = self.sort(told, {"ab-s1": {"notReady": {"words": "only on my word", "at": "t"}}}, at_work("Taker"),
                          [handoff("ab-s2", {"by": "Typed otherwise", "time": "t", "session": {"id": "s-Taker"}})])
        self.assertEqual([("ab-s4", "waits", "waits on a letter; a card"), ("ab-s3", "after", "comes after ab-s1, not built yet"), ("ab-s1", "yours", "only on my word"),
                          ("ab-s2", "taken", "Taker took it, and still runs")], [(h["id"], h["kind"], h["why"]) for h in found["heldBack"]])
        self.assertEqual([], found["groups"])

    def test_a_handoff_is_told_by_whom_and_one_taken_by_a_session_that_is_gone_can_be_prepared_again(self):
        told = plan(piece("ab-s1", "a"), piece("ab-s2", "b"), piece("ab-s3", "c"))
        found = self.sort(told, queue=[handoff("ab-s1", queued="2027-01-02T08:00:00+00:00", opened={"time": "o"}), handoff("ab-s1", {"by": "Old", "time": "t"}),
                                       handoff("ab-s2", {"by": "Gone", "time": "t"}), handoff("ab-s3", {"by": "nobody", "time": "t"}, notNeeded=True)],
                          shown=at_work("Gone", state=NOT_RUNNING))["groups"]
        slices = [g["slices"][0] for g in found]
        self.assertEqual(("me", "o", None), (slices[0]["queued"]["by"], slices[0]["queued"]["opened"], slices[0]["taken"]))
        self.assertEqual(("Gone", NOT_RUNNING), (slices[1]["taken"]["by"], slices[1]["taken"]["state"]))
        self.assertEqual((None, None), (slices[2]["queued"], slices[2]["taken"]))

    def test_own_words_come_oldest_first_and_only_while_nobody_took_them(self):
        own = lambda n, **more: {**handoff("x", **more), "format": design_queue.OWN_FORMAT, "id": n, "queued": n}
        self.assertEqual(["1", "2"], [h["id"] for h in self.sort(plan(), queue=[own("2"), own("1"), own("0", taken={"by": "x", "time": "t"})])["own"]])

    def test_one_kept_apart_is_joined_with_none(self):
        told = plan(piece("ab-s1", "a"), piece("ab-s2", "a"), piece("ab-s3", "a"))
        self.assertEqual({"ab-s1+ab-s3": 1, "ab-s2": 2}, self.waves(self.sort(told, {"ab-s2": {"apart": "t"}})))

    def test_an_ai_s_sorting_changes_the_groups_and_never_the_turns(self):
        told = plan(piece("ab-s1", "a"), piece("ab-s2", "a"), piece("cd-s1", "c", project="cd"), piece("ef-s1", "c", project="ef"))
        sorting = {"by": "An AI", "at": "t", "groups": [{"name": "Both", "why": "One subject.", "slices": ["repo ab-s2", "repo cd-s1", "repo gone-s1"]}]}
        found = self.sort(told, sorting=sorting)
        self.assertEqual({"ab-s1": 1, "ef-s1": 1, "ab-s2+cd-s1": 2}, self.waves(found))      # each has a file of the two joined, so those wait their turn
        [both] = [g for g in found["groups"] if len(g["slices"]) == 2]
        self.assertEqual(("Both", "An AI"), (both["suggested"]["name"], both["suggested"]["by"]))
        self.assertEqual({"ab-s1": 1, "ab-s2": 2, "cd-s1": 1, "ef-s1": 2}, self.waves(self.sort(told, {"cd-s1": {"apart": "t"}, "ab-s1": {"apart": "t"}}, sorting=sorting)))

    def test_three_thousand_random_evenings(self):
        """Every ready slice is offered once, no two groups of one wave share a file, and none in the first changes what a running session holds."""
        dice = random.Random(5)
        for _ in range(3000):
            slices, marks = [], {}
            for n in range(1, dice.randint(2, 12)):
                name = f"p{dice.randint(1, 3)}"
                slices.append(piece(f"{name}-s{n}", *([f"f{dice.randint(0, 8)}", f"d{dice.randint(0, 2)}/", f"d{dice.randint(0, 2)}/x"][:dice.randint(0, 3)]), project=name))
                marks[slices[-1]["id"]] = dice.choice([{}, {}, {}, {"apart": "t"}, {"first": f"2027-01-01T0{dice.randint(0, 9)}"}, {"notReady": {"words": "w", "at": "t"}}])
            shown = at_work("Busy", *dice.sample(["repo f1", "repo d1/x", "d2/"], dice.randint(0, 2)))
            ids = [f"repo {s['id']}" for s in slices]
            dice.shuffle(ids)
            at = dice.randint(0, len(ids))
            sorting = dice.choice([None, {"by": "An AI", "at": "t", "groups": [{"name": "One", "why": "", "slices": ids[:at]}, {"name": "Two", "why": "", "slices": ids[at:]}]}])
            found = self.sort(plan(*slices), marks, shown, groups=dice.random() > 0.2, sorting=sorting)
            offered = [s["id"] for g in found["groups"] for s in g["slices"]]
            self.assertEqual(sorted(offered), sorted(s["id"] for s in slices if s["touches"] and "notReady" not in marks[s["id"]]))
            self.assertEqual(len(slices), len(offered) + len(found["unknown"]) + len(found["heldBack"]))
            touches = {s["id"]: s for s in slices}
            whole = [{"repository": "repo", "wave": g["wave"], "touches": [t for s in g["slices"] for t in touches[s["id"]]["touches"]]} for g in found["groups"]]
            for n, a in enumerate(whole):
                self.assertFalse([b for b in whole[:n] if a["wave"] == b["wave"] and next_work.shared_file(a, b)])
                self.assertEqual(a["wave"] > 1, bool(found["groups"][n]["comesAfter"]))


class Marks(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.base / "next-work.json"
        self.environ = support.isolated_environ(self.base, PHOBOS_NEXT_WORK=str(self.file), PHOBOS_COMPANION_GAMES=str(self.base / "games.json"))
        (self.base / "games.json").write_text(json.dumps({"games": [{"id": "g", "name": "G", "repositories": [str(self.base / "repo"), str(self.base / "other")]}]}), encoding="utf-8")
        for name in ("repo", "other"):
            (self.base / name).mkdir()
        for patch in (mock.patch.object(next_work.work_folders, "standing", lambda *a, **k: []), mock.patch.object(next_work.work_folders, "first_checkout", lambda f: None)):
            patch.start()
            self.addCleanup(patch.stop)

    def mark(self, kind, words="", sid="ab-s1"):
        return next_work.mark(kind, "Repo", sid, words, self.environ)

    def test_each_word_is_kept_by_itself_and_taken_back_by_itself(self):
        self.mark("not-ready", " It waits\r\nfor my word. ")
        self.mark("first")
        self.assertEqual("It waits\nfor my word.", next_work.read_marks(self.file)["repo ab-s1"]["notReady"]["words"])
        self.assertEqual(["first"], list(self.mark("ready")))
        self.mark("in-order")
        self.assertEqual({}, next_work.read_marks(self.file))

    def test_files_are_read_from_lines_and_commas_with_another_repository_s_name_before_them(self):
        touches = self.mark("files", "src\\Page.svelte, docs/\nother src/x.py\nmy folder/a b.txt\nrepo src/y.py\n`docs/`")["files"]["touches"]
        self.assertEqual([(None, "src/Page.svelte"), (None, "docs/"), ("other", "src/x.py"), (None, "my folder/a b.txt"), (None, "src/y.py")],
                         [(t["repository"], t["path"]) for t in touches])

    def test_what_cannot_be_kept_is_refused_in_words_and_nothing_is_written(self):
        for kind, words, said in (("not-ready", " ", "say what it waits for"), ("not-ready", "x" * 2001, "room for 2000"), ("files", "", "needs the files"),
                                  ("files", "C:/x", "not a file"), ("files", "../x", "not a file"), ("files", "src/*", "not a file"), ("files", "\n".join(map(str, range(60))), "60 files")):
            with self.assertRaisesRegex(next_work.NextWorkError, said):
                self.mark(kind, words)
        with self.assertRaises(next_work.NextWorkError):
            self.mark("first", sid="../x")
        self.assertFalse(self.file.exists())
        self.file.write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(next_work.NextWorkError, "does not read"):
            self.mark("first")
        self.assertEqual("{", self.file.read_text(encoding="utf-8"))

    def test_the_command_reads_the_words_from_standard_input(self):
        out = io.StringIO()
        self.assertEqual(0, next_work.main(["mark", "not-ready", "ab-s1", "--repository", "repo", "--json"], out, self.environ, io.BytesIO("für später".encode())))
        self.assertEqual("für später", json.loads(out.getvalue())["data"]["marks"]["notReady"]["words"])
        out = io.StringIO()
        self.assertEqual(3, next_work.main(["mark", "files", "ab-s1", "--repository", "repo"], out, self.environ, io.BytesIO(b"/abs")))
        self.assertIn("Refused", out.getvalue())


class Showing(Base):
    def setUp(self):
        super().setUp()
        self.environ |= support.isolated_environ(self.base) | {"PHOBOS_NEXT_WORK": str(self.base / "marks.json"), "PHOBOS_HANDOFFS": str(self.base / "handoffs"),
                                                              "PHOBOS_SETTINGS": str(self.base / "no-settings.json")}
        self.told = {**NOBODY}
        for patch in (mock.patch.object(sessions_report, "show", lambda *a, **k: self.told), mock.patch.object(next_work.work_folders, "standing", lambda *a, **k: [])):
            patch.start()
            self.addCleanup(patch.stop)
        self.repo = Repo(self.base, "repo")
        self.repo.lists(project("ab", [one("ab-s1", touches=["src/Alpha/"]), one("ab-s2", after=["ab-s1"]), one("ab-s3"), one("ab-s4", waits=["a letter"]),
                                       one("ab-s5", go="waits")]))
        self.games(self.repo)

    def show(self, **more):
        return next_work.show(environ=self.environ, **more)

    def test_the_last_reading_is_kept_sorted_again_at_once_and_told_when_a_list_changed(self):
        first = self.show(kept=True)
        self.assertEqual((None, True, []), (first["planAt"], first["changed"], first["groups"]))
        whole = self.show()
        self.assertEqual((["ab-s1"], ["ab-s3"], {"ab-s2", "ab-s4"}, 1, False), ([g["id"] for g in whole["groups"]], [s["id"] for s in whole["unknown"]],
                                                                                 {h["id"] for h in whole["heldBack"]}, whole["waitingForGo"], whole["changed"]))
        next_work.mark("not-ready", "repo", "ab-s1", "later", self.environ)
        with mock.patch.object(dp, "read_progress", side_effect=AssertionError("the lists were read")):
            again = self.show(kept=True)
        self.assertEqual(([], whole["planAt"], False), (again["groups"], again["planAt"], again["changed"]))
        self.repo.lists(project("ab", [one("ab-s1", touches=["src/"])]))
        self.assertTrue(self.show(kept=True)["changed"])

    def test_a_list_that_is_refused_is_said_and_no_list_at_all_still_answers(self):
        self.repo.write("config/designs/ab.json", "{")
        self.assertEqual("repo", self.show()["refused"][0]["repository"])
        (self.base / "games.json").unlink()
        found = self.show()
        self.assertEqual((0, [], False), (found["lists"], found["groups"], found["changed"]))

    def test_what_needs_the_person_comes_the_longest_wait_first_with_a_repository_s_cards_as_one(self):
        cards = [{"id": f"q{n}", "question": f"Question {n}?", "asked": f"2026-12-1{n}", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]} for n in (3, 1, 2)]
        self.repo.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": cards}))
        self.told = at_work("Asks", doing=sessions_report.YOU, since="2026-12-20T00:00:00+00:00")
        self.told["landings"] = [{"what": "One", "repository": "repo", "by": by, "at": "2026-12-05T00:00:00+00:00", "stopped": "why"} for by in ("Asks", "Gone")]
        found = self.show()["needs"]
        self.assertEqual(["landing", "cards", "session"], [i["kind"] for i in found["items"]])
        self.assertEqual((5, "Gone", 3, "Question 1?", "Asks"), (found["count"], found["items"][0]["by"], found["items"][1]["cards"], found["items"][1]["question"],
                                                                 found["items"][2]["session"]["name"]))

    def test_the_report_reads_in_words(self):
        out = io.StringIO()
        self.assertEqual(0, next_work.main(["show"], out, self.environ))
        for words in ("1 group can start side by side now", "ab-s3", "ab-s4: waits on a letter", "1 more wait for a go"):
            self.assertIn(words, out.getvalue())

    def test_the_person_s_words_come_first_in_a_handoff_whole(self):
        words, out = "Start with the sharpest. " * 400, io.StringIO()
        run = lambda given: dp.main(["queue-add", "ab-s1", "--root", str(self.repo.root), "--with-words", "--json"], out=out, environ=self.environ, stdin=io.BytesIO(given.encode()))
        self.assertEqual(1, run("x" * (design_queue.MAX_WORDS + 1)))
        self.assertEqual(0, run(words))
        prompt = design_queue.read_all(self.base / "handoffs")[0][0]["prompt"]
        self.assertTrue(prompt.startswith(f"From the person, first:\n\n{words.strip()}\n\n# "))
        self.assertEqual("D'thorga Companion", self.show()["groups"][0]["slices"][0]["queued"]["by"])

    def joined(self):
        self.repo.lists(project("ab", [one("ab-s1", touches=["src/a"]), one("ab-s2", touches=["src/a"]), one("ab-s3", touches=["src/c"]), one("ab-s4", touches=["src/d"])]))
        self.show()

    def run_it(self, *argv, given=""):
        out = io.StringIO()
        code = next_work.main([*argv, "--json"], out, self.environ, io.BytesIO(given.encode()))
        return code, json.loads(out.getvalue())["data"]

    def test_an_ai_is_given_names_waits_and_files_and_its_answer_is_held_to_the_lists(self):
        self.joined()
        _, asked = self.run_it("sort-ask")
        self.assertEqual(4, asked["slices"])
        self.assertIn("slice: repo/ab-s1", asked["text"])
        self.assertNotIn(str(self.base), asked["text"])
        sort = lambda *groups: "Here it is:\n```json\n" + json.dumps({"groups": [{"name": f"G{n}", "why": "w", "slices": list(g)} for n, g in enumerate(groups, 1)]}) + "\n```"
        self.assertEqual((0, []), ((found := self.run_it("sort-check", given=sort(["repo/ab-s3", "repo/ab-s4"], ["repo/ab-s1"], ["Repo/ab-s2"])))[0], found[1]["problems"]))
        code, said = self.run_it("sort-use", given=sort(["repo/ab-s3", "repo/ab-s9"], ["repo/ab-s3", "repo/ab-s1"]))
        self.assertEqual(3, code)
        for words in ("G1 names repo/ab-s9", "ab-s3 is in two groups, G1 and G2", "ab-s2, ab-s4 are in no group"):
            self.assertIn(words, " ".join(said["problems"]))
        self.assertIsNone(self.show(kept=True)["sorting"])
        self.assertIn("no list of groups", self.run_it("sort-check", given="I would join them all.")[1]["problems"][0])

    def test_a_sorting_in_use_stands_until_the_plain_one_is_asked_for(self):
        self.joined()
        answer = json.dumps({"groups": [{"name": "Odds and ends", "why": "Small.", "slices": ["repo/ab-s3", "repo/ab-s4"]}, {"name": "A", "slices": ["repo/ab-s1", "repo/ab-s2"]}]})
        self.assertEqual(0, self.run_it("sort-use", "--by", "An AI", given=answer)[0])
        found = self.show(kept=True)
        self.assertEqual(("An AI", ["ab-s1+ab-s2", "ab-s3+ab-s4"]), (found["sorting"]["by"], [g["id"] for g in found["groups"]]))
        next_work.mark("first", "repo", "ab-s3", "", self.environ)                  # a mark leaves the sorting alone
        self.assertEqual("Odds and ends", self.show(kept=True)["groups"][0]["suggested"]["name"])
        self.assertEqual(0, self.run_it("sort-plain")[0])
        self.assertEqual((None, 3), (self.show(kept=True)["sorting"], len(self.show(kept=True)["groups"])))

    def test_it_prepares_what_can_start_now_and_takes_back_only_its_own_unopened(self):
        self.joined()
        queue = self.base / "handoffs"
        waiting = lambda: {design_queue.called(h).split(":")[0]: h for h in design_queue.read_all(queue)[0] if h["taken"] is None}
        self.assertEqual((3, 0), tuple(len(self.run_it("prepare")[1][k]) for k in ("prepared", "takenBack")))
        self.assertEqual({"ab-s1, ab-s2", "ab-s3", "ab-s4"}, set(waiting()))
        self.assertEqual((0, 0), tuple(len(self.run_it("prepare")[1][k]) for k in ("prepared", "takenBack")))
        design_queue.opened(queue, waiting()["ab-s4"]["id"])
        for sid in ("ab-s2", "ab-s4"):
            next_work.mark("not-ready", "repo", sid, "later", self.environ)
        said = self.run_it("prepare")[1]
        self.assertEqual((["ab-s1"], ["ab-s1"]), ([h["slice"] for h in said["prepared"]], [h["slice"] for h in said["takenBack"]]))
        self.assertEqual({"ab-s1", "ab-s3", "ab-s4"}, set(waiting()))
        self.repo.lists(project("ab", [one("ab-s1", touches=["src/"])]))
        self.assertIn("changed", self.run_it("prepare")[1]["why"])

    def test_it_keeps_no_more_than_the_first_four(self):
        self.repo.lists(project("ab", [one(f"ab-s{n}", touches=[f"src/{n}"]) for n in range(1, 8)]))
        self.show()
        self.assertEqual(4, len(self.run_it("prepare")[1]["prepared"]))


if __name__ == "__main__":
    unittest.main()
