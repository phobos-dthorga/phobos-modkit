"""drive-space on made-up folders in a temporary directory, and on listings written by hand. No test looks at a whole real drive."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import drive_kinds, drive_space, drive_walk, manifest, mcp
from phobos_modkit.drive_walk import Listing

MB, GB = drive_space.MB, drive_space.GB
WINDOWS = sys.platform == "win32"


def made_up(folders):
    """A lister over a dict of path -> [(name, room, number, changed)] for files and [name] for folders; anything else is the Listing given."""
    def one(path):
        found = folders.get(path.replace("\\", "/"), Listing())
        if isinstance(found, Listing):
            found.names = found.names or [*found.folders, *(f[0] for f in found.files), *(p[0] for p in found.passed)]
            return found
        listing = Listing()
        for item in found:
            listing.names.append(item if isinstance(item, str) else item[0])
            if isinstance(item, str):
                listing.folders.append(item)
            else:
                name, room, *rest = item
                listing.files.append((name, room, rest[0] if rest else 0, rest[1] if len(rest) > 1 else 1000))
        return listing
    return one


def walked(folders, **options):
    kinds = drive_kinds.Kinds(own=options.pop("own", ()))
    tree = drive_walk.walk("X", kinds, listing=made_up(folders), **options)
    totals = dict(kinds.totals(tree))
    return drive_walk.add_up(tree), kinds, totals


def rooms(tree):
    return {tree.path(i).replace("\\", "/"): tree.room[i] for i in range(len(tree.name))}


class Walk(unittest.TestCase):
    def test_a_folder_holds_what_is_beneath_it(self):
        tree, _, _ = walked({"X": ["a", ("top.bin", 5 * MB)], "X/a": ["b", ("one", 100)], "X/a/b": [("two", 20 * MB, 0, 5000)]})
        self.assertEqual(rooms(tree), {"X": 25 * MB + 100, "X/a": 20 * MB + 100, "X/a/b": 20 * MB})
        self.assertEqual((tree.files[0], tree.folders[0], tree.newest[0]), (3, 2, 5000))
        self.assertEqual([f[1] for f in tree.large], ["two"])

    def test_a_file_with_several_names_counts_once_at_the_first_and_at_its_largest(self):
        """A name Windows has not caught up with keeps an older, smaller size."""
        for readers in (1, 6):
            tree, _, _ = walked({"X": ["z", "a", "m"], "X/z": [("late", 30 * MB, 7)], "X/a": [("early", 12 * MB, 7), ("own", 1, 8)],
                                 "X/m": [("small one", 40, 9), ("small two", 50, 9)]}, readers=readers)
            self.assertEqual(rooms(tree), {"X": 30 * MB + 51, "X/a": 30 * MB + 1, "X/m": 50, "X/z": 0})
            self.assertEqual([(f[1], f[2]) for f in tree.large], [("early", 30 * MB)])
            self.assertEqual((tree.shared, tree.shared_room), (2, 30 * MB + 50))

    def test_numbers_mean_nothing_where_a_file_has_one_name(self):
        tree, _, _ = walked({"X": [("a", 10, 7), ("b", 10, 7)]}, one_name=True)
        self.assertEqual(tree.room[0], 20)

    def test_what_cannot_be_read_is_said_and_the_rest_goes_on(self):
        tree, _, _ = walked({"X": ["shut", "open"], "X/shut": Listing(error="no leave"), "X/open": [("f", 3)]})
        self.assertEqual([(Path(p).name, w) for p, w in tree.unread], [("shut", "no leave")])
        self.assertEqual(tree.room[0], 3)

    def test_a_lister_that_breaks_never_leaves_the_walk_waiting(self):
        def broken(_path):
            raise ValueError("odd")
        self.assertEqual(drive_walk.walk("X", listing=broken).unread, [("X", "odd")])

    def test_links_other_drives_and_cloud_folders_are_passed_by(self):
        tree, _, _ = walked({"X": Listing(passed=[("l", drive_walk.LINK), ("d", drive_walk.MOUNT), ("c", drive_walk.CLOUD)])})
        self.assertEqual((tree.links, [Path(m).name for m in tree.mounts], tree.away, len(tree.name)), (1, ["d"], 1, 1))

    def test_a_file_dated_ahead_says_nothing_about_when_it_changed(self):
        tree, _, _ = walked({"X": [("future", 1, 0, 99_999_999_999), ("then", 1, 0, 1234)]})
        self.assertEqual(tree.newest[0], 1234)


class OnTheDisk(unittest.TestCase):
    """The real lister, on small folders made for it."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def walk(self):
        return drive_walk.add_up(drive_walk.walk(self.root))

    def test_a_link_is_never_followed_and_hard_links_count_once(self):
        with tempfile.TemporaryDirectory() as other:
            Path(other, "elsewhere.bin").write_bytes(b"x" * 500_000)
            Path(self.root, "in").mkdir()
            Path(self.root, "in", "file.bin").write_bytes(os.urandom(300_000))
            os.link(self.root / "in" / "file.bin", self.root / "second name.bin")
            if WINDOWS:
                subprocess.run(["cmd", "/c", "mklink", "/J", str(self.root / "door"), other], stdout=subprocess.DEVNULL, check=True)
            else:
                os.symlink(other, self.root / "door")
            tree = self.walk()
            if WINDOWS:
                os.rmdir(self.root / "door")
        self.assertEqual((tree.links, tree.shared), (1, 1))
        self.assertTrue(300_000 <= tree.room[0] < 320_000, tree.room[0])

    def test_a_file_with_room_it_does_not_take(self):
        """A file of 50 MB with nothing written in it: its length is no measure of its room."""
        path = self.root / "hollow.bin"
        path.touch()
        if WINDOWS:
            subprocess.run(["fsutil", "sparse", "setflag", str(path)], stdout=subprocess.DEVNULL, check=True)
        os.truncate(path, 50 * MB)
        self.assertLess(self.walk().room[0], 5 * MB)

    @unittest.skipUnless(WINDOWS, "Windows' own packing")
    def test_a_file_windows_keeps_packed_takes_its_packed_room(self):
        path = self.root / "packed.txt"
        path.write_bytes(b"the same words again " * 100_000)
        subprocess.run(["compact", "/c", "/exe:xpress16k", str(path)], stdout=subprocess.DEVNULL, check=True)
        self.assertTrue(0 < self.walk().room[0] < 1_000_000, self.walk().room[0])

    def test_reading_changes_nothing(self):
        path = self.root / "kept.txt"
        path.write_text("as it was", encoding="utf-8")
        os.utime(path, (1_000_000_000, 1_000_000_000))
        self.walk()
        self.assertEqual((path.stat().st_atime, path.stat().st_mtime, os.listdir(self.root)), (1_000_000_000, 1_000_000_000, ["kept.txt"]))


    @unittest.skipUnless(WINDOWS, "Windows' lower door")
    def test_asking_only_for_what_is_on_the_disk_gives_the_same_where_all_of_it_is(self):
        for name in ("one", "two"):
            Path(self.root, name).write_bytes(b"x" * 9000)
        Path(self.root, "empty").mkdir()
        reader = drive_walk._Windows()
        self.assertEqual(reader.entries(str(self.root), True), reader.entries(str(self.root)))
        self.assertEqual(reader.entries(str(self.root / "empty"), True), [])
        self.assertEqual([f[0] for f in reader.listing(str(self.root) + drive_walk.PARTLY).files], ["one", "two"])


@unittest.skipUnless(WINDOWS, "Windows' marks")
class CloudMarks(unittest.TestCase):
    """What a sync program's files look like in a listing, by the marks Windows gives them."""

    def listing(self, *entries):
        reader = drive_walk._Windows()
        with mock.patch.object(reader, "entries", return_value=list(entries)), mock.patch.object(reader, "packed_size", side_effect=AssertionError):
            return reader.listing("X:\\")

    def test_a_file_only_online_takes_no_room_and_is_never_asked_about(self):
        found = self.listing(("film.mp4", 0, 900, 0, 0x400 | 0x400000 | 0x1000, 0x9000601A, 1), ("here.txt", 0, 100, 104, 0x20, 0, 2))
        self.assertEqual(([f[:2] for f in found.files], found.online, found.online_files), ([("film.mp4", 0), ("here.txt", 104)], 900, 1))

    def test_a_folder_listed_online_only_is_not_opened_but_one_that_is_here_is(self):
        found = self.listing(("away", 0, 0, 0, 0x10 | 0x400 | 0x40000, 0x9000601A, 1), ("synced", 0, 0, 0, 0x10 | 0x400, 0x9000601A, 2),
                             ("junction", 0, 0, 0, 0x10 | 0x400, 0xA0000003, 3), ("partly", 0, 0, 0, 0x10 | 0x400000, 0, 4))
        self.assertEqual((found.folders, found.partly, found.passed), (["synced", "partly"], {"partly"}, [("away", drive_walk.CLOUD), ("junction", drive_walk.LINK)]))


class KindsOfThings(unittest.TestCase):
    def test_the_table_is_sound(self):
        table = drive_kinds.table()
        for row in table["folders"] + table["files"]:
            self.assertIn(row["kind"], table["kinds"])
            self.assertTrue({"name", "under", "has", "hasEnding", "endings", "names"} & set(row), row)
            for value in [row.get("name", ""), row.get("under", ""), *row.get("has", []), *row.get("beside", []), *row.get("endings", [])]:
                self.assertEqual(value, value.casefold())
        for kind in table["kinds"].values():
            self.assertNotRegex(kind["says"].lower(), r"safe to delete|can be deleted|you can delete")

    def test_each_is_told_by_its_name_its_place_or_what_is_in_it(self):
        big = 20 * MB
        tree, kinds, totals = walked({
            "X": ["work", "games", "bin", ("pagefile.sys", big)],
            "X/bin": [("mine", big)],
            "X/work": ["app", "target"],
            "X/work/app": [".git", "node_modules", "target", "src", ("Cargo.toml", 1), ("film.mp4", big)],
            "X/work/app/.git": [("pack", big), ("inside.zip", big)],
            "X/work/app/node_modules": ["target", ("x", big)],
            "X/work/app/target": [("out", big)],
            "X/work/app/src": [("code", 1)],
            "X/work/target": [("not a build", big)],
            "X/games": ["steamapps"], "X/games/steamapps": ["common", "workshop"], "X/games/steamapps/common": ["Some Game"],
            "X/games/steamapps/common/Some Game": [("movie.mp4", big)],
            "X/games/steamapps/workshop": ["content"], "X/games/steamapps/workshop/content": ["1234"],
            "X/games/steamapps/workshop/content/1234": [("mod", big)]})
        found = {tree.path(i).replace("\\", "/"): k for i, k in enumerate(tree.kind) if k}
        self.assertEqual(found, {
            "X/work/app": "repository", "X/work/app/.git": "git-history", "X/work/app/node_modules": "node-modules", "X/work/app/target": "build-output",
            "X/games/steamapps/common/Some Game": "steam-game", "X/games/steamapps/workshop/content/1234": "steam-workshop"})
        self.assertEqual(totals, {None: 2 * big, "system-data": big, "repository": 2, "video": big, "git-history": 2 * big, "node-modules": big,
                                  "build-output": big, "steam-game": big, "steam-workshop": big})
        self.assertEqual(sum(totals.values()), tree.room[0], "each byte under one kind")

    def test_the_tool_kits_own_folders(self):
        tree, _, _ = walked({"X": ["cache"], "X/cache": ["node_modules"]}, own=[os.path.join("X", "cache")])
        self.assertEqual(tree.kind[1:], ["tool-cache", None])


class Fullness(unittest.TestCase):
    def test_two_steps_by_whichever_is_less(self):
        for total, free, state in ((932, 7.2, "nearly"), (1862, 98, "fine"), (466, 63, "fine"), (466, 40, "low"), (1862, 49, "low"), (1862, 19, "nearly"),
                                   (120, 13, "fine"), (120, 11, "low"), (120, 5.9, "nearly"), (0, 0, "fine")):
            self.assertEqual(drive_space.state(total * GB, free * GB), state, (total, free))

    def test_the_drives_of_linux(self):
        mounts = ("sysfs /sys sysfs rw 0 0\n/dev/sda2 / ext4 rw 0 0\n/dev/sda1 /boot/efi vfat rw 0 0\n/dev/loop3 /snap/x/1 squashfs ro 0 0\n"
                  "/dev/sdb1 /media/me/My\\040Disk exfat rw 0 0\n/dev/sda2 /var/lib/snapd ext4 rw 0 0\nnas:/share /mnt/nas nfs rw 0 0\n")
        found = drive_space.linux_drives(mounts, {"/dev/sda2": "1-2-3"}, lambda place: (100, 40, 55))
        self.assertEqual([(d.root, d.system, d.one_name, d.used) for d in found], [("/", "ext4", False, 55), ("/media/me/My Disk", "exfat", True, 55)])

    def test_a_drive_by_letter_or_by_a_folder_on_it(self):
        roots = ("C:\\", "D:\\") if WINDOWS else ("/", "/home")
        known = [drive_space.Drive(r, r, r) for r in roots]
        for text, at in ((("d", 1), ("D:", 1), ("c:/Users/me", 0)) if WINDOWS else (("/", 0), ("/home/me", 1), ("/homework", 0))):
            self.assertEqual(drive_space.drive_of(text, known).root, roots[at], text)
        if WINDOWS:
            with self.assertRaises(drive_space.DriveError):
                drive_space.drive_of("Q:", known)


class Command(unittest.TestCase):
    """The command over one made-up drive, whose files change between looks."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.environ = support.isolated_environ(temp.name)
        self.root = "X:\\" if WINDOWS else "/made-up"
        self.drive = drive_space.Drive(self.root, "X:", "abc", "Made up", "NTFS", 1000 * GB, 7 * GB)
        self.now = 1_800_000_000
        self.folders = {"": ["films", "work", ("small", 5)], "films": [("a.mkv", 300 * GB), ("b.mkv", 200 * GB)], "work": ["deep", ("notes", 11 * MB)],
                        "work/deep": [("data", 50 * GB)]}
        lister = lambda _root: (lambda path: made_up(self.folders)(path[len(self.root):].replace("\\", "/").strip("/")), self.root)  # noqa: E731
        for patch in (mock.patch.object(drive_space, "drives", lambda: [self.drive]), mock.patch.object(drive_walk, "lister", lister),
                      mock.patch.object(drive_space, "drive_of", lambda *_: self.drive)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_it(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stderr", err), mock.patch.object(drive_space.time, "time", lambda: self.now):
            self.assertEqual(drive_space.main([*argv], self.environ, out), code, err.getvalue())
        return json.loads(out.getvalue())["data"] if "--json" in argv else out.getvalue() + err.getvalue()

    def names(self, data):
        return [(i["name"], i["bytes"]) for i in data["level"]["items"]]

    def test_a_look_is_kept_and_opened_level_by_level(self):
        self.assertIn("has not been looked at yet", self.run_it("open", "X:", code=1))
        data = self.run_it("look", "X:", "--json")
        self.assertEqual(self.names(data), [("films", 500 * GB), ("work", 50 * GB + 11 * MB)])
        self.assertEqual((data["level"]["restBytes"], data["counted"], data["changed"]), (5, 550 * GB + 11 * MB + 5, None))
        self.assertEqual([i["name"] for i in data["largest"]], ["a.mkv", "b.mkv", "data", "notes"])
        self.assertEqual({k["kind"]: k["bytes"] for k in data["kinds"]}["video"], 500 * GB)
        self.folders = {}
        level = self.run_it("open", "X:", "--at", os.path.join("WORK", "deep"), "--json")["level"]
        self.assertEqual(([c["name"] for c in level["crumbs"]], level["at"], level["items"][0]["name"]), (["work", "deep"], os.path.join("work", "deep"), "data"))
        self.assertIn("is not among the folders", self.run_it("open", "X:", "--at", "gone", code=1))

    def test_the_way_to_where_the_room_divides(self):
        self.folders = {"": ["a", ("x", 11 * MB)], "a": ["b"], "a/b": ["c"], "a/b/c": ["d", "e"], "a/b/c/d": [("f", 5 * GB)], "a/b/c/e": [("g", 4 * GB)]}
        self.assertEqual(self.run_it("look", "X:", "--json")["level"]["branchesAt"], {"at": os.path.join("a", "b", "c"), "name": "c", "bytes": 9 * GB})
        self.assertIsNone(self.run_it("open", "X:", "--at", os.path.join("a", "b", "c"), "--json")["level"]["branchesAt"])

    def test_what_changed_is_named_where_it_happened(self):
        self.run_it("look", "X:")
        self.now += 86400
        self.folders = {"": ["films", "work", "new"], "films": [("a.mkv", 300 * GB)], "work": ["deep"], "work/deep": [("data", 80 * GB), ("bits", 9 * MB)],
                        "new": [(f"n{i}", 9 * MB) for i in range(20)]}
        self.drive.free = 100 * GB
        changed = self.run_it("changed", "X:", "--json")["changed"]
        self.assertIsNone(changed, "one look has nothing to compare with")
        changed = self.run_it("look", "X:", "--json")["changed"]
        self.assertEqual([(os.path.relpath(i["path"], self.root), i["change"]) for i in changed["items"]],
                         [(os.path.join("films", "b.mkv"), -200 * GB), (os.path.join("work", "deep", "data"), 30 * GB), ("new", 180 * MB)])
        self.assertEqual((changed["since"], changed["free"]), (1_800_000_000, 93 * GB))
        self.assertIn("93.0 GB more free", self.run_it("changed", "X:"))

    def test_a_recent_answer_is_enough_when_asked_for_one(self):
        self.run_it("look", "X:")
        self.now += 3600
        self.assertEqual(self.run_it("look", "X:", "--if-older-than", "24", "--json")["takenAt"], 1_800_000_000)
        self.assertEqual(self.run_it("look", "X:", "--if-older-than", "0.5", "--json")["takenAt"], 1_800_003_600)

    def test_an_answer_that_cannot_be_kept_is_still_shown(self):
        whole = drive_space.write_look
        kept = str(drive_space.cache.folder(drive_space.FOLDER, environ=self.environ))

        def full(path, *rest):
            if str(path).startswith(kept):
                raise OSError(28, "No space left on device")
            return whole(path, *rest)
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(tempfile, "tempdir", temp):
            # Another program's file, by the name the answer would have: the system's temporary folder is everybody's.
            (Path(temp) / f"{self.now}.sqlite").write_text("somebody's", encoding="utf-8")
            with mock.patch.object(drive_space, "write_look", full):
                said = self.run_it("look", "X:")
            self.assertEqual([p.read_text(encoding="utf-8") for p in Path(temp).iterdir()], ["somebody's"])
        self.assertIn("could not be kept (No space left on device)", said)
        self.assertIn("films", said)

    def test_no_room_anywhere_is_said_in_words(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(tempfile, "tempdir", temp):
            with mock.patch.object(drive_space, "write_look", side_effect=OSError(28, "No space left on device")):
                self.assertIn("nowhere to put the answer", self.run_it("look", "X:", code=1))
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_the_words_say_what_was_done(self):
        said = self.run_it("look", "X:")
        for words in ("**X: is nearly full: 7.0 GB free of 1,000.0 GB.**", "Nothing was deleted", "a video", "first look at this drive"):
            self.assertIn(words, said)

    def test_room_that_could_not_be_read_is_said_first_when_it_is_much(self):
        data = self.run_it("look", "X:", "--json")
        self.assertEqual((data["gapMatters"], data["gap"]), (True, 993 * GB - data["counted"]))
        self.assertIn("could not be told apart", self.run_it("look", "X:"))
        self.now += 5
        self.drive.free = 1000 * GB - data["counted"] - GB
        self.assertNotIn("could not be told apart", self.run_it("look", "X:"))

    def test_drives_need_no_look(self):
        self.assertEqual(self.run_it("drives", "--json")["drives"][0]["lastLook"], None)
        self.run_it("look", "X:")
        only = self.run_it("drives", "--json")["drives"][0]
        self.assertEqual((only["lastLook"], only["state"]), (1_800_000_000, "nearly"))

    def test_no_report_reaches_an_ai_program(self):
        described = manifest.describe("drive-space", ".drive_space", "")
        self.assertEqual({r["effect"] for r in described["reports"]}, {"reads"})
        self.assertEqual(mcp.catalogue(True, {"commands": [described]}, True), [])


class LettingGo(unittest.TestCase):
    def test_the_newest_few_then_one_a_week(self):
        day = drive_space.DAY
        times = [1000 * 7 * day - i * day for i in range(200)]
        gone = set(drive_space.to_let_go(times))
        left = [t for t in times if t not in gone]
        self.assertEqual(left[:7], times[:7])
        self.assertLessEqual(len(left), drive_space.NEWEST + drive_space.WEEKS + drive_space.NEWEST)
        self.assertEqual(len({t // (7 * day) for t in left[7:]}), len(left[7:]))
        self.assertGreater(times[0] - left[-1], 40 * day)


class OddNames(unittest.TestCase):
    def test_half_a_character_is_still_kept(self):
        tree, kinds, totals = walked({"X": [("bad\ud83d.bin", 20 * MB)]})
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "1.sqlite")
            drive_space.write_look(path, {"format": 1, "root": "X"}, drive_space.rows_of(tree, kinds), list(totals.items()), [], [])
            with closing(drive_space.Look(path)) as look:
                self.assertEqual(look.inside(0)[0]["name"], "bad?.bin")


if __name__ == "__main__":
    unittest.main()
