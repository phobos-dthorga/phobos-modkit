"""The kit without Pillow (1.246.1): D'thorga Companion carries python.org's bare embedded Python, so a module that imported Pillow
as it loaded made every command fail there. Each case runs in a fresh Python with Pillow hidden."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

import support  # noqa: F401

PYTHON_FOLDER = Path(__file__).resolve().parents[1] / "python"
HIDE = "import sys; sys.modules['PIL'] = None; sys.argv[0] = 'phobos_modkit'; import runpy; runpy.run_module('phobos_modkit', run_name='__main__')"


def run(*arguments, cwd=PYTHON_FOLDER):
    return subprocess.run([sys.executable, "-B", "-c", HIDE, *arguments], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", env={**os.environ, "PYTHONPATH": str(PYTHON_FOLDER), "PYTHONIOENCODING": "utf-8"},
                          stdin=subprocess.DEVNULL)


class WithoutPillowTests(unittest.TestCase):
    def test_every_command_still_lists(self):
        answer = run("manifest", "--json")
        self.assertEqual(answer.returncode, 0, answer.stderr[-2000:])
        self.assertIn("workshop-cards", answer.stdout)

    def test_check_runs_and_draw_refuses_in_words(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "cards.json").write_text(json.dumps({"title": "Example", "folder": "images", "cards": []}), encoding="utf-8")
            check = run("workshop-cards", "check", "--root", str(root), "--json")
            self.assertNotIn("Traceback", check.stderr, check.stderr[-2000:])
            draw = run("workshop-cards", "draw", "--root", str(root), "--list", "cards.json", "--json")
            self.assertEqual(draw.returncode, 3, draw.stderr[-2000:])
            self.assertIn("drawing needs Pillow", draw.stdout)


if __name__ == "__main__":
    unittest.main()
