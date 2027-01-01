"""ideas: unlisted ideas, which no design list holds (1.393.0; phobos-companion's docs/what-next.md, CC77 to CC80, slice cc-s29).

    ideas list                     those that stand: the newest five, and those the person keeps
    ideas leave [--by NAME]        a session leaves one as it ends: its first line on standard input is the idea, the rest says why
    ideas ask                      what an AI is given to think of one: what is planned, and the ideas there were; nothing is sent
    ideas answered --by NAME       takes the idea an AI's answer on standard input holds
    ideas keep ID | wave ID        the person keeps one past the newest five, or waves it away

**An idea has no go, and nothing starts it.** The person makes a handoff of it in their own words, keeps it, or waves it away. One waved away is
remembered by its words: the same again, or nearly, is refused. Kept in D'thorga Companion's own folder (`ideas.json`; PHOBOS_IDEAS names another
file, for tests).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

from . import agent_programs, claims, design_progress as dp, file_lock, next_work
from .files import atomic_write
from .manifest import OWNER_PRESS, READS, WRITES
from .paths import companion_data, repository_name
from .report import Bullets, Report, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
VARIABLE, FILE_NAME, FORMAT = "PHOBOS_IDEAS", "ideas.json", 1
STAND, WAVED = 5, 200               # how many stand unless kept, and how many waved away are remembered
MAX_IDEA, MAX_WHY, MAX_BY = 240, 600, 200
NEARLY = 0.8                        # of the shorter one's words: an agent's choice
MAX_NAME, MAX_GIVEN = 80, 18_000    # of each planned slice's name, and of all those names together
BEFORE, MAX_BEFORE = 40, 160        # how many ideas there were it is told of, and how much of each
LEFT, ASKED = "left", "asked"
WORD = re.compile(r"[^\W_]{4,}")


class IdeaError(ValueError):
    """An idea that is not taken, in words."""


def file_of(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ[VARIABLE]) if environ.get(VARIABLE) else companion_data(environ) / FILE_NAME


def _read(path):
    try:
        told = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"ideas": [], "waved": []}
    except (OSError, ValueError) as broken:
        raise IdeaError(f"{path} does not read ({broken.__class__.__name__}), so nothing is written over it") from None
    if not isinstance(told, dict) or told.get("format") != FORMAT or not isinstance(told.get("ideas"), list) or not isinstance(told.get("waved"), list):
        raise IdeaError(f"{path} is not in a form this kit reads")
    return told


def _change(environ, change):
    path = file_of(environ)
    try:
        with file_lock.held(Path(f"{path}.lock"), next_work.LOCK_WAIT_S, next_work.LOCK_STALE_S):
            told = _read(path)
            answer = change(told)
            atomic_write(path, (json.dumps({"format": FORMAT, "ideas": told["ideas"], "waved": told["waved"][-WAVED:]}, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            return answer
    except file_lock.LockBusy:
        raise IdeaError("another window is writing these at this moment: try again") from None


def alike(one, other):
    """Whether two ideas are the same in other words: most of the shorter one's longer words are in the other."""
    a, b = (set(WORD.findall(words.casefold())) for words in (one, other))
    return " ".join(one.casefold().split()) == " ".join(other.casefold().split()) or bool(a and b) and len(a & b) >= NEARLY * min(len(a), len(b))


def listed(environ=None):
    """The ideas that stand, the newest first."""
    return sorted(_read(file_of(environ))["ideas"], key=lambda i: i["at"], reverse=True)


def leave(idea, why="", by="", how=LEFT, repository="", environ=None, now=None, session=None):
    """Keeps one. The newest five stand, and those the person keeps; one that was waved away, or stands, is refused."""
    line, why = next_work.one_line, str(why or "")
    idea, why, by = line(idea, MAX_IDEA + 1), line(why, MAX_WHY), line(by, MAX_BY)
    if not idea or len(idea) > MAX_IDEA:
        raise IdeaError("say the idea in a sentence, on the first line" if not idea else f"the idea's own line has room for {MAX_IDEA} letters: put the rest under it")
    at = claims._now(now).isoformat(timespec="microseconds")

    def change(told):
        if any(alike(idea, w["idea"]) for w in told["waved"]):
            raise IdeaError("one much like it was waved away, so it is not offered again")
        if any(alike(idea, i["idea"]) for i in told["ideas"]):
            raise IdeaError("one much like it stands already")
        one = {"id": re.sub(r"[^0-9]", "", at)[:20], "idea": idea, "why": why, "by": by or "a session with no name", "how": how, "repository": line(repository, MAX_BY),
               "at": at, "kept": False, **({"session": session} if session else {})}
        ideas = [one, *sorted(told["ideas"], key=lambda i: i["at"], reverse=True)]
        loose = [i["id"] for i in ideas if not i["kept"]][STAND:]
        told["ideas"] = [i for i in ideas if i["id"] not in loose]
        return one

    return _change(environ, change)


def settle(wanted, keep_it, environ=None, now=None):
    """The person keeps one, or waves it away."""
    def change(told):
        one = next((i for i in told["ideas"] if i["id"] == wanted), None)
        if one is None:
            raise IdeaError("that idea does not stand any more")
        if keep_it:
            one["kept"] = True
        else:
            told["ideas"].remove(one)
            told["waved"].append({"idea": one["idea"], "at": claims._now(now).isoformat(timespec="seconds")})
        return one

    return _change(environ, change)


def ask(environ=None):
    """{"text"}: what an AI is given, whole. The names of planned work that is not built, project by project, and the ideas there were. No code and no
    conversation."""
    told, lines, room = _read(file_of(environ)), [], MAX_GIVEN
    before = [f"- {next_work.one_line(i['idea'], MAX_BEFORE)}" for i in [*told["ideas"], *told["waved"][::-1]][:BEFORE]]
    roots = dp.plan_roots(environ)[0]
    for root in roots:
        try:
            projects = dp.load(root, environ)
        except (ValueError, OSError):
            continue
        for p in projects:
            names = [next_work.one_line(s["name"], MAX_NAME) for s in p["slices"] if s["state"] not in (dp.DROPPED, dp.MERGED) and not dp.built_step(s)]
            if not names:
                continue
            told_of = f"{Path(root).name}, {p['title']}: {'; '.join(names)}"
            if room < len(told_of):
                lines.append("[The rest is left out: there is room for no more.]")
                room = 0
                break
            lines.append(told_of)
            room -= len(told_of)
        if not room:
            break
    if not lines:
        raise IdeaError("no design list here holds work that is not built yet, so there is nothing to think from")
    return {"text": "\n".join(["Planned work that is not built yet, by repository and project:", "", *lines,
                               *(["", "Ideas there were already, which are not to be offered again:", *before] if before else [])])}


def answered(text, by, environ=None, now=None):
    """Keeps the idea that an AI's answer holds."""
    told = next_work.last_object(text)
    if told is None or not next_work.one_line(told.get("idea"), 1):
        raise IdeaError("the answer holds no idea in the form that was asked for")
    idea = next_work.one_line(told["idea"], MAX_IDEA)
    return leave(idea, next_work.one_line(told.get("why"), MAX_WHY), by, ASKED, next_work.one_line(told.get("repository"), MAX_BY), environ, now)


def _words(idea):
    return f"{idea['idea']} ({idea['id']}, {'from' if idea['how'] == LEFT else 'asked of'} {idea['by']}{', kept' if idea['kept'] else ''})" + (
        f" Why: {idea['why']}" if idea["why"] else "")


def _parser():
    p = argparse.ArgumentParser(prog="ideas", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    told = {"list": f"the unlisted ideas that stand: the newest {STAND}, and those the person keeps",
            "leave": "leaves one for the person: on standard input, the idea in a sentence on the first line, then why. Nothing starts it",
            "ask": "what an AI is given to think of one: the names of planned work, and the ideas there were; nothing is sent",
            "answered": "keeps the idea that an AI's answer on standard input holds",
            "keep": f"keeps one past the newest {STAND}", "wave": "waves one away: it is not offered again"}
    for name, words in told.items():
        s = sub.add_parser(name, help=words)
        if name in ("leave", "answered"):
            s.add_argument("--by", default="", help="the session's name" if name == "leave" else "which AI thought of it")
        if name in ("keep", "wave"):
            s.add_argument("id", help="the idea's ID, from `list`")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None, stdin=None):
    out, environ = out or sys.stdout, os.environ if environ is None else environ
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact, code = keep if args.no_redact else home_redactor(), EXIT_OK
    given = lambda: (stdin or sys.stdin.buffer).read().decode("utf-8-sig")
    try:
        if args.report == "list":
            found = listed(environ)
            data, report = {"ideas": found, "stand": STAND}, Report(f"{len(found)} unlisted idea{'' if len(found) == 1 else 's'}")
            report.section("Ideas", Bullets([_words(i) for i in found] or ["None. A session may leave one as it ends: ideas leave"]))
        elif args.report == "ask":
            data = {"ok": True, **ask(environ)}
            report = Report("What an AI is given", data["text"].splitlines())
        else:
            if args.report == "leave":
                first, _, rest = given().strip().partition("\n")
                one = leave(first, rest, args.by, environ=environ, repository=repository_name(Path.cwd()), session=agent_programs.current(environ))
            elif args.report == "answered":
                one = answered(given(), args.by, environ)
            else:
                one = settle(args.id, args.report == "keep", environ)
            data = {"ok": True, "idea": one}
            report = Report({"leave": "Left for the person", "answered": "Kept", "keep": "Kept", "wave": "Waved away"}[args.report], [_words(one)])
    except (IdeaError, next_work.NextWorkError, UnicodeDecodeError) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("ideas", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


NOTE = "in D'thorga Companion's folder (ideas.json)"
MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Which ideas does no design list hold?"}, "ask": {"question": "What would an AI be given to think of an idea?"},
                        "leave": {"effect": WRITES, "note": f"writes one idea {NOTE}"}, "answered": {"effect": OWNER_PRESS, "note": f"writes one idea {NOTE}"},
                        "keep": {"effect": OWNER_PRESS, "note": f"marks one {NOTE}"}, "wave": {"effect": OWNER_PRESS, "note": f"takes one out {NOTE}"}}}


if __name__ == "__main__":
    sys.exit(main())
