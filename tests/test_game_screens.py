"""game-runs' screens (1.197.0, GR3 and GR4): the standard save, the run's request, comparing pictures with the accepted set,
accepting, flagging and publishing, on synthetic pictures and a fake game. Nothing starts a real one."""
import io
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest import mock
import zlib

import support
from phobos_modkit import game_runs, game_screens, png
from test_game_runs import CONFIG, PRODUCTS, FakeGame


def chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def encode(width, height, pixel, channels=3, filters=(0,)):
    """A PNG of `pixel(x, y)` -> tuple, each row filtered by the next of `filters` in turn (0 none, 1 sub, 2 up, 4 Paeth)."""
    raw, previous = bytearray(), bytes(width * channels)
    for y in range(height):
        row = bytes(v for x in range(width) for v in pixel(x, y))
        kind = filters[y % len(filters)]
        out = bytearray()
        for i, value in enumerate(row):
            a = row[i - channels] if i >= channels else 0
            b, c = previous[i], (previous[i - channels] if i >= channels else 0)
            if kind == 0:
                base = 0
            elif kind == 1:
                base = a
            elif kind == 2:
                base = b
            elif kind == 3:
                base = (a + b) >> 1
            else:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                base = a if pa <= pb and pa <= pc else b if pb <= pc else c
            out.append((value - base) & 0xFF)
        raw += bytes([kind]) + out
        previous = row
    colour = {1: 0, 2: 4, 3: 2, 4: 6}[channels]
    return (png.SIGNATURE + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def gradient(x, y):
    return (x * 20 % 256, y * 30 % 256, (x + y) * 7 % 256)


class PngTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def write(self, name, data):
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_every_filter_reads_back_the_same_pixels(self):
        plain = png.read(self.write("a.png", encode(9, 7, gradient)))
        filtered = png.read(self.write("b.png", encode(9, 7, gradient, filters=(1, 2, 3, 4))))
        self.assertEqual((plain.width, plain.height), (9, 7))
        self.assertEqual(plain.rows, filtered.rows)
        self.assertEqual(plain.rgb(3, 2), gradient(3, 2))
        self.assertEqual(png.difference(plain, filtered), 0.0)

    def test_small_differences_pass_and_large_ones_count(self):
        base = self.write("a.png", encode(10, 10, gradient))
        smoothed = self.write("b.png", encode(10, 10, lambda x, y: tuple(min(255, v + 10) for v in gradient(x, y))))
        changed = self.write("c.png", encode(10, 10, lambda x, y: (255, 0, 0) if x < 2 else gradient(x, y)))
        taller = self.write("d.png", encode(10, 11, gradient))
        for quick in (False, True) if png.fast() else (False,):
            with self.subTest(quick=quick):
                self.assertEqual(png.files_differ(base, smoothed, quick=quick), 0.0)
                self.assertAlmostEqual(png.files_differ(base, changed, quick=quick), 0.2, places=2)
                self.assertEqual(png.files_differ(base, taller, quick=quick), 1.0)

    def test_the_fast_way_measures_as_the_reader_does(self):
        if not png.fast():
            self.skipTest("Pillow and numpy are not both installed")
        pairs = [
            (encode(9, 7, gradient, filters=(1, 2, 3, 4)),
             encode(9, 7, lambda x, y: (0, 0, 0) if (x + y) % 3 == 0 else gradient(x, y))),
            (encode(6, 6, lambda x, y: (*gradient(x, y), 255), channels=4),
             encode(6, 6, lambda x, y: (*gradient(x, y), 0) if x else (255, 255, 255, 255), channels=4)),
            (encode(5, 5, lambda x, y: (x * 50,), channels=1), encode(5, 5, lambda x, y: (y * 50,), channels=1)),
        ]
        for number, (one, two) in enumerate(pairs):
            first, second = self.write(f"f{number}.png", one), self.write(f"s{number}.png", two)
            with self.subTest(pair=number):
                self.assertAlmostEqual(png.files_differ(first, second, quick=True),
                                       png.files_differ(first, second, quick=False))
                self.assertGreater(png.files_differ(first, second, quick=True), 0.0)

    def test_the_fast_way_refuses_what_is_not_a_picture(self):
        if not png.fast():
            self.skipTest("Pillow and numpy are not both installed")
        base = self.write("a.png", encode(3, 3, gradient))
        with self.assertRaises(png.PngError):
            png.files_differ(base, self.write("b.png", b"GIF89a not really"), quick=True)

    def test_rgba_and_grey_are_read(self):
        rgba = png.read(self.write("a.png", encode(3, 3, lambda x, y: (*gradient(x, y), 128), channels=4)))
        self.assertEqual(rgba.rgb(2, 1), gradient(2, 1))
        grey = png.read(self.write("b.png", encode(3, 3, lambda x, y: (x * 50,), channels=1)))
        self.assertEqual(grey.rgb(2, 0), (100, 100, 100))

    def test_a_file_it_cannot_read_is_refused(self):
        with self.assertRaisesRegex(png.PngError, "not a PNG"):
            png.read(self.write("a.png", b"GIF89a"))

    def test_likeness_forgives_smoothing_and_catches_a_panel_gone(self):
        if not png.shapes():
            self.skipTest("scikit-image, Pillow and numpy are not all installed")
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
        font = ImageFont.load_default(size=14)       # the size of screen png.likeness's measurements used
        screen = Image.new("RGB", (1280, 720), (30, 32, 36))
        draw = ImageDraw.Draw(screen)
        for row in range(40):
            draw.text((20, 10 + row * 17), f"Radio mail {row}: QSL card from a station, 14.074 MHz FT8, signal -12 dB, row {row * 37}",
                      fill=(220, 220, 220), font=font)
        draw.rectangle((900, 100, 1200, 600), outline=(200, 150, 50), width=2)
        gone = screen.copy()
        ImageDraw.Draw(gone).rectangle((900, 100, 1200, 600), fill=(30, 32, 36))
        paths = {}
        for name, picture in {"base": screen, "smooth": screen.filter(ImageFilter.GaussianBlur(0.6)), "gone": gone}.items():
            paths[name] = self.folder / f"{name}.png"
            picture.save(paths[name])
        self.assertEqual(png.likeness(paths["base"], paths["base"]), 1.0)
        self.assertGreater(png.files_differ(paths["base"], paths["smooth"]), 0.005)
        self.assertGreaterEqual(png.likeness(paths["base"], paths["smooth"]), game_screens.LIKENESS)
        self.assertLess(png.likeness(paths["base"], paths["gone"]), game_screens.LIKENESS)
        tiny = self.write("tiny.png", encode(5, 5, gradient))
        self.assertIsNone(png.likeness(tiny, self.write("tiny2.png", encode(5, 5, lambda x, y: (0, 0, 0)))))
        self.assertIsNone(png.likeness(paths["base"], self.write("other.png", encode(9, 9, gradient))))


SCREENS = [{"key": "radio-mail", "select": "PhobosRadio_Station*", "open": "Phobos.Radio.UI.Window_RadioMail:Open",
            "code": ["src/Mail*.cs"], "docs": "docs/images/radio-mail.png", "workshop": "assets/workshop/radio-mail.png"},
           {"key": "qsl-album", "open": "Phobos.Radio.UI.Dialog_QslAlbum", "code": ["src/Qsl*.cs"]},
           {"key": "fleet", "mainTab": "PhobosFleet"}]


class FakeSavingGame(FakeGame):
    """A game with saves, which writes a picture of each screen it is asked for, as the run harness does."""

    def __init__(self, root):
        super().__init__(root)
        self.saves_folder = self.root / "Saves"
        self.saves_folder.mkdir(parents=True, exist_ok=True)
        for name in ("Older", "Newest"):
            (self.saves_folder / f"{name}.rws").write_text(f"<savegame>{name}</savegame>", encoding="utf-8")
        import os
        os.utime(self.saves_folder / "Older.rws", (1_000_000, 1_000_000))
        self.colour = {"radio-mail": (10, 20, 30), "qsl-album": (200, 100, 50)}

    def saves(self):
        return sorted(self.saves_folder.glob("*.rws"), key=lambda p: p.stat().st_mtime, reverse=True)

    def place_run_save(self, data, standard):
        target = Path(data) / "Saves" / "DthorgaRun.rws"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(Path(standard).read_bytes())
        return "DthorgaRun"


def git(root, *arguments):
    subprocess.run(["git", "-C", str(root), "-c", "core.fsmonitor=false", *arguments], check=True, capture_output=True)


class ScreensTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        (self.root / "src").mkdir()
        (self.root / "src" / "MailWindow.cs").write_text("class Mail {}\n", encoding="utf-8")
        (self.root / "src" / "QslAlbum.cs").write_text("class Qsl {}\n", encoding="utf-8")
        config = dict(CONFIG, kinds=[*CONFIG["kinds"], {"name": "screens", "mods": ["all"], "save": True, "screens": SCREENS}])
        (self.root / "config" / "game-runs.json").write_text(json.dumps(config), encoding="utf-8")
        (self.root / "config" / "products.json").write_text(json.dumps(PRODUCTS), encoding="utf-8")
        git(self.root, "init", "-q")
        git(self.root, "config", "core.fsmonitor", "false")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@example.com", "add", ".")
        git(self.root, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "start")
        self.environ = {"PHOBOS_MODKIT_CACHE": str(Path(self.tmp.name) / "cache")}
        self.game = FakeSavingGame(Path(self.tmp.name) / "game-place")
        patcher = mock.patch.object(game_runs, "installed_now", side_effect=lambda root, environ=None: {"PhobosFramework": "1 installed x"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_run(self, loaded=True):
        def runner(command, **options):
            value = next(a for a in command if a.startswith("-dthorga-run="))[len("-dthorga-run="):]
            kind, folder = value.split(":", 1)
            self.request = Path(folder, "request.txt").read_text(encoding="utf-8")
            (self.game.logs / "Player.log").write_text("INFO|Loaded\n", encoding="utf-8")
            taken = []
            for key, colour in self.game.colour.items() if loaded else []:
                Path(folder, f"{key}.png").write_bytes(encode(8, 8, lambda x, y, c=colour: c))
                taken.append(key)
            Path(folder, "screens.json").write_text(json.dumps(
                {"save": "DthorgaRun", "loaded": loaded, "taken": taken,
                 "passed": [{"key": "fleet", "why": "no main button is named PhobosFleet"}] if loaded else []}), encoding="utf-8")
            Path(folder, "run.json").write_text(json.dumps({"kind": kind, "mods": ["a"]}), encoding="utf-8")
        return runner

    def take(self, loaded=True):
        return game_runs.take(self.root, "screens", None, True, self.environ, runner=self.fake_run(loaded),
                              running=lambda names: set(), adapter=self.game)

    def rows(self):
        return {r["key"]: r for r in game_runs.screen_rows(self.root, "screens", self.environ)[2]}

    def test_a_screens_run_needs_the_standard_save_first(self):
        with self.assertRaisesRegex(game_runs.GameRunsError, "no standard save"):
            self.take()
        record = game_screens.choose_standard(self.root, self.game, None, False, self.environ)
        self.assertEqual(record["source"], "Newest")
        self.assertIsNone(game_screens.standard(self.root, self.environ))
        game_screens.choose_standard(self.root, self.game, "older", True, self.environ)
        self.assertEqual(game_screens.standard(self.root, self.environ)["source"], "Older")
        self.assertEqual((self.game.saves_folder / "Older.rws").read_text(encoding="utf-8"), "<savegame>Older</savegame>")

    def test_the_request_names_the_save_and_each_screen_and_the_pictures_are_kept(self):
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        result = self.take()
        self.assertEqual(result["mods"], "all")
        self.assertIn("save\tDthorgaRun\n", self.request)
        self.assertIn("screen\tradio-mail\tselect=PhobosRadio_Station*\topen=Phobos.Radio.UI.Window_RadioMail:Open\n", self.request)
        self.assertIn("screen\tfleet\tmainTab=PhobosFleet\n", self.request)
        self.assertEqual(result["screens"]["taken"], ["radio-mail", "qsl-album"])
        rows = self.rows()
        self.assertEqual(rows["radio-mail"]["state"], game_screens.NEW)
        self.assertEqual(rows["fleet"]["state"], game_screens.PASSED)
        self.assertIn("PhobosFleet", rows["fleet"]["why"])

    def test_a_save_that_did_not_load_is_a_finding(self):
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        result = self.take(loaded=False)
        self.assertEqual(result["findings"][0]["id"], "save-not-loaded")

    def test_a_change_is_expected_when_its_code_changed_and_unexplained_when_not(self):
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        self.take()
        run_kind, _, _, place = game_runs.screen_rows(self.root, "screens", self.environ)
        self.assertEqual(game_screens.accept(self.root, run_kind, place, None, self.environ), ["qsl-album", "radio-mail"])
        self.take()
        self.assertEqual({k: r["state"] for k, r in self.rows().items()},
                         {"radio-mail": game_screens.SAME, "qsl-album": game_screens.SAME, "fleet": game_screens.PASSED})
        self.game.colour = {"radio-mail": (250, 250, 250), "qsl-album": (0, 0, 0)}
        (self.root / "src" / "MailWindow.cs").write_text("class Mail { int changed; }\n", encoding="utf-8")
        self.take()
        rows = self.rows()
        self.assertEqual(rows["radio-mail"]["state"], game_screens.EXPECTED)
        self.assertEqual(rows["qsl-album"]["state"], game_screens.UNEXPLAINED)
        self.assertEqual(rows["qsl-album"]["difference"], 1.0)

    def test_where_ssim_measures_it_decides_and_the_pixel_share_is_still_shown(self):
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        self.take()
        run_kind, _, _, place = game_runs.screen_rows(self.root, "screens", self.environ)
        game_screens.accept(self.root, run_kind, place, None, self.environ)
        self.game.colour = {"radio-mail": (250, 250, 250), "qsl-album": (200, 100, 50)}
        self.take()
        with mock.patch.object(game_screens, "likeness", return_value=0.995):
            smoothed = self.rows()["radio-mail"]
        self.assertEqual((smoothed["state"], smoothed["difference"], smoothed["likeness"]), (game_screens.SAME, 1.0, 0.995))
        self.assertIn("shapes are alike", smoothed["why"])
        self.game.colour = {"radio-mail": (10, 20, 30), "qsl-album": (200, 100, 51)}
        self.take()
        with mock.patch.object(game_screens, "likeness", return_value=0.95):
            moved = self.rows()["qsl-album"]
        self.assertEqual((moved["state"], moved["difference"]), (game_screens.UNEXPLAINED, 0.0))
        self.assertIn("shapes do not match", moved["why"])
        with mock.patch.object(game_screens, "likeness", return_value=None):
            self.assertEqual(self.rows()["qsl-album"]["state"], game_screens.SAME)

    def test_a_flag_stays_until_the_screen_is_accepted_again(self):
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        self.take()
        out = io.StringIO()
        with mock.patch.object(game_runs, "_adapter", return_value=(self.game, self.game.program())):
            self.assertEqual(game_runs.main(["flag", "--root", str(self.root), "--screen", "qsl-album", "--words", "cut off"], out, self.environ), 0)
            self.assertEqual(self.rows()["qsl-album"]["flag"]["words"], "cut off")
            self.assertEqual(game_runs.main(["accept", "--root", str(self.root), "--screen", "qsl-album"], out, self.environ), 0)
        self.assertIsNone(self.rows()["qsl-album"]["flag"])
        self.assertEqual(game_runs.main(["accept", "--root", str(self.root), "--screen", "nothing"], io.StringIO(), self.environ),
                         game_runs.EXIT_REFUSED)

    def test_publish_copies_accepted_docs_pictures_and_offers_workshop_ones(self):
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        self.take()
        run_kind, _, _, place = game_runs.screen_rows(self.root, "screens", self.environ)
        self.assertEqual(game_screens.publish(self.root, run_kind, True, self.environ), [])
        game_screens.accept(self.root, run_kind, place, ["radio-mail"], self.environ)
        planned = game_screens.publish(self.root, run_kind, False, self.environ)
        self.assertEqual(planned, [("radio-mail", "docs", "docs/images/radio-mail.png"),
                                   ("radio-mail", "picks", "assets/workshop/radio-mail.png")])
        self.assertFalse((self.root / "docs" / "images" / "radio-mail.png").exists())
        game_screens.publish(self.root, run_kind, True, self.environ)
        self.assertTrue((self.root / "docs" / "images" / "radio-mail.png").is_file())
        offered = json.loads((self.root / "config" / "picks.json").read_text(encoding="utf-8"))["picks"]
        self.assertEqual([p["id"] for p in offered], ["screen-radio-mail"])
        self.assertEqual(offered[0]["slot"], "assets/workshop/radio-mail.png")
        self.assertEqual(game_screens.publish(self.root, run_kind, False, self.environ)[0][1], "picks")

    def test_a_screens_kind_runs_with_its_own_mod_list_and_is_due_on_installs(self):
        config = game_runs.load(self.root)
        self.assertEqual(game_runs.mods_of(game_runs.kind_of(config, "screens")), ["all"])
        self.assertEqual(game_runs.mods_of(game_runs.kind_of(config, "startup")), ["ours", "all"])
        with self.assertRaisesRegex(game_runs.GameRunsError, "runs with all"):
            game_runs.take(self.root, "screens", "ours", False, self.environ, running=lambda names: set(), adapter=self.game)
        game_screens.choose_standard(self.root, self.game, None, True, self.environ)
        self.take()
        self.assertEqual(game_runs.state(self.root, config, "screens", "all", self.game, self.environ)[0], game_runs.FRESH)
        with mock.patch.object(game_runs, "installed_now", return_value={"PhobosFramework": "2 installed y"}):
            self.assertEqual(game_runs.state(self.root, config, "screens", "all", self.game, self.environ)[0], game_runs.DUE)

    def test_a_thing_put_down_for_its_picture_is_asked_for_at_its_stage(self):
        screens = game_screens.screens_of({"name": "screens", "screens": [{"key": "hull-0", "thing": "Hull", "stage": 0}, {"key": "gate", "thing": "Gate"}]})
        text = game_screens.request_text("Run", screens)
        self.assertIn("screen\thull-0\tthing=Hull\tstage=0\n", text)
        self.assertIn("screen\tgate\tthing=Gate\n", text)

    def test_bad_screen_lists_are_refused(self):
        for screens, words in (([{"key": "Bad Key", "open": "X"}], "unique key"), ([{"key": "a"}], "names no tab"),
                               ([{"key": "a", "open": "X"}, {"key": "a", "open": "Y"}], "unique key"),
                               ([{"key": "a", "open": "X\tY"}], "holds a tab"),
                               ([{"key": "a", "thing": "Hull", "stage": "2"}], "whole number"), ([{"key": "a", "open": "X", "stage": 2}], "whole number")):
            with self.assertRaisesRegex(game_screens.ScreensError, words):
                game_screens.screens_of({"name": "screens", "screens": screens})


if __name__ == "__main__":
    unittest.main()
