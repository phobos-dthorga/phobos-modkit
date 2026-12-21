"""An upload's records committed and pushed by the upload itself (1.257.0), on a made-up repository with a bare remote.

Nothing reaches Steam or GitHub: SteamCMD is a stand-in, and the remote is a bare repository in a temporary folder."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import support  # noqa: F401
from phobos_modkit.games import publish_adapters
from phobos_modkit.steam.publish import notes, record_commits, stage, upload
from phobos_modkit.steam.publish.project import Project

from test_steam_publish_image_tags import ABOUT, CHANGELOG, Clock, SteamCmd, git

PAGE = """[h1]Example Base[/h1]
[b]Version:[/b] {version}
[b]Publication status:[/b] Not published yet

What it does.
"""
CATALOGUE = "config/workshop-publishing.json"


class RecordCommitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.remote = Path(self.tmp.name) / "remote.git"
        self.cache = Path(self.tmp.name) / "cache"
        self.steamcmd = Path(self.tmp.name) / "steamcmd" / "steamcmd.exe"
        self.steamcmd.parent.mkdir()
        self.steamcmd.write_bytes(b"stand-in")
        self.write("mods/Base/About/About.xml", ABOUT.format(version="0.3.0"))
        self.write("mods/Base/About/Preview.png", "not really a picture")
        self.write("mods/Base/CHANGELOG.md", CHANGELOG)
        self.write("workshop/Base/page.bbcode", PAGE.format(version="0.3.0"))
        self.write("notes/elsewhere.md", "another session's work\n")
        self.catalogue(commitRecords=True)
        self.write(".gitignore", ".local/\n")
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        notes.run(self.load(), write=True)
        self.commit_all()
        subprocess.run(["git", "init", "-q", "--bare", str(self.remote)], check=True, capture_output=True)
        git(self.root, "remote", "add", "origin", str(self.remote))
        git(self.root, "push", "-q", "-u", "origin", "main")
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def catalogue(self, **layout):
        catalogue = {"appId": "294100", "layout": {"exclude": ["*.record.md"], **layout},
                     "mods": {"Base": {"itemId": None, "requires": [], "hold": None}}}
        self.write(CATALOGUE, json.dumps(catalogue, indent=2) + "\n")

    def commit_all(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "change", "--allow-empty")

    def load(self):
        return Project.load(self.root, publish_adapters(), cache_folder=self.cache)

    def upload(self, project=None, records=None):
        project = project or self.load()
        stage.prepare(project, "Base")
        request = upload.Request("Base", "create", steam_user="example", steamcmd=str(self.steamcmd))
        upload.upload(project, request, self.lines.append, SteamCmd(), Clock(), environ={}, records=records)
        return project

    def status(self):
        return git(self.root, "status", "--porcelain").stdout

    def remote_log(self):
        return git(self.remote, "log", "-1", "--format=%s", "main").stdout.strip()

    def test_the_upload_commits_and_pushes_its_record_by_name(self):
        self.write("notes/elsewhere.md", "another session's work, still being written\n")
        self.upload()
        self.assertEqual(self.remote_log(), "Record the Workshop uploads of 14 Dec 2026: Base 0.3.0 (private)")
        changed = git(self.root, "show", "--name-only", "--format=", "HEAD").stdout.split()
        self.assertIn(CATALOGUE, changed)
        self.assertNotIn("notes/elsewhere.md", changed)
        self.assertEqual(self.status().strip(), "M notes/elsewhere.md")      # left changed, and never staged
        self.assertTrue(any(line.startswith("Committed the upload's record as") for line in self.lines), self.lines)
        self.assertIn("Pushed it to origin main.", self.lines)
        self.assertFalse(any("(commit it)" in line for line in self.lines), self.lines)

    def test_a_catalogue_already_changed_is_left_for_the_owner(self):
        self.catalogue(commitRecords=True, pageMaxBytes=7400)     # someone else's edit, not yet committed
        head = git(self.root, "rev-parse", "HEAD").stdout
        self.upload()
        self.assertEqual(git(self.root, "rev-parse", "HEAD").stdout, head)
        self.assertTrue(any(line.startswith(f"Warning: not committed: {CATALOGUE} already had uncommitted changes") for line in self.lines),
                        self.lines)

    def test_without_the_layout_key_nothing_is_committed(self):
        self.catalogue()
        self.commit_all()
        git(self.root, "push", "-q", "origin", "main")
        head = git(self.root, "rev-parse", "HEAD").stdout
        self.upload()
        self.assertEqual(git(self.root, "rev-parse", "HEAD").stdout, head)
        self.assertIn(CATALOGUE, self.status())
        self.assertTrue(any("(commit it)" in line for line in self.lines), self.lines)

    def test_a_commit_the_guard_refuses_leaves_the_files_changed_and_unstaged(self):
        hooks = self.root / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        (hooks / "pre-commit").write_text("#!/bin/sh\necho the gate failed >&2\nexit 1\n", encoding="utf-8", newline="\n")
        (hooks / "pre-commit").chmod(0o755)
        head = git(self.root, "rev-parse", "HEAD").stdout
        self.upload()
        self.assertEqual(git(self.root, "rev-parse", "HEAD").stdout, head)
        self.assertIn(f" M {CATALOGUE}", self.status())
        self.assertEqual(git(self.root, "diff", "--cached", "--name-only").stdout, "")
        self.assertTrue(any("Warning: not committed: the commit was refused (the gate failed)" in line for line in self.lines),
                        self.lines)

    def test_a_refused_push_keeps_the_commit(self):
        git(self.root, "remote", "set-url", "origin", str(Path(self.tmp.name) / "no-such-remote.git"))
        project = self.load()
        project.layout["imageRemote"] = "origin"
        before = record_commits.snapshot(project, self.lines.append)
        stage.record_item_id(project, "Base", "3900000001")
        stage.record_uploaded_version(project, "Base", "0.3.0", "private")
        head = upload.commit_records(project, before, [("Base", "0.3.0", "private", [])], Clock(), self.lines.append)
        self.assertEqual(git(self.root, "rev-parse", "HEAD").stdout.strip(), head)
        self.assertTrue(any(line.startswith("Warning: not pushed: git push to origin was refused") for line in self.lines), self.lines)

    def test_records_gathered_by_a_caller_are_one_commit(self):
        project = self.load()
        before = record_commits.snapshot(project, self.lines.append)
        records = []
        head = git(self.root, "rev-parse", "HEAD").stdout
        self.upload(project, records)
        self.assertEqual(git(self.root, "rev-parse", "HEAD").stdout, head)   # the caller commits, not the upload
        self.assertEqual([r[:3] for r in records], [("Base", "0.3.0", "private")])
        upload.commit_records(project, before, records, Clock(), self.lines.append)
        self.assertEqual(git(self.root, "rev-list", "--count", f"{head.strip()}..HEAD").stdout.strip(), "1")
        self.assertEqual(self.remote_log(), "Record the Workshop uploads of 14 Dec 2026: Base 0.3.0 (private)")

    def guard(self):
        """The repository's commit guard as phobos-rimworld's .githooks/pre-commit runs it, with no gate run ever passed."""
        (self.root / "config" / "gate.json").write_text(json.dumps({"schemaVersion": 1, "stages": []}), encoding="utf-8")
        self.commit_all()
        git(self.root, "push", "-q", "origin", "main")
        python = Path(sys.executable).as_posix()
        package = (Path(support.ROOT) / "python").as_posix()
        hooks = self.root / ".git" / "hooks"
        hooks.mkdir(exist_ok=True)
        (hooks / "pre-commit").write_text(
            f"#!/bin/sh\nexec \"{python}\" -c \"import sys; sys.path.insert(0, '{package}'); from phobos_modkit.gate import cli; "
            "sys.exit(cli.main(['--verify-staged', '--root', '.']))\"\n", encoding="utf-8", newline="\n")
        (hooks / "pre-commit").chmod(0o755)

    def test_the_real_guard_lets_the_record_through(self):
        # 15-22 Dec 2026: every record was refused, since no gate run had seen it (1.301.0).
        self.guard()
        self.upload()
        self.assertEqual(self.remote_log(), "Record the Workshop uploads of 14 Dec 2026: Base 0.3.0 (private)")
        self.assertNotIn(CATALOGUE, self.status())

    def test_the_real_guard_still_refuses_anything_else(self):
        self.guard()
        project = self.load()
        before = record_commits.snapshot(project, self.lines.append)
        stage.record_item_id(project, "Base", "3900000001")
        stage.record_uploaded_version(project, "Base", "0.3.0", "private")
        project.config["layout"]["pageMaxBytes"] = 7400        # not a record: the guard wants a gate run for it
        project.save()
        head = git(self.root, "rev-parse", "HEAD").stdout
        self.assertIsNone(upload.commit_records(project, before, [("Base", "0.3.0", "private", [])], Clock(), self.lines.append))
        self.assertEqual(git(self.root, "rev-parse", "HEAD").stdout, head)
        self.assertTrue(any(line.startswith("Warning: not committed: the commit was refused") for line in self.lines), self.lines)

    def test_an_earlier_record_left_behind_goes_in_with_the_next(self):
        # 16-22 Dec 2026: the first refused record stayed on disk, and each later upload then refused to commit at all.
        self.guard()
        project = self.load()
        stage.record_item_id(project, "Base", "3900000001")
        stage.record_uploaded_version(project, "Base", "0.2.0", "private")     # an earlier upload, never committed
        before = record_commits.snapshot(project, self.lines.append)
        self.assertIn(CATALOGUE, before)
        stage.record_uploaded_version(project, "Base", "0.3.0", "private")
        upload.commit_records(project, before, [("Base", "0.3.0", "private", [])], Clock(), self.lines.append)
        self.assertEqual(self.remote_log(), "Record the Workshop uploads of 14 Dec 2026: Base 0.3.0 (private); and earlier "
                                            "uploads left uncommitted: Base 0.2.0 (private)")
        self.assertNotIn(CATALOGUE, self.status())

    def test_renamed_and_untracked_paths_are_read_from_git_status(self):
        git(self.root, "mv", "notes/elsewhere.md", "notes/moved.md")
        self.write("notes/new.md", "new\n")
        self.assertTrue({"notes/elsewhere.md", "notes/moved.md", "notes/new.md"} <= record_commits.dirty(self.load()))


if __name__ == "__main__":
    unittest.main()
