# python-tests: a repository's Python tests, several files at once

`python -m unittest discover -s tests` runs every test file one after another, on one processor. `python-tests` runs the same
files, each in a process of its own, several at once, and prints one summary in unittest's own words, so a gate step's
`unittest` parser reads it as before (1.226.0). On phobos-rimworld it took the Python tests from 131 s to 44 s.

## Read this first

- **Use it in a gate step in place of `unittest discover`**, with the same parser:
  `{"name": "python tests", "parser": "unittest", "cwd": "...", "run": ["{python}", "-m", "phobos_modkit", "python-tests", "--root", "{root}"]}`.
- **Each test file runs on its own**, as `python -m unittest discover -s tests -p test_x.py` would. A file that only worked
  because an earlier file had set something up (imported a helper, changed a setting) now fails on its own: give it what it needs.
  This kit had nine such files, each missing `import support`.
- **A test file that hangs fails by its name** (1.321.0): after `--file-timeout` seconds it is ended with everything it started,
  and the other files' results stand.
- **Git's file watcher is off in every test** (1.321.0), whatever the PC's git config says: a watcher that hangs holds up the git
  command that asked it for ever.
- **The run takes as long as its slowest file.** The JSON report names the five slowest; split or speed up the slowest first.
- Test files are found at the top of the start folder only. A test file in a package below it is refused by name, never left out
  unseen.

## Examples

```text
python -m phobos_modkit python-tests --root REPO                 every test file in REPO/tests, up to 8 at once
python -m phobos_modkit python-tests --root REPO -W error        warnings as errors in every test process
python -m phobos_modkit python-tests --root REPO --json          the totals, each file's time, the slowest five
```

## Reports and options

<!-- generated: options python-tests -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

Effect: runs other programs. Runs the repository's Python test files, several at once.

| Option | What it does | Default |
| --- | --- | --- |
| `--root VALUE` | the repository (default: the current folder) |  |
| `--start VALUE` | the folder of test files, relative to the root (default tests) | `tests` |
| `--pattern VALUE` | which files are test files (default test\*.py) | `test*.py` |
| `--jobs N` | test files run at once (default the processors, up to 8) |  |
| `--file-timeout SECONDS` | end a test file, and everything it started, after this long, and fail it by name (default 600; 0 for no limit) | `600` |
| `-W ACTION` | a warnings filter for each test process, as Python's own -W (such as error); repeatable |  |

- It also takes `--json` (print JSON instead of unittest's summary) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->

## Limits

- Output from tests that pass is dropped, as unittest drops it; a failing file's failures are printed as unittest printed them.
- Tests that share something outside their process (a fixed file path, a port) may now meet each other; such a test should take a
  temporary folder of its own.
