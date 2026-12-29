"""1.313.0: the notes read only from where the last look stopped (phobos-rimworld's slice sp-s3.1). The one promise: the answer from
what is kept is the answer with nothing kept, word for word. Every note here is made up."""
import io
import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import testpass, testpass_cli, testpass_tally

DOC = """# Tests

| # | What it proves | What passes |
| --- | --- | --- |
| 1 | **A thrown track** (Framework 0.2.0) | It stops |
| 2 | **A pump** (Framework 0.3.0) | It draws. **Seen working by the game, 1 Nov 2026; awaiting the owner's word.** |
| 3 | **In parts** | All of it |
| 4 | **A radio** | It speaks |
| 5 | **Words after a name** | They are read |
"""
CONFIG = {"doc": "doc.md", "versionNames": {"D'thorga Framework": "Framework"}, "prefixes": {},
          "watch": {"errors": "err", "sessions": "start"},
          "rows": {"1": ["track", {"key": "radio", "expect": {"V": "> 0"}, "must": {"W": ">= 300"}}], "2": [{"key": "pump", "expect": {"W": ">= 300"}}],
                   "3": {"parts": {"hot": [{"key": "stage", "variant": "hot"}, "pump"], "any": ["stage", {"key": "pump", "detail": "a*"}],
                               "a case": [{"key": "stage", "variant": "*o*"}]}},
                   "4": ["odd \u00e9 key", {"key": "radio", "detail": "*Lilien*"}],
                   "5": {"parts": {"never": [{"key": "stage", "detail": "x"}, {"key": "odd \u00e9 key", "variant": "hot", "detail": "\u706b"}],
                                   "once": [{"key": "track", "detail": "*b"}]}}},
          "shared": {"stage": "x", "pump": "x"},
          "order": [{"name": "hot first", "row": "3", "first": {"key": "stage", "variant": "hot"},
                     "then": {"key": "stage", "variant": "cold"}, "since": "0.2.0"}]}


def lines(count, seed):
    pick = random.Random(seed)
    found = []
    for n in range(count):
        line = {"time": f"2026-11-{pick.randint(1, 28):02}T10:{pick.randint(0, 59):02}:00Z",
                "key": pick.choice(["track", "pump", "stage", "odd \u00e9 key", "radio", "nobody", "err", "start"]), "mod": "D'thorga Framework",
                "version": pick.choice(["0.1.0", "0.2.0", "0.3.0"]), "detail": pick.choice(["a: x", "b", "Lilien: \u706b", ""])}
        for name, values in (("on", ["", "Thing1", "Thing2", "\u7adc3"]), ("variant", ["", "hot", "cold"]), ("kind", ["", "Pump"]),
                             ("save", ["", "Autosave-1"])):
            value = pick.choice(values)
            if value:
                line[name] = value
        if pick.random() < 0.6:
            line["values"] = {"W": pick.choice([0, 299, 300, 960]), "V": pick.choice([0, 1])}
        if pick.random() < 0.02:
            line["failed"] = True
        if line["key"] == "err":
            line["through"] = ["Tracks.Mend", pick.choice(["Tracks.Throw", "Pump.Draw"])]
        text = json.dumps(line, ensure_ascii=pick.random() < 0.3)
        found.append("not a note" if pick.random() < 0.02 else text)
    return found


class Kept(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        self.log = Path(folder.name) / "seen.jsonl"
        self.environ = {"PHOBOS_MODKIT_CACHE": str(Path(folder.name) / "cache")}
        (self.root / "doc.md").write_text(DOC, encoding="utf-8")
        self.map(CONFIG)
        self.read = 0

    def map(self, config):
        (self.root / "config" / "test-evidence.json").write_text(json.dumps(config), encoding="utf-8")

    def run_report(self, *more):
        """The report's JSON, and self.read: how many bytes of the log were gone through."""
        whole = testpass_tally._whole_lines
        self.read = 0

        def counted(fh, start, end):
            self.read += end - start
            return whole(fh, start, end)
        out = io.StringIO()
        with mock.patch.object(testpass_tally, "_whole_lines", counted):
            code = testpass_cli.main(["report", "--root", str(self.root), "--seen", str(self.log), "--verdicts", str(self.root / "v"),
                                      "--decisions", str(self.root / "d"), "--all", "--json", *more], environ=self.environ, out=out)
        self.assertEqual(code, 0)
        return out.getvalue()

    def same(self):
        kept = self.run_report()
        read = self.read
        self.assertEqual(kept, self.run_report("--fresh"))
        return read

    def test_the_answer_is_the_same_however_the_log_grew(self):
        data = ("\n".join(lines(400, 1)) + "\n").encode("utf-8")
        cuts = sorted(random.Random(2).sample(range(len(data)), 25)) + [len(data)]    # in the middle of lines, even of letters
        for cut in cuts:
            with self.subTest(cut=cut):
                self.log.write_bytes(data[:cut])
                self.same()
        self.assertEqual(self.same(), 0)                          # nothing new: nothing read

    def test_only_what_was_added_is_read(self):
        first = "\n".join(lines(300, 3)) + "\n"
        self.log.write_text(first, encoding="utf-8", newline="")
        self.same()
        more = "\n".join(lines(5, 4)) + "\n"
        with open(self.log, "a", encoding="utf-8", newline="") as fh:
            fh.write(more)
        self.assertEqual(self.same(), len(more.encode("utf-8")))

    def test_a_row_whose_words_changed_is_read_again_and_the_others_stand(self):
        self.log.write_text("\n".join(lines(300, 5)) + "\n", encoding="utf-8")
        self.same()
        changed = json.loads(json.dumps(CONFIG))
        changed["rows"]["2"][0]["expect"]["W"] = ">= 299"
        changed["rows"]["1"] = ["radio"]
        del changed["rows"]["3"]
        self.map(changed)
        with mock.patch.object(testpass_tally.RowTally, "add", autospec=True, side_effect=testpass_tally.RowTally.add) as added:
            self.run_report()
        self.assertEqual({tuple(call.args[0].wanted) for call in added.call_args_list}, {("pump",), ("radio",)})
        self.same()
        self.map(CONFIG)
        self.same()

    def test_an_order_rule_changed_is_judged_again(self):
        self.log.write_text("\n".join(lines(300, 6)) + "\n", encoding="utf-8")
        self.same()
        for change in ({"since": "0.3.0"}, {"first": {"key": "track"}}, {"name": "another", "row": "1"}):
            changed = json.loads(json.dumps(CONFIG))
            changed["order"][0].update(change)
            self.map(changed)
            self.same()

    def test_a_row_naming_a_newer_version_is_judged_again_without_reading(self):
        self.log.write_text("\n".join(lines(300, 7)) + "\n", encoding="utf-8")
        before = json.loads(self.run_report())["data"]["rows"][0]
        (self.root / "doc.md").write_text(DOC.replace("Framework 0.2.0", "Framework 0.3.0"), encoding="utf-8")
        after = json.loads(self.run_report())["data"]["rows"][0]
        self.assertEqual(self.read, 0)
        self.assertGreater(after["parts"][0]["stale"], before["parts"][0]["stale"])
        self.same()

    def test_a_log_replaced_or_cut_short_is_read_whole(self):
        self.log.write_text("\n".join(lines(300, 8)) + "\n", encoding="utf-8")
        self.same()
        for count, seed in ((400, 9), (50, 8), (0, 0)):
            with self.subTest(count=count):
                self.log.write_text("\n".join(lines(count, seed)) + "\n", encoding="utf-8")
                self.same()
        self.log.unlink()
        self.same()

    def test_a_kept_file_that_is_broken_or_older_is_written_again(self):
        self.log.write_text("\n".join(lines(100, 10)) + "\n", encoding="utf-8")
        self.same()
        file = next(Path(self.environ["PHOBOS_MODKIT_CACHE"]).glob("test-pass/*.sqlite"))
        file.write_bytes(b"not a database")
        self.same()
        self.assertEqual(self.same(), 0)
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(file)) as conn, conn:
            conn.execute("UPDATE tallies SET value = x'00' WHERE name = 'keys'")
        self.same()
        self.assertEqual(self.same(), 0)
        with mock.patch.object(testpass_tally, "WAY", testpass_tally.WAY + 1):
            self.assertGreater(self.same(), 0)
        self.assertEqual(self.same(), 0)             # each way keeps its own file: going back reads nothing again

    def test_two_runs_at_once_never_mix_their_readings(self):
        """The slower run read less of the log: its tallies must not be written over the faster one's."""
        text = lines(200, 11)
        self.log.write_text("\n".join(text[:100]) + "\n", encoding="utf-8")
        self.same()
        config = testpass.load_config(self.root)
        slow = testpass_tally.Kept(self.root, self.log, self.environ)
        save = slow.save

        def late(*args):
            with open(self.log, "a", encoding="utf-8") as fh:
                fh.write("\n".join(text[150:]) + "\n")
            self.run_report()
            save(*args)
        with open(self.log, "a", encoding="utf-8") as fh:
            fh.write("\n".join(text[100:150]) + "\n")
        with mock.patch.object(slow, "save", late):
            testpass.gather(self.root, [self.log], [], config, kept=slow)
        self.assertEqual(self.same(), 0)

    def test_the_newest_note_that_was_off_is_known_by_its_time_and_version(self):
        def pump(time, version, watts):
            return json.dumps({"time": time, "key": "pump", "mod": "D'thorga Framework", "version": version, "values": {"W": watts}})
        self.log.write_text("\n".join([pump("2026-11-02T10:00:00Z", "0.1.0", 1), pump("2026-11-01T10:00:00Z", "0.3.0", 1),
                                       pump("2026-11-03T10:00:00Z", "0.3.0", 900)]) + "\n", encoding="utf-8")
        part = testpass.gather(self.root, [self.log], []).checks["2"].parts[0]
        self.assertEqual((part.state, part.off, part.stale, part.off_newest), ("expected", 1, 1, ("2026-11-02T10:00:00Z", "0.1.0")))
        self.assertEqual(part.stale_last, ("D'thorga Framework", "0.1.0"))


if __name__ == "__main__":
    unittest.main()
