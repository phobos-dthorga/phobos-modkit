"""Several mods at once (1.210.0): a batch's plan (order, blockers, libraries, holds, going public, the two checks that are
settings) and its run (one by one, a failure skipping only the mods that need it), on a made-up RimWorld repository with a remote.

Nothing here reaches Steam: the sender is a stand-in that says yes or no for each mod. Mods, names and item IDs are made up."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401
from phobos_modkit.games import publish_adapters
from phobos_modkit.steam.publish import batch, cli, notes, senders, upload
from phobos_modkit.steam.publish.project import Project, PublishError
from test_steam_publish import ABOUT, CHANGELOG, PAGE, git

IDS = {"Base": "3900000011", "Content": "3900000012", "Other": "3900000013"}


class Sender:
    """Stands in for a Steam sender: refuses the mods named in failing, says yes to the rest, and records what it was given."""
    name = "steam"

    def __init__(self, failing=()):
        self.failing, self.sent = set(failing), []

    def ready(self, project, request, saved, environ):
        return {}

    def send(self, job, say):
        self.sent.append((job.manifest["mod"], job.visibility))
        return senders.Outcome(ok=job.manifest["mod"] not in self.failing, sets_extras=True)


class Batches(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.remote = Path(self.tmp.name) / "remote.git"
        self.cache = Path(self.tmp.name) / "cache"
        self.environ = {"PHOBOS_TEST_VERDICTS": str(Path(self.tmp.name) / "verdicts.jsonl")}
        for mod in ("Base", "Content", "Other"):
            self.write(f"mods/{mod}/About/About.xml", ABOUT.format(mod=mod, version="0.3.0"))
            self.write(f"mods/{mod}/About/Preview.png", "not really a picture")
            self.write(f"mods/{mod}/CHANGELOG.md", CHANGELOG.format(mod=mod))
            self.write(f"workshop/{mod}/page.bbcode", PAGE.format(mod=mod, version="0.3.0"))
        mods = {mod: {"itemId": IDS[mod], "requires": ["Base"] if mod == "Content" else [], "hold": None,
                      "uploadedVersion": "0.2.0", "uploadedVisibility": "private"} for mod in ("Base", "Content", "Other")}
        self.write("config/workshop-publishing.json", json.dumps({"appId": "294100", "mods": mods}, indent=2) + "\n")
        self.write(".gitignore", ".local/\n")
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        notes.run(self.load(), write=True)
        self.commit()
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True, capture_output=True)
        git(self.root, "remote", "add", "origin", str(self.remote))
        git(self.root, "push", "-q", "-u", "origin", "main")
        self.project = self.load()
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "change", "--allow-empty")

    def load(self):
        return Project.load(self.root, publish_adapters(), cache_folder=self.cache)

    def plan(self, mods=None, public=False, **checks):
        return batch.plan(self.project, mods, public, batch.Checks(**{"installed": False, **checks}), self.environ)

    def rows(self, found):
        return {r["mod"]: r for r in found["mods"]}

    def set_item(self, mod, **values):
        self.project.mods[mod].update(values)
        self.project.save()
        self.commit()
        git(self.root, "push", "-q")

    # ---- the plan ----

    def test_every_waiting_mod_is_chosen_libraries_first(self):
        found = self.plan()
        self.assertEqual(found["order"], ["Base", "Other", "Content"])
        rows = self.rows(found)
        self.assertEqual({r["operation"] for r in rows.values()}, {"update"})
        self.assertEqual({r["sendAs"] for r in rows.values()}, {"private"})
        self.assertEqual(found["checks"], {"installed": "off", "verdicts": "off"})

    def test_a_mod_with_nothing_new_is_not_chosen(self):
        self.set_item("Other", uploadedVersion="0.3.0")
        rows = self.rows(self.plan())
        self.assertEqual(rows["Other"]["state"], batch.NOT_CHOSEN)
        self.assertEqual(self.rows(self.plan(["Other"]))["Other"]["state"], batch.NOTHING)

    def test_a_library_steam_has_older_blocks_unless_it_is_in_the_batch(self):
        rows = self.rows(self.plan(["Content"]))
        self.assertEqual(rows["Content"]["state"], batch.BLOCKED)
        self.assertIn("It needs Base 0.3.0 from the repository, and Steam has 0.2.0", rows["Content"]["blockers"][0])
        self.assertEqual(self.rows(self.plan(["Base", "Content"]))["Content"]["state"], batch.GO)
        self.set_item("Base", uploadedVersion="0.3.0")
        self.assertEqual(self.rows(self.plan(["Content"]))["Content"]["state"], batch.GO)

    def test_a_blocked_library_blocks_what_needs_it(self):
        self.write("mods/Base/About/Extra.xml", "<Defs />\n")
        rows = self.rows(self.plan())
        self.assertIn("Work on it is not committed (1 file, such as mods/Base/About/Extra.xml)", rows["Base"]["blockers"])
        self.assertEqual(rows["Content"]["blockers"], ["It needs Base, which is blocked in this batch"])
        self.assertEqual(rows["Other"]["state"], batch.GO)

    def test_unpushed_work_and_a_branch_with_no_remote_block(self):
        self.write("mods/Other/About/Extra.xml", "<Defs />\n")
        self.commit()
        rows = self.rows(self.plan())
        self.assertEqual(rows["Other"]["blockers"], ["1 commit on it is not pushed to origin/main"])
        self.assertEqual(rows["Base"]["state"], batch.GO)
        git(self.root, "branch", "--unset-upstream")
        rows = self.rows(self.plan())
        self.assertIn("The branch has no copy on a remote", rows["Base"]["blockers"][0])

    def test_the_catalogue_and_release_notes_never_block(self):
        self.write("workshop/Other/releases/0.9.0.bbcode", "made by an upload\n")
        self.project.mods["Other"]["uploadedVersion"] = "0.1.0"
        self.project.save()
        self.assertEqual(self.rows(self.plan())["Other"]["state"], batch.GO)

    def test_a_held_mod_goes_up_only_privately_after_a_yes_past_its_hold(self):
        self.set_item("Other", hold="Held: waiting for a look")
        row = self.rows(self.plan())["Other"]
        self.assertEqual(row["state"], batch.BLOCKED)
        self.assertIn("after a yes past its hold", row["blockers"][0])
        row = self.rows(self.plan(public=True, past_hold=True))["Other"]
        self.assertEqual((row["state"], row["sendAs"], row["pastHold"]), (batch.GO, "private", True))
        self.assertIn("Held, so it goes up private, not public", row["notes"])
        self.set_item("Other", uploadedVisibility="public")
        row = self.rows(self.plan(past_hold=True))["Other"]
        self.assertIn("a held mod goes up only privately", row["blockers"][0])

    def test_going_public_needs_the_whole_repository_committed(self):
        found = self.plan(public=True)
        self.assertEqual({r["sendAs"] for r in found["mods"]}, {"public"})
        self.assertEqual(found["order"], ["Base", "Other", "Content"])
        self.write("docs/notes.md", "a note\n")
        rows = self.rows(self.plan(public=True))
        self.assertIn("needs every change in the repository committed", rows["Base"]["blockers"][0])
        self.assertEqual(self.rows(self.plan())["Base"]["state"], batch.GO)

    def test_public_makes_an_item_already_up_to_date_public(self):
        self.set_item("Other", uploadedVersion="0.3.0")
        row = self.rows(self.plan(["Other"], public=True))["Other"]
        self.assertEqual((row["state"], row["sendAs"]), (batch.GO, "public"))

    def test_a_new_item_goes_up_private(self):
        self.project.mods["Other"] = {"itemId": None, "requires": [], "hold": None}
        self.project.save()
        self.commit()
        git(self.root, "push", "-q")
        row = self.rows(self.plan(public=True))["Other"]
        self.assertEqual((row["operation"], row["sendAs"]), ("create", "private"))

    def test_the_fingerprint_follows_what_a_yes_is_for(self):
        first = self.plan()["fingerprint"]
        self.assertEqual(first, self.plan()["fingerprint"])
        self.assertNotEqual(first, self.plan(public=True)["fingerprint"])
        self.assertNotEqual(first, self.plan(["Base"])["fingerprint"])

    def test_test_rows_without_a_verdict_block_when_that_check_is_on(self):
        self.write("config/test-evidence.json", json.dumps({"doc": "docs/tests.md", "rows": {},
                                                           "versionNames": {"Other": ["Other"]}}))
        self.write("docs/tests.md", "## Tests\n\n| # | What | Passes when |\n| --- | --- | --- |\n"
                                    "| 1 | **Signs** in Other 0.3.0 | they show |\n| 2 | **Old** in Other 0.2.0 | x |\n")
        self.commit()
        git(self.root, "push", "-q")
        self.assertEqual(self.rows(self.plan())["Other"]["state"], batch.GO)
        row = self.rows(self.plan(verdicts=True))["Other"]
        self.assertEqual(row["blockers"], ["1 of its 1 test rows for 0.3.0 have no verdict (rows 1)"])
        Path(self.environ["PHOBOS_TEST_VERDICTS"]).write_text(
            json.dumps({"row": "1", "verdict": "passed", "time": "2026-12-07T10:00:00"}) + "\n", encoding="utf-8")
        self.assertEqual(self.rows(self.plan(verdicts=True))["Other"]["state"], batch.GO)

    def test_an_installed_copy_that_differs_blocks_when_that_check_is_on(self):
        game = Path(self.tmp.name) / "game"
        for mod in ("Base", "Content"):
            for name in ("About/About.xml", "About/Preview.png", "CHANGELOG.md"):
                (game / mod / name).parent.mkdir(parents=True, exist_ok=True)
                (game / mod / name).write_bytes((self.root / "mods" / mod / name).read_bytes())
        (game / "Content" / "CHANGELOG.md").write_text("older\n", encoding="utf-8")

        class Place:
            root, config = self.root, {"mods": "mods"}

            def installed(self, folder):
                return game / folder

            def source(self, folder):
                return self.root / "mods" / folder

        with mock.patch("phobos_modkit.installs.place", return_value=Place()):
            rows = self.rows(self.plan(installed=True))
        self.assertEqual(rows["Base"]["state"], batch.GO)
        self.assertIn("differs from the repository in 1 file", rows["Content"]["blockers"][0])
        self.assertIn("not installed in the game", rows["Other"]["blockers"][0])
        self.assertIn("cannot be compared here", self.plan(installed=True)["checks"]["installed"])

    # ---- the run ----

    def run_batch(self, sender, **options):
        return batch.run(self.project, options.pop("mods", None), self.lines.append, environ=self.environ, sender=sender,
                         checks=batch.Checks(installed=False), **options)

    def test_a_failure_skips_only_what_needs_it(self):
        sender = Sender(failing={"Base"})
        _, results = self.run_batch(sender)
        outcomes = {r["mod"]: r["outcome"] for r in results}
        self.assertEqual(outcomes, {"Base": batch.FAILED, "Content": batch.SKIPPED, "Other": batch.SENT})
        self.assertEqual(sender.sent, [("Base", "private"), ("Other", "private")])
        self.assertIn("Skipped: it needs Base, which did not go up", [r["why"] for r in results if r["mod"] == "Content"][0])
        self.assertEqual(self.project.mods["Other"]["uploadedVersion"], "0.3.0")
        self.assertEqual(self.project.mods["Base"]["uploadedVersion"], "0.2.0")
        self.assertTrue(batch.failed(results))
        self.assertIn("Batch finished: 1 sent, 1 failed, 1 skipped, 0 left out.", self.lines[-1])

    def test_a_public_batch_sends_each_item_public(self):
        sender = Sender()
        _, results = self.run_batch(sender, public=True)
        self.assertEqual(sender.sent, [("Base", "public"), ("Other", "public"), ("Content", "public")])
        self.assertFalse(batch.failed(results))

    def test_a_changed_plan_is_refused_and_a_what_if_sends_nothing(self):
        sender = Sender()
        shown = self.plan()["fingerprint"]
        with self.assertRaisesRegex(PublishError, "plan changed since it was shown"):
            self.run_batch(sender, expect=shown, public=True)
        _, results = self.run_batch(sender, expect=shown, what_if=True)
        self.assertEqual({r["outcome"] for r in results}, {batch.WOULD})
        self.assertEqual(sender.sent, [])
        self.assertIn("What-if: nothing built, prepared or uploaded.", self.lines)

    def test_one_build_that_fails_fails_each_mod_it_builds(self):
        self.project.layout["build"] = ["build-tool", "--everything"]
        calls = []
        build = lambda command, cwd, **_: calls.append(command) or subprocess.CompletedProcess(command, 1)
        _, results = self.run_batch(Sender(), build_run=build)
        self.assertEqual(len(calls), 1)
        self.assertEqual({r["outcome"] for r in results}, {batch.FAILED, batch.SKIPPED})

    def test_one_build_names_every_mod_of_the_batch(self):
        self.project.layout["build"] = ["build-tool", "--only", "{mods}"]
        calls = []
        build = lambda command, cwd, **_: calls.append(command) or subprocess.CompletedProcess(command, 0)
        _, results = self.run_batch(Sender(), build_run=build)
        self.assertEqual(calls, [["build-tool", "--only", "Base", "Other", "Content"]])
        self.assertFalse(batch.failed(results))
        self.assertIn("Building (at most 10 minutes)…", self.lines)
        self.assertIn("Waiting for Steam…", self.lines)

    def test_a_build_over_its_time_is_stopped_and_fails_its_mods(self):
        self.project.layout["build"] = ["build-tool"]
        seen = {}

        def build(command, cwd, timeout=None, **_):
            seen["timeout"] = timeout
            raise subprocess.TimeoutExpired(command, timeout)
        _, results = self.run_batch(Sender(), build_run=build)
        self.assertEqual(seen["timeout"], upload.BUILD_SECONDS)
        self.assertEqual({r["outcome"] for r in results}, {batch.FAILED, batch.SKIPPED})
        self.assertIn("was stopped", [r["why"] for r in results if r["outcome"] == batch.FAILED][0])

    def test_each_run_writes_a_log_that_survives_it(self):
        logs = Path(self.tmp.name) / "logs"
        self.environ[batch.LOG_KEY] = str(logs)
        self.run_batch(Sender())
        written = list(logs.glob("batch-*.log"))
        self.assertEqual(len(written), 1)
        text = written[0].read_text(encoding="utf-8")
        self.assertIn("This run's log:", text)
        self.assertIn("Batch finished:", text)

    def test_the_command_line_plan_and_what_if(self):
        out = io.StringIO()
        code = cli.main(["batch-plan", "--root", str(self.root), "--no-check-installed", "--json"], out=out,
                        environ=self.environ)
        data = json.loads(out.getvalue())["data"]
        self.assertEqual((code, data["order"]), (0, ["Base", "Other", "Content"]))
        out = io.StringIO()
        code = cli.main(["batch-run", "Other", "--root", str(self.root), "--no-check-installed", "--what-if", "--expect",
                         "0000", "--json"], out=out, environ=self.environ)
        self.assertEqual(code, 1)
        self.assertIn("plan changed", json.loads(out.getvalue())["data"]["refusal"])


if __name__ == "__main__":
    unittest.main()
