"""Search's recordings source (1.255.0): the methods in each kept performance recording, by mod, on recordings made up here."""
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401 - the import path
from phobos_modkit import search
from phobos_modkit.games.rimworld import perf_cli
from test_savings import NET, SEEN, STACKS, TICK, recording


class RecordingsSource(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.kept = Path(self.temp.name) / "kept"
        self.cache = Path(self.temp.name) / "cache"
        self.kept.mkdir()

    def keep(self, name, stacks, label=""):
        folder = self.kept / name
        folder.mkdir()
        recording(folder, stacks, {"label": label, "seconds": "60"})

    def source(self):
        return search.recordings_source(self.kept, perf_cli.INDEX_NAME, "Record one.")

    def test_no_recording_is_said_in_words(self):
        state = search.state(self.source(), self.cache, "rimworld")
        self.assertFalse(state["available"])
        self.assertEqual(state["reason"], "No performance recordings are kept yet. Record one.")

    def test_each_method_is_found_in_its_mod_with_its_recording(self):
        self.keep("20261204-190000-radio-busy", STACKS, label="radio busy")
        source = self.source()
        built = search.ensure(source, self.cache, "rimworld")
        self.assertEqual(built["state"], "built")
        found = search.overview([source], self.cache, "rimworld", search.parse("Each"))
        row = found["sources"][0]
        self.assertEqual(row["groups"], [{"name": "Example Radio", "count": 1}])
        items = search.group([source], self.cache, "rimworld", search.parse("Each"), search.RECORDINGS, "Example Radio")["items"]
        self.assertEqual(items[0]["name"], "Example.Radio.Net.Each")
        self.assertEqual(items[0]["target"], {"kind": "recording", "recording": "20261204-190000-radio-busy",
                                              "label": "radio busy", "method": "Example.Radio.Net.Each"})
        self.assertIn("recorded 2026-12-04 19:00:00", items[0]["label"])

    def test_the_recordings_label_never_matches_its_methods(self):
        self.keep("20261204-190000-radio-busy", [([TICK, NET, SEEN], 20)], label="busy")
        source = self.source()
        search.ensure(source, self.cache, "rimworld")
        found = search.overview([source], self.cache, "rimworld", search.parse("busy"))
        self.assertEqual(found["sources"][0]["count"], 0)

    def test_a_new_recording_builds_the_index_again(self):
        self.keep("20261204-190000-first", STACKS)
        source = self.source()
        search.ensure(source, self.cache, "rimworld")
        self.assertEqual(search.ensure(source, self.cache, "rimworld")["state"], "reused")
        self.keep("20261205-190000-second", STACKS)
        self.assertEqual(search.ensure(source, self.cache, "rimworld")["state"], "built")
        found = search.overview([source], self.cache, "rimworld", search.parse("Each"))
        self.assertEqual(found["sources"][0]["count"], 2)


if __name__ == "__main__":
    unittest.main()
