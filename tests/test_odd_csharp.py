"""Odd but valid C# (fixtures/dotnet/OddFixture) read to the end by every reader of C#, each under a time limit (1.309.0).

On 22 Dec 2026 one plain class built on its generic namesake sent the connections reader round for ever. It held the lock other readings waited for, and
every page of D'thorga Companion stood still (the owner: "Can we defend against this sort of thing in the future?"). Each reader runs
here as a process of its own, as a program runs it, so one that never ends is stopped and named instead of hanging the gate."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import support
from phobos_modkit import native

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "dotnet" / "OddFixture"
PYTHON_ROOT = Path(__file__).resolve().parents[1] / "python"
HAVE_DOTNET = shutil.which("dotnet") is not None
REQUIRE = bool(os.environ.get("PHOBOS_REQUIRE_NATIVE"))
# Each takes about a second here, the first a few more while it builds the kit's C# tools; the gate shares a busy computer.
LIMIT_S = 300
BUILD_ATTEMPTS = 4
GUARDS = {"schemaVersion": 1, "guards": [{"id": "odd", "rule": "One odd thing.", "use": "Odd", "pattern": "NothingHasThisName",
                                          "files": ["src/**/*.cs"]}]}


def build():
    """The fixture's assembly, in a folder of this run's Python's own: the gate builds under two Pythons at once."""
    out = native.build_dir() / "dotnet" / "fixtures" / f"OddFixture-{os.getpid()}"
    for attempt in range(BUILD_ATTEMPTS):
        result = subprocess.run(["dotnet", "build", str(FIXTURE / "OddFixture.csproj"), "-c", "Release", "-o", str(out), "--nologo",
                                 "-v", "q"], capture_output=True, text=True, check=False)
        if result.returncode == 0 or "used by another process" not in result.stdout:
            break
        time.sleep(2 * (attempt + 1))
    if result.returncode != 0:
        raise AssertionError("the odd fixture did not build, so it is not valid C#:\n" + result.stdout[-3000:])
    return out


class OddCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        shutil.copytree(FIXTURE, self.root / "src" / "OddFixture", ignore=shutil.ignore_patterns("bin", "obj"))
        (self.root / "config").mkdir()
        (self.root / "config" / "code-guards.json").write_text(json.dumps(GUARDS), encoding="utf-8")
        git = ["git", "-c", "user.email=fixture@example.invalid", "-c", "user.name=Fixture", "-c", "core.fsmonitor=false"]
        for words in (["init", "-q"], ["config", "core.fsmonitor", "false"], ["add", "."], ["commit", "-q", "-m", "Odd"]):
            subprocess.run([*git, *words], cwd=self.root, check=True, capture_output=True)

    def read(self, *arguments):
        """What one report answers, or a failure naming it when it is not done in time."""
        environ = {**os.environ, **support.isolated_environ(self.tmp.name), "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONIOENCODING": "utf-8"}
        try:
            done = subprocess.run([sys.executable, "-m", "phobos_modkit", *arguments, "--json"], cwd=PYTHON_ROOT, env=environ,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=LIMIT_S,
                                  check=False)
        except subprocess.TimeoutExpired:
            self.fail(f"{' '.join(arguments[:2])} was still reading odd C# after {LIMIT_S} seconds: it goes round for ever")
        try:
            return json.loads(done.stdout)
        except ValueError:
            self.fail(f"{' '.join(arguments[:2])} gave no answer ({done.returncode}): {done.stderr[-2000:]}")


class ByTextTests(OddCase):
    def test_every_reader_of_the_text_ends(self):
        root, corpus = str(self.root), f"Odd={self.root / 'src'}"
        found = json.dumps(self.read("code", "find", "--corpus", corpus, "*", "--top", "500"))
        for name in ("Works", "Leaf", "Derived", "Texts", "Shapes", "Steps"):       # what stands after the disabled #if text is lost to a reader by text
            self.assertIn(name, found)
        self.read("code", "outline", "--corpus", corpus, "Net")
        self.read("code", "refs", "--corpus", corpus, "Net")
        self.read("code", "guards", "--root", root)
        self.read("code", "repeats", "--root", root)
        for report in ("now", "census"):
            self.read("makeup", report, "--root", root)
        self.read("connections", "summary", "--root", root)
        self.read("connections", "around", "--root", root, "--node", "cs:Sample.Odd.Net")


@unittest.skipUnless(HAVE_DOTNET or REQUIRE, "the .NET SDK is not installed")
class ExactTests(OddCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.built = build()
        cls.addClassCleanup(shutil.rmtree, cls.built, ignore_errors=True)

    def test_every_reader_of_the_built_code_ends(self):
        assemblies = self.root / "mods" / "Odd" / "Assemblies"
        assemblies.mkdir(parents=True)
        shutil.copy(self.built / "OddFixture.dll", assemblies)
        root = str(self.root)
        summary = self.read("connections", "summary", "--root", root)["data"]
        self.assertIn("exact", summary["readers"][0]["how"])
        tick = self.read("connections", "around", "--root", root, "--node", "cs:Sample.Odd.Works.Tick")["data"]
        overrides = [n["id"] for g in tick["groups"] if g["relation"] == "overrides" for n in g["nodes"]]
        self.assertEqual(overrides, ["cs:Sample.Odd.Net.Tick"])
        self.read("connections", "around", "--root", root, "--node", "cs:Sample.Odd.Band.ToString")
        self.read("connections", "flow", "--root", root, "--node", "cs:Sample.Odd.Halves.Up", "--depth", "3")
        self.read("connections", "history", "--root", root, "--node", "cs:Sample.Odd.Net")
        names = self.read("connections", "names", "--root", root, "--file", "src/OddFixture/Odd.cs")["data"]
        self.assertEqual(names["errors"], 0)


if __name__ == "__main__":
    unittest.main()
