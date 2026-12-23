"""A run begun before it is asked (`--ready`): it answers as an ordinary run does, once, and ends with whoever began it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import support
from phobos_modkit import cleanup, ready

PYTHON = support.ROOT / "python"
KIT = ["-m", "phobos_modkit"]
SOON = 60
# Reports that read nothing of this PC's: the kit itself, the test's own empty folders, and two that refuse.
REPORTS = (["claims", "list", "--json"], ["rules", "list", "--json"], ["settings", "list", "--json"], ["claims", "list"],
           ["manifest", "--json"], ["decisions", "list", "--root", "no such folder é", "--json"], ["claims", "nothing-like-this"],
           ["no-such-command"], ["--help"])


class Ready(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.environ = {**os.environ, **support.isolated_environ(self.temp.name), "PYTHONDONTWRITEBYTECODE": "1",
                        "PYTHONIOENCODING": "utf-8", "PHOBOS_MODKIT_PROGRESS": "1"}

    def begin(self, *options, code=None):
        started = subprocess.Popen([sys.executable, *options, *(KIT if code is None else ["-c", code]), ready.SWITCH],
                                   cwd=PYTHON, env=self.environ, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        self.addCleanup(started.kill)
        return started

    def tell(self, started, said):
        printed, wrote = started.communicate(said if isinstance(said, bytes) else (json.dumps(said) + "\n").encode(), timeout=SOON)
        return started.returncode, printed, wrote

    def test_it_answers_as_an_ordinary_run_does(self):
        begun = [self.begin() for _ in REPORTS]
        asked = [subprocess.Popen([sys.executable, *KIT, *words], cwd=PYTHON, env=self.environ, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) for words in REPORTS]
        for words, early, plain in zip(REPORTS, begun, asked):
            with self.subTest(words):
                printed, wrote = plain.communicate(timeout=SOON)
                self.assertEqual((plain.returncode, printed, wrote), self.tell(early, words))
                self.assertTrue(printed or wrote)

    def test_its_input_ending_first_ends_it_in_silence(self):
        self.assertEqual((0, b"", b""), self.tell(self.begin(), b""))
        self.assertEqual((0, b"", b""), self.tell(self.begin(), b'["claims", "li'), "half a line is no question")

    def test_a_line_that_is_no_list_of_words_is_refused(self):
        for line in (b"claims list", b'"claims"', b"[]", b'["claims", 1]', b'["--ready"]', b"\xff"):
            with self.subTest(line), self.assertRaises(ValueError):
                ready.words_of(line)
        code, printed, wrote = self.tell(self.begin(), b"claims list\n")
        self.assertEqual((2, b""), (code, printed))
        self.assertIn(b"a JSON list", wrote)

    def test_a_program_started_inside_the_reading_finds_no_input(self):
        """One that reads its input would otherwise wait for the program that began this run, or eat what it wrote."""
        code = ("import subprocess, sys; from phobos_modkit import ready; said = ready.words(); "
                "read = 'import sys; print(repr(sys.stdin.read()))'; "
                "subprocess.run([sys.executable, '-c', read]); subprocess.run([sys.executable, '-c', read], stdout=sys.stderr); "
                "print(repr(sys.stdin.read()), said, sys.argv[1:], flush=True)")
        started = self.begin(code=code)
        # The input stays open, with more in it.
        started.stdin.write(b'["claims", "list"]\nleft over\n')
        started.stdin.flush()
        self.assertEqual(0, started.wait(SOON))
        self.assertEqual(["''", "'' ['claims', 'list'] ['claims', 'list']"], started.stdout.read().decode().split("\r\n" if os.name == "nt" else "\n")[:-1])
        self.assertEqual("''", started.stderr.read().decode().strip())
        for pipe in (started.stdin, started.stdout, started.stderr):
            try:
                pipe.close()
            except OSError:
                pass

    def test_it_is_no_report(self):
        from phobos_modkit.commands import COMMANDS
        self.assertNotIn(ready.SWITCH, COMMANDS)
        self.assertIn("companion-compiled", cleanup.cache_policies())


class Compiled(unittest.TestCase):
    def test_compiled_files_go_only_where_the_run_was_told_and_never_from_what_it_starts(self):
        with tempfile.TemporaryDirectory() as temp:
            kept, elsewhere = Path(temp) / "kept", Path(temp) / "elsewhere"
            elsewhere.mkdir()
            (elsewhere / "started.py").write_text("import beside\n", encoding="utf-8")
            (elsewhere / "beside.py").write_text("", encoding="utf-8")
            environ = {**os.environ, **support.isolated_environ(temp), "PYTHONDONTWRITEBYTECODE": "1"}
            run = [sys.executable, "-X", f"pycache_prefix={kept}"]
            subprocess.run([*run, *KIT, "rules", "list"], cwd=PYTHON, env=environ, check=True, capture_output=True)
            made = {path.name.split(".")[0] for path in kept.rglob("*.pyc")}
            self.assertLessEqual({"commands", "report", "rules_cli"}, made)
            code = ("import runpy, subprocess, sys; sys.argv[1:] = ['--help']\n"
                    "try: runpy.run_module('phobos_modkit', run_name='__main__')\nexcept SystemExit: pass\n"
                    f"subprocess.run([sys.executable, {str(elsewhere / 'started.py')!r}], check=True)")
            subprocess.run([*run, "-c", code], cwd=PYTHON, env=environ, check=True, capture_output=True)
            self.assertEqual([], list(elsewhere.rglob("*.pyc")))
            self.assertFalse(any(path.name.startswith("beside") for path in kept.rglob("*.pyc")))

    def test_without_a_folder_named_none_are_written(self):
        code = ("import runpy, sys; sys.argv[1:] = ['--help']\n"
                "try: runpy.run_module('phobos_modkit', run_name='__main__')\nexcept SystemExit: pass\n"
                "print(sys.dont_write_bytecode)")
        environ = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
        printed = subprocess.run([sys.executable, "-c", code], cwd=PYTHON, env=environ, check=True, capture_output=True, text=True)
        self.assertEqual("True", printed.stdout.split()[-1])


if __name__ == "__main__":
    unittest.main()
