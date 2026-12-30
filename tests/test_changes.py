"""changes: the changelogs of a made-up repository, and the commit and diff behind an entry. Every file is written by hand."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import changes, changes_cli, installs

HEAD = "# Thing changelog\n\n## [Unreleased]\n\n"
V1 = "## [0.1.0] - 2026-11-01 - Draft\n\nFirst release\n\n### Added\n\n- **Wheels turn.** As they should.\n"
V2 = ("## [0.2.0] - 2026-11-02 - Draft\n\nBoats\n\n### Added\n\n- **Boats float.** On water,\n  mostly.\n- **Sails.** Boats have sails.\n\n"
      "### Save compatibility\n\n- Safe with a running save.\n\n")


def git(root, *args):
    subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def repository(tmp):
    """Two commits: wheels (code and its entry), then boats (two entries, code, data, a picture), with a rewording left uncommitted."""
    root = Path(tmp)
    git(root, "init", "-q")
    git(root, "config", "core.fsmonitor", "false")  # in the repository: the code under test runs plain git
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "config", "core.autocrlf", "false")
    write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD + V1)
    write(root / "src" / "Wheel.cs", "class Wheel\n{\n    void Turn() { }\n}\n")
    write(root / "node_modules" / "x" / "CHANGELOG.md", "# Not ours\n\n## [9.9.9]\n\n- Skipped.\n")
    git(root, "add", "-f", "mods", "src")
    git(root, "commit", "-q", "-m", "Thing 0.1.0: wheels")
    write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD + V2 + V1)
    write(root / "src" / "Wheel.cs", "class Wheel\n{\n    void Turn() { Spin(); }\n    void Spin() { }\n}\n")
    write(root / "src" / "Boat.cs", "class Boat\n{\n    bool floats = true;\n}\n")
    write(root / "mods" / "Thing" / "Defs" / "Boats.xml", "<Defs>\n  <ThingDef><defName>Boat</defName></ThingDef>\n</Defs>\n")
    (root / "mods" / "Thing" / "Boat.png").write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0\0")
    git(root, "add", "-f", "mods", "src")
    git(root, "commit", "-q", "-m", "Thing 0.2.0: boats")
    return root


class ChangelogsTests(unittest.TestCase):
    def test_changelogs_are_found_and_dependency_folders_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(changes.changelogs(repository(tmp)), ["mods/Thing/CHANGELOG.md"])

    def test_list_gives_the_newest_versions_with_their_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            code = changes_cli.main(["list", "--root", str(repository(tmp)), "--versions", "1", "--json"], environ=support.isolated_environ(), out=out)
            log = json.loads(out.getvalue())["data"]["changelogs"][0]
            self.assertEqual((code, log["product"], log["versionsInAll"]), (0, "Thing", 2))
            self.assertEqual([v["version"] for v in log["versions"]], ["0.2.0"])
            version = log["versions"][0]
            self.assertEqual((version["heading"], version["summary"]), ("2026-11-02 - Draft", "Boats"))
            self.assertEqual([e["lead"] for e in version["entries"]], ["Boats float.", "Sails.", "Safe with a running save."])

    def test_list_gives_every_version_when_asked_for_none_in_particular(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            changes_cli.main(["list", "--root", str(repository(tmp)), "--versions", "0", "--json"], environ=support.isolated_environ(), out=out)
            log = json.loads(out.getvalue())["data"]["changelogs"][0]
            self.assertEqual([v["version"] for v in log["versions"] if v["version"] != "Unreleased"], ["0.2.0", "0.1.0"])

    def test_a_bare_changelog_title_is_named_by_what_follows_or_its_folder(self):
        self.assertEqual(changes.product_name("Changelog (PhobosLib)", "CHANGELOG.md", "repo"), "PhobosLib")
        self.assertEqual(changes.product_name("Changelog", "mods/Cat Ledger/CHANGELOG.md", "repo"), "Cat Ledger")
        self.assertEqual(changes.product_name("", "CHANGELOG.md", Path("some/repo")), "repo")


class PendingTests(unittest.TestCase):
    def test_unreleased_entries_and_drafts_are_counted_newest_draft_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD.rstrip("\n") + "\n\n- **Oars.** Boats row.\n- **Bells.** Ring.\n\n" + V2 + V1)
            write(root / "mods" / "Done" / "CHANGELOG.md", "# Done changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-10-01 - Released\n\n- **Old.** Out.\n")
            found = changes.pending(root)
            self.assertEqual(found, [{"changelog": "mods/Thing/CHANGELOG.md", "product": "Thing", "unreleased": 2,
                                      "draftVersion": "0.2.0", "draftDate": "2026-11-02", "earlierDrafts": 1}])

    def test_the_command_reads_several_repositories_at_once(self):
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two:
            out = io.StringIO()
            code = changes_cli.main(["pending", "--root", str(repository(one)), "--root", str(repository(two)), "--json"],
                                    environ=support.isolated_environ(), out=out)
            data = json.loads(out.getvalue())["data"]
            self.assertEqual(code, 0)
            self.assertEqual([len(r["pending"]) for r in data["repositories"]], [1, 1])


class CommitMapTests(unittest.TestCase):
    def test_every_entry_is_given_the_commit_that_wrote_it_from_one_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            commits = changes.entry_commits(root, "mods/Thing/CHANGELOG.md")
            log = changes.read(root, "mods/Thing/CHANGELOG.md")
            subjects = {e.lead: changes.describe(root, changes.commit_of(e, commits)).subject for e in log.entries}
            self.assertEqual(subjects, {"Boats float.": "Thing 0.2.0: boats", "Sails.": "Thing 0.2.0: boats",
                                        "Safe with a running save.": "Thing 0.2.0: boats", "Wheels turn.": "Thing 0.1.0: wheels"})

    def test_a_commit_that_only_rewords_is_looked_past_when_listed(self):
        # 1.260.0: phobos-rimworld reworded 788 entries, openings too, on the owner's word of 15 Dec 2026; listed in git's
        # .git-blame-ignore-revs, the rewording commit is looked past and each entry keeps the commit that wrote its change.
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            path = root / "mods" / "Thing" / "CHANGELOG.md"
            write(path, path.read_text(encoding="utf-8").replace("- **Boats float.** On water,\n  mostly.",
                                                                  "- **Boats float on water.** Mostly."))
            git(root, "commit", "-q", "-am", "Reword for players")
            reword = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True).stdout.strip()

            def subject():
                log = changes.read(root, "mods/Thing/CHANGELOG.md")
                boats = next(e for e in log.entries if e.lead == "Boats float on water.")
                return changes.describe(root, changes.commit_of(boats, changes.entry_commits(root, "mods/Thing/CHANGELOG.md"))).subject

            self.assertEqual(subject(), "Reword for players")
            write(root / changes.IGNORE_REVS, f"# Rewording only\n{reword}\n{'a' * 40}\nnot a hash\n")
            self.assertEqual(subject(), "Thing 0.2.0: boats")    # the unknown hash and the stray line are passed over

    def test_an_entry_running_over_two_lines_is_found_by_its_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            log = changes.read(root, "mods/Thing/CHANGELOG.md")
            boats = next(e for e in log.entries if e.lead == "Boats float.")
            self.assertEqual(boats.first, "**Boats float.** On water,")
            self.assertIsNotNone(changes.commit_of(boats, changes.entry_commits(root, "mods/Thing/CHANGELOG.md")))

    def test_a_line_many_versions_repeat_gets_each_versions_own_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            first = V1.replace("### Added", "### Compatibility and limits\n\n- Not yet tested in game.\n\n### Added")
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD + V2 + first)
            git(root, "commit", "-q", "-am", "Thing 0.1.0: a note")
            second = V2.replace("### Save compatibility", "### Compatibility and limits\n\n- Not yet tested in game.\n\n### Save compatibility")
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD + second + first)
            git(root, "commit", "-q", "-am", "Thing 0.2.0: a note")
            commits = changes.entry_commits(root, "mods/Thing/CHANGELOG.md")
            log = changes.read(root, "mods/Thing/CHANGELOG.md")
            notes = {e.version: changes.describe(root, changes.commit_of(e, commits)).subject
                     for e in log.entries if e.lead.startswith("Not yet tested")}
            self.assertEqual(notes, {"0.1.0": "Thing 0.1.0: a note", "0.2.0": "Thing 0.2.0: a note"})

    def test_an_entry_dropped_from_the_changelog_is_found_in_its_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            dropped = installs.Entry("0.1.0", "Fixed", "**Wheels turn.** As they should.", "Wheels turn.",
                                             "**Wheels turn.** As they should.")
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD + V2)
            git(root, "commit", "-q", "-am", "drop 0.1.0")
            commits = changes.entry_commits(root, "mods/Thing/CHANGELOG.md")
            self.assertEqual(changes.describe(root, changes.commit_of(dropped, commits)).subject, "Thing 0.1.0: wheels")

    def test_an_entry_in_no_commit_has_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD.rstrip("\n") + "\n\n- **Oars.** Boats row.\n\n" + V2 + V1)
            log = changes.read(root, "mods/Thing/CHANGELOG.md")
            oars = next(e for e in log.entries if e.lead == "Oars.")
            self.assertIsNone(changes.commit_of(oars, changes.entry_commits(root, "mods/Thing/CHANGELOG.md")))

    def test_the_list_gives_each_entry_its_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            changes_cli.main(["list", "--root", str(repository(tmp)), "--json"], environ=support.isolated_environ(), out=out)
            versions = json.loads(out.getvalue())["data"]["changelogs"][0]["versions"]
            newest = {e["commit"] for e in versions[0]["entries"]}
            self.assertEqual(len(newest), 1)
            self.assertNotIn(None, newest)
            self.assertNotEqual(newest, {e["commit"] for e in versions[1]["entries"]})


class RememberedTests(unittest.TestCase):
    """The list and an entry's code take each changelog's entry commits from the kit's cache (1.279.0), as installs status does."""

    def run_list(self, root, environ):
        out = io.StringIO()
        changes_cli.main(["list", "--root", str(root), "--json"], environ=environ, out=out)
        return json.loads(out.getvalue())["data"]["changelogs"]

    def test_the_list_asks_git_again_only_once_the_changelog_changed(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as cache:
            root, environ = repository(tmp), support.isolated_environ(cache)
            first = self.run_list(root, environ)
            asked = []
            original = changes.entry_commits

            def counted(*args, **kwargs):
                asked.append(args[1])
                return original(*args, **kwargs)

            changes.entry_commits = counted
            try:
                self.assertEqual(self.run_list(root, environ), first)
                self.assertEqual(asked, [])
                write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD.rstrip("\n") + "\n\n- **Oars.** Boats row.\n\n" + V2 + V1)
                again = self.run_list(root, environ)
                self.assertEqual(asked, ["mods/Thing/CHANGELOG.md"])
                oars = next(e for v in again[0]["versions"] for e in v["entries"] if e["lead"] == "Oars.")
                self.assertIsNone(oars["commit"])
            finally:
                changes.entry_commits = original

    def test_an_entrys_code_takes_its_commit_from_the_same_answers(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as cache:
            root, environ = repository(tmp), support.isolated_environ(cache)
            self.run_list(root, environ)
            original = changes.entry_commits
            changes.entry_commits = lambda *a, **k: self.fail("asked git again")
            try:
                out = io.StringIO()
                code = changes_cli.main(["entry", "--root", str(root), "--changelog", "mods/Thing/CHANGELOG.md", "--text",
                                         "Boats float.", "--json"], environ=environ, out=out)
            finally:
                changes.entry_commits = original
            self.assertEqual(code, 0)
            self.assertIn("Thing 0.2.0", json.dumps(json.loads(out.getvalue())["data"]))


class EntryTests(unittest.TestCase):
    def test_an_entry_shows_the_commit_that_wrote_it_code_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            found = changes.entry_code(root, "mods/Thing/CHANGELOG.md", "Boats float.")
            self.assertEqual(found.commit.subject, "Thing 0.2.0: boats")
            self.assertEqual([(f.path, f.kind, f.change) for f in found.files], [
                ("src/Boat.cs", "code", "added"), ("src/Wheel.cs", "code", "changed"),
                ("mods/Thing/Defs/Boats.xml", "data", "added"), ("mods/Thing/Boat.png", "other", "added")])
            self.assertEqual([w[:10] for w in found.written_with], ["**Sails.**", "Safe with "])
            wheel = found.files[1]
            self.assertEqual((wheel.additions, wheel.deletions, wheel.language), (2, 1, "csharp"))
            lines = wheel.hunks[0]["lines"]
            self.assertIn({"kind": "-", "old": 3, "new": None, "text": "    void Turn() { }"}, lines)
            self.assertIn({"kind": "+", "old": None, "new": 4, "text": "    void Spin() { }"}, lines)
            self.assertTrue(found.files[3].binary)

    def test_the_entries_a_commit_wrote_are_whole_however_they_are_wrapped(self):
        diff = "\n".join(["+++ b/CHANGELOG.md", "@@ -4,0 +5,8 @@", "+### Added", "+", "+- **Sails.** Boats have sails, and",
                          "+  can be steered", "+\tby anyone.", "+  - A small sail", "+  that is small.", "+* Oars", "+", "+  Words of their own.",
                          "@@ -20 +28 @@", "-  old end.", "+  new end.", "@@ -30,0 +39 @@", "+- Add dark mode"])
        self.assertEqual(changes.entries_written(diff),
                         ["**Sails.** Boats have sails, and can be steered by anyone.", "Oars", "Add dark mode"])

    def test_an_older_entry_shows_its_own_commit_not_a_later_one_that_moved_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            found = changes.entry_code(repository(tmp), "mods/Thing/CHANGELOG.md", "**Wheels turn.** As they should.")
            self.assertEqual(found.commit.subject, "Thing 0.1.0: wheels")
            self.assertEqual([f.path for f in found.files], ["src/Wheel.cs"])
            self.assertEqual(found.written_with, [])

    def test_an_entry_in_no_commit_shows_the_uncommitted_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD.rstrip("\n") + "\n\n- **Oars.** Boats row.\n\n" + V2 + V1)
            write(root / "src" / "Boat.cs", "class Boat\n{\n    bool floats = true;\n    int oars = 2;\n}\n")
            found = changes.entry_code(root, "mods/Thing/CHANGELOG.md", "Oars.")
            self.assertIsNone(found.commit)
            self.assertEqual([(f.path, f.additions) for f in found.files], [("src/Boat.cs", 1)])

    def test_an_entry_in_no_commit_shows_new_files_too(self):
        # The owner's "it doesn't seem to be showing the full extent" (20 Nov 2026): new files git had not been told of were left out.
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD.rstrip("\n") + "\n\n- **Oars.** Boats row.\n\n" + V2 + V1)
            write(root / "src" / "Oar.cs", "class Oar\n{\n    int length = 3;\n}\n")
            write(root / "src" / "Empty.cs", "")
            (root / "src" / "oar.png").write_bytes(b"\x89PNG\0\0\0data")
            write(root / ".gitignore", "*.log\n")
            write(root / "build.log", "ignored\n")
            found = changes.entry_code(root, "mods/Thing/CHANGELOG.md", "Oars.")
            files = {f.path: f for f in found.files}
            self.assertNotIn("build.log", files)
            oar = files["src/Oar.cs"]
            self.assertEqual((oar.change, oar.additions, oar.deletions), ("added", 4, 0))
            self.assertEqual([line["new"] for line in oar.hunks[0]["lines"]], [1, 2, 3, 4])
            self.assertEqual(files["src/Empty.cs"].change, "added")
            self.assertTrue(files["src/oar.png"].binary)

    def test_a_file_that_is_not_text_says_what_it_is_and_its_sizes(self):
        # The owner's "display multimedia in parts like this" (22 Nov 2026): the code viewer draws pictures and plays sounds, so the
        # kit names what each is and how large it was before and after.
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            found = changes.entry_code(root, "mods/Thing/CHANGELOG.md", "Boats float.")
            picture = {f.path: f for f in found.files}["mods/Thing/Boat.png"]
            self.assertEqual((picture.media, picture.size_before, picture.size_after), ("picture", None, 12))
            self.assertIsNone({f.path: f for f in found.files}["src/Boat.cs"].media)
            # A picture changed in a commit, a sound removed, and a picture changed again but not yet committed.
            (root / "mods" / "Thing" / "Boat.png").write_bytes(b"\x89PNG\r\n\x1a\n\0\0\0\0bigger")
            (root / "mods" / "Thing" / "horn.ogg").write_bytes(b"OggS\0\0\0")
            git(root, "add", "-f", "mods")
            git(root, "commit", "-q", "-m", "boat redrawn, horn")
            git(root, "rm", "-q", "mods/Thing/horn.ogg")
            git(root, "commit", "-q", "-m", "horn gone")
            hashes = changes.git(root, "log", "--format=%H").split()
            redrawn = {f.path: f for f in changes.commit_code(root, "mods/Thing/CHANGELOG.md", hashes[1]).files}
            self.assertEqual((redrawn["mods/Thing/Boat.png"].size_before, redrawn["mods/Thing/Boat.png"].size_after), (12, 18))
            self.assertEqual((redrawn["mods/Thing/horn.ogg"].media, redrawn["mods/Thing/horn.ogg"].size_before), ("sound", None))
            gone = changes.commit_code(root, "mods/Thing/CHANGELOG.md", hashes[0]).files[0]
            self.assertEqual((gone.change, gone.size_before, gone.size_after), ("removed", 7, None))
            write(root / "mods" / "Thing" / "CHANGELOG.md", HEAD.rstrip("\n") + "\n\n- **Oars.** Boats row.\n\n" + V2 + V1)
            (root / "mods" / "Thing" / "Boat.png").write_bytes(b"\x89PNG\r\n\x1a\n\0small")
            uncommitted = {f.path: f for f in changes.entry_code(root, "mods/Thing/CHANGELOG.md", "Oars.").files}
            self.assertEqual((uncommitted["mods/Thing/Boat.png"].size_before, uncommitted["mods/Thing/Boat.png"].size_after), (18, 14))

    def test_a_repository_lists_its_newest_commits_with_their_files(self):
        # 1.82.0: a repository with no changelog has no entry to lead to its code, so its commits are listed instead.
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            found = changes.commits(root, top=1)
            self.assertEqual(found["total"], 2)
            newest = found["commits"][0]
            self.assertEqual((newest["subject"], newest["files"], newest["binary"]), ("Thing 0.2.0: boats", 5, 1))
            self.assertEqual(changes.commits(root, top=5, skip=1)["commits"][0]["subject"], "Thing 0.1.0: wheels")
            out = io.StringIO()
            changes_cli.main(["commits", "--root", str(root), "--top", "5", "--json"], environ=support.isolated_environ(), out=out)
            data = json.loads(out.getvalue())["data"]
            self.assertEqual((data["total"], len(data["commits"])), (2, 2))

    def test_a_commit_is_shown_without_a_changelog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            newest = changes.commits(root, top=1)["commits"][0]["hash"]
            out = io.StringIO()
            changes_cli.main(["entry", "--root", str(root), "--commit", newest, "--json"], environ=support.isolated_environ(), out=out)
            data = json.loads(out.getvalue())["data"]
            self.assertIsNone(data["changelog"])
            self.assertEqual(data["writtenWith"], [])
            self.assertIn("mods/Thing/CHANGELOG.md", [f["path"] for f in data["files"]])
            out = io.StringIO()
            code = changes_cli.main(["entry", "--root", str(root), "--text", "Sails.", "--json"], environ=support.isolated_environ(), out=out)
            self.assertEqual((code, json.loads(out.getvalue())["data"]["ok"]), (1, False))

    def test_the_entry_answer_carries_each_files_media_and_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            changes_cli.main(["entry", "--root", str(repository(tmp)), "--changelog", "mods/Thing/CHANGELOG.md", "--text", "Sails.",
                              "--json"], environ=support.isolated_environ(), out=out)
            files = {f["path"]: f for f in json.loads(out.getvalue())["data"]["files"]}
            self.assertEqual({k: files["mods/Thing/Boat.png"][k] for k in ("media", "sizeBefore", "sizeAfter")},
                             {"media": "picture", "sizeBefore": None, "sizeAfter": 12})
            self.assertIsNone(files["src/Wheel.cs"]["media"])

    def test_what_is_not_an_entry_or_not_a_changelog_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(tmp)
            with self.assertRaises(changes.ChangesError):
                changes.entry_code(root, "mods/Thing/CHANGELOG.md", "Nothing like this")
            with self.assertRaises(changes.ChangesError):
                changes.entry_code(root, "../elsewhere/CHANGELOG.md", "Boats float.")
            out = io.StringIO()
            code = changes_cli.main(["entry", "--root", str(root), "--changelog", "src/Wheel.cs", "--text", "x", "--json"],
                                    environ=support.isolated_environ(), out=out)
            self.assertEqual((code, json.loads(out.getvalue())["data"]["ok"]), (1, False))

    def test_long_files_are_cut_and_say_so(self):
        diff = "diff --git a/big.lua b/big.lua\nnew file mode 100644\n--- /dev/null\n+++ b/big.lua\n@@ -0,0 +1,50 @@\n" + \
            "\n".join(f"+line {n}" for n in range(50)) + "\n"
        found = changes.parse_diff(diff, max_file_lines=10)[0]
        self.assertEqual((found.additions, len(found.hunks[0]["lines"]), found.truncated, found.language), (50, 10, True, "lua"))


def init(root):
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    git(root, "config", "core.fsmonitor", "false")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    git(root, "config", "core.autocrlf", "false")


def commit_all(root, message):
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def with_submodule(tmp):
    """A repository holding another as a submodule (a gitlink), whose pin moves on two commits of the inner one: the first writes
    an entry and code, the second only code. Returns the outer root, the moving commit, and the inner's three commits."""
    outer = Path(tmp) / "outer"
    inner = outer / "external" / "kit"
    init(outer)
    init(inner)
    write(inner / "CHANGELOG.md", "# Kit changelog\n\n## [1.0.0]\n\n- **Starts.** It starts.\n")
    first = commit_all(inner, "1.0.0: starts")
    write(outer / "CHANGELOG.md", "# Outer changelog\n\n## [0.1.0]\n\n- **Holds the kit.**\n")
    git(outer, "add", "CHANGELOG.md", "external/kit")
    git(outer, "commit", "-q", "-m", "0.1.0")
    write(inner / "CHANGELOG.md", "# Kit changelog\n\n## [1.1.0]\n\n- **Reads boats.** Boats are read.\n\n## [1.0.0]\n\n"
          "- **Starts.** It starts.\n")
    write(inner / "boats.py", "BOATS = 1\n")
    second = commit_all(inner, "1.1.0: reads boats")
    write(inner / "boats.py", "BOATS = 2\n")
    third = commit_all(inner, "1.1.1: two boats")
    write(outer / "CHANGELOG.md", "# Outer changelog\n\n## [0.2.0]\n\n- **Kit 1.1.1.**\n\n## [0.1.0]\n\n- **Holds the kit.**\n")
    moved = commit_all(outer, "0.2.0: kit 1.1.1")
    return outer, moved, (first, second, third)


class InsideTests(unittest.TestCase):
    """1.280.0: a commit that moves a submodule's pin shows the submodule's own commits between the pins."""

    def test_a_moved_pin_lists_the_submodules_commits_with_their_entries_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            outer, moved, (first, second, third) = with_submodule(tmp)
            out = io.StringIO()
            code = changes_cli.main(["entry", "--root", str(outer), "--commit", moved, "--changelog", "CHANGELOG.md", "--json"],
                                    environ=support.isolated_environ(), out=out)
            data = json.loads(out.getvalue())["data"]
            self.assertEqual(code, 0)
            self.assertEqual([f["submodule"] for f in data["files"] if f["path"] == "external/kit"], [True])
            [move] = data["inside"]
            self.assertEqual((move["path"], move["old"], move["new"], move["direction"], move["commitsInAll"], move["reason"]),
                             ("external/kit", first, third, "forward", 2, None))
            self.assertEqual([c["hash"] for c in move["commits"]], [third, second])
            newest, older = move["commits"]
            self.assertEqual((newest["paths"], newest["changelogs"]), (["boats.py"], []))
            self.assertEqual(sorted(older["paths"]), ["CHANGELOG.md", "boats.py"])
            self.assertEqual(older["changelogs"], [{"changelog": "CHANGELOG.md", "entries": ["**Reads boats.** Boats are read."]}])
            # Each is opened like any other commit, with the submodule as the repository.
            inner = changes.commit_code(outer / "external" / "kit", "CHANGELOG.md", second)
            self.assertEqual((inner.written_with, [f.path for f in inner.files]), (["**Reads boats.** Boats are read."], ["boats.py"]))
            markdown = io.StringIO()
            changes_cli.main(["entry", "--root", str(outer), "--commit", moved, "--changelog", "CHANGELOG.md"],
                             environ=support.isolated_environ(), out=markdown)
            self.assertIn("Inside external/kit", markdown.getvalue())

    def test_a_pin_moved_back_lists_what_it_took_away(self):
        with tempfile.TemporaryDirectory() as tmp:
            outer, _moved, (first, second, third) = with_submodule(tmp)
            move = changes.inside_commits(outer, "external/kit", third, first)
            self.assertEqual((move["direction"], [c["hash"] for c in move["commits"]]), ("back", [third, second]))

    def test_what_the_checkout_cannot_answer_is_said_in_words_and_never_fetched(self):
        with tempfile.TemporaryDirectory() as tmp:
            outer, _moved, (first, _second, _third) = with_submodule(tmp)
            unknown = "f" * 40
            move = changes.inside_commits(outer, "external/kit", first, unknown)
            self.assertEqual((move["commits"], move["direction"]), ([], None))
            self.assertIn("ffffffffffff", move["reason"])
            self.assertIn("not checked out", changes.inside_commits(outer, "external/none", first, unknown)["reason"])
            self.assertEqual(changes.inside_commits(outer, "external/kit", None, first)["direction"], "added")

    def test_only_a_pin_is_a_pin(self):
        pin = ("diff --git a/external/kit b/external/kit\nindex 1b5b331..d77f5de 160000\n--- a/external/kit\n+++ b/external/kit\n"
               "@@ -1 +1 @@\n-Subproject commit " + "a" * 40 + "\n+Subproject commit " + "b" * 40 + "-dirty\n")
        self.assertEqual(changes.pin_move(changes.parse_diff(pin)[0]), ("a" * 40, "b" * 40))
        text = "diff --git a/notes.md b/notes.md\n--- a/notes.md\n+++ b/notes.md\n@@ -1 +1 @@\n-old\n+Subproject commit x\n"
        self.assertIsNone(changes.pin_move(changes.parse_diff(text)[0]))


if __name__ == "__main__":
    unittest.main()
