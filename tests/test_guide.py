"""The in-game guide (1.265.0): a player guide's pages read into sections and blocks, owned by the mod their index row names, the
covers lines, the checks, RimWorld's renderer, the guide riding with the welcome files, and the guide command.

Every page, index and product here is written by hand; nothing is a real mod's."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

import support  # noqa: F401
from phobos_modkit import guide_cli
from phobos_modkit.games import publish_adapters
from phobos_modkit.games.rimworld import guide as rimworld
from phobos_modkit.guide import coverage, pages
from phobos_modkit.steam.publish import welcome_files
from phobos_modkit.steam.publish.project import Project, PublishError

PRODUCTS = [
    {"id": "example-kitchen", "kind": "mod", "names": ["Example Kitchen"], "folder": "Kitchen", "changelog": "mods/Kitchen/CHANGELOG.md"},
    {"id": "example-garden", "kind": "mod", "names": ["Example Garden", "Old Garden"], "folder": "Garden",
     "changelog": "mods/Garden/CHANGELOG.md"},
]

INDEX = """# The guide

Start here.

| Chapter | Mod or area | What it covers |
| --- | --- | --- |
| [Getting going](start.md) | Every mod | Installing |
| [Kettles](kettles.md) | Example Kitchen, with Example Garden | Boiling water |
| [Beds](beds.md) | Example Garden | Growing things |
"""

KETTLES = """# Kettles and stoves

**A kettle boils water.** It whistles. [Back to the guide](README.md).

![A kettle on a stove](banners/kettles.png)

<!-- guide covers: ExampleKettle, ExampleKettle_* -->
<!-- guide covers: ExampleStove at the-stove -->
<!-- generated: table kettle-sizes -->

## Read this first (gotchas)

- **Fill it first.** An empty kettle
  burns dry.
  - Even a *little* water helps.
- A stove needs [fuel](beds.md#what-to-plant).

## The stove

1. Build a stove.
2. Light it, see [the stove](#the-stove).

| Kettle | Size | Note |
| --- | --- | --- |
| **Small** | 1 L | |
| Large \\| tall | 3 L | see [the code](../../src/Kettle.cs) |

```mermaid
flowchart LR
    A --> B
```

<a id="old-stove"></a>
## The stove

A second heading of the same words, and `code` taken plainly. Read [the kettle][kettle].

[kettle]: kettles.md#read-this-first-gotchas
"""

BEDS = """# Garden beds

Beds grow food.

## What to plant

- Beans.
"""


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.write("config/products.json", json.dumps({"schemaVersion": 1, "products": PRODUCTS}))
        self.write("config/guide.json", json.dumps({"schemaVersion": 1, "folder": "docs/guide", "exclude": ["README.md", "start.md"],
                                                    "web": "https://example.com/repo/blob/main"}))
        self.write("docs/guide/README.md", INDEX)
        self.write("docs/guide/start.md", "# Getting going\n\nInstall it.\n")
        self.write("docs/guide/kettles.md", KETTLES)
        self.write("docs/guide/beds.md", BEDS)
        (self.root / "docs/guide/banners").mkdir(parents=True)
        (self.root / "docs/guide/banners/kettles.png").write_bytes(b"\x89PNG not really")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def read(self):
        return {p.name: p for p in pages.read(self.root)}


class Reading(Fixture):
    def test_pages_owners_order_and_exclusions(self):
        found = pages.read(self.root)
        self.assertEqual([(p.name, p.owner, p.order) for p in found],
                         [("kettles", "example-kitchen", 2), ("beds", "example-garden", 3)])
        kettles = found[0]
        self.assertEqual(kettles.title, "Kettles and stoves")
        self.assertEqual(kettles.owner_name, "Example Kitchen")
        self.assertTrue(kettles.lead.startswith(pages.BOLD_OPEN + "A kettle boils water." + pages.BOLD_CLOSE))
        self.assertEqual(len(kettles.revision), 10)

    def test_sections_anchors_and_repeated_headings(self):
        kettles = self.read()["kettles"]
        self.assertEqual([(s.heading, s.anchor, s.level) for s in kettles.sections],
                         [("", "", 1), ("Read this first (gotchas)", "read-this-first-gotchas", 2), ("The stove", "the-stove", 2),
                          ("The stove", "the-stove-1", 2)])
        self.assertEqual(kettles.sections[3].aliases, ["old-stove"])
        self.assertIn("old-stove", kettles.anchors())

    def test_blocks_lists_tables_pictures_code(self):
        kettles = self.read()["kettles"]
        top, gotchas, stove, again = kettles.sections
        self.assertEqual([b.kind for b in top.blocks], ["text", "picture"])
        self.assertEqual(top.blocks[1].picture, "docs/guide/banners/kettles.png")
        self.assertEqual(top.blocks[0].links[0].page, "")
        self.assertEqual(top.blocks[0].links[0].url, "https://example.com/repo/blob/main/docs/guide/README.md")
        bullets = gotchas.blocks[0]
        self.assertEqual([(i.text, i.depth) for i in bullets.items],
                         [(pages.BOLD_OPEN + "Fill it first." + pages.BOLD_CLOSE + " An empty kettle burns dry.", 0),
                          ("Even a little water helps.", 1), ("A stove needs fuel.", 0)])
        self.assertEqual(bullets.links[0].as_data(), {"label": "fuel", "page": "beds", "section": "what-to-plant"})
        self.assertEqual([b.kind for b in stove.blocks], ["numbered", "table"])
        self.assertEqual(stove.blocks[0].links[0].as_data(), {"label": "the stove", "section": "the-stove"})
        table = stove.blocks[1]
        self.assertEqual(table.header, ["Kettle", "Size", "Note"])
        self.assertEqual(table.rows, [[pages.BOLD_OPEN + "Small" + pages.BOLD_CLOSE, "1 L", ""],
                                      ["Large | tall", "3 L", "see the code"]])
        self.assertEqual(table.links[0].url, "https://example.com/repo/blob/main/src/Kettle.cs")
        self.assertEqual([b.kind for b in again.blocks], ["text"])          # the mermaid diagram is left out
        self.assertIn("and code taken plainly", again.blocks[0].text)
        self.assertEqual(again.blocks[0].links[0].as_data(), {"label": "the kettle", "page": "kettles",
                                                             "section": "read-this-first-gotchas"})

    def test_a_column_of_pictures_alone_becomes_each_rows_picture(self):
        self.write("docs/guide/beds.md", "# Beds\n\n## All\n\n| Picture | Bed | Use |\n| --- | --- | --- |\n"
                   '| <img src="../../a.png" width="48" alt=""> | **Low** | Herbs |\n| | High | |\n\n'
                   "| Bed | Look |\n| --- | --- |\n| Low | ![Rows of herbs](../../a.png) |\n")
        first, second = self.read()["beds"].sections[-1].blocks
        self.assertEqual(first.header, ["Bed", "Use"])
        self.assertEqual(first.rows, [[pages.BOLD_OPEN + "Low" + pages.BOLD_CLOSE, "Herbs"], ["High", ""]])
        self.assertEqual(first.row_pictures, ["a.png", ""])
        self.assertEqual(second.rows, [["Low", "Rows of herbs"]])    # a picture with words keeps its column
        self.assertEqual(second.row_pictures, [])
        self.assertIn("rowPictures", first.as_data())
        self.assertNotIn("rowPictures", second.as_data())

    def test_only_the_first_column_of_pictures_is_shown_and_none_from_the_web(self):
        self.write("docs/guide/beds.md", "# Beds\n\n| A | Bed | B |\n| --- | --- | --- |\n"
                   "| ![](one.png) | Low | ![](two.png) |\n| ![](https://example.com/three.png) | High | ![](two.png) |\n")
        page = self.read()["beds"]
        table = page.sections[0].blocks[0]
        self.assertEqual((table.header, table.rows), (["Bed"], [["Low"], ["High"]]))
        self.assertEqual(table.row_pictures, ["docs/guide/one.png", ""])
        self.assertEqual((page.pictures(), page.row_pictures()), ([], ["docs/guide/one.png"]))
        self.assertTrue(any("one.png is missing" in f for f in pages.problems(self.root)))

    def test_covers_open_at_their_section_or_the_first_look(self):
        kettles = self.read()["kettles"]
        self.assertEqual([(c.names, c.section) for c in kettles.covers],
                         [(("ExampleKettle", "ExampleKettle_*"), "read-this-first-gotchas"), (("ExampleStove",), "the-stove")])
        self.assertEqual(self.read()["beds"].covers, [])

    def test_no_config_is_no_guide(self):
        (self.root / "config/guide.json").unlink()
        self.assertEqual(pages.read(self.root), [])

    def test_page_missing_from_the_index_is_refused(self):
        self.write("docs/guide/lamps.md", "# Lamps\n")
        with self.assertRaisesRegex(pages.GuideError, "lamps.md: its index"):
            pages.read(self.root)

    def test_covers_line_naming_no_heading_is_refused(self):
        self.write("docs/guide/beds.md", BEDS + "\n<!-- guide covers: ExampleBed at weeding -->\n")
        with self.assertRaisesRegex(pages.GuideError, "#weeding"):
            pages.read(self.root)

    def test_owner_no_product_is_called_is_refused(self):
        self.write("docs/guide/README.md", INDEX.replace("| Example Garden | Growing", "| Somebody Else | Growing"))
        with self.assertRaisesRegex(pages.GuideError, "beds.md: no product"):
            pages.read(self.root)

    def test_problems_name_a_missing_picture_and_a_broken_section(self):
        self.assertEqual(pages.problems(self.root), [])
        (self.root / "docs/guide/banners/kettles.png").unlink()
        self.write("docs/guide/beds.md", BEDS + "\nSee [kettles](kettles.md#nowhere).\n")
        found = pages.problems(self.root)
        self.assertTrue(any("kettles.png is missing" in f for f in found))
        self.assertTrue(any("#nowhere" in f for f in found))


class Rendering(Fixture):
    def test_guide_files_for_one_product(self):
        found = pages.read(self.root)
        files = rimworld.guide_files("example-kitchen", found, self.root, "docs/guide")
        self.assertEqual(sorted(files), [rimworld.GUIDE_FILE, "Textures/PhobosGuide/banners/kettles.png"])
        tree = ET.fromstring(files[rimworld.GUIDE_FILE])
        page = tree.find(rimworld.GUIDE_TYPE)
        self.assertEqual(page.findtext("defName"), "PhobosGuide_kettles")
        self.assertEqual(page.findtext("label"), "Kettles and stoves")
        self.assertTrue(page.findtext("description").startswith("<b>A kettle boils water.</b>"))
        self.assertEqual([li.findtext("section") for li in page.find("covers")], ["read-this-first-gotchas", "the-stove"])
        picture = page.find("sections/li/blocks/li[kind='Picture']")
        self.assertEqual(picture.findtext("picture"), "PhobosGuide/banners/kettles")
        rows = page.findall(".//li[kind='Table']/rows/li")
        self.assertEqual([c.text for c in rows[0].find("cells")], ["<b>Small</b>", "1 L", None])   # the empty cell stays
        fuel = next(li for li in page.iter("li") if li.findtext("label") == "fuel")
        self.assertEqual((fuel.findtext("page"), fuel.findtext("mod")), ("beds", "Example Garden"))
        self.assertEqual(rimworld.guide_files("example-garden", found, self.root, "docs/guide").keys(), {rimworld.GUIDE_FILE})
        self.assertEqual(rimworld.guide_files("nobody", found, self.root, "docs/guide"), {})

    def test_a_rows_picture_is_a_mods_own_texture_by_name_and_any_other_is_shipped(self):
        self.write("docs/guide/kettles.md", "# Kettles\n\n| | Part |\n| --- | --- |\n"
                   '| <img src="../../mods/Garden/Common/Textures/Example/Lid.png" alt=""> | Lid |\n'
                   '| <img src="banners/kettles.png" alt=""> | Spout |\n| | Handle |\n')
        self.write("mods/Garden/Common/Textures/Example/Lid.png", "not really a picture")
        files = rimworld.guide_files("example-kitchen", pages.read(self.root), self.root, "docs/guide")
        self.assertEqual(sorted(files), [rimworld.GUIDE_FILE, "Textures/PhobosGuide/banners/kettles.png"])
        rows = ET.fromstring(files[rimworld.GUIDE_FILE]).findall(".//li[kind='Table']/rows/li")
        self.assertEqual([r.findtext("picture") for r in rows], ["Example/Lid", "PhobosGuide/banners/kettles", None])
        self.assertEqual([[c.text for c in r.find("cells")] for r in rows], [["Lid"], ["Spout"], ["Handle"]])

    def test_same_input_same_bytes(self):
        found = pages.read(self.root)
        self.assertEqual(rimworld.guide_files("example-kitchen", found, self.root, "docs/guide"),
                         rimworld.guide_files("example-kitchen", pages.read(self.root), self.root, "docs/guide"))


class WithTheWelcomeFiles(Fixture):
    def setUp(self):
        super().setUp()
        for mod in ("Kitchen", "Garden"):
            self.write(f"mods/{mod}/About/About.xml", "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<ModMetaData>\n"
                       f"  <packageId>Example.{mod}</packageId>\n  <name>Example {mod}</name>\n  <modVersion>0.1.0</modVersion>\n"
                       "</ModMetaData>\n")
            self.write(f"mods/{mod}/CHANGELOG.md", "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-12-01 - Draft\n\n"
                       "### Added\n\n- **Something new.**\n\n### Save compatibility\n\n- Safe both ways.\n")
        self.write("config/workshop-publishing.json", json.dumps({
            "appId": "294100", "layout": {"welcome": True},
            "mods": {m: {"itemId": None, "requires": [], "hold": None} for m in ("Kitchen", "Garden")}}))

    def project(self):
        return Project.load(self.root, publish_adapters(), cache_folder=Path(self.tmp.name) / "cache")

    def test_generated_carries_the_mods_own_pages(self):
        files = welcome_files.generated(self.project(), "Kitchen")
        self.assertIn(rimworld.GUIDE_FILE, files)
        self.assertIn(b"PhobosGuide_kettles", files[rimworld.GUIDE_FILE])
        self.assertNotIn(b"PhobosGuide_beds", files[rimworld.GUIDE_FILE])

    def test_a_broken_guide_stops_the_files(self):
        self.write("docs/guide/lamps.md", "# Lamps\n")
        with self.assertRaisesRegex(PublishError, "in-game guide could not be made"):
            welcome_files.generated(self.project(), "Kitchen")

    def test_no_config_no_guide_files(self):
        (self.root / "config/guide.json").unlink()
        self.assertNotIn(rimworld.GUIDE_FILE, welcome_files.generated(self.project(), "Kitchen"))

    def test_the_welcome_bundle_leaves_the_guide_out(self):
        # 1.265.1: the welcome module named the guide, and the one-file welcome tool could no longer be bundled (an import loop
        # through products, changes and installs). The guide's renderer is named in the game's workshop.json instead.
        from phobos_modkit import bundle
        made = bundle.bundle(Path(__file__).resolve().parents[1] / "bundles" / "dthorga-welcome.py")
        self.assertNotIn("phobos_modkit.guide", made.text)


class Command(Fixture):
    def run_guide(self, *args):
        out = io.StringIO()
        code = guide_cli.main([*args, "--root", str(self.root), "--no-redact"], out)
        return code, out.getvalue()

    def test_list_show_and_check(self):
        code, text = self.run_guide("list")
        self.assertEqual(code, 0)
        self.assertIn("2 pages, 2 covers lines", text)
        self.assertIn("1 pages cover nothing yet", text)
        code, text = self.run_guide("show", "kettles")
        self.assertEqual(code, 0)
        self.assertIn("the-stove-1", text)
        self.assertEqual(self.run_guide("check")[0], 0)
        (self.root / "docs/guide/banners/kettles.png").unlink()
        code, text = self.run_guide("check")
        self.assertEqual(code, 1)
        self.assertIn("kettles.png is missing", text)

    def test_json_and_unknown_page(self):
        code, text = self.run_guide("list", "--json")
        self.assertEqual(code, 0)
        self.assertEqual([p["name"] for p in json.loads(text)["data"]["pages"]], ["kettles", "beds"])
        self.assertEqual(self.run_guide("show", "nowhere")[0], 2)


class Coverage(Fixture):
    """1.380.0: the things a player meets against the covers lines, and the pages older than what they tell about."""

    ABOUT = "<ModMetaData><packageId>example.kitchen</packageId><supportedVersions><li>1.7</li></supportedVersions></ModMetaData>"
    DEFS = """<Defs>
  <ThingDef Name="Base" Abstract="True"><category>Building</category></ThingDef>
  <ThingDef ParentName="Base"><defName>ExampleKettle</defName><label>kettle</label></ThingDef>
  <ThingDef ParentName="Base"><defName>ExampleToaster</defName><label>toaster</label></ThingDef>
  <ThingDef><defName>ExampleSteam</defName><label>steam</label><category>Mote</category></ThingDef>
  <ThingDef ParentName="Base"><defName>ExampleTestRig</defName><label>test rig</label></ThingDef>
  <ResearchProjectDef><defName>ExampleBoiling</defName><label>boiling</label></ResearchProjectDef>
  <Vehicles.VehicleDef><defName>ExampleTeaVan</defName><label>tea van</label></Vehicles.VehicleDef>
</Defs>"""

    def setUp(self):
        super().setUp()
        self.write("mods/Kitchen/About/About.xml", self.ABOUT)
        self.write("mods/Kitchen/Defs/Things.xml", self.DEFS)
        self.write("src/Kitchen/Window_Kettle.cs", 'protected override string GuideName => "kettle-window";')
        self.configure()

    def configure(self, **more):
        data = json.loads((self.root / "config/guide.json").read_text(encoding="utf-8"))
        data["coverage"] = {"game": "rimworld", "mods": "mods/*", "leaveOut": {"ExampleTestRig": "a test stand"},
                            "windows": {"files": "src/**/*.cs", "name": 'GuideName => "([^"]+)"'}}
        data.update(more)
        self.write("config/guide.json", json.dumps(data))

    def ask(self, *args):
        out = io.StringIO()
        code = guide_cli.main([*args, "--root", str(self.root), "--no-redact", "--no-game", "--json"], out)
        return code, json.loads(out.getvalue())["data"]

    def test_coverage_names_what_has_no_page(self):
        code, data = self.ask("coverage")
        self.assertEqual(code, 1)
        self.assertEqual({(m["kind"], m["name"]) for m in data["missing"]},
                         {("building", "ExampleToaster"), ("research", "ExampleBoiling"), ("vehicle", "ExampleTeaVan"),
                          ("window", "window kettle-window")})
        self.assertEqual((data["covered"], data["leftOut"]), (1, 1))
        self.assertIn({"page": "kettles", "name": "ExampleStove"}, data["unknown"])

    def test_coverage_whole(self):
        page = self.root / "docs/guide/beds.md"
        page.write_text(page.read_text(encoding="utf-8")
                        + "\n<!-- guide covers: ExampleToaster, ExampleTeaVan, ExampleBoiling, window kettle-window -->\n", encoding="utf-8")
        code, data = self.ask("coverage")
        self.assertEqual((code, data["missing"], data["faults"]), (0, [], []))

    def test_a_row_that_leaves_out_nothing_fails(self):
        thing = coverage.Thing("ExampleKettle", "kettle", "building", "Kitchen", "a.xml")
        page = pages.read(self.root)[0]
        result = coverage.judge([page], [thing], {"ExampleKettle": "why", "ExampleGone": "why", "ExampleKettl*": " "})
        self.assertEqual(len(result.faults), 3)

    def test_without_the_game_a_row_may_name_a_thing_it_could_not_tell(self):
        # phobos-rimworld's check on GitHub, 31 Dec 2026: a test stand whose parent the game defines was "called nothing of ours" there.
        page = pages.read(self.root)[0]
        faults = lambda **more: coverage.judge([page], [], {"ExampleTestRig_*": "a test stand"}, {"ExampleTestRig_Small"}, **more).faults
        self.assertEqual((len(faults()), faults(partial=True)), (1, []))
        self.assertEqual(len(coverage.judge([page], [], {"ExampleGone": "why"}, {"ExampleTestRig_Small"}, partial=True).faults), 1)

    def test_a_bracket_in_a_covers_line_is_a_plain_letter(self):
        self.assertFalse(coverage.matches("Example[AB]", "ExampleA"))
        self.assertTrue(coverage.matches("Example_*", "Example_Large"))

    def test_without_the_coverage_key(self):
        self.configure(coverage=None)
        self.assertEqual(guide_cli.main(["coverage", "--root", str(self.root)], io.StringIO()), 1)

    def test_stale_counts_from_the_pages_own_last_change(self):
        found = pages.read(self.root)
        wanted = {"kettles": {"src/Kettles", "mods/*/Defs/Kettle*.xml"}, "beds": {"src/Beds"}}
        commit = lambda n, day: coverage.Commit(str(n), day, f"change {n}")
        commits = [(commit(5, "2026-12-05"), ["src/Kettles/Boil.cs"]), (commit(4, "2026-12-04"), ["mods/A/Defs/KettleBig.xml", "x"]),
                   (commit(3, "2026-12-03"), ["src/Kettlesmith.cs"]), (commit(2, "2026-12-02"), ["docs/guide/kettles.md", "src/Kettles/Boil.cs"]),
                   (commit(1, "2026-12-01"), ["src/Beds/a.cs", "docs/guide/beds.md"])]
        late = coverage.stale(found, wanted, commits, {})
        self.assertEqual([(s.page, s.since, [c.hash for c in s.commits]) for s in late], [("kettles", "2026-12-02", ["5", "4"])])
        late = coverage.stale(found, wanted, commits, {"kettles": "2026-12-04"})
        self.assertEqual([(s.since, len(s.commits)) for s in late], [("2026-12-04", 1)])

    def test_a_sweep_over_the_pages_does_not_bring_one_up_to_date(self):
        four = [pages.Page(n, f"docs/guide/{n}.md", n, "", "k", "Kitchen", 1, [], [], "r") for n in "abcd"]
        commit = lambda n: coverage.Commit(str(n), f"2026-12-0{n}", "words")
        commits = [(commit(3), [p.file for p in four[:3]]), (commit(2), ["src/a.cs"]), (commit(1), ["docs/guide/a.md"])]
        late = coverage.stale(four, {p.name: {"src/a.cs"} if p.name == "a" else set() for p in four}, commits, {})
        self.assertEqual([(s.page, s.since) for s in late], [("a", "2026-12-01")])

    def test_stale_reads_a_repositorys_history(self):
        def git(*words):
            subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.com", "-c", "core.fsmonitor=false",
                            "-C", str(self.root), *words], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "Everything")
        self.write("mods/Kitchen/Defs/Things.xml", self.DEFS + "\n")
        git("add", ".")
        git("commit", "-qm", "A better kettle")
        code, data = self.ask("stale")
        self.assertEqual(code, 0)
        self.assertEqual([(p["page"], [c["subject"] for c in p["commits"]]) for p in data["pages"]], [("kettles", ["A better kettle"])])
        self.assertEqual(data["unwatched"], ["beds"])

    def test_stale_refuses_a_page_or_path_that_is_not_there(self):
        self.configure(code={"nowhere": ["src"], "beds": ["src/Gone"]}, readAgain={"beds": "yesterday"})
        faults = coverage.check_config(pages.load_config(self.root).raw, pages.read(self.root), self.root)
        self.assertEqual(len(faults), 3)


if __name__ == "__main__":
    unittest.main()
