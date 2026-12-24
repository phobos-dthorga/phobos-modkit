"""Older upload copies kept once each: put away beside the staging folder, built again on request, and never lost to a damaged store.
A made-up repository; nothing here reaches Steam."""
import json
import os
from pathlib import Path
import shutil
import unittest

import support  # noqa: F401
import test_steam_publish as base
from phobos_modkit import backup_archive as archives
from phobos_modkit.files import read_tree
from phobos_modkit.steam.publish import gallery, older, stage, upload
from phobos_modkit.steam.publish.project import PublishError


class OlderCopies(base.Publishing):
    def staged(self, at, say=None):
        """A candidate dated `at` seconds, so which is newest never rests on the clock."""
        folder, _ = stage.prepare(self.project, "Base", say)
        os.utime(folder, (at, at))
        return folder

    def test_only_the_newest_stays_a_folder(self):
        said = []
        first = self.staged(1_000_000)
        held = read_tree(first)
        second = self.staged(2_000_000, said.append)
        self.assertFalse(first.exists())
        self.assertTrue(second.is_dir())
        self.assertEqual(upload.newest_candidate(self.project, "Base"), second)
        kept = older.folder(self.project, "Base")
        self.assertFalse(kept.is_relative_to(self.project.staging()))
        self.assertEqual(archives.names(kept), [first.name])
        self.assertTrue(any("1 older upload copy" in line for line in said))
        again = older.rebuilt(self.project, first)
        self.assertEqual(read_tree(again), held)
        stage.verify(again)
        self.assertEqual(again.stat().st_mtime, 1_000_000)
        self.assertEqual(upload.newest_candidate(self.project, "Base"), second)
        # Put away once more, with the list already there.
        self.assertEqual(older.put_away(self.project, "Base"), [first.name])
        self.assertFalse(first.exists())

    def test_a_rebuilt_one_must_match_its_receipt(self):
        first = self.staged(1_000_000)
        receipt = self.project.path("receipts") / "Base" / "20261108-090000-0.3.0-create"
        receipt.mkdir(parents=True)
        good = base.stage.sha256((first / "manifest.json").read_bytes())
        for sum_, refused in (("0" * 64, True), (good, False)):
            (receipt / "receipt.json").write_text(json.dumps({"candidate": str(first), "manifestSha256": sum_}), encoding="utf-8")
            if first.exists():
                self.staged(2_000_000)
            if refused:
                with self.assertRaisesRegex(PublishError, "no longer matches the receipt"):
                    older.rebuilt(self.project, first)
                self.assertFalse(first.exists())
            else:
                self.assertTrue(older.rebuilt(self.project, first).is_dir())
        self.assertFalse([p for p in older.folder(self.project, "Base").iterdir() if p.name.endswith(archives.PARTIAL)])

    def test_a_damaged_store_loses_nothing(self):
        first = self.staged(1_000_000)
        second = self.staged(2_000_000)
        kept = older.folder(self.project, "Base")
        older.rebuilt(self.project, first)
        for file in (kept / archives.STORE).rglob("*.zst"):
            file.write_bytes(b"broken")
        said = []
        self.assertEqual(older.put_away(self.project, "Base", said.append), [])
        self.assertTrue(first.is_dir() and second.is_dir())
        self.assertIn("stays as it is", said[0])
        shutil.rmtree(first)
        with self.assertRaisesRegex(PublishError, "could not be built again"):
            older.rebuilt(self.project, first)
        self.assertFalse(first.exists())

    def test_nothing_moves_while_the_mod_is_being_sent(self):
        first = self.staged(1_000_000)
        with base.mock.patch.object(gallery.file_lock, "held", side_effect=gallery.file_lock.LockBusy("busy")):
            second = self.staged(2_000_000)
        self.assertTrue(first.is_dir() and second.is_dir())

    def test_a_path_never_kept_comes_back_as_it_is(self):
        missing = self.project.staging() / "Base" / "0.1.0-nothing"
        self.assertEqual(older.rebuilt(self.project, missing), missing.resolve())
        with self.assertRaisesRegex(PublishError, "Not a prepared candidate"):
            stage.verify(older.rebuilt(self.project, missing))


# The made-up repository's own tests run in their own file.
for _name in [n for n in dir(base.Publishing) if n.startswith("test")]:
    setattr(OlderCopies, _name, None)
del _name

if __name__ == "__main__":
    unittest.main()
