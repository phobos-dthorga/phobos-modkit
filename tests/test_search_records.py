"""The person's own records in Search: what each source cuts out of made-up repositories, only what changed read again, the three switches and who
each answer is for, and every way an AI program can ask the kit."""
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from support import isolated_environ
from phobos_modkit import agent_setup, decisions, mcp, private_search, record_search, search, search_engine, search_records, session_records
from phobos_modkit.manifest import OWNER_PRESS, READS, manifest

DOC = """# Steel works

Why the works stand here.

## Who decides the height

The **owner** chose twelve metres.

```text
# not a heading
```

## Later
"""
LOG = """# Works changelog

## [0.2.0] - 2027-01-01

- **The crane lifts a slab.** It takes two people.

## [0.1.0] - 2026-12-30

- **The first hall.** It has a roof.
"""
CARD = {"id": "crane-height", "question": "How high is the crane?", "context": "It stands beside the hall.", "asked": "2026-12-01", "lean": "low",
        "why": "It is quicker.", "options": [{"id": "low", "label": "Low", "detail": "Six metres"}, {"id": "tall", "label": "Tall", "detail": "Twelve metres"}]}


def written(told):
    return json.dumps(told, separators=(",", ":")) + "\n"       # as the program writes its lines


def line(kind, **more):
    return written({"type": kind, "timestamp": "2026-12-31T10:00:00Z", **more})


def asked(words, cwd="", **more):
    return line("user", message={"role": "user", "content": words}, origin={"kind": "human"}, cwd=cwd, **more)


def said(words, *parts):
    return line("assistant", message={"role": "assistant", "model": "a-model", "content": [{"type": "text", "text": words}, *parts]})


def put(*questions):
    """A card the agent put to the person: each question with the labels of its choices."""
    return {"type": "tool_use", "id": "card", "name": "AskUserQuestion", "input": {"questions": [
        {"question": q, "header": "Hall", "multiSelect": False, "options": [{"label": label, "description": ""} for label in labels]} for q, *labels in questions]}}


def picked(card, answers, **more):
    """The line a card's answer comes back in: a tool's answer in words, and the same apart."""
    return line("user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": card["id"], "content": "Your questions have been answered"}]},
                toolUseResult={"questions": card["input"]["questions"], "answers": answers, **more})


class Made(unittest.TestCase):
    """A made-up PC: one listed repository, one folder nobody listed, an agent program's notes and sessions."""

    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.at = Path(held.name).resolve()
        self.claude, self.cache = self.at / "claude", self.at / "cache"
        self.environ = isolated_environ(self.at, CLAUDE_CONFIG_DIR=str(self.claude), PHOBOS_COMPANION_GAMES=str(self.at / "games.json"),
                                        PHOBOS_HANDOFFS=str(self.at / "handoffs"))
        self.repo = self.at / "GitHub" / "iron-works"
        self.write("docs/works.md", DOC)
        self.write("CHANGELOG.md", LOG)
        self.write("AGENTS.md", "# Rules\n\nA crane is painted yellow.\n")
        self.write("src/notes.md", "# Not a doc\n\nzinc\n")
        self.write("external/kit/README.md", "# Another's\n\nzinc\n")
        elsewhere = self.at / "GitHub" / "private-diary"
        elsewhere.mkdir()
        (elsewhere / "README.md").write_text("# A diary\n\nzinc\n", encoding="utf-8")
        (self.at / "games.json").write_text(json.dumps({"schema_version": 1, "root": str(self.at / "GitHub"), "games": [
            {"id": "tools", "name": "Tools", "kind": "tools", "repositories": ["iron-works", "gone"]}]}), encoding="utf-8")
        (self.at / "handoffs").mkdir()
        (self.at / "handoffs" / "20270101-101010-own.json").write_text(json.dumps(
            {"name": "The travelling crane", "repository": "iron-works", "prompt": "Build the gantry first.", "queued": "2027-01-01T10:10:10+00:00"}),
            encoding="utf-8")

    def write(self, path, text):
        file = self.repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    def session(self, name, *lines, mode="w"):
        file = self.claude / "projects" / "C--a-project" / f"{name}.jsonl"
        file.parent.mkdir(parents=True, exist_ok=True)
        with open(file, mode, encoding="utf-8", newline="\n") as out:
            out.writelines(lines)
        return file

    def note(self, name, text):
        slug = "".join(c if c.isalnum() else "-" for c in str(self.repo))
        file = self.claude / "projects" / slug / "memory" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    def source(self, source, who=search_records.PERSON):
        return next(s for s in search_records.sources(who, self.environ) if s.id == source)

    def refresh(self, source, **more):
        return search_records.refresh(self.source(source), self.cache, self.environ, **more)

    def switch(self, **to):
        for name, on in to.items():
            search_records.switch(name, on, self.cache, self.environ)

    def found(self, words, source, who=search_records.PERSON):
        return search.every([self.source(source, who)], self.cache, None, search.parse(words))["items"]

    def ask(self, command, *argv, **environ):
        out = io.StringIO()
        code = command.main([*argv, "--cache", str(self.at / "kit"), "--json"], out, {**self.environ, **environ})
        return code, json.loads(out.getvalue())["data"]


class Records(Made):
    def test_a_doc_is_found_at_its_section_and_only_listed_repositories_are_read(self):
        self.refresh("records")
        one, = self.found("twelve metres", "records")
        self.assertEqual((one["name"], one["group"], one["kind"]), ("Who decides the height", "iron-works", "Design record or doc"))
        self.assertEqual({k: one["target"][k] for k in ("path", "line", "title", "game")},
                         {"path": "docs/works.md", "line": 5, "title": "Steel works", "game": "tools"})
        self.assertNotIn("**", one["text"])                     # shown without Markdown's marks
        self.assertEqual(self.found("yellow", "records")[0]["kind"], "Rules")
        self.assertEqual(self.found("zinc", "records"), [])     # not in docs, another's, or in no list

    def test_a_changelog_entry_has_its_version_and_keeps_its_place_as_newer_ones_come(self):
        self.refresh("records")
        first, = self.found("roof", "records")
        self.assertEqual((first["label"], first["target"]["product"], first["target"]["changelog"], first["spot"]), ("0.1.0", "Works", "CHANGELOG.md", 1))
        self.write("CHANGELOG.md", LOG.replace("## [0.2.0]", "## [0.3.0] - 2027-01-02\n\n- **A chimney.** It smokes.\n\n## [0.2.0]"))
        self.assertEqual(self.refresh("records")["read"], 1)
        again, = self.found("roof", "records")
        self.assertEqual((again["unit"], again["spot"]), (first["unit"], 1))
        self.assertEqual(self.found("chimney", "records")[0]["label"], "0.3.0")

    def test_a_handoff_is_found_by_its_words(self):
        self.refresh("records")
        one, = self.found("gantry", "records")
        self.assertEqual((one["name"], one["kind"], one["target"]["id"]), ("The travelling crane", "Handoff", "20270101-101010-own"))

    def test_only_what_changed_is_read_again_and_what_went_is_taken_out(self):
        self.assertEqual(self.refresh("records")["read"], 4)
        again = self.refresh("records")
        self.assertEqual((again["state"], again["read"], again["gone"]), ("reused", 0, 0))
        self.write("docs/works.md", DOC.replace("twelve", "thirteen"))
        (self.repo / "AGENTS.md").unlink()
        changed = self.refresh("records")
        self.assertEqual((changed["state"], changed["read"], changed["gone"]), ("built", 1, 1))
        self.assertEqual((self.found("twelve", "records"), self.found("yellow", "records")), ([], []))
        self.assertEqual(len(self.found("thirteen", "records")), 1)
        self.assertEqual(self.refresh("records", rebuild=True)["read"], 3)

    def test_a_file_that_cannot_be_read_is_passed_over_and_tried_again(self):
        file = self.at / "handoffs" / "20270101-101011-own.json"
        file.write_text("{", encoding="utf-8")
        self.assertEqual(self.refresh("records")["read"], 4)
        file.write_text(json.dumps({"prompt": "Paint it green."}), encoding="utf-8")
        self.assertEqual(self.refresh("records")["read"], 1)
        self.assertEqual(len(self.found("green", "records")), 1)

    def test_repo_names_a_repository_and_kind_and_in_work(self):
        self.refresh("records")
        self.assertEqual(search.parse("repo:iron crane").filters, {"mod": "iron"})
        self.assertEqual(len(self.found("repo:iron kind:changelog crane", "records")), 1)
        self.assertEqual(self.found("repo:other crane", "records"), [])
        self.assertEqual(self.found("in:answers crane", "records"), [])

    def test_a_match_opens_with_what_stands_around_it(self):
        self.refresh("records")
        one, = self.found("twelve metres", "records")
        opened = search_records.open_at(self.source("records"), self.cache, one["unit"], one["spot"], 1, 1)
        self.assertEqual([(i["name"], i["here"]) for i in opened["items"]], [("Steel works", False), ("Who decides the height", True), ("Later", False)])
        self.assertIn("# not a heading", opened["items"][1]["text"])
        self.assertEqual((opened["before"], opened["after"], opened["title"]), (0, 0, "Steel works"))
        self.assertFalse(search_records.open_at(self.source("records"), self.cache, "nothing", 1)["found"])
        with self.assertRaises(search.SearchError):
            search_records.open_at(self.source("records"), self.cache, one["unit"], 1, search_records.AROUND + 1)


class Answers(Made):
    def git(self, *argv):
        subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "user.name=A", "-c", "user.email=a@example.com", "-C", str(self.repo), *argv], check=True,
                       capture_output=True)

    def cards(self, *cards):
        self.write("config/decisions.json", json.dumps({"schema_version": 1, "decisions": list(cards)}))

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", "x")

    def answer(self, card, option, words="", when="2026-12-02T10:00:00+00:00"):
        file = decisions.answers_file(self.repo, self.environ)
        file.parent.mkdir(parents=True, exist_ok=True)
        with open(file, "a", encoding="utf-8") as out:
            out.write(json.dumps({"id": card, "option": option, "words": words, "time": when}) + "\n")

    def test_a_card_is_found_while_it_waits_and_with_its_answer_long_after_it_went(self):
        self.git("init", "-q")
        self.cards(CARD)
        self.commit()
        self.refresh("answers")
        one, = self.found("crane", "answers")
        self.assertEqual((one["kind"], one["target"]["standing"], one["target"]["id"]), ("Card, waiting", True, "crane-height"))
        self.answer("crane-height", "tall", "so a slab fits")
        self.cards()
        self.commit()
        self.assertEqual(self.refresh("answers")["read"], 1)
        one, = self.found("slab", "answers")
        self.assertEqual((one["name"], one["label"], one["kind"]), ("How high is the crane?", "Tall: so a slab fits", "Card, answered"))
        self.assertEqual((one["target"]["standing"], one["target"]["at"]), (False, "2026-12-02T10:00:00+00:00"))
        self.assertIn("The agent's lean: Low. It is quicker.", self.opened(one)["items"][0]["text"])
        self.cards({**CARD, "id": "roof", "question": "Which roof?"})
        self.commit()
        self.refresh("answers")                                 # read on from the last commit, and the older card is still there
        self.assertEqual((len(self.found("slab", "answers")), len(self.found("roof", "answers"))), (1, 1))

    def opened(self, one):
        return search_records.open_at(self.source("answers"), self.cache, one["unit"], one["spot"], 0, 0)

    def test_an_answer_from_before_the_card_is_not_its_answer_and_one_with_no_card_is_still_found(self):
        self.cards({**CARD, "asked": "2026-12-20"})             # no git here
        self.answer("crane-height", "tall", "an older matter")
        self.answer("paint", "other", "make it crimson")
        self.refresh("answers")
        self.assertEqual(self.found("crane", "answers")[0]["label"], "")
        self.assertEqual(self.found("crimson", "answers")[0]["name"], "paint")


class Private(Made):
    def setUp(self):
        super().setUp()
        self.note("crane-note.md", "---\nname: The crane's paint\ndescription: which yellow it is\n---\n\n# Paint\n\nRAL 1003.\n\n## Where\n\nIn the shed.\n")
        self.file = self.session("one", line("ai-title", aiTitle="Lifting a slab"), asked("Where is the hoist?", str(self.repo / "src")),
                                 line("user", message={"content": [{"type": "tool_result", "content": "hoist secret tool output"}]}),
                                 said("The hoist is in the hall.", {"type": "tool_use", "name": "Bash", "input": {"command": "echo toolword"}}))

    def test_both_are_off_at_first_and_nothing_of_them_is_read(self):
        self.assertEqual(search_records.choices(self.environ), {"notes": False, "chats": False, "sessions": False})
        for source in search_records.PRIVATE:
            self.assertTrue(self.source(source).off)
            with self.assertRaises(search.Missing):
                self.refresh(source)
        self.assertEqual(list(self.cache.glob("*")) if self.cache.exists() else [], [])
        (search_records.companion_data(self.environ)).mkdir(parents=True, exist_ok=True)
        for wrong in ("{", "[]", '{"notes": "yes", "chats": 1}'):
            (search_records.companion_data(self.environ) / search_records.CHOICE_FILE).write_text(wrong, encoding="utf-8")
            self.assertEqual(set(search_records.choices(self.environ).values()), {False}, wrong)

    def test_what_both_wrote_is_found_and_never_what_a_tool_was_told_or_said(self):
        self.switch(chats=True)
        self.refresh("chats")
        self.assertEqual([(i["kind"], i["group"], i["target"]["title"]) for i in sorted(self.found("hoist", "chats"), key=lambda i: i["spot"])],
                         [("You", "iron-works", "Lifting a slab"), ("The agent", "iron-works", "Lifting a slab")])
        self.assertEqual([i["kind"] for i in self.found("slab", "chats")], ["Session"])
        for hidden in ("secret", "toolword"):
            self.assertEqual(self.found(hidden, "chats"), [], hidden)

    def test_a_session_that_grew_is_read_on_and_a_new_name_reaches_every_row(self):
        self.switch(chats=True)
        self.refresh("chats")
        self.session("one", asked("And the chain?"), mode="a")
        self.assertEqual(self.refresh("chats")["entries"], 4)
        self.assertEqual(self.found("chain", "chats")[0]["target"]["title"], "Lifting a slab")
        self.session("one", line("custom-title", customTitle="The crane day"), mode="a")
        self.assertEqual(self.refresh("chats")["entries"], 4)
        self.assertEqual({i["target"]["title"] for i in self.found("hoist", "chats")}, {"The crane day"})
        self.session("one", asked("A short one now"))           # the file was made anew
        self.refresh("chats")
        self.assertEqual((self.found("hoist", "chats"), len(self.found("short", "chats"))), ([], 1))

    def test_what_was_picked_on_a_card_is_found_as_the_persons_even_when_it_was_answered_after_the_last_reading(self):
        card = put(("Shall the crane have a cabin?", "Yes", "No"), ("Which roof?", "Tin", "Slate"))
        self.session("one", said("Two questions.", card), mode="a")
        self.switch(chats=True)
        self.refresh("chats")
        self.assertEqual([i["kind"] for i in self.found("yes", "chats")], ["The agent"])        # offered, not chosen yet
        self.session("one", picked(card, {"Shall the crane have a cabin?": "Yes", "Which roof?": "Copper, as the old one had"}), mode="a")
        self.assertEqual(self.refresh("chats")["read"], 1)
        one, = self.found("kind:pick yes", "chats")
        self.assertEqual((one["kind"], one["target"]["who"], one["target"]["picked"]), ("Your pick on a card", "person", True))
        self.assertIn("cabin? \u2192 Yes", one["text"])
        self.assertEqual(len(self.found("copper", "chats")), 1)          # typed in place of a choice
        self.assertEqual(self.found("kind:pick slate", "chats"), [])     # offered, never chosen
        opened = search_records.open_at(self.source("chats"), self.cache, one["unit"], one["spot"], 1, 0)
        self.assertEqual([i["kind"] for i in opened["items"]], ["The agent", "Your pick on a card"])

    def test_a_pick_is_kept_from_sessions_and_gone_with_the_switch_as_the_rest_of_a_conversation(self):
        card = put(("Which roof?", "Tin", "Slate"))
        self.session("one", said("", card), picked(card, {"Which roof?": "Tin"}), mode="a")
        self.switch(chats=True)
        self.refresh("chats")
        self.assertEqual(len(self.found("kind:pick tin", "chats")), 1)
        self.assertEqual(self.found("kind:pick tin", "chats", search_records.SESSION), [])
        self.switch(sessions=True)
        self.assertEqual(len(self.found("kind:pick tin", "chats", search_records.SESSION)), 1)
        self.assertEqual(self.found("kind:pick tin", "chats", search_records.HELPER), [])
        self.switch(chats=False)
        self.assertEqual(self.found("kind:pick tin", "chats"), [])
        self.assertFalse((self.cache / search_records.index_name("chats")).exists())

    def test_a_line_still_being_written_waits(self):
        self.switch(chats=True)
        whole = asked("The last words")
        self.session("one", whole[:-20], mode="a")
        self.refresh("chats")
        self.session("one", whole[-20:], mode="a")
        self.refresh("chats")
        self.assertEqual(len(self.found("last words", "chats")), 1)

    def test_a_note_stands_under_its_repository_with_its_own_name(self):
        self.switch(notes=True)
        self.refresh("notes")
        one, = self.found("shed", "notes")
        self.assertEqual((one["name"], one["group"], one["target"]["title"], one["target"]["line"]), ("Where", "iron-works", "The crane's paint", 10))
        self.assertEqual(self.found("yellow", "notes")[0]["label"], "The crane's paint")
        self.assertNotIn("crane", one["unit"])                  # no name of a note in what an address holds

    def test_the_home_folder_is_not_kept_in_an_index(self):
        self.switch(chats=True)
        self.session("two", asked(f"Look in {Path.home()} for brass"))
        self.refresh("chats")
        self.assertIn("Look in ~ for brass", self.found("brass", "chats")[0]["text"])

    def test_switching_one_off_deletes_its_index_and_leaves_the_others(self):
        self.switch(notes=True, chats=True)
        for source in ("records", "notes", "chats"):
            self.refresh(source)
        older = self.cache / "own-chats.v1-1.sqlite"
        older.write_bytes(b"an older kit's")
        now, went = search_records.switch("chats", False, self.cache, self.environ)
        self.assertEqual((now["chats"], went), (False, True))
        self.assertEqual(sorted(f.name for f in self.cache.glob("*.sqlite")),
                         [search_records.index_name("notes"), search_records.index_name("records")])

    def test_a_build_at_work_as_its_source_is_switched_off_keeps_nothing(self):
        self.switch(chats=True)
        source = self.source("chats")
        self.switch(chats=False)
        with self.assertRaises(search.Missing):
            search_records.refresh(source, self.cache, self.environ)
        self.assertEqual(search_engine.meta(self.cache / source.index), {})


class WhoAsks(Made):
    """A session gets notes and conversations only while the person lets it; a page's Help and the person's own command never mix with that."""

    def setUp(self):
        super().setUp()
        self.note("a.md", "# Brass\n\nA note on brass.\n")
        self.session("one", asked("Is the brass here?"))

    def counts(self, command, **environ):
        for report in (["build"], ["overview", "--words", "brass"]):
            code, data = self.ask(command, *report, **environ)
            if code:
                return data["refusal"]
        return {s["id"]: s["count"] for s in data["sources"] if s["available"]}

    def test_sessions_are_let_in_by_a_switch_of_their_own_looked_at_each_time(self):
        private = {"notes": 1, "chats": 1}
        own = {"records": 0, "answers": 0}
        self.assertEqual(self.counts(record_search), own)
        self.switch(notes=True, chats=True)
        self.assertEqual(self.counts(private_search), {**own, **private})
        self.assertEqual(self.counts(record_search), own, "on for the person is not on for sessions")
        self.switch(sessions=True)
        self.assertEqual(self.counts(record_search), {**own, **private})
        self.switch(chats=False)
        self.assertEqual(self.counts(record_search), {**own, "notes": 1}, "off for the person is off for sessions")
        self.switch(sessions=False)
        self.assertEqual(self.counts(record_search), own)

    def test_opening_group_and_all_are_closed_too_while_the_index_is_there(self):
        self.switch(notes=True, chats=True)
        self.ask(private_search, "build")
        _, mine = self.ask(private_search, "all", "--words", "brass")
        self.assertEqual(mine["count"], 2)
        self.assertEqual(self.ask(record_search, "all", "--words", "brass")[1]["count"], 0)
        one = mine["items"][0]
        where = ["--source", one["source"]]
        self.assertEqual(self.ask(record_search, "group", "--words", "brass", *where, "--group", one["group"])[1]["count"], 0)
        code, data = self.ask(record_search, "open", *where, "--unit", one["unit"], "--spot", str(one["spot"]))
        self.assertEqual((code, data["refusal"]), (3, search_records.NOT_SESSIONS))

    def test_the_persons_own_command_refuses_inside_a_session_and_cannot_be_switched_from_one(self):
        for environ in ({"CLAUDE_CODE_SESSION_ID": "abc"}, {agent_setup.SERVED: "1"}, {agent_setup.SERVED: agent_setup.HELP}):
            self.assertEqual(self.counts(private_search, **environ), search_records.NOT_FOR_AGENTS)
            self.assertEqual(self.ask(private_search, "switch", "--what", "sessions", "--to", "on", **environ)[0], 3)
        self.assertFalse(search_records.choices(self.environ)["sessions"])
        code, data = self.ask(private_search, "switch", "--what", "notes", "--to", "on")
        self.assertEqual((code, data["switches"]["notes"]), (0, True))

    def test_help_on_a_page_gets_neither_whatever_is_on(self):
        self.switch(notes=True, chats=True, sessions=True)
        self.ask(private_search, "build")
        self.assertEqual(self.counts(record_search, **{agent_setup.SERVED: agent_setup.HELP}), {"records": 0, "answers": 0})

    def test_the_server_offers_the_open_command_and_never_the_persons(self):
        kit = manifest()
        for settings in (False, True):
            offered = {(e["command"], e["report"]) for e in mcp.catalogue(True, kit, settings)}
            self.assertTrue({("record-search", r) for r in record_search.REPORTS} <= offered)
            self.assertFalse([o for o in offered if o[0] == "private-search"])
        effects = {r["name"]: (r["effect"], r["offered"]) for c in kit["commands"] if c["name"] == "private-search" for r in c["reports"]}
        self.assertEqual(effects, {**{r: (READS, False) for r in record_search.REPORTS}, "switch": (OWNER_PRESS, False)})

    def test_the_server_and_help_each_say_who_asked(self):
        """Through the real server and the real `mcp call`, as one process each."""
        self.switch(notes=True, sessions=True)
        environ = {**os.environ, **self.environ}
        environ.pop("CLAUDE_CODE_SESSION_ID", None)
        arguments = {"command": "record-search", "report": "build", "form": "json"}
        server = mcp.Server(runner=lambda argv, cwd: mcp.run_report(argv, cwd, environ=environ))
        text, failed = mcp.call_tool(server, "ask_report", arguments)
        self.assertFalse(failed, text)
        state = {s["id"]: s["available"] for s in json.loads(text)["data"]["sources"]}
        self.assertEqual(state, {"records": True, "answers": True, "notes": True, "chats": False})
        ran = subprocess.run([os.sys.executable, "-m", "phobos_modkit", "mcp", "call", "--tool", "ask_report", "--arguments", json.dumps(arguments), "--json"],
                             capture_output=True, encoding="utf-8", env={**environ, "PYTHONPATH": str(mcp.kit_folder())}, stdin=subprocess.DEVNULL)
        told = json.loads(json.loads(ran.stdout)["data"]["text"])
        self.assertEqual({s["id"]: s["available"] for s in told["data"]["sources"]}, {"records": True, "answers": True, "notes": False, "chats": False})


class Words(unittest.TestCase):
    def test_the_reports_read_well_as_markdown(self):
        for of in (record_search, private_search):
            self.assertIn("usage", of._parser().format_help())

    def test_a_cards_questions_and_a_queued_message_are_words_of_a_session(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "s.jsonl"
            card = {"type": "tool_use", "name": "AskUserQuestion", "input": {"questions": [{"question": "Which roof?", "options": [{"label": "Tin"}]}]}}
            queued = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "Make it red", "origin": {"kind": "human"}}}
            peer = {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "from another", "origin": {"kind": "agent"}}}
            file.write_text(said("One question.", card) + "".join(written({"parentUuid": None, **q}) for q in (queued, peer)), encoding="utf-8")
            told = session_records.talk("claude-code", file)
        self.assertEqual([(whose, words) for _, _, whose, words in told["said"]],
                         [(session_records.AGENT, "One question.\n\nWhich roof?\n- Tin"), (session_records.PERSON, "Make it red")])

    def test_what_was_chosen_on_a_card_is_told_under_its_question_and_no_other_tools_answer_is(self):
        card = put(("Which colours?", "Red", "Blue", "Green"), ("Which roof?", "Tin"), ("How high?", "Low"))
        answers = {"Which colours?": ["Red", "Blue"], "Which roof?": "Tin", "Not asked?": "hidden"}
        refused = line("user", message={"content": [{"type": "tool_result", "content": "declined", "is_error": True}]}, toolUseResult="Error: declined")
        like = [{"answers": {"Which roof?": "hidden"}}, {"questions": ["Which roof?"], "answers": {"Which roof?": "hidden"}},
                {"questions": [{"question": "Which roof?"}], "answers": {"Which roof?": "hidden"}}, {"questions": card["input"]["questions"], "answers": {}},
                {"stdout": picked(card, {"Which roof?": "hidden"})}]
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "s.jsonl"
            file.write_text(picked(card, answers, annotations={"Which roof?": {"preview": "hidden", "notes": "painted"}}) + refused + "".join(
                line("user", message={"content": [{"type": "tool_result", "content": "x"}]}, toolUseResult=one) for one in like), encoding="utf-8")
            told = session_records.talk("claude-code", file)
        self.assertEqual([(whose, words) for _, _, whose, words in told["said"]],
                         [(session_records.PICKED, "Which colours?\n\u2192 Red\n\u2192 Blue\n\nWhich roof?\n\u2192 Tin\npainted")])


if __name__ == "__main__":
    unittest.main()
