"""The lines that let agent sessions work together, as a plugin Claude Code installs with one command (1.384.0; phobos-companion's
docs/session-plugin.md, CC60 to CC69). `sessions plugin --out FOLDER` writes the whole marketplace repository from this kit's own table, so the
plugin and the lines to copy (agent_setup.PARTS) cannot drift apart.

- **It holds only the calls.** What they do is in D'thorga Companion, which updates itself. A plugin of a marketplace like this one does not.
- **Its calls are a promise**: an old plugin asks for the same words for good (tests/test_agent_plugin.py holds each).
- **It starts the Companion's own Python straight, with no shell between** (the trial of 31 Dec 2026: 30 to 45 ms less at every step, and no Git for
  Windows needed). Claude Code gives it the path the person installed it with. Where the Companion is gone, each hook says in one line that the
  file is not there, and nothing is held up.
- **It ends with 1 for every fault**, never 2, which would block what it was asked about.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys

from . import agent_setup

MARKET, PLUGIN, VERSION = "dthorga", "dthorga-sessions", "1.0.0"
REPOSITORY = "phobos-dthorga/dthorga-sessions"
FULL = f"{PLUGIN}@{MARKET}"
OPTION = "python"
SHOWN = "D'thorga Sessions"
ABOUT = "Lets several Claude Code sessions on one PC work together, through D'thorga Companion: questions while you are away, answers, notes, claims and messages."
START = "import sys; from phobos_modkit.__main__ import main; sys.exit(1 if main() else 0)"
# What the plugin's own call for a part says more than the line to copy: the words about claims, which a person who copies puts in their CLAUDE.md.
MORE = {agent_setup.HOLDS: ("--how",)}
HOME = f"https://github.com/{REPOSITORY}"
COMPANION = "https://github.com/phobos-dthorga/phobos-companion"
READS = {
    agent_setup.AWAY: "whether a key was pressed lately, and what is asked. Keeps the time, the kind and the folder of what it turned back, for a week",
    agent_setup.ANSWERS: "the questions in the repository's `config/decisions.json`, and your answers. Keeps nothing",
    agent_setup.NOTES: "the notes you wrote on the Companion's pages about this project. Keeps nothing",
    agent_setup.HOLDS: "the board of claims, and which files are changed here. Keeps that the session runs",
    agent_setup.MESSAGES: "whether a message is kept for this session. Keeps when it was shown",
}


def hooks():
    """The plugin's hooks/hooks.json."""
    found = {}
    for part, _, events, _ in agent_setup.PARTS:
        for event, (matcher, _, words) in events.items():
            one = {"type": "command", "command": f"${{user_config.{OPTION}}}", "args": ["-c", START, *words, *MORE.get(part, ())],
                   "timeout": agent_setup.START_S if event == "SessionStart" else agent_setup.TIMEOUT_S, "onFailure": "continue"}
            found.setdefault(event, []).append({**({"matcher": matcher} if matcher else {}), "hooks": [one]})
    return {"hooks": found}


def _readme():
    parts = "\n".join(f"| {words} | {READS[part][0].upper()}{READS[part][1:]} |" for part, words, _, _ in agent_setup.PARTS)
    return f"""# {SHOWN}

{ABOUT}

**It needs [D'thorga Companion]({COMPANION}) on the same PC**, and does nothing without it: this plugin holds only the calls, and everything they do is in
the Companion.

## Install it

Open the Companion, then **Sessions**, then **Set your sessions up to work together**. It shows one command with this PC's own path in it. It looks like this:

```text
claude plugin install {PLUGIN} --marketplace {REPOSITORY} --config "{OPTION}=PATH TO THE COMPANION'S PYTHON"
```

Start a new session afterwards.

- **Do not have both.** If you copied the Companion's lines into Claude Code's settings before, take them out: each would run twice.
- **Take it out** with `claude plugin uninstall {FULL}`. Do that before you remove the Companion: without it, each step says that a file is not there.

## What it does, what it reads and what it keeps

It asks for no permission, brings no tool and no server, and sends nothing anywhere. All it keeps stays in the Companion's folder on this PC.

| What it does | What it reads and keeps |
| --- | --- |
{parts}

## About these files

They are written by the tool kit ([phobos-modkit](https://github.com/phobos-dthorga/phobos-modkit), `sessions plugin`). Change them there, not here.

Dthorga is how a search finds us without the apostrophe. MIT licence for the code; the names are ours: see `LICENSE`.
"""


LICENCE = """MIT License

Copyright (c) 2026 Phobos A. D'thorga (House D'thorga)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

This repository holds one Claude Code plugin and the list that offers it. It holds nothing of Claude Code or of any game.

Art and sound: the textures, icons, pictures and sounds made by Phobos A. D'thorga (House D'thorga) for this repository, including
those made with AI image and sound tools, are licensed under the Creative Commons Attribution 4.0 International licence (CC BY 4.0,
https://creativecommons.org/licenses/by/4.0/). Credit: "House D'thorga (dthorga)". This does not cover recordings in the public
domain, which keep that status and their own credit, or anything excluded above.

Names: neither licence grants the use of the names "D'thorga", "House D'thorga" or "Phobos D'thorga", the names of this
repository's mods and tools, or their logos and Workshop preview images. A fork or reupload must use its own name and preview, and
should say what it is based on.
"""


def files():
    """{path: text} of the whole repository."""
    owner = {"name": "House D'thorga", "url": "https://github.com/phobos-dthorga"}
    plugin = {"name": PLUGIN, "displayName": SHOWN, "version": VERSION, "description": ABOUT, "author": owner, "homepage": HOME, "repository": HOME,
              "license": "MIT", "keywords": ["dthorga", "sessions", "coordination", "hooks"],
              "userConfig": {OPTION: {"type": "file", "title": "D'thorga Companion's Python", "required": True,
                                      "description": "The Companion shows it on its Sessions page: python.exe, in the folder it is installed in"}}}
    market = {"name": MARKET, "owner": owner, "description": "Plugins for Claude Code from House D'thorga (dthorga)",
              "plugins": [{"name": PLUGIN, "source": f"./plugins/{PLUGIN}", "description": ABOUT}]}
    inside = f"plugins/{PLUGIN}"
    text = lambda data: json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    return {".claude-plugin/marketplace.json": text(market), f"{inside}/.claude-plugin/plugin.json": text(plugin), f"{inside}/hooks/hooks.json": text(hooks()),
            f"{inside}/README.md": _readme(), f"{inside}/LICENSE": LICENCE, "README.md": _readme(), "LICENSE": LICENCE,
            ".gitattributes": "* text=auto eol=lf\n"}


def write(folder):
    """Writes the repository's files; returns those that changed."""
    changed = []
    for path, words in files().items():
        file = Path(folder) / path
        if file.is_file() and file.read_text(encoding="utf-8") == words:
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(words, encoding="utf-8", newline="\n")
        changed.append(path)
    return changed


def claude_program(environ=None, home=None):
    """Claude Code's own program: on the PATH, else the one its VS Code add-on carries (many have only that), else None."""
    environ = os.environ if environ is None else environ
    found = shutil.which("claude", path=environ.get("PATH"))
    if found:
        return "claude"
    home = Path(home or environ.get("USERPROFILE") or environ.get("HOME") or Path.home())
    carried = [p for place in (".vscode", ".vscode-insiders", ".cursor") for p in (home / place / "extensions").glob("anthropic.claude-code-*/resources/native-binary/claude*")
               if p.name in ("claude", "claude.exe")]
    return str(max(carried, key=lambda p: p.stat().st_mtime)) if carried else None


def command(environ=None, python=None, platform=sys.platform, home=None):
    """The one command, whole, for this system's own terminal (PowerShell on Windows); None from a checkout of this kit, whose Python knows nothing
    of it: the plugin is for the Companion's own."""
    python = python or (sys.executable if agent_setup.bundled() else None)
    if python is None:
        return None
    program = claude_program(environ, home) or "claude"
    begin = program if program == "claude" else f'{"& " if platform == "win32" else ""}"{program}"'
    return f'{begin} plugin install {PLUGIN} --marketplace {REPOSITORY} --config "{OPTION}={python}"'
