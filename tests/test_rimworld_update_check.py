"""rimworld-update-check: the window, temporary patches against stand-in compares, update sizes, and our XML patches against a
small hand-made Def index and mod folders (no game, archive or decompiler)."""
from contextlib import closing
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from xml.etree import ElementTree as ET

import support  # noqa: F401  (the package on the import path)
from phobos_modkit.assembly_archive import Archive, Version
from phobos_modkit.code import compare as code_compare
from phobos_modkit.games.rimworld import defs, patched_defs
from phobos_modkit.games.rimworld import update_check_cli as uc

SINCE = "2026-11-19 00:00"


def item(full, kind="method"):
    return code_compare.Item(kind, full.split(".")[-1], full, "", "x.cs", 1, 2)


def version(id_, file, seen, owner="vf", name="Vehicle Framework", text=""):
    return Version(id_, owner, name, file, f"{id_:064x}", 1, text, seen)


class WindowTests(unittest.TestCase):
    def test_since_wins_over_days_and_is_read_as_utc(self):
        now = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
        self.assertEqual("2026-11-19 10:00", uc.window_start("2026-11-19T10:00:00Z", 7, now))
        self.assertEqual("2026-11-19 10:00", uc.window_start("2026-11-19T21:00:00+11:00", 7, now))
        self.assertEqual("2026-11-13 12:00", uc.window_start(None, 7, now))

    def test_a_bad_moment_is_refused(self):
        with self.assertRaises(uc.UpdateCheckError):
            uc.window_start("yesterday", 7, datetime.now(timezone.utc))

    def test_unknown_parts_are_refused(self):
        self.assertEqual(uc.PARTS, uc._parts(None))
        self.assertEqual(("names", "xml"), uc._parts("names, xml"))
        with self.assertRaises(uc.UpdateCheckError):
            uc._parts("names,colour")


class TemporaryTests(unittest.TestCase):
    def setUp(self):
        self.versions = {
            ("vf", "Vehicles.dll"): [version(1, "Vehicles.dll", "2026-11-10 10:00"), version(2, "Vehicles.dll", "2026-11-19 09:00")],
            ("rp", "RimPacts.dll"): [version(3, "RimPacts.dll", "2026-11-01 10:00", "rp", "RimPacts"),
                                     version(4, "RimPacts.dll", "2026-11-02 10:00", "rp", "RimPacts")],
            ("ir", "IRBM.dll"): [version(5, "IRBM.dll", "2026-11-18 10:00", "ir", "IRBM")],
        }
        self.asked = []

    def compare(self, result):
        def run(older, newer, patterns):
            self.asked.append(patterns)
            return result
        return run

    def entry(self, file="Vehicles.dll", members=("VehiclePawn.DeSpawn",), mod="Vehicle Framework"):
        return {"row": 2, "patch": "VehicleFires", "mod": mod, "file": file, "members": list(members)}

    def test_a_changed_member_says_to_read_the_fault(self):
        change = code_compare.Change(item("Vehicles.VehiclePawn.DeSpawn"), item("Vehicles.VehiclePawn.DeSpawn"), False, "code")
        rows = uc.temporary_rows([self.entry()], self.versions, SINCE, self.compare(([change], [], [])))
        self.assertEqual("changed", rows[0]["status"])
        self.assertEqual(["VehiclePawn.DeSpawn"], rows[0]["changed"])
        self.assertIn("*.vehiclepawn.despawn", self.asked[0])

    def test_an_added_member_counts_as_a_change(self):
        rows = uc.temporary_rows([self.entry(members=["LordJob_ScorpionRaid.*"])], self.versions, SINCE,
                                 self.compare(([], [], [item("VFEC.LordJob_ScorpionRaid.LordJob_ScorpionRaid")])))
        self.assertEqual("changed", rows[0]["status"])

    def test_a_removed_member_says_the_patch_cannot_reach_it(self):
        rows = uc.temporary_rows([self.entry()], self.versions, SINCE, self.compare(([], [item("Vehicles.VehiclePawn.DeSpawn")], [])))
        self.assertEqual("removed", rows[0]["status"])

    def test_untouched_old_and_single_builds(self):
        rows = uc.temporary_rows([self.entry(), self.entry("RimPacts.dll", mod="RimPacts"), self.entry("IRBM.dll", mod="")],
                                 self.versions, SINCE, self.compare(([], [], [])))
        self.assertEqual(["unchanged", "no-update", "one-build"], [r["status"] for r in rows])
        self.assertEqual(1, len(self.asked))          # only the build inside the window is compared

    def test_a_reviewed_build_is_not_compared_again(self):
        entry = {**self.entry(), "reviewed": {"build": f"{2:064x}".upper(), "on": "2026-11-27", "note": "rewritten for it"}}
        rows = uc.temporary_rows([entry], self.versions, SINCE, self.compare(([], [item("Vehicles.VehiclePawn.DeSpawn")], [])))
        self.assertEqual("reviewed", rows[0]["status"])
        self.assertIn("read on 2026-11-27: rewritten for it", rows[0]["detail"])
        self.assertEqual(f"{2:064x}"[:uc.BUILD_PREFIX], rows[0]["build"])
        self.assertEqual([], self.asked)              # nothing compared

    def test_the_owners_mark_reviews_a_row_and_the_repositorys_own_note_comes_first(self):
        marks = {"2": {"build": f"{2:064x}"[:12], "on": "2026-11-27", "note": "read in the Companion"}}
        rows = uc.temporary_rows([self.entry()], self.versions, SINCE, self.compare(([], [], [])), marks)
        self.assertEqual(("reviewed", "owner"), (rows[0]["status"], rows[0]["reviewedBy"]))
        self.assertIn("read in the Companion", rows[0]["detail"])
        own = {**self.entry(), "reviewed": {"build": f"{2:064x}", "on": "2026-11-26", "note": "the repository's"}}
        rows = uc.temporary_rows([own], self.versions, SINCE, self.compare(([], [], [])), marks)
        self.assertEqual("repository", rows[0]["reviewedBy"])
        stale = {"2": {**marks["2"], "build": f"{1:064x}"}}     # a mark for the build before: asked again
        self.assertEqual("unchanged", uc.temporary_rows([self.entry()], self.versions, SINCE, self.compare(([], [], [])),
                                                        stale)[0]["status"])

    def test_a_review_of_an_older_build_does_not_cover_a_newer_one(self):
        entry = {**self.entry(), "reviewed": {"build": f"{1:064x}", "on": "2026-11-10"}}
        rows = uc.temporary_rows([entry], self.versions, SINCE, self.compare(([], [item("Vehicles.VehiclePawn.DeSpawn")], [])))
        self.assertEqual("removed", rows[0]["status"])

    def test_two_updates_in_the_window_are_both_compared(self):
        chain = self.versions[("vf", "Vehicles.dll")] + [version(9, "Vehicles.dll", "2026-11-20 09:00 UTC")]
        pairs = []

        def run(older, newer, patterns):
            pairs.append((older.id, newer.id))
            return [], [], []
        versions = {("vf", "Vehicles.dll"): chain}
        uc.temporary_rows([self.entry()], versions, SINCE, run)
        read = {**self.entry(), "reviewed": {"build": f"{2:064x}", "on": "2026-11-19"}}
        uc.temporary_rows([read], versions, SINCE, run)          # the first of the two was read: only what came after it
        uc.update_rows(versions, SINCE, lambda older, newer: run(older, newer, ()))
        self.assertEqual([(1, 9), (2, 9), (1, 9)], pairs)
        self.assertEqual(1, uc.baseline(chain, "2026-01-01 00:00").id)    # every build inside the window: from the oldest

    def rows(self, *entries):
        return uc.temporary_rows(entries, self.versions, SINCE, self.compare(([], [], [])))

    def test_a_mod_name_the_archive_does_not_have_is_not_found_and_says_whose_file_it_has(self):
        row = self.rows(self.entry(mod="Vehicle Framwork"))[0]
        self.assertEqual("not-found", row["status"])
        self.assertEqual([{"mod": "Vehicle Framework", "packageId": "vf"}], row["archiveHas"])
        for text in ('"Vehicle Framwork"', '"Vehicle Framework" (vf)', "never compared"):
            self.assertIn(text, row["detail"])
        self.assertEqual([], self.asked)

    def test_every_mod_holding_the_file_is_named_and_none_when_the_file_is_unknown(self):
        self.versions[("fork", "IRBM.dll")] = [version(6, "IRBM.dll", "2026-11-18 10:00", "fork", "A Fork")]
        named, unknown = self.rows(self.entry("IRBM.dll", mod="Old Name"), self.entry("Vehicels.dll"))
        self.assertEqual(["A Fork", "IRBM"], [h["mod"] for h in named["archiveHas"]])
        self.assertEqual(("not-found", []), (unknown["status"], unknown["archiveHas"]))
        self.assertIn("keeps no Vehicels.dll from any mod", unknown["detail"])

    def test_a_package_id_finds_a_renamed_mod_and_decides_over_the_name(self):
        found, wrong = self.rows({**self.entry(mod="Its Old Name"), "packageId": "VF_steam"},
                                 {**self.entry(), "packageId": "someone.else"})
        self.assertEqual(("unchanged", "VF_steam"), (found["status"], found["packageId"]))
        self.assertEqual("not-found", wrong["status"])
        self.assertIn("package ID someone.else", wrong["detail"])

    def with_members(self, held, *members, changes=()):
        """One row's answer when the two builds declare `held`."""
        source = type("Source", (), {"items": [item(full) for full in held]})
        return uc.temporary_rows([self.entry(members=members)], self.versions, SINCE, self.compare((list(changes), [], [])),
                                 absent=lambda older, newer, asked: uc.absent_members(asked, [source]))[0]

    def test_a_member_in_neither_build_is_not_found_rather_than_unchanged(self):
        held = ["Vehicles.VehiclePawn.DeSpawn", "VehiclesOld.Fire.Tick"]
        self.assertEqual("unchanged", self.with_members(held, "VehiclePawn.DeSpawn", "Fire.*")["status"])
        row = self.with_members(held, "VehiclePawn.DeSpawn", "VehiclePawn.DeSpwan", "Fyre.*")
        self.assertEqual(("not-found", ["VehiclePawn.DeSpwan", "Fyre.*"]), (row["status"], row["missingMembers"]))
        self.assertIn("VehiclePawn.DeSpwan, Fyre.* are in neither build", row["detail"])

    def test_a_change_still_leads_when_another_member_is_misspelt(self):
        change = code_compare.Change(item("Vehicles.VehiclePawn.DeSpawn"), item("Vehicles.VehiclePawn.DeSpawn"), False, "code")
        row = self.with_members(["Vehicles.VehiclePawn.DeSpawn"], "VehiclePawn.DeSpawn", "Nothing.Here", changes=[change])
        self.assertEqual(("changed", ["Nothing.Here"]), (row["status"], row["missingMembers"]))
        self.assertIn("read whether the fault is fixed; Nothing.Here is in neither build", row["detail"])

    def test_a_type_outside_every_namespace_is_found(self):
        wanted = code_compare._wanted(uc._patterns(["DropPods.Send", "Raid.*"]))
        found = [full for full in ("DropPods.Send", "Mod.DropPods.Send", "Raid.Start", "MyRaid.Start", "MyDropPods.Send")
                 if wanted(item(full))]
        self.assertEqual(["DropPods.Send", "Mod.DropPods.Send", "Raid.Start"], found)
        self.assertEqual([], uc.absent_members(["DropPods.Send"], [type("Source", (), {"items": [item("DropPods.Send")]})]))

    def section(self, rows, top=25):
        report, data = uc.Report("x"), {}
        uc.temporary_section(report, data, rows, top)
        return " ".join(report.lines), uc.render_markdown(report, lambda text: text), data

    def test_the_report_leads_with_the_rows_it_could_not_check(self):
        rows = self.rows(self.entry(), {**self.entry(mod="Misspelt"), "row": 5}, {**self.entry(mod="Misspelt"), "row": None})
        lead, text, data = self.section(rows, top=1)
        self.assertIn("**2 of 3 temporary patches could not be checked** (5, VehicleFires)", lead)
        self.assertIn("None of the other 1 touched", text)
        self.assertIn("| 5 |", text)                    # listed first, so a short table never cuts it
        self.assertEqual([2, 5, None], [r["row"] for r in data["temporary"]])
        _, alone, _ = self.section(rows[1:])
        self.assertNotIn("every one stays", alone)
        lead, text, _ = self.section(rows[:1])
        self.assertEqual("", lead)
        self.assertIn("None of 1 touched", text)


class UpdateTests(unittest.TestCase):
    def test_sizes_and_new_types_largest_first(self):
        versions = {("vf", "Vehicles.dll"): [version(1, "Vehicles.dll", "2026-11-10 10:00", text="1.0"),
                                             version(2, "Vehicles.dll", "2026-11-19 09:00", text="1.1")],
                    ("h", "AV8BHarrier.dll"): [version(3, "AV8BHarrier.dll", "2026-11-10 10:00", "h", "Harrier"),
                                               version(4, "AV8BHarrier.dll", "2026-11-20 09:00", "h", "Harrier")],
                    ("o", "Old.dll"): [version(5, "Old.dll", "2026-01-01 10:00", "o", "Old"),
                                       version(6, "Old.dll", "2026-02-01 10:00", "o", "Old")]}
        added = [item("AV8BHarrier.PilotLoss", "class"), item("AV8BHarrier.PilotLoss.Tick"), item("AV8BHarrier.CompHarrier.crashDust", "field")]
        body = code_compare.Change(item("V.A.B"), item("V.A.B"), False, "code")

        def compare_all(older, newer):
            return ([], [], added) if newer.file == "AV8BHarrier.dll" else ([body], [], [])
        rows = uc.update_rows(versions, SINCE, compare_all)
        self.assertEqual(["AV8BHarrier.dll", "Vehicles.dll"], [r["file"] for r in rows])
        self.assertEqual(["PilotLoss"], rows[0]["newTypes"])     # the new type, not each member inside it
        self.assertEqual(3, rows[0]["added"])
        self.assertEqual(1, rows[1]["bodies"])
        self.assertEqual("1.0 to 1.1", rows[1]["versions"])


DEFS_XML = """<Defs>
  <ThingDef><defName>Harrier_Jet</defName><comps><li><compClass>A</compClass></li></comps></ThingDef>
  <RecipeDef><defName>MakeRocket</defName></RecipeDef>
</Defs>"""
OUR_PATCHES = """<Patch>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Harrier_Jet"]/comps</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/RecipeDef[defName="MakeRocket"]/products</xpath><value><li>X</li></value></Operation>
  <Operation Class="PatchOperationReplace"><xpath>Defs/ThingDef[defName="Gone_Thing"]/label</xpath><value><label>x</label></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs</xpath><value><ThingDef><defName>OurBombCase</defName></ThingDef></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="OurBombCase"]/recipeUsers</xpath><value><li>X</li></value></Operation>
  <Operation Class="PatchOperationConditional"><xpath>Defs/ThingDef[defName="Absent"]</xpath></Operation>
  <Operation Class="PatchOperationFindMod"><mods><li>Not Here</li></mods>
    <match Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Elsewhere"]/comps</xpath><value><li/></value></match>
  </Operation>
</Patch>"""
THEIR_PATCHES = """<Patch>
  <Operation Class="PatchOperationAdd"><xpath>Defs/RecipeDef[defName="MakeRocket"]</xpath><value><recipeUsers/></value></Operation>
</Patch>"""


class XmlFixture(unittest.TestCase):
    """Their mod's Defs and patches, and ours, indexed as defs.build indexes them."""
    defs_xml, our_patches = DEFS_XML, OUR_PATCHES

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        theirs, ours = root / "Theirs", root / "Ours"
        (theirs / "Defs").mkdir(parents=True)
        (theirs / "Patches").mkdir()
        (ours / "Patches").mkdir(parents=True)
        (theirs / "Patches" / "Theirs.xml").write_text(THEIR_PATCHES, encoding="utf-8")
        (theirs / "Defs" / "Things.xml").write_text(self.defs_xml, encoding="utf-8")
        (ours / "Patches" / "Ours.xml").write_text(self.our_patches, encoding="utf-8")
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.executescript(defs.TABLES)
        self.conn.execute("INSERT INTO mod (position, listed_id, package_id, name, folder, installed) VALUES "
                          "(0, 'them.mod', 'Them.Mod', 'Their Mod', ?, 1), (1, 'phobosdthorga.patches', "
                          "'PhobosDthorga.Patches', 'D''thorga Patches', ?, 1)", (str(theirs), str(ours)))
        for index, element in enumerate(ET.fromstring(self.defs_xml)):
            kind, name = element.tag, element.findtext("defName")
            self.conn.execute("INSERT INTO def (mod_position, def_type, def_name, abstract, loads, registers, load_folder, file, "
                              "element_index) VALUES (0, ?, ?, 0, 1, 0, '', 'Defs/Things.xml', ?)", (kind, name, index))
        for position, folder, file in ((0, theirs, "Patches/Theirs.xml"), (1, ours, "Patches/Ours.xml")):
            for operation, xpath, find_mods, may_require in defs.patch_operations(ET.parse(folder / file).getroot()):
                match = defs.DEF_TYPE_IN_XPATH.match(xpath)
                cursor = self.conn.execute("INSERT INTO patch (mod_position, operation, xpath, def_type, find_mods, may_require, "
                                           "load_folder, file) VALUES (?, ?, ?, ?, ?, ?, '', ?)",
                                           (position, operation, xpath, match.group(1) if match else None, find_mods or None,
                                            may_require or None, file))
                self.conn.executemany("INSERT INTO patch_target VALUES (?, ?)",
                                      [(cursor.lastrowid, n) for n in dict.fromkeys(defs.DEF_NAME_IN_XPATH.findall(xpath))])

    def statuses(self, result):
        return {r["def"]: r["status"] for r in result["rows"]}


class XmlTests(XmlFixture):
    def test_each_kind_of_answer(self):
        result = uc.xml_rows(self.conn, ["PhobosDthorga.*"])
        self.assertEqual({"Harrier_Jet": "found", "MakeRocket": "node-missing", "Gone_Thing": "missing", "OurBombCase": "found"},
                         self.statuses(result))
        self.assertEqual(4, result["checked"])     # Harrier_Jet, MakeRocket, Gone_Thing, OurBombCase
        rocket = next(r for r in result["rows"] if r["def"] == "MakeRocket")
        self.assertEqual(1, rocket["earlierPatches"])     # theirs adds recipeUsers, not the products ours names
        self.assertIn("1 earlier patch names this Def", rocket["detail"])
        self.assertEqual(1, result["skipped"]["a question (Conditional, Test, FindMod): finding nothing is an answer"])
        self.assertEqual(1, result["skipped"]["for a mod that is not active"])
        self.assertEqual("missing", result["rows"][0]["status"])      # problems first

    def test_only_our_package_ids_are_read(self):
        self.assertEqual([], uc.xml_rows(self.conn, ["Someone.*"])["rows"])

    def test_the_patched_defs_file_confirms_a_node_an_earlier_patch_adds(self):
        patched = sqlite3.connect(":memory:")
        with closing(patched):
            patched.executescript(patched_defs.SCHEMA)
            patched.execute("INSERT INTO pdef (def_type, def_name, abstract, xml) VALUES ('RecipeDef', 'MakeRocket', 0, "
                            "'<RecipeDef><defName>MakeRocket</defName><products /></RecipeDef>')")
            result = uc.xml_rows(self.conn, ["PhobosDthorga.*"], patched)
        self.assertEqual("patched", self.statuses(result)["MakeRocket"])

    def test_an_earlier_patch_that_adds_the_node_is_read(self):
        # Their patch adds <recipeUsers/> to MakeRocket; ours then adds to it.
        self.conn.execute("UPDATE patch SET xpath = 'Defs/RecipeDef[defName=\"MakeRocket\"]/recipeUsers' "
                          "WHERE xpath LIKE '%MakeRocket%/products'")
        rocket = next(r for r in uc.xml_rows(self.conn, ["PhobosDthorga.*"])["rows"] if r["def"] == "MakeRocket")
        self.assertEqual(("found", "Patches/Theirs.xml"), (rocket["status"], rocket["addedBy"]))


ADDING_DEFS = """<Defs>
  <ThingDef><defName>Cargo_Plane</defName></ThingDef>
  <ThingDef><defName>Gun_Truck</defName></ThingDef>
  <ThingDef><defName>Tank_Thing</defName><label>tank</label></ThingDef>
  <ThingDef><defName>Quiet_Thing</defName></ThingDef>
  <ThingDef><defName>Wrong_Thing</defName></ThingDef>
</Defs>"""
ADDING_PATCHES = """<Patch>
  <Operation Class="PatchOperationConditional"><xpath>Defs/ThingDef[defName="Cargo_Plane"]/modExtensions</xpath>
    <nomatch Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Cargo_Plane"]</xpath><value><modExtensions /></value></nomatch>
  </Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Cargo_Plane"]/modExtensions</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationAddModExtension"><xpath>Defs/ThingDef[defName="Gun_Truck"]</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Gun_Truck"]/modExtensions</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationInsert"><xpath>Defs/ThingDef[defName="Tank_Thing"]/label</xpath><value><statBases /></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Tank_Thing"]/statBases</xpath><value><Mass>1</Mass></value></Operation>
  <Operation Class="PatchOperationFindMod"><mods><li>Not Here</li></mods>
    <match Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]</xpath><value><comps /></value></match>
  </Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]/comps</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Wrong_Thing"]</xpath><value><tools /></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Wrong_Thing"]/comps</xpath><value><li/></value></Operation>
</Patch>"""


class AddingPatchTests(XmlFixture):
    """An earlier patch's value makes the node: a Conditional's nomatch Add (the C-17 airdrop), an AddModExtension, an Insert
    beside a sibling. An Add for a mod that is not active, or one adding some other node, does not count."""
    defs_xml, our_patches = ADDING_DEFS, ADDING_PATCHES

    def test_each_kind_of_answer(self):
        # The rows for our Adds into the node; the earlier patches' own rows (at the Def, or beside label) are found as written.
        rows = {r["def"]: r for r in uc.xml_rows(self.conn, ["PhobosDthorga.*"])["rows"]
                if r["xpath"].rsplit("/", 1)[-1] in ("modExtensions", "statBases", "comps")}
        self.assertEqual({"Cargo_Plane": "found", "Gun_Truck": "found", "Tank_Thing": "found", "Quiet_Thing": "node-missing",
                          "Wrong_Thing": "node-missing"}, {name: r["status"] for name, r in rows.items()})
        self.assertEqual("Patches/Ours.xml", rows["Cargo_Plane"]["addedBy"])
        self.assertNotIn("addedBy", rows["Quiet_Thing"])


LATE_PATCHES = """<Patch>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]/comps</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]</xpath><value><comps /></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Gun_Truck"]</xpath><value><comps /></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Gun_Truck"]/comps</xpath><value><li/></value></Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Gun_Truck"]</xpath><value><comps /></value></Operation>
</Patch>"""


class LateAddingPatchTests(XmlFixture):
    """A patch that needs a node only a later patch adds runs too soon and finds nothing, as when a game update changes the
    order a mod's files are read in (RimWorld 1.7.5041, 17 Dec 2026). The patched-Defs file shows the node, added late, so it
    must not hide the fault. A node an earlier patch adds is found, even when a later one adds it again."""
    defs_xml, our_patches = ADDING_DEFS, LATE_PATCHES

    def rows(self, patched=None):
        return {r["def"]: r for r in uc.xml_rows(self.conn, ["PhobosDthorga.*"], patched)["rows"]
                if r["xpath"].endswith("/comps")}

    def test_only_a_later_patch_adds_it(self):
        rows = self.rows()
        self.assertEqual({"Quiet_Thing": "loads-late", "Gun_Truck": "found"}, {n: r["status"] for n, r in rows.items()})
        self.assertEqual(("Patches/Ours.xml", "D'thorga Patches"),
                         (rows["Quiet_Thing"]["addedLate"], rows["Quiet_Thing"]["addedLateBy"]))
        self.assertIn("loads after this one", rows["Quiet_Thing"]["detail"])

    def test_the_patched_defs_file_does_not_hide_it(self):
        patched = sqlite3.connect(":memory:")
        with closing(patched):
            patched.executescript(patched_defs.SCHEMA)
            patched.execute("INSERT INTO pdef (def_type, def_name, abstract, xml) VALUES ('ThingDef', 'Quiet_Thing', 0, "
                            "'<ThingDef><defName>Quiet_Thing</defName><comps><li/></comps></ThingDef>')")
            self.assertEqual("loads-late", self.rows(patched)["Quiet_Thing"]["status"])

    def test_the_section_leads_with_it(self):
        report = uc.Report("x")
        uc.xml_section(report, {}, uc.xml_rows(self.conn, ["PhobosDthorga.*"]), 10)
        text = uc.render_markdown(report, lambda text: text)
        self.assertIn("only a later patch adds", text)
        self.assertIn("loads-late", text)


ASKING_PATCHES = """<Patch>
  <Operation Class="PatchOperationConditional"><xpath>Defs/ThingDef[defName="Cargo_Plane"]/comps</xpath>
    <match Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Cargo_Plane"]/comps</xpath><value><li/></value></match>
    <nomatch Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Cargo_Plane"]</xpath><value><comps><li/></comps></value></nomatch>
  </Operation>
  <Operation Class="PatchOperationConditional"><xpath>Defs/ThingDef[defName="Gun_Truck"]/comps</xpath>
    <match Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Gun_Truck"]/comps</xpath><value><li/></value></match>
  </Operation>
  <Operation Class="PatchOperationConditional"><xpath>Defs/ThingDef[defName="Tank_Thing"]/comps</xpath>
    <match Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Tank_Thing"]/tools</xpath><value><li/></value></match>
    <nomatch Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Tank_Thing"]</xpath><value><other /></value></nomatch>
  </Operation>
  <Operation Class="PatchOperationConditional"><xpath>Defs/ThingDef[defName="Quiet_Thing"]/comps</xpath>
    <match Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]/comps</xpath><value><li/></value></match>
    <nomatch Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]</xpath><value><other /></value></nomatch>
  </Operation>
  <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="Quiet_Thing"]/comps</xpath><value><li/></value></Operation>
</Patch>"""


class AskingPatchTests(XmlFixture):
    """A patch that asks for its node first and has a nomatch (the Chinook's and the Caracal's flares, 3 Dec 2026) is no problem. One
    with no nomatch, one that asked about another node, and one with the same patch outside the question still are."""
    defs_xml, our_patches = ADDING_DEFS, ASKING_PATCHES

    def test_each_kind_of_answer(self):
        rows = [r for r in uc.xml_rows(self.conn, ["PhobosDthorga.*"])["rows"] if r["xpath"].endswith(("/comps", "/tools"))]
        self.assertEqual({("Cargo_Plane", "found"), ("Gun_Truck", "node-missing"), ("Tank_Thing", "node-missing"),
                          ("Quiet_Thing", "node-missing")}, {(r["def"], r["status"]) for r in rows})
        self.assertIn("asks first", next(r for r in rows if r["def"] == "Cargo_Plane")["detail"])


class XmlSectionTests(unittest.TestCase):
    def lead(self, **result):
        report = uc.Report("x")
        uc.xml_section(report, {}, {"checked": 3, "skipped": {}, "rows": [], **result}, 10)
        return uc.render_markdown(report, lambda text: text)

    def test_an_old_patched_defs_file_says_so_and_how_to_write_it_again(self):
        how = "Tick the setting, then start the game."
        text = self.lead(patchedDefs="2026-11-19 18:51", patchedDefsStale=True, patchedDefsHow=how)
        self.assertIn("written before the window began", text)
        self.assertIn(f"To write it again: {how}", text)
        fresh = self.lead(patchedDefs="2026-11-27 08:00", patchedDefsStale=False, patchedDefsHow=how)
        self.assertNotIn("To write it again", fresh)
        self.assertIn("To write it again", self.lead(patchedDefsHow=how))     # none at all


class KeepingTests(unittest.TestCase):
    """The newest builds are kept before anything is compared (1.300.0)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.game, self.workshop, self.config = (self.root / name for name in ("game", "workshop", "config"))
        for path, text in ((self.game / "Assembly-CSharp.dll", "game one"),
                           (self.workshop / "1" / "About" / "About.xml", "<ModMetaData><name>Harrier</name><packageId>a.harrier"
                                                                         "</packageId></ModMetaData>"),
                           (self.workshop / "1" / "Assemblies" / "Harrier.dll", "harrier one"),
                           (self.config / "ModsConfig.xml", "<ModsConfigData><version>1.7.5041 rev1</version><activeMods>"
                                                            "<li>a.harrier</li></activeMods></ModsConfigData>"),
                           (self.root / "repo" / "mods" / "Ours" / "About" / "About.xml",
                            "<ModMetaData><packageId>me.ours</packageId><loadAfter><li>a.harrier</li></loadAfter></ModMetaData>")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def check(self, day, *extra):
        out = io.StringIO()
        code = uc.main(["--root", str(self.root / "repo"), "--only", "temporary", "--game", str(self.game), "--workshop",
                        str(self.workshop), "--config", str(self.config), "--archive", str(self.root / "archive"), "--cache",
                        str(self.root / "cache"), "--json", *extra], environ={}, out=out,
                       now=datetime(2026, 12, day, 9, 0, tzinfo=timezone.utc))
        self.assertEqual(uc.EXIT_OK, code, out.getvalue())
        return json.loads(out.getvalue())["data"]

    def held(self):
        return [(v.file, v.seen_at) for v in Archive(self.root / "archive").versions()]

    def test_an_update_nobody_kept_is_kept_first(self):
        self.assertEqual({"Assembly-CSharp.dll", "Harrier.dll"}, {k["file"] for k in self.check(1)["archive"]["kept"]})
        (self.workshop / "1" / "Assemblies" / "Harrier.dll").write_text("harrier two", encoding="utf-8")
        self.assertNotIn("archive", self.check(20, "--no-keep"))
        self.assertEqual(2, len(self.held()))
        self.assertEqual([{"mod": "Harrier", "file": "Harrier.dll", "first": False}], self.check(20)["archive"]["kept"])
        self.assertIn(("Harrier.dll", "2026-12-20 09:00 UTC"), self.held())
        self.assertEqual([], self.check(21)["archive"]["kept"])

    def test_a_check_that_cannot_keep_still_answers_and_says_so(self):
        (self.config / "ModsConfig.xml").unlink()
        self.assertIn("No ModsConfig.xml", self.check(1)["archive"]["error"])


class CommandTests(unittest.TestCase):
    def test_bad_parts_and_bad_config_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            self.assertEqual(uc.EXIT_FAILED, uc.main(["--root", tmp, "--only", "colour", "--json"], environ={}, out=out))
            self.assertEqual("rimworld-update-check", json.loads(out.getvalue())["tool"])
            (Path(tmp) / "config").mkdir()
            (Path(tmp) / "config" / "update-check.json").write_text("{", encoding="utf-8")
            out = io.StringIO()
            self.assertEqual(uc.EXIT_FAILED, uc.main(["--root", tmp, "--only", "xml"], environ={}, out=out))
            self.assertIn("not valid JSON", out.getvalue())

    def test_a_temporary_row_without_members_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "t.json").write_text(json.dumps({"patches": [{"row": 1, "file": "A.dll"}]}), encoding="utf-8")
            with self.assertRaises(uc.UpdateCheckError):
                uc.read_temporary(tmp, {"temporaryPatches": "t.json"})
            self.assertEqual([], uc.read_temporary(tmp, {}))


if __name__ == "__main__":
    unittest.main()
