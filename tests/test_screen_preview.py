"""screen-preview: a repository's scenes drawn without the game.

What is read from a config, how a picture is told from the last one, and what is said of it are tested on their own. The drawing itself
runs on a hand-written game, engine and mod (fixtures/dotnet/PreviewFixture) where Windows and the .NET SDK are, and fails rather than
skips there when PHOBOS_REQUIRE_NATIVE is set."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (puts the package on the path)

from phobos_modkit import screen_preview as sp

try:
    from PIL import Image
except ImportError:
    Image = None

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "dotnet" / "PreviewFixture"
CAN_DRAW = sys.platform == "win32" and shutil.which("dotnet") is not None
REQUIRE = bool(os.environ.get("PHOBOS_REQUIRE_NATIVE")) and sys.platform == "win32"


def repository(root, **changes):
    config = {"schemaVersion": 1, "game": "rimworld", "mods": ["mods/Mod"],
              "assemblies": [{"file": "mods/Mod/Mod.dll", "project": "src/Mod.csproj"}], "scenes": ["scenes/*.cs"], **changes}
    for name in ("mods/Mod/Mod.dll", "src/Mod.csproj", "src/Boat.cs", "scenes/One.cs", "config/x"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    (root / sp.CONFIG).write_text(json.dumps(config), encoding="utf-8")
    return root


class ConfigTests(unittest.TestCase):
    def read(self, **changes):
        with tempfile.TemporaryDirectory() as tmp:
            return sp.read_config(repository(Path(tmp), **changes))

    def test_a_whole_config_is_read(self):
        config, why = self.read()
        self.assertIsNone(why)
        self.assertEqual([a["name"] for a in config["assemblies"]], ["mods/Mod/Mod.dll"])
        self.assertEqual([p.name for p in config["scenes"]], ["One.cs"])

    def test_no_assembly_outside_the_repository_is_ever_run(self):
        for file in ("../Other/Other.dll", "C:/Games/Other.dll", "/games/Other.dll", "mods/Mod/Mod.exe", None):
            config, why = self.read(assemblies=[{"file": file, "project": "src/Mod.csproj"}])
            self.assertIsNone(config, file)
            self.assertIn("no other is ever run", why)

    def test_an_assembly_with_no_source_here_is_refused(self):
        for project in (None, "src/Nothing.csproj", "../Other.csproj"):
            config, why = self.read(assemblies=[{"file": "mods/Mod/Mod.dll", "project": project}])
            self.assertIsNone(config)
            self.assertIn("known to be ours", why)

    def test_what_is_wrong_is_said(self):
        self.assertIn("no stand-ins for the game", self.read(game="chess")[1])
        self.assertIn("no stand-ins for the game", self.read(game="../rimworld")[1])
        self.assertIn("schemaVersion", self.read(schemaVersion=9)[1])
        self.assertIn("not in this repository", self.read(mods=["mods/Gone"])[1])
        self.assertIn("at least one", self.read(scenes=["scenes/none-*.cs"])[1])

    def test_an_assembly_older_than_its_source_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = repository(Path(tmp))
            assembly = sp.read_config(root)[0]["assemblies"][0]
            os.utime(root / "mods/Mod/Mod.dll", (2000, 2000))
            os.utime(root / "src/Boat.cs", (1000, 1000))
            self.assertIsNone(sp.stale(assembly))
            os.utime(root / "src/Boat.cs", (3000, 3000))
            self.assertIn("older than 1 of its source files", sp.stale(assembly))
            assembly["file"].unlink()
            self.assertIn("not built", sp.stale(assembly))

    def test_the_newest_reference_assemblies_are_taken(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("1.9.2/ref/net8.0", "1.10.0/ref/net9.0", "1.10.0/ref/net10.0", "1.10.0/ref/net48"):
                (Path(tmp) / "some.ref" / name).mkdir(parents=True)
            found = sp.references("some.ref", {"NUGET_PACKAGES": tmp})
            self.assertEqual(found.relative_to(tmp).as_posix(), "some.ref/1.10.0/ref/net10.0")
            with self.assertRaises(sp.PreviewError):
                sp.references("other.ref", {"NUGET_PACKAGES": tmp})


class PictureTests(unittest.TestCase):
    def test_a_picture_is_new_changed_or_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "boat.png").write_bytes(b"one")
            self.assertEqual(sp.compare(out, {"Key": "boat"}, {}), "new")
            last = sp.keep_last(out, ["boat", "gone"])
            self.assertEqual(sp.compare(out, {"Key": "boat"}, last), "same")
            self.assertFalse((out / "before").exists())
            (out / "boat.png").write_bytes(b"two")
            self.assertEqual(sp.compare(out, {"Key": "boat"}, last), "changed")
            self.assertEqual((out / "before" / "boat.png").read_bytes(), b"one")

    @unittest.skipUnless(Image, "needs Pillow")
    def test_a_few_pixels_alone_are_no_change_and_two_that_touch_are(self):
        def picture(*marks, size=(60, 40)):
            image = Image.new("RGBA", size, (20, 24, 28, 255))
            for place in marks:
                image.putpixel(place, (230, 230, 230, 255))
            out = io.BytesIO()
            image.save(out, "PNG")
            return out.getvalue()

        plain = picture()
        self.assertTrue(sp.only_strays(picture((3, 4)), plain))
        self.assertTrue(sp.only_strays(picture((3, 4), (5, 4), (59, 39)), plain))
        self.assertFalse(sp.only_strays(picture((3, 4), (4, 5)), plain))
        self.assertFalse(sp.only_strays(picture(*((x, 0) for x in range(0, 2 * sp.MOST_STRAYS + 2, 2))), plain))
        self.assertFalse(sp.only_strays(picture(size=(60, 41)), plain))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "boat.png").write_bytes(picture((3, 4)))
            self.assertEqual(sp.compare(out, {"Key": "boat"}, {"boat": plain}), "same")
            self.assertEqual((out / "boat.png").read_bytes(), plain)
            self.assertFalse((out / "before").exists())

    def test_the_page_escapes_what_the_code_said(self):
        with tempfile.TemporaryDirectory() as tmp:
            scene = {"Key": "boat", "Title": "A <boat>", "Failed": None, "state": "changed", "Said": ["error: <b>"],
                     "Findings": [{"Kind": "over a button", "Words": "Row <1>", "Other": "Fit", "X": 3, "Y": 4}]}
            sp.page([scene], Path(tmp))
            text = (Path(tmp) / "index.html").read_text(encoding="utf-8")
            self.assertIn("A &lt;boat&gt;", text)
            self.assertIn("error: &lt;b&gt;", text)
            self.assertIn("lies over the button", text)
            self.assertIn("before/boat.png", text)


class CommandTests(unittest.TestCase):
    def run_it(self, *args, platform=None):
        out = io.StringIO()
        return sp.main([*args, "--json"], out, platform), out

    def test_a_repository_with_no_scenes_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self.run_it("draw", "--root", tmp)
            self.assertEqual(code, sp.EXIT_USAGE)
            self.assertIn("no scenes to draw", json.loads(out.getvalue())["data"]["problem"])

    def test_elsewhere_than_windows_it_says_why_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self.run_it("draw", "--root", str(repository(Path(tmp))), platform="linux")
            self.assertEqual(code, sp.EXIT_CANNOT)
            self.assertIn("Windows", json.loads(out.getvalue())["data"]["problem"])


@unittest.skipUnless(CAN_DRAW or REQUIRE, "needs Windows and the .NET SDK")
class DrawingTests(unittest.TestCase):
    """
    One drawing of the fixture, looked at from every side: building it takes a while, so all the tests share it. The kit's C# is built where a
    game repository holds it, under that repository's own build targets, which must not reach it (they did, 27 Dec 2026).
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.tmp.cleanup)
        root = Path(cls.tmp.name).resolve()
        shutil.copytree(FIXTURE, root / "f", ignore=shutil.ignore_patterns("bin", "obj"))
        cls.repo = root / "f" / "Repo"
        built = root / "built"
        done = subprocess.run(["dotnet", "build", str(cls.repo / "src/Mod/Mod.csproj"), "-c", "Release", "-o", str(built), "-v", "q", "--nologo"],
                              capture_output=True, text=True, check=False)
        if done.returncode:
            raise AssertionError(done.stdout[-2000:])
        shutil.copy2(built / "FixtureMod.dll", cls.repo / "mods/Mod/FixtureMod.dll")
        shapes = root / "nuget" / "krafs.rimworld.ref" / "1.0.0" / "ref" / "net10.0"
        shapes.mkdir(parents=True)
        for name in ("Assembly-CSharp.dll", "UnityStubs.dll"):
            shutil.copy2(built / name, shapes / name)
        real = sp.references
        found = mock.patch.object(sp, "references", lambda package, environ=None, inside="ref": real(package, {"NUGET_PACKAGES": str(root / "nuget")}, inside))
        holder = root / "game-repository"
        shutil.copytree(sp.native.KIT_ROOT / "dotnet", holder / "external" / "kit" / "dotnet", ignore=shutil.ignore_patterns("bin", "obj"))
        (holder / "Directory.Build.targets").write_text(
            '<Project><Target Name="NotTheKits" BeforeTargets="CoreCompile"><Error Text="the repository\'s targets reached the kit" /></Target></Project>',
            encoding="utf-8")
        held = mock.patch.object(sp.native, "KIT_ROOT", holder / "external" / "kit")
        cached = mock.patch.object(sp.cache, "folder", lambda name: root / "cache" / name)
        for patch in (found, cached, held):
            patch.start()
            cls.addClassCleanup(patch.stop)
        cls.out = root / "pictures"
        cls.code, cls.data = cls.draw()
        cls.scenes = {s["key"]: s for s in cls.data["scenes"]}

    @classmethod
    def draw(cls, *more):
        out = io.StringIO()
        code = sp.main(["draw", "--root", str(cls.repo), "--out", str(cls.out), "--json", "--no-redact", *more], out)
        data = json.loads(out.getvalue())["data"]
        if data.get("problem"):
            raise AssertionError(data["problem"])
        return code, data

    def test_a_window_is_drawn_from_the_mods_own_file_and_defs(self):
        boat = self.scenes["boat"]
        self.assertIsNone(boat["failed"])
        self.assertEqual((boat["width"], boat["height"], boat["state"]), (420, 220, "new"))
        self.assertTrue((self.out / "boat.png").read_bytes().startswith(b"\x89PNG"))
        self.assertEqual((boat["said"], boat["blanks"]), ([], []))
        self.assertTrue((self.out / "index.html").is_file())

    def test_a_click_is_one_click(self):
        self.assertIsNone(self.scenes["boat-pressed"]["failed"])
        self.assertNotEqual((self.out / "boat.png").read_bytes(), (self.out / "boat-pressed.png").read_bytes())

    def test_words_over_words_and_words_with_no_room_are_found(self):
        found = {(f["kind"], f["words"][:8]) for f in self.scenes["muddle"]["findings"]}
        self.assertIn(("over other words", "The firs"), found)
        self.assertIn(("no room", "Far more"), found)
        self.assertEqual(self.scenes["boat"]["findings"], [])

    def test_what_the_stand_ins_lack_is_blank_and_named(self):
        harbour = self.scenes["harbour"]
        self.assertIsNone(harbour["failed"])
        self.assertIn("Verse.Window_Chart.Tides", harbour["blanks"])
        self.assertIn("Verse.Harbour`1/Berth.Depth", harbour["blanks"])

    def test_a_blank_carries_the_interfaces_its_shape_declares(self):
        # A compiled foreach asks a struct's enumerator to be IDisposable: nine scenes of phobos-rimworld failed on it (28 Dec 2026).
        # The window checks what it gets and fails with what it got, so a scene that was drawn had every answer right.
        shoal = self.scenes["shoal"]
        self.assertIsNone(shoal["failed"])
        self.assertIn("Verse.Shoal/Enumerator.MoveNext", shoal["blanks"])
        self.assertNotIn("Verse.Buoy.ExposeData", shoal["blanks"])

    def test_one_scene_that_fails_spoils_no_other(self):
        self.assertEqual(self.code, sp.EXIT_WRONG)
        self.assertIn("a rope came loose", self.scenes["broken"]["failed"])
        self.assertIn('nothing on the screen says "no such words"', self.scenes["lost"]["failed"])

    def test_the_same_scene_is_drawn_the_same_and_strict_refuses_a_finding(self):
        code, data = self.draw("--scene", "boat")
        self.assertEqual((code, data["scenes"][0]["state"]), (sp.EXIT_OK, "same"))
        self.assertEqual(self.draw("--scene", "muddle")[0], sp.EXIT_OK)
        self.assertEqual(self.draw("--scene", "muddle", "--strict")[0], sp.EXIT_WRONG)


if __name__ == "__main__":
    unittest.main()
