"""What to add to Claude Code's own settings so that agent sessions and D'thorga Companion's pages work together, with this PC's own paths in
the lines (1.376.0; phobos-companion's docs/first-run-with-agents.md). `sessions setup` prints them, with words for the person's CLAUDE.md
(1.377.0): a session takes a claim, or waits in the line, only where its instructions say so.

- **It writes nothing**: the lines are the person's to add, or to ask a session of theirs to add.
- **Of the settings file only its hooks are looked at**, and only for whether ours are among them. None of it is printed or kept.
- **The lines name this very Python**, so neither Node nor a checkout of this kit is needed.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys

from . import paths, safe_copies

AWAY, ANSWERS, NOTES, HOLDS, MESSAGES = "away", "answers", "notes", "holds", "messages"
CARDS = "AskUserQuestion|ExitPlanMode"
TIMEOUT_S = 15
START_S = 60                    # the first start of the day may be slow, and a start-up hook holds nothing up but its own session
# What each part does; the events it needs, each with the matcher our own lines give it, what a hook must take in to count, and the words of ours;
# then the words that show one of its commands: ours, or the owner's own older lines.
EVERY_TOOL = ("Bash", "Edit", "WebFetch", "mcp__server__tool")      # a hook that takes these in takes in whatever may ask for a permission
STARTS = ("startup", "resume")
PARTS = (
    (AWAY, "While you are away, a question or a plan is turned back to the Decisions page, and a permission is answered no",
     {"PreToolUse": (CARDS, tuple(CARDS.split("|")), ("away", "judge")), "PermissionRequest": (None, EVERY_TOOL, ("away", "judge"))},
     (("away", "judge"), ("while-away.js",))),
    (ANSWERS, "As it starts, a session reads your answers to the questions of its repository",
     {"SessionStart": (None, STARTS, ("decisions", "brief", "--session-start"))}, (("decisions", "brief"),)),
    (NOTES, "As it starts, a session reads the notes you left on the Companion's pages of its project",
     {"SessionStart": (None, STARTS, ("screen-notes", "brief", "--session-start"))}, (("screen-notes", "brief", "--session-start"),)),
    (HOLDS, "As it starts, a session reads what it still holds, and where its work would clash with another's",
     {"SessionStart": (None, STARTS, ("claims", "mine", "--session-start"))}, (("claims", "mine", "--session-start"),)),
    (MESSAGES, "At its next step, a session hears that you, or another session, left it a message",
     {event: (None, STARTS if event == "SessionStart" else ("",), ("messages", "at-step"))
      for event in ("PostToolBatch", "UserPromptSubmit", "Stop", "SessionStart")}, (("messages", "at-step"),)),
)
OFF = "disableAllHooks"
OFF_WORDS = f"Claude Code's settings turn every hook off ({OFF}), so nothing here works until that is taken out"
NAMES = re.compile(r"[A-Za-z0-9_\-, |]*")          # a matcher of these alone is a list of whole names; any other is a pattern (Claude Code's own rule)
FIXED = re.compile(r"--root[ =]+[\"']?(?![\"'$%.])")     # one repository by its path: no other is answered for
# What our lines start. The kit's folder is a word of its own, and the session's folder is never looked in for a module (-P). It ends with 1 for
# every fault: a hook that ends with 2, as Python itself does where a file is gone, blocks what it was asked about.
START = ("import sys; sys.path.insert(0, sys.argv.pop(1)); from phobos_modkit.__main__ import main; sys.exit(1 if main() else 0)")
# The same for a command a session types: it ends as the command does, since `claims run` passes on how its own command ended.
SERVED = "PHOBOS_MODKIT_SERVED"     # set by the reports server for its runs: it hides the home folder in all that is said, so no line may hold a path to run
HELP = "help"                       # its value where the one that asks is a page's Help (`mcp call`), which never gets a private source (1.394.0)
# Claude Code shows a session at most 10,000 characters of what a hook says, and of a longer text only its first 2,000. So what to do, and what a
# command begins with, stand first, and what is told below them is kept to this.
ROOM = 7000
TYPED = "import sys; sys.path.insert(0, sys.argv.pop(1)); from phobos_modkit.__main__ import main; sys.exit(main())"


def claude_home(environ=None):
    """Claude Code's own folder: CLAUDE_CONFIG_DIR, the setting, or .claude in the home folder."""
    environ = os.environ if environ is None else environ
    home = Path(environ.get("USERPROFILE") or environ.get("HOME") or Path.home())
    return Path(paths.resolve(*safe_copies.CLAUDE_HOME, home / ".claude", None, environ))


def _read(file):
    """({event: [(its matcher, a command with its words)]}, whether it turns every hook off or None where it does not say) of one settings file.
    ({}, None) where there is no such file, None where it cannot be read. A hook that cannot answer, or runs only now and then, is left out."""
    try:
        told = json.loads(Path(file).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError):
        return None
    told = told if isinstance(told, dict) else {}
    hooks, found = told.get("hooks"), {}
    for event, groups in (hooks.items() if isinstance(hooks, dict) else ()):
        for group in groups if isinstance(groups, list) else ():
            for hook in group.get("hooks") or () if isinstance(group, dict) and isinstance(group.get("hooks"), list) else ():
                if isinstance(hook, dict) and hook.get("type") == "command" and not any(hook.get(k) for k in ("async", "asyncRewake", "if")):
                    words = hook.get("args") if isinstance(hook.get("args"), list) else []
                    found.setdefault(event, []).append((group.get("matcher"), " ".join(map(str, [hook.get("command") or "", *words]))))
    return found, told[OFF] if isinstance(told.get(OFF), bool) else None


def _names(command, marks):
    """Whether a command holds every word of one of these marks, in their order."""
    for mark in marks:
        at = 0
        for word in mark:
            at = command.find(word, at) + 1
            if not at:
                break
        else:
            return True
    return False


def _takes(matcher, word):
    """Whether a hook's matcher takes in a tool, or a way to start, by Claude Code's own rule. One that does not read takes in nothing."""
    if matcher in (None, "", "*"):
        return True
    if not isinstance(matcher, str):
        return False
    if NAMES.fullmatch(matcher):
        return word in (name.strip() for name in re.split(r"[|,]", matcher))
    try:
        return re.search(matcher, word) is not None
    except re.error:
        return False


def _has(hooks, part, own):
    """Whether these hooks do a part, each thing it is for taken in by one of them. `own`: they are a repository's own, so its name in them is right."""
    _, _, events, marks = part
    return all(any(_takes(matcher, word) and _names(command, marks) and (own or not FIXED.search(command)) for matcher, command in hooks.get(event, ()))
               for event, (_, wanted, _) in events.items() for word in wanted)


def _files(environ, root):
    """The person's settings, then a repository's own, the nearest last."""
    return [claude_home(environ) / "settings.json", *(Path(root) / ".claude" / name for name in ("settings.json", "settings.local.json") if root)]


def turned_off(environ=None, root=None):
    """Whether every hook is turned off, as the nearest file that says so has it."""
    said = [read[1] for file in _files(environ, root) if (read := _read(file)) and read[1] is not None]
    return bool(said and said[-1])


def _plugin(file):
    """What one settings file says of our plugin (agent_plugin.py): (on, off or None where it says nothing, the Python it was told or None)."""
    from . import agent_plugin
    try:
        told = json.loads(Path(file).read_text(encoding="utf-8-sig"))
        on = (told.get("enabledPlugins") or {}).get(agent_plugin.FULL)
        python = (((told.get("pluginConfigs") or {}).get(agent_plugin.FULL) or {}).get("options") or {}).get(agent_plugin.OPTION)
    except (OSError, ValueError, AttributeError):
        return None, None
    return on if isinstance(on, bool) else None, python if isinstance(python, str) and python else None


def plugin(environ=None, root=None):
    """Our plugin as the settings have it: {"on", "python" (what it was told), "works" (that file is there)}. The nearest file that speaks of it stands."""
    said = [_plugin(file) for file in _files(environ, root)]
    on = next((one for one, _ in reversed(said) if one is not None), False)
    python = next((path for _, path in reversed(said) if path), None)
    return {"on": on, "python": python, "works": on and bool(python) and Path(python).is_file()}


def by_lines(part, environ=None, root=None):
    """Whether the lines of a part stand in the settings themselves, whatever a plugin does."""
    return _set_up(part, environ, root, plugins=False)


def set_up(part, environ=None, root=None):
    """Whether a part is in the person's settings, or in a repository's own, or comes with our plugin: True, False, or None where a file that is
    there cannot be read."""
    return _set_up(part, environ, root)


def _set_up(part, environ, root, plugins=True):
    part = next(p for p in PARTS if p[0] == part)
    read = [_read(file) for file in _files(environ, root)]
    if turned_off(environ, root):
        return False
    if any(one and _has(one[0], part, own=at > 0) for at, one in enumerate(read)) or (plugins and plugin(environ, root)["works"]):
        return True
    return None if None in read else False


def bundled():
    """Whether this Python is the one D'thorga Companion brings, which knows where the kit lies."""
    return any(Path(sys.executable).parent.glob("python*._pth"))


def _started(start):
    """The words after this Python that run this kit. A bundled Python knows where the kit lies; any other is given its folder."""
    return ["-m", "phobos_modkit"] if bundled() else ["-P", "-c", start, str(Path(__file__).resolve().parents[1])]


def _command(words, timeout):
    """A hook that runs this kit by this Python."""
    return {"type": "command", "command": sys.executable, "args": [*_started(START), *words], "timeout": timeout}


def typed():
    """What every command of this kit begins with when a session types it, from any folder and in any shell: a session of someone who has only
    D'thorga Companion knows no `python -m phobos_modkit`."""
    if os.environ.get(SERVED):
        return "python -m phobos_modkit"
    words = [w.replace("\\", "/") if at != 3 else w for at, w in enumerate([sys.executable, *_started(TYPED)])]
    return " ".join(w if re.fullmatch(r"[\w-]+", w) else f'"{w}"' for w in words)


def begins():
    """What a session is told of the commands that a hook's text, or a note handed to it, names. It holds whole paths, so it is never put through a
    redactor; what asks through the reports server types no command, and is told nothing."""
    return "" if os.environ.get(SERVED) else (
        f"Every command named here begins with this, before its first word (in PowerShell, with & in front): {typed()}\n")


def with_begins(text):
    """A report as a hook says it, with that line under its title: where a long text is cut, its end is what goes."""
    title, _, rest = text.partition("\n")
    return f"{title}\n\n{begins()}{rest}" if begins() else text


def fitting(found, size, room=ROOM):
    """The first of these that a session's start has room for."""
    told, used = [], 0
    for one in found:
        used += size(one)
        if used > room:
            break
        told.append(one)
    return told


def told(person="me"):
    """Words for the person's own CLAUDE.md: what no hook can do for a session, each with its whole command. The plugin has them said as a session
    starts, and then `person` is not "me"."""
    begin, by = typed(), '--by "YOUR SESSION\'S NAME"'
    return f"""## Several agent sessions may work on this computer at once

- Before you rework a file, or take a number that another session could take too, such as a version, claim it. Let it go once your work is committed:
  - `{begin} claims take "REPOSITORY FILE" {by}`
  - `{begin} claims release "REPOSITORY FILE" {by}`
- Where a claim is refused, another session holds it. Say which one, and work on something else, or ask {person}.
- Run a check or a build that keeps the whole computer busy in its turn:
  - `{begin} claims run "PC heavy run" {by} -- COMMAND`
- To tell another session something it should know, leave it a message. It hears of it at its next step:
  - `{begin} messages send --to "ITS NAME" {by} "WHAT IT SHOULD KNOW"`
- In PowerShell, put & before each of these.
"""


def lines(parts):
    """The settings that hold these parts, whole: {"hooks": {...}}."""
    hooks = {}
    for one in PARTS:
        if one[0] in parts:
            for event, (matcher, _, words) in one[2].items():
                group = {"hooks": [_command(words, START_S if event == "SessionStart" else TIMEOUT_S)]}
                hooks.setdefault(event, []).append({"matcher": matcher, **group} if matcher else group)
    return {"hooks": hooks}


def look(environ=None, asking=()):
    """What is set up and what is not, with the lines for what is not. `asking` are the repositories that hold questions: where each of them has
    its own start-up hook for the answers, the person's settings need none."""
    found = [{"id": one[0], "words": one[1], "set": set_up(one[0], environ)} for one in PARTS]
    for part in found:
        if part["id"] == ANSWERS and not part["set"] and asking and all(set_up(ANSWERS, environ, root) for root in asking):
            part["set"] = True
    from . import agent_plugin
    ours = plugin(environ)
    # The lines a person has beside the plugin: each of those parts runs twice at every step.
    twice = [p["id"] for p in found if ours["on"] and by_lines(p["id"], environ)]
    missing = [p["id"] for p in found if not p["set"]]
    return {"plugin": {**ours, "name": agent_plugin.SHOWN, "command": agent_plugin.command(environ), "twice": twice,
                       "remove": f"claude plugin uninstall {agent_plugin.FULL}", "page": agent_plugin.HOME},
            "file": str(claude_home(environ) / "settings.json"), "off": turned_off(environ), "parts": found, "begins": typed(), "told": told(),
            "toldFile": str(claude_home(environ) / "CLAUDE.md"), "lines": json.dumps(lines(missing), indent=2, ensure_ascii=False) if missing else None}
