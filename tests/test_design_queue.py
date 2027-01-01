"""The handoff queue (1.295.0, phobos-rimworld's slice ho-s4, piece ho-s4.1, HO7; the owner's card ho-delivery, "Copy and a queue"):
design-progress queue-add, queue-list, queue-take and queue-brief, one file per handoff in a folder of the Companion's. Synthetic
lists, rules files, games lists and throwaway folders only."""
from datetime import datetime, timezone
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import support
from phobos_modkit import design_progress as dp
from phobos_modkit import design_queue as dq
from test_design_progress import CHANGELOG, PROJECT, write_product
from test_design_progress_handoff import AGENTS, EVERY_SESSION


class Queue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "config" / "designs").mkdir(parents=True)
        (self.base / "other").mkdir()
        self.queue = self.base / "handoffs"
        (self.base / "games.json").write_text(json.dumps({"root": str(self.base), "games": [
            {"id": "sample", "name": "Sample Game", "repositories": ["repo", "other"]}]}), encoding="utf-8")
        self.environ = {"PHOBOS_COMPANION_GAMES": str(self.base / "games.json"), dq.VARIABLE: str(self.queue),
                        "PHOBOS_DECISIONS": str(self.base / "answers"), "PHOBOS_PICKS": str(self.base / "picked"),
                        "PHOBOS_SETTINGS": str(self.base / "no-settings.json"),
                        "PHOBOS_CLAIMS": str(self.base / "claims.json")}
        write_product(self.root, "example-mod", "mod", "ExampleMod", CHANGELOG)
        self.write("config/designs/ab.json", json.dumps(PROJECT))
        self.write("AGENTS.md", AGENTS)
        self.write(".gitmodules", '[submodule "external/kit"]\n\tpath = external/kit\n')
        self.write("external/kit/rules/every-session.md", EVERY_SESSION)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def run_dp(self, *argv, as_json=True):
        out = io.StringIO()
        code = dp.main([*argv, *(["--json"] if as_json else [])], out=out, environ=self.environ)
        return code, (json.loads(out.getvalue())["data"] if as_json else out.getvalue())

    def add(self, wanted, *more):
        return self.run_dp("queue-add", wanted, "--root", str(self.root), *more)

    def test_queue_add_saves_the_handoff_s_own_prompt_in_one_file(self):
        code, data = self.add("ab-s2")
        self.assertEqual(0, code)
        record = data["handoff"]
        self.assertEqual(("repo", "ab", "ab-s2", "build", [], "D'thorga Companion", None),
                         (record["repository"], record["project"], record["slice"], record["mode"], record["stops"],
                          record["queuedBy"], record["taken"]))
        self.assertRegex(record["id"], r"^[0-9]{8}-[0-9]{6}-ab-s2$")
        saved = json.loads((self.queue / f"{record['id']}.json").read_text(encoding="utf-8"))
        self.assertEqual(record, saved)
        self.assertEqual(list(dq.FIELDS), list(saved))
        # The prompt is the one `handoff` prints, never a second rendering.
        _, printed = self.run_dp("handoff", "ab-s2", "--root", str(self.root), as_json=False)
        self.assertEqual(printed.rstrip("\n"), saved["prompt"].rstrip("\n"))
        self.assertEqual([], list(self.queue.glob("*.partial")))

    def test_the_session_that_queued_it_and_the_one_that_took_it_are_kept(self):
        """1.388.0, slice cc-s26. Outside every session nothing is added, so an older kit reads the file as before."""
        self.environ.update(CLAUDE_CODE_SESSION_ID="s-1", CLAUDE_PID="4321")
        record = self.add("ab-s2")[1]["handoff"]
        self.assertEqual(("claude-code", "s-1", 4321), tuple(record["queuedSession"][k] for k in ("program", "id", "pid")))
        self.environ["CLAUDE_CODE_SESSION_ID"] = "s-2"
        taken = self.run_dp("queue-take", "ab-s2", "--by", "session two")[1]["handoff"]
        self.assertEqual(("s-1", "s-2", "session two"), (taken["queuedSession"]["id"], taken["taken"]["session"]["id"], taken["taken"]["by"]))

    def test_modes_a_warning_keeps_its_stops_and_no_go_is_plan(self):
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [
            {"id": "ab-open", "question": "Which hull?", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
             "lean": "a", "why": "made up", "source": "docs/ab.md", "slices": ["ab-yd-s1"]}]}))
        _, warned = self.add("ab-yd-s1")
        self.assertEqual(("build", ["card ab-open"]), (warned["handoff"]["mode"], warned["handoff"]["stops"]))
        _, planned = self.add("ab-s3", "--by", "a session")
        self.assertEqual(("plan", "a session"), (planned["handoff"]["mode"], planned["handoff"]["queuedBy"]))

    def test_refused_built_queued_twice_dropped_and_unknown(self):
        self.assertEqual(1, self.add("ab-s1")[0])  # built
        first = self.add("ab-s2")[1]["handoff"]["id"]
        code, data = self.add("ab-s2.2")  # a piece queues its slice: queued already
        self.assertEqual((1, first), (code, data["existing"]))
        self.assertIn("queued already", data["refusal"])
        for wanted in ("ab-s5", "ab-s99"):
            code, data = self.add(wanted)
            self.assertEqual((1, None), (code, data["existing"]), wanted)
        self.assertEqual(1, len(list(self.queue.glob("*.json"))))

    def test_take_by_id_or_slice_marks_it_and_refuses_a_second_taker(self):
        record = self.add("ab-s2")[1]["handoff"]
        code, data = self.run_dp("queue-take", "ab-s2", "--by", "session one")
        self.assertEqual((0, "session one"), (code, data["handoff"]["taken"]["by"]))
        code, data = self.run_dp("queue-take", record["id"], "--by", "session two")
        self.assertEqual(1, code)
        self.assertIn("taken already, by session one", data["refusal"])
        code, data = self.run_dp("queue-take", record["id"], "--by", "session two", "--force")
        self.assertEqual((0, "session two"), (code, data["handoff"]["taken"]["by"]))
        # Taken, the slice may be queued again; nothing was deleted.
        self.assertEqual(0, self.add("ab-s2")[0])
        self.assertEqual(2, len(list(self.queue.glob("*.json"))))
        self.assertEqual(1, self.run_dp("queue-take", "ab-s9", "--by", "x")[0])
        _, text = self.run_dp("queue-take", "ab-s2", "--by", "session three", as_json=False)
        self.assertIn("# Taken:", text)
        self.assertIn("# Hand off: ab-s2", text)  # the prompt follows, to act on

    def test_list_newest_first_untaken_unless_all_and_bad_files_named(self):
        early = datetime(2026, 12, 20, 1, 0, tzinfo=timezone.utc)
        data, prompt = {"mode": "build", "stops": [], "repository": "repo", "project": {"id": "ab"},
                        "slice": {"id": "ab-s2", "name": "Two"}}, "# A prompt"
        one = dq.add(self.queue, [(data, prompt)], now=early)
        two = dq.add(self.queue, [({**data, "repository": "other", "slice": {"id": "cd-s1", "name": "Other"}}, prompt)],
                     now=early.replace(hour=2))
        dq.take(self.queue, one["id"], "someone")
        (self.queue / "20261220-030000-ab-s7.json").write_text("{not json", encoding="utf-8")
        (self.queue / "20261220-030000-ab-s8.json").write_text(json.dumps({"format": 2}), encoding="utf-8")
        _, listed = self.run_dp("queue-list")
        self.assertEqual(([two["id"]], 1), ([h["id"] for h in listed["handoffs"]], listed["open"]))
        self.assertEqual(["20261220-030000-ab-s7.json", "20261220-030000-ab-s8.json"], [u["file"] for u in listed["unread"]])
        _, every = self.run_dp("queue-list", "--all")
        self.assertEqual([two["id"], one["id"]], [h["id"] for h in every["handoffs"]])
        _, mine = self.run_dp("queue-list", "--all", "--root", str(self.root))
        self.assertEqual([one["id"]], [h["id"] for h in mine["handoffs"]])

    def test_two_in_one_second_get_their_own_files(self):
        now = datetime(2026, 12, 20, 1, 0, tzinfo=timezone.utc)
        data = {"mode": "plan", "stops": [], "repository": "repo", "project": {"id": "ab"}, "slice": {"id": "ab-s2", "name": "x"}}
        first = dq.add(self.queue, [(data, "p")], now=now)
        dq.take(self.queue, first["id"], "someone")
        second = dq.add(self.queue, [(data, "p")], now=now)
        self.assertNotEqual(first["id"], second["id"])
        self.assertRegex(second["id"], r"^[0-9]{8}-[0-9]{6}-2-ab-s2$")
        self.assertTrue(dq.HANDOFF_ID.match(second["id"]))

    def test_brief_and_session_start_read_the_folder_as_screen_notes_does(self):
        self.add("ab-s2")
        dq.add(self.queue, [({"mode": "build", "stops": [], "repository": "other", "project": {"id": "cd"},
                              "slice": {"id": "cd-s1", "name": "Other"}}, "p")])
        _, text = self.run_dp("queue-brief", "--root", str(self.root), as_json=False)
        self.assertIn("Handoffs: 1 queued for repo, not taken yet", text)
        self.assertNotIn("cd-s1", text)
        # A subfolder of a listed repository is that repository; the games list's root, every one; elsewhere, none.
        _, data = self.run_dp("queue-brief", "--root", str(self.root / "config"), "--session-start")
        self.assertEqual(("repo", ["ab-s2"]), (data["repository"], [h["slice"] for h in data["handoffs"]]))
        _, data = self.run_dp("queue-brief", "--root", str(self.base), "--session-start")
        self.assertEqual(["ab-s2", "cd-s1"], sorted(h["slice"] for h in data["handoffs"]))
        with tempfile.TemporaryDirectory() as elsewhere:
            _, text = self.run_dp("queue-brief", "--root", elsewhere, "--session-start", as_json=False)
        self.assertEqual("", text)
        dq.take(self.queue, "ab-s2", "someone")
        _, text = self.run_dp("queue-brief", "--root", str(self.root), as_json=False)
        self.assertEqual("", text)  # nothing untaken: silent

    def test_no_games_list_tells_a_session_start_nothing(self):
        self.add("ab-s2")
        self.environ["PHOBOS_COMPANION_GAMES"] = str(self.base / "missing.json")
        _, data = self.run_dp("queue-brief", "--root", str(self.root), "--session-start")
        self.assertEqual(0, data["open"])

    def test_the_folder_is_the_companion_s_unless_tests_name_one(self):
        self.assertEqual(self.queue, dq.folder(self.environ))
        self.assertEqual("handoffs", dq.folder({"LOCALAPPDATA": str(self.base)}).name)

    def record(self, text, rows=("AB1", "AB3-AB5", "AB9")):
        """The sample list with rows and a record of <text>, ab-s2 queued: what `record_places` says of it."""
        project = json.loads(json.dumps(PROJECT))
        project["project"]["records"] = ["docs/ab.md", "docs/gone.md"]
        next(s for s in project["slices"] if s["id"] == "ab-s2")["rows"] = list(rows)
        self.write("docs/ab.md", text)
        self.write("config/designs/ab.json", json.dumps(project))
        wanted = self.add("ab-s2")[1]["handoff"]["id"]
        return dq.record_places(self.queue, wanted, self.environ)

    def test_a_record_opens_at_its_rows(self):
        said = self.record("# Made up\n\nStatus: AB1 and AB3 are planned; AB10 is not AB9a.\n\n### AB1. The lamp\n\n"
                           "| Row | What |\n| --- | --- |\n| **AB3** | a wick |\n| AB4 | oil, after AB3 |\n")
        self.assertEqual([("AB1", 4, 4), ("AB3", 8, 4), ("AB4", 9, 2)],
                         [(p["row"], p["line"], p["column"]) for p in said["places"]],
                         "a heading first, then a table's own row, never the status line that names it earlier")
        self.assertEqual(["docs/gone.md", "AB9"], said["missing"], "AB9a and AB10 are other rows; AB5 is only part of a range")
        self.assertEqual((["docs/ab.md"], "repo", "ab-s2"), (said["records"], said["repository"], said["slice"]))

    def test_a_slice_built_elsewhere_is_queued_there_and_its_record_opens_at_home(self):
        project = json.loads(json.dumps(PROJECT))
        one = next(s for s in project["slices"] if s["id"] == "ab-s2")
        one.update(rows=["AB1"], touches=[{"repository": "other", "path": "src/"}])
        self.write("docs/ab.md", "# Made up\n\n### AB1. The lamp\n")
        self.write("config/designs/ab.json", json.dumps(project))
        record = self.add("ab-s2")[1]["handoff"]
        self.assertEqual(("other", "repo"), (record["repository"], record["listRepository"]))
        self.assertEqual(1, self.add("ab-s2")[0], "queued already")
        _, data = self.run_dp("queue-brief", "--root", str(self.base / "other"), "--session-start")
        self.assertEqual(["ab-s2"], [h["slice"] for h in data["handoffs"]])
        self.assertEqual(0, self.run_dp("queue-brief", "--root", str(self.root), "--session-start")[1]["open"])
        said = dq.record_places(self.queue, record["id"], self.environ)
        self.assertEqual(("repo", [("AB1", 2)]), (said["repository"], [(p["row"], p["line"]) for p in said["places"]]))

    def test_a_handoff_saved_before_1_312_is_its_own_repository_s(self):
        record = self.add("ab-s2")[1]["handoff"]
        path = self.queue / f"{record['id']}.json"
        path.write_text(json.dumps({k: v for k, v in record.items() if k != "listRepository"}), encoding="utf-8")
        found, unread = dq.read_all(self.queue)
        self.assertEqual(([], "repo"), (unread, found[0]["listRepository"]))

    def test_a_row_named_only_in_passing_is_still_found(self):
        said = self.record("# Made up\n\nAs for AB1, see below.\n", rows=["AB1"])
        self.assertEqual([("AB1", 2)], [(p["row"], p["line"]) for p in said["places"]])

    def test_a_record_that_cannot_be_opened_says_why(self):
        with self.assertRaisesRegex(dq.QueueError, "no queued handoff is nothing"):
            dq.record_places(self.queue, "nothing", self.environ)
        wanted = self.add("ab-s2")[1]["handoff"]["id"]
        with self.assertRaisesRegex(dq.QueueError, "not on D'thorga Companion's games list"):
            (self.base / "games.json").write_text(json.dumps({"games": []}), encoding="utf-8")
            dq.record_places(self.queue, wanted, self.environ)

    def test_a_range_of_rows(self):
        self.assertEqual(["LC7", "LC8", "LC9"], dq.each_row("LC7-LC9"))
        for single in ("LC7a", "LC7-LD9", "LC9-LC7", "LC1-LC999"):
            self.assertEqual([single], dq.each_row(single))

    def test_what_an_editor_gives_a_session_starts_by_taking_it(self):
        record = self.add("ab-s2")[1]["handoff"]
        given = dq.to_give(record)
        first, rest = given.split("\n\n", 1)
        self.assertNotIn("\n", first, "one line")
        self.assertIn(f"queue-take {record['id']} --by", first)
        self.assertTrue(rest.startswith(record["prompt"].rstrip() + "\n\n"), "the prompt follows whole")
        self.assertIn(" ideas leave --by ", rest.splitlines()[-1], "an unlisted idea may be left as it ends")
        short = dq.to_give_short(record)
        self.assertEqual((2, first), (len(short.splitlines()), short.splitlines()[0]))
        self.assertNotIn(record["prompt"], short)

    def test_several_slices_are_one_handoff_found_by_any_of_them(self):
        project = json.loads(json.dumps(PROJECT))
        next(s for s in project["slices"] if s["id"] == "ab-s3")["go"] = {"date": "2026-12-18", "words": "Go"}
        self.write("config/designs/ab.json", json.dumps(project))
        code, said = self.run_dp("queue-add", "ab-s2", "ab-s3", "--root", str(self.root), "--name", "Two in one")
        self.assertEqual(0, code, said)
        record = said["handoff"]
        self.assertEqual(("ab-s2", ["ab-s3"], "Two in one", "ab-s2, ab-s3: Two in one"), (record["slice"], record["slices"], record["name"], dq.called(record)))
        self.assertTrue(record["prompt"].startswith("# One handoff for 2 slices"))
        self.assertIn("The handoff of slice 2 of 2:", record["prompt"])
        code, said = self.run_dp("queue-add", "ab-s3", "--root", str(self.root))
        self.assertEqual((1, record["id"]), (code, said["existing"]))
        self.assertEqual(1, self.run_dp("queue-add", "ab-s2", "ab-s2", "--root", str(self.root))[0])
        self.assertEqual(record["id"], self.run_dp("queue-take", "ab-s3", "--by", "A")[1]["handoff"]["id"])

    def test_a_press_takes_the_place_of_one_that_was_prepared_by_itself_until_it_is_opened(self):
        data = {"mode": "build", "stops": [], "repository": "repo", "slice": {"id": "ab-s2", "name": "Two"}, "project": {"id": "ab"}}
        first = dq.add(self.queue, [(data, "p")], prepared=True)
        with self.assertRaises(dq.QueueError):
            dq.add(self.queue, [(data, "p")], prepared=True)
        second = dq.add(self.queue, [(data, "p")], words="My way")
        found = {h["id"]: h for h in dq.read_all(self.queue)[0]}
        self.assertEqual((True, None), (found[first["id"]]["notNeeded"], found[second["id"]]["taken"]))
        dq.not_needed(self.queue, second["id"])
        third = dq.add(self.queue, [(data, "p")], prepared=True)
        dq.opened(self.queue, third["id"])
        with self.assertRaises(dq.QueueError):
            dq.add(self.queue, [(data, "p")])

    def test_what_one_session_could_not_build_is_not_joined(self):
        part = lambda sid, where="repo", mode="build": ({"mode": mode, "stops": [], "repository": where, "slice": {"id": sid, "name": sid}, "project": {"id": "ab"}}, "p")
        for parts, words in (([part("ab-s1"), part("ab-s2", "other")], "one session works in one of them"), ([part("ab-s1"), part("ab-s2", mode="plan")], "no go"),
                             ([part(f"ab-s{n}") for n in range(1, 8)], "room for 6")):
            with self.assertRaisesRegex(dq.QueueError, words):
                dq.add(self.queue, parts)


class OwnWords(Queue):
    """1.382.0, phobos-rimworld's slice cc-s5: a handoff that needs no design list, and what the Sessions page asks."""

    def setUp(self):
        super().setUp()
        self.environ = {**support.isolated_environ(self.base), "CLAUDE_CONFIG_DIR": str(self.base / "claude"), **self.environ}

    def written(self, name="Fix the gate", words="Look at the log first.\nThen mend it.", root=None):
        out = io.StringIO()
        code = dp.main(["queue-write", "--root", str(root or self.base / "other"), "--name", name, "--json"], out, self.environ, io.BytesIO(words.encode()))
        return code, json.loads(out.getvalue())["data"]

    def page(self):
        return self.run_dp("queue-page", "--no-redact")[1]

    def beside(self):
        return {h["id"]: h for h in self.run_dp("queue-beside")[1]["handoffs"]}

    def test_it_is_written_listed_told_of_and_taken_like_any_other(self):
        code, data = self.written()
        record = data["handoff"]
        self.assertEqual((0, 2, "other", ""), (code, record["format"], record["repository"], record["slice"]))
        self.assertRegex(record["id"], r"^[0-9]{8}-[0-9]{6}-own$")
        self.assertEqual([record["id"]], [h["id"] for h in self.run_dp("queue-list")[1]["handoffs"]])
        self.assertIn("Fix the gate", self.run_dp("queue-brief", "--root", str(self.base / "other"), as_json=False)[1])
        code, said = self.run_dp("queue-take", record["id"], "--by", "session one", as_json=False)
        self.assertTrue(said.endswith("Look at the log first.\nThen mend it.\n"), said)
        self.assertEqual([], self.page()["handoffs"])

    def test_a_session_starting_in_its_folder_is_told_with_no_games_list(self):
        self.environ["PHOBOS_COMPANION_GAMES"] = str(self.base / "none.json")
        self.written()
        self.assertEqual("other", self.run_dp("queue-brief", "--root", str(self.base / "other"), "--session-start")[1]["repository"])
        self.assertEqual(0, self.run_dp("queue-brief", "--root", str(self.root), "--session-start")[1]["open"])

    def test_its_folder_is_known_through_a_link_too(self):
        """1.383.1: GitHub's Windows gives its temporary folder by a short name, and nothing was told."""
        self.environ["PHOBOS_COMPANION_GAMES"] = str(self.base / "none.json")
        self.written()
        link = self.base / "linked"
        if sys.platform == "win32":
            import _winapi
            _winapi.CreateJunction(str(self.base / "other"), str(link))
            self.addCleanup(link.rmdir)                             # the link alone, before its folder goes
        else:
            link.symlink_to(self.base / "other", target_is_directory=True)
        self.assertEqual("other", self.run_dp("queue-brief", "--root", str(link), "--session-start")[1]["repository"])

    def test_what_is_refused(self):
        self.assertIn("a name", self.written(name="  ")[1]["refusal"])
        self.assertIn("needs words", self.written(words=" \n")[1]["refusal"])
        self.assertIn("not a folder", self.written(root=self.base / "nowhere")[1]["refusal"])
        self.assertIn("60000", self.written(words="x" * 60001)[1]["refusal"])
        wanted = self.written()[1]["handoff"]["id"]
        with self.assertRaisesRegex(dq.QueueError, "somebody's own words"):
            dq.record_places(self.queue, wanted, self.environ)

    def test_the_page_gives_each_its_folder_and_its_words(self):
        self.add("ab-s2")
        self.written()
        data = self.page()
        self.assertEqual([("other", True), ("repo", False)], sorted((h["repository"], h["own"]) for h in data["handoffs"]))
        for h in data["handoffs"]:
            self.assertEqual(Path(h["folder"]).resolve(), (self.base / h["repository"]).resolve())
            self.assertIn(h["prompt"].rstrip(), h["give"])
        self.assertEqual({"repo", "other"}, {p["name"] for p in data["projects"]})
        self.assertEqual("project", data["opensIn"])
        self.environ["PHOBOS_HANDOFF_OPENS_IN"] = "both"
        self.assertEqual("both", self.page()["opensIn"])

    @unittest.skipUnless(importlib.util.find_spec("lsprotocol") and importlib.util.find_spec("pygls"), "pygls is not installed")
    def test_the_editors_show_it_before_its_name_as_somebody_s_own_words(self):
        from phobos_modkit.lsp import server
        wanted = self.written()[1]["handoff"]["id"]
        self.assertEqual("In your own words", server.handoffs(self.environ)["handoffs"][0]["slice"])
        self.assertIn("own words", server.handoff_record(wanted, self.environ)["refusal"])

    def test_opened_is_not_taken(self):
        wanted = self.add("ab-s2")[1]["handoff"]["id"]
        self.assertEqual(0, self.run_dp("queue-opened", wanted)[0])
        shown = self.page()["handoffs"][0]
        self.assertTrue(shown["opened"]["time"])
        self.assertIsNone(shown["taken"])
        self.assertEqual(0, self.run_dp("queue-take", wanted, "--by", "session one")[0])
        self.assertIn("by session one", self.run_dp("queue-opened", wanted)[1]["refusal"])

    def test_not_needed_leaves_the_page_and_deletes_nothing(self):
        wanted = self.add("ab-s2")[1]["handoff"]["id"]
        self.assertEqual(0, self.run_dp("queue-not-needed", wanted)[0])
        self.assertEqual([], self.page()["handoffs"])
        self.assertEqual(1, len(list(self.queue.glob("*.json"))))
        self.assertIn("not needed", self.run_dp("queue-take", wanted, "--by", "x")[1]["refusal"])
        self.assertNotIn("notNeeded", self.run_dp("queue-take", wanted, "--by", "x", "--force")[1]["handoff"])
        self.assertEqual(0, self.add("ab-s2")[0], "its slice may be queued again")

    def test_what_runs_beside_what_is_the_plan_s_own_word_read_from_either_end(self):
        def one(number, touches, after=()):
            return {"id": f"cd-s{number}", "name": f"Piece {number}", "state": "firm", "go": {"date": "2026-12-18", "words": "Go"}, "after": list(after), "touches": touches}
        self.write("config/designs/cd.json", json.dumps({"schemaVersion": 1, "project": {"id": "cd", "title": "Made up", "records": ["docs/ab.md"]}, "slices": [
            one(1, ["src/A.cs"]), one(2, ["src/A.cs", "src/B.cs"]), one(3, ["src/C.cs"]), one(4, []), one(5, ["src/D.cs"], ["cd-s3"]), one(6, ["src/C.cs"])]}))
        ids = {n: self.add(f"cd-s{n}")[1]["handoff"]["id"] for n in (1, 2, 3, 4, 5)}
        own = self.written()[1]["handoff"]["id"]
        found = self.beside()

        def told(n):
            return [(c["kind"], c["with"]) for c in found[ids[n]]["clashes"]]
        self.assertEqual([("files", "cd-s2")], told(1))
        self.assertEqual([("files", "cd-s1")], told(2))
        self.assertIn("src/A.cs", found[ids[1]]["clashes"][0]["words"])
        self.assertEqual([("waitsForIt", "cd-s5")], told(3), "cd-s6 changes the same file, and nobody lined it up")
        self.assertEqual([("after", "cd-s3")], told(5))
        self.assertEqual(("noTouches", "own", None), (found[ids[4]]["unknown"], found[own]["unknown"], found[ids[1]]["unknown"]))
        self.run_dp("queue-take", ids[1], "--by", "session one")
        self.assertEqual("session one", self.beside()[ids[2]]["clashes"][0]["taken"], "one at work still counts")
        self.run_dp("queue-not-needed", ids[2])
        self.assertNotIn(ids[2], self.beside())


if __name__ == "__main__":
    unittest.main()
