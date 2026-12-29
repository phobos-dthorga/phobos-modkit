"""1.356.0: evidence whose detail leaves out the name every note opens with, so no note can fit it. Every note here is made up."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import testpass, testpass_cli

DOC = """# Tests

| # | What it proves | What passes |
| --- | --- | --- |
| 1 | **A leak** | It leaks |
| 2 | **A lamp** | It lights |
"""


def note(detail, day=1, key="leak", variant="", **more):
    return {"key": key, "time": f"2026-11-{day:02}T10:00:00Z", "mod": "D'thorga Framework", "version": "0.1.0", "detail": detail,
            **({"variant": variant} if variant else {}), **more}


class Nameless(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        (self.root / "doc.md").write_text(DOC, encoding="utf-8")
        self.log = Path(folder.name) / "seen.jsonl"
        self.log.touch()
        self.environ = {"PHOBOS_MODKIT_CACHE": str(Path(folder.name) / "cache")}

    def write(self, *notes):
        with open(self.log, "a", encoding="utf-8", newline="") as fh:
            fh.writelines(json.dumps(n) + "\n" for n in notes)

    def ask(self, rows):
        (self.root / "config" / "test-evidence.json").write_text(json.dumps({"doc": "doc.md", "rows": rows}), encoding="utf-8")

    def run_report(self, *more):
        out = io.StringIO()
        code = testpass_cli.main(["report", "--root", str(self.root), "--seen", str(self.log), "--verdicts", str(self.root / "v"),
                                  "--decisions", str(self.root / "d"), *more], environ=self.environ, out=out)
        self.assertEqual(code, 0)
        return out.getvalue()

    def named(self):
        """What the report names, the same from what is kept as read afresh."""
        kept = self.run_report("--json")
        self.assertEqual(kept, self.run_report("--json", "--fresh"))
        return json.loads(kept)["data"]["nameless_evidence"]

    def test_it_is_named_with_the_newest_note_it_misses_and_the_detail_to_ask_for(self):
        self.ask({"1": {"parts": {"leaks": [{"key": "leak", "variant": "spill*", "detail": "FuelTank*"}], "any": ["leak"]}}, "2": ["lamp"]})
        self.write(note("small tank: FuelTank_1", 3, variant="spills"), note("big tank: fueltank_2: half full", 5, variant="spills"),
                   note("old tank: FuelTank_3", 1, variant="spills"), note("a tank: FuelTank_4", 9, variant="vents"),
                   note("a tank: Sphere", 9, variant="spills"), note("FuelTank_5", 9, variant="vents"))
        self.assertEqual(self.named(), [{"row": "1", "part": "leaks", "key": "leak", "variant": "spill*", "detail": "FuelTank*", "count": 3,
                                         "example": "big tank: fueltank_2: half full", "mend": "*: FuelTank*"}])
        said = self.run_report()
        self.assertIn("Evidence no note can fit", said)
        self.assertIn("| 1 | leaks | leak | `FuelTank*` | 3 | big tank: fueltank_2: half full | `*: FuelTank*` |", said)

    def test_the_detail_it_gives_instead_fits_every_note_it_missed(self):
        asked = testpass.Item("leak", detail="FuelTank")
        missed = [testpass.note_from(note(detail)) for detail in ("tank: FuelTank", "a [large] tank: fuelTANK")]
        self.assertEqual([(asked.matches(n), asked.nearly(n)) for n in missed], [(False, True)] * 2)
        mended = testpass.Item("leak", detail=testpass.Nameless("1", "", asked, 2, "").mend)
        self.assertTrue(all(mended.matches(n) for n in missed))

    def test_evidence_nothing_came_near_is_not_named(self):
        """No note yet is the usual reason a row shows nothing, and never a fault of the map."""
        self.ask({"1": [{"key": "leak", "detail": "FuelTank"}, {"key": "leak", "detail": "*Sphere"}, {"key": "leak", "variant": "vents"}],
                  "2": [{"key": "lamp", "detail": "lit"}]})
        self.write(note("tank: Pipe"), note("FuelTank_2"), note("tank: FuelTank_2"), note(""), note("tank: Pipe: FuelTank"))
        self.assertEqual(self.named(), [])
        self.assertNotIn("Evidence no note can fit", self.run_report())

    def test_one_note_that_fits_is_enough_whenever_it_came(self):
        self.ask({"1": [{"key": "leak", "detail": "FuelTank*", "expect": {"kg": "> 0"}}]})
        self.write(note("tank: FuelTank"))
        self.assertEqual([n["count"] for n in self.named()], [1])
        self.write(note("tank: FuelTank"))
        self.assertEqual([n["count"] for n in self.named()], [2])
        self.write(note("FuelTank"))                 # without its figure: off, but the words fit
        self.assertEqual(self.named(), [])
        self.write(note("tank: FuelTank", 9))
        self.assertEqual(self.named(), [])

    def test_notes_from_elsewhere_than_the_log_count_too(self):
        self.ask({"1": [{"key": "leak", "detail": "FuelTank"}]})
        self.write(note("tank: FuelTank"))

        def named(*extra):
            return [(n.count, n.example) for n in testpass.gather(self.root, [self.log], [], extra_notes=extra).nameless]
        self.assertEqual(named(note("saved tank: FuelTank", 2, source="save")), [(2, "saved tank: FuelTank")])
        self.assertEqual(named(note("FuelTank", source="save")), [])


if __name__ == "__main__":
    unittest.main()
