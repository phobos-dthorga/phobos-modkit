"""Whether a game's Steam library still has what uploads need (1.275.0), read from synthetic files. No real library is loaded."""
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit.games.rimworld import update_check_cli as uc
from phobos_modkit.report import Report
from phobos_modkit.steam import client, library_check as lc


def library(folder, accessors, drop=(), underscore=False):
    """A stand-in steam_api64.dll: only a name table, as null-ended strings."""
    required, optional = lc.bound_functions()
    names = [n for n in required + optional if n not in drop] + list(accessors)
    prefix = b"_" if underscore else b""
    path = Path(folder) / "steam_api64.dll"
    path.write_bytes(b"MZ\x00" + b"".join(prefix + n.encode() + b"\x00" for n in names) + b"tail")
    return path


class LibraryCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.read_with = {"SteamUGC": 21, "SteamUtils": 10}

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_functions_come_from_the_uploader_itself(self):
        required, optional = lc.bound_functions()
        self.assertIn("SteamAPI_ISteamUGC_SubmitItemUpdate", required)
        self.assertIn("SteamAPI_ISteamUtils_GetAPICallResult", required)
        self.assertEqual(optional, ["SteamAPI_ISteamUGC_SetAllowCachedResponse"])
        self.assertFalse([n for n in required if lc.ACCESSOR_NAME.match(n)])

    def test_the_versions_checked_with_are_ok(self):
        path = library(self.tmp.name, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v010", "SteamAPI_SteamUtils_v009"])
        result = lc.check(path, self.read_with)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["offered"], {"SteamUGC": [21], "SteamUtils": [10, 9]})

    def test_a_newer_version_warns_and_says_publish_should_still_work(self):
        # RimWorld's update of 17 Dec 2026: SteamUtils v011.
        result = lc.check(library(self.tmp.name, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v011"]), self.read_with)
        self.assertEqual(result["status"], "newer")
        self.assertEqual(result["newer"], {"SteamUtils": 11})
        self.assertIn("SteamUtils v011, checked with v010", result["detail"])

    def test_a_missing_function_says_publish_will_stop(self):
        path = library(self.tmp.name, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v010"],
                       drop=["SteamAPI_ISteamUGC_SubmitItemUpdate"])
        result = lc.check(path, self.read_with)
        self.assertEqual(result["status"], "missing")
        self.assertEqual(result["missing"], ["SteamAPI_ISteamUGC_SubmitItemUpdate"])
        self.assertIn("will stop", result["detail"])

    def test_a_longer_name_is_not_taken_for_a_missing_one(self):
        path = library(self.tmp.name, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v010",
                                       "SteamAPI_ISteamUGC_SubmitItemUpdateEx"], drop=["SteamAPI_ISteamUGC_SubmitItemUpdate"])
        self.assertEqual(lc.check(path, self.read_with)["missing"], ["SteamAPI_ISteamUGC_SubmitItemUpdate"])

    def test_an_optional_function_missing_is_not_a_fault(self):
        path = library(self.tmp.name, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v010"],
                       drop=list(client.OPTIONAL))
        result = lc.check(path, self.read_with)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["optionalMissing"], list(client.OPTIONAL))

    def test_no_accessor_of_a_family_says_publish_will_stop(self):
        result = lc.check(library(self.tmp.name, ["SteamAPI_SteamUGC_v021"]), self.read_with)
        self.assertEqual(result["status"], "none")
        self.assertIn("SteamUtils", result["detail"])

    def test_a_mach_o_underscore_is_read(self):
        path = library(self.tmp.name, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v010"], underscore=True)
        self.assertEqual(lc.check(path, self.read_with)["status"], "ok")

    def test_no_library_is_said_in_words(self):
        self.assertEqual(lc.check(None)["status"], "absent")
        self.assertEqual(lc.check(Path(self.tmp.name) / "nothing.dll")["status"], "absent")


class UpdateCheckSteam(unittest.TestCase):
    def test_steam_is_an_answer_and_a_change_in_the_window_is_said(self):
        self.assertIn("steam", uc.PARTS)
        self.assertEqual(uc._parts("steam"), ("steam",))
        with tempfile.TemporaryDirectory() as tmp:
            result = lc.check(library(tmp, ["SteamAPI_SteamUGC_v021", "SteamAPI_SteamUtils_v011"]),
                              {"SteamUGC": 21, "SteamUtils": 10})
            report, data = Report("t"), {}
            uc.steam_section(report, data, result, "2000-01-01 00:00")
        self.assertTrue(data["steam"]["changedInWindow"])
        self.assertIn("newer", report.sections[0].heading)
        self.assertIn("in the window", report.sections[0].blocks[0])


if __name__ == "__main__":
    unittest.main()
