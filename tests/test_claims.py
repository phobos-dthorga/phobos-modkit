"""claims: who is working on what, taken and released by agent sessions (1.44.0); refusals as JSON in records and screen-notes."""
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import claims, files, products, records, screen_notes

NOW = datetime(2026, 11, 19, 10, 0, tzinfo=timezone.utc)


class ClaimsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.board = Path(self.temp.name) / "claims.json"
        self.environ = {"PHOBOS_CLAIMS": str(self.board)}

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, *argv):
        out = io.StringIO()
        return claims.main(list(argv), out, self.environ), out.getvalue()

    def test_the_board_is_named_by_its_setting(self):
        self.assertEqual(claims.board_file(self.environ), self.board)

    def test_a_thing_is_held_by_one_session_whatever_its_spelling(self):
        claims.take(self.board, "phobos-modkit 1.44.0", "session-a", "claims board")
        with self.assertRaises(claims.ClaimError) as refused:
            claims.take(self.board, "  Phobos-ModKit   1.44.0 ", "session-b")
        self.assertIn("session-a", str(refused.exception))
        claims.take(self.board, "phobos-modkit 1.44.0", "session-a")
        self.assertEqual(len(claims.read_board(self.board)), 1)

    def known(self):
        framework = products.Product("rimworld-framework", "mod", ("D'thorga Framework",), "mods/PhobosFramework/CHANGELOG.md",
                                     "PhobosFramework", ("PhobosDthorga.Framework",), repository="phobos-rimworld")
        radio = products.Product("rimworld-radio-framework", "mod", ("D'thorga Radio Framework",), "mods/PhobosRadioFramework/CHANGELOG.md",
                                 "PhobosRadioFramework", ("PhobosDthorga.RadioFramework",), repository="phobos-rimworld")
        kit = products.Product("phobos-modkit", "tool", ("Phobos ModKit",), "CHANGELOG.md", repository="phobos-modkit")
        return claims.Known.of({"phobos-rimworld": [framework, radio], "phobos-modkit": [kit]})

    def test_a_version_clashes_with_the_same_product_worded_another_way(self):
        known = self.known()
        for a, b in [("PhobosFramework 0.608.0", "phobos-rimworld Framework 0.608.0"),
                     ("D'thorga Framework 0.608.0", "PhobosDthorga.Framework v0.608.0"),
                     ("PhobosRadioFramework 0.396.0", "phobos-rimworld Radio Framework 0.396.0"),
                     ("phobos-modkit 1.232.0", "Phobos ModKit 1.232.0")]:
            self.assertTrue(claims.clash(a, b, known), (a, b))
        for a, b in [("PhobosFramework 0.608.0", "PhobosRadioFramework 0.608.0"),
                     ("PhobosFramework 0.608.0", "PhobosFramework 0.609.0"),
                     ("satellite kit slice 4B", "satellite kit slice 5")]:
            self.assertFalse(claims.clash(a, b, known), (a, b))
        # With no products known, words still decide, as before.
        self.assertFalse(claims.clash("PhobosFramework 0.608.0", "phobos-rimworld Framework 0.608.0"))

    def test_rows_clash_when_a_number_is_in_both(self):
        known = self.known()
        self.assertTrue(claims.clash("test row 2246", "phobos-rimworld test rows 2246-2247", known))
        self.assertTrue(claims.clash("rows 12, 14 to 16", "row 15"))
        self.assertFalse(claims.clash("test row 2245", "phobos-rimworld test rows 2246-2247", known))
        self.assertFalse(claims.clash("phobos-modkit row 12", "phobos-rimworld row 12", known))

    def test_a_claim_worded_another_way_is_refused_and_named(self):
        known = self.known()
        claims.take(self.board, "PhobosFramework 0.608.0", "session-a", known=known)
        with self.assertRaises(claims.ClaimError) as refused:
            claims.take(self.board, "phobos-rimworld Framework 0.608.0", "session-b", known=known)
        self.assertIn("session-a", str(refused.exception))
        self.assertIn("worded another way", str(refused.exception))
        claims.take(self.board, "phobos-rimworld Framework 0.608.0", "session-a", known=known)
        claims.take(self.board, "PhobosRadioFramework 0.608.0", "session-b", known=known)
        self.assertEqual(len(claims.read_board(self.board)), 3)

    def test_the_command_line_reads_the_products_on_the_games_list(self):
        repository = Path(self.temp.name) / "phobos-rimworld"
        (repository / "config").mkdir(parents=True)
        (repository / "config" / "products.json").write_text(json.dumps({"schemaVersion": 1, "products": [
            {"id": "rimworld-framework", "kind": "mod", "names": ["D'thorga Framework"], "changelog": "mods/PhobosFramework/CHANGELOG.md",
             "folder": "PhobosFramework"}]}), encoding="utf-8")
        games = Path(self.temp.name) / "games.json"
        games.write_text(json.dumps({"root": self.temp.name, "games": [{"id": "rimworld", "repositories": ["phobos-rimworld"]}]}),
                         encoding="utf-8")
        self.environ["PHOBOS_COMPANION_GAMES"] = str(games)
        self.assertEqual(self.run_cli("take", "PhobosFramework 0.608.0", "--by", "session-a")[0], claims.EXIT_OK)
        code, out = self.run_cli("take", "phobos-rimworld Framework 0.608.0", "--by", "session-b", "--json")
        self.assertEqual(code, claims.EXIT_REFUSED)
        self.assertIn("session-a", out)

    def test_release_by_its_holder_by_force_or_everything(self):
        claims.take(self.board, "row 237", "session-a")
        claims.take(self.board, "row 238", "session-a")
        claims.take(self.board, "0.174.0", "session-b")
        with self.assertRaises(claims.ClaimError):
            claims.release(self.board, "0.174.0", "session-a")
        self.assertEqual(len(claims.release(self.board, "0.174.0", "session-a", force=True)), 1)
        self.assertEqual(len(claims.release(self.board, None, "session-a", everything=True)), 2)
        self.assertEqual(claims.read_board(self.board), [])
        with self.assertRaises(claims.ClaimError):
            claims.release(self.board, "row 237", "session-a")

    def test_a_claim_older_than_a_day_is_shown_as_old(self):
        claims.take(self.board, "row 1", "session-a", now=NOW - timedelta(hours=30))
        claims.take(self.board, "row 2", "session-b", now=NOW - timedelta(minutes=20))
        found = claims.listed(self.board, NOW)
        self.assertEqual([c["what"] for c in found], ["row 1", "row 2"])
        self.assertTrue(found[0]["old"])
        self.assertFalse(found[1]["old"])

    def test_sessions_taking_at_once_never_lose_a_claim(self):
        errors = []

        def take(n):
            try:
                claims.take(self.board, f"row {n}", f"session-{n}")
            except Exception as error:  # noqa: BLE001  (a lost claim must say why)
                errors.append(repr(error))

        threads = [threading.Thread(target=take, args=(n,)) for n in range(24)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(claims.read_board(self.board)), 24)
        self.assertFalse(Path(str(self.board) + ".lock").exists())

    def test_a_lock_left_by_a_crashed_run_is_broken(self):
        lock = Path(str(self.board) + ".lock")
        lock.write_text("", encoding="utf-8")
        old = datetime.now().timestamp() - claims.LOCK_STALE_S - 5
        os.utime(lock, (old, old))
        claims.take(self.board, "row 1", "session-a")
        self.assertEqual(len(claims.read_board(self.board)), 1)

    def test_command_line_refusals_are_json(self):
        self.assertEqual(self.run_cli("take", "row 9", "--by", "a")[0], 0)
        code, text = self.run_cli("take", "row 9", "--by", "b", "--json")
        self.assertEqual(code, claims.EXIT_REFUSED)
        self.assertEqual(json.loads(text)["data"]["ok"], False)
        code, text = self.run_cli("list", "--json")
        self.assertEqual(json.loads(text)["data"]["claims"][0]["by"], "a")
        code, text = self.run_cli("release", "--by", "a")
        self.assertEqual(code, claims.EXIT_REFUSED)

    def test_records_and_screen_notes_refuse_in_json_too(self):
        out = io.StringIO()
        code = records.main(["backup", "--json"], out, {"LOCALAPPDATA": self.temp.name, "XDG_DATA_HOME": self.temp.name,
                                                        "PHOBOS_SETTINGS": str(self.board) + ".none"})
        self.assertEqual(code, records.EXIT_REFUSED)
        self.assertEqual(json.loads(out.getvalue())["data"]["ok"], False)
        out = io.StringIO()
        code = screen_notes.main(["resolve", "nonsense", "--how", "x", "--json"], out,
                                 {screen_notes.VARIABLE: self.temp.name})
        self.assertEqual(json.loads(out.getvalue())["data"]["refusal"].startswith("'nonsense'"), True)


class DamagedBoardTests(unittest.TestCase):
    """A board a power cut damaged is said to be, never taken for an empty one (1.333.0 on; 24 Dec 2026)."""
    RANDOM = bytes((n * 167 + n // 7 * 91 + 31) % 256 for n in range(12633))
    ZEROS = bytes(12633)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.board = self.folder / "claims.json"
        self.environ = {"PHOBOS_CLAIMS": str(self.board)}
        self.copy = claims.last_good(self.board)

    def run_cli(self, *argv):
        out = io.StringIO()
        code = claims.main([*argv, "--json"], out, self.environ)
        return code, json.loads(out.getvalue())["data"], out.getvalue()

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_without_a_copy_every_report_says_so_and_the_file_stays(self):
        for data, why in ((self.RANDOM, "is not text any more"), (self.ZEROS, "is all zero bytes"), (b"", "is empty"),
                          (b'{"format": 1, "cla', "does not read as JSON"), (b'{"format": 1}', "holds no list of claims")):
            with self.subTest(why):
                self.board.write_bytes(data)
                for argv in (["list"], ["take", "row 1", "--by", "a"], ["release", "row 1", "--by", "a"],
                             ["release", "--all", "--by", "a"]):
                    code, found, text = self.run_cli(*argv)
                    self.assertEqual(code, claims.EXIT_REFUSED, argv)
                    self.assertIn(why, found["refusal"])
                    self.assertNotIn("nothing held", text)
                self.assertEqual(self.board.read_bytes(), data)
                self.assertEqual(self.names(), ["claims.json"])

    def test_list_shows_the_copy_and_changes_nothing(self):
        claims.take(self.board, "row 1", "a")
        claims.take(self.board, "row 2", "b")
        for data in (self.RANDOM, self.ZEROS):
            self.board.write_bytes(data)
            before = self.names()
            code, found, text = self.run_cli("list")
            self.assertEqual(code, claims.EXIT_OK)
            self.assertEqual([c["what"] for c in found["claims"]], ["row 1"])
            self.assertTrue(found["unreadable"]["damaged"])
            self.assertIn("last good copy", text)
            self.assertEqual((self.board.read_bytes(), self.names()), (data, before))

    def test_a_change_puts_the_copy_back_and_keeps_the_damaged_file(self):
        for data in (self.RANDOM, self.ZEROS):
            for change in (["take", "row 3", "--by", "c"], ["release", "row 1", "--by", "a"]):
                with self.subTest(change=change, first=data[:1]), tempfile.TemporaryDirectory() as temp:
                    board = Path(temp) / "claims.json"
                    self.environ = {"PHOBOS_CLAIMS": str(board)}
                    claims.take(board, "row 1", "a")
                    claims.take(board, "row 2", "b")
                    board.write_bytes(data)
                    code, found, text = self.run_cli(*change, "--no-redact")
                    self.assertEqual(code, claims.EXIT_OK)
                    self.assertEqual(Path(found["mended"]["setAside"]).read_bytes(), data)
                    self.assertIn("put back", text)
                    held = [c["what"] for c in claims.read_board(board)]
                    self.assertEqual(held, ["row 1", "row 3"] if change[0] == "take" else [])
                    self.assertNotIn("mended", self.run_cli("take", "row 9", "--by", "d")[1])

    def test_a_refused_change_says_the_board_was_mended_too(self):
        claims.take(self.board, "row 1", "a")
        claims.take(self.board, "row 2", "b")
        self.board.write_bytes(self.RANDOM)
        code, found, _ = self.run_cli("take", "row 1", "--by", "c")
        self.assertEqual((code, found["mended"]["claims"]), (claims.EXIT_REFUSED, 1))

    def test_a_board_that_is_gone_comes_back_and_one_never_made_is_empty(self):
        self.assertEqual(claims.read_board(self.board), [])
        claims.take(self.board, "row 1", "a")
        claims.take(self.board, "row 2", "b")
        self.board.unlink()
        with self.assertRaises(claims.BoardUnreadable):
            claims.read_board(self.board)
        self.assertIsNone(claims.mend(self.board)["setAside"])
        self.assertEqual([c["what"] for c in claims.read_board(self.board)], ["row 1"])

    def test_a_board_that_cannot_be_opened_is_never_set_aside(self):
        claims.take(self.board, "row 1", "a")
        claims.take(self.board, "row 2", "b")
        read = Path.read_bytes

        def held(path):
            if path == self.board:
                raise PermissionError(13, "in use")
            return read(path)

        with mock.patch.object(Path, "read_bytes", held), mock.patch.object(claims.file_lock, "HELD_WAIT_S", 0):
            code, found, _ = self.run_cli("take", "row 3", "--by", "c")
        self.assertEqual(code, claims.EXIT_REFUSED)
        self.assertIn("try again", found["refusal"])
        self.assertEqual([c["what"] for c in claims.read_board(self.board)], ["row 1", "row 2"])

    def test_the_library_never_writes_over_a_board_it_cannot_read(self):
        self.board.write_bytes(self.RANDOM)
        with self.assertRaises(claims.ClaimError):
            claims.take(self.board, "row 1", "a")
        self.assertEqual(self.board.read_bytes(), self.RANDOM)

    def test_the_copy_is_the_board_before_the_change_and_the_new_one_is_on_the_disk_first(self):
        claims.take(self.board, "row 1", "a")
        self.assertFalse(self.copy.exists())
        before = self.board.read_bytes()
        steps, fsync, replace = [], os.fsync, os.replace
        with mock.patch.object(files.os, "fsync", lambda n: (steps.append("disk"), fsync(n))[1]), \
                mock.patch.object(files.os, "replace", lambda a, b: (steps.append(Path(b).name), replace(a, b))[1]):
            claims.take(self.board, "row 2", "b")
        self.assertEqual(steps, ["claims.json.last-good", "disk", "claims.json"])
        self.assertEqual(self.copy.read_bytes(), before)
        self.assertEqual(self.names(), ["claims.json", "claims.json.last-good"])

    def test_a_disk_without_links_gets_a_copy(self):
        claims.take(self.board, "row 1", "a")
        before = self.board.read_bytes()
        with mock.patch.object(claims.os, "link", side_effect=OSError("no links here")):
            claims.take(self.board, "row 2", "b")
        self.assertEqual(self.copy.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
