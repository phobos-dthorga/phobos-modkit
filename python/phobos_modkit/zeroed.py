"""zeroed: files a crash or power cut damaged, and putting back the ones git keeps (1.81.0). Game-free. Since 1.193.0 its check is
power-cut's look, so D'thorga Companion's look after a cut finds all that power-cut finds. Since 1.268.0 it notices a game's Workshop folder that has gone, as power-cut does.

    zeroed check [--days N | --all] [--root PATH ...] [--games FILE]   every damaged file, what it is and what puts it right
    zeroed restore [--days N | --all] [--root PATH ...] [--apply]      put each damaged file git keeps back from the last commit
    zeroed status                                                      when Windows last shut down unexpectedly, and whether a check
                                                                       has looked since (quick: no file is opened)

A file written at the moment a PC crashes or loses power can come back empty, or at its full size but filled with zero bytes (seen
23 Nov 2026: two of the kit's version files and a test assembly; 6 Dec 2026: a mod's DLL and the Companion's own page). Nothing
says so until a program trips over one. The owner's choice (23 Nov 2026): a check to run after a crash, by hand or from D'thorga
Companion.

**What is damage, and where it looks, are power-cut's** (1.193.0; the owner, 6 Dec 2026: "Yes, have Companion auto-run it after a
cut"): empty files of kinds that hold something, files wholly or partly of zero bytes, PNGs cut short; in every repository on the
games list with its worktrees and submodules, the games' own places (installed mods, saves, settings), the Companion's data, the
kit's cache and build folder, and agents' notes. Files sessions claimed on the claims board name who was writing them. See
docs/power-cut.md. **Only files written near a power cut Windows recorded in the last three days are opened** (1.212.0, the
owner's choice by card of 7 Dec 2026): from 30 minutes before Windows last noted it was running to when it came back, for each
cut. `--days N` reaches further back, `--whole-days` opens every file written in those days, `--all` every file; with no cut
recorded in those days, every file written in them is opened. Every file git sees as changed is opened too, whatever its time;
most are judged by their first bytes. Each file found is one of these kinds, each with what to do:

- **tracked**: git has it, and the last commit holds a whole copy: `restore --apply` writes that copy back (any change made since
  the last commit was lost to the crash already);
- **committed**: git's last commit holds the damage too: an older commit or a safe copy is needed;
- **untracked**: in a repository but not in git, or ignored by it: a safe copy, or making it again;
- **git's own store**: inside a `.git` folder: `git fsck` in that repository says what is damaged; the check changes nothing there;
- **built**: made by a build: delete it and build again, never restore it;
- **Companion data**, **the game's own**, **the kit's cache**, **agents' notes**: each says where its copy is.

**When to look** (1.138.0; the owner's choice of 27 Nov 2026, "Home notices by itself"): `status` asks Windows' System log for the
last unexpected shutdown (Kernel-Power 41, EventLog 6008) and reads when a check of the usual folders last ran (power-cut's whole
look counts too), so D'thorga Companion runs the slow check by itself once after each crash or power cut, reaching back to it
(`days`), and never otherwise.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import os
import re
import time
from pathlib import Path
import subprocess
import sys

from . import cache as derived, claims, power_cut
from .manifest import READS, WRITES
from .paths import companion_data  # noqa: F401  (tests reach the Companion's folder through here)
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FOUND, EXIT_USAGE = 0, 1, 2
DAYS = 3                        # files written this recently are opened (agent default): a crash damages what it interrupts
MAX_DAYS = 30                   # the furthest a check after a crash reaches back (agent default)
SHUTDOWNS = "*[System[(EventID=41 or EventID=6008)]]"
EVENT = re.compile(r"<EventID[^>]*>(\d+)</EventID>.*?SystemTime=['\"]([^'\"]+)['\"]", re.S)
TRACKED, COMMITTED, UNTRACKED, GIT_STORE, BUILT, COMPANION = (
    power_cut.TRACKED, power_cut.COMMITTED, power_cut.UNTRACKED, power_cut.GIT_STORE, power_cut.BUILT, power_cut.COMPANION)


def survey(places, environ=None, progress=None, since=0, windows=None):
    """Every damaged file in the places (power-cut's Places, or folders) written at or after `since` (and within `windows`, when
    given: power_cut.cut_windows), or that git sees as changed, newest first: power-cut's look without git fsck. Each row is
    power-cut's, with `advice` (how it comes back) as zeroed named it."""
    places = [q for p in places or [] for q in ([p] if isinstance(p, power_cut.Place) else power_cut.root_places([p]))]
    power_cut.scan(places, since, fsck=False, claims=power_cut.board_claims(environ), progress=progress, looks=False,
                   windows=windows, board=claims.board_file(environ))
    rows = [dict(d, advice=d["comesBack"], place=p.label) for p in places for d in p.damaged]
    rows.sort(key=lambda r: -r["changed"])
    return rows


def places_for(roots=None, environ=None, games=None, home=None):
    """The places a check reads: the folders named, else power-cut's usual places."""
    return power_cut.root_places(roots) if roots else power_cut.default_places(environ, games, home)


def restore(rows):
    """Writes the last commit's copy over each damaged file git keeps a whole copy of, while it is still damaged. Returns the
    paths put back."""
    done = []
    for row in rows:
        if not row.get("restorable"):
            continue
        path, repository = Path(row["path"]), Path(row["repository"])
        copy = power_cut.committed_copy(repository, path.relative_to(repository).as_posix())
        try:
            still = power_cut.judge(path)[0]
        except OSError:
            continue
        if copy is None or not still:
            continue
        partial = path.with_name(path.name + ".zeroed-partial")
        partial.write_bytes(copy)
        os.replace(partial, path)
        done.append(str(path))
    return done


def last_unexpected_shutdown(run=subprocess.run):
    """When Windows last shut down without a clean shutdown (an ISO time in UTC), or None: none recorded, or not Windows."""
    if sys.platform != "win32":
        return None
    try:
        result = run(["wevtutil", "qe", "System", f"/q:{SHUTDOWNS}", "/c:1", "/rd:true", "/f:xml"], capture_output=True,
                     check=False, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = result.stdout.decode("utf-8", "replace") if isinstance(result.stdout, bytes) else (result.stdout or "")
    found = EVENT.search(text)
    return _iso(found.group(2)) if found else None


def _iso(text):
    """Windows' event time (seven decimal places) as an ISO time in UTC to the second, or None."""
    try:
        return datetime.fromisoformat(text.replace("Z", "")[:19] + "+00:00").isoformat(timespec="seconds")
    except ValueError:
        return None


def _utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def _when(days, windows):
    """Which files were opened, in words."""
    if not windows:
        return f"in the last {days:g} days"
    spans = ", ".join(f"{datetime.fromtimestamp(a).strftime('%d %b %H:%M')} to {datetime.fromtimestamp(b).strftime('%H:%M')}"
                      for a, b in windows)
    return f"near the power cut{'' if len(windows) == 1 else 's'} of the last {days:g} days ({spans}, local time)"


def _last_check_file(environ=None):
    return derived.folder("zeroed", None, environ) / "last-check.json"


def remember_check(environ=None, now=None):
    """Keeps when a check of the usual folders ran (this one's, or power-cut's whole look), so `status` can say whether one has
    looked since the last crash."""
    path = _last_check_file(environ)
    path.parent.mkdir(parents=True, exist_ok=True)
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")
    path.write_text(json.dumps({"time": moment}) + "\n", encoding="utf-8")


def status(environ=None, now=None, shutdown=None):
    """{lastShutdown, lastCheck, due, days}: a check is due when Windows recorded an unexpected shutdown no check has looked
    since; `days` reaches back to it (at least the usual three, at most MAX_DAYS)."""
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    shutdown = last_unexpected_shutdown() if shutdown is None else shutdown
    try:
        checked = json.loads(_last_check_file(environ).read_text(encoding="utf-8")).get("time")
    except (OSError, ValueError, AttributeError):
        checked = None
    due = bool(shutdown) and (checked is None or checked < shutdown)
    days = DAYS
    if shutdown:
        since = (now - datetime.fromisoformat(shutdown)).total_seconds() / 86400
        days = min(MAX_DAYS, max(DAYS, math.ceil(since + 1)))
    return {"lastShutdown": shutdown or None, "lastCheck": checked, "due": due, "days": days}


def _parser():
    p = argparse.ArgumentParser(prog="zeroed", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    for name, words in (("check", "every damaged file, what it is and what puts it right"),
                        ("restore", "put damaged files git keeps back as the last commit has them; only with --apply")):
        each = sub.add_parser(name, help=words)
        each.add_argument("--root", action="append", metavar="PATH", help="look only here (again for several)")
        when = each.add_mutually_exclusive_group()
        when.add_argument("--days", type=float, default=DAYS, metavar="N",
                          help=f"open files written in the last N days (default {DAYS})")
        when.add_argument("--all", action="store_true", help="open every file, however old (slow on large folders)")
        each.add_argument("--whole-days", action="store_true",
                          help="open every file written in those days, not only those written near a power cut")
        each.add_argument("--games", metavar="FILE", help="the games list naming the repositories (else the Companion's)")
        each.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        each.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
        if name == "restore":
            each.add_argument("--apply", action="store_true", help="write them back; without it, only say which")
    s = sub.add_parser("status", help="when Windows last shut down unexpectedly, and whether a check has looked since")
    s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, environ=None, out=None, home=None, recorded=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    if args.report == "status":
        found = status(environ)
        report = Report("A check is due: the PC shut down unexpectedly since the last" if found["due"] else
                        "No check is due")
        report.lines.append(f"Last unexpected shutdown: {found['lastShutdown'] or 'none recorded'}; last check of the usual "
                            f"folders: {found['lastCheck'] or 'never'}.")
        if found["due"]:
            report.lines.append(f"Run `zeroed check --days {found['days']}`: it reaches back to the shutdown.")
        out.write((envelope_text("zeroed", report, redact, found) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_OK
    places = places_for(args.root, environ, args.games, home)
    since = 0 if args.all else time.time() - max(args.days, 0) * 86400
    windows = None
    if not args.all and not args.whole_days:
        windows = power_cut.cut_windows(power_cut.cuts() if recorded is None else recorded, since) or None
    rows = survey(places, environ, Progress(environ), since, windows)
    if not args.root:
        remember_check(environ)
    data = {"roots": [str(p.folder) for p in places], "files": rows, "restored": [], "applied": False,
            "days": None if args.all else args.days,
            "windows": [{"from": _utc(a), "to": _utc(b)} for a, b in windows] if windows else None}
    if args.report == "restore" and args.apply:
        data.update(restored=restore(rows), applied=True)
    from . import workshop_look
    data["workshop"] = workshop = [] if args.root or args.report != "check" else workshop_look.look(environ, args.games, since)
    if not rows:
        report = Report(f"Damaged files: none in {len(places)} places"
                        + (f"; {workshop_look.title(workshop)}" if workshop else ""))
        report.lines.append("Nothing a crash left empty or filled with zeros was found"
                            + ("." if args.all else f" among files written {_when(args.days, windows)}."))
    else:
        report = Report(f"Damaged files: {len(rows)} found" + (f"; {workshop_look.title(workshop)}" if workshop else ""))
        report.section("Found, newest first", Table(["File", "What is wrong", "Kind", "What puts it right"],
                                                    [[r["path"], r["what"], r["kind"], r["advice"]] for r in rows]))
        if args.report == "restore":
            if args.apply:
                report.section("Put back from the last commit", Bullets(data["restored"] or ["None could be."]))
            else:
                report.lines.append("**Preview only. Add --apply to write the tracked ones back.**")
    if rows and not args.all:
        report.lines.append(f"Opened: files written {_when(args.days, windows)}, and every file git sees as changed.")
    workshop_look.add_to(report, workshop)
    report.section("Looked through", Bullets([p.label for p in places] or ["No folder: name one with --root."]))
    out.write((envelope_text("zeroed", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "question": "Did a crash leave any files empty or filled with zeros?", "scope": "machine",
            "reports": {"check": {"question": "Did a crash leave any files empty or filled with zeros?"},
                        "restore": {"effect": WRITES, "when": "--apply", "question": None},
                        "status": {"question": "Did my PC shut down unexpectedly since the last look for zero-filled files?"}}}


if __name__ == "__main__":
    sys.exit(main())
