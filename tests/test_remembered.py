"""Answers kept by what they depend on, and git asked once a run (1.211.0, the owner's choice by card of 7 Dec 2026 for the Mods
page). Every repository is made by hand in a temporary folder; each batched answer is held to the per-question answer it stands for."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import changes, install_checks as checks, installs, remembered

LOG = "# Thing changelog\n\n## [0.2.0] - 2026-11-02\n\n### Added\n\n- **Boats.** Float.\n"


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def git(root, *arguments):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *arguments], cwd=root, check=True, capture_output=True,
                          text=True).stdout


def repository(tmp):
    root = Path(tmp) / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.com")
    git(root, "config", "user.name", "T")
    write(root / "mods" / "Thing" / "CHANGELOG.md", LOG)
    write(root / "mods" / "Other" / "CHANGELOG.md", LOG)
    write(root / "src" / "Thing" / "Boat.cs", "class Boat {}\n" * 20)
    write(root / "src" / "Thing" / "Oar.cs", "class Oar {}\n" * 20)
    write(root / "src" / "Other" / "Sail.cs", "class Sail {}\n" * 20)
    git(root, "add", ".")
    git(root, "commit", "-q", "-m", "one")
    return root, git(root, "rev-parse", "HEAD").strip()


class AnswersTests(unittest.TestCase):
    def test_an_answer_comes_back_only_while_what_it_depends_on_is_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            environ = support.isolated_environ(tmp)
            answers = remembered.Answers("installs", tmp, environ)
            self.assertIsNone(answers.get("q", "a"))
            answers.put("q", "a", {"found": [1, 2]})
            self.assertEqual(remembered.Answers("installs", tmp, environ).get("q", "a"), {"found": [1, 2]})
            self.assertIsNone(answers.get("q", "b"))

    def test_a_kit_of_another_version_keeps_the_answers(self):
        # 1.279.0: Companion's own kit and a repository's pinned one share the file instead of emptying it for each other.
        with tempfile.TemporaryDirectory() as tmp:
            environ = support.isolated_environ(tmp)
            answers = remembered.Answers("installs", tmp, environ)
            answers.put("q", "a", 1)
            # The file records the kit that made it; a kit of another version takes its answers all the same.
            with closing(sqlite3.connect(answers.path)) as conn:
                conn.execute("UPDATE meta SET value = '0.0.1' WHERE key = 'kit_version'")
                conn.commit()
            self.assertEqual(remembered.Answers("installs", tmp, environ).get("q", "a"), 1)
            meta = remembered.derived.read_meta(answers.path)
            self.assertEqual((meta["format"], meta["kit_version"]), (remembered.FORMAT, "0.0.1"))

    def test_a_file_of_another_format_starts_again_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            answers = remembered.Answers("installs", tmp, support.isolated_environ(tmp))
            answers.put("q", "a", 1)
            answers.expected = {"format": "0"}
            self.assertIsNone(answers.get("q", "a"))

    def test_an_answer_worked_out_another_way_is_not_taken(self):
        self.assertNotEqual(remembered.digest("entry-commits", 1, "x"), remembered.digest("entry-commits", 2, "x"))


class SourceChangesTests(unittest.TestCase):
    """SourceChanges answers each set of paths as `git diff --name-only COMMIT -- PATHS` with new files would, renames included."""

    def test_answers_match_git_asked_per_set_of_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, commit = repository(tmp)
            git(root, "mv", "src/Thing/Oar.cs", "src/Thing/Paddle.cs")          # within the paths
            (root / "docs").mkdir()
            git(root, "mv", "src/Other/Sail.cs", "docs/Sail.cs")                # out of them
            write(root / "src" / "Thing" / "Boat.cs", "class Boat { int hull; }\n")
            write(root / "src" / "Other" / "New.cs", "class New {}\n")          # not yet added
            git(root, "commit", "-q", "-m", "two")
            write(root / "src" / "Thing" / "Keel.cs", "class Keel {}\n")
            asked = checks.SourceChanges(root)
            for paths in (["src/Thing"], ["src/Other"], ["src"], ["docs"], ["src/Thing", "docs"], ["mods/Thing"]):
                self.assertEqual(checks.changed_sources(root, commit, paths, asked), checks.changed_sources(root, commit, paths),
                                 paths)

    def test_a_pattern_or_an_unknown_commit_falls_back_to_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, commit = repository(tmp)
            asked = checks.SourceChanges(root)
            self.assertIs(asked.changed(commit, ["src/*.cs"]), checks.NOT_ANSWERED)
            self.assertIsNone(checks.changed_sources(root, "0" * 40, ["src"], asked))


class AskedOnceTests(unittest.TestCase):
    def test_uncommitted_and_commits_since_match_the_per_mod_questions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, commit = repository(tmp)
            write(root / "mods" / "Thing" / "CHANGELOG.md", LOG + "- More.\n")
            git(root, "commit", "-qam", "two")
            write(root / "mods" / "Other" / "Notes.md", "new\n")
            write(root / "src" / "Thing" / "Boat.cs", "changed\n")
            folders = ["mods/Thing", "mods/Other"]
            once = installs.AskedOnce(root, folders)
            for folder in folders:
                self.assertEqual(once.uncommitted([folder, "src"]), installs.uncommitted(root, [folder, "src"]))
                self.assertEqual(once.commits_since(commit, folder), installs.commits_since(root, commit, folder))
            self.assertEqual(once.commits_since(commit, "mods/Thing"), 1)
            self.assertIsNone(once.commits_since(None, "mods/Thing"))


class KeptAnswersTests(unittest.TestCase):
    def test_settings_changes_run_again_only_when_the_tree_or_commit_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, commit = repository(tmp)
            answers = remembered.Answers("installs", root, support.isolated_environ(tmp))
            config = {"settingsChanges": ["x", "--since", "{commit}"]}
            calls = []

            class Result:
                returncode, stdout, stderr = 0, '[{"mod": "Thing", "key": "k"}]', ""

            def run(command, **_):
                calls.append(command)
                return Result()

            for _ in range(2):
                found, note = checks.remembered_settings_changes(root, config, commit, checks.tree_state(root), answers, run)
                self.assertEqual((found, note), ([{"mod": "Thing", "key": "k"}], None))
            self.assertEqual(len(calls), 1)
            write(root / "src" / "Thing" / "Boat.cs", "an uncommitted edit\n")
            checks.remembered_settings_changes(root, config, commit, checks.tree_state(root), answers, run)
            self.assertEqual(len(calls), 2)

    def test_entry_commits_are_kept_until_the_changelog_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, _ = repository(tmp)
            answers = remembered.Answers("installs", root, support.isolated_environ(tmp))
            path = "mods/Thing/CHANGELOG.md"
            fresh = changes.entry_commits(root, path)
            self.assertEqual(changes.KeptEntryCommits(root, [path, "mods/Other/CHANGELOG.md"], answers)(path), fresh)
            self.assertEqual(changes.KeptEntryCommits(root, [path], answers)(path), fresh)
            write(root / path, LOG + "- **Oars.** Row.\n")
            os.utime(root / path, ns=(1, 1))
            kept = changes.KeptEntryCommits(root, [path], answers)(path)
            self.assertEqual(kept, changes.entry_commits(root, path))
            self.assertIn(("0.2.0", changes.line_key("**Oars.** Row.")), kept)

    def test_last_commits_names_the_newest_commit_of_each_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, first = repository(tmp)
            write(root / "mods" / "Thing" / "CHANGELOG.md", LOG + "- More.\n")
            git(root, "commit", "-qam", "two")
            second = git(root, "rev-parse", "HEAD").strip()
            found = changes.last_commits(root, ["mods/Thing/CHANGELOG.md", "mods/Other/CHANGELOG.md", "mods/None/CHANGELOG.md"])
            self.assertEqual(found, {"mods/Thing/CHANGELOG.md": second, "mods/Other/CHANGELOG.md": first})


if __name__ == "__main__":
    unittest.main()
