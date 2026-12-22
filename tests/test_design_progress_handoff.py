"""design-progress handoff (1.288.0, phobos-rimworld's slice ho-s1, HO1 and HO2): one slice's prompt for a session in six parts, in
order, and what it does for a slice not ready (the owner's card ho-blocked: a planning handoff with no go; warn and hand off with a go
and other waits open). Synthetic lists, cards, rules files and a throwaway repository only."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import design_progress as dp
from test_design_progress import CHANGELOG, PROJECT, write_product
from test_design_progress_hold import card

AGENTS = """# Made-up contributor instructions

**This repository's gate is `python scripts/gate.py`** (made up).

## Rules kept beside their work

- **Tools and tests**: [`scripts/AGENTS.md`](scripts/AGENTS.md). Before writing a script
  or a test.
- **Guides and records**: [`docs/AGENTS.md`](docs/AGENTS.md). Before writing a record.
- A line that links nothing.
"""

EVERY_SESSION = """# Rules for every session

| Before | Read |
| --- | --- |
| Writing a changelog entry | [changelogs.md](changelogs.md) |
| Designing or building a new behaviour | [designs.md](designs.md) |
| Naming anything players see | [brand.md](brand.md) |
"""

PARTS = ["1. What to build", "2. Where it stands", "3. The cards for it", "4. What to read first", "5. What to claim",
         "6. What finishing means"]


class Handoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "repo"
        (self.root / "config" / "designs").mkdir(parents=True)
        self.environ = {"PHOBOS_COMPANION_GAMES": str(self.base / "no-games.json"),
                        "PHOBOS_DECISIONS": str(self.base / "answers"), "PHOBOS_PICKS": str(self.base / "picked"),
                        "PHOBOS_SETTINGS": str(self.base / "no-settings.json")}
        write_product(self.root, "example-mod", "mod", "ExampleMod", CHANGELOG)
        self.write("config/designs/ab.json", json.dumps(PROJECT))
        self.write("AGENTS.md", AGENTS)
        # The kit as a submodule, pinned where a game's repository keeps it.
        self.write(".gitmodules", '[submodule "external/kit"]\n\tpath = external/kit\n')
        self.write("external/kit/rules/every-session.md", EVERY_SESSION)
        self.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [
            card("ab-open", ["ab-yd-s1"], question="Which hull?"), card("ab-done", ["ab-s2.2"], question="Which way round?")]}))
        (self.base / "answers").mkdir()
        (self.base / "answers" / "repo.jsonl").write_text(
            json.dumps({"format": 1, "id": "ab-done", "option": "b", "words": "the other way"}) + "\n", encoding="utf-8")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def run_handoff(self, wanted, as_json=True):
        out = io.StringIO()
        code = dp.main(["handoff", wanted, "--root", str(self.root), *(["--json"] if as_json else [])], out=out,
                       environ=self.environ)
        return code, (json.loads(out.getvalue())["data"] if as_json else out.getvalue())

    def test_a_ready_slice_lists_the_six_parts_in_order(self):
        code, text = self.run_handoff("ab-s2", as_json=False)
        self.assertEqual(0, code)
        self.assertIn("# Hand off: ab-s2", text)
        places = [text.index(f"## {part}") for part in PARTS]
        self.assertEqual(sorted(places), places)
        self.assertIn("Record docs/ab.md", text)
        self.assertIn("After ab-s1: built, ExampleMod 1.1.0", text)
        self.assertIn("Piece ab-s2.1: Piece one (built: ExampleMod 1.2.0)", text)

    def test_the_parts_as_fields(self):
        code, data = self.run_handoff("ab-s2")
        self.assertEqual((0, dp.BUILD, []), (code, data["mode"], data["stops"]))
        self.assertEqual({"date": "2026-12-18", "words": "Go"}, data["standing"]["go"])
        self.assertEqual([{"id": "ab-s1", "built": True, "versions": [{"mod": "ExampleMod", "version": "1.1.0"}]}],
                         data["standing"]["after"])
        # An answered card is acted on first, and holds nothing back.
        self.assertEqual([{"id": "ab-done", "question": "Which way round?", "answer": "B: \"the other way\""}],
                         data["cards"]["toActOn"])
        self.assertEqual([], data["cards"]["open"])
        self.assertEqual(["config/designs/ab.json"], data["claims"]["files"])
        self.assertEqual([{"mod": "ExampleMod", "repository": None, "latest": "1.2.0"}], data["claims"]["mods"])
        self.assertIn("Name it as `slice ab-s2` in that version's changelog, in a mod's opening paragraph, never an item",
                      data["finishing"])
        self.assertTrue(any("`python scripts/gate.py && git commit ...`" in step for step in data["finishing"]))

    def test_what_to_read_first_comes_from_agents_and_the_shared_rules(self):
        _, data = self.run_handoff("ab-s2")
        first = data["readFirst"]
        self.assertEqual(["scripts/AGENTS.md", "docs/AGENTS.md"], [r["path"] for r in first["rulesFiles"]])
        self.assertEqual("Before writing a script or a test.", first["rulesFiles"][0]["covers"])
        self.assertEqual([False, True], [r["holdsRecord"] for r in first["rulesFiles"]])
        self.assertEqual("external/kit/rules/every-session.md", first["sharedRulesFile"])
        # Only the rows a slice's work needs, by their file: brand.md is not one.
        self.assertEqual(["external/kit/rules/changelogs.md", "external/kit/rules/designs.md"],
                         [r["path"] for r in first["sharedRules"]])
        self.assertIsNone(first["touches"])

    def test_a_go_with_an_open_card_warns_and_hands_off(self):
        code, data = self.run_handoff("ab-yd-s1")
        self.assertEqual((0, dp.WARN, ["card ab-open"]), (code, data["mode"], data["stops"]))
        self.assertEqual([{"id": "ab-open", "question": "Which hull?"}], data["cards"]["open"])
        _, text = self.run_handoff("ab-yd-s1", as_json=False)
        self.assertIn("**Not cleared: card ab-open.", text)
        self.assertLess(text.index("Not cleared"), text.index("## 1. What to build"))

    def test_no_go_is_a_planning_handoff(self):
        for wanted in ("ab-s3", "ab-s4"):  # a firm slice without a go, and a sketch
            code, data = self.run_handoff(wanted)
            self.assertEqual((0, dp.PLAN), (code, data["mode"]), wanted)
            self.assertEqual([], data["claims"]["mods"])
            self.assertIn("docs/ab.md", data["claims"]["files"])
            self.assertTrue(data["finishing"][0].startswith(f"Plan {wanted}, never build it"))
        _, text = self.run_handoff("ab-s3", as_json=False)
        self.assertIn("# Hand off to plan: ab-s3", text)
        self.assertIn("After ab-s1: built", text)

    def test_a_built_slice_has_nothing_to_hand_off(self):
        code, data = self.run_handoff("ab-s1")
        self.assertEqual((0, dp.BUILT), (code, data["mode"]))
        _, text = self.run_handoff("ab-s1", as_json=False)
        self.assertIn("nothing to hand off", text)

    def test_a_piece_hands_off_its_slice(self):
        code, data = self.run_handoff("ab-s2.2")
        self.assertEqual((0, "ab-s2", "ab-s2.2"), (code, data["slice"]["id"], data["slice"]["piece"]["id"]))

    def test_refused(self):
        for wanted, words in (("ab-s5", "dropped"), ("ab-s6", "merged into ab-s2"), ("ab-s99", "no design list holds ab-s99")):
            code, data = self.run_handoff(wanted)
            self.assertEqual(1, code)
            self.assertFalse(data["ok"])
            self.assertIn(words, data["refusal"])

    def test_without_agents_or_shared_rules_it_still_hands_off(self):
        (self.root / "AGENTS.md").unlink()
        (self.root / ".gitmodules").unlink()
        code, data = self.run_handoff("ab-s2")
        self.assertEqual(0, code)
        self.assertEqual(([], None, []), (data["readFirst"]["rulesFiles"], data["readFirst"]["sharedRulesFile"],
                                          data["readFirst"]["sharedRules"]))
        self.assertTrue(any("the gate the repository's AGENTS.md names" in step for step in data["finishing"]))


KIT_AGENTS = """# The tool's own instructions

- **Its gate is `python tool.py check`** (made up).
- **Tag each version, and publish its release yourself once every check passed** (made up; `docs/releases.md`). Then stop.
- **Code**: [`src/AGENTS.md`](src/AGENTS.md). Before writing code.
- **Guides**: [`docs/AGENTS.md`](docs/AGENTS.md). Before writing a guide.
"""


class Elsewhere(Handoff):
    """A slice built wholly in another repository (1.312.0, slice ho-s7, HO10) is handed to a session there."""

    def setUp(self):
        super().setUp()
        self.tool = self.base / "tool"
        write_product(self.tool, "test-tool", "tool", "The Tool", "# The Tool\n\n## [Unreleased]\n\n## [2.4.0] - 2026-12-20\n\nWords.\n")
        (self.tool / "AGENTS.md").write_text(KIT_AGENTS, encoding="utf-8", newline="\n")
        self.listed("repo", "tool")
        there = {"repository": "tool", "path": "src/a.py"}
        self.slices(**{"ab-s2": {"touches": [there, {"repository": "tool", "path": "src/b/"}]},
                       "ab-s3": {"touches": [there]}, "ab-yd-s1": {"touches": [there, "src/Mod/"]}})

    def listed(self, *names):
        path = self.base / "games.json"
        path.write_text(json.dumps({"root": str(self.base), "games": [
            {"id": "sample", "name": "Sample Game", "repositories": list(names)}]}), encoding="utf-8")
        self.environ["PHOBOS_COMPANION_GAMES"] = str(path)

    def slices(self, **more):
        project = json.loads(json.dumps(PROJECT))
        for one in project["slices"]:
            one.update(more.get(one["id"], {}))
        self.write("config/designs/ab.json", json.dumps(project))

    def test_the_parts_as_fields(self):
        code, data = self.run_handoff("ab-s2")
        self.assertEqual((0, dp.BUILD, "tool", "repo"), (code, data["mode"], data["repository"], data["listRepository"]))
        self.assertEqual({"repository": "tool", "onThisPc": True, "gate": "python tool.py check", "changelogs": ["CHANGELOG.md"],
                          "release": {"words": "Tag each version, and publish its release yourself once every check passed",
                                      "document": "docs/releases.md"}, "pin": None}, data["builtIn"])
        self.assertEqual([{"id": "test-tool", "mod": "The Tool", "repository": "tool", "latest": "2.4.0"}], data["claims"]["mods"])
        self.assertEqual((["config/designs/ab.json"], ["tool src/a.py", "tool src/b/"]),
                         (data["claims"]["files"], data["claims"]["otherFiles"]))
        name, gate, release, back = data["finishing"][:4]
        self.assertIn("`slice ab-s2` (repo's)", name)
        self.assertIn("tool's CHANGELOG.md", name)
        self.assertIn("In tool, run `python tool.py check && git commit ...`", gate)
        self.assertIn("by docs/releases.md", release)
        # The list is still marked built at home, second, with home's gate.
        self.assertIn("a second, small commit in repo", back)
        self.assertIn("`python scripts/gate.py && git commit ...`", back)

    def test_what_to_read_first_comes_from_agents_and_the_shared_rules(self):
        _, data = self.run_handoff("ab-s2")
        # The other repository's rules, and only those its touches fall in; it holds no shared rules here.
        self.assertEqual((["src/AGENTS.md"], None), ([r["path"] for r in data["readFirst"]["rulesFiles"]],
                                                     data["readFirst"]["sharedRulesFile"]))

    def test_a_ready_slice_lists_the_six_parts_in_order(self):
        _, text = self.run_handoff("ab-s2", as_json=False)
        places = [text.index(f"## {part}") for part in PARTS]
        self.assertEqual(sorted(places), places)
        self.assertIn("A handoff for a session in tool, from repo config/designs/ab.json", text)
        self.assertIn("Record repo docs/ab.md", text)
        self.assertIn('claims take "repo config/designs/ab.json"', text)
        self.assertIn("The next version of The Tool in tool, after 2.4.0", text)
        self.assertIn("They are in repo's config/", text)

    def test_a_mixed_slice_and_a_plan_stay_at_home(self):
        for wanted, mode in (("ab-yd-s1", dp.WARN), ("ab-s3", dp.PLAN)):
            _, data = self.run_handoff(wanted)
            self.assertEqual((mode, "repo", None), (data["mode"], data["repository"], data["builtIn"]), wanted)
            self.assertIn("scripts/gate.py", " ".join(data["finishing"]))
        # Two other repositories are not one.
        self.slices(**{"ab-s2": {"touches": [{"repository": "tool", "path": "a"}, {"repository": "third", "path": "b"}]}})
        self.assertEqual("repo", self.run_handoff("ab-s2")[1]["repository"])

    def test_a_repository_not_on_this_pc_is_said_and_never_refused(self):
        self.listed("repo")
        code, data = self.run_handoff("ab-s2")
        self.assertEqual((0, "repo", False), (code, data["repository"], data["builtIn"]["onThisPc"]))
        self.assertTrue(any("`python scripts/gate.py && git commit ...`" in step for step in data["finishing"]))
        _, text = self.run_handoff("ab-s2", as_json=False)
        self.assertIn("built wholly in tool, which is not on this PC", text)
        self.assertNotIn("tool.py", text)

    def test_a_submodule_is_worked_on_in_its_own_checkout_and_its_pin_moves(self):
        self.write(".gitmodules", '[submodule "external/tool"]\n\tpath = external/tool\n')
        self.write("external/tool/AGENTS.md", KIT_AGENTS.replace("tool.py check", "old.py"))
        _, data = self.run_handoff("ab-s2")
        # The checkout on the games list speaks, not the pinned copy, whose gate is an older one.
        self.assertEqual(("python tool.py check", "external/tool"), (data["builtIn"]["gate"], data["builtIn"]["pin"]))
        self.assertIn("move the pin of external/tool", data["finishing"][3])
        self.assertIn("never in repo's submodule external/tool", self.run_handoff("ab-s2", as_json=False)[1])
        self.listed("repo")  # only the submodule is left to read
        self.assertEqual(("tool", "python old.py"), (lambda d: (d["repository"], d["builtIn"]["gate"]))(self.run_handoff("ab-s2")[1]))

    def test_a_piece_built_wholly_elsewhere_is_handed_off_alone(self):
        pieces = [dict(PROJECT["slices"][1]["pieces"][0], touches=["src/Mod/"]),
                  dict(PROJECT["slices"][1]["pieces"][1], touches=[{"repository": "tool", "path": "src/a.py"}])]
        self.slices(**{"ab-s2": {"pieces": pieces}})
        _, whole = self.run_handoff("ab-s2")
        self.assertEqual(("repo", "ab-s2"), (whole["repository"], whole["slice"]["handed"]["id"]))
        _, data = self.run_handoff("ab-s2.2")
        self.assertEqual(("tool", "ab-s2", "ab-s2.2"), (data["repository"], data["slice"]["id"], data["slice"]["handed"]["id"]))
        self.assertIn("`slice ab-s2.2`", data["finishing"][0])
        self.assertIn("Build its piece ab-s2.2 alone", self.run_handoff("ab-s2.2", as_json=False)[1])
        self.assertEqual("repo", self.run_handoff("ab-s2.1")[1]["repository"])  # built already: nothing to hand off alone

    def test_what_no_product_owns_is_the_one_with_the_repository_s_changelog(self):
        (self.tool / "config" / "products.json").write_text(json.dumps({"schemaVersion": 1, "products": [
            {"id": "test-tool", "kind": "program", "names": ["The Tool"], "changelog": "CHANGELOG.md"},
            {"id": "test-plug", "kind": "plugin", "names": ["A Plugin"], "changelog": "plugins/a/CHANGELOG.md"}]}), encoding="utf-8")
        _, data = self.run_handoff("ab-s2")
        self.assertEqual(["The Tool"], [m["mod"] for m in data["claims"]["mods"]])

    def test_without_agents_or_shared_rules_it_still_hands_off(self):
        (self.tool / "AGENTS.md").unlink()
        _, data = self.run_handoff("ab-s2")
        self.assertEqual((None, None), (data["builtIn"]["gate"], data["builtIn"]["release"]))
        self.assertIn("the gate tool's AGENTS.md names", data["finishing"][1])
        self.assertIn("names no tag or release", data["finishing"][2])


if __name__ == "__main__":
    unittest.main()
