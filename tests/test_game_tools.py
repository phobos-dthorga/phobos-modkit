"""game-tools: the kit cut in two and put together again, and the way a package is signed, listed and fetched (1.169.0). The compiled
tools are stand-ins, the signer is too, and nothing reaches the network."""
import ast
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

import support
from phobos_modkit import __version__, game_packages, game_tools, game_tools_cli, licence_texts
from phobos_modkit.github import RAW, GitHubError
from phobos_modkit.paths import companion_data
from phobos_modkit.plugins import form, public_list
from phobos_modkit.plugins.form import Refused

OWN = support.ROOT / "python" / "phobos_modkit"
REPO = "phobos-dthorga/phobos-companion"
EXE = ".exe" if sys.platform == "win32" else ""
NAMED = "DthorgaRimWorldTools-1.2.0.zip"


def stand_in_tools(folder):
    for name in (f"xml-index{EXE}", "heap/PhobosModKit.Heap" + EXE, "heap/runtimes/win/one.dll", "assemblies/reader.dll", "names/reader.dll",
                 "bundle.json"):
        place = Path(folder) / name
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_bytes(name.encode())
    for tool in ("xml-index", "heap", "assemblies", "names"):
        carried = [licence_texts.Component(f"what {tool} uses", "1.0", "MIT", texts=[f"{tool}'s own words"])]
        licence_texts.write_json(Path(folder) / licence_texts.KEPT / f"{tool}.json", licence_texts.as_data(carried))
    return Path(folder)


class CutInTwo(unittest.TestCase):
    """The kit cut once as an installer would, and asked as its own processes."""

    @classmethod
    def setUpClass(cls):
        held = tempfile.TemporaryDirectory()
        cls.addClassCleanup(held.cleanup)
        cls.here = Path(held.name)
        cls.out = cls.here / "out"
        cls.said, cls.gone = game_tools.installer(cls.out, stand_in_tools(cls.here / "bundle"))
        cls.file = cls.out / "packages" / cls.said["packages"][0]["file"]
        cls.made = game_tools.read(cls.file)
        cls.pack = game_tools.unpack(cls.made, cls.here / "pack")
        cls.kit = cls.out / "kit"

    def asked(self, *argv, folders=(), python=None):
        environ = {**os.environ, **support.isolated_environ(self.here / "own"), "PYTHONPATH": str(python or self.kit)}
        environ.pop(game_packages.ENV, None)
        if folders is not None:
            environ[game_packages.ENV] = os.pathsep.join(map(str, folders))
        ran = subprocess.run([sys.executable, "-m", "phobos_modkit", *argv, "--json"], cwd=python or self.kit, env=environ,
                             capture_output=True, encoding="utf-8")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads(ran.stdout)["data"]

    def rimworlds(self, data):
        return [one["name"] for one in data["commands"] if one["game"] == "rimworld"]

    def test_the_installer_leaves_a_games_tools_out_and_says_what_its_package_must_be(self):
        [one] = self.said["packages"]
        content = self.file.read_bytes()
        self.assertEqual((one["game"], one["name"], one["version"], self.said["kit"]), ("rimworld", "RimWorld", __version__, __version__))
        self.assertEqual((one["bytes"], one["sha256"]), (len(content), form.digest(content)))
        self.assertEqual(json.loads((self.out / "packages" / "game-tools.json").read_text(encoding="utf-8")), self.said)
        self.assertEqual(sorted(place.name for place in (self.out / "tools").iterdir()), ["assemblies", "licences", "names"])
        self.assertEqual(sorted(place.name for place in (self.out / "tools" / "licences").iterdir()), ["assemblies.json", "names.json"])
        kept = {path.name for path in (self.kit / "phobos_modkit" / "games" / "rimworld").iterdir() if path.is_file()}
        self.assertEqual(kept, set(game_packages.apart()["rimworld"]["stays"]))
        self.assertIn("games/rimworld/save.py", self.gone)

    def test_the_package_holds_the_rest_with_its_tools_and_whose_work_is_in_it(self):
        self.assertTrue({"games/rimworld/commands.py", "games/rimworld/save-schema.toml", f"tools/xml-index{EXE}",
                         "tools/heap/runtimes/win/one.dll", "LICENSE", "THIRD_PARTY_NOTICES.md"} <= set(self.made.files))
        self.assertFalse(any(path.startswith(("tools/names", "tools/assemblies")) for path in self.made.files))
        self.assertEqual(self.made.pack["kits"], [__version__])
        notices = self.made.files["THIRD_PARTY_NOTICES.md"].decode("utf-8")
        self.assertIn("heap's own words", notices)
        self.assertIn("xml-index's own words", notices)
        self.assertNotIn("assemblies's own words", notices)

    def test_no_package_is_made_without_the_licence_texts_of_its_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundle = stand_in_tools(tmp)
            (bundle / "licences" / "heap.json").unlink()
            with self.assertRaisesRegex(Refused, "no licence texts for heap"):
                game_tools.make(OWN, bundle, "rimworld", [])

    def test_nothing_the_plain_kit_keeps_names_a_module_that_left(self):
        left = {path[:-3].replace("/", ".") for path in self.gone if path.endswith(".py")}
        package = self.kit / "phobos_modkit"
        for path in package.rglob("*.py"):
            at = list(path.relative_to(package).with_suffix("").parts)
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.level:
                    base = ".".join(at[:len(at) - node.level] + ([node.module] if node.module else []))
                    named = {base} | {f"{base}.{one.name}".lstrip(".") for one in node.names}
                    self.assertFalse(named & left, path)

    def test_the_plain_kit_has_no_command_of_the_games_and_has_them_all_with_the_package(self):
        plain = self.asked("manifest")
        self.assertEqual(self.rimworlds(plain), [])
        self.assertGreater(len(plain["commands"]), 35)
        whole = self.asked("manifest", python=OWN.parent)
        self.assertGreater(len(self.rimworlds(whole)), 10)
        both = self.asked("manifest", folders=[self.pack])
        self.assertEqual(both["commands"], whole["commands"], "in the same order too, so a list of them reads as it did")

    def test_a_tool_only_the_games_commands_use_is_not_asked_for_while_they_are_out(self):
        keys = {one["key"]: one for one in self.asked("programs", "status")["programs"]}
        self.assertFalse({"xml-index", "heap-reader"} & set(keys))
        keys = {one["key"]: one for one in self.asked("programs", "status", folders=[self.pack])["programs"]}
        self.assertEqual((keys["xml-index"]["here"], keys["xml-index"]["how"]), (True, "came with the installer"))
        self.assertTrue(keys["heap-reader"]["here"])

    def test_started_by_itself_the_kit_finds_what_the_companion_put_in(self):
        said = companion_data(support.isolated_environ(self.here / "own")) / game_packages.FOLDER / game_packages.IN_USE
        said.parent.mkdir(parents=True, exist_ok=True)
        said.write_text(json.dumps({"version": 1, "folders": [str(self.pack)]}), encoding="utf-8")
        self.addCleanup(said.unlink)
        self.assertGreater(len(self.rimworlds(self.asked("manifest", folders=None))), 10)
        self.assertEqual(self.rimworlds(self.asked("manifest", folders=[])), [], "told of none, it looks no further")

    def test_a_whole_kit_never_looks_at_a_package(self):
        self.assertEqual(game_packages.missing(), [])
        self.assertEqual(game_packages.folders({game_packages.ENV: str(self.pack)}), [])

    def test_a_package_is_checked_with_a_kit_before_it_may_join_it(self):
        self.assertEqual(game_tools.check(self.made, OWN), (__version__, [], 0))
        files = {**self.made.files, "games/rimworld/save.py": b"from ... import no_such_module\n"}
        _, wrong, _ = game_tools.check(game_tools.Made(self.made.pack, files), OWN)
        self.assertIn("a module can't be loaded: ", wrong[0])


class Offered(unittest.TestCase):
    def command(self, **changed):
        report = {"effect": "reads", "surface": "save", "scope": None, "waits": None,
                  "options": [{"name": "--top", "required": False}], **changed}
        return {"rimworld-save": {"game": "rimworld", "reports": {"summary": report}}}

    def test_what_a_command_no_longer_offers_is_said(self):
        before = self.command()
        self.assertEqual(game_tools.missed(before, before, "rimworld"), [])
        self.assertEqual(game_tools.missed(before, {}, "rimworld"), ["rimworld-save summary is gone"])
        self.assertEqual(game_tools.missed(before, self.command(effect="writes"), "rimworld"),
                         ["rimworld-save summary is now 'writes' where it was 'reads' (effect)"])
        self.assertEqual(game_tools.missed(before, self.command(options=[{"name": "--save", "required": True}]), "rimworld"),
                         ["rimworld-save summary no longer takes --top", "rimworld-save summary now needs --save"])

    def test_something_new_is_nothing_missed(self):
        more = self.command(options=[{"name": "--top", "required": False}, {"name": "--new", "required": False}])
        self.assertEqual(game_tools.missed(self.command(), more, "rimworld"), [])


class OnItsOwn(unittest.TestCase):
    """Signed, listed, withdrawn and fetched."""

    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.here = Path(held.name)
        self.plugins = self.here / "plugins"
        self.key, self.signer = self.here / "key", self.here / "tauri.js"
        self.key.write_text("not a key", encoding="utf-8")
        self.signer.write_text("", encoding="utf-8")

    def package(self, version="1.2.0", kits=("1.2.0",), signed=True, content=b"one"):
        files = {"games/rimworld/commands.py": content}
        pack = {"format": 1, "id": game_tools.ID + "rimworld", "game": "rimworld", "name": "RimWorld", "version": version, "kits": list(kits),
                "files": [{"path": path, "size": len(held), "sha256": form.digest(held)} for path, held in files.items()]}
        file = game_tools.written(game_tools.Made(pack, files), self.here / version)

        def signs(command, **_):
            Path(f"{command[-1]}.sig").write_text("signed", encoding="utf-8")
            return SimpleNamespace(returncode=0)
        return game_tools.sign(file, self.key, self.signer, signs) if signed else file

    def listed(self):
        return json.loads((self.plugins / public_list.NAME).read_text(encoding="utf-8"))

    def test_a_package_is_read_only_as_it_was_packed(self):
        file = self.package()
        held = game_tools.read(file)
        self.assertEqual((held.signed, file.name), (True, NAMED))
        for wrong in (game_tools.Made(held.pack, {}), game_tools.Made(held.pack, {**held.files, "more.py": b""}),
                      game_tools.Made({**held.pack, "kits": []}, held.files), game_tools.Made({**held.pack, "id": "org.example.x"}, held.files)):
            with self.assertRaises(Refused):
                game_tools.read(game_tools.written(wrong, self.here / "wrong"))
        (self.here / "words.zip").write_text("words", encoding="utf-8")
        with self.assertRaises(Refused):
            game_tools.read(self.here / "words.zip")

    def test_only_a_signed_one_is_listed_and_it_replaces_those_it_serves(self):
        with self.assertRaises(Refused):
            game_tools.publish(self.package(signed=False), self.plugins)
        game_tools.publish(self.package("1.2.0", ["1.2.0"]), self.plugins)
        game_tools.publish(self.package("1.3.1", ["1.3.0", "1.3.1"]), self.plugins)
        self.assertEqual([one["version"] for one in self.listed()["gameTools"]], ["1.2.0", "1.3.1"], "nothing newer serves kit 1.2.0")
        game_tools.publish(self.package("1.3.2", ["1.2.0", "1.3.0", "1.3.1", "1.3.2"]), self.plugins)
        self.assertEqual([one["version"] for one in self.listed()["gameTools"]], ["1.3.2"])
        self.assertEqual([file.name for file in (self.plugins / "files").iterdir()], ["DthorgaRimWorldTools-1.3.2.zip"])
        with self.assertRaises(Refused):
            game_tools.publish(self.package("1.3.2", content=b"another"), self.plugins)

    def test_one_is_withdrawn_as_a_plugin_is(self):
        game_tools.publish(self.package(), self.plugins)
        public_list.withdraw(self.plugins, "It reads a save wrongly.", game_tools.ID + "rimworld", ["1.2.0"])
        held = self.listed()
        self.assertEqual((held["gameTools"], held["withdrawn"][0]["versions"]), ([], ["1.2.0"]))
        self.assertEqual(list((self.plugins / "files").iterdir()), [])

    def asked(self, *argv, get=None):
        out = io.StringIO()
        code = game_tools_cli.main([*map(str, argv), "--cache", str(self.here / "cache"), "--json", "--no-redact"], out, {}, get=get)
        return code, json.loads(out.getvalue())["data"]

    def test_the_one_a_release_came_with_is_held_to_its_size_and_hash(self):
        content, urls = self.package(signed=False).read_bytes(), []

        def get(url, **_):
            urls.append(url)
            return 200, content, {}
        told = ["release", NAMED, "--source", REPO, "--tag", "v0.137.0", "--bytes", len(content), "--sha256"]
        code, data = self.asked(*told, form.digest(content), get=get)
        self.assertEqual((code, Path(data["file"]).read_bytes()), (0, content))
        self.assertEqual(urls, [f"https://github.com/{REPO}/releases/download/v0.137.0/{NAMED}"])
        self.assertEqual(self.asked(*told, form.digest(content), get=get)[0], 0)
        self.assertEqual(len(urls), 1, "it was kept, so it is not asked for again")
        code, data = self.asked(*told, "0" * 64, get=get)
        self.assertEqual((code, data["refusal"]), (3, f"{NAMED} is not the file this Companion was made with"))

    def test_only_a_releases_own_file_of_a_games_tools_is_asked_for(self):
        def get(url, **_):
            self.fail(f"{url} was asked for")
        for file, source, tag, digest in (("other.exe", REPO, "v1.0.0", "0" * 64), (NAMED, REPO, "latest", "0" * 64),
                                          (NAMED, "../x", "v1.0.0", "0" * 64), (NAMED, REPO, "v1.0.0", "short")):
            code, _ = self.asked("release", file, "--source", source, "--tag", tag, "--bytes", 1, "--sha256", digest, get=get)
            self.assertEqual(code, 3)

    def test_a_newer_one_comes_from_the_public_list(self):
        game_tools.publish(self.package("1.3.1"), self.plugins)

        def get(url, **_):
            return 200, (self.plugins / url.removeprefix(f"{RAW}/{REPO}/HEAD/plugins/")).read_bytes(), {}
        code, data = self.asked("fetch", "rimworld", "1.3.1", "--source", REPO, get=get)
        self.assertEqual((code, game_tools.read(data["file"]).pack["version"]), (0, "1.3.1"))
        self.assertEqual(self.asked("fetch", "rimworld", "1.4.0", "--source", REPO, get=get)[0], 3)

    def test_github_out_of_reach_is_said(self):
        def away(url, **_):
            raise GitHubError("GitHub could not be reached")
        code, data = self.asked("release", NAMED, "--source", REPO, "--tag", "v1.0.0", "--bytes", 5, "--sha256", "1" * 64, get=away)
        self.assertEqual((code, data["refusal"]), (3, "GitHub could not be reached"))


if __name__ == "__main__":
    unittest.main()
