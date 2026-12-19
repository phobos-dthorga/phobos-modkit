"""The git cross-check (1.291.0, phobos-rimworld's slice ho-s3, HO5): each built slice's commits found by the changelog lines naming
it, the files they changed against its touches, planned slices' overlaps with them, and slices with no touches saying so, in
design-progress plan and the handoff. Synthetic lists in a throwaway git repository only."""
import json
import os
import subprocess
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import changes, design_crosscheck as dc
from test_design_plan import Base, GO, Repo, one, project
from test_design_progress import HAVE_GIT

BUILT_LOG = """# Alpha Mod changelog

## [Unreleased]

## [1.1.0] - 2026-12-19

The first made-up build, slice
ab-s1 of the made-up design.

### Added

- **A thing.** It does a made-up thing.

## [1.0.0] - 2026-12-01

The first.
"""


def run_git(root, *args, env=None):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=", *args], cwd=root, check=True,
                          capture_output=True, text=True, env={**os.environ, **(env or {})}).stdout


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class CrossCheck(Base):
    def setUp(self):
        super().setUp()
        self.environ["PHOBOS_MODKIT_CACHE"] = str(self.base / "cache")
        self.repo = Repo(self.base, "game")
        root = self.repo.root
        run_git(root, "init", "-q", "-b", "main")
        for key, value in (("user.email", "test@example.com"), ("user.name", "Test"), ("core.autocrlf", "false")):
            run_git(root, "config", key, value)
        run_git(root, "add", "-A")
        run_git(root, "commit", "-q", "-m", "start")

    def commit(self, message):
        run_git(self.repo.root, "add", "-A")
        run_git(self.repo.root, "commit", "-q", "-m", message)
        return run_git(self.repo.root, "rev-parse", "HEAD").strip()

    def build_ab_s1(self, touches=("src/Alpha/",), lists=None):
        """ab-s1 built in Alpha Mod 1.1.0: one commit changing a file its touches name and one they miss."""
        self.repo.write("mods/Alpha/CHANGELOG.md", BUILT_LOG)
        self.repo.write("src/Alpha/Thing.cs", "// made up\n")
        self.repo.write("src/Other/Shared.cs", "// made up\n")
        built = {"built": [{"mod": "Alpha Mod", "version": "1.1.0"}]}
        self.repo.lists(lists or project("ab", [one("ab-s1", **built, **({"touches": list(touches)} if touches else {})),
                                                one("ab-s2", touches=["src/Other/"]), one("ab-s3")]))
        return self.commit("Alpha 1.1.0")

    def data(self):
        from phobos_modkit import design_progress as dp
        root = str(self.repo.root)
        repositories = [dp._each(root, lambda r: dp.progress(dp.load(r, self.environ), *dp.cards_and_picks(r, self.environ),
                                                             *dp.test_rows(r, self.environ)))]
        return dc.cross_check(repositories, self.environ)

    def test_line_commits_and_commit_paths_read_git_through_changes(self):
        made = self.build_ab_s1()
        lines = changes.line_commits(self.repo.root, "mods/Alpha/CHANGELOG.md")
        self.assertIn(("ab-s1 of the made-up design.", made), lines, "an opening paragraph's line has its commit")
        shown = changes.commit_paths(self.repo.root, made)
        self.assertEqual("Alpha 1.1.0", shown["subject"])
        self.assertIn({"path": "src/Other/Shared.cs", "oldPath": None, "change": "added"}, shown["paths"])
        self.repo.write("mods/Alpha/CHANGELOG.md", BUILT_LOG + "\nA line not committed.\n")
        self.assertEqual(("A line not committed.", None), changes.line_commits(self.repo.root, "mods/Alpha/CHANGELOG.md")[-1])

    def test_a_built_slice_s_missed_file_is_reported_and_its_bookkeeping_left_out(self):
        made = self.build_ab_s1()
        built = dc.find(self.data(), "game", "ab-s1", "built")
        self.assertEqual([made], [c["hash"] for c in built["commits"]], "found by the wrapped name in its opening paragraph")
        paths = [f["path"] for f in built["files"]]
        self.assertIn("src/Alpha/Thing.cs", paths)
        for left_out in ("mods/Alpha/CHANGELOG.md", "config/designs/ab.json"):
            self.assertNotIn(left_out, paths)
        self.assertEqual([{"repository": "game", "path": "src/Other/Shared.cs"}], built["missed"])
        self.assertIn("missed 1 file(s)", dc.missed_words(built))

    def test_a_planned_slice_is_shown_its_overlap_and_one_with_no_touches_says_so(self):
        self.build_ab_s1()
        data = self.data()
        planned = dc.find(data, "game", "ab-s2", "planned")
        [overlap] = planned["overlaps"]
        self.assertEqual(({"repository": "game", "id": "ab-s1"}, ["src/Other/Shared.cs"]),
                         (overlap["slice"], [f["path"] for f in overlap["files"]]))
        blind = dc.find(data, "game", "ab-s3", "planned")
        self.assertEqual((False, []), (blind["knowsTouches"], blind["overlaps"]))
        self.assertIn("never read as safe", dc.overlap_words(blind)[0])

    def test_a_built_slice_with_no_touches_says_so_and_lists_what_it_changed(self):
        self.build_ab_s1(touches=())
        built = dc.find(self.data(), "game", "ab-s1", "built")
        self.assertEqual((False, []), (built["knowsTouches"], built["missed"]))
        self.assertIn("names no `touches`", dc.missed_words(built))
        self.assertIn("src/Other/Shared.cs", dc.missed_words(built))

    def test_a_version_raise_s_files_are_left_out_where_the_catalogue_lists_them(self):
        self.repo.write("config/maintained-constants.json", json.dumps({"schemaVersion": 1, "constants": {"Alpha.version": {
            "type": "version", "parts": 3, "value": "1.1.0",
            "targets": [{"path": "src/Other/Shared.cs", "pattern": "(?P<value>[0-9.]+)"}]}}}))
        self.build_ab_s1()
        built = dc.find(self.data(), "game", "ab-s1", "built")
        self.assertEqual([], built["missed"])

    def test_a_slice_its_changelog_names_nowhere_says_so(self):
        self.repo.write("mods/Alpha/CHANGELOG.md", BUILT_LOG.replace("slice\nab-s1", "the first slice"))
        self.repo.lists(project("ab", [one("ab-s1", built=[{"mod": "Alpha Mod", "version": "1.1.0"}])]))
        self.commit("unnamed")
        built = dc.find(self.data(), "game", "ab-s1", "built")
        self.assertEqual([], built["commits"])
        self.assertIn("No committed line of Alpha Mod's changelog names it", built["notes"][0])
        self.assertIn("its commits were not found", dc.missed_words(built))

    def test_plan_and_handoff_carry_it(self):
        self.build_ab_s1()
        code, data = self.plan(self.repo)
        self.assertEqual(0, code)
        self.assertEqual(["ab-s1"], [e["id"] for e in data["crossCheck"]["built"]])
        ready = {e["id"]: e for e in data["ready"]}
        self.assertEqual(["ab-s1"], [o["slice"]["id"] for o in ready["ab-s2"]["builtOverlaps"]])
        code, text = self.plan(self.repo, as_json=False)
        self.assertIn("## Planned slices that touch what a built slice changed", text)
        self.assertIn("Touches what built ab-s1 changed (1 file(s), below)", text)
        self.assertIn("ab-s1's touches missed 1 file(s) its commits changed: `src/Other/Shared.cs`", text)
        code, text = self.run_dp("handoff", "ab-s1", "--root", str(self.repo.root))
        self.assertIn("## What its commits changed, against its touches", text)
        self.assertIn("`src/Other/Shared.cs`", text)
        code, text = self.run_dp("handoff", "ab-s2", "--root", str(self.repo.root))
        self.assertIn("What built ab-s1 changed that its touches overlap, read first: `src/Other/Shared.cs`", text)
        code, handed = self.run_dp("handoff", "ab-s3", "--root", str(self.repo.root), "--json")
        self.assertFalse(handed["crossCheck"]["planned"]["knowsTouches"])
        code, text = self.run_dp("handoff", "ab-s3", "--root", str(self.repo.root))
        self.assertIn("never read as safe", text)

    def test_kept_answers_give_the_same_cross_check_and_a_new_commit_reads_git_again(self):
        self.build_ab_s1()
        first = self.data()
        self.assertEqual(first, self.data(), "the second run comes from the kit's cache, the same answer")
        self.repo.write("mods/Alpha/CHANGELOG.md", BUILT_LOG.replace("## [1.0.0]", "## [1.1.1] - 2026-12-20\n\nMore for slice "
                                                                     "ab-s1.\n\n## [1.0.0]"))
        self.repo.write("src/Alpha/More.cs", "// made up\n")
        later = self.commit("Alpha 1.1.1")
        built = dc.find(self.data(), "game", "ab-s1", "built")
        self.assertIn(later, [c["hash"] for c in built["commits"]])


if __name__ == "__main__":
    unittest.main()
