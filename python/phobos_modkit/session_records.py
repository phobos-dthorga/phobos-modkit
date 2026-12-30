"""What an agent program's own records say of a stretch of time: which sessions worked, when, on what, and what stopped them (1.373.0;
phobos-companion's docs/night-story.md); and, only when a person presses for it, one session's last words. `story` is its reader.

Claude Code writes each session into a file of its own, one JSON object a line. These are the person's own conversations, so:

- **None of their words are kept or handed on**, but for the title the program gives a session. What is taken from a line is its time, its
  kind, the paths of files edited, the short names of commits a command made, and which kind of fault stopped an answer. Lines a session
  wrote in commands and files are kept in memory as numbers alone, so a commit's own subject can be found among them (`wrote`).
  **The one exception is `last_words`** (1.375.0; the owner's yes of 30 Dec 2026, by card: "Yes, on a press, never kept").
- **They are not a promise**: their shape may change with any version. A line that does not read is passed over, and nothing is ever
  decided by them. `story` says when none could be read.

Another agent program is a reader here, under its ID of agent-programs.json.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re

from . import agent_programs

BRIDGED_S = 15 * 60             # a quiet of no more than this is one stretch of work: a check runs so long
MAX_FILES = 400
HEAVY = (b'{"type":"api-request', b'{"type":"data-flow', b'{"type":"attachment')     # large lines that hold nothing asked for here
COMMIT = re.compile(r"^\[[^\]\n]{1,200}? ([0-9a-f]{7,40})\] ", re.M)
WRITERS = ("Bash", "PowerShell", "Write", "Edit")           # the tools a commit's message passes through
SUBJECT = 20                    # a shorter line may be anybody's
QUOTED = re.compile(r'''(?:-a?m|--message)[ =]?(?:"((?:\\.|[^"\\\n])+)|'([^'\n]+))''')
ESCAPED = re.compile(r"\\(.)")
READ_NOT_WRITTEN = ("old_string", "description")
WRAPPED = 3                     # git makes one line of a subject wrapped over so many
LIMIT, OFFLINE, REFUSED, FAULT = "limit", "offline", "refused", "fault"
MODEL = "model"
NOBODY = "<synthetic>"          # the model named where Claude Code itself wrote an answer: a fault, or a line for a session that is opened again
STOPS = {"rate_limit": LIMIT, "billing_error": LIMIT, "credit_balance": LIMIT, "overloaded": FAULT}


def _stamp(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).isoformat(timespec="seconds")


def _why(line):
    """Which kind of fault an answer ended with, in place of an answer."""
    if line.get("refusingModel") or line.get("error") == "refusal":
        return REFUSED
    if line.get("apiError") == "connection_failed":
        return OFFLINE
    return STOPS.get(str(line.get("error")), FAULT)


def _text(content):
    """The text of a tool's answer, whichever of its two shapes it has."""
    if isinstance(content, str):
        return content
    return "\n".join(str(part.get("text") or "") for part in content if isinstance(part, dict)) if isinstance(content, list) else ""


def written(text):
    """A line as `wrote` holds it: a number, from which the line cannot be read back."""
    return hash(" ".join(text.split()))


def _lines(content):
    """Every line an answer's tools wrote that is long enough to be a commit's subject, and what follows a -m."""
    for part in content if isinstance(content, list) else ():
        if not isinstance(part, dict) or part.get("type") != "tool_use" or part.get("name") not in WRITERS or not isinstance(part.get("input"), dict):
            continue
        for name, text in part["input"].items():
            if isinstance(text, str) and name not in READ_NOT_WRITTEN:
                lines = [" ".join(line.split()) for line in text.splitlines()]
                for at in range(len(lines)):
                    for more in range(1, WRAPPED + 1):
                        if at + more > len(lines) or not lines[at + more - 1]:
                            break
                        together = " ".join(lines[at:at + more])
                        if len(together) >= SUBJECT:
                            yield together
                yield from (ESCAPED.sub(r"\1", a) if a else b for a, b in QUOTED.findall(text))


def _claude_file(file, since, until):
    """One session's file, between two moments; `quiet` when it did nothing then and only wrote before, and None when not even that."""
    found = {"program": "claude-code", "id": file.stem, "name": None, "cwd": None, "edits": set(), "commits": {}, "stops": [], "asked": 0,
             "turns": 0, "wrote": {}}
    first, times, mid, given, stood = None, [], None, None, None
    with open(file, "rb") as lines:
        for raw in lines:
            if raw.startswith(HEAVY):
                continue
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(line, dict):
                continue
            kind = line.get("type")
            if kind == "ai-title":
                found["name"] = line.get("aiTitle") or found["name"]
            elif kind == "custom-title":
                given = line.get("customTitle") or given
            at = agent_programs.seconds(line.get("timestamp"))
            if at is None:
                continue
            first = at if first is None else min(first, at)
            stood = stood or (line["cwd"] if isinstance(line.get("cwd"), str) else None)
            if kind == "assistant" and not line.get("isApiErrorMessage") and isinstance(line.get("message"), dict) and line["message"].get("model") == NOBODY:
                continue                                        # the program's own line as a session is opened again: it did not go on
            if kind == "assistant" and at <= until and isinstance(line.get("message"), dict):
                for text in _lines(line["message"].get("content")):
                    found["wrote"].setdefault(written(text), set()).add(at)
            if at > until and kind == "assistant" and not line.get("isSidechain") and not line.get("isApiErrorMessage"):
                for stop in found["stops"]:                     # it went on after the time told of: a stop is over all the same
                    stop["again"] = stop["again"] or _stamp(at)
            if not since <= at <= until:
                continue
            if kind == "file-history-delta" and isinstance(line.get("trackingPath"), str):
                found["edits"].add(str(Path(stood or "") / line["trackingPath"]))      # often from the folder the session began in
            if kind not in ("user", "assistant", "system") or line.get("isSidechain"):
                continue
            if isinstance(line.get("cwd"), str):
                found["cwd"] = line["cwd"] or found["cwd"]
            if line.get("isApiErrorMessage"):
                found["stops"].append({"at": _stamp(at), "kind": _why(line), "again": None})
                mid = False
                continue
            if kind == "system":
                if line.get("subtype") == "model_refusal_fallback":
                    found["stops"].append({"at": _stamp(at), "kind": MODEL, "again": _stamp(at), "to": str(line.get("fallbackModel") or "")[:80]})
                continue
            times.append(at)
            message = line.get("message") if isinstance(line.get("message"), dict) else {}
            if kind == "assistant":
                for stop in found["stops"]:
                    stop["again"] = stop["again"] or _stamp(at)
                ended = message.get("stop_reason") in ("end_turn", "stop_sequence")
                found["turns"] += ended
                mid = not ended
                continue
            parts = message.get("content")
            answers = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"] if isinstance(parts, list) else []
            if b"] " in raw:
                for part in answers:
                    for short in COMMIT.findall(_text(part.get("content"))):
                        found["commits"].setdefault(short, _stamp(at))
            origin = line.get("origin") if isinstance(line.get("origin"), dict) else {}
            if not answers:
                mid = True
                found["asked"] += origin.get("kind") == "human"
    quiet = not times and not found["stops"]
    if quiet and not found["wrote"]:
        return None
    times.sort()
    spans = []
    for at in times:
        if spans and at - spans[-1][1] <= BRIDGED_S:
            spans[-1][1] = at
        else:
            spans.append([at, at])
    name = " ".join(str(given or found["name"] or "").split())[:120]
    return {**found, "name": name or None, "edits": sorted(found["edits"]), "began": first is not None and first >= since,
            "spans": [[_stamp(a), _stamp(b)] for a, b in spans], "midway": bool(mid), "quiet": quiet}


def claude_code(since, until, environ=None, earlier=0):
    from . import sessions_report
    folder = sessions_report.own_folder(environ).with_name("projects")
    try:
        files = [(f.stat().st_mtime, f) for project in folder.iterdir() if project.is_dir() for f in project.glob("*.jsonl")]
    except OSError:
        return None, 0
    lately = sum(changed >= since for changed, _ in files)
    files = [f for changed, f in sorted(files, key=lambda x: x[0], reverse=True) if changed >= since - earlier]
    found = []
    for file in files[:MAX_FILES]:
        try:
            told = _claude_file(Path(file), since, until)
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            continue                                            # a shape nobody has seen yet: the story is told from the rest
        if told:
            found.append(told)
    return found, max(0, lately - MAX_FILES)


BRIEF, MOST_WORDS, MOST_MESSAGES = 300, 40_000, 3


def last_words(identity, until=None, environ=None):
    """What one session said last to the person, up to a moment: {"finished", "cut", "messages": [{"at", "text"}]}, oldest first, or None where
    no record of it is here. A short last message is often only "nothing more to do", so those before it come too, up to three."""
    from . import sessions_report
    if not re.fullmatch(r"[\w-]{1,200}", identity):
        return None
    folder = sessions_report.own_folder(environ).with_name("projects")
    file = next((f for f in folder.glob(f"*/{identity}.jsonl")), None)
    if not file:
        return None
    ended, going, on = {}, None, False                          # {an answer's ID: what it said}: one answer is a line for each of its parts
    with open(file, "rb") as lines:
        for raw in lines:
            if raw.startswith(HEAVY) or b'"assistant"' not in raw:
                continue
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            message = line.get("message") if isinstance(line, dict) and line.get("type") == "assistant" else None
            at = agent_programs.seconds(line.get("timestamp")) if isinstance(message, dict) else None
            if at is None or (until is not None and at > until) or line.get("isSidechain") or line.get("isApiErrorMessage") or message.get("model") == NOBODY:
                continue
            text = "\n\n".join(p["text"] for p in message.get("content") or () if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str))
            over = message.get("stop_reason") in ("end_turn", "stop_sequence")
            on = not over                                       # a tool used with no word said is work that went on, too
            if not text.strip():
                continue
            if over:
                one = ended.setdefault(message.get("id") or at, {"at": _stamp(at), "text": ""})
                one["text"] = f"{one['text']}\n\n{text}".strip()
                going = None
            else:
                going = {"at": _stamp(at), "text": text.strip()}
    said = []
    for one in reversed(list(ended.values()) or ([going] if going else [])):
        said.insert(0, one)
        if len(said) == MOST_MESSAGES or len(one["text"]) >= BRIEF:
            break
    cut = any(len(one["text"]) > MOST_WORDS for one in said)
    return {"finished": bool(ended) and not on, "cut": cut, "messages": [{**one, "text": one["text"][:MOST_WORDS]} for one in said]}


READERS = {"claude-code": claude_code}


def read(since, until, environ=None, earlier=0):
    """(every session that did something between two moments, the programs whose records are here, how many files were left out). With
    `earlier`, those too that were last at work no more than so many seconds before, each `quiet`, for what they wrote."""
    found, programs, left = [], [], 0
    for program, reader in READERS.items():
        told, over = reader(since.timestamp(), until.timestamp(), environ, earlier)
        if told is not None:
            programs.append(program)
            found += told
            left += over
    return found, programs, left
