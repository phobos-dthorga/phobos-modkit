"""rimworld-settings now and before: HugsLib's file, hidden values, what changed and when, and one file put back. A made-up install
with made-up safe copies; nothing here touches a real one."""
from datetime import datetime
import io
import json
import os
from pathlib import Path
import unittest
from unittest import mock

import support  # noqa: F401
import test_rimworld_settings as base
from phobos_modkit import kit_settings, manifest, mcp, safe_copies as sc, setting_secrets as secrets
from phobos_modkit.games.rimworld import settings_cli

FILE = "Mod_PhobosExample_ExampleMod.xml"
HUGSLIB = """<?xml version="1.0" encoding="utf-8"?>
<settings><WorkshopThing><limit>5</limit><apiKey>abc123def</apiKey></WorkshopThing><Nobody /></settings>"""
LIST = {"schemaVersion": 1, "game": "rimworld", "sets": [
    {"name": "game-settings", "root": "rimworldConfigPath", "kind": "personal"},
    {"name": "hugslib", "root": "rimworldHugsLibPath", "include": ["ModSettings.xml"], "kind": "personal"}]}


class Secrets(unittest.TestCase):
    def test_names_that_are_secrets_and_names_that_only_look_alike(self):
        for name in ("apiKey", "APIKey", "openai_api_key", "SteamToken", "password2", "clientSecret", "accounts[0]/token"):
            self.assertTrue(secrets.looks_secret(name, "x1y2"), name)
        for name in ("hotkey", "keyBinding", "monkeyChance", "toggleKey", "Keyed", "tokenized", "secretary"):
            self.assertFalse(secrets.looks_secret(name, "x1y2"), name)

    def test_a_value_with_a_keys_shape_is_hidden_whatever_its_name(self):
        for value in ("sk-abcdefghijklmnop1234", "https://me:hunter2@example.org/", "https://example.org/x?key=0123456789",
                      "aB3dE5gH7jK9mN1pQ3sT5vW7xY9zA1bC", "<Login><Password>hunter2</Password></Login>", "0123456789abcdef" * 3):
            self.assertTrue(secrets.looks_secret("note", value), value)
        for value in ("PhobosRadio_VeryLongMachineNameNumber12_Large", "0123456789abcdef0123456789abcdef", "https://example.org/page",
                      "[2] a.one; b.two", "12345678901234567890123456789012345678901234"):
            self.assertFalse(secrets.looks_secret("note", value), value)

    def test_nothing_to_hide_stays_shown(self):
        self.assertEqual(secrets.shown("apiKey", "(empty)"), ("(empty)", False))
        self.assertEqual(secrets.shown("apiKey", "abc"), (secrets.HIDDEN, True))
        self.assertEqual(secrets.shown("apiKey", "abc", reveal=True), ("abc", False))


    def test_an_ai_program_is_shown_only_what_is_plainly_harmless(self):
        for key, value in (("PhobosEx_Mode", "Engineer"), ("on", "True"), ("x", "0.30000001192092896"), ("n", "-3"), ("w", "1.5E-07"),
                           ("def", "MealSurvivalPack"), ("thing", "Gun_Autopistol2"), ("list", "(empty)")):
            self.assertEqual(secrets.shown(key, value, secrets.FOR_AI), (value, False), value)
        for key, value in (("note", "two words"), ("site", "https://example.org"), ("a", "C:/Users/x"), ("b", "me@example.org"),
                           ("c", "[2] a; b"), ("d", "76561198000000000"), ("e", "aB3dE5gH7jK9mN1p"), ("f", "aBcDeFgHiJkLmNoP"),
                           ("g", "hunter2x"), ("h", "x" * 41), ("i", "a.b"), ("j", "0123456789abcdef"), ("k", "~"), ("l", "naïve")):
            self.assertEqual(secrets.shown(key, value, secrets.FOR_AI), (secrets.HIDDEN_FROM_AI, True), value)
        for key in ("apiKey", "openKey", "userName", "server/address", "accounts[0]/pin", "SteamToken", "playerName", "logFolder"):
            for value in ("Plain", "7", "true"):
                self.assertTrue(secrets.shown(key, value, secrets.FOR_AI)[1], key)
        self.assertEqual(secrets.shown("x", None, secrets.FOR_AI), (None, False))
        self.assertEqual(secrets.shown_key("seen/two words", secrets.FOR_AI), secrets.HIDDEN_FROM_AI)
        self.assertEqual(secrets.shown_key("a_b[0]/c.d", secrets.FOR_AI), "a_b[0]/c.d")
        self.assertEqual(secrets.shown_key("seen/two words"), "seen/two words")


class Now(base.Command):
    def setUp(self):
        super().setUp()
        self.hugslib = self.root / "HugsLib"
        self.hugslib.mkdir()
        (self.hugslib / "ModSettings.xml").write_text(HUGSLIB, encoding="utf-8")
        self.environ = {}

    def ask(self, *args):
        out = io.StringIO()
        code = settings_cli.main([*args, "--config", str(self.config), "--game", str(self.game), "--workshop", str(self.workshop),
                                  "--json", "--no-redact"], environ=self.environ, out=out)
        return code, json.loads(out.getvalue())["data"], out.getvalue()

    def test_one_mod_by_its_number_with_its_part_of_hugslibs_file(self):
        code, data, text = self.ask("one", "123")
        self.assertEqual(code, 0)
        self.assertEqual([f["key"] for f in data["files"]], ["Mod_123_Thing_Mod.xml", "HugsLib/ModSettings.xml#WorkshopThing"])
        values = {v["key"]: v for v in data["files"][1]["values"]}
        self.assertEqual((values["limit"]["value"], values["apiKey"]["hidden"]), ("5", True))
        self.assertNotIn("abc123def", text)
        self.assertIn("abc123def", self.ask("one", "123", "--reveal")[2])
        self.assertEqual(self.ask("one", "no.such.mod")[1]["files"], [])

    def test_for_an_ai_hidden_values_are_nowhere_in_the_answer_and_are_counted(self):
        code, data, text = self.ask("summary", "--all", "--for-ai", "--reveal")
        self.assertEqual((code, data["hiddenCount"]), (0, 2), "the list and the key")
        for secret in ("abc123def", "a.one"):
            self.assertNotIn(secret, text)
        values = {v["key"]: v["value"] for f in data["files"] for v in f["values"]}
        self.assertEqual((values["PhobosEx_Mode"], values["limit"]), ("Engineer", "5"))
        self.assertIn("2 values are hidden here", text)

    def test_the_reports_server_offers_them_only_with_its_own_flag_and_no_way_round(self):
        found = {command["name"]: command for command in manifest.manifest()["commands"]}["rimworld-settings"]
        listed = {"manifest": 1, "commands": [found]}
        self.assertEqual(mcp.catalogue(True, listed), [])
        offered = {entry["report"]: entry for entry in mcp.catalogue(False, listed, settings=True)}
        self.assertEqual(set(offered), {"summary", "one", "history", "between"})
        for entry in offered.values():
            names = {o["name"] for o in entry["options"]}
            self.assertFalse(names & {"--reveal", "--for-ai", "--config", "--defaults-of", "--hugslib"}, entry["report"])
        self.assertEqual(mcp.command_line(offered["one"], {"which": "123"}), ["rimworld-settings", "one", "123", "--for-ai"])
        for name in ("reveal", "for-ai", "config"):
            with self.assertRaises(mcp.Refused):
                mcp.command_line(offered["one"], {"which": "123", name: True})
        found["reports"][0]["offeredWith"] = {"flag": "mod-settings", "adds": []}
        self.assertNotIn("summary", {entry["report"] for entry in mcp.catalogue(False, listed, settings=True)},
                         "a report that says no strict way is never offered")

    def test_a_repositorys_command_gives_defaults_and_labels(self):
        root = self.root / "repository"
        (root / "config").mkdir(parents=True)
        config = {"schemaVersion": 1, "game": "rimworld", "mods": "mods", "backups": "b", "settingsDefaults": ["{python}", "defaults.py"]}
        (root / "config" / "installs.json").write_text(json.dumps(config), encoding="utf-8")
        said = {"schemaVersion": 1, "classes": {"Phobos.Example.ExampleSettings": {
            "PhobosEx_Mode": {"default": "Operator", "label": "Skill – level"}, "PhobosEx_Other": {"default": "3", "label": "Other"}}}}
        (root / "defaults.py").write_text(f"import json; print(json.dumps({said!r}, ensure_ascii=False))", encoding="utf-8")
        _, data, _ = self.ask("one", FILE, "--defaults-of", str(root))
        value = next(v for v in data["files"][0]["values"] if v["key"] == "PhobosEx_Mode")
        self.assertEqual((value["label"], value["default"], data["files"][0]["known"], data["notes"]),
                         ("Skill – level", "Operator", True, []))
        self.assertEqual(data["files"][0]["atDefault"], [{"key": "PhobosEx_Other", "label": "Other", "default": "3"}])
        # One that cannot say is named, and the values are shown all the same.
        (root / "defaults.py").write_text("raise SystemExit('no')", encoding="utf-8")
        code, data, _ = self.ask("one", FILE, "--defaults-of", str(root), "--defaults-of", str(self.root / "elsewhere"))
        self.assertEqual((code, len(data["notes"]), data["files"][0]["known"]), (0, 2, False))

    def test_files_left_behind_name_a_likely_owner_and_other_files_are_named(self):
        (self.config / "Mod_3999999999_Thing_Mod.xml").write_text(base.SIMPLE, encoding="utf-8")
        (self.config / "PrisonLabor_Prefs.xml").write_text("<x/>", encoding="utf-8")
        _, data, _ = self.ask()
        files = {f["key"]: f for f in data["files"]}
        self.assertEqual(files["Mod_3999999999_Thing_Mod.xml"]["likelyOwner"]["folder"], "123")
        self.assertEqual(files["Mod_3999999999_Thing_Mod.xml"]["state"], "not installed")
        self.assertIsNone(files["Mod_PhobosOldName_OldMod.xml"]["likelyOwner"])
        self.assertNotIn("values", files[FILE])
        others = {o["name"]: o["what"] for o in data["others"]}
        self.assertEqual(others["KeyPrefs.xml"], "the game's own")
        self.assertIn("a mod's own file", others["PrisonLabor_Prefs.xml"])

    def test_a_damaged_hugslib_file_is_said_and_stops_nothing(self):
        (self.hugslib / "ModSettings.xml").write_text("<settings><a>", encoding="utf-8")
        code, data, _ = self.ask()
        self.assertEqual(code, 0)
        self.assertIn("unreadable", next(f["problem"] for f in data["files"] if f["problem"]))

    def test_ai_programs_are_not_offered_it(self):
        offered = {(r["command"], r["report"]) for r in mcp.catalogue(online=True)}
        self.assertFalse([one for one in offered if one[0] == "rimworld-settings"])
        self.assertIn(("rimworld-log", None), {(c, None) for c, _ in offered})
        command = next(c for c in manifest.manifest()["commands"] if c["name"] == "rimworld-settings")
        report = next(r for r in command["reports"] if r["name"] == "put-back")
        self.assertEqual((report["effect"], report["when"]), (manifest.OWNER_PRESS, "--apply"))


class Before(Now):
    """The same install with three runs of the safe copies behind it."""

    def setUp(self):
        super().setUp()
        self.copies, repository = self.root / "copies", self.root / "list"
        self.copies.mkdir()
        (repository / "config").mkdir(parents=True)
        (repository / "config" / "safe-copies.json").write_text(json.dumps(LIST), encoding="utf-8")
        self.repository = repository
        self.environ = {"PHOBOS_SAFE_COPIES": str(self.copies), "RIMWORLD_CONFIG_PATH": str(self.config),
                        "RIMWORLD_HUGSLIB_PATH": str(self.hugslib)}
        patcher = mock.patch.object(sc, "shared_signs", return_value=[])
        patcher.start()
        self.addCleanup(patcher.stop)
        sc.mark(self.copies, "private-local")
        for day, mode in ((1, "Plain"), (2, "Operator"), (3, "Engineer")):
            self.save(day, base.EXAMPLE.replace("Engineer", mode))
            self.copy(day)

    def test_what_changed_is_hidden_from_an_ai_the_same_way(self):
        self.save(4, base.EXAMPLE.replace("Engineer", "my own words"))
        code, data, text = self.ask("history", "--for-ai")
        self.assertEqual((code, data["hiddenCount"]), (0, 1))
        self.assertNotIn("my own words", text)
        self.assertIn("Operator", text)
        self.assertNotIn("my own words", self.ask("between", "2026-12-01", "--for-ai")[2])

    def save(self, day, text, name=FILE):
        path = self.config / name
        path.write_text(text, encoding="utf-8")
        at = datetime(2026, 12, day, 9).timestamp()
        os.utime(path, (at, at))

    def copy(self, day):
        sc.run(self.repository, self.environ, now=datetime(2026, 12, day, 12).astimezone())

    def test_history_says_when_and_from_what_to_what(self):
        code, data, _ = self.ask("history", "--mod", "phobos.example")
        self.assertEqual(code, 0)
        self.assertEqual([(c["at"], c["from"], c["mods"][0]["values"]) for c in data["changes"]], [
            ("20261203-120000", "20261203-120000", [{"key": "PhobosEx_Mode", "label": None, "before": "Operator", "after": "Engineer", "hidden": False}]),
            ("20261202-120000", "20261202-120000", [{"key": "PhobosEx_Mode", "label": None, "before": "Plain", "after": "Operator", "hidden": False}])])
        self.assertEqual(len(self.ask("history", "--since", "2026-12-03")[1]["changes"]), 1)
        # Changed since the last run: the newest copy is what it can go back to.
        self.save(4, base.EXAMPLE.replace("Engineer", "Expert"))
        self.assertEqual(self.ask("history")[1]["changes"][0]["from"], "newest")

    def test_a_hidden_value_stays_hidden_in_its_history(self):
        (self.hugslib / "ModSettings.xml").write_text(HUGSLIB.replace("abc123def", "zzz999"), encoding="utf-8")
        _, data, text = self.ask("history")
        value = data["changes"][0]["mods"][0]["values"][0]
        self.assertEqual((value["key"], value["hidden"], value["before"]), ("apiKey", True, secrets.HIDDEN))
        self.assertNotIn("zzz999", text)

    def test_between_two_dates(self):
        _, data, _ = self.ask("between", "2026-12-01", "2026-12-02")
        self.assertEqual([v["after"] for m in data["mods"] for v in m["values"]], ["Operator"])
        _, data, _ = self.ask("between", "2026-12-01")
        self.assertEqual([v["after"] for m in data["mods"] for v in m["values"]], ["Engineer"])
        _, data, _ = self.ask("between", "2026-11-01")
        self.assertEqual((data["mods"], data["unknown"]), ([], [FILE]))
        self.assertEqual(self.ask("between", "yesterday")[0], 1)
        self.assertEqual(self.ask("between", "2026-12-03", "2026-12-01")[0], 1)

    def put_back(self, *more, running=()):
        with mock.patch.object(settings_cli, "game_running", return_value=list(running)):
            return self.ask("put-back", FILE, "--from", "20261202-120000", *more)

    def test_a_preview_changes_nothing_and_a_running_game_refuses(self):
        held = (self.config / FILE).read_bytes()
        code, data, _ = self.put_back()
        self.assertEqual((code, data["applied"], data["whyNot"]), (0, False, None))
        self.assertEqual(data["mods"][0]["values"], [{"key": "PhobosEx_Mode", "label": None, "before": "Engineer", "after": "Plain", "hidden": False}])
        self.assertIn("RimWorld is running", self.put_back(running=["rimworldwin64.exe"])[1]["whyNot"])
        code, data, _ = self.put_back("--apply", running=["rimworldwin64.exe"])
        self.assertEqual((code, data["ok"]), (1, False))
        self.assertEqual((self.config / FILE).read_bytes(), held)

    def test_put_back_and_put_back_in_turn(self):
        held = (self.config / FILE).read_bytes()
        expect = self.put_back()[1]["current"]
        code, data, _ = self.put_back("--apply", "--expect", expect)
        self.assertEqual((code, data["applied"]), (0, True))
        self.assertIn(b"Plain", (self.config / FILE).read_bytes())
        self.assertTrue(self.put_back("--apply")[1]["same"])
        with mock.patch.object(settings_cli, "game_running", return_value=[]):
            self.assertTrue(self.ask("put-back", FILE, "--from", data["kept"], "--apply")[1]["applied"])
        self.assertEqual((self.config / FILE).read_bytes(), held)
        self.assertFalse(list(self.config.glob("*" + sc.PARTIAL)))

    def test_a_file_changed_since_the_preview_is_left_alone(self):
        expect = self.put_back()[1]["current"]
        self.save(5, base.EXAMPLE.replace("Engineer", "Newer"))
        code, data, _ = self.put_back("--apply", "--expect", expect)
        self.assertEqual(code, 1)
        self.assertIn("has changed since you were asked", data["refusal"])
        self.assertIn(b"Newer", (self.config / FILE).read_bytes())

    def test_only_a_mod_settings_file_and_a_time_there_is(self):
        self.assertEqual(self.ask("put-back", "ModsConfig.xml", "--from", "20261202-120000")[0], 1)
        self.assertEqual(self.ask("put-back", FILE, "--from", "20261209-120000")[0], 1)
        self.assertEqual(self.ask("put-back", FILE, "--from", "../20261202")[0], 1)

    def test_without_safe_copies_it_says_so(self):
        self.environ = {"PHOBOS_SAFE_COPIES": str(self.root / "nowhere")}
        code, data, _ = self.ask("history")
        self.assertEqual(code, 1)
        self.assertIn("Earlier settings come from the safe copies", data["refusal"])


class Setting(unittest.TestCase):
    def test_hugslibs_folder_has_a_setting_beside_the_config_folder(self):
        setting = next(s for s in kit_settings.registry([]) if s.key == "rimworldHugsLibPath")
        self.assertEqual(Path(setting.default({"RIMWORLD_CONFIG_PATH": str(Path("x") / "Config")})), Path("x") / "HugsLib")


for _name in [n for n in dir(base.Command) if n.startswith("test")]:
    setattr(Now, _name, None)
for _name in [n for n in dir(Now) if n.startswith("test")]:
    setattr(Before, _name, None) if _name not in Before.__dict__ else None
del _name

if __name__ == "__main__":
    unittest.main()
