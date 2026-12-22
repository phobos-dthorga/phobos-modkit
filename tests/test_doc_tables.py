"""doc-tables: generated tables of projects, Harmony patches and mod requirements, from hand-written files in a temp folder."""
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import command_docs, doc_tables, dotnet_projects, generated_blocks
from phobos_modkit.code import harmony
from phobos_modkit.games.rimworld import mod_settings as rimworld_settings

PATCHES = '''using HarmonyLib;
using Verse;

namespace Example
{
    // [HarmonyPatch(typeof(Commented), "Out")] is a comment, never a patch
    [HarmonyPatch(typeof(Pawn), "Kill")]
    static class KillPatch
    {
        static void Prefix() { }
        static void Postfix() { }
    }

    [HarmonyPatch(typeof(Pawn), nameof(Pawn.Drafted), MethodType.Getter)]
    static class DraftedPatch
    {
        [HarmonyPostfix]
        static void After() { }
    }

    [HarmonyPatch(typeof(Thing))]
    static class SplitPatch
    {
        [HarmonyPatch("TakeDamage", new[] { typeof(DamageInfo) })]
        static bool Prefix() => true;

        [HarmonyPatch(nameof(Thing.Destroy), typeof(DestroyMode))]
        static void Finalizer() { }
    }

    [HarmonyPatch(typeof(Building), MethodType.Constructor)]
    static class BuildingMade { static void Postfix() { } }

    [HarmonyPatch]
    static class ByName
    {
        static System.Reflection.MethodBase TargetMethod() => AccessTools.Method("Other.Mod:Hidden");
        static void Postfix() { }
    }

    [HarmonyPatch(typeof(Pawn), Names.Tick)]
    static class Unknown { static void Prefix() { } }

    static class Manual
    {
        static void Apply(Harmony harmony)
        {
            harmony.Patch(AccessTools.Method("A:B"), prefix: new HarmonyMethod(typeof(Manual), "P"));
            harmony.CreateClassProcessor(typeof(Manual)).Patch();
        }
    }

    static class NotAPatch { static void Prefix() { } }
}
'''

PROJECT = '''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <ModFolder>{mod}</ModFolder>
    {tie_in}
  </PropertyGroup>
  <ItemGroup>
    {refs}
    <Reference Include="Other, Version=1.0.0.0, Culture=neutral">
      <HintPath>$(OtherAssemblies)\\Other.dll</HintPath>
    </Reference>
  </ItemGroup>
</Project>
'''

TESTS = '''<Project Sdk="Microsoft.NET.Sdk">
  <ItemGroup>
    <Compile Include="../../src/Core/Rules/*.cs" Link="Rules/%(Filename)%(Extension)" />
    <ProjectReference Include="..\\..\\src\\TieIn\\TieIn.csproj" />
  </ItemGroup>
</Project>
'''

ABOUT = '''<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <packageId>Example.Core</packageId>
  <name>Example Core</name>
  <supportedVersions><li>1.6</li><li>1.7</li></supportedVersions>
  <modDependencies>
    <li><packageId>brrainz.harmony</packageId><displayName>Harmony</displayName></li>
  </modDependencies>
  <loadAfter><li>Old.Mod</li></loadAfter>
  <loadAfterByVersion><v1.7><li>brrainz.harmony</li><li>Some.Author.Thing</li></v1.7></loadAfterByVersion>
  <loadBefore><li>Example.Extra</li></loadBefore>
</ModMetaData>
'''

LOAD_FOLDERS = '''<loadFolders>
  <v1.6><li>/</li><li IfModActive="Old.Mod">Mods/Old</li></v1.6>
  <v1.7>
    <li>/</li>
    <li IfModActive="Some.Author.Thing">Mods/Thing</li>
    <li IfModActive="Some.Author.Thing">Mods/Thing/1.7</li>
    <li IfModActiveAll="Some.Author.Thing,brrainz.harmony">Mods/Both</li>
    <li IfModActive="A.One,B.Two">Mods/Either</li>
    <li IfModNotActive="Some.Author.Thing">Mods/Without</li>
  </v1.7>
</loadFolders>
'''

SETTINGS = """using System.Collections.Generic;
using Verse;

namespace Example.Settings;

public enum Shelter { AnyRoof, ThickRoof, Nothing }

public static class Budget { public const float DefaultMs = 12f; }

public class PartSettings : ModSettings
{
    public bool coughing = true;
    public override void ExposeData()
    {
        Scribe_Values.Look(ref coughing, "Example_Coughing", true);
    }
}

public class ExampleSettings : ModSettings
{
    public bool spread = true;
    public float budgetMs = Budget.DefaultMs;
    public Shelter shelter;
    public float metres = 1f;
    public bool secret;
    public List<string> remembered = new();
    public PartSettings part = new();

    public override void ExposeData()
    {
        base.ExposeData();
        Scribe_Values.Look(ref spread, "Example_Spread", true);
        Scribe_Values.Look(ref budgetMs, "Example_BudgetMs", Budget.DefaultMs);
        Scribe_Values.Look(ref shelter, "Example_Shelter");
        Scribe_Values.Look(ref metres, "Example_Metres", 1f);
        Scribe_Values.Look(ref secret, "Example_Secret");
        Scribe_Collections.Look(ref remembered, "Example_Remembered", LookMode.Value);
        part.ExposeData();
    }
}

public class ExampleMod : Mod
{
    public static ExampleSettings Settings = new();

    public ExampleMod(ModContentPack content) : base(content)
    {
        // new SettingsPage("commented", 0f, () => "Example_PageCommented".Translate(), DrawLater) is a comment
        Book.Add(new SettingsPage("later", 20f, () => "Example_PageLater".Translate(), DrawLater))
            .Add(new SettingsPage("first", 10f, () => "Example_PageFirst".Translate(), Drawing.DrawFirst));
    }

    static void DrawLater(SettingsList list)
    {
        ExampleSettings s = Settings;
        list.Section("Example_SectionMore".Translate());
        list.Check("Example_SettingMissing".Translate(), ref s.secret, false);
        Drawing.DrawPart(list);
    }

    void Say() => Messages.Message("Example_Said".Translate(Settings.metres.Named("M")), null);
}

static class Drawing
{
    public static void DrawFirst(SettingsList list)
    {
        ExampleSettings s = ExampleMod.Settings;
        list.Section("Example_SectionBlast".Translate());
        list.Check("Example_SettingSpread".Translate(), ref s.spread, true, "Example_SettingSpreadDesc".Translate());
        float budget = s.budgetMs;
        list.Slider("Example_SettingBudget".Translate(budget.Named("MS")), ref budget, ExampleMod.Settings.budgetMs, 2f, 50f);
        list.Choice("Example_SettingShelter".Translate(), s.shelter, Shelter.AnyRoof, new[] { Shelter.AnyRoof },
            mode => ("Example_Shelter" + mode).Translate(), mode => ExampleMod.Settings.shelter = mode, tip: "Example_SettingShelterDesc".Translate());
        list.Label("Example_SettingMetres".Translate(s.metres.ToString("0.0").Named("METRES")), tooltip: "Example_SettingMetresDesc".Translate());
        s.metres = list.Slider(s.metres, 0.5f, 30f);
    }

    public static void DrawPart(SettingsList list)
    {
        list.Check("Example_SettingCoughing".Translate(), ref ExampleMod.Settings.part.coughing, true);
    }
}
"""

KEYED = """<?xml version="1.0" encoding="utf-8"?>
<LanguageData>
  <Example_PageFirst>Strikes</Example_PageFirst>
  <Example_PageLater>After-effects</Example_PageLater>
  <Example_SectionBlast>The blast</Example_SectionBlast>
  <Example_SectionMore>More</Example_SectionMore>
  <Example_SettingSpread>Spread a blast | over moments</Example_SettingSpread>
  <Example_SettingSpreadDesc>Off: &lt;color=#ffaa00&gt;one frame&lt;/color&gt;.\\nSlow.</Example_SettingSpreadDesc>
  <Example_SettingBudget>Time each moment: {MS} ms</Example_SettingBudget>
  <Example_SettingShelter>What shelters</Example_SettingShelter>
  <Example_SettingShelterDesc>Overhead mountain.</Example_SettingShelterDesc>
  <Example_ShelterAnyRoof>Any overhead mountain</Example_ShelterAnyRoof>
  <Example_SettingMetres>Metres per cell: {METRES}</Example_SettingMetres>
  <Example_SettingMetresDesc>Decide before you start.</Example_SettingMetresDesc>
  <Example_SettingCoughing>Coughing</Example_SettingCoughing>
  <Example_SettingCoughingDesc>People with smoke in their lungs cough.</Example_SettingCoughingDesc>
</LanguageData>
"""


def write(path, text, newline="\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))


class Repo:
    """A made-up repository: two projects, a test project, a mod, two docs and a config."""

    def __init__(self, root):
        self.root = Path(root)
        write(self.root / "src/Core/Core.csproj", PROJECT.format(mod="Core", tie_in="", refs=""))
        write(self.root / "src/Core/Rules/Rule.cs", "namespace Example { static class Rule { } }\n")
        write(self.root / "src/Core/Patches.cs", PATCHES)
        write(self.root / "src/TieIn/TieIn.csproj", PROJECT.format(
            mod="Core", tie_in="<TieInFolder>Mods/Thing/</TieInFolder>",
            refs='<ProjectReference Include="../Core/Core.csproj" Private="false" />'))
        write(self.root / "src/TieIn/Plain.cs", "namespace Example { class Plain { } }\n")
        write(self.root / "tests/Core.Tests/Core.Tests.csproj", TESTS)
        write(self.root / "mods/Core/About/About.xml", ABOUT)
        write(self.root / "mods/Core/LoadFolders.xml", LOAD_FOLDERS)
        write(self.root / "mods/NotAMod/readme.txt", "no About.xml here\n")
        write(self.root / "docs/building.md", "# Building\n\n<!-- generated: table dotnet-projects -->\nold\n<!-- end generated -->\n\nAfter.\n",
              "\r\n")
        write(self.root / "docs/players.md", "# Players\n\nWords of its own.\n")
        write(self.root / "src/Core/Settings.cs", SETTINGS)
        write(self.root / "mods/Core/Languages/English/Keyed/Settings.xml", KEYED)
        write(self.root / "mods/Core/README.md", "# Core\n\n## Settings\n\n<!-- generated: table mod-settings -->\n"
              "<!-- end generated -->\n\nA note of its own.\n\n## For modders\n")
        self.config({"schemaVersion": 1, "run": "python scripts/doc-tables.py --write", "tables": [
            {"doc": "docs/building.md", "kind": "dotnet-projects",
             "options": {"folders": ["src"], "testFolders": ["tests"], "output": "mods/{ModFolder}/{TieInFolder}"}},
            {"doc": "docs/building.md", "kind": "harmony-patches", "options": {"folders": ["src"]}},
            {"doc": "docs/players.md", "kind": "mod-requirements",
             "options": {"game": "rimworld", "folders": ["mods"], "names": {"some.author.thing": "Some Thing"}}},
            {"doc": "mods/Core/README.md", "kind": "mod-settings",
             "options": {"game": "rimworld", "sources": ["src/Core"], "mod": "mods/Core"}}]})

    def config(self, data):
        write(self.root / "config/doc-tables.json", json.dumps(data))

    def run(self, *argv):
        out = io.StringIO()
        code = doc_tables.main(["--root", str(self.root), "--json", *argv], out=out)
        return code, json.loads(out.getvalue())

    def text(self, path):
        return (self.root / path).read_bytes().decode("utf-8")


class Blocks(unittest.TestCase):
    def test_command_docs_uses_the_shared_mechanism(self):
        self.assertIs(command_docs.replace_block, generated_blocks.replace_block)
        self.assertIs(command_docs.write, generated_blocks.write_changed)
        self.assertEqual(command_docs.start("x"), generated_blocks.start("x"))

    def test_replace_keeps_the_rest(self):
        text = "a\n<!-- generated: k -->\nold\n<!-- end generated -->\nb\n"
        self.assertEqual(generated_blocks.replace_block(text, "k", ["new", "lines"]),
                         ("a\n<!-- generated: k -->\nnew\nlines\n<!-- end generated -->\nb\n", True))
        self.assertEqual(generated_blocks.replace_block(text, "other", ["x"]), (text, False))
        self.assertEqual(generated_blocks.keys(text), ["k"])


class HarmonyReader(unittest.TestCase):
    def setUp(self):
        self.found = harmony.read_source(PATCHES, "Patches.cs")
        self.targets = {p.target: p.kinds for p in self.found.patches}

    def test_class_attributes_name_the_target_and_method_names_the_kinds(self):
        self.assertEqual(self.targets["Pawn.Kill"], ("prefix", "postfix"))

    def test_getters_and_marked_methods(self):
        self.assertEqual(self.targets["Pawn.Drafted (getter)"], ("postfix",))

    def test_class_and_method_attributes_combine_and_argument_types_are_ignored(self):
        self.assertEqual(self.targets["Thing.TakeDamage"], ("prefix",))
        self.assertEqual(self.targets["Thing.Destroy"], ("finalizer",))

    def test_constructors(self):
        self.assertEqual(self.targets["Building (constructor)"], ("postfix",))

    def test_target_method_is_by_name(self):
        self.assertEqual(self.targets["by name in TargetMethod"], ("postfix",))

    def test_comments_and_plain_classes_are_not_patches(self):
        self.assertNotIn("Commented.Out", self.targets)
        self.assertEqual(len(self.found.patches), 6)

    def test_an_unknown_form_is_listed_with_its_line(self):
        self.assertEqual(len(self.found.unread), 1)
        unread = self.found.unread[0]
        self.assertEqual((unread.file, unread.line), ("Patches.cs", PATCHES.split("\n").index(
            "    [HarmonyPatch(typeof(Pawn), Names.Tick)]") + 1))
        self.assertIn("Names.Tick", unread.text)

    def test_manual_patch_calls_are_counted_but_not_class_processors(self):
        self.assertEqual(len(self.found.manual), 1)

    def test_uses_harmony(self):
        self.assertTrue(harmony.uses_harmony("using HarmonyLib;\nclass A { }"))
        self.assertFalse(harmony.uses_harmony("// using HarmonyLib;\nclass A { }"))


class Projects(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_reads_properties_references_and_tests(self):
        found = {p.name: p for p in dotnet_projects.read_projects(self.repo.root, ["src"])}
        tests = dotnet_projects.read_projects(self.repo.root, ["tests"])
        self.assertEqual(list(found), ["Core", "TieIn"])
        self.assertEqual(found["TieIn"].project_refs, ["src/Core/Core.csproj"])
        self.assertEqual(found["Core"].references, ["Other"])
        self.assertTrue(found["Core"].harmony)
        self.assertFalse(found["TieIn"].harmony)
        self.assertEqual(dotnet_projects.fill("mods/{ModFolder}/{TieInFolder}", found["TieIn"].properties), "mods/Core/Mods/Thing/")
        self.assertEqual(dotnet_projects.tests_of(found["Core"], tests), ["Core.Tests"])
        self.assertEqual(dotnet_projects.tests_of(found["TieIn"], tests), ["Core.Tests"])
        self.assertIsNone(dotnet_projects.fill("{Missing}/x", {}))


class Command(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_check_fails_then_write_fills_then_check_passes(self):
        code, data = self.repo.run()
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        states = {d["path"]: d["state"] for d in data["data"]["docs"]}
        self.assertEqual(states, {"docs/building.md": "block missing", "docs/players.md": "block missing",
                                  "mods/Core/README.md": "out of date"})
        self.assertEqual(self.repo.text("docs/players.md"), "# Players\n\nWords of its own.\n")
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_OK)
        self.assertEqual(sorted(data["data"]["written"]), ["docs/building.md", "docs/players.md", "mods/Core/README.md"])
        self.assertEqual(self.repo.run()[0], doc_tables.EXIT_OK)

    def test_projects_table_in_place_keeping_line_endings(self):
        self.repo.run("--write")
        text = self.repo.text("docs/building.md")
        self.assertIn("\r\n", text)
        self.assertNotIn("\nold\r\n", text.replace("\r\n", "\n"))
        lines = text.replace("\r\n", "\n").split("\n")
        self.assertIn("| `Core` | `mods/Core/` | none | `Other` | yes | `Core.Tests` |", lines)
        self.assertIn("| `TieIn` | `mods/Core/Mods/Thing/` | `Core` | `Other` | no | `Core.Tests` |", lines)
        self.assertLess(text.index("table dotnet-projects"), text.index("After."))
        self.assertGreater(text.index("table harmony-patches"), text.index("After."))
        self.assertIn("`python scripts/doc-tables.py --write`", text)

    def test_patch_list(self):
        code, data = self.repo.run("--write")
        text = self.repo.text("docs/building.md").replace("\r\n", "\n")
        self.assertIn("| `Core` | 5 | 1 | 1 | 1 |", text)
        self.assertIn("| `Pawn.Kill` | prefix, postfix | `Patches.cs` |", text)
        self.assertIn("- `src/Core/Patches.cs:", text)
        unread = [t for t in data["data"]["tables"] if t["kind"] == "harmony-patches"][0]["found"]["unread"]
        self.assertEqual(len(unread), 1)
        self.assertIn("Harmony attributes not read", [s["heading"] for s in data["report"]["sections"]])

    def test_requirements_through_the_adapter(self):
        self.repo.run("--write")
        text = self.repo.text("docs/players.md")
        self.assertTrue(text.startswith("# Players\n\nWords of its own.\n\n## What each mod needs\n"))
        row = next(line for line in text.split("\n") if line.startswith("| Example Core"))
        cells = [c.strip() for c in row.strip("|").split("|")]
        self.assertEqual(cells[:4], ["Example Core", "`Example.Core`", "Harmony", "Harmony, Some Thing"])  # 1.7's list replaces
        self.assertEqual(cells[4:6], ["`Example.Extra`", "1.6, 1.7"])
        self.assertEqual(cells[6], "`A.One` or `B.Two`, not Some Thing, Some Thing, Some Thing and Harmony")

    def sources(self, mods, **options):
        config = json.loads(self.repo.text("config/doc-tables.json"))
        config["tables"] = [{"doc": "docs/players.md", "kind": "third-party-sources",
                             "options": {"game": "rimworld", "folders": ["mods"], "exclude": ["b."], **options}}]
        self.repo.config(config)
        write(self.repo.root / "config/source-repos.json", json.dumps({"format": 1, "updated": "2026-12-22", "mods": mods}))
        code, data = self.repo.run("--write")
        return code, data, [[c.strip() for c in line.strip("|").split("|")] for line in self.repo.text("docs/players.md").split("\n")
                            if line.startswith("| ")][2:]

    def test_third_party_sources_name_each_state_and_where_to_report(self):
        code, data, rows = self.sources({
            "some.author.thing": {"name": "Some Thing", "workshop_id": "7", "repository": "https://github.com/me/Thing",
                                  "confirmed": "About/About.xml", "licence": "", "issues": True, "updated": "2026-12-01",
                                  "licence_read": {"state": "named", "licence": "CC-BY-NC-SA-4.0", "place": "README.md"}},
            "a.one": {"name": "One", "workshop_id": "8", "candidates": [
                {"repository": "me/Papers", "found": "Workshop page", "note": "documents only: no source code in it"}],
                "notes": {"note": "ask on Discord"}},
            "brrainz.harmony": {"name": "Harmony", "workshop_id": "9", "shipped": 3}})
        self.assertEqual(code, doc_tables.EXIT_OK, data)
        self.assertNotIn("b.two", self.repo.text("docs/players.md").lower())
        by_name = {r[0].split("]")[0].strip("["): r for r in rows}
        self.assertIn("needs it", by_name["Harmony"][2])
        self.assertEqual(by_name["Harmony"][3], "in the mod's own folder")
        self.assertEqual(by_name["Some Thing"][3:7], ["[me/Thing](https://github.com/me/Thing)", "CC-BY-NC-SA-4.0 (README.md)", "2026-12-01",
                                                      "[GitHub issues](https://github.com/me/Thing/issues)"])
        self.assertTrue(by_name["One"][3].startswith("documents only: [me/Papers]"))
        self.assertEqual(by_name["One"][7], "ask on Discord")

    def test_a_tied_mod_not_in_the_source_register_fails(self):
        code, data, _ = self.sources({"a.one": {"name": "One"}}, howToRecord="run the lookup")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertTrue([p for p in data["data"]["problems"] if "some.author.thing" in p and "run the lookup" in p])

    def test_a_game_without_an_adapter_says_so(self):
        config = json.loads(self.repo.text("config/doc-tables.json"))
        config["tables"][2]["options"]["game"] = "project-zomboid"
        self.repo.config(config)
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_OK)
        self.assertIn("No game adapter reads project-zomboid's mod requirements yet", self.repo.text("docs/players.md"))
        self.assertIn("Tables that say they cannot be made", [s["heading"] for s in data["report"]["sections"]])

    def settings_rows(self):
        self.repo.run("--write")
        text = self.repo.text("mods/Core/README.md")
        rows = [line for line in text.split("\n") if line.startswith("| ") and not line.startswith("| ---")]
        return text, [[c.strip() for c in re.split(r"(?<!\\)\|", row.strip())[1:-1]] for row in rows]

    def test_settings_in_window_order_with_labels_defaults_pages_and_sections(self):
        text, rows = self.settings_rows()
        self.assertEqual(rows[0], ["Setting", "What it does", "Default", "Page", "Section"])
        self.assertEqual(rows[1], ["Spread a blast \\| over moments", "Off: one frame. Slow.", "On", "Strikes", "The blast"])
        self.assertEqual(rows[2], ["Time each moment: ... ms", "", "12", "Strikes", "The blast"])
        self.assertEqual(rows[3], ["What shelters", "Overhead mountain.", "Any overhead mountain", "Strikes", "The blast"])
        self.assertEqual(rows[4], ["Metres per cell: ...", "Decide before you start.", "1", "Strikes", "The blast"])
        self.assertEqual(rows[5], ["`Example_SettingMissing`", "", "Off", "After-effects", "More"])
        self.assertEqual(rows[6], ["Coughing", "People with smoke in their lungs cough.", "On", "After-effects", "More"])
        self.assertEqual(len(rows), 7)
        self.assertLess(text.index("end generated"), text.index("A note of its own."))
        self.assertIn("follow): `Example_Remembered`.", text)

    def test_settings_not_read_in_full_are_reported(self):
        code, data = self.repo.run("--write")
        found = [t for t in data["data"]["tables"] if t["kind"] == "mod-settings"][0]["found"]
        self.assertEqual(found["unresolved"], ["`Example_Secret`: its label key `Example_SettingMissing` is in no language file"])
        self.assertIn("Settings not read in full", [s["heading"] for s in data["report"]["sections"]])
        self.assertFalse({s["key"]: s["shown"] for s in found["settings"]}["Example_Remembered"])

    def test_settings_for_a_game_without_an_adapter_say_so(self):
        config = json.loads(self.repo.text("config/doc-tables.json"))
        config["tables"][3]["options"]["game"] = "project-zomboid"
        self.repo.config(config)
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_OK)
        self.assertIn("No game adapter reads project-zomboid's mod settings yet", self.repo.text("mods/Core/README.md"))

    def test_each_mods_settings_are_read_once_a_run(self):
        config = json.loads(self.repo.text("config/doc-tables.json"))
        wanted = {json.dumps(e["options"], sort_keys=True) for e in config["tables"] if e["kind"] == "mod-settings"}
        with mock.patch.object(rimworld_settings, "mod_settings", wraps=rimworld_settings.mod_settings) as reader:
            code, _ = self.repo.run("--write")
            self.repo.run()
        self.assertEqual(code, doc_tables.EXIT_OK)
        self.assertEqual(reader.call_count, 2 * len(wanted))     # once a run for each mod, however many tables show it

    def test_read_settings_keeps_one_read_for_the_same_options(self):
        calls = []
        with mock.patch.object(doc_tables, "settings_reader", return_value=lambda root, options: calls.append(options) or len(calls)):
            cache = {}
            first = doc_tables.read_settings(".", {"game": "rimworld", "mod": "mods/A"}, cache)
            again = doc_tables.read_settings(".", {"mod": "mods/A", "game": "rimworld"}, cache)
            other = doc_tables.read_settings(".", {"game": "rimworld", "mod": "mods/B"}, cache)
            uncached = doc_tables.read_settings(".", {"game": "rimworld", "mod": "mods/A"})
        self.assertEqual((first, again, other, uncached), (1, 1, 2, 3))

    def test_call_names_are_found_near_and_far(self):
        near = "Widgets.CheckboxLabeled ("
        self.assertEqual(rimworld_settings._call_name(near, len(near) - 1), "CheckboxLabeled")
        far = "x = Make<" + "Thing, " * 100 + "Other>("     # the name starts beyond the search's usual reach
        self.assertEqual(rimworld_settings._call_name(far, len(far) - 1), "Make")
        self.assertIsNone(rimworld_settings._call_name("(", 0))

    def test_written_values(self):
        enums = {"Shelter": ["AnyRoof", "ThickRoof"]}
        constants = {"Budget.DefaultMs": "12f", "DefaultMs": "12f", "AnyRoof": "new()"}
        self.assertEqual(rimworld_settings.written("Example.Budget.DefaultMs", enums, constants), "12")
        self.assertEqual(rimworld_settings.written("Shelter.AnyRoof", enums, constants), "AnyRoof")
        self.assertEqual(rimworld_settings.written("Other.AnyRoof", enums, constants), "Other.AnyRoof")
        self.assertEqual(rimworld_settings.written("true", enums), "True")
        self.assertEqual(rimworld_settings.written("0.50f", enums), "0.50")
        self.assertEqual(rimworld_settings.shown_text("A {X}\\n<b>b</b>"), "A ... b")

    def test_config_problems_fail(self):
        self.repo.config({"schemaVersion": 1, "tables": [{"doc": "docs/players.md", "kind": "no-such-kind"},
                                                         {"doc": "docs/gone.md", "kind": "harmony-patches"}]})
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertEqual(len(data["data"]["problems"]), 2)
        self.repo.config({"schemaVersion": 2, "tables": []})
        self.assertEqual(self.repo.run()[0], doc_tables.EXIT_FAILED)

    def listed_in(self, page_text):
        """The settings table with a hand-written guide in its listedIn, the guide holding the text given."""
        config = json.loads(self.repo.text("config/doc-tables.json"))
        config["tables"][3]["options"]["listedIn"] = "docs/guide.md"
        self.repo.config(config)
        write(self.repo.root / "docs/guide.md", page_text, "\r\n")
        return self.repo.run("--write")

    def test_listed_in_fails_for_a_setting_the_page_leaves_out(self):
        guide = ("# Guide\n\n| Setting | Default |\n| --- | --- |\n| **Spread a blast \\| over moments** | On |\n"
                 "| Time each moment | 12 ms |\n| What shelters | Any |\n| Metres per cell | 1 |\n")
        code, data = self.listed_in(guide)
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        found = [t for t in data["data"]["tables"] if t["kind"] == "mod-settings"][0]["found"]
        self.assertEqual(found["unlisted"], [{"page": "docs/guide.md", "setting": "Coughing"}])
        self.assertIn("Settings a page does not list", [s["heading"] for s in data["report"]["sections"]])
        code, data = self.listed_in(guide + "| Coughing | On |\n")
        self.assertEqual(code, doc_tables.EXIT_OK)

    def test_listed_in_a_page_that_is_not_there(self):
        config = json.loads(self.repo.text("config/doc-tables.json"))
        config["tables"][3]["options"]["listedIn"] = ["docs/gone.md"]
        self.repo.config(config)
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        found = [t for t in data["data"]["tables"] if t["kind"] == "mod-settings"][0]["found"]
        self.assertEqual(found["unlisted"], [{"page": "docs/gone.md", "setting": None}])

    def test_names_setting_by_its_words_its_parts_and_grouped_cells(self):
        page = doc_tables._page_words("| D'thorga sounds volume | 100% |\n| Take up to 40 ms a moment while it is white | On |\n"
                                      "| Tox gas: injures the eyes / can swell the throat | On |\n| Far means more than this many cells |")
        self.assertTrue(doc_tables.names_setting("D'thorga sounds volume: ...%", page))
        self.assertTrue(doc_tables.names_setting("Take up to ... ms a moment while it is white", page))
        self.assertTrue(doc_tables.names_setting("Tox gas: can swell the throat", page))
        self.assertTrue(doc_tables.names_setting("Far means more than ... cells away", page))
        self.assertFalse(doc_tables.names_setting("Tox gas: burns the skin", page))
        self.assertFalse(doc_tables.names_setting("Sound", page))  # whole words only: "sounds" is not "sound"
        self.assertFalse(doc_tables.names_setting("Volume: ...", doc_tables._page_words("| Loudness |")))



class FakeGame:
    """A game's mod-list adapter as the game-version table reads it: a name, a version and the game's own content."""

    def __init__(self, version):
        self.name, self.version = "RimWorld", version

    def game_version(self):
        return self.version[:3]

    def game_build(self):
        return self.version

    def installed(self):
        from phobos_modkit.mod_list import Mod
        return [Mod("ludeon.rimworld", "Core", "game"), Mod("Ludeon.RimWorld.Royalty", "Ludeon.RimWorld.Royalty", "game",
                                                            folder="C:/RimWorld/Data/Royalty"),
                Mod("some.author.thing", "Some Thing", "workshop")]


class GameVersion(unittest.TestCase):
    """1.189.0: the game installed on this PC, in a table marked advisory, which a game update makes stale without failing."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Repo(self.temp.name)
        config = json.loads(self.repo.text("config/doc-tables.json"))
        config["tables"].append({"doc": "docs/players.md", "kind": "game-version", "advisory": True, "options": {"game": "rimworld"}})
        self.repo.config(config)
        self.game = FakeGame("1.7.5028 rev893")
        self.reader = mock.patch.object(doc_tables, "game_reader", lambda game, environ=None: self.game)
        self.reader.start()

    def tearDown(self):
        self.reader.stop()
        self.temp.cleanup()

    def test_writes_the_version_and_the_games_own_content(self):
        self.assertEqual(self.repo.run("--write")[0], doc_tables.EXIT_OK)
        text = self.repo.text("docs/players.md")
        self.assertIn("## The game installed\n", text)
        self.assertIn("| RimWorld | 1.7.5028 rev893 | Core, Royalty |", text)
        self.assertNotIn("Some Thing |", text.split("table game-version")[1])

    def test_a_game_update_is_noted_never_failed(self):
        self.repo.run("--write")
        self.game.version = "1.7.5100 rev900"
        code, data = self.repo.run()
        self.assertEqual(code, doc_tables.EXIT_OK)
        self.assertEqual({d["path"]: d["state"] for d in data["data"]["docs"]}["docs/players.md"], "out of date (advisory)")
        self.assertIn("Advisory tables out of date (never a failure)", [s["heading"] for s in data["report"]["sections"]])
        out = io.StringIO()
        self.assertEqual(doc_tables.main(["--root", str(self.repo.root), "--advisory"], out=out), doc_tables.EXIT_FAILED)
        self.assertEqual(len(out.getvalue().splitlines()), 1)
        self.assertIn("docs/players.md: game-version is out of date", out.getvalue())
        self.repo.run("--write")
        self.assertIn("| RimWorld | 1.7.5100 rev900 |", self.repo.text("docs/players.md"))
        out = io.StringIO()
        self.assertEqual(doc_tables.main(["--root", str(self.repo.root), "--advisory"], out=out), doc_tables.EXIT_OK)
        self.assertEqual(out.getvalue(), "")

    def test_a_stale_table_not_advisory_still_fails_beside_an_advisory_one(self):
        self.repo.run("--write")
        self.game.version = "1.7.5100 rev900"
        building = self.repo.text("docs/building.md").replace("| `Core` |", "| `Kore` |", 1)
        (self.repo.root / "docs/building.md").write_bytes(building.encode("utf-8"))
        self.assertEqual(self.repo.run()[0], doc_tables.EXIT_FAILED)

    def test_without_the_game_the_table_is_kept_as_written(self):
        self.repo.run("--write")
        written = self.repo.text("docs/players.md")
        self.game.version = ""
        self.assertEqual(self.repo.run()[0], doc_tables.EXIT_OK)
        self.repo.run("--write")
        self.assertEqual(self.repo.text("docs/players.md"), written)

    def test_the_advisory_check_builds_only_the_advisory_tables(self):
        self.repo.run("--write")
        built = []
        real = doc_tables.BUILDERS["dotnet-projects"]
        with mock.patch.dict(doc_tables.BUILDERS, {"dotnet-projects": lambda *a: built.append(1) or real(*a)}):
            doc_tables.main(["--root", str(self.repo.root), "--advisory"], out=io.StringIO())
        self.assertEqual(built, [])

    def test_the_rimworld_adapter_reads_the_whole_build(self):
        from phobos_modkit.games.rimworld.mod_list import adapter
        game = Path(self.temp.name) / "game"
        write(game / "Version.txt", "1.7.5028 rev893\n")
        found = adapter({})
        found.game_folder = game
        self.assertEqual(found.game_build(), "1.7.5028 rev893")
        found.game_folder = Path(self.temp.name) / "nowhere"
        self.assertEqual(found.game_build(), "")

    def test_without_the_game_a_table_never_written_is_a_problem(self):
        self.game.version = ""
        code, data = self.repo.run("--write")
        self.assertEqual(code, doc_tables.EXIT_FAILED)
        self.assertTrue(any("is not found on this PC" in p for p in data["data"]["problems"]))


if __name__ == "__main__":
    unittest.main()
