"""lsp: the kit's knowledge in an editor (1.182.0). The answers are worked out on a made-up RimWorld mod (test_data_names'), with
the cache and D'thorga Companion's folder in temporary folders; no editor and no real games list are used. The protocol's own
wiring needs pygls, which the kit's other commands never do: those tests run only where it is installed."""
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
import test_connections as sample
import test_data_names as lamps
from phobos_modkit import lsp_cli
from phobos_modkit.lsp import companion, knowledge
from phobos_modkit.lsp import runtime as carried

KIT = Path(__file__).resolve().parent.parent
HAS_PYGLS = importlib.util.find_spec("pygls") is not None and importlib.util.find_spec("lsprotocol") is not None


def workspace(tmp, root, game="rimworld", **extra):
    found = knowledge.Workspace(root, game=game, environ=sample.environ(tmp), games_file=Path(tmp) / "no-games.json",
                                editor="test", **extra)
    found.read_graph()
    return found


def place(text, needle, nth=1, inside=1):
    """(line from 1, column from 0) of the nth needle, `inside` characters into it."""
    at = -1
    for _ in range(nth):
        at = text.index(needle, at + 1)
    line = text.count("\n", 0, at) + 1
    return line, at - (text.rfind("\n", 0, at) + 1) + inside


class CompanionFileTests(unittest.TestCase):
    def test_the_two_files_are_written_whole_and_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            environ = support.isolated_environ(tmp)
            companion.following("vscode", "mods-repo", "rimworld", "Source/A.cs", 4, 2, {"id": "cs:A"}, environ)
            companion.open_request("vscode", "dthorga://codemap/rimworld?repository=mods-repo&node=cs%3AA", environ)
            following = companion.read(companion.FOLLOWING, environ)
            opened = companion.read(companion.OPEN, environ)
            self.assertEqual((following["schema"], following["file"], following["line"], following["thing"]),
                             (1, "Source/A.cs", 4, {"id": "cs:A"}))
            self.assertGreater(opened["seq"], following["seq"], "a later request has a larger number")
            self.assertTrue(opened["at"].endswith("Z"))
            self.assertEqual(sorted(p.name for p in companion.folder(environ).iterdir()), ["following.json", "open.json"],
                             "nothing is left behind")
            with self.assertRaises(ValueError):
                companion.write("other.json", {}, environ)

    def test_an_address_is_one_of_companions_own(self):
        self.assertEqual(companion.address("rimworld", "phobos-rimworld", "cs:A.B"),
                         "dthorga://codemap/rimworld?repository=phobos-rimworld&node=cs%3AA.B")
        self.assertEqual(companion.address("rimworld", "phobos-rimworld"), "dthorga://changes/rimworld?repository=phobos-rimworld")
        self.assertIsNone(companion.address(None, "phobos-rimworld", "cs:A"), "every address names a game")


class PositionTests(unittest.TestCase):
    def test_columns_in_utf16_both_ways(self):
        line = "a\U0001F409b"          # a dragon outside the basic plane takes two UTF-16 units
        self.assertEqual(knowledge.to_utf16(line, 2), 3)
        self.assertEqual(knowledge.from_utf16(line, 3), 2)
        self.assertEqual(knowledge.from_utf16("abc", 99), 3)

    def test_only_whole_xml_values_are_names(self):
        text = "<a>\n  <description>A far town of lamps.</description>\n  <thingClass>LampThing</thingClass>\n</a>"
        names = [{"line": 2, "column": 22, "length": 4, "text": "town"},
                 {"line": 3, "column": 14, "length": 9, "text": "LampThing"}]
        self.assertEqual([n["text"] for n in knowledge.whole_values(names, text)], ["LampThing"])


class AnswerTests(unittest.TestCase):
    """What the server answers, on the made-up mod: no editor needed."""

    def test_outline_lists_defs_and_keys_but_never_csharp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root)
            defs = found.outline("Defs/Lamps.xml", (root / "Defs/Lamps.xml").read_text(encoding="utf-8"))
            self.assertIn("Lamps_Lamp", [d["name"] for d in defs])
            self.assertTrue(all(d["line"] <= d["end"] for d in defs))
            keys = found.outline("Languages/English/Keyed/Lamps.xml",
                                 (root / "Languages/English/Keyed/Lamps.xml").read_text(encoding="utf-8"))
            self.assertIn("Lamps_Lit", [k["name"] for k in keys])
            self.assertEqual(found.outline("Source/Lamps.cs", lamps.CSHARP), [], "C# outlines are the editor's own")

    def test_definition_from_code_to_data_and_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root)
            line, column = place(lamps.CSHARP, '"Lamps_Lit".Translate', inside=2)
            self.assertEqual(found.definition("Source/Lamps.cs", lamps.CSHARP, line, column),
                             [{"file": "Languages/English/Keyed/Lamps.xml", "line": 3, "end": 3}])
            line, column = place(lamps.DEFS, "Sample.Lamps.LampThing", inside=14)
            self.assertEqual([d["file"] for d in found.definition("Defs/Lamps.xml", lamps.DEFS, line, column)],
                             ["Source/Lamps.cs"], "a class a Def names is in the code")
            line, column = place(lamps.DEFS, "Graphic_Single")
            self.assertEqual(found.definition("Defs/Lamps.xml", lamps.DEFS, line, column), [], "the game's own class")

    def test_references_and_hover(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root)
            keyed = (root / "Languages/English/Keyed/Lamps.xml").read_text(encoding="utf-8")
            line, column = place(keyed, "Lamps_Lit")
            files = {p["file"] for p in found.references("Languages/English/Keyed/Lamps.xml", keyed, line, column)}
            self.assertIn("Source/Lamps.cs", files, "the code that asks for the key")
            self.assertIn("Defs/Lamps.xml", files, "and the Def that names it")
            line, column = place(lamps.CSHARP, '"Lamps_Lit".Translate', inside=2)
            card = found.hover("Source/Lamps.cs", lamps.CSHARP, line, column)
            self.assertIn("**Lamps_Lit**", card)
            self.assertIn("Read as a translation key the code asks for.", card)
            self.assertIn("The lamp is lit.", card, "the declaration's own line")
            line, column = place(lamps.DEFS, "Graphic_Single")
            self.assertIn("Nothing of this repository has that name", found.hover("Defs/Lamps.xml", lamps.DEFS, line, column))

    def test_the_side_panel_says_what_is_here(self):
        def history(root, node, limit):
            return {"commits": [{"hash": "b" * 40, "time": "2026-12-06T09:00:00+00:00", "subject": "Lamps: a subject",
                                 "entries": []}], "more": False}
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root, history=history)
            line, column = place(lamps.CSHARP, '"Lamps_Lit".Translate', inside=2)
            said = found.here("Source/Lamps.cs", lamps.CSHARP, line, column)
            self.assertTrue(said["ready"])
            self.assertEqual(said["name"]["text"], "Lamps_Lit")
            self.assertEqual(said["declared"], [{"file": "Languages/English/Keyed/Lamps.xml", "line": 3, "end": 3,
                                                 "column": 0, "length": 0}])
            places = {(p["file"], p["line"]) for p in said["named"]}
            self.assertNotIn(("Source/Lamps.cs", line), places, "never the cursor's own line")
            self.assertNotIn(("Languages/English/Keyed/Lamps.xml", 3), places, "nor where it is declared, listed already")
            self.assertIn("Defs/Lamps.xml", {p["file"] for p in said["named"]}, "the Def that names the key too")
            self.assertTrue(said["thing"] and said["thing"]["file"] == "Source/Lamps.cs", said["thing"])
            self.assertEqual(said["history"], [{"hash": "b" * 10, "date": "2026-12-06", "why": "Lamps: a subject",
                                                "entry": False}])
            self.assertIsNone(said["address"], "a folder the games list does not have")
            empty = found.here("Source/Lamps.cs", lamps.CSHARP, 1, 0)
            self.assertIsNone(empty["name"])
            self.assertEqual((empty["declared"], empty["named"]), ([], []))

    def test_a_picture_a_def_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            picture = root / "Textures" / "Things" / "Lamp_south.png"
            picture.parent.mkdir(parents=True)
            picture.write_bytes(b"\x89PNG\r\n\x1a\n")
            text = "<Defs>\n  <ThingDef>\n    <graphicData><texPath>Things/Lamp</texPath></graphicData>\n  </ThingDef>\n</Defs>\n"
            found = workspace(tmp, root)
            line, column = place(text, "Things/Lamp", inside=3)
            card = found.hover("Defs/Pictures.xml", text, line, column)
            self.assertIn("![Lamp_south.png](file:", card)
            self.assertIn("`Textures/Things/Lamp_south.png`", card)
            line, column = place(text.replace("Things/Lamp", "Things/Gone"), "Things/Gone", inside=3)
            self.assertIn("No picture of that name", found.hover("Defs/Pictures.xml", text.replace("Things/Lamp", "Things/Gone"),
                                                                 line, column))

    def test_lenses_say_their_history_when_shown(self):
        asked = []

        def history(root, node, limit):
            asked.append(node["id"])
            return {"commits": [{"hash": "a" * 40, "time": "2026-12-05T10:00:00+00:00", "subject": "A subject",
                                 "entries": [{"text": "- **Lamps glow** at night, as they should."}]}], "more": True}
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root, history=history)
            places = found.lenses("Source/Lamps.cs")
            self.assertIn("cs:Sample.Lamps.CompGlow", [p["id"] for p in places])
            self.assertEqual(asked, [], "nothing slow is asked until a lens is shown")
            said = found.lens("cs:Sample.Lamps.CompGlow")
            self.assertTrue(said["title"].startswith("Changed in 1+ commit"), said)
            self.assertIn("2026-12-05: Lamps glow", said["title"], "the entry's bold opening")
            self.assertEqual(said["address"], None, "a folder the games list does not have has no Companion page")

    def test_a_listed_folder_has_companions_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            games = Path(tmp) / "games.json"
            games.write_text(json.dumps({"games": [{"id": "rimworld", "name": "RimWorld", "repositories": [str(root)]}]}),
                             encoding="utf-8")
            found = knowledge.Workspace(root, environ=sample.environ(tmp), games_file=games)
            self.assertEqual((found.listed, found.game, found.repository), (True, "rimworld", root.name))
            self.assertEqual(found.address("cs:Sample.Lamps.CompGlow"),
                             f"dthorga://codemap/rimworld?repository={root.name}&node=cs%3ASample.Lamps.CompGlow")

    def test_symbols_and_the_thing_at_a_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root)
            self.assertIn("Lamps.CompGlow", [s["name"] for s in found.symbols("CompGlow")])
            self.assertEqual(found.symbols("  "), [])
            line, _column = place(lamps.CSHARP, "string a =")
            self.assertEqual(found.thing_at("Source/Lamps.cs", line)["id"], "cs:Sample.Lamps.CompGlow.Words")
            self.assertIsNone(found.relative(Path(tmp).parent / "elsewhere.cs"), "a file outside the folder")

    def test_answers_wait_for_the_graph_then_give_what_they_can(self):
        def failing(_progress):
            raise OSError("the disk went away")
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            found = workspace(tmp, root, graph_opener=failing)
            self.assertIn("the disk went away", found.failed)
            self.assertEqual(found.names("Source/Lamps.cs", lamps.CSHARP), [])
            self.assertEqual(found.lenses("Source/Lamps.cs"), [])

    def test_findings_are_read_where_the_repository_has_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            keyed = root / "mods" / "Lamps" / "Languages" / "English" / "Keyed" / "More.xml"
            keyed.parent.mkdir(parents=True)
            keyed.write_text("<LanguageData>\n  <Unasked_Words>This lamp will always glow.</Unasked_Words>\n</LanguageData>\n",
                             encoding="utf-8")
            found, limits = knowledge.read_findings(root, "rimworld", sample.environ(tmp))
            self.assertEqual(limits, [])
            items = [item for file in found.values() for item in file]
            self.assertTrue(items, "the made-up mod's words have findings")
            self.assertTrue({i["severity"] for i in items} <= {"hint", "information", "warning"}, "never an error")
            mine = {i["code"]: i for i in found.get("mods/Lamps/Languages/English/Keyed/More.xml", [])}
            self.assertEqual(mine["nobody-asks"]["severity"], "information", "a heavy finding is information")
            self.assertEqual(mine["promise"]["severity"], "hint", "a light one is a hint")
            self.assertEqual(mine["promise"]["line"], 2)
            found, limits = knowledge.read_findings(root, None, sample.environ(tmp))
            self.assertEqual(found, {}, "with no game, the words checker has no table to read")


class CommandTests(unittest.TestCase):
    def test_check_says_what_is_there(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = lamps.rimworld(tmp)
            out = io.StringIO()
            code = lsp_cli.main(["check", "--root", str(root), "--game", "rimworld", "--json"], out=out,
                                environ=sample.environ(tmp))
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())["data"]
            self.assertEqual((data["game"], data["dataNames"], data["pictures"], data["listed"]), ("rimworld", "rimworld", True, False))
            self.assertEqual(data["pygls"] is not None, HAS_PYGLS)

    @unittest.skipIf(HAS_PYGLS, "pygls is installed here")
    def test_serve_without_pygls_says_so_and_stops(self):
        import contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(lsp_cli.main(["serve"]), lsp_cli.EXIT_FAILED)
        self.assertIn(lsp_cli.INSTALL, err.getvalue())


class AddOnTests(unittest.TestCase):
    """The add-ons and the server name the same messages and settings."""

    def server_text(self):
        return (KIT / "python" / "phobos_modkit" / "lsp" / "server.py").read_text(encoding="utf-8")

    def test_vs_code_add_on_agrees_with_the_server(self):
        package = json.loads((KIT / "editors" / "vscode" / "package.json").read_text(encoding="utf-8"))
        code = (KIT / "editors" / "vscode" / "src" / "extension.ts").read_text(encoding="utf-8")
        server = self.server_text()
        for name in ("FOLLOWING", "OPEN_COMMAND", "HERE", "STATE"):
            ours = re.search(rf'^{name} = "([^"]+)"', server, re.M).group(1)
            self.assertIn(f'const {name} = "{ours}"', code)
        settings = {key.split(".", 1)[1] for key in package["contributes"]["configuration"]["properties"]}
        self.assertEqual(settings, {"keys", "python", "kitFolder", "game", "followAlong"})
        commands = {c["command"] for c in package["contributes"]["commands"]}
        panel = (KIT / "editors" / "vscode" / "src" / "here.ts").read_text(encoding="utf-8")
        for command in re.findall(r'"(dthorgaEditorLink\.\w+)"', panel):
            self.assertIn(command, commands, "every button's command is declared")
        handoffs = (KIT / "editors" / "vscode" / "src" / "handoffs.ts").read_text(encoding="utf-8")
        for name in ("HANDOFFS", "TAKE_HANDOFF", "HANDOFF_RECORD"):
            ours = re.search(rf'^{name} = "([^"]+)"', server, re.M).group(1)
            self.assertIn(f'const {name} = "{ours}"', handoffs)
        for command in re.findall(r'"(dthorgaEditorLink\.\w+)"', handoffs):
            self.assertIn(command, commands, "every handoff button's command is declared")
        notes = (KIT / "editors" / "vscode" / "src" / "notes.ts").read_text(encoding="utf-8")
        ours = re.search(r'^NOTES = "([^"]+)"', server, re.M).group(1)
        self.assertIn(f'const NOTES = "{ours}"', notes)
        for command in re.findall(r'"(dthorgaEditorLink\.\w+)"', notes):
            self.assertIn(command, commands, "every note button's command is declared")
        self.assertIn("dthorgaEditorLink.notes", [v["id"] for v in package["contributes"]["views"]["dthorga"]])
        self.assertIn("dthorgaEditorLink.handoffs", [v["id"] for v in package["contributes"]["views"]["dthorga"]])
        for menu, items in package["contributes"]["menus"].items():
            for item in items:
                self.assertIn(item["command"], commands, menu)
        self.assertEqual(package["version"], __import__("phobos_modkit").__version__, "the add-on carries the kit's version")
        self.assertIn("dthorga", package["description"], "found by either spelling")

    def test_the_longest_prompt_reaches_claude_code_whole(self):
        """HO9: the link's prompt, read back as VS Code (once) and Claude Code 2.1.354 (a second time, up to &session= or
        &windowId=) read it. Runs the add-on's own claudeLink.ts, where Node can (22.6 or newer)."""
        node = shutil.which("node")
        prompt = ("Take this handoff: `queue-take ID --by \"<your session's name>\"`.\n\n# Hand off: ab-s2 \U0001F409 (été)\n\n"
                  "100% of it, 50%41, %E2%82%AC, a+b, ?x=1&session=2&windowId=3#four, C:\\folder\\%20\n\n" + "- a row, and more\n" * 3000)
        link = (KIT / "editors" / "vscode" / "src" / "claudeLink.ts").as_uri()
        script = (f"import {{ claudeCodeLink }} from {json.dumps(link)}; let s = ''; process.stdin.setEncoding('utf8');"
                  "for await (const part of process.stdin) s += part;"
                  "process.stdout.write(claudeCodeLink('vscode', JSON.parse(s)));")
        done = node and subprocess.run([node, "--experimental-strip-types", "--input-type=module", "-e", script],
                                       input=json.dumps(prompt), capture_output=True, text=True, encoding="utf-8", check=False)
        if not done or done.returncode:
            self.skipTest("needs Node 22.6 or newer, which reads TypeScript")
        from urllib.parse import unquote, urlsplit
        said = urlsplit(done.stdout)
        self.assertEqual(("vscode", "anthropic.claude-code", "/open", ""), (said.scheme, said.netloc, said.path, said.fragment))
        query = unquote(said.query)                                                     # VS Code
        second = re.search(r"(?:^|&)prompt=(.*?)(?=&(?:session|windowId)=|\Z)", query, re.S).group(1)
        self.assertEqual(prompt, re.sub(r"%[0-9a-f]{2}(?:%[89ab][0-9a-f])*", lambda m: unquote(m[0], errors="strict"), second,
                                        flags=re.I))                                    # Claude Code

    def test_the_easier_keys_never_need_fn_or_a_stretch(self):
        """The owner's choice by card, 6 Dec 2026: Alt and a letter the left hand reaches; never an F-key, never three keys."""
        package = json.loads((KIT / "editors" / "vscode" / "package.json").read_text(encoding="utf-8"))
        code = (KIT / "editors" / "vscode" / "src" / "extension.ts").read_text(encoding="utf-8")
        easier = re.search(r"easier: \{(.*?)\}", code, re.S).group(1)
        shown = {action: key.lower() for action, key in re.findall(r'(\w+): "([^"]*)"', easier)}
        left = set("qwertasdfgzxcvb12345")
        bound = {}
        for binding in package["contributes"]["keybindings"]:
            self.assertIn("config.dthorgaEditorLink.keys == 'easier'", binding["when"], "only the easier set adds keys")
            key = binding["key"]
            parts = key.split("+")
            self.assertEqual(len(parts), 2, f"{key}: two keys at most")
            self.assertEqual(parts[0], "alt", key)
            self.assertIn(parts[1], left, f"{key}: a letter the left hand reaches")
            self.assertNotIn(key, bound, f"{key} is bound twice")
            bound[key] = binding["command"]
        self.assertEqual(set(shown.values()), set(bound), "the keys the buttons show are the keys bound")
        self.assertEqual(package["contributes"]["configuration"]["properties"]["dthorgaEditorLink.keys"]["default"], "usual")

    def test_visual_studio_add_on_agrees_with_the_server(self):
        folder = KIT / "editors" / "visualstudio"
        code = "\n".join(p.read_text(encoding="utf-8") for p in folder.glob("*.cs"))
        server = self.server_text()
        for name in ("FOLLOWING", "OPEN_COMMAND", "HANDOFFS", "TAKE_HANDOFF", "HANDOFF_RECORD", "NOTES"):
            ours = re.search(rf'^{name} = "([^"]+)"', server, re.M).group(1)
            self.assertIn(f'"{ours}"', code)
        self.assertIn('"-m phobos_modkit lsp serve"', code, "it starts the same server")

    def test_both_add_ons_fall_back_to_companions_own_python(self):
        """1.198.0: with no Python of their own that has pygls, both start the server with the one D'thorga Companion carries."""
        vscode = (KIT / "editors" / "vscode" / "src" / "extension.ts").read_text(encoding="utf-8")
        studio = "\n".join(p.read_text(encoding="utf-8") for p in (KIT / "editors" / "visualstudio").glob("*.cs"))
        self.assertIn(f'"editors", "{carried.RUNTIME}"', vscode)
        self.assertIn(carried.RUNTIME, studio)
        self.assertIn('"org.phobosdthorga.companion"', vscode, "the folder the kit's paths.companion_data names")


class RuntimeTests(unittest.TestCase):
    """1.198.0: what D'thorga Companion's installer carries for the server, made without the network or a build."""

    def wheel(self, folder, name, files):
        path = Path(folder) / name
        import zipfile
        with zipfile.ZipFile(path, "w") as made:
            for inside, text in files.items():
                made.writestr(inside, text)
        return path.read_bytes()

    def test_the_pinned_wheels_are_pypi_files_with_checksums(self):
        rows = carried.wheels()
        names = [row["name"] for row in rows]
        self.assertEqual(names[0], "pygls")
        self.assertEqual(rows[0]["version"], lsp_cli.PYGLS, "the wheel is the pygls the server was built against")
        self.assertEqual(set(names), {"pygls", "lsprotocol", "cattrs", "attrs", "typing-extensions", "Pillow"})
        for row in rows:
            self.assertTrue(row["url"].endswith(".whl") and row["licence"], row["name"])

    def test_a_wheel_is_fetched_once_and_refused_when_its_checksum_differs(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            body = self.wheel(tmp, "made.whl", {"made/__init__.py": "X = 1\n"})
            row = {"name": "made", "version": "1", "url": "https://files.pythonhosted.org/x/made-1-py3-none-any.whl",
                   "sha256": hashlib.sha256(body).hexdigest()}
            asked = []
            get = lambda url: asked.append(url) or body  # noqa: E731
            first = carried.fetch([row], Path(tmp) / "cache", get=get)
            carried.fetch([row], Path(tmp) / "cache", get=get)
            self.assertEqual(len(asked), 1, "the kept copy is used the second time")
            site = carried.unpack(first, Path(tmp) / "site")
            self.assertEqual((site / "made" / "__init__.py").read_text(), "X = 1\n")
            wrong = dict(row, sha256="0" * 64, url=row["url"].replace("made-1", "other-1"))
            with self.assertRaises(carried.RuntimeProblem):
                carried.fetch([wrong], Path(tmp) / "cache", get=get)
            self.assertFalse((Path(tmp) / "cache" / "other-1-py3-none-any.whl").exists(), "nothing refused is kept")

    def test_a_wheel_that_would_leave_the_site_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.wheel(tmp, "bad.whl", {"../outside.py": "X = 1\n"})
            with self.assertRaises(carried.RuntimeProblem):
                carried.unpack([Path(tmp) / "bad.whl"], Path(tmp) / "site")
            self.assertFalse((Path(tmp) / "outside.py").exists())

    def test_the_add_ons_are_listed_with_what_each_file_must_be(self):
        with tempfile.TemporaryDirectory() as tmp:
            made = Path(tmp) / "made.vsix"
            made.write_bytes(b"not really a vsix")
            builders = (("vscode", "Visual Studio Code", lambda: (made, "1.2.3")),
                        ("visualstudio", "Visual Studio", lambda: (made, "0.2.0")))
            listed = carried.addons(Path(tmp) / "editors", builders)
            said = json.loads((Path(tmp) / "editors" / carried.LIST).read_text(encoding="utf-8"))
            self.assertEqual(said["addons"], listed)
            self.assertEqual([a["file"] for a in listed], ["made.vsix", "dthorga-editor-link-vs-0.2.0.vsix"])
            for addon in listed:
                self.assertEqual(addon["bytes"], len(b"not really a vsix"))
                self.assertTrue((Path(tmp) / "editors" / addon["file"]).is_file())

    def test_companions_word_is_read_only_in_the_shape_this_kit_knows(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(carried.companion_runtime(tmp))
            (Path(tmp) / carried.RUNTIME).write_text(json.dumps({"version": 2, "python": "p", "kit": "k"}), encoding="utf-8")
            self.assertIsNone(carried.companion_runtime(tmp), "a newer shape is not guessed at")
            (Path(tmp) / carried.RUNTIME).write_text(json.dumps({"version": 1, "python": "p", "kit": "k"}), encoding="utf-8")
            self.assertEqual(carried.companion_runtime(tmp)["python"], "p")


@unittest.skipUnless(HAS_PYGLS, "pygls is not installed")
class ServerTests(unittest.TestCase):
    def test_every_feature_is_registered(self):
        from phobos_modkit.lsp import server
        built = server.build()
        features = set(built.protocol.fm.features)
        for wanted in ("textDocument/documentSymbol", "textDocument/definition", "textDocument/references", "textDocument/hover",
                       "textDocument/codeLens", "codeLens/resolve", "workspace/symbol", server.FOLLOWING, server.HERE,
                       server.HANDOFFS, server.TAKE_HANDOFF, server.HANDOFF_RECORD, server.NOTES):
            self.assertIn(wanted, features)
        self.assertIn(server.OPEN_COMMAND, built.protocol.fm.commands)

    def test_the_handoffs_requests(self):
        """1.306.0, slice ho-s6: the queue, taking one, and where its rows are, on a made-up queue and record."""
        from phobos_modkit import design_queue as dq
        from phobos_modkit.lsp import server
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "sample repo"
            (root / "config" / "designs").mkdir(parents=True)
            (root / "docs").mkdir()
            (root / "config" / "designs" / "ab.json").write_text(json.dumps({"schemaVersion": 1, "project": {
                "id": "ab", "title": "Made up", "records": ["docs/ab.md"]}, "slices": [
                    {"id": "ab-s1", "name": "A lamp", "state": "firm", "rows": ["AB1-AB2"]}]}), encoding="utf-8")
            (root / "docs" / "ab.md").write_text("# Made up\n\n| \U0001F409 AB1 | a lamp |\n\n### AB2. Its wick\n", encoding="utf-8")
            (Path(tmp) / "games.json").write_text(json.dumps({"games": [{"id": "sample", "repositories": [str(root)]}]}),
                                                  encoding="utf-8")
            queue = Path(tmp) / "handoffs"
            environ = {**support.isolated_environ(tmp), dq.VARIABLE: str(queue),
                       "PHOBOS_COMPANION_GAMES": str(Path(tmp) / "games.json")}
            self.assertEqual(([], 0), (server.handoffs(environ)["handoffs"], server.handoffs(environ)["open"]))
            record = dq.add(queue, {"mode": "build", "slice": {"id": "ab-s1", "name": "A lamp"}, "repository": "sample repo",
                                    "project": {"id": "ab"}, "stops": []}, "# Build it\n")
            said = server.handoffs(environ)
            self.assertEqual((1, str(queue)), (said["open"], said["folder"]), "the folder, for the add-on's watch")
            self.assertTrue(said["handoffs"][0]["give"].endswith("# Build it\n"))
            found = server.handoff_record(record["id"], environ)
            self.assertEqual([("AB1", 2, 5, 8), ("AB2", 4, 4, 7)],
                             [(p["row"], p["line"], p["character"], p["endCharacter"]) for p in found["places"]],
                             "in UTF-16, as editors count: the dragon takes two")
            self.assertEqual(root / "docs" / "ab.md", server.path_of(found["places"][0]["uri"]))
            taken = server.take_handoff(record["id"], "the owner, in VS Code", environ)
            self.assertEqual((True, "the owner, in VS Code"), (taken["ok"], taken["handoff"]["taken"]["by"]))
            again = server.take_handoff(record["id"], "another", environ)
            self.assertFalse(again["ok"])
            self.assertIn("taken already, by the owner, in VS Code", again["refusal"])
            self.assertEqual(0, server.handoffs(environ)["open"])
            self.assertIn("no queued handoff", server.handoff_record("nothing", environ)["refusal"])

    def test_the_notes_request(self):
        """1.340.0, slice cg-s6: the open notes, each with what a session is given."""
        from phobos_modkit import screen_notes
        from phobos_modkit.lsp import server
        with tempfile.TemporaryDirectory() as tmp:
            environ = {**support.isolated_environ(tmp), screen_notes.VARIABLE: str(Path(tmp) / "notes")}
            self.assertEqual((0, []), (server.notes(environ)["open"], server.notes(environ)["notes"]))
            where = Path(tmp) / "notes" / "20261119-090000"
            where.mkdir(parents=True)
            (where / "note.json").write_text(json.dumps({"words": "Shorten it", "page": "Publish"}), encoding="utf-8")
            said = server.notes(environ)
            self.assertEqual((1, str(Path(tmp) / "notes")), (said["open"], said["folder"]))
            self.assertIn("Shorten it", said["notes"][0]["give"])

    def test_file_uris_become_paths(self):
        from phobos_modkit.lsp import server
        self.assertEqual(server.path_of("file:///D:/Some%20Folder/a.cs"), Path("D:/Some Folder/a.cs"))
        self.assertIsNone(server.path_of("untitled:Untitled-1"))


if __name__ == "__main__":
    unittest.main()
