"""game-runs' pictures run (1.362.0): test pictures held by a fake game while a fake counter is read. Nothing starts a real one."""
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import support  # noqa: F401
from phobos_modkit import game_pictures, game_runs, graphics_memory
from phobos_modkit.games.rimworld.mod_list import RimWorld
from phobos_modkit.report import render_markdown
from test_game_runs import CONFIG, PRODUCTS, FakeGame

MIB = 2**20
KIND = {"name": "pictures", "what": "Test pictures.", "mods": ["ours"],
        "pictures": {"sizes": [128, 64], "forms": ["png", "packed"], "cells": 4, "settle": 1, "hold": 2}}


def stamp(second):
    return datetime.fromtimestamp(1_800_000_000 + second, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class PicturingGame(FakeGame):
    def picture_forms(self):
        return ("png", "packed", "raw")

    def place_test_picture(self, folder, name, form, master):
        file = Path(folder) / "Textures" / f"{name}.png"
        file.parent.mkdir(parents=True)
        file.write_bytes(Path(master).read_bytes())
        return name, getattr(self, "refuses", "")


class FakeWatch(graphics_memory.Watch):
    """Answers as the game would, and holds readings of the counter for the same seconds."""

    def __init__(self, events, samples, stops=False):
        super().__init__()
        self.events, self.readings, self.cost, self.stops = events, len(samples), 0.01, stops
        self.samples = [(1_800_000_000 + at, dedicated * MIB, shared * MIB) for at, dedicated, shared in samples]
        self.why_not = "" if samples else "graphics memory is read from a counter only Windows has"

    def run(self, command, **options):
        folder = Path(next(a for a in command if a.startswith("-dthorga-run=")).split(":", 1)[1])
        self.request = (folder / "request.txt").read_text(encoding="utf-8").splitlines()
        self.there = sorted(p.name for p in (folder.parent / game_pictures.FOLDERS).rglob("*.png"))
        lines = [json.dumps(e) for e in self.events] + (['{"event": "hel'] if self.stops else [])
        (folder / game_pictures.FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")
        if not self.stops:
            (folder / "run.json").write_text(json.dumps({"kind": "pictures", "reachedMainMenu": True, "mods": ["a"]}), encoding="utf-8")


def reading(key, start, engine=0):
    return {"event": "reading", "key": key, "from": stamp(start), "to": stamp(start + 2), "engineTextureBytes": engine * MIB}


def held(key, side, width=None):
    return {"event": "held", "key": key, "width": width or side, "height": width or side, "format": "BC7", "zoomLevels": 8,
            "inSystemMemory": False, "loadSeconds": 0.5, "readySeconds": 0.2}


ENGINE = {"event": "engine", "engine": "Someengine", "engineVersion": "2.0", "card": "A card", "cardMostPixels": 32768,
          "gameMostPixels": 16384, "cardMegabytes": 24564}


class PicturesRunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "repo"
        (self.root / "config").mkdir(parents=True)
        (self.root / "config" / "products.json").write_text(json.dumps(PRODUCTS), encoding="utf-8")
        self.write_kind(KIND)
        self.environ = {"PHOBOS_MODKIT_CACHE": str(Path(self.tmp.name) / "cache")}
        self.game = PicturingGame(Path(self.tmp.name) / "game-place")
        patcher = mock.patch.object(game_runs, "installed_now", side_effect=lambda root, environ=None: {"PhobosFramework": "0.478.0 x"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def write_kind(self, kind):
        (self.root / "config" / "game-runs.json").write_text(json.dumps(CONFIG | {"kinds": [kind]}), encoding="utf-8")

    def take(self, watch=None, apply=True, running=lambda names: set()):
        return game_runs.take(self.root, "pictures", None, apply, self.environ, running=running, adapter=self.game, watch=watch)

    def state(self):
        return game_runs.state(self.root, game_runs.load(self.root), "pictures", "ours", self.game, self.environ)[0]

    def full(self):
        events = [ENGINE, reading("", 0, 100)]
        samples = [(1, 1000, 50)]
        for at, (key, side, cost) in enumerate((("png-64", 64, 10), ("packed-64", 64, 11), ("png-128", 128, 40), ("packed-128", 128, 41))):
            start = 10 + at * 20
            events += [{"event": "trying", "key": key}, reading(key, start, 100 + cost), held(key, side), reading("", start + 10, 100)]
            samples += [(start - 5, 9999, 0), (start + 1, 1000 + cost, 50), (start + 11, 1002, 50)]    # the first falls in no reading
        return FakeWatch([*events, {"event": "done"}], samples)

    def test_each_picture_costs_what_the_counter_showed_beyond_the_readings_beside_it(self):
        watch = self.full()
        result = self.take(watch)
        self.assertEqual([r["key"] for r in result["pictures"]["pictures"]], ["png-64", "packed-64", "png-128", "packed-128"])
        rows = {r["key"]: r for r in result["pictures"]["pictures"]}
        self.assertEqual((rows["png-64"]["rose"], rows["png-64"]["fell"]), (10 * MIB, 8 * MIB))
        self.assertEqual((rows["packed-64"]["rose"], rows["packed-64"]["engineSays"]), (9 * MIB, 11 * MIB))
        self.assertEqual(rows["png-64"]["reckoned"], 4096 + 1024 + 256 + 64 + 16 + 16 + 16 + 16)
        self.assertEqual(result["findings"], [])
        shown = render_markdown(game_runs.pictures_report(self.root, "pictures", self.environ)[0])
        self.assertIn("held whole", shown)
        self.assertIn("the card states 32,768 pixels, the game 16,384", shown)
        self.assertIn("13 readings took 0.01 s, outside the game", shown)
        self.assertIn("the largest 128 pixels a side", game_pictures.summary(result["pictures"]))

    def test_the_game_is_asked_for_each_and_the_pictures_are_gone_afterwards(self):
        watch = self.full()
        self.take(watch)
        place = game_runs.folder_of(self.root, "pictures", "ours", self.environ)
        self.assertIn("measure\tsettle=1\thold=2", watch.request)
        self.assertIn(f"picture\tpng-128\tfolder={place / game_pictures.FOLDERS / 'png-128'}\tpath=png-128\tcells=4", watch.request)
        self.assertEqual(watch.there, ["packed-128.png", "packed-64.png", "png-128.png", "png-64.png"])
        self.assertFalse((place / game_pictures.FOLDERS).exists())
        self.assertEqual(len((place / "run" / game_pictures.MEMORY_FILE).read_text(encoding="utf-8").splitlines()), 13)

    def test_a_refused_picture_is_an_answer_and_a_game_that_stopped_names_the_one_it_held(self):
        result = self.take(FakeWatch([ENGINE, {"event": "trying", "key": "png-64"}, {"event": "refused", "key": "png-64", "why": "too large"},
                                      {"event": "trying", "key": "packed-64"}], [(1, 1000, 0)], stops=True))
        states = {r["key"]: (r["state"], r["why"]) for r in result["pictures"]["pictures"]}
        self.assertEqual(states["png-64"], ("refused", "too large"))
        self.assertEqual(states["packed-64"][0], game_pictures.STOPPED)
        self.assertEqual(states["png-128"][0], game_pictures.NOT_REACHED)
        self.assertEqual([f["id"] for f in result["findings"]], ["no-run-file"])
        self.assertEqual(game_runs.release_blockers(self.root, "PhobosFramework", "0.478.0", self.environ), [])
        self.assertEqual(self.state(), game_runs.DUE)

    def test_a_picture_held_smaller_is_not_whole(self):
        told = self.take(FakeWatch([ENGINE, held("png-128", 128, width=64), {"event": "done"}], []))["pictures"]
        self.assertIn("held at 64 x 64", render_markdown(game_runs.pictures_report(self.root, "pictures", self.environ)[0]))
        self.assertIn("0 of 4 held whole; graphics memory not read: graphics memory is read from a counter only Windows has",
                      game_pictures.summary(told))

    def test_it_is_due_until_it_ran_to_its_end_and_again_for_a_new_build(self):
        self.assertEqual(self.state(), game_runs.NEVER)
        self.take(self.full())
        self.assertEqual(self.state(), game_runs.FRESH)
        with mock.patch.object(game_runs, "installed_now", side_effect=lambda root, environ=None: {"PhobosFramework": "0.479.0 y"}):
            self.assertEqual(self.state(), game_runs.FRESH)
        self.game.build = "1.7.6000 rev1"
        self.assertEqual(self.state(), game_runs.DUE)

    def test_it_is_refused_when_the_player_starts_the_game_while_the_pictures_are_made(self):
        answers = iter([set(), {"SomeGame.exe"}])
        watch = self.full()
        with self.assertRaisesRegex(game_runs.GameRunsError, "is running"):
            self.take(watch, running=lambda names: next(answers))
        self.assertFalse(hasattr(watch, "request"))

    def test_a_picture_that_cannot_be_made_refuses_the_run_and_leaves_nothing(self):
        self.game.refuses = "todds was not found"
        with self.assertRaisesRegex(game_runs.GameRunsError, "png-64 could not be made: todds was not found"):
            self.take(self.full())
        self.assertFalse((game_runs.folder_of(self.root, "pictures", "ours", self.environ) / game_pictures.FOLDERS).exists())

    def test_what_would_run_is_said_and_a_bad_list_is_refused(self):
        self.assertEqual(self.take(apply=False)["pictures"], ["png-64", "packed-64", "png-128", "packed-128"])
        for wrong, words in (({"sizes": [32]}, "each size"), ({"forms": ["gif"]}, "no form"), ({"sizes": []}, "a list of sizes"),
                             ({"sizes": [64, 64]}, "twice"), ({"hold": 0}, "hold"), ([], "an object")):
            self.write_kind(KIND | {"pictures": wrong})
            with self.subTest(wrong), self.assertRaisesRegex(game_runs.GameRunsError, words):
                self.take(apply=False)


class RimWorldPictureTests(unittest.TestCase):
    def test_each_form_is_laid_out_as_a_mods_and_packed_leaves_only_the_dds(self):
        with tempfile.TemporaryDirectory() as tmp:
            master = Path(tmp) / "64.png"
            game_pictures.draw(master, 64)
            game = RimWorld.__new__(RimWorld)
            game.environ, game.settings = {}, None

            def encode(folder, todds):
                for file in Path(folder).rglob("*.png"):
                    file.with_suffix(".dds").write_bytes(b"DDS ")
                return 0, ""
            with mock.patch("phobos_modkit.games.rimworld.textures.todds_path", return_value=Path("todds.exe")), \
                    mock.patch("phobos_modkit.games.rimworld.textures.encode", side_effect=encode):
                for form, file in (("png", "a.png"), ("raw", "a_Uncompressed.png"), ("packed", "a.dds")):
                    path, refused = game.place_test_picture(Path(tmp) / form, "a", form, master)
                    self.assertEqual((path, refused), ("DthorgaRun/" + file.rsplit(".", 1)[0], ""))
                    self.assertEqual([p.name for p in (Path(tmp) / form / "Textures" / "DthorgaRun").iterdir()], [file])
            with mock.patch("phobos_modkit.games.rimworld.textures.todds_path", return_value=None):
                self.assertIn("todds was not found", game.place_test_picture(Path(tmp) / "none", "a", "packed", master)[1])


class WatchTests(unittest.TestCase):
    class FakeCounter:
        def read(self, pid):
            return {"dedicated": pid, "shared": 1}

        def close(self):
            pass

    def test_a_program_is_read_until_it_closes(self):
        watch = graphics_memory.Watch(self.FakeCounter, every=0.02)
        began = time.time()
        done = watch.run([sys.executable, "-c", "import time; time.sleep(0.2)"], stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0)
        self.assertGreater(len(watch.samples), 1)
        self.assertEqual(watch.between(began, time.time())["shared"], 1)
        self.assertIsNone(watch.between(0, 1))
        self.assertEqual(len(watch.lines().splitlines()), len(watch.samples))

    def test_a_program_that_does_not_close_is_ended_as_subprocess_does(self):
        watch = graphics_memory.Watch(self.FakeCounter, every=0.02)
        with self.assertRaises(subprocess.TimeoutExpired):
            watch.run([sys.executable, "-c", "import time; time.sleep(60)"], timeout=0.2, stdin=subprocess.DEVNULL)

    def test_a_counter_that_cannot_be_read_says_why_and_the_program_still_runs(self):
        def none():
            raise graphics_memory.GraphicsMemoryError("no counter here")
        watch = graphics_memory.Watch(none)
        self.assertEqual(watch.run([sys.executable, "-c", ""], stdin=subprocess.DEVNULL).returncode, 0)
        self.assertEqual((watch.why_not, watch.samples), ("no counter here", []))

    @unittest.skipUnless(sys.platform == "win32", "only Windows has the counter")
    def test_windows_own_counter_opens_or_says_why(self):
        try:
            counter = graphics_memory.Counter()
        except graphics_memory.GraphicsMemoryError as refused:     # a computer with no graphics card has no such counter
            self.assertIn("counter", str(refused))
            return
        self.assertIsNone(counter.read(-1))
        counter.close()


if __name__ == "__main__":
    unittest.main()
