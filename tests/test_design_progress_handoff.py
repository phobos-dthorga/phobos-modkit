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


if __name__ == "__main__":
    unittest.main()
