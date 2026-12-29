"""design-progress (1.283.0): the list format, what `check` refuses, IDs lost since HEAD, and the list and brief reports. Synthetic
lists and throwaway repositories only."""
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import design_progress as dp
from phobos_modkit.gate import tree

HAVE_GIT = shutil.which("git") is not None

PROJECT = {
    "schemaVersion": 1,
    "project": {"id": "ab", "title": "A made-up design", "records": ["docs/ab.md"], "since": {"ExampleMod": "1.0.0"}},
    "slices": [
        {"id": "ab-s1", "name": "The first slice", "state": "firm", "go": {"date": "2026-12-18", "words": "Go ahead"},
         "rows": ["AB1-AB3"], "built": [{"mod": "ExampleMod", "version": "1.1.0"}]},
        {"id": "ab-s2", "name": "The second, in pieces", "state": "firm", "go": {"date": "2026-12-18", "words": "Go"},
         "after": ["ab-s1"], "pieces": [
             {"id": "ab-s2.1", "name": "Piece one", "built": [{"mod": "ExampleMod", "version": "1.2.0"}]},
             {"id": "ab-s2.2", "name": "Piece two"}]},
        {"id": "ab-s3", "name": "Waits for a go", "state": "firm", "after": ["ab-s1"]},
        {"id": "ab-s4", "name": "An idea", "state": "sketch", "waits": ["card ab-shape"]},
        {"id": "ab-s5", "name": "Not wanted", "state": "dropped", "why": "the owner chose otherwise"},
        {"id": "ab-s6", "name": "Folded in", "state": "merged", "into": "ab-s2"},
        {"id": "ab-yd-s1", "name": "A part's first slice", "state": "firm", "go": {"date": "2026-12-18", "words": "Go"}},
    ]}


# ExampleMod's changelog, naming the slices PROJECT marks built (1.284.0): ab-s1 at 1.1.0, ab-s2.1 at 1.2.0, in each version's
# opening paragraph, as a mod's must.
CHANGELOG = """# ExampleMod changelog

## [Unreleased]

## [1.2.0] - 2026-12-18 - Draft

The second slice's first piece, slice ab-s2.1 of the made-up
design.

### Added

- **A thing** for players.

## [1.1.0] - 2026-12-17 - Draft

The first slice (slice ab-s1).

### Added

- **Another thing.**

## [0.9.0] - 2026-12-01 - Draft

Written before the list: slice ab-s9 was a name in passing.

### Added

- **Older.**
"""


def write_product(root, product_id, kind, name, changelog, path="CHANGELOG.md"):
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "config" / "products.json").write_text(json.dumps({"schemaVersion": 1, "products": [
        {"id": product_id, "kind": kind, "names": [name], "changelog": path}]}), encoding="utf-8", newline="\n")
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(changelog, encoding="utf-8", newline="\n")


def git(root, *args):
    return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=root, check=True, capture_output=True, text=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config" / "designs").mkdir(parents=True)

    def write(self, data, name="ab"):
        (self.root / "config" / "designs" / f"{name}.json").write_text(
            data if isinstance(data, str) else json.dumps(data), encoding="utf-8", newline="\n")

    def changed(self, **slices):
        """PROJECT with slices replaced or added by id: changed(**{"ab-s1": {...}})."""
        data = copy.deepcopy(PROJECT)
        for key, value in slices.items():
            for n, one in enumerate(data["slices"]):
                if one["id"] == key:
                    data["slices"][n] = value
                    break
            else:
                data["slices"].append(value)
        return data

    def refused(self, data, words, name="ab", alone=True):
        if alone:
            for old in (self.root / "config" / "designs").glob("*.json"):
                old.unlink()
        self.write(data, name)
        with self.assertRaises(dp.DesignError) as caught:
            dp.load(self.root)
        self.assertIn(words, str(caught.exception))


class FormatTests(Base):
    def test_a_good_list_reads_with_its_steps_and_waits(self):
        self.write(PROJECT)
        [project] = dp.progress(dp.load(self.root))
        by = {s["id"]: s for s in project["slices"]}
        self.assertTrue(by["ab-s1"]["steps"]["built"])
        self.assertEqual([], by["ab-s1"]["waitsOn"])
        self.assertFalse(by["ab-s2"]["steps"]["built"], "one piece still to build")
        self.assertEqual((1, 2), (by["ab-s2"]["piecesBuilt"], by["ab-s2"]["piecesLive"]))
        self.assertEqual(["a go"], by["ab-s3"]["waitsOn"], "ab-s1 is built, so only the go is left")
        self.assertEqual(["card ab-shape"], by["ab-s4"]["waitsOn"])
        self.assertFalse(by["ab-s4"]["steps"]["designed"], "a sketch is not designed")
        self.assertIsNone(by["ab-s1"]["steps"]["answered"], "answered is not worked out yet")
        self.assertIsNone(by["ab-s1"]["steps"]["seenInPlay"], "seen in play is not worked out yet")

    def test_an_unbuilt_after_is_waited_on(self):
        self.write(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "Unbuilt", "state": "firm", "go": "waits"}}))
        by = {s["id"]: s for s in dp.progress(dp.load(self.root))[0]["slices"]}
        self.assertEqual(["a go", "slice ab-s1"], by["ab-s3"]["waitsOn"])

    def test_no_folder_is_no_projects(self):
        shutil.rmtree(self.root / "config" / "designs")
        self.assertEqual([], dp.load(self.root))

    def test_malformed_lists_are_refused(self):
        self.refused("{not json", "could not be read")
        self.refused({**PROJECT, "schemaVersion": 2}, "schemaVersion 1")
        self.refused(PROJECT, "named after its project", name="other")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-1", "name": "x"}}), "must be the project's id")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "x", "state": "done"}}), "state 'done'")
        self.refused(self.changed(**{"ab-s5": {"id": "ab-s5", "name": "x", "state": "dropped"}}), "'why'")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "x", "built": [{"mod": "M", "version": "1.2"}]}}),
                     "three numbers")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "x", "go": {"date": "18 Dec", "words": "go"}}}), "YYYY-MM-DD")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "x", "pieces": [{"id": "ab-s1.1", "name": "p", "pieces": []}]}}),
                     "one level only")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "x", "pieces": [{"id": "ab-s2.1", "name": "p"}]}}),
                     "a dot and a number")
        self.refused(self.changed(**{"ab-s1": {"id": "ab-s1", "name": "x", "built": [{"mod": "M", "version": "1.0.0"}],
                                               "pieces": [{"id": "ab-s1.1", "name": "p"}]}}), "through its pieces")
        self.refused(self.changed(**{"ab-s3": {"id": "ab-s3", "name": "x", "after": ["ab-s9"]}}), "no list holds")
        self.refused(self.changed(**{"ab-s6": {"id": "ab-s6", "name": "x", "state": "merged", "into": "ab-s6"}}), "into itself")
        self.refused({**PROJECT, "project": {**PROJECT["project"], "since": {"ExampleMod": "soon"}}}, "'since'")

    def test_a_thing_named_twice_is_read_once(self):
        data = self.changed(**{"ab-s1": {**PROJECT["slices"][0], "rows": ["AB2", "AB1", "AB2"],
                                         "built": PROJECT["slices"][0]["built"] * 2}})
        data["project"]["records"] = ["docs/b.md", "docs/a.md", "docs/b.md", "docs/b.md"]
        self.write(data)
        project = dp.load(self.root)[0]
        self.assertEqual(project["records"], ["docs/b.md", "docs/a.md"])
        self.assertEqual(project["slices"][0]["rows"], ["AB2", "AB1"])
        self.assertEqual(project["slices"][0]["built"], PROJECT["slices"][0]["built"])

    def test_a_sketch_is_never_built(self):
        self.refused(self.changed(**{"ab-s4": {"id": "ab-s4", "name": "x", "state": "sketch",
                                               "built": [{"mod": "M", "version": "1.0.0"}]}}), "a sketch can never")
        self.refused(self.changed(**{"ab-s4": {"id": "ab-s4", "name": "x", "state": "sketch", "pieces": [
            {"id": "ab-s4.1", "name": "p", "built": [{"mod": "M", "version": "1.0.0"}]}]}}), "a sketch can never")
        self.refused(self.changed(**{"ab-s4": {"id": "ab-s4", "name": "x", "state": "sketch",
                                               "go": {"date": "2026-12-18", "words": "go"}}}), "cannot have a go")

    def test_an_id_used_twice_is_refused(self):
        data = copy.deepcopy(PROJECT)
        data["slices"].append({"id": "ab-s1", "name": "Again"})
        self.refused(data, "used twice")

    def test_two_projects_with_one_id_are_refused(self):
        other = copy.deepcopy(PROJECT)
        other["slices"] = [{"id": "ab-s20", "name": "Elsewhere"}]
        projects = [dp.parse(json.dumps(PROJECT), "config/designs/ab.json"), dp.parse(json.dumps(other), "x/ab.json")]
        with self.assertRaises(dp.DesignError) as caught:
            dp.cross_check(projects)
        self.assertIn("two projects are called 'ab'", str(caught.exception))

    def test_a_slice_id_held_by_another_project_is_refused(self):
        self.write(PROJECT)
        other = {"schemaVersion": 1, "project": {"id": "ab-yd", "title": "Clash"},
                 "slices": [{"id": "ab-yd-s1", "name": "Same as ab's part slice"}]}
        self.refused(other, "used twice", name="ab-yd", alone=False)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class CheckTests(Base):
    def setUp(self):
        super().setUp()
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            git(self.root, "config", key, value)
        write_product(self.root, "example-mod", "mod", "ExampleMod", CHANGELOG)

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "lists")

    def run_check(self, environ=None):
        out = io.StringIO()
        code = dp.main(["check", "--root", str(self.root), "--json"], out=out, environ=environ or {})
        return code, json.loads(out.getvalue())["data"]

    def test_no_last_commit_reads_and_says_it_could_not_compare(self):
        self.write(PROJECT)
        code, data = self.run_check()
        self.assertEqual((0, False), (code, data["comparedWithHead"]))

    def test_an_id_lost_since_the_last_commit_is_refused(self):
        self.write(PROJECT)
        self.commit()
        self.assertEqual(0, self.run_check()[0])
        data = copy.deepcopy(PROJECT)
        data["slices"] = [s for s in data["slices"] if s["id"] != "ab-yd-s1"]
        data["slices"][1]["pieces"] = data["slices"][1]["pieces"][:1]
        self.write(data)
        code, out = self.run_check()
        self.assertEqual(1, code)
        self.assertIn("ab-s2.2, ab-yd-s1 were in the last commit's lists", out["refusal"])

    def test_a_deleted_list_loses_its_ids(self):
        self.write(PROJECT)
        self.commit()
        (self.root / "config" / "designs" / "ab.json").unlink()
        code, out = self.run_check()
        self.assertEqual(1, code)
        self.assertIn("ab-s1", out["refusal"])

    def test_dropping_with_a_reason_keeps_the_id(self):
        self.write(PROJECT)
        self.commit()
        self.write(self.changed(**{"ab-s3": {"id": "ab-s3", "name": "Waits for a go", "state": "dropped", "why": "not needed"}}))
        self.assertEqual(0, self.run_check()[0])

    def test_check_reads_what_is_staged_when_the_guard_asks(self):
        self.write(PROJECT)
        self.commit()
        self.write("{broken")
        self.assertEqual(1, self.run_check()[0], "the working tree is broken")
        code, data = self.run_check(tree.staged_environ({}, self.root))
        self.assertEqual((0, tree.STAGED), (code, data["tree"]), "what is staged is still the good list")


class ReportTests(Base):
    def run_main(self, *argv):
        out = io.StringIO()
        code = dp.main([*argv, "--root", str(self.root)], out=out, environ={})
        return code, out.getvalue()

    def test_list_shows_firm_sketches_and_dropped_apart(self):
        self.write(PROJECT)
        code, text = self.run_main("list")
        self.assertEqual(0, code)
        self.assertIn("ab: firm slices", text)
        self.assertIn("ab-s4: An idea (waits on card ab-shape)", text)
        self.assertIn("ab-s5: Not wanted, dropped: the owner chose otherwise", text)
        self.assertIn("ab-s6: Folded in, merged into ab-s2", text)
        self.assertIn("1 of 2 pieces built", text)
        self.assertNotIn("untested", text.lower())

    def test_list_keeps_a_refused_list_to_its_own_repository(self):
        self.write("{broken")
        code, text = self.run_main("list", "--json")
        self.assertEqual(0, code)
        [entry] = json.loads(text)["data"]["repositories"]
        self.assertIn("could not be read", entry["refusal"])
        self.assertEqual([], entry["projects"])

    def test_brief_names_slices_to_build_and_goes_to_ask_for(self):
        self.write(PROJECT)
        code, text = self.run_main("brief", "--json")
        [entry] = json.loads(text)["data"]["repositories"]
        self.assertEqual(["ab-s2", "ab-yd-s1"], [line.split(":")[0] for line in entry["ready"]])
        self.assertEqual(["ab-s3: Waits for a go"], entry["waitingForGo"])

    def test_brief_says_nothing_when_nothing_waits(self):
        self.write({"schemaVersion": 1, "project": {"id": "ab", "title": "Done"}, "slices": [
            {"id": "ab-s1", "name": "Built", "go": {"date": "2026-12-18", "words": "Go"},
             "built": [{"mod": "M", "version": "1.0.0"}]}]})
        code, text = self.run_main("brief")
        self.assertEqual((0, ""), (code, text.strip()))


if __name__ == "__main__":
    unittest.main()
