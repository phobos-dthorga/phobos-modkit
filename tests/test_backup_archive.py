"""backup_archive and the install helper's zipped backups (1.96.0): packing a folder backup, reading one back, comparing it with a
folder, going back to one, and refusing an archive that would unpack outside its folder. Every file is written in temporary
folders."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import zipfile

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import backup_archive as archives
from phobos_modkit import installs
from test_installs import Fixture, write_mod


def _picture(folder, data=b"\x89PNG sample picture"):
    path = Path(folder) / "Textures" / "Boat.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class ArchiveTests(unittest.TestCase):
    def test_a_folder_and_its_zip_hold_the_same_files_and_hash_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_mod(Path(tmp) / "Thing", "0.1.0", "# Thing changelog\n")
            _picture(folder)
            archive = Path(tmp) / "Thing.zip"
            size = archives.write(folder, archive)
            self.assertEqual(size, archive.stat().st_size)
            self.assertEqual([r for r, _ in archives.members(archive)], [r for r, _ in archives.files_of(folder)])
            self.assertEqual(installs.content_digests(archive), installs.content_digests(folder))
            self.assertFalse((Path(tmp) / "Thing.zip.partial").exists())

    def test_writing_over_an_existing_zip_is_refused_and_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_mod(Path(tmp) / "Thing", "0.1.0", "# Thing changelog\n")
            archive = Path(tmp) / "Thing.zip"
            archive.write_bytes(b"something else")
            with self.assertRaises(archives.ArchiveError):
                archives.write(folder, archive)
            self.assertEqual(archive.read_bytes(), b"something else")

    def test_an_archive_that_would_unpack_outside_its_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "Bad.zip"
            with zipfile.ZipFile(archive, "w") as out:
                out.writestr("../outside.txt", "no")
            with self.assertRaises(archives.ArchiveError):
                archives.unpack(archive, Path(tmp) / "into")
            self.assertFalse((Path(tmp) / "outside.txt").exists())

    def test_backup_names_count_folders_and_zips_once_and_skip_half_written_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Thing-20261101-120000").mkdir()
            (Path(tmp) / "Thing-20261102-120000.zip").write_bytes(b"")
            (Path(tmp) / "Thing-20261103-120000.zip.partial").write_bytes(b"")
            self.assertEqual(archives.names(tmp), ["Thing-20261101-120000", "Thing-20261102-120000"])


class ListTests(unittest.TestCase):
    """1.336.0: each file kept once, however many backups hold it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(self.tmp.name)
        self.backups = self.f.repo / ".local" / "backups"
        self.first = "Thing-20261101-120000"
        _picture(self.backups / self.first)

    def another(self, day, version="0.2.0"):
        name = f"Thing-202611{day:02}-120000"
        _picture(write_mod(self.backups / name, version, f"# Thing changelog {day}\n"))
        return name

    def test_two_backups_share_their_files_and_one_going_keeps_the_others(self):
        second = self.another(2)
        wanted = {name: installs.content_digests(self.backups / name) for name in (self.first, second)}
        packed, left = installs.pack(self.f.where)
        self.assertEqual(([p["backup"] for p in packed], left), ([self.first, second], []))
        self.assertLess(packed[1]["after"], packed[0]["after"] + 400)
        shared = archives.shared_size(self.backups)
        self.assertGreater(shared, 0)
        sizes = [archives.size_of(archives.list_of(self.backups, name)) for name in (self.first, second)]
        on_disk = sum(p.stat().st_size for p in self.backups.rglob("*") if p.is_file() and p.name != "lock")
        self.assertEqual(sum(sizes) + shared, on_disk)
        archives.list_of(self.backups, self.first).unlink()
        self.assertGreater(archives.sweep(self.backups)[0], 0)
        self.assertEqual(installs.content_digests(archives.stored(self.backups, second)), wanted[second])
        archives.unpack(archives.stored(self.backups, second), Path(self.tmp.name) / "out")
        self.assertEqual(installs.content_digests(Path(self.tmp.name) / "out"), wanted[second])

    def test_nothing_is_swept_while_a_list_cannot_be_read(self):
        installs.pack(self.f.where)
        archives.list_of(self.backups, "Thing-20261103-120000").write_text("{", encoding="utf-8")
        archives.list_of(self.backups, self.first).unlink()
        self.assertEqual(archives.sweep(self.backups), (0, 0))

    def test_zips_wait_for_the_owners_word_and_then_each_is_checked(self):
        folder = self.backups / self.first
        wanted = installs.content_digests(folder)
        archives.write(folder, archives.archive_of(self.backups, self.first))
        installs.remove(folder)
        code, answer = self.f.run("pack")
        self.assertEqual((code, answer["data"]["packed"], answer["data"]["zips"]), (0, [], 1))
        code, answer = self.f.run("pack", "--zips")
        self.assertEqual((code, [p["backup"] for p in answer["data"]["packed"]]), (0, [self.first]))
        self.assertEqual(sorted(p.name for p in self.backups.iterdir()), [f"{self.first}.list", "store"])
        self.assertEqual(installs.content_digests(archives.list_of(self.backups, self.first)), wanted)

    def test_a_backup_that_does_not_read_back_the_same_keeps_its_old_form(self):
        with mock.patch.object(archives, "write_list", side_effect=lambda source, backups, name: archives.list_of(
                backups, name).write_text(json.dumps({"format": 1, "files": {}}), encoding="utf-8")):
            packed, left = installs.pack(self.f.where)
        self.assertEqual((packed, [item["backup"] for item in left]), ([], [self.first]))
        self.assertTrue((self.backups / self.first).is_dir())
        self.assertFalse(archives.list_of(self.backups, self.first).exists())

    def test_a_damaged_kept_file_is_refused_on_going_back_listed_still_and_mended_by_the_next_backup(self):
        installs.pack(self.f.where)
        kept = archives.store(self.backups)
        picture = archives.read_list(archives.list_of(self.backups, self.first))["Textures/Boat.png"]["sha256"]
        kept.path_of(picture).write_bytes(b"\0" * 40)
        code, answer = self.f.run("restore", "--mod", "Thing", "--backup", self.first)
        self.assertEqual((code, answer["data"]["ok"]), (1, False))
        self.assertIn("damaged", answer["data"]["refusal"])
        self.assertEqual(self.f.where.game.identity(self.f.game / "Mods" / "Thing")[1], "0.2.0")
        self.assertEqual(self.f.run("status")[0], 0)
        self.another(2)
        self.assertEqual(installs.pack(self.f.where)[1], [])
        self.assertTrue(kept.check(picture))

    def test_a_backup_comes_back_as_one_zip_and_never_into_the_backups_folder(self):
        wanted = installs.content_digests(self.backups / self.first)
        installs.pack(self.f.where)
        to = Path(self.tmp.name) / "elsewhere" / "Thing.zip"
        code, answer = self.f.run("export", "--mod", "Thing", "--backup", self.first, "--to", str(to))
        self.assertEqual((code, answer["data"]["zip"]), (0, str(to)))
        self.assertEqual(installs.content_digests(to), wanted)
        self.assertTrue(archives.list_of(self.backups, self.first).is_file())
        for bad in (self.backups / "x.zip", "Thing.zip", to.with_suffix(".7z"), to):
            with self.assertRaises(installs.InstallsError):
                installs.export(self.f.where, "Thing", self.first, bad)

    def test_a_list_that_leads_outside_its_folder_is_refused(self):
        path = archives.list_of(self.backups, "Thing-20261103-120000")
        path.write_text(json.dumps({"format": 1, "files": {"../x": {"sha256": "a" * 64, "bytes": 1}}}), encoding="utf-8")
        with self.assertRaises(archives.ArchiveError):
            archives.unpack(path, Path(self.tmp.name) / "into")

    def test_status_says_how_each_backup_is_kept_and_what_they_share(self):
        self.another(2)
        installs.pack(self.f.where)
        _, answer = self.f.run("status")
        self.assertEqual([b["form"] for b in answer["data"]["mods"][0]["backups"]], ["list", "list"])
        self.assertGreater(answer["data"]["space"]["backupsShared"], 0)


class PackingTests(unittest.TestCase):
    def test_pack_turns_a_folder_backup_into_a_list_read_back_as_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            backups = f.repo / ".local" / "backups"
            name = "Thing-20261101-120000"
            before = installs.read_backup(f.where, name)
            digests = installs.content_digests(backups / name)
            packed, left = installs.pack(f.where)
            self.assertEqual(([p["backup"] for p in packed], left), ([name], []))
            self.assertEqual(sorted(p.name for p in backups.iterdir()), [f"{name}.list", "store"])
            after = installs.read_backup(f.where, name, measure=True)
            self.assertEqual((after.name, after.version, after.backup), (before.name, before.version, name))
            self.assertEqual(after.size, (backups / f"{name}.list").stat().st_size + sum(archives.store(backups).kept().values()))
            self.assertEqual(installs.content_digests(after.archive), digests)
            # Packed already: a second pass has nothing to do.
            self.assertEqual(installs.pack(f.where), ([], []))

    def test_status_reads_a_zipped_backup_and_copies_out_a_changed_picture_to_compare(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            name = "Thing-20261101-120000"
            _picture(f.repo / ".local" / "backups" / name, b"old picture")
            _picture(f.game / "Mods" / "Thing", b"installed picture")
            _picture(f.repo / "mods" / "Thing", b"repository picture")
            installs.pack(f.where)
            code, answer = f.run("status")
            mod = answer["data"]["mods"][0]
            backup = mod["backups"][0]
            self.assertEqual((code, backup["backup"], backup["version"]), (0, name, "0.1.0"))
            self.assertEqual((Path(backup["folder"]) / "Textures" / "Boat.png").read_bytes(), b"old picture")

    def test_only_pictures_and_sounds_are_copied_out_to_compare(self):
        # 1.149.0: a program compares pictures and sounds side by side; assemblies and XML filled 150 MB of peeks for nothing.
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            name = "Thing-20261101-120000"
            for folder, data in ((f.repo / ".local" / "backups" / name, b"old"), (f.game / "Mods" / "Thing", b"installed"),
                                 (f.repo / "mods" / "Thing", b"repository")):
                _picture(folder, data)
                for relative in ("Assemblies/Thing.dll", "Defs/Things.xml"):
                    (folder / relative).parent.mkdir(parents=True, exist_ok=True)
                    (folder / relative).write_bytes(data)
            installs.pack(f.where)
            code, answer = f.run("status")
            peek = Path(answer["data"]["mods"][0]["backups"][0]["folder"])
            self.assertEqual(code, 0)
            self.assertTrue((peek / "Textures" / "Boat.png").is_file())
            self.assertFalse((peek / "Assemblies" / "Thing.dll").exists())
            self.assertFalse((peek / "Defs" / "Things.xml").exists())

    def test_the_peeks_of_backups_gone_are_forgotten_but_no_other_mods(self):
        # 1.149.1: 184 of the owner's 208 peeks were of backups removed long before.
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            installs.pack(f.where)
            gone = installs._peek_folder(f.where, "Thing-20261001-000000")
            other = installs._peek_folder(f.where, "OtherMod-20261001-000000")
            for folder in (gone, other):
                folder.mkdir(parents=True)
                (folder / "CHANGELOG.md").write_text("old", encoding="utf-8")
            code, _ = f.run("status")
            self.assertEqual(code, 0)
            self.assertFalse(gone.exists())
            self.assertTrue(other.is_dir())
            self.assertTrue(installs._peek_folder(f.where, "Thing-20261101-120000").is_dir())

    def test_a_peek_lets_go_of_files_no_longer_wanted(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_mod(Path(tmp) / "Thing", "0.1.0", "# Thing changelog\n")
            _picture(folder)
            (folder / "Assemblies").mkdir()
            (folder / "Assemblies" / "Thing.dll").write_bytes(b"code")
            archive = Path(tmp) / "Thing.zip"
            archives.write(folder, archive)
            peek = Path(tmp) / "peek"
            archives.peek(archive, lambda relative: True, peek)
            self.assertTrue((peek / "Assemblies" / "Thing.dll").is_file())
            archives.peek(archive, lambda relative: relative.endswith(".png"), peek)
            self.assertTrue((peek / "Textures" / "Boat.png").is_file())
            self.assertFalse((peek / "Assemblies").exists())

    def test_going_back_to_a_packed_backup_unpacks_it_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            installs.pack(f.where)
            code, answer = f.run("restore", "--mod", "Thing", "--backup", "Thing-20261101-120000")
            self.assertEqual(code, 0)
            self.assertEqual(f.where.game.identity(f.game / "Mods" / "Thing")[1], "0.1.0")
            self.assertTrue((f.repo / ".local" / "backups" / "Thing-20261101-120000.list").is_file())

    def test_a_repeated_packed_backup_is_removed_like_a_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            backups = f.repo / ".local" / "backups"
            for stamp in ("20261110-120000", "20261111-120000"):
                code, _ = f.run("backup", "--mod", "Thing")
                (backups / "Thing-20261118-210000.list").rename(backups / f"Thing-{stamp}.list")
            removed = installs.dedupe(f.where, ["Thing"])
            self.assertEqual([(r["backup"], r["sameAs"]) for r in removed], [("Thing-20261111-120000", "Thing-20261110-120000")])
            self.assertEqual(sorted(p.name for p in backups.iterdir()),
                             ["Thing-20261101-120000", "Thing-20261110-120000.list", "store"])

    def test_tidy_says_what_packing_saved(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(tmp)
            done, problem = installs.tidy(f.where, ["Thing"])
            self.assertIsNone(problem)
            self.assertEqual([d["kind"] for d in done], [installs.PACKED])
            self.assertIn("Packed 1 backup, checked file for file", installs.tidy_lines(done, problem)[0])


if __name__ == "__main__":
    unittest.main()
