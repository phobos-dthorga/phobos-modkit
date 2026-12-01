"""Code guards: a repository's "one place" rules, and new copies of them. Stand-in repositories of made-up C#, written by hand in
temporary folders (no game's or mod's own code)."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit.code import cli, guards

GUARDS = {
    "description": "Rules kept in one place.",
    "guards": [
        {"id": "one-tick-cache", "rule": "A cache cleared every tick goes through TickCache.", "use": "Shared.TickCache",
         "pattern": r"static\s+Dictionary<[^>]*>\s+\w*[Cc]ache\b", "files": ["src/**/*.cs"],
         "except": [{"path": "src/Shared/TickCache.cs", "why": "the shared place itself"},
                    {"path": "src/Old/Gone.cs", "why": "was moved"}]},
        {"id": "refusal-shape", "rule": "A refusal returns its key through Refusals.", "use": "Shared.Refusals.Key",
         "pattern": r"\)\s*return\s+\"Refused_", "files": ["src/**/*.cs"], "strings": True},
    ],
}

SHARED = """namespace Shared {
public static class TickCache {
    static Dictionary<int, float> cache = new();
}
}
"""

COPY = """namespace Mod {
class Heater {
    // static Dictionary<int, float> cache in a comment never counts
    string note = "static Dictionary<int, float> cache in a string never counts";
    static Dictionary<int, float> heatCache = new();
    string Why(int x) {
        if (x > 1) return "Refused_TooHot";
        return null;
    }
}
}
"""


def stand_in(tmp, config=None):
    root = Path(tmp)
    for relative, text in (("src/Shared/TickCache.cs", SHARED), ("src/Mod/Heater.cs", COPY), ("src/Mod/obj/Gen.cs", COPY)):
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        (root / relative).write_text(text, encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "code-guards.json").write_text(json.dumps(config or GUARDS), encoding="utf-8")
    return root


class Matching(unittest.TestCase):
    def test_a_new_copy_is_found_and_the_shared_place_is_excused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp)
            _, found = guards.load(root)
            result = guards.check(root, found)
        self.assertEqual([(h.guard, h.path, h.line) for h in result.hits],
                         [("one-tick-cache", "src/Mod/Heater.cs", 5), ("refusal-shape", "src/Mod/Heater.cs", 7)])
        self.assertEqual([(h.path, why) for h, why in result.excused], [("src/Shared/TickCache.cs", "the shared place itself")])
        self.assertEqual(result.stale, [{"guard": "one-tick-cache", "path": "src/Old/Gone.cs", "why": "was moved"}])

    def test_comments_and_strings_never_count_unless_a_guard_asks_for_strings(self):
        config = json.loads(json.dumps(GUARDS))
        config["guards"][1]["strings"] = False
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp, config)
            result = guards.check(root, guards.load(root)[1])
        # Line 3 (a comment) and line 4 (a string) are never found; without strings the refusal's key is blanked away.
        self.assertEqual([(h.guard, h.line) for h in result.hits], [("one-tick-cache", 5)])

    def test_build_folders_are_never_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp)
            result = guards.check(root, guards.load(root)[1])
        self.assertNotIn("src/Mod/obj/Gen.cs", [h.path for h in result.hits])


class Configuration(unittest.TestCase):
    def test_an_exception_without_why_is_refused(self):
        config = json.loads(json.dumps(GUARDS))
        config["guards"][0]["except"][0]["why"] = " "
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp, config)
            with self.assertRaisesRegex(guards.GuardsError, "why"):
                guards.load(root)

    def test_a_guard_lacking_its_rule_or_use_is_refused(self):
        config = json.loads(json.dumps(GUARDS))
        del config["guards"][1]["use"]
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp, config)
            with self.assertRaisesRegex(guards.GuardsError, "refusal-shape lacks use"):
                guards.load(root)


class Command(unittest.TestCase):
    def run_cli(self, *argv):
        out = io.StringIO()
        return cli.main(list(argv), out=out), out.getvalue()

    def test_it_fails_on_a_new_copy_and_names_the_rule_and_the_shared_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp)
            code, text = self.run_cli("guards", "--root", str(root))
        self.assertEqual(code, 1)
        self.assertIn("src/Mod/Heater.cs:5", text)
        self.assertIn("A cache cleared every tick goes through TickCache.", text)
        self.assertIn("Shared.TickCache", text)

    def test_it_passes_when_every_copy_is_excused_and_its_json_lists_them(self):
        config = json.loads(json.dumps(GUARDS))
        config["guards"][0]["except"].append({"path": "src/Mod", "why": "the heater keeps its own, for now"})
        config["guards"].pop(1)
        with tempfile.TemporaryDirectory() as tmp:
            root = stand_in(tmp, config)
            code, text = self.run_cli("guards", "--root", str(root), "--json")
        data = json.loads(text)["data"]
        self.assertEqual(code, 0)
        self.assertEqual(data["new"], [])
        self.assertEqual(data["waiting"], 0)
        self.assertEqual(sorted(e["path"] for e in data["excused"]), ["src/Mod/Heater.cs", "src/Shared/TickCache.cs"])

    def test_a_repository_without_the_file_is_told_how_to_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, text = self.run_cli("guards", "--root", tmp)
        self.assertEqual(code, 2)
        self.assertIn("opts in by writing it", text)


if __name__ == "__main__":
    unittest.main()
