"""design-progress (1.284.0, phobos-rimworld's slice dp-s2): the gate step that holds the design lists to the changelogs (DP7), a
slice built in another repository (the owner's card dp-other-repository, "Name the repository"), `slices` on cards and picks (DP6),
and "answered" worked out from the cards. Synthetic lists, changelogs and throwaway repositories only."""
import copy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import decisions, design_progress as dp, picks
from phobos_modkit.gate import runner, tree
from test_design_progress import CHANGELOG, HAVE_GIT, PROJECT, git, write_product

KIT_CHANGELOG = """# Other tool changelog

## [2.0.0] - 2026-12-18

### Added

- **A tool's change** (the made-up design's slice ab-s3), named in an item, as a tool's changelog may.
"""


def card(card_id, slices=None, **more):
    found = {"id": card_id, "question": "Which way?", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
             "lean": "a", "from": "docs/ab.md", **more}
    if slices is not None:
        found["slices"] = slices
    return found


PICK = {"id": "kettle", "title": "The kettle", "kind": "picture", "tries": [{"id": "1", "path": "a.png"}, {"id": "2", "path": "b.png"}]}


class Repository(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "config" / "designs").mkdir(parents=True)
        # Nothing of the PC's: no games list, and answers and picks in folders of the test's own.
        self.environ = {"PHOBOS_COMPANION_GAMES": str(self.base / "no-games.json"),
                        "PHOBOS_DECISIONS": str(self.base / "answers"), "PHOBOS_PICKS": str(self.base / "picked"),
                        "PHOBOS_SETTINGS": str(self.base / "no-settings.json")}
        write_product(self.root, "example-mod", "mod", "ExampleMod", CHANGELOG)

    def write_list(self, data):
        (self.root / "config" / "designs" / "ab.json").write_text(json.dumps(data), encoding="utf-8", newline="\n")

    def changed(self, **slices):
        data = copy.deepcopy(PROJECT)
        for key, value in slices.items():
            for n, one in enumerate(data["slices"]):
                if one["id"] == key:
                    data["slices"][n] = value
                    break
            else:
                data["slices"].append(value)
        return data

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def run_check(self, environ=None):
        out = io.StringIO()
        code = dp.main(["check", "--root", str(self.root), "--json"], out=out, environ={**self.environ, **(environ or {})})
        return code, json.loads(out.getvalue())["data"]

    def problems(self):
        code, data = self.run_check()
        self.assertEqual(1, code, data)
        return data["problems"]


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class HoldTests(Repository):
    def setUp(self):
        super().setUp()
        git(self.root, "init", "-q", "-b", "main")
        for key, value in (("core.fsmonitor", "false"), ("user.email", "test@example.com"), ("user.name", "Test"),
                           ("core.autocrlf", "false")):
            git(self.root, "config", key, value)

    def test_list_gives_each_project_the_date_its_list_last_changed(self):
        """1.285.0 (DP10): the Companion puts the most recently worked on project first."""
        self.write_list(PROJECT)
        out = io.StringIO()
        dp.main(["list", "--root", str(self.root), "--json"], out=out, environ=self.environ)
        [project] = json.loads(out.getvalue())["data"]["repositories"][0]["projects"]
        self.assertIsNone(project["lastChanged"], "a list never committed has no date")
        git(self.root, "add", "-A")
        subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=", "commit", "-q", "-m", "lists"], cwd=self.root,
                       check=True, capture_output=True, env={**os.environ, "GIT_COMMITTER_DATE": "2026-12-17T10:00:00+11:00"})
        out = io.StringIO()
        dp.main(["list", "--root", str(self.root), "--json"], out=out, environ=self.environ)
        [project] = json.loads(out.getvalue())["data"]["repositories"][0]["projects"]
        self.assertEqual("2026-12-17", project["lastChanged"])

    def test_lists_that_agree_with_the_changelogs_pass(self):
        self.write_list(PROJECT)
        code, data = self.run_check()
        self.assertEqual((0, []), (code, data["notes"]))

    def test_a_built_version_must_name_its_slice(self):
        self.write("CHANGELOG.md", CHANGELOG.replace("(slice ab-s1)", "(the first slice)"))
        self.write_list(PROJECT)
        [problem] = self.problems()
        self.assertIn("ab-s1: marked built in ExampleMod 1.1.0, whose changelog does not name it", problem)
        self.assertIn("opening paragraph", problem)

    def test_a_built_version_the_changelog_lacks_is_refused(self):
        self.write_list(self.changed(**{"ab-s1": {**PROJECT["slices"][0], "built": [{"mod": "ExampleMod", "version": "1.1.5"}]}}))
        self.assertTrue(any("which its changelog has no version for" in p for p in self.problems()))

    def test_a_named_slice_must_be_built_there_unless_toward(self):
        self.write("CHANGELOG.md", CHANGELOG.replace("design.", "design, and slice ab-s3."))
        self.write_list(PROJECT)
        [problem] = self.problems()
        self.assertIn("ExampleMod 1.2.0 names slice ab-s3, which its list does not show as built there", problem)
        self.write("CHANGELOG.md", CHANGELOG.replace("design.", "design, and work toward slice ab-s3."))
        self.assertEqual(0, self.run_check()[0])

    def test_naming_a_slice_that_has_a_built_piece_there_passes(self):
        self.write("CHANGELOG.md", CHANGELOG.replace("design.", "design (slice ab-s2)."))
        self.write_list(PROJECT)
        self.assertEqual(0, self.run_check()[0])

    def test_a_slice_no_list_holds_is_refused(self):
        self.write("CHANGELOG.md", CHANGELOG.replace("design.", "design, and slice ab-s30."))
        self.write_list(PROJECT)
        self.assertEqual(["ExampleMod 1.2.0 names slice ab-s30, which no list holds"], self.problems())

    def test_another_projects_slice_is_not_ours_to_hold(self):
        self.write("CHANGELOG.md", CHANGELOG.replace("design.", "design, and slice zz-s4 of someone else's."))
        self.write_list(PROJECT)
        self.assertEqual(0, self.run_check()[0])

    def test_a_mod_names_slices_only_in_the_opening_paragraph(self):
        self.write("CHANGELOG.md", CHANGELOG.replace("- **A thing** for players.", "- **A thing** for players (slice ab-s2.1)."))
        self.write_list(PROJECT)
        [problem] = self.problems()
        self.assertIn("names slice ab-s2.1 in an item: a mod's items are players' news", problem)

    def test_versions_before_since_are_not_read(self):
        self.write_list(PROJECT)
        self.assertEqual(0, self.run_check()[0], "0.9.0's slice ab-s9 is before since 1.0.0")
        self.write_list({**PROJECT, "project": {**PROJECT["project"], "since": {}}})
        self.assertIn("ExampleMod 0.9.0 names slice ab-s9, which no list holds", self.problems())

    def test_a_built_version_before_since_is_taken_on_the_lists_word(self):
        """1.287.0 (slice dp-s5, DP11): a converted record's builds came before its list, so their openings never name a slice."""
        old = {**PROJECT["slices"][0], "built": [*PROJECT["slices"][0]["built"], {"mod": "ExampleMod", "version": "0.9.0"}]}
        self.write("CHANGELOG.md", CHANGELOG.replace("slice ab-s9", "the old work"))
        self.write_list(self.changed(**{"ab-s1": old}))
        code, data = self.run_check()
        self.assertEqual(0, code, data)
        self.assertTrue(any("1 built mark older than its since, taken on the list's word" in n for n in data["notes"]), data["notes"])
        missing = {**old, "built": [*PROJECT["slices"][0]["built"], {"mod": "ExampleMod", "version": "0.8.0"}]}
        self.write_list(self.changed(**{"ab-s1": missing}))
        self.assertTrue(any("which its changelog has no version for" in p for p in self.problems()),
                        "the version must still be in the changelog")
        self.write_list({**self.changed(**{"ab-s1": old}), "project": {**PROJECT["project"], "since": {}}})
        self.assertTrue(any("ab-s1: marked built in ExampleMod 0.9.0, whose changelog does not name it" in p for p in self.problems()),
                        "with no since it is held as before")

    def test_a_piece_may_be_numbered_0(self):
        """1.287.0 (slice dp-s5): a record that counts its pieces from 0 keeps its numbers."""
        data = copy.deepcopy(PROJECT)
        data["slices"][1]["pieces"].insert(0, {"id": "ab-s2.0", "name": "The frame first"})
        self.write_list(data)
        self.assertEqual(0, self.run_check()[0])
        self.assertEqual(["ab-s2.0"], dp.parse_slices(["ab-s2.0"]))
        self.assertEqual("ab-s2.0", dp.NAMED.search("work toward slice ab-s2.0 here").group(2))

    def test_a_since_naming_no_product_is_refused(self):
        self.write_list({**PROJECT, "project": {**PROJECT["project"], "since": {"NoSuchMod": "1.0.0"}}})
        self.assertTrue(any("since names NoSuchMod, which no product here" in p for p in self.problems()))

    def test_a_built_entry_naming_no_product_is_refused(self):
        self.write_list(self.changed(**{"ab-s1": {**PROJECT["slices"][0], "built": [{"mod": "NoSuchMod", "version": "1.1.0"}]}}))
        self.assertTrue(any("names NoSuchMod, which no product of repo is known by" in p for p in self.problems()))

    def test_the_staged_changelog_is_the_one_held(self):
        self.write_list(PROJECT)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "agreed")
        self.write("CHANGELOG.md", CHANGELOG.replace("(slice ab-s1)", "(the first slice)"))
        self.assertEqual(1, self.run_check()[0], "the working tree has lost the name")
        code, data = self.run_check(tree.staged_environ({}, self.root))
        self.assertEqual((0, tree.STAGED), (code, data["tree"]), "what is staged still names it")


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class OtherRepositoryTests(Repository):
    """The owner's card dp-other-repository: a built entry names the repository; a submodule or the games list finds it."""

    def setUp(self):
        super().setUp()
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "core.fsmonitor", "false")
        built = {"id": "ab-s3", "name": "Built in a tool", "go": {"date": "2026-12-18", "words": "Go"},
                 "built": [{"repository": "other-tool", "mod": "Other Tool", "version": "2.0.0"}]}
        self.data = self.changed(**{"ab-s3": built})
        self.data["project"]["since"] = {"ExampleMod": "1.0.0", "Other Tool": "2.0.0"}
        self.write_list(self.data)

    def make_other(self, folder):
        write_product(folder, "tools-other", "tool", "Other Tool", KIT_CHANGELOG)

    def test_a_submodule_holds_its_changelog_to_the_list(self):
        self.make_other(self.root / "external" / "other-tool")
        self.write(".gitmodules", '[submodule "external/other-tool"]\n\tpath = external/other-tool\n\turl = ../other-tool\n')
        code, data = self.run_check()
        self.assertEqual((0, []), (code, data["notes"]), data)
        self.write("external/other-tool/CHANGELOG.md", KIT_CHANGELOG.replace("slice ab-s3", "third slice"))
        [problem] = self.problems()
        self.assertIn("ab-s3: marked built in Other Tool 2.0.0, whose changelog does not name it", problem)
        self.assertIn("entries", problem, "a tool's changelog is read whole")

    def test_the_games_list_finds_it_too(self):
        self.make_other(self.base / "other-tool")
        games = self.base / "games.json"
        games.write_text(json.dumps({"root": str(self.base), "games": [{"id": "g", "name": "G", "repositories": ["other-tool"]}]}),
                         encoding="utf-8")
        code, data = self.run_check({"PHOBOS_COMPANION_GAMES": str(games)})
        self.assertEqual((0, []), (code, data["notes"]), data)

    def test_another_repositorys_unfinished_words_stop_nothing(self):
        """30 Dec 2026: a half-done entry in the Companion's checkout stopped every gate of phobos-rimworld for a quarter of an hour."""
        other = self.base / "other-tool"
        self.make_other(other)
        git(other, "init", "-q", "-b", "main")
        git(other, "config", "core.fsmonitor", "false")
        git(other, "add", "CHANGELOG.md", "config")
        git(other, "-c", "user.name=A", "-c", "user.email=a@example.invalid", "commit", "-qm", "one")
        games = self.base / "games.json"
        games.write_text(json.dumps({"root": str(self.base), "games": [{"id": "g", "name": "G", "repositories": ["other-tool"]}]}),
                         encoding="utf-8")
        listed = {"PHOBOS_COMPANION_GAMES": str(games)}
        half_done = "# Other tool changelog\n\n## [3.0.0] - 2026-12-30\n\n### Added\n\n- **More** (slice ab-s4).\n\n"
        (other / "CHANGELOG.md").write_text(KIT_CHANGELOG.replace("# Other tool changelog\n\n", half_done), encoding="utf-8", newline="\n")
        code, data = self.run_check(listed)
        self.assertEqual((0, []), (code, data["notes"]), data)
        # Once committed it is a note here, never a refusal: this list is marked in a commit of its own.
        git(other, "-c", "user.name=A", "-c", "user.email=a@example.invalid", "commit", "-qam", "two")
        code, data = self.run_check(listed)
        self.assertEqual(0, code, data)
        self.assertIn("Other Tool 3.0.0, in other-tool, names slice ab-s4, which its list here does not show as built yet", data["notes"])

    def test_a_version_not_there_yet_is_stated_to_the_run_around_it(self):
        self.make_other(self.root / "external" / "other-tool")
        self.write(".gitmodules", '[submodule "external/other-tool"]\n\tpath = external/other-tool\n\turl = ../other-tool\n')
        self.data["slices"][2]["built"][0]["version"] = "2.1.0"
        self.write_list(self.data)
        stated = self.base / "needs.jsonl"
        code, _ = self.run_check({"PHOBOS_CLAIMS_NEEDS": str(stated)})
        self.assertEqual(1, code)
        said = [json.loads(line) for line in stated.read_text(encoding="utf-8").splitlines()]
        self.assertIn({"what": "Other Tool 2.1.0", "why": "ab-s3 is marked built in it"}, said)

    def test_a_repository_not_on_this_pc_is_noted_never_refused(self):
        code, data = self.run_check()
        self.assertEqual(0, code, data)
        self.assertTrue(any("built in other-tool 2.0.0, which is not on this PC" in n for n in data["notes"]), data["notes"])
        self.assertTrue(any("since names Other Tool" in n for n in data["notes"]), data["notes"])

    def test_a_repository_field_must_be_a_folder_name(self):
        bad = copy.deepcopy(self.data)
        bad["slices"][2]["built"][0]["repository"] = "../elsewhere"
        self.write_list(bad)
        with self.assertRaises(dp.DesignError) as caught:
            dp.load(self.root)
        self.assertIn("must be a folder's name", str(caught.exception))


class CardTests(Repository):
    """DP6: `slices` on cards and picks, carried through, refused when no list holds the slice; answered from the cards."""

    def test_cards_carry_their_slices_and_the_check_refuses_an_unknown_one(self):
        self.write_list(PROJECT)
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [card("ab-shape", ["ab-s4"]), card("old")]}))
        self.assertEqual((2, tree.Disk.kind), decisions.check(self.root, self.environ))
        found = {d["id"]: d for d in decisions.listed(self.root, self.environ)}
        self.assertEqual((["ab-s4"], []), (found["ab-shape"]["slices"], found["old"]["slices"]))
        out = io.StringIO()
        decisions.main(["list", "--root", str(self.root)], out=out, environ=self.environ)
        self.assertIn("[blocks slice ab-s4]", out.getvalue())
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [card("ab-shape", ["ab-s40"])]}))
        with self.assertRaises(decisions.DecisionError) as caught:
            decisions.check(self.root, self.environ)
        self.assertIn("ab-shape's slice ab-s40 is in no design list", str(caught.exception))

    def test_a_malformed_slices_field_is_refused(self):
        for bad in ("ab-s1", ["AB S1"], [3]):
            with self.assertRaises(decisions.DecisionError):
                decisions.parse_config(json.dumps({"decisions": [card("x", bad)]}))
            with self.assertRaises(picks.PickError):
                picks.check_pick({**PICK, "slices": bad})

    def test_a_card_naming_a_slice_in_a_repository_with_no_lists_is_refused(self):
        shutil.rmtree(self.root / "config" / "designs")
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [card("ab-shape", ["ab-s4"])]}))
        with self.assertRaises(decisions.DecisionError):
            decisions.check(self.root, self.environ)

    def test_picks_carry_their_slices_and_the_check_refuses_an_unknown_one(self):
        self.write_list(PROJECT)
        self.write("config/picks.json", json.dumps({"schemaVersion": 1, "picks": [{**PICK, "slices": ["ab-s2.2"]}]}))
        self.assertEqual(1, picks.check(self.root, self.environ)[0])
        self.assertEqual(["ab-s2.2"], picks.listed(self.root, self.environ)[1][0]["slices"])
        self.write("config/picks.json", json.dumps({"schemaVersion": 1, "picks": [{**PICK, "slices": ["ab-s2.9"]}]}))
        with self.assertRaises(picks.PickError) as caught:
            picks.check(self.root, self.environ)
        self.assertIn("kettle's slice ab-s2.9 is in no design list", str(caught.exception))

    def test_answered_comes_from_the_cards_and_waits_name_them(self):
        self.write_list(PROJECT)
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [
            card("ab-piece", ["ab-s2.2"]), card("ab-done", ["ab-s3"])]}))
        self.write("config/picks.json", json.dumps({"schemaVersion": 1, "picks": [{**PICK, "slices": ["ab-s2"]}]}))
        (self.base / "answers").mkdir()
        (self.base / "answers" / "repo.jsonl").write_text(json.dumps({"format": 1, "id": "ab-done", "option": "a"}) + "\n",
                                                           encoding="utf-8")
        [project] = dp.progress(dp.load(self.root), *dp.cards_and_picks(self.root, self.environ))
        by = {s["id"]: s for s in project["slices"]}
        self.assertTrue(by["ab-s1"]["steps"]["answered"], "no card names it")
        self.assertFalse(by["ab-s2"]["steps"]["answered"], "a card names one of its pieces")
        self.assertEqual(["card ab-piece", "pick kettle"], by["ab-s2"]["waitsOn"])
        self.assertIn("card ab-done (answered, to act on)", by["ab-s3"]["waitsOn"])
        self.assertIsNone(by["ab-s4"]["steps"]["answered"], "a sketch is not answered")
        self.assertNotIn("answered", by["ab-s1"]["notYet"])
        out = io.StringIO()
        dp.main(["brief", "--root", str(self.root), "--json"], out=out, environ=self.environ)
        [entry] = json.loads(out.getvalue())["data"]["repositories"]
        self.assertEqual(["ab-yd-s1"], [line.split(":")[0] for line in entry["ready"]], "a card or a pick holds ab-s2 back")

    def test_waits_carry_their_kind_and_whether_they_wait_on_the_owner(self):
        """1.285.0 (phobos-rimworld's slice dp-s3, DP10): waitsFor, for a page to link each wait, and needsYou for Home."""
        self.write_list(PROJECT)
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [
            card("ab-piece", ["ab-s2.2"]), card("ab-done", ["ab-s3"])]}))
        self.write("config/picks.json", json.dumps({"schemaVersion": 1, "picks": [{**PICK, "slices": ["ab-s2"]}]}))
        (self.base / "answers").mkdir()
        (self.base / "answers" / "repo.jsonl").write_text(json.dumps({"format": 1, "id": "ab-done", "option": "a"}) + "\n",
                                                           encoding="utf-8")
        [project] = dp.progress(dp.load(self.root), *dp.cards_and_picks(self.root, self.environ))
        by = {s["id"]: s for s in project["slices"]}
        self.assertEqual([("card", "ab-piece", False, True), ("pick", "kettle", False, True)],
                         [(w["kind"], w["id"], w["done"], w["owner"]) for w in by["ab-s2"]["waitsFor"]])
        self.assertEqual([("go", None, True), ("card", "ab-done", False)],
                         [(w["kind"], w["id"], w["owner"]) for w in by["ab-s3"]["waitsFor"]], "an answered card waits on a session")
        self.assertEqual([w["words"] for w in by["ab-s3"]["waitsFor"]], by["ab-s3"]["waitsOn"], "the words stay as they were")
        self.assertEqual([("words", "card ab-shape", False)],
                         [(w["kind"], w["words"], w["owner"]) for w in by["ab-s4"]["waitsFor"]])
        self.assertEqual({"ab-s2", "ab-s3"}, {s["id"] for s in project["slices"] if s["needsYou"]},
                         "a built slice, a sketch, a dropped one and one with nothing in its way never need the owner")

    def test_a_card_from_a_listed_record_naming_no_slice_is_noted(self):
        self.write_list({**PROJECT, "project": {**PROJECT["project"], "since": {}}, "slices": [
            {"id": "ab-s1", "name": "Planned", "go": "waits"}]})
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [card("ab-whole")]}))
        self.assertEqual(["cards from a listed project's record that name no slice: ab-whole"],
                         dp.unsliced_cards(self.root, dp.load(self.root), self.environ))


class GateStepTests(Repository):
    def test_a_repository_with_design_lists_gets_the_step(self):
        names = [s.name for s in runner.kit_steps(self.root)]
        self.assertIn("design progress", names)
        step = next(s for s in runner.kit_steps(self.root) if s.name == "design progress")
        self.assertEqual(["design-progress", "check"], step.run[3:5])
        self.assertTrue(step.at_commit, "it runs again at the commit, on what is staged")
        shutil.rmtree(self.root / "config" / "designs")
        self.assertNotIn("design progress", [s.name for s in runner.kit_steps(self.root)])


class ChangelogReaderTests(unittest.TestCase):
    def test_openings_and_items_are_kept_apart(self):
        found = dp.changelog_versions(CHANGELOG)
        self.assertEqual(["1.2.0", "1.1.0", "0.9.0"], list(found))
        self.assertEqual("The second slice's first piece, slice ab-s2.1 of the made-up design.", found["1.2.0"]["opening"])
        self.assertEqual(["**A thing** for players."], found["1.2.0"]["items"])

    def test_the_names_a_changelog_gives(self):
        named = [(bool(m.group(1)), m.group(2)) for m in dp.NAMED.finditer(
            "Slice wi-s2.3, toward slice sub-yd-s2, slices dp-s4 and slice F1; slice\n dp-s1.")]
        self.assertEqual([(False, "wi-s2.3"), (True, "sub-yd-s2"), (False, "dp-s1")], named)


if __name__ == "__main__":
    unittest.main()
