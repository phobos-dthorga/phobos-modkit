"""The welcome kit (1.244.0): a changelog as in-game news pages, a Workshop page's What it does list as card features, RimWorld's
renderer, steam-publish's upload history and back-fill, the candidate's generated files, and rimworld-welcome.

Changelogs, pages, receipts and mods are written by hand here; nothing is a real mod's."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import support  # noqa: F401
from phobos_modkit.games import publish_adapters
from phobos_modkit.games.rimworld import welcome as rimworld
from phobos_modkit.games.rimworld import welcome_cli
from phobos_modkit.steam.publish import notes, stage, welcome_files
from phobos_modkit.steam.publish.project import Project, PublishError
from phobos_modkit.welcome import features, news

CHANGELOG = """# Example changelog

Free text before the log.

## [Unreleased]

## [0.4.0] - 2026-12-04 - Draft

No setting is new or changed.

### Added

- **A kettle can be heard**: it whistles when the water boils,
  as kettles do.
- **The stove's rule** (for modders): StoveRule.Heat is public.

### Save compatibility

- Safe both ways. Nothing new is saved.

### For modders

- KettleDef gains a whistle field.

## [0.3.0] - 2026-12-03 - Draft

### Fixed

- **The kettle no longer floats**, and see [the guide](https://example.com/guide) for why.

### Save compatibility

- Safe both ways. Nothing new is saved.

## [0.2.0] - 2026-12-02 - Released

### Changed

- Kettles cost less steel.

## [0.1.0] - 2026-12-01 - Released

### Added

- **Kettles**: a kettle for the kitchen.
"""

KEEP_A_CHANGELOG = """# Changelog

## [Unreleased]

## [1.1.0] - 2026-11-02

### Added

- **Teapots**, with `TeapotDef`.

## [1.0.0] - 2026-11-01

### Added

- First release.
"""

PAGE = """[h1]Example[/h1]
[h2]Read this first (gotchas)[/h2]
[list]
[*][b]Not a feature:[/b] a gotcha.
[/list]
[h2]What it does[/h2]
Kettles for the kitchen.
[img]https://example.com/kettle.png[/img]
[list]
[*][b]Kettles:[/b] boil water, see [url=https://example.com]the guide[/url].
[*]A plain bullet with no bold lead
[/list]
[h3]In the kitchen[/h3]
[list]
[*][b]Stoves[/b] heat a room.
[/list]
[h2]Requirements[/h2]
[list]
[*][b]Harmony[/b]
[/list]
"""

ABOUT = """<?xml version="1.0" encoding="utf-8"?>
<ModMetaData>
  <packageId>Example.{mod}</packageId>
  <name>Example {mod}</name>
  <modVersion>{version}</modVersion>
</ModMetaData>
"""


class News(unittest.TestCase):
    def test_entries_join_wrapped_lines_and_keep_opening(self):
        found = news.entries(CHANGELOG)
        self.assertEqual([e.version for e in found], ["0.4.0", "0.3.0", "0.2.0", "0.1.0"])
        added = dict(found[0].sections)["Added"]
        self.assertEqual(added[0], "**A kettle can be heard**: it whistles when the water boils, as kettles do.")
        self.assertEqual(found[0].opening, ("No setting is new or changed.",))
        self.assertIn("the guide for why", dict(found[1].sections)["Fixed"][0])

    def test_added_since_a_day_leaves_out_what_is_for_modders(self):
        self.assertEqual(news.added_since(CHANGELOG, "2026-12-03"),
                         [("0.4.0", "**A kettle can be heard**: it whistles when the water boils, as kettles do.")])
        self.assertEqual(news.added_since(CHANGELOG, "2026-12-04"), [])
        self.assertEqual([v for v, _ in news.added_since(CHANGELOG, "2026-11-30")], ["0.4.0", "0.1.0"])

    def test_keep_a_changelog_reads_as_it_is(self):
        pages = news.pages(KEEP_A_CHANGELOG)
        self.assertEqual([p.version for p in pages], ["1.0.0", "1.1.0"])
        self.assertTrue(all(p.major for p in pages))
        self.assertEqual(pages[-1].sections, [("Added", ["**Teapots**, with TeapotDef."])])
        self.assertEqual(pages[-1].headline, "Teapots")

    def test_bad_heading_is_refused(self):
        with self.assertRaises(news.NewsError):
            news.entries("## [Unreleased]\n\n## Version one\n")
        with self.assertRaises(news.NewsError):
            news.entries("## [1.0.0] - 2026-11-01\n\n- a\n\n## [1.0.0] - 2026-11-02\n\n- b\n")

    def test_pages_follow_uploads_as_steam_change_notes_do(self):
        uploads = [{"version": "0.1.0", "date": "2026-12-01", "news": "archive"}, {"version": "0.3.0", "date": "2026-12-03"}]
        pages = news.pages(CHANGELOG, uploads, "0.4.0")
        self.assertEqual([(p.version, p.versions, p.major, p.pending) for p in pages],
                         [("0.1.0", ["0.1.0"], False, False), ("0.3.0", ["0.3.0", "0.2.0"], True, False),
                          ("0.4.0", ["0.4.0"], True, True)])
        self.assertEqual(pages[1].date, "2026-12-03")

    def test_first_upload_carries_its_own_version_alone(self):
        pages = news.pages(CHANGELOG, [{"version": "0.3.0"}], "0.3.0")
        self.assertEqual([p.versions for p in pages], [["0.3.0"]])

    def test_merge_order_dedupe_quiet_and_modders(self):
        page = news.pages(CHANGELOG, [{"version": "0.2.0"}], "0.4.0")[-1]
        self.assertEqual(page.versions, ["0.4.0", "0.3.0"])
        self.assertEqual([h for h, _ in page.sections], ["Added", "Fixed", "Save compatibility"])
        self.assertEqual(dict(page.sections)["Save compatibility"], ["Safe both ways. Nothing new is saved."])
        self.assertEqual(page.opening, [])
        self.assertEqual(dict(page.modders), {"Added": ["**The stove's rule** (for modders): StoveRule.Heat is public."],
                                              "For modders": ["KettleDef gains a whistle field."]})
        self.assertEqual(page.headline, "A kettle can be heard")

    def test_opening_keeps_only_each_mods_newest_needs(self):
        # 1.256.4, the owner's choice of 15 Dec 2026 ("Leave openings out of News"): openings are written for the maintainers (who
        # asked, when, the design), so a page keeps only the newest "Needs" sentence of each mod, bold read through. 1.256.3 had
        # still shown eight lines on a page of eight versions, each "No setting is new or changed. Needs <mod> <version>.".
        text = "\n".join([
            "# Changelog", "",
            "## [0.4.0] - 2026-12-16 - Draft", "",
            "The owner's answers to the bug hunt's questions. Design: docs/kettle.md.", "",
            "### Fixed", "", "- **The handle stays cool.**", "",
            "## [0.3.0] - 2026-12-15 - Draft", "",
            "**Needs Kettle Framework 0.9.0: install both together.** No setting is new or changed.", "",
            "### Fixed", "", "- **The lid stays on.**", "",
            "## [0.2.0] - 2026-12-14 - Draft", "",
            "No setting is new or changed. Needs Kettle Framework 0.8.0. Needs Stove 1.2.0. Fixes from a tidy-up.", "",
            "### Fixed", "", "- **The spout pours.**", "",
            "## [0.1.0] - 2026-12-13 - Draft", "",
            "Needs Kettle Framework 0.7.0 and nothing else (owner's request).", "",
            "### Added", "", "- **A kettle.**", ""])
        page = news.page(news.entries(text), "0.4.0", "", True)
        self.assertEqual(page.opening, ["Needs Kettle Framework 0.9.0: install both together.", "Needs Stove 1.2.0."])

    def test_items_lose_their_maintainers_brackets(self):
        # 1.258.0, the owner's choice of 15 Dec 2026 ("Rule, then hand-reword"): who asked, a record's code, a file, a slice of a
        # round and a lone date leave the news; a real name, and where a setting is or whether it is on, stay.
        cases = {
            "**Copies sold** (GZ10, the owner's card of 8 Dec 2026): a town buys 2 to 6.": "**Copies sold**: a town buys 2 to 6.",
            "**Hay from straw** (the owner's request; Mod settings, Farming, General): on.":
                "**Hay from straw** (Mod settings, Farming, General): on.",
            "**Better aim** (G13; owner: on by default, only with ammunition).": "**Better aim** (on by default, only with ammunition).",
            "**A sky that darkens** (docs/development/pulse.md, PU8): 30 dB.": "**A sky that darkens**: 30 dB.",
            "**Tubes** (FDP3, slice 23 of the 6 Dec 2026 round).": "**Tubes**.",
            "**A trailer** (MD3, from your four cards) for the HMMWV.": "**A trailer** for the HMMWV.",
            "**Tow hooks** (the HMMWV, M113, Bradley and BMP-1).": "**Tow hooks** (the HMMWV, M113, Bradley and BMP-1).",
            "**A vote** (WW4; your cards of 13 Dec 2026, \"Two settings: on or off\").": "**A vote**.",
            "**A plain item**, with nothing to cut.": "**A plain item**, with nothing to cut.",
        }
        for written, shown in cases.items():
            self.assertEqual(news.for_players(written), shown, written)

    def test_owner_facing_items_are_found_after_the_brackets(self):
        self.assertFalse(news.owner_facing("**Copies sold** (GZ10, the owner's card of 8 Dec 2026): a town buys 2 to 6."))
        self.assertTrue(news.owner_facing("**Their pictures**, the owner's picks."))
        self.assertTrue(news.owner_facing("**A satellite** (the colony gazette, GZ19) with a dish."))
        self.assertTrue(news.owner_facing("**A fix** for the test list's row."))
        self.assertTrue(news.owner_facing("**A raid warning**. Row 804's missed-call part covers it."))
        self.assertFalse(news.owner_facing("**The drill** drove one more row, sowing nothing."))
        text = "## [0.2.0] - 2026-12-15 - Draft\n\n### Added\n\n- **Pictures** (the owner's card).\n- **Art**, picked by the owner.\n"
        page = news.page(news.entries(text), "0.2.0", "", True)
        self.assertEqual(page.sections, [("Added", ["**Pictures**.", "**Art**, picked by the owner."])])

    def test_headline_looks_back_and_skips_modder_items(self):
        page = news.pages(CHANGELOG, [{"version": "0.1.0"}, {"version": "0.2.0"}], "0.2.0")[-1]
        self.assertEqual(page.headline, "")
        text = "## [Unreleased]\n\n## [1.0.0] - 2026-11-01\n\n### Added\n\n- For modders: a hook.\n\n### Fixed\n\n- **A fix.**\n"
        self.assertEqual(news.pages(text)[0].headline, "A fix")

    def test_versions_past_current_are_left_out(self):
        self.assertEqual(news.pages(CHANGELOG, current="0.2.0")[-1].version, "0.2.0")


class Features(unittest.TestCase):
    def test_what_it_does_bullets(self):
        found = features.features(PAGE)
        self.assertEqual([f.as_data() for f in found], [
            {"group": "", "label": "Kettles", "text": "boil water, see the guide."},
            {"group": "In the kitchen", "label": "Stoves", "text": "heat a room."}])

    def test_no_section(self):
        self.assertIsNone(features.features("[h1]Example[/h1]\n[h2]Requirements[/h2]\n"))

    def test_a_counter_is_no_feature(self):
        page = "[h2]What it does[/h2]\n[*][b]Kettles[/b] boil water.\n[*][b]9[/b] working machines.\n[*][b]1,200+[/b] cups.\n[*][b]4 kinds of tea[/b] to pick."
        self.assertEqual([f.label for f in features.features(page)], ["Kettles", "4 kinds of tea"])


class Renderer(unittest.TestCase):
    def test_news_xml(self):
        pages = news.pages(CHANGELOG, [{"version": "0.3.0", "date": "2026-12-03", "news": "archive"}], "0.4.0")
        root = ET.fromstring(rimworld.news_xml("Example_News", pages, "https://example.com/item"))
        defs = root.findall(rimworld.NEWS_TYPE)
        self.assertEqual([d.findtext("defName") for d in defs], ["Example_News_0_3_0", "Example_News_0_4_0"])
        self.assertEqual([d.findtext("major") for d in defs], ["false", "true"])
        newest = defs[-1]
        self.assertEqual(newest.findtext("label"), "A kettle can be heard")
        self.assertIsNone(newest.find("description"))
        self.assertEqual(newest.find("sections/li/lines/li").text,
                         "<b>A kettle can be heard</b>: it whistles when the water boils, as kettles do.")
        self.assertEqual(newest.findtext("modderSections/li/heading"), "Added")
        self.assertEqual(newest.findtext("links/li/url"), "https://example.com/item")
        self.assertEqual(newest.findtext("date"), "2026-12-04")

    def test_fallback_headline_and_bytes_stable(self):
        pages = news.pages(CHANGELOG, [{"version": "0.2.0"}], "0.2.0")
        data = rimworld.news_xml("N", pages)
        self.assertEqual(data, rimworld.news_xml("N", pages))
        self.assertIn(b"<label>what changed in 0.2.0</label>", data)
        self.assertTrue(data.startswith(b'<?xml version="1.0" encoding="utf-8"?>\n<Defs>'))

    def test_features_xml(self):
        root = ET.fromstring(rimworld.features_xml("Example_Features", features.features(PAGE)))
        held = root.find(rimworld.FEATURES_TYPE)
        self.assertEqual(held.findtext("defName"), "Example_Features")
        self.assertEqual([li.findtext("label") for li in held.findall("features/li")],
                         ["Kettles", "Stoves"])
        self.assertIsNone(rimworld.features_xml("X", []))

    def test_loads_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertTrue(rimworld.loads_root(folder))
            (folder / "LoadFolders.xml").write_text("<loadFolders><v1.7><li>/</li><li>1.7</li></v1.7></loadFolders>", encoding="utf-8")
            self.assertTrue(rimworld.loads_root(folder))
            (folder / "LoadFolders.xml").write_text("<loadFolders><v1.7><li>1.7</li></v1.7></loadFolders>", encoding="utf-8")
            self.assertFalse(rimworld.loads_root(folder))


class Publishing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "repo"
        self.write("mods/Kitchen/About/About.xml", ABOUT.format(mod="Kitchen", version="0.4.0"))
        self.write("mods/Kitchen/About/Preview.png", "not really a picture")
        self.write("mods/Kitchen/CHANGELOG.md", CHANGELOG)
        self.write("workshop/Kitchen/page.bbcode",
                   "[h1]Example Kitchen[/h1]\n[b]Version:[/b] 0.4.0\n[b]Publication status:[/b] Not published yet\n\n"
                   + PAGE.split("[h1]Example[/h1]\n", 1)[1])
        self.catalogue = {"appId": "294100", "layout": {"welcome": True}, "mods": {"Kitchen": {"itemId": "3900000009", "requires": [], "hold": None,
                                                                   "uploadedVersion": "0.3.0", "uploadedVisibility": "private"}}}
        self.save_catalogue()
        for stamp, version, status in (("20261201-090000", "0.1.0", "created-unverified"),
                                       ("20261202-090000", "0.2.0", "pending"),
                                       ("20261203-090000", "0.3.0", "submitted-unverified")):
            self.write(f".local/workshop-receipts/Kitchen/{stamp}-{version}/receipt.json",
                       json.dumps({"version": version, "status": status, "visibility": "private",
                                   "startedAt": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}T09:00:00+11:00"}))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def save_catalogue(self):
        self.write("config/workshop-publishing.json", json.dumps(self.catalogue, indent=2) + "\n")

    def project(self):
        return Project.load(self.root, publish_adapters(), cache_folder=Path(self.tmp.name) / "cache")

    def test_backfill_takes_answered_receipts_marked_archive(self):
        project = self.project()
        history, added = welcome_files.backfill(project, "Kitchen")
        self.assertEqual(history, [{"version": "0.1.0", "date": "2026-12-01", "news": "archive", "visibility": "private"},
                                   {"version": "0.3.0", "date": "2026-12-03", "news": "archive", "visibility": "private"}])
        self.assertEqual(added, ["0.1.0", "0.3.0"])

    def test_without_history_the_last_upload_is_archived(self):
        pages = welcome_files.pages(self.project(), "Kitchen")
        self.assertEqual([(p.version, p.major) for p in pages], [("0.3.0", False), ("0.4.0", True)])

    def test_generated_files_and_summary(self):
        files = welcome_files.generated(self.project(), "Kitchen")
        self.assertEqual(sorted(files), [rimworld.FEATURES_FILE, rimworld.NEWS_FILE])
        self.assertIn(b"PhobosWorkshopNews_Kitchen_0_4_0", files[rimworld.NEWS_FILE])
        summary = welcome_files.summary(self.project(), "Kitchen")
        self.assertEqual((summary["newsPages"], summary["opensByItself"], summary["features"]), (2, ["0.4.0"], 2))

    def test_link_only_once_public(self):
        self.assertIsNone(welcome_files.link(self.project(), "Kitchen"))
        self.catalogue["mods"]["Kitchen"]["uploadedVisibility"] = "public"
        self.save_catalogue()
        self.assertEqual(welcome_files.link(self.project(), "Kitchen"),
                         "https://steamcommunity.com/sharedfiles/filedetails/?id=3900000009")

    def test_history_is_checked_and_recorded(self):
        self.catalogue["mods"]["Kitchen"]["uploads"] = [{"version": "0.3.0", "news": "later"}]
        self.save_catalogue()
        with self.assertRaises(PublishError):
            self.project()
        self.catalogue["mods"]["Kitchen"]["uploads"] = [{"version": "0.3.0"}]
        self.save_catalogue()
        project = self.project()
        self.assertTrue(stage.record_uploaded_version(project, "Kitchen", "0.4.0", "private"))
        uploads = json.loads((self.root / "config/workshop-publishing.json").read_text(encoding="utf-8"))["mods"]["Kitchen"]["uploads"]
        self.assertEqual([u["version"] for u in uploads], ["0.3.0", "0.4.0"])
        self.assertFalse(welcome_files.record(project.mods["Kitchen"], "0.4.0", "private"))

    def test_candidate_carries_them_and_refuses_a_copy(self):
        notes.run(self.project(), write=True)
        manifest, payload, _, _ = stage.plan(self.project(), "Kitchen")
        self.assertEqual(manifest["welcomeFiles"], [rimworld.FEATURES_FILE, rimworld.NEWS_FILE])
        self.assertIn(rimworld.NEWS_FILE, payload)
        self.write("mods/Kitchen/" + rimworld.NEWS_FILE, "<Defs />")
        with self.assertRaises(PublishError):
            stage.plan(self.project(), "Kitchen")

    def test_root_not_loaded_is_refused(self):
        self.write("mods/Kitchen/LoadFolders.xml", "<loadFolders><v1.7><li>1.7</li></v1.7></loadFolders>")
        with self.assertRaises(PublishError):
            welcome_files.generated(self.project(), "Kitchen")

    def test_first_steps_and_what_was_added_since(self):
        project = self.project()
        self.assertEqual(welcome_files.first_steps(project, "Kitchen", changed=lambda root, files: "2026-12-02"),
                         {"files": [], "changed": None, "addedSince": []})
        self.write("mods/Kitchen/Defs/Other.xml", "<Defs><ThingDef><defName>Kettle</defName></ThingDef></Defs>")
        self.write("mods/Kitchen/Defs/FirstSteps.xml", "<Defs><" + rimworld.FIRST_STEPS_TYPE + "><defName>KitchenSteps</defName></"
                   + rimworld.FIRST_STEPS_TYPE + "></Defs>")
        steps = welcome_files.first_steps(project, "Kitchen", changed=lambda root, files: "2026-12-02")
        self.assertEqual(steps["files"], ["mods/Kitchen/Defs/FirstSteps.xml"])
        self.assertEqual([a["version"] for a in steps["addedSince"]], ["0.4.0"])
        from phobos_modkit.steam.publish import cli
        self.assertIn("1 Added item in 1 version since", cli.first_steps_line(steps))
        self.assertEqual(cli.first_steps_line({"files": [], "changed": None, "addedSince": []}), "First steps: none.")
        summary = welcome_files.summary(project, "Kitchen", changed=lambda root, files: "2026-12-04")
        self.assertEqual(summary["firstSteps"]["addedSince"], [])
        self.assertIn("nothing added since", cli.first_steps_line(summary["firstSteps"]))

    def test_last_changed_outside_git_is_none(self):
        self.write("mods/Kitchen/Defs/FirstSteps.xml", "<Defs />")
        self.assertIsNone(welcome_files.last_changed(self.root, [self.root / "mods/Kitchen/Defs/FirstSteps.xml"]))

    def test_off_unless_the_catalogue_chooses_it(self):
        del self.catalogue["layout"]
        self.save_catalogue()
        self.assertEqual(welcome_files.generated(self.project(), "Kitchen"), {})
        self.assertIsNone(welcome_files.summary(self.project(), "Kitchen"))


class Command(unittest.TestCase):
    def test_news_write_then_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "CHANGELOG.md").write_text(KEEP_A_CHANGELOG, encoding="utf-8")
            out = folder / "Defs" / "News.xml"
            args = ["news", "--changelog", str(folder / "CHANGELOG.md"), "--prefix", "My_News", "--out", str(out)]
            self.assertEqual(welcome_cli.main(args + ["--check"], io.StringIO()), welcome_cli.EXIT_STALE)
            self.assertEqual(welcome_cli.main(args, io.StringIO()), welcome_cli.EXIT_OK)
            self.assertIn(b"My_News_1_1_0", out.read_bytes())
            self.assertEqual(welcome_cli.main(args + ["--check"], io.StringIO()), welcome_cli.EXIT_OK)

    def test_features_refuses_a_page_without_the_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "page.bbcode"
            page.write_text("[h1]x[/h1]\n", encoding="utf-8")
            code = welcome_cli.main(["features", "--page", str(page), "--prefix", "F", "--out", str(Path(tmp) / "f.xml")],
                                    io.StringIO())
            self.assertEqual(code, welcome_cli.EXIT_REFUSED)


if __name__ == "__main__":
    unittest.main()
