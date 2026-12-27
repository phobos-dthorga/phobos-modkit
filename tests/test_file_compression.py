"""A file system's own compression, and the places it is used on (1.341.0). Every file here is made up in a temporary folder; the
commands of Linux's file systems are stand-ins."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

import support  # noqa: F401  (the package on the import path)
from phobos_modkit import cleanup, file_compression as fc, safe_copies as sc, safe_copies_daily as daily, safe_copies_small as small
from test_safe_copies import SavesTests

BODY = b"<thing><def>Wall</def></thing>\n" * 60000          # about 1.9 MB
AT = datetime(2026, 11, 22, 3, tzinfo=timezone.utc)
OLD = (AT - timedelta(days=1)).timestamp()
KEY = "testgame/saves/PG17.rws"


def free():
    return None


def ntfs(path):
    return sys.platform == "win32" and fc.file_system(path) == "NTFS"


class TableTests(unittest.TestCase):
    def test_every_row_says_what_it_does_or_why_nothing_is_done(self):
        rows = fc.table()
        for row in rows["fileSystems"]:
            self.assertTrue(row["says"], row["name"])
            self.assertIn(row["way"], ("windows", "mark", None))
            self.assertEqual(row["way"] == "mark", "mark" in row, row["name"])
        self.assertEqual({"win32", "linux", "other"}, set(rows["others"]))

    def test_a_file_system_is_looked_up_on_its_own_system(self):
        self.assertEqual(fc.way_of("NTFS", "win32")["way"], "windows")
        self.assertIsNone(fc.way_of("ntfs3", "linux")["way"])
        self.assertEqual(fc.way_of("btrfs", "linux")["way"], "mark")
        for name in ("ext4", "zfs", "xfs", "f2fs"):
            self.assertIsNone(fc.way_of(name, "linux")["way"], name)
        self.assertIn("no way the tools know", fc.way_of("reiserfs", "linux")["says"])
        self.assertIn("NTFS", fc.way_of("exFAT", "win32")["says"])
        self.assertTrue(fc.way_of("apfs", "darwin")["says"])

    def test_a_mark_is_asked_for_folder_by_folder_and_a_refusal_is_in_words(self):
        asked = []

        def run(command, **_):
            asked.append(command)
            return subprocess.CompletedProcess(command, 0, "compression=zstd\n", "")

        row = fc.way_of("btrfs", "linux")
        fc.mark(row, "/x/y", run)
        self.assertEqual(asked, [["btrfs", "property", "set", "/x/y", "compression", "zstd"]])
        self.assertTrue(fc.is_marked(row, "/x/y", run))
        self.assertIsNone(fc.is_marked(fc.way_of("bcachefs", "linux"), "/x/y", run))
        with self.assertRaises(fc.CompressionError) as refused:
            fc.mark(row, "/x/y", lambda command, **_: subprocess.CompletedProcess(command, 1, "", "not allowed\n"))
        self.assertEqual(str(refused.exception), "not allowed")

    def test_every_folder_down_to_a_file_is_marked_since_a_mark_only_passes_to_new_ones(self):
        base = Path("/c")
        self.assertEqual(fc.folders_to_mark(base, [base / "a" / "b" / "x.sqlite", base / "y.sqlite"]),
                         [base, base / "a", base / "a" / "b"])


class PlacesTests(SavesTests):
    """The save tests' fixture, with a set that packs, and a cache holding an index."""

    def setUp(self):
        super().setUp()
        path = self.repo / "config" / "safe-copies.json"
        config = json.loads(path.read_text(encoding="utf-8"))
        config["sets"][-1]["packEarlier"] = True
        path.write_text(json.dumps(config), encoding="utf-8")
        self.games = self.base / "games.json"
        self.games.write_text(json.dumps({"schema_version": 1, "root": str(self.base),
                                          "games": [{"id": "testgame", "name": "Test", "repositories": ["repo"]}]}), encoding="utf-8")
        self.cache = self.base / "cache"
        self.index = self.cache / "saves" / "a.sqlite"
        self.index.parent.mkdir(parents=True)
        self.environ.update(PHOBOS_MODKIT_CACHE=str(self.cache), LOCALAPPDATA=str(self.base / "app"),
                            XDG_DATA_HOME=str(self.base / "app"))
        self.put(self.index, BODY)
        self.save = self.local / KEY
        self.put(self.save, BODY)

    def put(self, path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        os.utime(path, (OLD, OLD))

    def small(self, **more):
        return small.small(self.environ, str(self.games), now=AT, blocked=more.pop("blocked", free), **more)

    def row(self, answer, kind):
        return next(row for row in answer["places"] if row["kind"] == kind)

    def test_the_places_are_the_indexes_and_the_newest_copies_of_sets_that_pack(self):
        self.put(self.cache / "saves" / "tiny.sqlite", b"x" * 1000)
        self.put(self.cache / "saves" / "page.html", BODY)
        answer = self.small()
        self.assertEqual((answer["applied"], answer["started"]), (False, None))
        index, _, copy = answer["places"]
        self.assertEqual((index["files"], index["bytes"]), (1, len(BODY)))
        self.assertEqual((copy["files"], copy["folders"]), (1, [str(self.local / "testgame" / "saves")]))

    def test_a_steam_a_synced_and_a_source_folder_are_never_touched(self):
        self.assertIn("Steam", small.why_never(self.base / "steamapps" / "common"))
        (self.base / "synced" / ".stfolder").mkdir(parents=True)
        self.assertIn("synced", small.why_never(self.base / "synced" / "cache"))
        self.assertIn("made from", small.why_never(self.saves / "deeper", [self.saves.resolve()]))
        self.assertIsNone(small.why_never(self.cache, [self.saves.resolve()]))
        (self.cache / ".stfolder").mkdir()
        with mock.patch.object(fc, "shrink", return_value=1) as shrink:
            row = self.row(self.small(apply=True), "cache")
        self.assertIsNone(row["way"])
        self.assertIn("synced", row["why"])
        self.assertNotIn(mock.call(self.index), shrink.mock_calls)

    def test_nothing_is_done_while_a_game_runs_or_before_the_first_press(self):
        with mock.patch.object(fc, "shrink", return_value=1) as shrink:
            self.assertEqual(self.small(apply=True, blocked=lambda: "a game is running (X)")["refused"], "a game is running (X)")
            self.assertEqual(self.small(apply=True, daily=True)["places"], [])
            self.assertIsNone(daily.keep_small(self.environ, str(self.games), AT)["started"])
        shrink.assert_not_called()

    def test_a_linux_place_is_marked_by_its_file_system_and_the_room_is_not_guessed(self):
        marked = set()

        def run(command, **_):
            out = "btrfs" if command[0] == "findmnt" else ""
            if command[:3] == ["btrfs", "property", "set"]:
                marked.add(command[3])
            elif command[:3] == ["btrfs", "property", "get"] and command[3] in marked:
                out = "compression=zstd"
            return subprocess.CompletedProcess(command, 0, out, "")

        btrfs = fc.way_of("btrfs", "linux")
        with mock.patch.object(fc, "way_of", lambda *_, **__: btrfs), mock.patch.object(small.fc, "shrink") as shrink:
            row = self.row(self.small(apply=True, run=run), "cache")
            again = self.row(self.small(apply=True, run=run), "cache")
        shrink.assert_not_called()
        self.assertEqual(row["done"]["marked"], 2)
        self.assertEqual((row["disk"], row["small"], again["done"]["marked"]), (None, None, 0))
        self.assertIn(str(self.index.parent), marked)

    def test_the_command_says_what_would_be_done_and_off_leaves_them_alone_again(self):
        def said(*more):
            out = io.StringIO()
            with mock.patch.object(small.packing, "why_not_now", free):
                code = sc.main(["small", "--json", *more], out=out, environ=self.environ)
            return code, json.loads(out.getvalue())["data"]

        self.assertEqual(said("--games", str(self.games))[0], sc.EXIT_OK)
        sc._write_json(small.book_path(self.environ), {"started": "2026-12-27T00:00:00+00:00", "stays": {}})
        self.assertIsNone(said("--off")[1]["started"])
        self.assertIsNone(small.read_book(self.environ)["started"])

    def on_ntfs(self):
        if not ntfs(self.base):
            self.skipTest("only an NTFS disk keeps files small one by one")

    def test_windows_keeps_a_file_small_and_every_byte_and_its_time_stay(self):
        self.on_ntfs()
        answer = self.small(apply=True)
        for kind, path in (("cache", self.index), ("copy", self.save)):
            row = self.row(answer, kind)
            self.assertEqual((row["done"]["files"], row["done"]["failed"], row["small"], row["waiting"]), (1, [], 1, 0), kind)
            self.assertLess(row["disk"], len(BODY) / 4)
            self.assertEqual(path.read_bytes(), BODY)
            self.assertEqual(path.stat().st_mtime, OLD)
        self.assertEqual(self.row(self.small(apply=True, daily=True), "cache")["done"]["files"], 0, "done once only")
        self.index.write_bytes(BODY + b"more")
        os.utime(self.index, (OLD, OLD))
        self.assertEqual(fc.disk_size(self.index), len(BODY) + 4, "a file written again is plain")
        self.assertEqual(self.row(self.small(apply=True, daily=True), "cache")["done"]["files"], 1, "and is taken by the next run")

    def test_what_does_not_shrink_by_a_quarter_is_left_plain_and_not_tried_again(self):
        self.on_ntfs()
        self.put(self.index, os.urandom(2_000_000))
        half = self.cache / "saves" / "half.sqlite"
        self.put(half, os.urandom(1_800_000) + bytes(200_000))
        row = self.row(self.small(apply=True), "cache")
        self.assertEqual((row["done"]["files"], row["done"]["stayed"], row["stays"]), (0, 2, 2))
        self.assertGreater(row["staysShare"], small.WORTH)
        self.assertEqual(fc.disk_size(half), 2_000_000)
        with mock.patch.object(fc, "shrink", return_value=1) as shrink:
            self.small(apply=True)
        shrink.assert_not_called()

    def test_a_file_open_for_writing_just_written_or_in_use_waits(self):
        self.on_ntfs()
        with open(self.index, "r+b"):
            row = self.row(self.small(apply=True), "cache")
        self.assertEqual((row["done"]["files"], row["done"]["failed"]), (0, []))
        self.put(self.index.with_name("a.sqlite-wal"), b"")
        self.assertEqual(self.row(self.small(), "cache")["waiting"], 0)
        self.index.with_name("a.sqlite-wal").unlink()
        os.utime(self.index, (AT.timestamp(), AT.timestamp()))
        self.assertEqual(self.row(self.small(), "cache")["waiting"], 0)

    def test_it_stops_when_its_time_is_up_or_a_game_starts(self):
        self.on_ntfs()
        answer = self.small(apply=True, limit_s=0)
        self.assertEqual((answer["stopped"], self.row(answer, "cache")["done"]["files"]), ("its time for one run is up", 0))
        ticks = iter(range(0, 10_000, 60))
        looks = iter([None, "a game is running (X)"])
        answer = self.small(apply=True, blocked=lambda: next(looks), clock=lambda: next(ticks))
        self.assertEqual(answer["stopped"], "a game is running (X)")

    def test_status_and_cleanup_give_the_room_on_the_disk_beside_the_size(self):
        self.on_ntfs()
        self.put(self.saves / "PG17.rws", BODY)
        sc.run(self.repo, self.environ, now=AT)
        os.utime(self.save, (OLD, OLD))
        self.small(apply=True)
        rows = sc.status(self.repo, self.environ)[2]
        local = next(row for row in rows if row["set"] == "saves")["destinations"]["local"]
        self.assertLess(local["disk"], local["bytes"])
        items, _ = cleanup.cache_items(self.cache, {}, 0, AT.timestamp() + 1)
        item = next(one for one in items if one.path == self.index)
        self.assertEqual((item.plain, item.shared), (len(BODY), False))
        self.assertLess(item.size, len(BODY) / 4)


# The save tests PlacesTests inherits run in their own module.
for name in [name for name in dir(SavesTests) if name.startswith("test_")]:
    setattr(PlacesTests, name, None)


if __name__ == "__main__":
    unittest.main()
