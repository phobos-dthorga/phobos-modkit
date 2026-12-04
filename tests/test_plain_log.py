"""Any game's log, read by the signs most logs share (1.173.0): levels, times, stacks and exceptions of made-up logs."""
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit.logs import plain


def parsed(text):
    return plain.parse(text, "game.log").entries


class PlainLogTests(unittest.TestCase):
    def test_a_level_is_the_word_a_line_gives_it(self):
        for text, level in (
                ("ERROR: no such lamp", "ERROR"), ("[ERROR] no such lamp", "ERROR"), ("[2026-12-04 10:11:12.345] [warn] cold", "WARN"),
                ("2026-12-04 10:11:12 SEVERE a thing", "FATAL"), ("10:11:12.3 | WARN | cold", "WARN"), ("Warning: cold", "WARN"),
                ("ERROR : General, 1712> cannot find", "ERROR"), ("System.NullReferenceException: gone", "ERROR"), ("[Info] fine", "INFO"),
                ("Trace: x", "TRACE")):
            with self.subTest(text):
                self.assertEqual(parsed(text)[0].level, level)

    def test_a_word_in_passing_is_no_level(self):
        for text in ("Loaded 12 things without any error", "errors found: 0", "The Warning System mod is on", "information about warnings"):
            with self.subTest(text):
                self.assertEqual(parsed(text)[0].level, "UNKNOWN")
        self.assertEqual([entry.level for entry in parsed("Loaded\nERROR: x")], ["INFO", "ERROR"])

    def test_the_time_is_kept_apart_from_the_words(self):
        entry = parsed("[2026-12-04T10:11:12.345Z] ERROR: no such lamp")[0]
        self.assertEqual((entry.time, entry.headline), ("2026-12-04T10:11:12.345", "ERROR: no such lamp"))
        self.assertEqual(parsed("10 lamps were lit")[0].time, "")

    def test_the_stacks_of_dotnet_unity_and_java_belong_to_their_message(self):
        dotnet, unity, java, last = parsed(
            "InvalidOperationException: empty\n  at Lamps.Light.On (System.Int32 n) [0x00001] in <abc>:0 \n"
            "   at Lamps.Room.All() in /src/Room.cs:line 12\n\n"
            "The room is dark\nUnityEngine.Debug:LogError(Object)\nLamps.Room:Check() (at Assets/Room.cs:40)\n(Filename: Assets/Room.cs Line: 40)\n"
            "java.lang.RuntimeException: gone\n    at zombie.Lamp.on(Lamp.java:7)\nAll done")
        self.assertEqual([(f["method"], f["line"]) for f in dotnet.frames], [("Lamps.Light.On", 0), ("Lamps.Room.All", 12)])
        self.assertEqual(dotnet.frames[1]["file"], "/src/Room.cs")
        self.assertEqual(dotnet.fingerprint, "InvalidOperationException < Lamps.Light.On < Lamps.Room.All")
        self.assertEqual((unity.level, unity.frames[1]["method"], unity.frames[1]["line"]), ("INFO", "Lamps.Room.Check", 40))
        self.assertEqual((java.level, java.frames[0]["file"]), ("ERROR", "Lamp.java"))
        self.assertEqual((last.headline, last.line), ("All done", 11))

    def test_only_the_end_of_a_log_too_large_is_read(self):
        with tempfile.TemporaryDirectory() as place:
            log = Path(place) / "game.log"
            log.write_bytes(b"first line\nsecond\nthird\n")
            self.assertEqual(plain.read(log), ("first line\nsecond\nthird\n", False))
            longest, plain.LONGEST = plain.LONGEST, 10
            self.addCleanup(setattr, plain, "LONGEST", longest)
            self.assertEqual(plain.read(log), ("third\n", True))
        self.assertEqual(len(plain.parse("x", "x", True).limits), 2)


if __name__ == "__main__":
    unittest.main()
