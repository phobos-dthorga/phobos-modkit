"""What an agent program's own records say of a stretch of time: which sessions worked, when, on what, and what stopped them (1.373.0;
phobos-companion's docs/night-story.md); and, only when a person presses for it, one session's last words. `story` is its reader.

Claude Code writes each session into a file of its own, one JSON object a line. These are the person's own conversations, so:

- **None of their words are kept or handed on**, but for the title the program gives a session. What is taken from a line is its time, its
  kind, the paths of files edited, the short names of commits a command made, and which kind of fault stopped an answer. Lines a session
  wrote in commands and files are kept in memory as numbers alone, so a commit's own subject can be found among them (`wrote`).
  **Two exceptions, neither ever kept**: `last_words` (1.375.0; the owner's yes of 30 Dec 2026, by card: "Yes, on a press, never kept"), and
  `left_standing`'s one sentence, a question to the person that nobody answered (1.388.0; their yes of 1 Jan 2027, by card). `origins` (1.392.0)
  keeps marks made from words, which cannot be read back, and the slices a first message names. **And `talk` (1.394.0), for the person's own
  search of their conversations**: it gives every word they and the agent wrote, and only search_records.py asks for it, only while the person
  has switched that on.
- **They are not a promise**: their shape may change with any version. A line that does not read is passed over, and nothing is ever
  decided by them. `story` says when none could be read.

Another agent program is a reader here, under its ID of agent-programs.json.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from . import agent_programs, cache
from .files import atomic_write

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


SHORTENED = b'"subtype":"compact_boundary"'
END = 512 * 1024                # how much of a file's end is read for a question: a session's last answers, in well under a second for a week of them
MOST_ASKED, SHORT_ASKED = 300, 40
MARKS = re.compile(r"^\s*(?:#{1,6}|[-*>]|\d{1,3}[.)])\s+")       # a heading's, a list's or a quotation's
CLOSING = "*_\"')\u201d\u2019 "
ASKING = "AskUserQuestion"      # answered on its own card, so it settles a question before it


def _file_of(identity, environ=None):
    from . import sessions_report
    if not re.fullmatch(r"[\w-]{1,200}", str(identity or "")):
        return None
    return next(sessions_report.own_folder(environ).with_name("projects").glob(f"*/{identity}.jsonl"), None)


def shortened(identity, environ=None):
    """How often one session's memory was shortened, or None where no record of it is here. The whole file is read, so ask of few."""
    file = _file_of(identity, environ)
    try:
        with open(file, "rb") as lines:
            return sum(SHORTENED in line[:1000] for line in lines)
    except (OSError, TypeError):
        return None


def _question(text):
    """The question a text ends with, or None. Only its last line counts, and only where a question mark ends that. A few words such as "Yes or no?"
    bring what stands before them."""
    lines = [plain for raw in text.strip().splitlines() if (plain := " ".join(MARKS.sub("", raw).replace("**", "").replace("`", "").split()))]
    if not lines or not lines[-1].rstrip(CLOSING).endswith("?"):
        return None
    said = re.split(r"(?<=[.!?])\s+(?=\S)", lines[-1].rstrip(CLOSING))
    asked = said.pop()
    before = said or [part for line in lines[-2:-1] for part in re.split(r"(?<=[.!?])\s+(?=\S)", line)]
    while before and len(asked) < SHORT_ASKED:
        asked = f"{before.pop()} {asked}"
    return asked if len(asked) <= MOST_ASKED else "\u2026" + asked[-MOST_ASKED:]


def _by_the_person(line, content):
    """Whether a line is the person's own words: not a tool's answer, another session's message or the program's own note."""
    if line.get("isMeta") or line.get("isCompactSummary"):
        return False
    if isinstance(content, list) and any(isinstance(p, dict) and p.get("type") == "tool_result" for p in content):
        return False
    origin = line.get("origin")
    return origin.get("kind") == "human" if isinstance(origin, dict) else not _text(content).lstrip().startswith("<")


def _standing(file):
    """{"name", "cwd", "question", "at"} from the end of one session's file. A question stands from the answer that ended with it until the person
    writes again or answers a card, though the session may have said other things since."""
    found, given, own, asked_in = {"name": None, "cwd": None, "question": None, "at": None}, None, None, None
    with open(file, "rb") as lines:
        lines.seek(0, 2)
        cut = lines.tell() > END
        lines.seek(max(0, lines.tell() - END))
        if cut:
            lines.readline()                                    # the rest of a line cut in two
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
                own = line.get("aiTitle") or own
            elif kind == "custom-title":
                given = line.get("customTitle") or given
            message = line.get("message")
            if kind not in ("user", "assistant") or not isinstance(message, dict) or line.get("isSidechain") or line.get("isApiErrorMessage"):
                continue
            found["cwd"] = line["cwd"] if isinstance(line.get("cwd"), str) else found["cwd"]
            content = message.get("content")
            if kind == "user":
                if _by_the_person(line, content):
                    found.update(question=None, at=None)
                continue
            if message.get("model") == NOBODY or not isinstance(content, list):
                continue
            parts = [p for p in content if isinstance(p, dict)]
            if any(p.get("type") == "tool_use" and p.get("name") == ASKING for p in parts):
                found.update(question=None, at=None)
            text = "\n\n".join(p["text"] for p in parts if p.get("type") == "text" and isinstance(p.get("text"), str))
            if not text.strip() or message.get("stop_reason") not in ("end_turn", "stop_sequence"):
                continue
            question = _question(text)
            if question or (asked_in and asked_in == message.get("id")):    # one answer may be a line for each of its parts: its last part counts
                found.update(question=question, at=line.get("timestamp") if question else None)
                asked_in = message.get("id")
    return {**found, "name": " ".join(str(given or own or "").split())[:120] or None}


def left_standing(since, environ=None):
    """Every session whose file changed since a moment (seconds) and that ended an answer with a question the person never answered there:
    [{"program", "id", "name", "cwd", "question", "at"}], the newest first. Read when asked, and kept nowhere."""
    from . import sessions_report
    found = []
    for file in sessions_report.own_folder(environ).with_name("projects").glob("*/*.jsonl"):
        try:
            told = _standing(file) if file.stat().st_mtime >= since else None
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            continue
        if told and told["question"]:
            found.append({"program": "claude-code", "id": file.stem, **told})
    return sorted(found, key=lambda s: agent_programs.seconds(s["at"]) or 0, reverse=True)


# ---------------------------------------------------------------- who came from whom (1.392.0)

OFFERS = b"suggestSession"      # the editor's own button: a session offers words, and a press starts another with just those words
TITLES = (b'"type":"ai-title"', b'"type":"custom-title"')
TELLING = 40                    # fewer letters than this may be anybody's
MOST_SLICES = 8
SLICE = re.compile(r"\b([a-z][a-z0-9]{0,7})-s\d+(?:\.\d+)*\b")
ORIGINS_FORMAT = 1


def _mark(words):
    """What stands for some words without keeping them; None for a few that anybody might write."""
    words = " ".join(words.split())
    return hashlib.sha256(words.encode("utf-8", "replace")).hexdigest()[:32] if len(words) >= TELLING else None


def _origin(file, told):
    """Reads what was added to one session's file since <told> was made. Of its words only marks and the slices they name are taken."""
    with open(file, "rb") as lines:
        lines.seek(told["read"])
        for raw in lines:
            if not raw.endswith(b"\n"):
                break                                           # still being written: read next time
            told["read"] += len(raw)
            offer, title = OFFERS in raw, any(mark in raw[:400] for mark in TITLES)
            if raw.startswith(HEAVY) or not (offer or title or told["first"] is None):
                continue
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(line, dict):
                continue
            if title:
                given = line.get("type") == "custom-title"
                if given or not told["given"]:
                    told.update(name=" ".join(str(line.get("customTitle" if given else "aiTitle") or "").split())[:120] or told["name"], given=given)
            content = (line.get("message") or {}).get("content") if isinstance(line.get("message"), dict) else None
            if line.get("type") == "assistant" and isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "tool_use" and OFFERS.decode() in str(part.get("name")) and isinstance(part.get("input"), dict):
                        mark = _mark(str(part["input"].get("prompt") or ""))
                        if mark:
                            told["offers"].append([mark, line.get("timestamp")])
            elif told["first"] is None and line.get("type") == "user" and not line.get("isMeta") and not line.get("isSidechain"):
                texts = [content] if isinstance(content, str) else [p["text"] for p in content or () if isinstance(p, dict) and isinstance(p.get("text"), str)]
                texts = [t for t in texts if t.strip() and not t.lstrip().startswith("<")]
                if texts:
                    told.update(first=[m for m in map(_mark, texts) if m], began=line.get("timestamp"), cwd=line["cwd"] if isinstance(line.get("cwd"), str) else None,
                                slices=list(dict.fromkeys(m.group(0) for t in texts for m in SLICE.finditer(t)))[:MOST_SLICES])
    return told


def origins(since, environ=None):
    """{session ID: {"program", "name", "cwd", "began", "last", "slices", "from"}} for every session whose file changed since a moment (seconds). `from` is
    the session that offered the words this one began with, as the editor's button to start one does, or None. What was read is kept in the kit's cache,
    so that only what is new is read again: a mark for each offer and each first message, never a word of them."""
    from . import sessions_report
    kept_file = cache.folder("session-origins", environ=environ) / cache.shared_name("read", ORIGINS_FORMAT, ".json")
    try:
        kept = json.loads(kept_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    kept, found, changed = kept if isinstance(kept, dict) else {}, {}, False
    for file in sessions_report.own_folder(environ).with_name("projects").glob("*/*.jsonl"):
        try:
            info = file.stat()
            if info.st_mtime < since:
                continue
            told = kept.get(file.stem)
            if not told or told["size"] != info.st_size or told["time"] != info.st_mtime_ns:
                fresh = {"read": 0, "name": None, "given": False, "cwd": None, "began": None, "first": None, "slices": [], "offers": []}
                told = _origin(file, told if told and info.st_size >= told["size"] else fresh)
                told.update(size=info.st_size, time=info.st_mtime_ns)
                changed = True
            found[file.stem] = told
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            continue
    if changed:
        atomic_write(kept_file, json.dumps({**kept, **found}, separators=(",", ":")).encode("utf-8"))
    offered = {}
    for identity, told in found.items():
        for mark, when in told["offers"]:
            offered.setdefault(mark, []).append((agent_programs.seconds(when) or 0, identity))
    out = {}
    for identity, told in found.items():
        if told["began"] is None:
            continue
        began = agent_programs.seconds(told["began"]) or 0
        offers = [o for mark in told["first"] for o in offered.get(mark, ()) if o[0] <= began and o[1] != identity]
        out[identity] = {"program": "claude-code", **{k: told[k] for k in ("name", "cwd", "began", "slices")}, "last": _stamp(told["time"] / 1e9),
                         "from": max(offers)[1] if offers else None}
    return out


# ---------------------------------------------------------------- what was said, for the person's own search (1.394.0)

PERSON, AGENT, PICKED = "person", "agent", "picked"     # PICKED: the person too, by a choice on a card the agent put to them (1.395.0)
TOOL_ANSWER = b'"type":"tool_result"'       # what a tool answered is never anybody's words, but for a card, whose answer comes back as one
CARD_ANSWER = b'"answers":{'               # inside another tool's text its quotes are written \", so this is not found there
SPOKEN = (b'"type":"user"', b'"type":"assistant"', b'"queued_command"')
INTERRUPTED = "[Request interrupted"


def _asked_on_a_card(part):
    """The questions of a card the agent put to the person, with their choices. What was chosen comes back later (`_picked_on_a_card`)."""
    questions = part["input"].get("questions") if isinstance(part.get("input"), dict) else None
    for one in questions if isinstance(questions, list) else ():
        if isinstance(one, dict) and isinstance(one.get("question"), str):
            choices = [o for o in one.get("options") or () if isinstance(o, dict)]
            yield "\n".join([one["question"], *(f"- {o.get('label') or ''}: {o.get('description') or ''}".rstrip(": ") for o in choices)])


def _picked_on_a_card(told):
    """What the person chose on a card, each choice under its question: the label of one that was offered, or what they typed in its place, with any
    note of theirs. Empty for what any other tool answered: only a card's answer holds its own questions, each with choices, and answers named after
    them."""
    questions, answers = (told.get("questions"), told.get("answers")) if isinstance(told, dict) else (None, None)
    if not (isinstance(questions, list) and isinstance(answers, dict)):
        return ""
    notes, found = told.get("annotations") if isinstance(told.get("annotations"), dict) else {}, []
    for one in questions:
        if not (isinstance(one, dict) and isinstance(one.get("question"), str) and isinstance(one.get("options"), list)):
            return ""
        given = answers.get(one["question"])
        chosen = [c.strip() for c in (given if isinstance(given, list) else [given]) if isinstance(c, str) and c.strip()]
        note = notes.get(one["question"])
        note = note.get("notes") if isinstance(note, dict) else None
        if chosen:
            found.append("\n".join([one["question"].strip(), *(f"\u2192 {c}" for c in chosen), *([note.strip()] if isinstance(note, str) and note.strip() else [])]))
    return "\n\n".join(found)


def _persons(content):
    """The person's own words in a message, without what the program put beside them, which it writes between tags."""
    texts = [content] if isinstance(content, str) else [p["text"] for p in content or () if isinstance(p, dict) and isinstance(p.get("text"), str)]
    return "\n\n".join(t.strip() for t in texts if t.strip() and not t.lstrip().startswith(("<", INTERRUPTED)))


def _claude_talk(file, start=0):
    """{"name", "given", "cwd", "read", "said": [(where its line begins, when, whose, the words)]} of one session's file from a place in it. `name` is
    the last the program gave it and `given` the last a person did, each None where none was met. What the person chose on a card is told as PICKED. What any
    other tool was told or answered, what the program itself wrote and what another session sent are left out."""
    found = {"name": None, "given": None, "cwd": None, "read": start, "said": []}
    with open(file, "rb") as lines:
        lines.seek(start)
        for raw in lines:
            if not raw.endswith(b"\n"):
                break                                           # still being written: read next time
            spot, found["read"] = found["read"], found["read"] + len(raw)
            if raw.startswith(HEAVY) or (TOOL_ANSWER in raw and CARD_ANSWER not in raw):
                continue
            title = any(mark in raw[:400] for mark in TITLES)
            if not title and not any(mark in raw for mark in SPOKEN):
                continue
            try:
                line = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(line, dict):
                continue
            kind = line.get("type")
            if kind == "ai-title":
                found["name"] = " ".join(str(line.get("aiTitle") or "").split())[:120] or found["name"]
            elif kind == "custom-title":
                found["given"] = " ".join(str(line.get("customTitle") or "").split())[:120] or found["given"]
            if line.get("isSidechain") or line.get("isApiErrorMessage"):
                continue
            message = line.get("message") if isinstance(line.get("message"), dict) else {}
            content, words, whose = message.get("content"), "", PERSON
            if kind == "user" and _by_the_person(line, content):
                words = _persons(content)
            elif kind == "user" and not line.get("isMeta"):
                whose, words = PICKED, _picked_on_a_card(line.get("toolUseResult"))
            elif kind == "attachment" and isinstance(line.get("attachment"), dict):     # written while the agent was at work
                told = line["attachment"]
                origin = told.get("origin") if isinstance(told.get("origin"), dict) else {}
                if told.get("type") == "queued_command" and origin.get("kind") == "human":
                    words = _persons(told.get("prompt"))
            elif kind == "assistant" and message.get("model") != NOBODY and isinstance(content, list):
                whose, parts = AGENT, [p for p in content if isinstance(p, dict)]
                words = "\n\n".join([*(p["text"].strip() for p in parts if p.get("type") == "text" and isinstance(p.get("text"), str)),
                                     *(q for p in parts if p.get("type") == "tool_use" and p.get("name") == ASKING for q in _asked_on_a_card(p))])
            if words.strip():
                found["cwd"] = line["cwd"] if isinstance(line.get("cwd"), str) else found["cwd"]
                found["said"].append((spot, line.get("timestamp"), whose, words.strip()))
    return found


def _claude_files(environ=None):
    from . import sessions_report
    return sorted(sessions_report.own_folder(environ).with_name("projects").glob("*/*.jsonl"))


TALKS = {"claude-code": (_claude_files, _claude_talk)}


def talks(environ=None):
    """[(program, session ID, its file)] for every session an agent program keeps here. Its helpers' own files are not among them."""
    return [(program, file.stem, file) for program, (files, _) in TALKS.items() for file in files(environ)]


def talk(program, file, start=0):
    """What was said in one session's file, from a place in it that an earlier reading reached (`read`)."""
    return TALKS[program][1](file, start)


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
