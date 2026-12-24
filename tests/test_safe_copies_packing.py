"""safe-copies pack: earlier copies packed, and read in both forms (1.336.0). Every file here is made up in a temporary folder."""
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import unittest
from unittest import mock

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import packed, power_cut, safe_copies as sc, safe_copies_daily as daily, safe_copies_packing as packing
from test_safe_copies import SavesTests

KEY = "testgame/saves/PG17.rws"
BODY = b"<thing><def>Wall</def></thing>\n" * 2000


def free():
    return None


class PackingTests(SavesTests):
    """The fixture's saves, large enough to be worth packing. The save tests it inherits run again here, over a set that packs."""

    def setUp(self):
        super().setUp()
        path = self.repo / "config" / "safe-copies.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        config["sets"][-1]["packEarlier"] = True
        path.write_text(json.dumps(config), encoding="utf-8")
        self.area = self.local / sc.BOOK

    def save_large(self, times, first=0):
        """Saves and copies a few times over; returns each saved content, oldest first."""
        contents = []
        for moment in range(first, first + times):
            self.tick += 10**9
            path = self.saves / "PG17.rws"
            contents.append(BODY + str(self.tick).encode())
            path.write_bytes(contents[-1])
            os.utime(path, ns=(self.tick, self.tick))
            sc.run(self.repo, self.environ, now=datetime(2026, 11, 22, 1, moment, tzinfo=timezone.utc))
        return contents

    def pack(self, **more):
        return sc.pack_earlier(self.repo, self.environ, apply=True, blocked=free, **more)

    def forms(self):
        return sorted(p.name for p in (self.area / "earlier").rglob("PG17*"))

    def test_only_earlier_copies_are_packed_and_the_newest_stays_plain(self):
        contents = self.save_large(3)
        preview = sc.pack_earlier(self.repo, self.environ, blocked=free)
        self.assertEqual((preview["waiting"], preview["applied"], preview["started"]), (2, False, None))
        self.assertLess(preview["about"], preview["waitingBytes"] / 5)
        self.assertEqual(self.forms(), ["PG17.rws"] * 2)
        done = self.pack()
        self.assertEqual((done["done"]["files"], done["done"]["left"], done["done"]["failed"]), (2, 0, []))
        self.assertEqual(self.forms(), ["PG17.rws.zst"] * 2)
        self.assertEqual((self.local / KEY).read_bytes(), contents[-1])
        self.assertEqual(done["held"]["files"], 2)
        self.assertEqual(self.pack()["waiting"], 0)
        self.assertTrue((self.area / "earlier" / packing.NOTE).is_file())

    def test_a_packed_copy_counts_among_those_kept_and_goes_when_its_turn_comes(self):
        contents = self.save_large(3)
        self.pack()
        contents += self.save_large(1, first=3)
        self.assertEqual(self.forms(), ["PG17.rws", "PG17.rws.zst"])
        self.assertEqual(len(packing.read_book(self.area)["files"]), 1)
        self.assertEqual(sc.verify(self.environ)[0]["problems"], [])
        self.save_again("PG15.rws")
        self.save_again("PG16.rws")
        sc.run(self.repo, self.environ, now=datetime(2026, 11, 23, tzinfo=timezone.utc))
        local = next(d for d in sc.destinations(self.environ) if d.name == "local")
        kept = {e["key"]: e for e in sc.kept_only(sc.collect(self.repo, self.environ), local)}[KEY]
        self.assertEqual(kept["earlier"], 2)
        self.assertLess(kept["earlierBytes"], len(BODY) * 1.5)
        sc.let_go(self.repo, [KEY], self.environ, apply=True)
        self.assertEqual(self.forms(), [])
        self.assertEqual(packing.read_book(self.area)["files"], {})
        self.assertFalse((self.local / KEY).exists())

    def test_an_earlier_copy_comes_back_from_either_form(self):
        contents = self.save_large(3)
        times = sorted(m.name for m in (self.area / "earlier").iterdir())
        for number, pack in enumerate((False, True)):
            with self.subTest(packed=pack):
                if pack:
                    self.pack()
                to = self.base / f"back-{number}"
                sc.restore("testgame", "saves", to, environ=self.environ, earlier=times[0])
                self.assertEqual((to / "PG17.rws").read_bytes(), contents[0])
        with self.assertRaisesRegex(sc.SafeCopiesError, times[0]):
            sc.restore("testgame", "saves", self.base / "no", environ=self.environ, earlier="yesterday")
        with self.assertRaises(sc.SafeCopiesError):
            sc.restore("testgame", "saves", self.base / "no", environ=self.environ, earlier="../runs")

    def test_verify_finds_a_damaged_packed_copy_and_restore_refuses_it(self):
        self.save_large(2)
        self.pack()
        small = next((self.area / "earlier").rglob("*.zst"))
        small.write_bytes(packed.zstd.compress(BODY))
        self.assertEqual([p["problem"] for p in sc.verify(self.environ)[0]["problems"]], ["damaged: its hash differs"])
        with self.assertRaisesRegex(sc.SafeCopiesError, "damaged"):
            sc.restore("testgame", "saves", self.base / "x", environ=self.environ, earlier=small.parents[2].name)
        self.assertEqual([p for p in (self.base / "x").rglob("*") if p.is_file()], [])
        small.write_bytes(b"\0" * 100)
        self.assertEqual(len(sc.verify(self.environ)[0]["problems"]), 1)
        self.assertTrue(power_cut.judge(small)[0])
        small.unlink()
        self.assertEqual([p["problem"] for p in sc.verify(self.environ)[0]["problems"]], ["missing"])

    def test_it_waits_for_a_game_the_battery_and_the_owners_first_press(self):
        self.save_large(2)
        with mock.patch.object(packing, "_pack_one", side_effect=AssertionError("packed")):
            self.assertIsNone(self.pack(daily=True)["started"])
            for refusal in ("a game is running (x.exe)", "the PC is on battery"):
                found = sc.pack_earlier(self.repo, self.environ, apply=True, blocked=lambda r=refusal: r)
                self.assertEqual((found["refused"], found["applied"]), (refusal, False))
        self.assertIsNone(packing.read_book(self.area)["started"])
        self.assertEqual(packing.why_not_now(lambda: ["x.exe"], lambda: False), "a game is running (x.exe)")
        self.assertEqual(packing.why_not_now(list, lambda: True), "the PC is on battery")
        self.assertIsNone(packing.why_not_now(list, lambda: False))
        self.pack()
        self.save_large(1, first=2)
        self.assertEqual(self.pack(daily=True)["done"]["files"], 1)

    def test_a_run_stops_when_its_time_is_up_or_a_game_starts_and_leaves_the_rest(self):
        self.save_large(3)
        self.assertEqual(self.pack(limit_s=0)["done"]["left"], 2)
        ticks = iter(range(0, 10_000, packing.LOOK_EVERY_S))
        state = sc.read_state(self.local)
        waiting = packing.waiting(self.area, "testgame", ["saves"], state)
        done = packing.pack(self.area, waiting, "now", blocked=lambda: "a game is running", clock=lambda: next(ticks))
        self.assertEqual((done["files"], done["left"], done["stopped"]), (0, 2, "a game is running"))

    def test_a_pack_stopped_half_way_is_finished_and_recorded_by_the_next(self):
        self.save_large(3)
        first, second = sorted((self.area / "earlier").rglob("PG17.rws"))
        packed.pack(first)                                             # packed, never written down
        packed.packed_of(second).write_bytes(b"not whole")             # beside its plain file
        self.assertEqual(self.pack()["done"]["failed"], [])
        self.assertEqual(self.forms(), ["PG17.rws.zst"] * 2)
        self.assertEqual(len(packing.read_book(self.area)["files"]), 2)
        self.assertEqual(sc.verify(self.environ)[0]["problems"], [])

    def test_a_source_file_that_ends_in_zst_is_never_taken_for_another_packed(self):
        moment = self.area / "earlier" / "t"
        (moment / "g/s").mkdir(parents=True)
        (moment / "g/s/a.zst").write_bytes(b"its own")
        self.assertIsNone(packing.form_of(moment, "g/s/a", {"g/s/a.zst": {}}))
        self.assertIsNotNone(packing.form_of(moment, "g/s/a.zst", {"g/s/a.zst": {}}))
        self.assertIsNotNone(packing.form_of(moment, "g/s/a"))

    def test_old_run_records_are_packed_and_the_last_run_still_reads(self):
        self.save_large(3)
        before = sc.last_run(self.local)
        self.assertGreater(packing.pack_records(self.area, keep=1), 0)
        self.assertEqual(sc.last_run(self.local), before)
        self.assertEqual(len(list((self.area / "runs").glob("*.zst"))), 2)

    def test_the_command_previews_then_packs_and_says_so(self):
        self.save_large(2)
        said = {}
        with mock.patch.object(packing, "why_not_now", free):
            for apply in (False, True):
                out = io.StringIO()
                code = sc.main(["pack", "--root", str(self.repo), *(["--apply"] if apply else [])], out, self.environ)
                self.assertEqual(code, 0)
                said[apply] = out.getvalue()
        self.assertIn("Would pack 1", said[False])
        self.assertIn("Packed 1", said[True])

    def test_a_game_named_leaves_the_others_alone(self):
        self.save_large(2)
        for game, rows in (("other", 0), ("testgame", 1)):
            done = daily.pack_all(self.environ, apply=True, root=self.repo, game=game, blocked=free)
            self.assertEqual(len(done["lists"]), rows)
            self.assertEqual("PG17.rws.zst" in self.forms(), bool(rows))

    def test_every_games_saves_the_kit_lists_are_packed(self):
        kit = Path(__file__).resolve().parents[1]
        for path in sorted((kit / sc.LISTS).glob("*.json")):
            with self.subTest(path.stem):
                sets = sc.load_config(kit, path.stem).sets
                self.assertEqual([s.name for s in sets if s.pack_earlier], [s.name for s in sets if s.name.startswith("saves")])


if __name__ == "__main__":
    unittest.main()
