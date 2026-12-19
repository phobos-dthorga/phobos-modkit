"""A slice built by its commit (1.292.0, phobos-rimworld's slice ho-s5, the owner's card ho-s5-built-where: "Let a slice be built by
its commit"): a `built` entry naming a commit, for work that changed no product's files, read, held to git by check, counted
built, and given to the cross-check as its commit. Synthetic lists in a throwaway git repository only."""
import io
import json
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import design_crosscheck as dc, design_progress as dp
from test_design_crosscheck import run_git
from test_design_plan import Base, Repo, one, project
from test_design_progress import HAVE_GIT


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class BuiltByCommit(Base):
    def setUp(self):
        super().setUp()
        self.environ["PHOBOS_MODKIT_CACHE"] = str(self.base / "cache")
        self.repo = Repo(self.base, "game")
        root = self.repo.root
        run_git(root, "init", "-q", "-b", "main")
        for key, value in (("user.email", "test@example.com"), ("user.name", "Test"), ("core.autocrlf", "false"),
                           ("core.fsmonitor", "false")):
            run_git(root, "config", key, value)
        self.repo.lists(project("ab", [one("ab-s1"), one("ab-s2", after=["ab-s1"])]))
        run_git(root, "add", "-A")
        run_git(root, "commit", "-q", "-m", "start")

    def commit(self, message):
        run_git(self.repo.root, "add", "-A")
        run_git(self.repo.root, "commit", "-q", "-m", message)
        return run_git(self.repo.root, "rev-parse", "HEAD").strip()

    def mark(self, commit, **more):
        self.repo.lists(project("ab", [one("ab-s1", touches=["config/designs/", "docs/ab.md"],
                                           built=[{"commit": commit, **more}]), one("ab-s2", after=["ab-s1"])]))

    def check(self):
        out = io.StringIO()
        code = dp.main(["check", "--root", str(self.repo.root), "--json"], out=out, environ=self.environ)
        return code, json.loads(out.getvalue())["data"]

    def test_a_data_only_commit_builds_the_slice_and_check_passes(self):
        self.repo.write("docs/ab.md", "# A record\n")
        self.repo.write("config/designs/cd.json", json.dumps(project("cd", [one("cd-s1")])))
        made = self.commit("touches written")
        self.mark(made[:10].upper())
        code, data = self.check()
        self.assertEqual(0, code, data)
        [repository] = dp._each(str(self.repo.root), lambda r: dp.progress(dp.load(r, self.environ),
                                                                            *dp.cards_and_picks(r, self.environ),
                                                                            *dp.test_rows(r, self.environ)))["projects"],
        ab = next(p for p in repository if p["id"] == "ab")
        first = next(s for s in ab["slices"] if s["id"] == "ab-s1")
        self.assertEqual([{"commit": made[:10].lower()}], first["built"], "kept as git names it, in lower case")
        self.assertTrue(first["steps"]["built"])
        self.assertEqual(f"commit {made[:10].lower()}", dp._built_words(first))

    def test_the_cross_check_reads_the_commit_itself(self):
        self.repo.write("docs/ab.md", "# A record\n")
        self.repo.write("docs/other.md", "# Not planned\n")
        made = self.commit("touches written")
        self.mark(made)
        repositories = [dp._each(str(self.repo.root), lambda r: dp.progress(dp.load(r, self.environ),
                                                                             *dp.cards_and_picks(r, self.environ),
                                                                             *dp.test_rows(r, self.environ)))]
        built = dc.find(dc.cross_check(repositories, self.environ), "game", "ab-s1", "built")
        self.assertEqual([made], [c["hash"] for c in built["commits"]])
        self.assertEqual([{"repository": "game", "path": "docs/other.md"}], built["missed"])

    def test_a_commit_that_changed_a_product_s_files_is_refused(self):
        self.repo.write("src/Alpha/Thing.cs", "// made up\n")
        made = self.commit("code")
        self.mark(made)
        code, data = self.check()
        self.assertEqual(1, code)
        self.assertIn("changed a product's files", " ".join(data["problems"]))
        self.assertIn("src/Alpha/Thing.cs (Alpha Mod)", " ".join(data["problems"]))

    def test_a_commit_git_does_not_hold_is_refused(self):
        self.mark("0123456789abcdef0123456789abcdef01234567")
        code, data = self.check()
        self.assertEqual(1, code)
        self.assertIn("git history does not hold", " ".join(data["problems"]))

    def test_malformed_commit_marks_are_refused(self):
        for bad in ({"commit": "xyz1234"}, {"commit": "abc12"}, {"commit": "abc1234", "mod": "Alpha Mod"}):
            with self.subTest(bad=bad):
                self.repo.lists(project("ab", [one("ab-s1", built=[bad])]))
                with self.assertRaises(dp.DesignError):
                    dp.load(str(self.repo.root), self.environ)


if __name__ == "__main__":
    unittest.main()
