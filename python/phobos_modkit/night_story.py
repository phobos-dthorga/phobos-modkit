"""story: what every agent session did, landed, failed at and had turned back while the person was away, in order (1.373.0;
phobos-companion's docs/night-story.md). D'thorga Companion's page The night's story is drawn from it.

    story show                 the last time they were away, or the last 12 hours where nobody noted that
    story show --hours 24      the last so many hours
    story show --night FROM    one of the last week's times away, by its beginning, as `story nights` lists them
    story nights               the times away that are kept
    story last-words --session ID    what one session said last, only when the person presses for it: read then, kept nowhere

It gathers what others keep, and changes nothing. Each source may be missing, and the story is told from the rest:

- **git**, in every repository on the games list and every one a session worked in: the commits, and whether they reached main.
- **The runs of the line** (`claims run`): what was checked, and whether it passed. **The landings** (`land`), and what stopped them.
- **What was turned back** (`away`), and when the person was away.
- **The messages left for sessions** (`messages`, 1.382.0): who left whom one, and whether it was read; never a word of them.
- **Each agent program's own records** (session_records.py): which sessions worked and when, and what stopped an answer.

Rules, fixed and the same each time: no AI writes this story.

- **A commit is a session's** when its landing says so, else when that session's own record shows it, else when it alone wrote the commit's
  subject beforehand, else when it was made as that session's run in the same repository ended and passed. Otherwise nobody is named.
- **A failed check was put right** when the same session's later check in the same repository passed.
- **Nothing is called finished** but what reached main. A commit elsewhere says where it is.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from . import agent_programs, away, checkout_state, claims, claims_run, games_list, messages, paths, session_records, this_pc, work_folders
from .manifest import READS
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
HOURS, MAX_HOURS = 12, 7 * 24
NIGHT = timedelta(hours=2)                      # a shorter time away is no night, unless it began by a press
BRIEFLY = timedelta(minutes=30)                 # back for no longer than this: one night, not two
UNSURE = timedelta(minutes=15)                  # nobody looked for so long before the first key: the end is said as "some time after"
RECENT = timedelta(hours=24)
AT_ONCE, SHOWN = 6, 60
WROTE_S = 24 * 3600                             # a subject written longer before its commit was written for something else
BEFORE_S, SLACK_S = 120, 30                     # a commit chained on a check is made as its run ends: so long before, or after, at most
LANDED, BRANCH, HERE = "main", "branch", "here"
WHERE = {LANDED: "on main", BRANCH: "pushed, not on main", HERE: "on this PC only"}
MARK, FIELD = "\x1e", "\x1f"
GITHUB = "noreply@github.com"                   # who commits what is merged with a press on GitHub
PULL = re.compile(r" \(#\d+\)$")               # what it adds to the subject of a pull request it makes one commit of


def _utc(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def _at(when):
    return agent_programs.seconds(when)


# ---------------------------------------------------------------- the times away

def nights(environ=None, now=None):
    """The kept times away long enough to have a story, newest first. One they came back from only briefly is one."""
    now, joined = claims._now(now), []
    for spell in away.spells(environ):
        began, seen = _at(spell["from"]), _at(spell.get("until") or spell.get("seen"))
        if began is None or seen is None:
            continue
        going = not spell.get("until")
        one = {"from": began, "to": now.timestamp() if going else seen, "seen": _at(spell.get("seen")) or began, "going": going, "by": spell.get("by")}
        last = joined[-1] if joined else None
        if last and one["from"] - last["to"] <= BRIEFLY.total_seconds():
            last.update({"to": max(last["to"], one["to"]), "seen": one["seen"], "going": going, "by": away.PRESS if away.PRESS in (last["by"], one["by"]) else one["by"]})
        else:
            joined.append(one)
    return [{"from": _utc(n["from"]), "to": _utc(n["to"]), "going": n["going"], "by": n["by"],
             "after": None if n["going"] or n["to"] - n["seen"] <= UNSURE.total_seconds() else _utc(n["seen"])}
            for n in reversed(joined) if n["to"] - n["from"] >= NIGHT.total_seconds() or (n["by"] == away.PRESS and n["to"] - n["from"] >= 600)]


class NoSuchNight(ValueError):
    """The night asked for is not kept."""


def window(environ=None, now=None, hours=None, night=None):
    """Which stretch of time is told: {"from", "to", "why": "away" or "hours", "going", "after", "by"}."""
    now, kept = claims._now(now), nights(environ, now)
    if night:
        found = next((n for n in kept if n["from"] == night), None)
        if not found:
            raise NoSuchNight("that time away is not kept any more; story nights lists those that are")
        return {**found, "why": "away"}
    if hours is None and kept and (kept[0]["going"] or now.timestamp() - _at(kept[0]["to"]) <= RECENT.total_seconds()):
        return {**kept[0], "why": "away"}
    return {"from": _utc((now - timedelta(hours=hours or HOURS)).timestamp()), "to": _utc(now.timestamp()), "why": "hours", "going": True, "after": None,
            "by": None, "hours": hours or HOURS}


# ---------------------------------------------------------------- git

def _repository(folder):
    """(what makes it one repository, its first checkout) for any folder inside a checkout, or None. A submodule belongs to what holds it."""
    outer = (checkout_state._git(folder, "rev-parse", "--show-superproject-working-tree", timeout=20) or "").strip()
    if outer:
        return _repository(outer)
    common = (checkout_state._git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir", timeout=20) or "").strip()
    parts = [p.casefold() for p in Path(common).parts]
    known = None if not common or ("modules" in parts and ".git" in parts) else work_folders.first_checkout(folder)
    return known and (checkout_state._key(common), known[1])


def _reached(top, since, *refs):
    """Every commit since then that these can reach."""
    return set((checkout_state._git(top, "log", f"--since=@{since}", "--format=%H", *refs) or "").split()) if refs else set()


def _same_change(top, one, other):
    """Whether two commits make the same change, whatever they stand on: git's own number for a change (patch-id) says so."""
    def number(commit):
        try:
            change = subprocess.run(["git", "--no-optional-locks", "-C", str(top), "diff-tree", "-p", "--root", commit], capture_output=True,
                                    timeout=60, stdin=subprocess.DEVNULL)
            told = subprocess.run(["git", "-C", str(top), "patch-id", "--stable"], input=change.stdout, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        return told.stdout.split(b" ")[0] or None
    mine = number(one)
    return mine is not None and mine == number(other)


def _commits(top, since, until):
    """(its commits, how many another person made, each folder it is checked out in) of one repository, by the time each was committed."""
    trees = (checkout_state._git(top, "worktree", "list", "--porcelain") or "").splitlines()
    folders = [top, *(line.removeprefix("worktree ") for line in trees if line.startswith("worktree "))]
    heads = [line[5:] for line in trees if line.startswith("HEAD ") and line[5:].strip("0")]
    told = checkout_state._git(top, "log", "--branches", "--remotes", *heads, f"--since=@{int(since)}", f"--until=@{int(until)}", "--no-merges",
                               "--shortstat", f"--format={MARK}%H{FIELD}%h{FIELD}%ct{FIELD}%ce{FIELD}%ae{FIELD}%an{FIELD}%D{FIELD}%s{FIELD}")
    if not told:
        return [], 0, folders
    mine, called = ((checkout_state._git(top, "config", key) or "").strip().casefold() for key in ("user.email", "user.name"))
    mains = checkout_state.mains(top)                           # arrived on any remote's is arrived; one of this PC alone counts where no remote has one
    mains = [m for m in mains if m.startswith("refs/remotes/")] or mains or ["HEAD"]    # none at all: what is on the checkout's own branch
    on_main, pushed, found, others = _reached(top, int(since), *mains), _reached(top, int(since), "--remotes"), [], 0
    for block in told.split(MARK)[1:]:
        full, short, at, email, wrote, writer, names, subject, rest = block.split(FIELD, 8)
        merged = email.casefold() == GITHUB and mine != GITHUB  # theirs, where they wrote it: GitHub may give its own address for them there too
        if mine and email.casefold() != mine and not (merged and (wrote.casefold() == mine or (called and writer.casefold() == called))):
            others += 1
            continue
        numbers = [int((re.search(rf"(\d+) {word}", rest) or [0, 0])[1]) for word in ("file", "insertion", "deletion")]
        found.append({"hash": full, "short": short, "at": _utc(int(at)), "subject": subject[:400],
                      "line": session_records.written(PULL.sub("", subject) if merged else subject), "merged": merged, "files": numbers[0], "added": numbers[1],
                      "removed": numbers[2], "tags": [n.strip()[5:] for n in names.split(",") if n.strip().startswith("tag: ")],
                      "where": LANDED if full in on_main else BRANCH if full in pushed else HERE})
    there = {}                                                  # what was merged on GitHub, by the subject it had on its branch
    for commit in found:
        if commit["merged"] and commit["where"] == LANDED:
            there.setdefault(commit["line"], []).append(commit)
            commit["was"] = []
    told_once = []                                              # one piece of work is told once; another one that only has its words is told too
    for commit in found:
        arrived = next((m for m in there.get(commit["line"], ()) if commit["at"] <= m["at"] and _same_change(top, commit["hash"], m["hash"])),
                       None) if commit["where"] != LANDED else None
        if arrived:
            arrived["was"].append(commit["hash"])
        else:
            told_once.append(commit)
    return told_once, others, folders


# ---------------------------------------------------------------- the PC itself

def pc_began(platform=sys.platform, now=time.time):
    """When this PC was last started, in seconds, or None where it cannot be told."""
    try:
        if platform == "win32":
            import ctypes
            count = ctypes.windll.kernel32.GetTickCount64
            count.restype = ctypes.c_ulonglong
            return now() - count() / 1000
        if platform.startswith("linux"):
            told = re.search(r"^btime (\d+)", Path("/proc/stat").read_text(encoding="ascii"), re.M)
            return int(told[1]) if told else None
        told = re.search(r"sec = (\d+)", subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=5,
                                                        stdin=subprocess.DEVNULL).stdout)
        return int(told[1]) if told else None
    except (OSError, AttributeError, ValueError):
        return None


# ---------------------------------------------------------------- every session once

class _Cast:
    """Every session of the story once: by its ID where one is known, else by the name typed for it."""

    def __init__(self, names):
        self.all, self.names = [], names

    def of(self, session=None, by=None):
        """The key of a session, made when it is new; None where nobody is named."""
        identity = (session or {}).get("id")
        typed = by or (self.names.get(identity) if identity else None)
        if not identity and not typed:
            return None
        word = claims.same_thing(typed) if typed else None
        for one in self.all:
            if (identity and one["id"] == identity) or (word and word in one["typed"] and not (identity and one["id"])):
                break
        else:
            one = {"key": f"s{len(self.all) + 1}", "id": None, "program": None, "typed": {}, "record": None}
            self.all.append(one)
        one["id"] = one["id"] or identity
        one["program"] = one["program"] or (session or {}).get("program")
        if word:
            one["typed"][word] = typed
        return one["key"]


def _worked_in(record, folders):
    """Whether a session stood in one of a repository's checkouts, or edited a file there. A path nobody can place is passed over: it would
    be read from the folder this command runs in."""
    starts = [checkout_state._key(f) for f in folders]
    paths = [checkout_state._key(p) for p in (record["cwd"], *record["edits"]) if p and Path(p).is_absolute()]
    return any(p == start or p.startswith(start + os.sep) for p in paths for start in starts)


def _whole(records, *names):
    """Those of the kit's own records that hold what is told from them. One cut short, or of another version's shape, is passed over."""
    return [r for r in records if isinstance(r, dict) and all(isinstance(r.get(n), str) and r[n] for n in names)]


def _name(one):
    return (one["record"] or {}).get("name") or next(reversed(one["typed"].values()), None) or f"A session with no name ({str(one['id'])[:8]})"


# ---------------------------------------------------------------- the story

def tell(environ=None, now=None, hours=None, night=None, idle=away.idle_seconds, boot=pc_began, say=lambda words: None):
    """The whole story as plain data."""
    now = claims._now(now)
    away.look(environ, now, idle)                               # so a time away that has just ended is known to have
    told = window(environ, now, hours, night)
    since, until = _at(told["from"]), _at(told["to"])
    inside = lambda when: since <= (_at(when) or 0) <= until

    say("Reading what each session kept")
    everyone, programs, left_out = session_records.read(datetime.fromtimestamp(since, timezone.utc), datetime.fromtimestamp(until, timezone.utc), environ, WROTE_S)
    records = [r for r in everyone if not r["quiet"]]           # the others did nothing in this time, but one may have written a commit's message before it
    board = claims.board_file(environ)
    every_run = _whole(claims_run.kept_runs(board, datetime.fromtimestamp(since, timezone.utc)), "by", "what", "began", "ended")
    runs = [r for r in every_run if inside(r["ended"])]
    from . import landing
    landings = [x.data for x in landing.Landing.all(environ)]
    turned = [t for t in away.turned_back(environ) if inside(t["at"])]

    names = {}
    for run in [*_whole(claims_run.kept_runs(board), "by"), *landings]:
        if (run.get("session") or {}).get("id"):
            names[run["session"]["id"]] = run["by"]
    cast = _Cast(names)
    for record in records:
        key = cast.of(record)
        next(s for s in cast.all if s["key"] == key)["record"] = record

    say("Asking git in every repository")
    folders = {}
    try:
        listed = games_list.repositories(games_list.games_file(environ=environ))
    except games_list.GamesListError:
        listed = []                                             # no games list: the repositories the sessions worked in are enough
    asked = list(dict.fromkeys([*map(str, listed), *(r["cwd"] for r in records if r["cwd"])]))
    with ThreadPoolExecutor(AT_ONCE) as pool:
        for found in pool.map(_repository, asked):
            if found:
                folders.setdefault(*found)
        tops = list(folders.values())
        gits = list(pool.map(lambda top: _commits(top, since, until), tops))

    events, repositories = [], []
    by_landing = {x["commit"]: x for x in landings if x.get("commit")}
    shown = {}                                                  # a commit's short name in a session's own record
    for record in records:
        for short in record["commits"]:
            shown.setdefault(short[:7], []).append((short, record))
    where = {}                                                  # a commit's subject: every repository it was committed in
    for top, (commits, _, _) in zip(tops, gits):
        for commit in commits:
            where.setdefault(commit["line"], set()).add(top)
    for top, (commits, others, checkouts) in zip(tops, gits):
        name = paths.repository_name(top)
        if commits or others:
            repositories.append({"name": name, "root": str(top), "commits": len(commits), "landed": sum(c["where"] == LANDED for c in commits),
                                 "others": others})
        for commit in commits:
            at, session, how = _at(commit["at"]), None, None
            if commit["hash"] in by_landing:
                data = by_landing[commit["hash"]]
                session, how = cast.of(data.get("session"), data["by"]), "landing"
            if session is None:
                record = next((r for name_ in (commit["hash"], *commit.get("was", ())) for short, r in shown.get(name_[:7], ()) if name_.startswith(short)), None)
                if record:
                    session, how = cast.of(record), "record"
            if session is None and len(commit["subject"]) >= session_records.SUBJECT:
                # git's times are whole seconds, so what was written within the commit's own second was written before it
                before = lambda r: [w for w in r.get("wrote", {}).get(commit["line"], ()) if w < at + 1]
                wrote = [r for r in everyone if before(r)]
                if len(where[commit["line"]]) > 1:              # one subject in several repositories: only of one that worked in this one
                    wrote = [r for r in wrote if _worked_in(r, checkouts)]
                if len(wrote) == 1 and max(before(wrote[0])) >= at - WROTE_S:       # nobody else ever wrote it, however long ago
                    session, how = cast.of(wrote[0]), "words"
                    one = next(s for s in cast.all if s["key"] == session)
                    one["record"] = one["record"] or {k: wrote[0][k] for k in ("name", "cwd")}      # a quiet one: its name alone
            if session is None and not commit["merged"]:        # one pressed on GitHub is chained on no check of this PC
                run = next((r for r in every_run if claims.same_thing(r.get("repository") or "") == claims.same_thing(name)
                            and r.get("passed") and max(_at(r["began"]), _at(r["ended"]) - BEFORE_S) < at <= _at(r["ended"]) + SLACK_S), None)
                if run:
                    session, how = cast.of(run.get("session"), run["by"]), "run"
            events.append({"kind": "commit", "at": commit["at"], "session": session, "how": how, "repository": name,
                           **{k: commit[k] for k in ("hash", "short", "subject", "files", "added", "removed", "tags", "where")}})

    for run in runs:
        session = cast.of(run.get("session"), run["by"])
        mended = None
        if run.get("passed") is False:
            mended = next((r["ended"] for r in every_run if r.get("passed") and _at(r["began"]) >= _at(run["ended"]) and r.get("repository") == run.get("repository")
                           and cast.of(r.get("session"), r["by"]) == session), None)
        events.append({"kind": "run", "at": run["ended"], "began": run["began"], "session": session, "repository": run.get("repository"),
                       "passed": run.get("passed"), "what": run["what"], "note": run.get("note"), "command": run.get("command"),
                       "minutes": round((_at(run["ended"]) - _at(run["began"])) / 60, 1), "mended": mended,
                       **({"pc": other} if (other := this_pc.other_name(run.get("pc"), environ)) else {})})
    for data in landings:
        stopped = data.get("stopped") or {}
        if data["stage"] != "done" and stopped.get("at") and inside(stopped["at"]):
            events.append({"kind": "stopped", "at": stopped["at"], "session": cast.of(data.get("session"), data["by"]), "repository": data["repository"],
                           "id": data["id"], "subject": data["message"].splitlines()[0][:400], "why": str(stopped.get("why") or "").split("\n")[0][:400]})
    for one in turned:
        events.append({"kind": "turned", "at": one["at"], "session": cast.of(one.get("session"), None), "repository": one["repository"], "what": one["kind"]})
    for one in messages.lately(environ, now, since):
        if inside(one["kept"]) and one["state"] != messages.AT_TAKEN_BACK:
            sender, to = one["from"], one["to"]
            whom, by = cast.of(to, to.get("name") or None), cast.of(sender, sender.get("name") or None) if sender["kind"] == messages.SESSION else None
            events.append({"kind": "message", "at": one["kept"], "session": by or whom, "repository": None, "from": by, "to": whom,
                           "toName": to.get("name") or None, "shown": one["shown"], "read": one["read"]})
    for record in records:
        for stop in _joined(record["stops"]):
            events.append({"kind": "stop", "session": cast.of(record), "repository": None, **stop})
    began = boot()
    if began is not None and since <= began <= until:
        events.append({"kind": "pc", "at": _utc(began), "session": None, "repository": None})
    events.sort(key=lambda e: _at(e["at"]))

    standing, known = _standing(environ, now, idle)
    sessions = _sessions(cast, events, {s["id"]: s for s in standing if s.get("id")})
    counts = {"landed": sum(e["kind"] == "commit" and e["where"] == LANDED for e in events),
              "elsewhere": sum(e["kind"] == "commit" and e["where"] != LANDED for e in events),
              "passed": sum(e["kind"] == "run" and e["passed"] is True for e in events),
              "failed": sum(e["kind"] == "run" and e["passed"] is False for e in events),
              "mended": sum(e["kind"] == "run" and e["passed"] is False and bool(e["mended"]) for e in events),
              "turned": sum(e["kind"] == "turned" for e in events),
              "messages": sum(e["kind"] == "message" for e in events),
              "sessions": len(sessions)}
    return {"window": told, "nights": nights(environ, now), "counts": counts, "events": events, "sessions": sessions,
            "needs": _needs(events, sessions, standing), "waitingKnown": known, "repositories": sorted(repositories, key=lambda r: (-r["commits"], r["name"].casefold())),
            "programs": [agent_programs.name_of({"program": p}) for p in programs], "leftOut": left_out, "pc": this_pc.record(environ), "at": _utc(now.timestamp())}


def _joined(stops):
    """One fault met again and again before the session went on is told once."""
    found = []
    for stop in stops:
        last = found[-1] if found else None
        if last and last["why"] == stop["kind"] and last["again"] == stop["again"]:
            last["times"] += 1
        else:
            found.append({"at": stop["at"], "why": stop["kind"], "again": stop["again"], "times": 1, "to": stop.get("to")})
    return found


def _standing(environ, now, idle):
    """(how every session stands now, whether it can be told which of them waits for an answer: only their own program knows)."""
    from . import sessions_report
    try:
        told = sessions_report.show(environ, now, idle=idle)
    except (claims.ClaimError, OSError):
        return [], False
    return told["sessions"], not told["namesOnlyAsTyped"]


def _sessions(cast, events, standing):
    """Every session that did something, in the order each began, with how it stands now."""
    found = []
    for one in cast.all:
        its, record = [e for e in events if e["session"] == one["key"]], one["record"] or {}
        if not its and not record.get("spans"):
            continue
        times = [_at(e.get("began") or e["at"]) for e in its] + [_at(e["at"]) for e in its] + [_at(t) for span in record.get("spans", ()) for t in span]
        now_ = standing.get(one["id"])
        found.append({"key": one["key"], "id": one["id"], "name": _name(one), "typed": list(one["typed"].values()),
                      "program": agent_programs.name_of(one if one["program"] else None),
                      "folder": Path(record["cwd"]).name if record.get("cwd") else next((e["repository"] for e in its if e["repository"]), None),
                      "first": _utc(min(times)), "last": _utc(max(times)), "began": record.get("began"), "spans": record.get("spans") or [],
                      "edits": len(record.get("edits") or ()), "turns": record.get("turns"), "asked": record.get("asked"), "midway": record.get("midway"),
                      "landed": sum(e["kind"] == "commit" and e["where"] == LANDED for e in its),
                      "elsewhere": sum(e["kind"] == "commit" and e["where"] != LANDED for e in its),
                      "passed": sum(e["kind"] == "run" and e["passed"] is True for e in its),
                      "failed": sum(e["kind"] == "run" and e["passed"] is False for e in its),
                      "open": sum(e["kind"] == "run" and e["passed"] is False and not e["mended"] for e in its),
                      "turned": sum(e["kind"] == "turned" for e in its),
                      "now": {"doing": now_["doing"], "words": now_["words"]} if now_ else None})
    return sorted(found, key=lambda s: (_at(s["first"]), s["name"].casefold()))


def _needs(events, sessions, standing):
    """What is left for the person, what can be answered first at the top. A session that asked before they left waits all the same, though it
    did nothing in the time told of and is not among its sessions."""
    told = {s["id"]: s for s in sessions if s["id"]}
    found = [{"kind": "waits", "session": one["key"] if one else None, "name": one["name"] if one else s["name"], "at": s.get("since") or (one["last"] if one else None)}
             for s in standing if s["doing"] == "you" for one in [told.get(s.get("id"))]]
    asked = [e for e in events if e["kind"] == "turned"]
    if asked:
        found.append({"kind": "turned", "count": len(asked), "at": asked[-1]["at"], "repositories": sorted({e["repository"] for e in asked if e["repository"]})})
    unread = [e for e in events if e["kind"] == "message" and not e["read"]]
    if unread:
        found.append({"kind": "unread", "count": len(unread), "at": unread[-1]["at"], "sessions": sorted({e["to"] for e in unread})})
    found += [{"kind": "stopped", "session": e["session"], "at": e["at"], "repository": e["repository"], "subject": e["subject"], "why": e["why"]}
              for e in events if e["kind"] == "stopped"]
    found += [{"kind": "stop", "session": e["session"], "at": e["at"], "why": e["why"]} for e in events if e["kind"] == "stop" and not e["again"]]
    last = {}
    for e in events:
        if e["kind"] == "run" and e["passed"] is False and not e["mended"]:
            last[e["session"], e["repository"]] = e             # of several failures of one session in one place, the newest
    stopped = {(e["session"], e["repository"]) for e in events if e["kind"] == "stopped"}
    found += [{"kind": "failed", "session": e["session"], "at": e["at"], "repository": e["repository"]} for key, e in last.items() if key not in stopped]
    return found


# ---------------------------------------------------------------- the command

def _local(when, day=False):
    at = datetime.fromtimestamp(_at(when)).astimezone()
    return (f"{at:%a} {at.day} {at:%b}, " if day else "") + f"{at.hour % 12 or 12}:{at:%M} {'am' if at.hour < 12 else 'pm'}"


def _many(count, one, several=None):
    return f"{count} {one if count == 1 else several or one + 's'}"


STOP_WORDS = {session_records.LIMIT: "reached its usage limit", session_records.OFFLINE: "could not reach its AI service",
              session_records.REFUSED: "had an answer refused by its AI service", session_records.FAULT: "met a fault of its AI service",
              session_records.MODEL: "was moved to another model"}


def _event_words(e, say):
    if e["kind"] == "commit":
        return ("Landed" if e["where"] == LANDED else f"Committed, {WHERE[e['where']]}"), f"{e['short']} {e['subject'][:160]}"
    if e["kind"] == "run":
        word = {True: "Passed", False: "Failed", None: "Ended, nobody knows how"}[e["passed"]]
        return word, f"{e['minutes']:g} min" + (f"; put right at {say(e['mended'])}" if e["mended"] else "")
    if e["kind"] == "stopped":
        return "Landing stopped", e["why"][:200]
    if e["kind"] == "turned":
        return "Turned back", f"a {e['what']}"
    if e["kind"] == "stop":
        again = "" if e["why"] == session_records.MODEL else f"; went on at {say(e['again'])}" if e["again"] else "; it has not gone on"
        return "Interrupted", STOP_WORDS[e["why"]] + (f" ({e['to']})" if e.get("to") else "") + again
    if e["kind"] == "message":
        return "Left a message" if e["from"] else "You left it a message", (f"for {e['toName'] or 'a session with no name'}; " if e["from"] else "") + (
            f"read at {say(e['read'])}" if e["read"] else "shown, and never read" if e["shown"] else "not shown yet")
    return "The PC", "was started"


NEED_WORDS = {"waits": "waits for your answer", "failed": "its last check failed", "stop": "stopped and did not go on"}


def _show(args, environ, idle, say):
    data = tell(environ, None, args.hours, args.night, idle, say=say)
    told, counts, names = data["window"], data["counts"], {s["key"]: s["name"] for s in data["sessions"]}
    until = "now" if told["going"] else f"some time after {_local(told['after'], True)}" if told["after"] else _local(told["to"], True)
    report = Report(f"{'While you were away' if told['why'] == 'away' else 'What happened'}, {_local(told['from'], True)} to {until}")
    if not data["sessions"] and all(e["kind"] == "pc" for e in data["events"]):     # a PC started and nobody working on it is still nothing
        report.lines.append("Nothing happened: no session worked, nothing was committed and nothing was checked.")
    else:
        open_ = counts["failed"] - counts["mended"]
        report.lines.append(f"{_many(counts['sessions'], 'session')} worked. {_many(counts['landed'], 'commit')} landed on main"
                            + (f", {counts['elsewhere']} stand elsewhere" if counts["elsewhere"] else "") + f". {_many(counts['failed'], 'check')} failed"
                            + (f", {counts['mended']} of them put right" if counts["mended"] else "") + (f"; {open_} still open" if open_ else "")
                            + f". {_many(counts['turned'], 'question or request', 'questions or requests')} turned back."
                            + (f" {_many(counts['messages'], 'message')} left for sessions." if counts["messages"] else ""))
    if told["why"] == "hours" and not args.hours:
        report.lines.append(f"Nobody noted when you were last away, so these are the last {told['hours']} hours.")
    if data["leftOut"]:
        report.lines.append(f"The records of {_many(data['leftOut'], 'older session')} were not read.")
    ended, long_ = _at(told["to"]), _at(told["to"]) - _at(told["from"]) > 24 * 3600
    began = _at(told["from"])
    say_when = lambda when: _local(when, long_ or not began <= _at(when) <= ended)      # the day too, wherever the time alone could be another day's
    if not data["programs"]:
        report.lines.append("No agent program's own records were found, so only git and the line are told from. Claude Code's are read, and no other's yet.")
    if data["needs"]:
        report.section("Left for you", Bullets([
            f"{_many(n['count'], 'question or request', 'questions or requests')} turned back: they are in {', '.join(n['repositories']) or 'their repositories'}"
            if n["kind"] == "turned" else f"{_many(n['count'], 'message')} left for sessions {'was' if n['count'] == 1 else 'were'} never read"
            if n["kind"] == "unread" else f"{n.get('name') or names.get(n['session'], 'A session')}: "
            + (f"its landing stopped. {n['why'][:200]}" if n["kind"] == "stopped" else NEED_WORDS[n["kind"]]) for n in data["needs"]]))
    if not data["waitingKnown"]:
        report.lines.append("Whether a session waits for your answer now could not be told.")
    if data["sessions"]:
        report.section("Each session", Table(["Session", "From", "To", "Landed", "Failed", "Turned back", "Files edited", "Now"], [
            [s["name"], say_when(s["first"]), say_when(s["last"]), s["landed"], s["failed"], s["turned"], s["edits"], (s["now"] or {}).get("words", "not running")]
            for s in data["sessions"]]))
    shown = [e for e in data["events"] if not (e["kind"] == "run" and e["passed"])]
    if shown:
        rows = [[say_when(e["at"]), names.get(e["session"], "nobody named"), *_event_words(e, say_when), e["repository"] or ""] for e in shown[-SHOWN:]]
        report.section("In order", Table(["When", "Who", "What", "More", "Where"], rows))
        if len(shown) > SHOWN:
            report.sections[-1].blocks.append(f"The first {len(shown) - SHOWN} are left out here; --json has every one.")
    return report, data


class NoWords(ValueError):
    """There is nothing of that session's to read."""


def _last_words(args, environ):
    until = _at(args.until) if args.until else None
    if args.until and until is None:
        raise NoWords("--until is not a moment")
    told = session_records.last_words(args.session, until, environ)
    if not told:
        raise NoWords("no agent program here keeps a record of that session that can be read")
    report = Report("Its last words" if told["messages"] else "It said nothing by then")
    for one in told["messages"]:
        report.section(_local(one["at"], True), one["text"])
    return report, told


def _nights(environ, idle):
    now = claims._now()
    away.look(environ, now, idle)                               # as show does, so both say the same of a time away that has just ended
    found = nights(environ, now)
    report = Report(f"Times away: {len(found)} kept" if found else "Times away: none kept yet")
    if found:
        report.section("Newest first", Table(["From", "To", "Began", "To ask for it"], [
            [_local(n["from"], True), "still going" if n["going"] else _local(n["to"], True), "by your press" if n["by"] == away.PRESS else "by the clock",
             f"--night {n['from']}"] for n in found]))
    return report, {"nights": found}


def _hours(text):
    value = int(text)
    if not 1 <= value <= MAX_HOURS:
        raise argparse.ArgumentTypeError(f"between 1 and {MAX_HOURS}")
    return value


def _parser():
    p = argparse.ArgumentParser(prog="story", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("show", help="what every agent session did, landed, failed at and had turned back, in order, and what is left for the person")
    n = sub.add_parser("nights", help="the times away kept from the last week, each of which show can tell")
    w = sub.add_parser("last-words", help="what one session said last to the person, read from its program's own record and kept nowhere; only for a person who asks")
    w.add_argument("--session", required=True, metavar="ID", help="the session, by its agent program's own ID, as show --json gives it")
    w.add_argument("--until", metavar="WHEN", help="only what was said by this moment, as show --json writes one")
    which = s.add_mutually_exclusive_group()
    which.add_argument("--hours", type=_hours, metavar="N", help="the last N hours, whether they were away or not")
    which.add_argument("--night", metavar="FROM", help="one time away, by its beginning as nights gives it")
    for parser in (s, n, w):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None, idle=away.idle_seconds):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        report, data = (_nights(environ, idle) if args.report == "nights" else _last_words(args, environ) if args.report == "last-words"
                        else _show(args, environ, idle, Progress(environ)))
        code = EXIT_OK
    except (claims.ClaimError, NoSuchNight, NoWords) as refused:
        report, data, code = Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)}, EXIT_REFUSED
    out.write((envelope_text("story", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"show": {"question": "What did the agent sessions do while I was away, and what is left for me?"},
                        "nights": {"question": "Which of the last week's times away can be told again?"},
                        # Never offered to an AI program: these are the words of a conversation, for the person who presses.
                        "last-words": {"offered": False, "note": "the only report that shows words of a conversation; they are kept nowhere"}}}

if __name__ == "__main__":
    sys.exit(main())
