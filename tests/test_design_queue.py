"""The handoff queue (1.295.0, phobos-rimworld's slice ho-s4, piece ho-s4.1, HO7; the owner's card ho-delivery, "Copy and a queue"):
design-progress queue-add, queue-list, queue-take and queue-brief, one file per handoff in a folder of the Companion's. Synthetic
lists, rules files, games lists and throwaway folders only."""
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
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
        one = dq.add(self.queue, data, prompt, now=early)
        two = dq.add(self.queue, {**data, "repository": "other", "slice": {"id": "cd-s1", "name": "Other"}}, prompt,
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
        first = dq.add(self.queue, data, "p", now=now)
        dq.take(self.queue, first["id"], "someone")
        second = dq.add(self.queue, data, "p", now=now)
        self.assertNotEqual(first["id"], second["id"])
        self.assertRegex(second["id"], r"^[0-9]{8}-[0-9]{6}-2-ab-s2$")
        self.assertTrue(dq.HANDOFF_ID.match(second["id"]))

    def test_brief_and_session_start_read_the_folder_as_screen_notes_does(self):
        self.add("ab-s2")
        dq.add(self.queue, {"mode": "build", "stops": [], "repository": "other", "project": {"id": "cd"},
                            "slice": {"id": "cd-s1", "name": "Other"}}, "p")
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


if __name__ == "__main__":
    unittest.main()
