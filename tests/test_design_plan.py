"""design-progress `touches` and `plan` (1.289.0, phobos-rimworld's slice ho-s2, HO3 and HO4): the field read by the list reader, paths
mapped to products, the handoff's rules files and claims from it, and the plan's ready slices, waves and four clashes, across
repositories. Synthetic lists, products, claims boards and games lists in throwaway folders only."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import design_progress as dp
from phobos_modkit.products import Product
from test_design_progress_hold import card

GO = {"date": "2026-12-19", "words": "Go"}

AGENTS = """# Made-up contributor instructions

**This repository's gate is `python scripts/gate.py`** (made up).

- **Tools and tests**: [`scripts/AGENTS.md`](scripts/AGENTS.md). Before writing a script.
- **Code**: [`src/AGENTS.md`](src/AGENTS.md). Before writing code.
- **Guides and records**: [`docs/AGENTS.md`](docs/AGENTS.md). Before writing a record.
"""

CHANGELOG = "# {name} changelog\n\n## [Unreleased]\n\n## [1.0.0] - 2026-12-01\n\nThe first.\n"


def project(pid, slices, records=None):
    return {"schemaVersion": 1, "project": {"id": pid, "title": f"Project {pid}", "records": records or [f"docs/{pid}.md"]},
            "slices": slices}


def one(sid, **more):
    return {"id": sid, "name": f"Slice {sid}", "state": "firm", "go": GO, **more}


class Repo:
    """A throwaway repository: two mods with folders of their own, or one tool."""

    def __init__(self, base, name, products=None):
        self.root = base / name
        (self.root / "config" / "designs").mkdir(parents=True)
        products = products or [
            {"id": "test-alpha", "kind": "mod", "names": ["Alpha Mod"], "changelog": "mods/Alpha/CHANGELOG.md", "folder": "Alpha",
             "paths": ["src/Alpha/**"]},
            {"id": "test-beta", "kind": "mod", "names": ["Beta Mod"], "changelog": "mods/Beta/CHANGELOG.md", "folder": "Beta"}]
        self.write("config/products.json", json.dumps({"schemaVersion": 1, "products": products}))
        for p in products:
            self.write(p["changelog"], CHANGELOG.format(name=p["names"][0]))
        self.write("AGENTS.md", AGENTS)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def lists(self, *projects):
        for p in projects:
            self.write(f"config/designs/{p['project']['id']}.json", json.dumps(p))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.board = self.base / "claims.json"
        self.environ = {"PHOBOS_COMPANION_GAMES": str(self.base / "no-games.json"), "PHOBOS_CLAIMS": str(self.board),
                        "PHOBOS_DECISIONS": str(self.base / "answers"), "PHOBOS_PICKS": str(self.base / "picked"),
                        "PHOBOS_SETTINGS": str(self.base / "no-settings.json")}

    def games(self, *repos):
        path = self.base / "games.json"
        path.write_text(json.dumps({"games": [{"id": "g", "name": "G", "repositories": [str(r.root) for r in repos]}]}),
                        encoding="utf-8")
        self.environ["PHOBOS_COMPANION_GAMES"] = str(path)

    def claim(self, *pairs):
        self.board.write_text(json.dumps({"format": 1, "claims": [
            {"what": what, "by": by, "taken": "2026-12-19T00:00:00+00:00"} for what, by in pairs]}), encoding="utf-8")

    def run_dp(self, *argv):
        out = io.StringIO()
        code = dp.main(list(argv), out=out, environ=self.environ)
        text = out.getvalue()
        return code, (json.loads(text)["data"] if "--json" in argv else text)

    def plan(self, *repos, as_json=True):
        argv = ["plan", *[a for r in repos for a in ("--root", str(r.root))], *(["--json"] if as_json else [])]
        return self.run_dp(*argv)


class Touches(Base):
    def parse(self, touches, piece=False):
        slice_ = one("ab-s1", touches=touches) if not piece else one("ab-s1", pieces=[
            {"id": "ab-s1.1", "name": "P", "touches": touches}])
        return dp.parse(json.dumps(project("ab", [slice_])), "config/designs/ab.json")["slices"][0]

    def test_paths_records_and_other_repositories_are_read(self):
        got = self.parse(["src\\Alpha\\Hold\\", "./mods/Beta/Defs/x.xml", "record: docs/shared.md",
                          {"repository": "other-repo", "path": "src/lib/"}, {"repository": "other-repo", "path": "record: docs/m.md"},
                          "src/Alpha/Hold/"])
        self.assertEqual([
            {"repository": None, "path": "src/Alpha/Hold/", "record": False},
            {"repository": None, "path": "mods/Beta/Defs/x.xml", "record": False},
            {"repository": None, "path": "docs/shared.md", "record": True},
            {"repository": "other-repo", "path": "src/lib/", "record": False},
            {"repository": "other-repo", "path": "docs/m.md", "record": True}], got["touches"])

    def test_a_piece_s_touches_count_for_its_slice(self):
        got = self.parse(["src/Alpha/"], piece=True)
        self.assertEqual([], got["touches"])
        self.assertEqual(["src/Alpha/"], [t["path"] for t in dp.slice_touches(got)])

    def test_paths_outside_the_repository_patterns_and_strange_entries_are_refused(self):
        for bad in [["../elsewhere"], ["/abs/path"], ["C:/x"], ["src/*.cs"], [""], ["record: "], [{"repository": "x"}],
                    [{"repository": "x", "path": "a", "mod": "b"}], [{"repository": "no such/name", "path": "a"}], "src/", [3]]:
            with self.subTest(bad=bad), self.assertRaises(dp.DesignError):
                self.parse(bad)

    def test_overlap_is_one_path_inside_the_other_in_one_repository(self):
        a = {"repository": None, "path": "src/Alpha/", "record": False}
        self.assertTrue(dp.touches_overlap(a, {"repository": None, "path": "src/alpha/Hold/x.cs", "record": False}, "r", "r"))
        self.assertFalse(dp.touches_overlap(a, {"repository": None, "path": "src/AlphaBeta/x.cs", "record": False}, "r", "r"))
        self.assertFalse(dp.touches_overlap(a, {"repository": None, "path": "src/Alpha/x.cs", "record": False}, "r", "s"))
        self.assertTrue(dp.touches_overlap(a, {"repository": "r", "path": "src/Alpha/x.cs", "record": False}, "r", "s"))
        record = {"repository": None, "path": "docs/m.md", "record": True}
        self.assertTrue(dp.touches_overlap(record, dict(record), "r", "r"))
        self.assertFalse(dp.touches_overlap(record, {"repository": None, "path": "docs/", "record": False}, "r", "r"))

    def test_paths_map_to_products_by_their_folders(self):
        alpha = Product("alpha", "mod", ("Alpha Mod",), "mods/Alpha/CHANGELOG.md", "Alpha", paths=("src/Alpha/**",))
        beta = Product("beta", "mod", ("Beta Mod",), "mods/Beta/CHANGELOG.md", "Beta")
        both = [alpha, beta]
        self.assertEqual(["alpha"], [p.id for p in dp.touched_products(both, "src/Alpha/Hold/")])
        self.assertEqual(["beta"], [p.id for p in dp.touched_products(both, "mods/Beta/Defs/x.xml")])
        self.assertEqual(["alpha", "beta"], [p.id for p in dp.touched_products(both, "mods/")])
        self.assertEqual([], [p.id for p in dp.touched_products(both, "scripts/x.py")])
        tool = Product("kit", "tool", ("Kit",), "CHANGELOG.md")
        self.assertEqual(["kit"], [p.id for p in dp.touched_products([tool], "python/x.py")])


class HandoffWithTouches(Base):
    def test_rules_files_claims_and_mods_follow_its_touches(self):
        repo = Repo(self.base, "repo")
        other = Repo(self.base, "other-repo", [{"id": "test-tool", "kind": "tool", "names": ["Other Tool"], "changelog": "CHANGELOG.md"}])
        self.games(repo, other)
        repo.lists(project("ab", [one("ab-s1", touches=["src/Alpha/Hold/", "record: docs/shared.md",
                                                         {"repository": "other-repo", "path": "src/lib/"}])],
                           records=["docs/ab.md"]))
        code, data = self.run_dp("handoff", "ab-s1", "--root", str(repo.root), "--json")
        self.assertEqual(0, code)
        self.assertEqual(["src/AGENTS.md", "docs/AGENTS.md"], [r["path"] for r in data["readFirst"]["rulesFiles"]])
        self.assertIsNone(data["readFirst"]["limit"])
        self.assertEqual(["config/designs/ab.json", "src/Alpha/Hold/", "docs/shared.md"], data["claims"]["files"])
        self.assertEqual(["other-repo src/lib/"], data["claims"]["otherFiles"])
        self.assertEqual([("Alpha Mod", None, "1.0.0"), ("Other Tool", "other-repo", "1.0.0")],
                         [(m["mod"], m["repository"], m["latest"]) for m in data["claims"]["mods"]])
        code, text = self.run_dp("handoff", "ab-s1", "--root", str(repo.root))
        self.assertIn("Touches: `src/Alpha/Hold/`, `record: docs/shared.md`, `other-repo src/lib/`", text)
        self.assertIn("docs/shared.md, the record of a shared system it touches", text)
        self.assertIn("other-repo's AGENTS.md, as it touches src/lib/ there", text)
        self.assertIn('claims take "other-repo src/lib/"', text)
        self.assertNotIn("names no `touches`", text)

    def test_without_touches_it_says_so_and_lists_every_rules_file(self):
        repo = Repo(self.base, "repo")
        repo.lists(project("ab", [one("ab-s1")]))
        _, data = self.run_dp("handoff", "ab-s1", "--root", str(repo.root), "--json")
        self.assertEqual(3, len(data["readFirst"]["rulesFiles"]))
        self.assertIsNone(data["readFirst"]["touches"])
        self.assertIn("names no `touches`", data["readFirst"]["limit"])


class Plan(Base):
    def test_ready_waves_and_the_four_clashes(self):
        repo = Repo(self.base, "repo")
        repo.lists(project("ab", [
            one("ab-s1", touches=["src/Alpha/Hold/"]),
            one("ab-s2", touches=["src/Alpha/Hold/Bay.cs"]),            # same files as ab-s1: a later wave
            one("ab-s3", touches=["src/Alpha/Other/"]),                 # same mod only: the same wave, a soft clash
            one("ab-s4", after=["ab-s1"], touches=["mods/Beta/"]),      # after ab-s1: wave 2
            one("ab-s5", touches=["record: docs/shared.md"]),
            one("ab-s6", touches=["record: docs/shared.md"]),            # the same record: a later wave
            one("ab-s7"),                                               # no touches: never safe, said so
            {"id": "ab-s8", "name": "No go", "state": "firm"},
            one("ab-s9", waits=["the hull drawing"]),
            one("ab-s10", after=["ab-s9"]),
            {"id": "ab-s11", "name": "Built", "state": "firm", "go": GO, "built": [{"mod": "Alpha Mod", "version": "1.0.0"}]},
        ]))
        repo.write("mods/Alpha/CHANGELOG.md", CHANGELOG.format(name="Alpha Mod").replace("The first.", "The first (slice ab-s11)."))
        self.games(repo)  # the board knows products by name through the games list, as on the owner's PC
        self.claim(("repo mods/Beta/Defs/x.xml", "another session"), ("Alpha Mod 1.1.0", "a third"))
        code, data = self.plan(repo)
        self.assertEqual(0, code)
        self.assertEqual(["ab-s1", "ab-s2", "ab-s3", "ab-s5", "ab-s6", "ab-s7"], [e["id"] for e in data["ready"]])
        self.assertEqual([["ab-s1", "ab-s3", "ab-s5", "ab-s7"], ["ab-s2", "ab-s4", "ab-s6"]],
                         [[e["id"] for e in w] for w in data["waves"]])
        kinds = {(c["slice"]["id"], c["kind"], (c["with"] or {}).get("id")) for c in data["clashes"]}
        self.assertLessEqual({("ab-s2", "files", "ab-s1"), ("ab-s3", "mod", "ab-s1"), ("ab-s3", "mod", "ab-s2"),
                              ("ab-s4", "after", "ab-s1"), ("ab-s6", "files", "ab-s5"), ("ab-s4", "held", None),
                              ("ab-s1", "held", None)}, kinds)
        held = [c["words"] for c in data["clashes"] if c["kind"] == "held" and c["slice"]["id"] == "ab-s4"]
        self.assertEqual(["Held by another session, " + held[0].split(", ", 1)[1]], held)
        self.assertIn("repo mods/Beta/Defs/x.xml", held[0])
        self.assertEqual({"ab-s9": ["the hull drawing"], "ab-s10": ["slice ab-s9, which cannot be built yet"]},
                         {h["id"]: h["waitsOn"] for h in data["heldBack"]})
        self.assertEqual(["ab-s8"], [w["id"] for w in data["waitingForGo"]])
        no_touch = next(e for e in data["ready"] if e["id"] == "ab-s7")
        self.assertFalse(no_touch["knowsTouches"])
        _, text = self.plan(repo, as_json=False)
        self.assertIn("## Wave 1: can be built side by side now", text)
        self.assertIn("Both change `src/Alpha/Hold/Bay.cs` (with ab-s1)", text)
        # 1.295.0: the soft same-mod clash is said once per mod, never on each slice's row, where it buried the hard ones.
        self.assertNotIn("Both raise", text)
        self.assertIn("## Soft: slices that raise the same mod, said once per mod", text)
        self.assertIn("- Alpha Mod, raised by 3 slices: wave 1: ab-s1, ab-s3; wave 2: ab-s2", text)
        self.assertEqual([{"mod": "Alpha Mod", "repository": None, "slices": [
            {"repository": "repo", "id": "ab-s1", "wave": 1}, {"repository": "repo", "id": "ab-s3", "wave": 1},
            {"repository": "repo", "id": "ab-s2", "wave": 2}]}], [g for g in data["sameMod"] if g["mod"] == "Alpha Mod"])
        self.assertFalse(any(c["kind"] == "mod" for w in data["waves"] for e in w for c in e["clashes"]))
        self.assertIn("Build ab-s1 first", text)
        self.assertIn("touches not named: file and mod clashes unknown", text)
        self.assertIn("Held by a third", text)

    def test_an_open_card_holds_a_slice_back_and_an_answered_one_does_not(self):
        repo = Repo(self.base, "repo")
        repo.lists(project("ab", [one("ab-s1"), one("ab-s2")]))
        repo.write("config/decisions.json", json.dumps({"schemaVersion": 1, "decisions": [
            card("ab-open", ["ab-s1"]), card("ab-done", ["ab-s2"])]}))
        (self.base / "answers").mkdir()
        (self.base / "answers" / "repo.jsonl").write_text(json.dumps({"format": 1, "id": "ab-done", "option": "a"}) + "\n",
                                                          encoding="utf-8")
        _, data = self.plan(repo)
        self.assertEqual(["ab-s2"], [e["id"] for e in data["ready"]])
        self.assertEqual(["card ab-open"], data["heldBack"][0]["waitsOn"])

    def test_across_repositories_a_touch_in_the_other_clashes_there(self):
        first, second = Repo(self.base, "first"), Repo(self.base, "second")
        first.lists(project("ab", [one("ab-s1", touches=[{"repository": "second", "path": "src/Alpha/"}])]))
        second.lists(project("cd", [one("cd-s1", touches=["src/Alpha/Hold/"])]))
        self.games(first, second)
        code, data = self.run_dp("plan", "--json")
        self.assertEqual(0, code)
        self.assertEqual([["ab-s1"], ["cd-s1"]], [[e["id"] for e in w] for w in data["waves"]])
        clash = next(c for c in data["clashes"] if c["kind"] == "files")
        self.assertEqual(({"repository": "second", "id": "cd-s1"}, {"repository": "first", "id": "ab-s1"}),
                         (clash["slice"], clash["with"]))
        self.assertIn(("Alpha Mod", "second"), [(m["mod"], m["repository"]) for m in data["waves"][0][0]["raises"]])
        _, text = self.run_dp("plan")
        self.assertIn("Planned across 2 repositories on the games list with design lists.", text)
        self.assertIn("second cd-s1", text)

    def test_no_games_list_plans_the_current_folder_and_says_so(self):
        roots, how = dp.plan_roots(self.environ)
        self.assertEqual([], roots)
        self.assertIn("could not be read", how)

    def test_an_after_ring_is_held_back_not_looped(self):
        repo = Repo(self.base, "repo")
        repo.lists(project("ab", [one("ab-s1", after=["ab-s2"]), one("ab-s2", after=["ab-s1"])]))
        _, data = self.plan(repo)
        self.assertEqual([], data["waves"])
        self.assertEqual(["ab-s1", "ab-s2"], sorted(h["id"] for h in data["heldBack"]))

    def test_the_same_input_gives_the_same_plan(self):
        repo = Repo(self.base, "repo")
        repo.lists(project("ab", [one("ab-s1", touches=["src/Alpha/"]), one("ab-s2", touches=["src/Alpha/x.cs"])]))
        self.assertEqual(self.plan(repo), self.plan(repo))


class WhatIsLeft(Base):
    """Ready is judged on the pieces not yet built (1.389.0, phobos-companion's CC100, CC101 and CC111)."""

    def pieces(self, *found, **more):
        return one("ab-s1", pieces=[{"id": f"ab-s1.{n}", "name": f"P{n}", **p} for n, p in enumerate(found, 1)], **more)

    def lists(self, *slices):
        self.made = getattr(self, "made", 0) + 1
        repo = Repo(self.base, f"repo{self.made}")
        repo.lists(project("ab", list(slices)))
        return repo

    BUILT = [{"mod": "Alpha Mod", "version": "1.0.0"}]

    def test_every_piece_left_waiting_holds_the_slice_back_with_its_reasons(self):
        repo = self.lists(self.pieces({"built": self.BUILT}, {"waits": ["the owner's picks"]}, {"go": "waits"}))
        _, data = self.plan(repo)
        self.assertEqual([], data["ready"])
        self.assertEqual(["piece ab-s1.2: the owner's picks", "piece ab-s1.3: a go"], data["heldBack"][0]["waitsOn"])
        _, listed = self.run_dp("list", "--root", str(repo.root), "--json")
        waits = listed["repositories"][0]["projects"][0]["slices"][0]["waitsFor"]
        self.assertEqual([("piece", "ab-s1.2", False), ("piece", "ab-s1.3", True)], [(w["kind"], w["id"], w["owner"]) for w in waits])
        self.assertEqual("warn", self.run_dp("handoff", "ab-s1", "--root", str(repo.root), "--json")[1]["mode"])

    def test_one_piece_free_keeps_it_ready_and_names_those_that_wait(self):
        repo = self.lists(self.pieces({}, {"waits": ["the owner's picks"]}))
        _, data = self.plan(repo)
        self.assertEqual([{"id": "ab-s1.2", "waitsOn": ["the owner's picks"]}], data["ready"][0]["waitingPieces"])
        self.assertIn("not yet ab-s1.2, which waits on the owner's picks", self.plan(repo, as_json=False)[1])
        _, text = self.run_dp("handoff", "ab-s1", "--root", str(repo.root))
        self.assertIn("P2 (not yet: it waits on the owner's picks)", text)
        self.assertEqual("warn", self.run_dp("handoff", "ab-s1.2", "--root", str(repo.root), "--json")[1]["mode"])

    def test_a_built_piece_s_wait_and_files_count_no_more(self):
        repo = self.lists(self.pieces({"built": self.BUILT, "waits": ["long gone"], "touches": ["src/Alpha/"]}, {"touches": ["src/B/"]}),
                          one("ab-s2", touches=["src/Alpha/x.cs"]))
        _, data = self.plan(repo)
        self.assertEqual([["ab-s1", "ab-s2"]], [[e["id"] for e in w] for w in data["waves"]])
        self.assertEqual(["src/B/"], data["ready"][0]["touches"])

    def test_a_piece_after_another_waits_only_while_that_one_does(self):
        order = [{}, {"after": ["ab-s1.1"]}]
        self.assertEqual(["ab-s1"], [e["id"] for e in self.plan(self.lists(self.pieces(*order)))[1]["ready"]])
        repo = self.lists(self.pieces({"waits": ["a letter"]}, order[1]))
        self.assertEqual(["piece ab-s1.1: a letter", "piece ab-s1.2: piece ab-s1.1"], self.plan(repo)[1]["heldBack"][0]["waitsOn"])
        ring = self.lists(self.pieces({"after": ["ab-s1.2"]}, {"after": ["ab-s1.1"]}))
        self.assertEqual(["ab-s1"], [e["id"] for e in self.plan(ring)[1]["ready"]])

    def test_a_piece_after_an_unbuilt_slice_waits_for_it(self):
        repo = self.lists(self.pieces({"after": ["ab-s2"]}), one("ab-s2"))
        self.assertEqual(["piece ab-s1.1: slice ab-s2"], self.plan(repo)[1]["heldBack"][0]["waitsOn"])

    def test_a_slice_after_one_piece_follows_that_piece(self):
        later = one("ab-s2", after=["ab-s1.1"])
        _, data = self.plan(self.lists(self.pieces({"built": self.BUILT}, {"waits": ["a letter"]}), later))
        self.assertEqual(["ab-s2"], [e["id"] for e in data["ready"]])
        _, data = self.plan(self.lists(self.pieces({}, {}), later))
        self.assertEqual([["ab-s1"], ["ab-s2"]], [[e["id"] for e in w] for w in data["waves"]])

    def test_an_after_no_list_holds_is_refused_on_a_piece_too(self):
        with self.assertRaises(dp.DesignError):
            dp.load(self.lists(self.pieces({"after": ["ab-s9"]})).root, self.environ)


if __name__ == "__main__":
    unittest.main()
