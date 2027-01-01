"""sessions notices and sessions family (1.388.0, phobos-rimworld's slices cc-s26 and cc-s27). Every record here is written by hand in the shape
Claude Code's own has; no agent program runs."""
from datetime import timedelta
import io
import json
from pathlib import Path
from unittest import mock

from test_sessions_report import NOW, SessionsTests, at
from phobos_modkit import design_queue, landing, session_family, session_notices, session_records

ASKED = "All three parts are on main.\n\n**Shall I start on the pilot plant, slice hm-s9?**"


class Records(SessionsTests):
    def setUp(self):
        super().setUp()
        self.environ["PHOBOS_HANDOFFS"] = str(self.base / "handoffs")
        self.talks = self.base / "claude" / "projects" / "D--repos-my-mods"
        self.talks.mkdir(parents=True)

    def said(self, name, *lines, before=600):
        """One session's record. A line is ("human" or "peer" or "note" or "card" or "short" or "title", words) or ("answer", words)."""
        out = []
        for n, (kind, words) in enumerate(lines):
            when = {"timestamp": at(before - n), "cwd": "D:/repos/my-mods"}
            if kind == "answer":
                out.append({**when, "type": "assistant", "message": {"id": f"m{n}", "model": "a-model", "stop_reason": "end_turn", "content": [{"type": "text", "text": words}]}})
            elif kind == "card":
                out.append({**when, "type": "assistant", "message": {"id": f"m{n}", "model": "a-model", "stop_reason": "tool_use", "content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}})
            elif kind == "short":
                out.append({"parentUuid": None, "type": "system", "subtype": "compact_boundary", **when})
            elif kind == "title":
                out.append({"type": "ai-title", "aiTitle": words})
            elif kind == "offer":
                out.append({**when, "type": "assistant", "message": {"id": f"m{n}", "model": "a-model", "stop_reason": "tool_use", "content": [
                    {"type": "tool_use", "name": "mcp__an-editor__suggestSession", "input": {"title": "Any", "prompt": words}}]}})
            else:
                out.append({**when, "type": "user", "message": {"role": "user", "content": words}, **({} if kind == "old" else {"origin": {"kind": {"note": "task-notification"}.get(kind, kind)}})})
        # As the program writes them: no space after a colon, which is how a shortening is found.
        (self.talks / f"s-{name}.jsonl").write_text("".join(json.dumps(line, separators=(",", ":")) + "\n" for line in out), encoding="utf-8")

class Notices(Records):
    def look(self, idle=0, drives=()):
        return session_notices.look(self.environ, NOW, self.show(idle), drives=lambda: list(drives))["notices"]

    def questions(self, *lines):
        self.said("one", *lines)
        return [n["words"].split(" ago: ", 1)[1] for n in self.look() if n["kind"] == "question"]

    def test_a_question_nobody_answered(self):
        self.said("one", ("title", "Huge machines"), ("human", "go on"), ("answer", ASKED))
        found, = self.look()
        self.assertEqual((found["kind"], found["session"], found["name"]), ("question", "s-one", "Huge machines"))
        self.assertTrue(found["words"].endswith("ago: Shall I start on the pilot plant, slice hm-s9?"), found["words"])
        self.assertEqual(found["key"], self.look()[0]["key"], "said once, so its key stays")
        self.assertEqual(found["facts"], {"question": "Shall I start on the pilot plant, slice hm-s9?", "folder": "D:/repos/my-mods"})

    def test_it_stands_until_the_person_writes_or_answers_a_card(self):
        for settled in (("human", "yes"), ("old", "yes"), ("card", "")):
            self.assertEqual(self.questions(("answer", ASKED), settled, ("answer", "Done.")), [], settled)
        for other in (("peer", "I hold that file"), ("note", "<task-notification>done"), ("old", "<task-notification>done")):
            self.assertEqual(len(self.questions(("answer", ASKED), other, ("answer", "It has landed."))), 1, other)

    def test_only_the_last_line_counts(self):
        self.assertEqual(self.questions(("answer", "Which is it? I chose the first.\n\nDone.")), [])
        self.assertEqual(self.questions(("answer", "Two rows:\n- 44: does it open?\n- 45: after you send one page alone, does Steam show it?")),
                         ["45: after you send one page alone, does Steam show it?"])
        self.assertEqual(self.questions(("answer", "The heavy ones lift less now. Yes or no?")), ["The heavy ones lift less now. Yes or no?"])
        self.assertEqual(self.questions(("answer", "Row 12 waits for your word on it.\n\nYes or no?")), ["Row 12 waits for your word on it. Yes or no?"])

    def test_one_at_work_again_asks_nothing(self):
        self.said("one", ("answer", ASKED))
        self.file("one", "busy")
        self.assertEqual(self.look(), [])

    def test_a_record_that_does_not_read_is_passed_over(self):
        (self.talks / "s-odd.jsonl").write_text('{"type":"assistant","message":[]}\n{"type":"assis\n[]\n', encoding="utf-8")
        self.assertEqual(self.look(), [])

    def test_only_the_end_of_a_long_record_is_read(self):
        self.said("one", ("human", "x" * session_records.END), ("answer", ASKED))
        self.assertEqual([n["kind"] for n in self.look()], ["question"])
        self.said("one", ("answer", ASKED), ("peer", "x" * session_records.END))
        self.assertEqual(self.look(), [])

    def test_one_that_waits_for_the_person_and_only_while_they_are_here(self):
        self.file("asks", "waiting", statusUpdatedAt=int((NOW - timedelta(minutes=42)).timestamp() * 1000))
        self.file("just now", "waiting")
        self.assertEqual([(n["name"], n["words"]) for n in self.look()], [("asks in full", "it waits for your answer, for 42 minutes")])
        self.assertEqual(self.look(idle=3600), [])

    def test_one_grown_long(self):
        for times in (session_notices.LONG - 1, session_notices.LONG):
            self.said("one", *[("short", "")] * times, ("human", "go on"))
            self.assertEqual(session_records.shortened("s-one", self.environ), times)
            self.assertEqual(self.look(), [], "it does not run, so there is nobody to hand over")
        self.file("one", "idle")
        self.assertEqual([n["key"] for n in self.look()], ["long:s-one"])
        self.assertIsNone(session_records.shortened("s-nobody", self.environ))
        self.assertIsNone(session_records.shortened("../s-one", self.environ))

    def stopped(self, *whys, **more):
        data = {"id": "ab12", "root": str(self.base), "repository": "my-mods", "by": "alpha", "stage": "taken", "message": "m", "session": self.session("alpha"),
                "stopped": {"at": at(1), "why": whys[-1]}, "stops": [{"at": at(9), "why": w} for w in whys], **more}
        landing.Landing(landing.landings_folder(self.environ) / "ab12", data).save()
        return self.look()

    def test_a_landing_stopped_twice_for_one_reason(self):
        found, = self.stopped("words failed", "The gate failed (exit code 1) in 112 s at 3f2a9bc", "The gate failed (exit code 1) in 96 s at 77aa001")
        self.assertIn("stopped 2 times running for the same reason: The gate failed", found["words"])
        self.assertEqual(found["session"], "s-alpha")
        self.assertEqual((found["facts"]["landing"], found["facts"]["repository"], found["facts"]["times"]), ("ab12", "my-mods", 2))
        self.assertEqual(self.stopped("The gate failed", "main moved"), [])
        self.assertEqual(self.stopped("The gate failed"), [])
        self.assertEqual(self.stopped("The gate failed", "The gate failed", stage="done"), [])
        self.assertEqual(self.stopped("The gate failed", "The gate failed", stopped=None), [], "it goes on again")

    def test_a_drive_and_a_handoff_nobody_took(self):
        gigabyte = 1024 ** 3
        drives = [session_notices.drive_space.Drive("D:\\", "D:", "d", total=932 * gigabyte, free=6 * gigabyte),
                  session_notices.drive_space.Drive("E:\\", "E:", "e", total=932 * gigabyte, free=500 * gigabyte)]
        where = design_queue.folder(self.environ)
        for name, days in (("old", 3), ("new", 0), ("had", 3)):
            design_queue.write_own(where, self.base, name, "do it", now=NOW - timedelta(days=days, minutes=1))
        design_queue.take(where, next(h["id"] for h in design_queue.read_all(where)[0] if h["name"] == "had"), "alpha")
        found = self.look(drives=drives)
        self.assertEqual([(n["kind"], n["name"]) for n in found], [("drive", "D:"), ("notStarted", "old")])
        self.assertEqual(found[0]["facts"], {"state": "nearly", "free": 6 * gigabyte})
        self.assertEqual(found[1]["facts"]["repository"], self.base.name)

    def test_the_command(self):
        self.said("one", ("title", "Huge machines"), ("answer", ASKED))
        out = io.StringIO()
        with mock.patch.object(session_notices.look, "__defaults__", (None, None, None, lambda: [])):
            from phobos_modkit import sessions_report
            self.assertEqual(sessions_report.main(["notices"], out, self.environ), 0)
        self.assertIn("| Asked you something | Huge machines |", out.getvalue())


class Family(Records):
    def test_who_came_from_whom(self):
        where = design_queue.folder(self.environ)
        first = design_queue.write_own(where, self.base, "By the person", "do it", now=NOW - timedelta(hours=3))
        design_queue.take(where, first["id"], "alpha", session=self.session("alpha"))
        second = design_queue.write_own(where, self.base, "What is left", "the rest", by="alpha", now=NOW - timedelta(hours=2), session=self.session("alpha"))
        design_queue.take(where, second["id"], "beta", session=self.session("beta"))
        design_queue.write_own(where, self.base, "Nobody has it", "later", by="beta", now=NOW - timedelta(hours=1), session=self.session("beta"))
        design_queue.write_own(where, self.base, "Long ago", "old", now=NOW - timedelta(days=99))
        self.file("beta")
        data = session_family.look(self.environ, NOW, own=session_family_own(self))
        self.assertEqual([(x["called"], x["from"], x["to"]) for x in data["links"]],
                         [("By the person", None, "s-alpha"), ("What is left", "s-alpha", "s-beta"), ("Nobody has it", "s-beta", None)])
        self.assertEqual({s["id"]: (s["name"], s["runs"]) for s in data["sessions"]}, {"s-alpha": ("alpha", False), "s-beta": ("beta in full", True)})

    def test_an_older_handoff_names_none_and_is_shown_as_typed(self):
        where = design_queue.folder(self.environ)
        design_queue.take(where, design_queue.write_own(where, self.base, "Old", "do it")["id"], "somebody")
        from phobos_modkit import sessions_report
        out = io.StringIO()
        self.assertEqual(sessions_report.main(["family"], out, self.environ), 0)
        self.assertIn("| D'thorga Companion | Old | somebody |", out.getvalue())

    WORDS = "In my-mods, build the lamp at night. Read docs/lamp.md first, whole, then {}."

    def tree(self, designs=(), **more):
        with mock.patch.object(session_family, "_designs", lambda environ: dict(designs)):
            data = session_family.look(self.environ, NOW, own=session_family_own(self), **more)
        return {b["title"]: [(x["name"], x["depth"], x["across"]) for x in b["leaves"]] for b in data["branches"]}, data

    def test_offered_words_join_two_sessions(self):
        one, two, three = (self.WORDS.format(x) for x in ("lamp-s2", "nothing more", "well-s1"))
        self.said("one", ("title", "One"), ("human", "hello there"), ("offer", one), before=900)
        self.said("two", ("human", one.replace(". ", ".\n\n")), ("title", "Two"), ("offer", two), ("offer", three), before=800)
        self.said("three", ("title", "Three"), ("human", two), before=700)
        self.said("four", ("title", "Four"), ("human", three), before=600)
        self.said("five", ("title", "Five"), ("human", three + " And paint it."), before=500)
        found, data = self.tree({"lamp": "The lamp", "well": "The well"})
        # One takes what came from it, Three its parent's; Four names another design, and says where it came from. Five's words were changed.
        self.assertEqual(found, {"The lamp": [("One", 0, None), ("Two", 1, None), ("Three", 2, None)], "The well": [("Four", 0, "Two")]})
        self.assertEqual(data["alone"], 1)
        self.assertEqual({x["how"] for b in data["branches"] for x in b["leaves"]}, {None, "offered"})

    def test_an_offer_made_later_or_by_itself_joins_nothing(self):
        words = self.WORDS.format("lamp-s2")
        self.said("one", ("human", words), ("offer", words), before=900)
        self.said("two", ("offer", words), before=100)
        self.assertEqual(self.tree()[0], {})
        self.said("short", ("offer", "go ahead"), before=900)
        self.said("short too", ("human", "go ahead"), before=800)
        self.assertEqual(self.tree()[0], {}, "anybody might write that")

    def test_one_that_runs_is_drawn_and_a_handoff_names_the_design(self):
        self.said("alpha", ("title", "Alpha"), ("human", "hello there"))
        self.file("alpha", "waiting")
        found, data = self.tree(shown=self.show())
        self.assertEqual(found, {None: [("alpha in full", 0, None)]})
        self.assertEqual((data["branches"][0]["runs"], data["branches"][0]["leaves"][0]["doing"]), (1, "you"))

    def test_only_what_is_new_is_read_and_no_word_is_kept(self):
        words = self.WORDS.format("lamp-s2")
        self.said("one", ("human", "a secret of a person, at some length, that nobody else may read"), ("offer", words), before=900)
        self.said("two", ("human", words), before=800)
        first = session_records.origins(0, self.environ)
        self.assertEqual(first["s-two"]["from"], "s-one")
        kept = next(Path(session_records.cache.folder("session-origins", environ=self.environ)).glob("*.json"))
        self.assertNotIn("secret", kept.read_text(encoding="utf-8"))
        self.assertNotIn("Read docs", kept.read_text(encoding="utf-8"))
        with open(self.talks / "s-two.jsonl", "a", encoding="utf-8") as more:
            more.write('{"type":"custom-title","customTitle":"Mine"}\n{"type":"ai-title","aiTitle":"Not this"}\n{"type":"ai-ti')
        with mock.patch.object(session_records, "_origin", wraps=session_records._origin) as read:
            again = session_records.origins(0, self.environ)
        self.assertEqual([c.args[0].stem for c in read.call_args_list], ["s-two"])
        self.assertEqual((again["s-two"]["name"], again["s-two"]["from"]), ("Mine", "s-one"))


def session_family_own(case):
    from phobos_modkit import sessions_report
    return sessions_report.own_files(Path(case.own), lambda *a: True)[0]


del SessionsTests, Records                                               # its own tests run in their own file
