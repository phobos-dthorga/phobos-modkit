"""install_copies: the copies the Companion's installer makes, kept once and thinned (1.390.0)."""
from datetime import datetime, timedelta
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import install_copies, records

NOW = datetime(2027, 1, 1, 12, 0)


class InstallCopiesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.environ = {"HOME": str(self.base), "USERPROFILE": str(self.base), "PHOBOS_DOCUMENTS": str(self.base / "Papers")}
        self.where = install_copies.folder(None, self.environ)

    def tearDown(self):
        self.temp.cleanup()

    def _copy(self, name, own="", done="yes"):
        data = self.where / name / "Local"
        (data / "screen-notes").mkdir(parents=True)
        (data / "screen-notes" / "picture.png").write_bytes(b"the same in every copy" * 500)
        (data / "settings.json").write_text(json.dumps({"own": own or name}), encoding="utf-8")
        if done:
            (self.where / name / install_copies.DONE).write_text(f"[copy]\nwhole={done}\n", encoding="ascii")
        return self.where / name

    def _names(self):
        return [c["name"] for c in install_copies.copies(self.where)]

    def _thin(self, typed=None, now=NOW):
        found = install_copies.plan(None, self.environ, now)
        return install_copies.thin(found["plan"], len(found["going"]) if typed is None else typed, None, self.environ, now)

    def test_they_are_in_documents_where_windows_keeps_it(self):
        self.assertEqual(self.where, self.base / "Papers" / "Dthorga Companion records" / "Before installs")
        self.assertEqual(install_copies.plan(None, self.environ, NOW)["copies"], [])

    def test_the_newest_five_and_the_last_of_each_day_for_two_weeks_stay(self):
        today = [f"20270101-0{h}0000" for h in range(1, 8)]
        days = ["20261231-090000", "20261231-230000", "20261219-120000", "20261218-120000", "20261101-120000"]
        kept = install_copies.kept_names(today + days, NOW)
        self.assertEqual([n for n in kept if kept[n] == "newest"], today[:1:-1])
        self.assertEqual([n for n in kept if kept[n] == "day"], ["20261231-230000", "20261219-120000"])

    def test_folding_keeps_each_file_once_and_a_copy_comes_back_as_it_was(self):
        for hour in (1, 2, 3):
            self._copy(f"20270101-0{hour}0000")
        self.assertFalse(any(c["folded"] for c in install_copies.fold(None, self.environ, now=NOW)["copies"]))
        self.assertEqual(install_copies.plan(None, self.environ, NOW)["plain"], 3)
        done = install_copies.fold(None, self.environ, apply=True, now=NOW)
        self.assertTrue(all(c["folded"] for c in done["copies"]))
        self.assertFalse(any((self.where / name).exists() for name in self._names()))
        self.assertEqual(done["store"]["files"], 5)         # the picture and copy.ini once, the settings of each
        into = self.base / "back"
        records.restore("20270101-020000", str(into), str(self.where), self.environ)
        self.assertEqual(json.loads((into / "Local" / "settings.json").read_text(encoding="utf-8")), {"own": "20270101-020000"})
        self.assertEqual(len((into / "Local" / "screen-notes" / "picture.png").read_bytes()), 11000)

    def test_a_copy_that_may_still_be_being_written_is_left(self):
        self._copy("20270101-113000", done=None)
        fold = install_copies.fold(None, self.environ, apply=True, now=NOW)
        self.assertIn("still be being written", fold["copies"][0]["refusal"])
        self.assertTrue((self.where / "20270101-113000").is_dir())
        later = install_copies.fold(None, self.environ, apply=True, now=NOW + timedelta(hours=1))
        self.assertTrue(later["copies"][0]["folded"])

    def test_a_folder_stays_when_a_kept_file_does_not_read_back(self):
        self._copy("20270101-010000")
        with mock.patch.object(install_copies.Store, "check", return_value=False):
            fold = install_copies.fold(None, self.environ, apply=True, now=NOW)
        self.assertIn("did not read back", fold["copies"][0]["refusal"])
        self.assertTrue((self.where / "20270101-010000" / "Local" / "settings.json").is_file())
        self.assertFalse((self.where / "20270101-010000.json").exists())

    def test_a_folder_stays_when_a_file_comes_while_it_is_folded(self):
        copy = self._copy("20270101-010000")
        check = install_copies.Store.check

        def late(store, sha):
            (copy / "Local" / "late.json").write_text("{}", encoding="utf-8")
            return check(store, sha)

        with mock.patch.object(install_copies.Store, "check", late):
            fold = install_copies.fold(None, self.environ, apply=True, now=NOW)
        self.assertIn("changed meanwhile", fold["copies"][0]["refusal"])
        self.assertTrue((copy / "Local" / "late.json").is_file())

    def test_a_fold_cut_short_is_finished_and_never_loses_its_list(self):
        copy = self._copy("20270101-010000")
        with mock.patch.object(install_copies.shutil, "rmtree", side_effect=OSError("held open")):
            install_copies.fold(None, self.environ, apply=True, now=NOW)
        (copy / "Local" / "settings.json").unlink()          # the folder had begun to go
        with mock.patch.object(install_copies.Store, "check", return_value=False):
            install_copies.fold(None, self.environ, apply=True, now=NOW)
        self.assertTrue((self.where / "20270101-010000.json").is_file())
        self.assertEqual(self._names(), ["20270101-010000"])
        self.assertTrue(install_copies.fold(None, self.environ, apply=True, now=NOW)["copies"][0]["folded"])
        into = self.base / "back"
        records.restore("20270101-010000", str(into), str(self.where), self.environ)
        self.assertTrue((into / "Local" / "settings.json").is_file())

    def test_a_path_longer_than_windows_usually_takes_is_kept_too(self):
        copy = self._copy("20270101-010000")
        deep = install_copies._long(copy / "Local" / Path(*["a-folder-with-a-long-name-" + "x" * 30] * 6))
        os.makedirs(deep)
        with open(os.path.join(deep, "before.json"), "w", encoding="utf-8") as out:
            out.write("{}")
        self.assertTrue(install_copies.fold(None, self.environ, apply=True, now=NOW)["copies"][0]["folded"])
        listing = json.loads((self.where / "20270101-010000.json").read_text(encoding="utf-8"))
        self.assertTrue(any(e["path"].endswith("before.json") for e in listing["entries"]))

    def test_thinning_takes_only_what_was_listed_and_counted(self):
        for day in range(1, 9):
            self._copy(f"202611{day:02d}-120000")
        self._copy("20270101-110000")
        for typed in (3, 5, 0):
            with self.assertRaisesRegex(records.RecordsError, "4 copies would go; nothing was deleted"):
                self._thin(typed)
        token = install_copies.plan(None, self.environ, NOW)["plan"]
        self._copy("20270101-113000")
        with self.assertRaisesRegex(records.RecordsError, "have changed since"):
            install_copies.thin(token, 4, None, self.environ, NOW)
        self.assertEqual(len(self._names()), 10)
        done = self._thin()
        self.assertEqual(sorted(done["deleted"]), [f"202611{day:02d}-120000" for day in range(1, 6)])
        self.assertGreater(done["freed"], 5 * 11000)
        self.assertEqual(len(self._names()), 5)
        with self.assertRaisesRegex(records.RecordsError, "no copy to thin"):
            install_copies.thin("x", 0, None, self.environ, NOW)

    def test_thinning_a_folded_copy_leaves_the_others_whole(self):
        for day in range(1, 8):
            self._copy(f"202611{day:02d}-120000")
        install_copies.fold(None, self.environ, apply=True, now=NOW)
        for path in (self.where / "store").rglob("*.zst"):
            os.utime(path, (0, 0))
        before = install_copies.plan(None, self.environ, NOW)
        done = self._thin()
        self.assertEqual(done["freed"], before["frees"])
        store = install_copies.Store(self.where / records.STORE)
        self.assertEqual(len(store.kept()), 7)
        self.assertTrue(all(store.check(sha) for sha in install_copies._named(self.where, self._names())))

    def test_nothing_goes_while_the_newest_copy_is_not_whole(self):
        for day in range(1, 8):
            self._copy(f"202611{day:02d}-120000")
        self._copy("20270101-110000", done="no")
        with self.assertRaisesRegex(records.RecordsError, "could not copy everything.*Nothing was deleted"):
            self._thin()
        install_copies.fold(None, self.environ, apply=True, now=NOW)
        with self.assertRaisesRegex(records.RecordsError, "could not copy everything"):
            self._thin()
        self.assertEqual(len(self._names()), 8)

    def test_tidying_lets_nothing_go_while_a_list_cannot_be_read(self):
        self._copy("20270101-010000")
        install_copies.fold(None, self.environ, apply=True, now=NOW)
        (self.where / "20270101-010000.json").write_text("{half", encoding="utf-8")
        with self.assertRaisesRegex(records.RecordsError, "nothing was let go"):
            records.tidy(str(self.where), self.environ, apply=True, now=10 ** 12)

    def test_command_line(self):
        for day in range(1, 8):
            self._copy(f"202611{day:02d}-120000")

        def run(*words):
            out = io.StringIO()
            code = records.main([*words, "--json"], out, self.environ)
            return code, json.loads(out.getvalue())["data"]

        listed = run("installs")[1]["installs"]
        self.assertEqual(len(listed["going"]), 2)
        self.assertEqual(run("thin", "--plan", listed["plan"], "--typed", "7")[0], records.EXIT_REFUSED)
        self.assertEqual(run("fold", "--apply")[1]["fold"]["store"]["files"], 9)
        self.assertEqual(len(run("thin", "--plan", listed["plan"], "--typed", "2")[1]["thin"]["deleted"]), 2)


if __name__ == "__main__":
    unittest.main()
