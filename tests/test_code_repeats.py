"""The repeat finder: copies, drifted copies, families left on purpose, and comments and strings that must not count. Stand-in
repositories of made-up C#, written by hand in temporary folders (no game's or mod's own code)."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit.code import cli, repeats


def warmth(name, key, factor="0.5f", comment="// a comment"):
    """A method of nine lines of code, each of its own shape."""
    return f"""    public float {name}(Pawn pawn, Map map)
    {{
        if (pawn == null || map == null) return 0f;
        var heat = map.mapTemperature.OutdoorTemp;   {comment}
        float total = 0f;
        foreach (var thing in map.listerThings.AllThings)
        {{
            if (thing.def.useHitPoints && thing.HitPoints < thing.MaxHitPoints)
                total += thing.HitPoints * {factor};
        }}
        Log.Message("{key}");
        return Mathf.Clamp(total / (heat + 1f), 0f, 100f);
    }}
"""


def tending(name, extra=""):
    """A method of two halves of seven lines each, with room for a line between them."""
    return f"""    public void {name}(Pawn doctor, Pawn patient)
    {{
        var bed = patient.CurrentBed();
        if (bed == null || !doctor.CanReach(bed, PathEndMode.Touch, Danger.Some)) return;
        int done = 0;
        foreach (Hediff hediff in patient.health.hediffSet.hediffs)
            if (hediff.TendableNow()) done++;
        doctor.jobs.StartJob(JobMaker.MakeJob(JobDefOf.TendPatient, patient, bed));
        patient.needs.mood.thoughts.memories.TryGainMemory(ThoughtDefOf.Tended);
{extra}        float quality = doctor.GetStatValue(StatDefOf.MedicalTendQuality);
        if (quality < 0.2f) Messages.Message("poor", patient, MessageTypeDefOf.NegativeEvent);
        patient.health.hediffSet.DirtyCache();
        doctor.records.Increment(RecordDefOf.TimesTendedOther);
        bed.Notify_ColorChanged();
        Find.HistoryEventsManager.RecordEvent(new HistoryEvent(HistoryEventDefOf.TendedPatient));
        return;
    }}
"""


def write(root, files, config=None):
    root = Path(root)
    for relative, body in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"using Verse;\nnamespace Stand.In\n{{\npublic class {path.stem}\n{{\n{body}}}\n}}\n", encoding="utf-8")
    if config is not None:
        (root / "config").mkdir(exist_ok=True)
        (root / "config" / "code-repeats.json").write_text(json.dumps(config), encoding="utf-8")
    return root


def run(root, config=None, cache=None, **options):
    return repeats.find(Path(root), config or repeats.load_config(Path(root)), cache, **options)


def places(run_, family):
    return [(run_.files[m.file].path, run_.files[m.file].numbers[m.start]) for m in family.members]


class Families(unittest.TestCase):
    def test_two_copies_apart_in_names_strings_and_comments_are_one_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {"src/A.cs": warmth("Warmth", "KeyA"),
                        "src/B.cs": warmth("Coolness", "KeyB", comment="/* another comment */")})
            found = run(tmp)
        self.assertEqual(len(found.families), 1)
        family = found.families[0]
        self.assertEqual(family.kind, "copy")
        self.assertEqual(family.lines, 10)                           # the class's line too: its name is its own
        self.assertEqual(family.saving, 10)
        self.assertEqual(places(found, family), [("src/A.cs", 4), ("src/B.cs", 4)])

    def test_a_copy_with_a_changed_value_has_drifted_and_shows_where(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {"src/A.cs": warmth("Warmth", "KeyA"), "src/B.cs": warmth("Coolness", "KeyB"),
                        "src/C.cs": warmth("Damp", "KeyC", factor="0.25f")})
            found = run(tmp)
            family = found.families[0]
            self.assertEqual((family.kind, len(family.members)), ("drift", 3))
            texts = repeats.Texts(tmp)
            [row] = family.differing
            shown = [texts.line(found.files[m.file].path, found.files[m.file].numbers[i[0]]) for m, i in zip(family.members, row)]
        self.assertEqual(shown, ["total += thing.HitPoints * 0.5f;"] * 2 + ["total += thing.HitPoints * 0.25f;"])

    def test_a_line_put_in_one_copy_joins_the_two_halves_as_one_drifted_family(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {"src/A.cs": tending("Tend"), "src/B.cs": tending("Treat", extra="        patient.Notify_Tended();\n")})
            found = run(tmp)
        self.assertEqual(len(found.families), 1)
        family = found.families[0]
        self.assertEqual(family.kind, "drift")
        self.assertEqual(len(family.members[0].parts), 2)
        self.assertEqual(family.differing[-1][0], [])                 # the line A lacks
        self.assertEqual(len(family.differing[-1][1]), 1)             # and B's own

    def test_code_inside_a_comment_or_a_string_is_never_a_copy(self):
        commented = "/*\n" + warmth("Warmth", "K") + "*/\n"
        quoted = "    const string Text = @\"\n" + warmth("Warmth", "K").replace('"', "'") + "\";\n"
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {"src/A.cs": warmth("Warmth", "KeyA"), "src/B.cs": commented, "src/C.cs": quoted})
            found = run(tmp)
        self.assertEqual(found.families, [])

    def test_a_list_of_lines_of_one_shape_is_not_a_repeat(self):
        fields = "".join(f"    public static ThingDef Thing{i} = null;\n" for i in range(12))
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {"src/A.cs": fields, "src/B.cs": fields.replace("Thing", "Other")})
            found = run(tmp)
        self.assertEqual(found.families, [])


class LeftOnPurpose(unittest.TestCase):
    def test_an_accepted_family_is_silenced_with_its_reason_and_a_stale_entry_is_listed(self):
        config = {"accepted": [{"files": ["src/Kept"], "why": "each mod keeps its own on purpose"},
                               {"shape": "000000000000", "why": "gone since"}]}
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {"src/Kept/A.cs": warmth("Warmth", "KeyA"), "src/Kept/B.cs": warmth("Coolness", "KeyB")}, config)
            found = run(tmp)
        self.assertEqual(found.families, [])
        self.assertEqual([f.why for f in found.accepted], ["each mod keeps its own on purpose"])
        self.assertEqual(found.stale, [config["accepted"][1]])

    def test_an_entry_without_why_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, {}, {"accepted": [{"shape": "abc"}]})
            with self.assertRaisesRegex(repeats.RepeatsError, "why"):
                repeats.load_config(Path(tmp))


class Cache(unittest.TestCase):
    def test_a_second_run_reads_only_the_file_that_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write(Path(tmp) / "repo", {"src/A.cs": warmth("Warmth", "KeyA"), "src/B.cs": warmth("Coolness", "KeyB")})
            cache = Path(tmp) / "cache"
            self.assertEqual(run(root, cache=cache).read_now, 2)
            self.assertEqual(run(root, cache=cache).read_now, 0)
            changed = root / "src" / "B.cs"
            changed.write_text(changed.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            os.utime(changed, ns=(changed.stat().st_atime_ns, changed.stat().st_mtime_ns + 10_000_000))
            again = run(root, cache=cache)
        self.assertEqual(again.read_now, 1)
        self.assertEqual(len(again.families), 1)


class Command(unittest.TestCase):
    def test_its_json_lists_each_family_with_its_members_and_differences_and_never_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write(Path(tmp) / "repo", {"src/A.cs": warmth("Warmth", "KeyA"), "src/B.cs": warmth("Coolness", "KeyB"),
                                              "src/C.cs": warmth("Damp", "KeyC", factor="0.25f")})
            out = io.StringIO()
            code = cli.main(["repeats", "--root", str(root), "--cache", str(Path(tmp) / "cache"), "--json"], out=out)
        data = json.loads(out.getvalue())["data"]
        self.assertEqual(code, 0)
        self.assertEqual((data["families"], data["drifted"], data["waiting"]), (1, 1, 1))
        [family] = data["shown"]
        self.assertEqual(family["kind"], "drift")
        self.assertEqual([m["in"] for m in family["members"]], ["A.Warmth", "B.Coolness", "C.Damp"])
        self.assertEqual(family["differences"][0][2], [{"line": 14, "text": "total += thing.HitPoints * 0.25f;"}])

    def test_its_text_opens_on_the_top_families(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write(Path(tmp) / "repo", {"src/A.cs": warmth("Warmth", "KeyA"), "src/B.cs": warmth("Coolness", "KeyB")})
            out = io.StringIO()
            cli.main(["repeats", "--root", str(root), "--cache", str(Path(tmp) / "cache")], out=out)
        lines = out.getvalue().splitlines()
        self.assertTrue(lines[0].startswith("# Repeats in repo: 1 families"))
        self.assertTrue(any(line.startswith("- 10 lines in 2 places, copied") for line in lines[:12]))


if __name__ == "__main__":
    unittest.main()
