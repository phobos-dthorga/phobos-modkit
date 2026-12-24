"""packed: files kept compressed with zstd, checked before anything is let go (1.149.0)."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import packed

TEXT = b"a line of a trace that repeats\n" * 4000


class PackInPlaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.plain = self.folder / "trace.nettrace"
        self.plain.write_bytes(TEXT)

    def tearDown(self):
        self.temp.cleanup()

    def test_pack_keeps_the_bytes_and_removes_the_plain_file(self):
        target = packed.pack(self.plain)
        self.assertEqual(target, packed.packed_of(self.plain))
        self.assertFalse(self.plain.exists())
        self.assertLess(target.stat().st_size, len(TEXT) // 10)
        self.assertEqual(packed.read_bytes(self.plain), TEXT)
        self.assertEqual(packed.present(self.plain), target)
        self.assertEqual(list(self.folder.glob("*.partial")), [])

    def test_pack_again_is_harmless_and_nothing_there_is_refused(self):
        target = packed.pack(self.plain)
        self.assertEqual(packed.pack(self.plain), target)
        with self.assertRaises(packed.PackError):
            packed.pack(self.folder / "missing")

    def test_unpack_gives_the_plain_file_back_and_never_writes_over_one(self):
        target = packed.pack(self.plain)
        self.assertEqual(packed.unpack(target), self.plain)
        self.assertEqual(self.plain.read_bytes(), TEXT)
        self.assertTrue(target.is_file())
        with self.assertRaises(packed.PackError):
            packed.unpack(target)
        self.plain.unlink()
        packed.unpack(target, keep=False)
        self.assertFalse(target.exists())
        with self.assertRaises(packed.PackError):
            packed.unpack(self.plain)


    def test_a_file_that_changes_while_it_is_packed_is_kept(self):
        real = packed.packed_sha256

        def meanwhile(path):
            found = real(path)
            self.plain.write_bytes(TEXT + b"more")
            return found
        with mock.patch.object(packed, "packed_sha256", meanwhile), self.assertRaises(packed.PackError):
            packed.pack(self.plain)
        self.assertEqual(self.plain.read_bytes(), TEXT + b"more")
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["trace.nettrace"])

    def test_the_plain_file_goes_only_once_the_packed_one_is_on_the_disk_and_reads_back(self):
        done = []
        real_sync, real_read = os.fsync, packed.packed_sha256
        with mock.patch.object(packed.os, "fsync", lambda n: (done.append("disk"), real_sync(n))), \
                mock.patch.object(packed, "packed_sha256", lambda p: (done.append(f"read {self.plain.exists()}"), real_read(p))[1]):
            packed.pack(self.plain)
        self.assertEqual(done, ["disk", "read True"])
        self.plain.write_bytes(TEXT)
        packed.packed_of(self.plain).unlink()
        with mock.patch.object(packed, "packed_sha256", lambda p: "other"), self.assertRaises(packed.PackError):
            packed.pack(self.plain)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["trace.nettrace"])

    def test_too_little_room_and_a_missing_disk_are_refused_in_words(self):
        with mock.patch.object(packed.shutil, "disk_usage", lambda p: SimpleNamespace(free=packed.ROOM_LEFT)):
            with self.assertRaisesRegex(packed.PackError, "too little to pack"):
                packed.pack(self.plain)
        self.assertTrue(self.plain.is_file())
        with mock.patch.object(packed.Path, "exists", lambda p: False), self.assertRaisesRegex(packed.PackError, "is not there"):
            packed.check_room(self.folder / "gone", 1)

    def test_harder_keeps_the_bytes_and_the_times_and_never_grows(self):
        rows = b"".join(b"%d,%d\n" % (n, n * n % 9973) for n in range(60000))
        self.plain.write_bytes(rows)
        os.utime(self.plain, (1_700_000_000, 1_700_000_000))
        target = packed.pack(self.plain)
        before = target.stat().st_size
        saved = packed.repack(target)
        self.assertGreater(saved, 0)
        self.assertEqual(target.stat().st_size, before - saved)
        self.assertEqual(target.stat().st_mtime, 1_700_000_000)
        self.assertEqual(packed.read_bytes(self.plain), rows)
        self.assertEqual(packed.repack(target), 0)
        with self.assertRaises(packed.PackError):
            packed.repack(self.folder / "missing.zst")

    def test_a_long_window_is_one_every_reader_opens(self):
        for level, long in ((packed.LEVEL, True), (packed.STRONGEST, True), (22, False)):
            with self.subTest(level=level, long=long):
                self.plain.write_bytes(TEXT)
                target = packed.pack(self.plain, level, long)
                header = target.read_bytes()[:18]
                self.assertLessEqual(window_of(header), 1 << 27)
                target.unlink()

    def test_only_old_partials_of_ours_are_swept(self):
        old, new, theirs = (self.folder / n for n in ("a.zst.123.partial", "b.zst.124.partial", "download.partial"))
        for path in (old, new, theirs):
            path.write_bytes(b"x")
        for path in (old, theirs):
            os.utime(path, (1, 1))
        self.assertEqual(packed.sweep(self.folder), [("a.zst.123.partial", 1)])
        self.assertTrue(new.exists() and theirs.exists())


def window_of(header):
    """The window a zstd frame's header asks a reader for (RFC 8878, 3.1.1.1); one with a single segment asks for its content's."""
    if header[4] & 0x20:
        return 0
    exponent, mantissa = header[5] >> 3, header[5] & 7
    base = 1 << (10 + exponent)
    return base + base // 8 * mantissa


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.store = packed.Store(self.folder / "store")

    def tearDown(self):
        self.temp.cleanup()

    def _file(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_the_same_bytes_are_kept_once(self):
        first = self.store.put(self._file("a.txt", TEXT))
        second = self.store.put(self._file("b.txt", TEXT))
        self.assertEqual(first, second)
        self.assertEqual(first[1], len(TEXT))
        self.assertEqual(len(self.store.kept()), 1)
        self.assertEqual(list((self.folder / "store").rglob("*.partial")), [])

    def test_get_writes_a_kept_file_out_and_checks_it(self):
        sha, _ = self.store.put(self._file("a.txt", TEXT))
        out = self.store.get(sha, self.folder / "out" / "a.txt")
        self.assertEqual(out.read_bytes(), TEXT)
        with self.assertRaises(packed.PackError):
            self.store.get(sha, out)
        with self.assertRaises(packed.PackError):
            self.store.get("0" * 64, self.folder / "none.txt")

    def test_a_damaged_kept_file_fails_its_check(self):
        sha, _ = self.store.put(self._file("a.txt", TEXT))
        self.assertTrue(self.store.check(sha))
        self.store.path_of(sha).write_bytes(b"not zstd")
        self.assertFalse(self.store.check(sha))

    def test_let_go_removes_only_what_is_named(self):
        keep, _ = self.store.put(self._file("a.txt", TEXT))
        drop, _ = self.store.put(self._file("b.txt", b"other"))
        self.assertEqual(self.store.let_go([drop])[0], 1)
        self.assertEqual(set(self.store.kept()), {keep})


if __name__ == "__main__":
    unittest.main()
