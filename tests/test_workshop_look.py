"""The look after a power cut for a Workshop folder that has gone (1.268.0), on a made-up Steam, games list and safe copies in a
temporary folder, for a made-up game. Nothing reads a real Steam folder."""
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

import support
from phobos_modkit import game_folders, safe_copies as sc, workshop_look as wl, zeroed

APP = 999001
ROWS = (("spacegame", APP, "spacegameWorkshopPath"),)
CUT = 1_797_000_000            # seconds since 1970: the made-up cut


class WorkshopLook(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="workshop-look-"))
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.steam = self.base / "steam"
        (self.steam / "steamapps").mkdir(parents=True)
        (self.steam / "steamapps" / f"appmanifest_{APP}.acf").write_text('"AppState"\n{\n "appid" "999001"\n}\n',
                                                                          encoding="utf-8")
        self.workshop = self.steam / "steamapps" / "workshop"
        self.content = self.workshop / "content" / str(APP)
        self.repo = self.base / "repo"
        (self.repo / "config" / "safe-copies").mkdir(parents=True)
        (self.repo / "config" / "safe-copies" / "spacegame.json").write_text(json.dumps(
            {"game": "spacegame", "sets": [{"name": "workshop-mods", "root": "spacegameWorkshopPath", "units": True,
                                            "kind": "game-derived"}]}), encoding="utf-8")
        self.copies = self.base / "copies"
        (self.repo / ".local").mkdir()
        (self.repo / ".local" / "install-settings.json").write_text(json.dumps({"safeCopiesPath": str(self.copies)}),
                                                                    encoding="utf-8")
        sc.mark(self.copies, "private-local")
        self.games = self.base / "games.json"
        self.games.write_text(json.dumps({"schema_version": 1, "root": str(self.base), "games": [
            {"id": "spacegame", "name": "Space game", "repositories": ["repo"]}]}), encoding="utf-8")
        self.environ = support.isolated_environ(self.base, PHOBOS_STEAM=str(self.steam))
        patch = mock.patch.object(game_folders, "STEAM_WORKSHOPS", ROWS)
        patch.start()
        self.addCleanup(patch.stop)

    def items(self, count):
        for n in range(count):
            (self.content / str(1000 + n)).mkdir(parents=True)

    def steam_record(self, count):
        self.workshop.mkdir(parents=True, exist_ok=True)
        listed = "".join(f' "{1000 + n}"\n {{\n  "size" "1"\n }}\n' for n in range(count))
        (self.workshop / f"appworkshop_{APP}.acf").write_text(
            f'"AppWorkshop"\n{{\n "appid" "{APP}"\n "WorkshopItemsInstalled"\n {{\n{listed} }}\n}}\n', encoding="utf-8")

    def copied(self, count, gone=None):
        files = {f"spacegame/workshop-mods/{1000 + n}/About/About.xml": {
            "set": "workshop-mods", "unit": str(1000 + n), "size": 1, "sha256": "x", "copied": "2026-12-15T10:00:00+00:00",
            **({"gone": gone} if gone else {})} for n in range(count)}
        (self.copies / "_safe-copies").mkdir(exist_ok=True)
        (self.copies / "_safe-copies" / "state.json").write_text(json.dumps({"format": 1, "files": files}), encoding="utf-8")

    def look(self):
        return wl.look(self.environ, str(self.games), since=CUT)

    def test_a_folder_and_record_steam_deleted_are_found_with_the_safe_copies_restore(self):
        self.copied(12)
        found = self.look()
        self.assertEqual(len(found), 1)
        each = found[0]
        self.assertEqual((each["game"], each["items"], each["steamRecord"], each["copied"]), ("spacegame", None, None, 12))
        self.assertIn("Workshop folder is gone", each["problems"][0])
        self.assertIn(f"appworkshop_{APP}.acf", each["problems"][1])
        self.assertEqual(each["restore"], "safe-copies restore-workshop --game spacegame --apply")
        self.assertIn("may download again or remove", each["recover"][1])

    def test_a_folder_far_below_steams_record_is_found(self):
        self.items(2)
        self.steam_record(20)
        found = self.look()
        self.assertEqual(found[0]["problems"], ["Its Workshop folder holds 2 mods, where Steam's own record lists 20."])
        self.assertIsNone(found[0]["restore"])
        self.assertIn("hold none", found[0]["recover"][1])

    def test_a_few_mods_fewer_is_not_damage(self):
        self.items(17)
        self.steam_record(20)
        self.copied(20)
        self.assertEqual(self.look(), [])

    def test_a_game_with_no_sign_of_workshop_mods_is_passed_over(self):
        self.assertEqual(self.look(), [])

    def test_steams_own_log_of_a_subscription_is_a_sign_enough(self):
        (self.steam / "logs").mkdir()
        (self.steam / "logs" / "workshop_log.txt").write_text(
            f"[2026-12-15 19:00:00] [AppID {APP}] Subscribed to item 1000 @ Tue Dec 15 19:00:00 2026\n", encoding="utf-8")
        found = self.look()
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["copied"], 0)

    def test_mods_marked_gone_after_the_cut_still_count_and_older_ones_do_not(self):
        self.copied(12, gone="2026-12-15T20:00:00+00:00")                      # after CUT (2026-12-12)
        self.assertEqual(self.look()[0]["copied"], 12)
        self.copied(12, gone="2026-12-01T00:00:00+00:00")                      # before it: unsubscribed long ago
        self.assertEqual(self.look(), [])

    def test_a_game_steam_has_not_installed_is_passed_over(self):
        self.copied(12)
        (self.steam / "steamapps" / f"appmanifest_{APP}.acf").unlink()
        self.assertEqual(self.look(), [])

    def real_copy(self):
        """One mod copied for real, with its record, as a run leaves it."""
        text = b"<ModMetaData/>"
        target = self.copies / "spacegame" / "workshop-mods" / "1000" / "About" / "About.xml"
        target.parent.mkdir(parents=True)
        target.write_bytes(text)
        (self.copies / "_safe-copies").mkdir(exist_ok=True)
        (self.copies / "_safe-copies" / "state.json").write_text(json.dumps({"format": 1, "files": {
            "spacegame/workshop-mods/1000/About/About.xml": {
                "set": "workshop-mods", "unit": "1000", "size": len(text), "sha256": sc.sha256_file(target),
                "mtime_ns": target.stat().st_mtime_ns, "copied": "2026-12-15T10:00:00+00:00"}}}), encoding="utf-8")
        return self.content / "1000" / "About" / "About.xml"

    def restore(self, apply, running=()):
        return wl.restore_into_workshop("spacegame", self.environ, str(self.games), apply, running=list(running))

    def test_restoring_previews_first_and_writes_only_with_apply_and_steam_closed(self):
        back = self.real_copy()
        preview = self.restore(False)
        self.assertEqual((preview["restored"], preview["applied"]), (1, False))
        self.assertFalse(self.content.exists(), "a preview writes nothing, not even the folder")
        with self.assertRaises(wl.RestoreRefused):
            self.restore(True, running=["steam.exe"])
        self.assertFalse(back.exists())
        done = self.restore(True)
        self.assertEqual((done["restored"], done["mods"]), (1, 1))
        self.assertEqual(back.read_bytes(), b"<ModMetaData/>")

    def test_restoring_never_replaces_a_file_that_differs(self):
        back = self.real_copy()
        back.parent.mkdir(parents=True)
        back.write_bytes(b"Steam's newer copy")
        done = self.restore(True)
        self.assertEqual((done["restored"], done["kept"]), (0, 1))
        self.assertEqual(back.read_bytes(), b"Steam's newer copy")

    def test_restoring_is_refused_without_copies_or_an_installed_game(self):
        with self.assertRaises(wl.RestoreRefused):
            self.restore(True)
        self.real_copy()
        (self.steam / "steamapps" / f"appmanifest_{APP}.acf").unlink()
        with self.assertRaises(wl.RestoreRefused):
            self.restore(True)

    def test_zeroeds_check_reports_it_and_carries_it_in_its_data(self):
        self.copied(12)
        out = io.StringIO()
        zeroed.main(["check", "--games", str(self.games), "--json"], self.environ, out, home=self.base, recorded=[])
        answer = json.loads(out.getvalue())
        self.assertEqual(answer["data"]["workshop"][0]["game"], "spacegame")
        self.assertIn("Workshop folder of spacegame is gone", answer["report"]["title"])


if __name__ == "__main__":
    unittest.main()
