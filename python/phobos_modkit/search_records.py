"""What a person's own records say, for Search (1.394.0; phobos-companion's docs/search.md, "Our own records"): four sources that belong to no
game, over every repository on the games list, each with its index brought up to date a file at a time.

- **records**: design records and docs (Markdown under docs/ and rules/, every AGENTS.md and README.md), cut at their headings so a match opens at
  its section; changelogs, an entry at a time with its version; and the handoffs in the queue.
- **answers**: every decision card, waiting or long acted on, with the person's answer. The question of a card that was taken off the list is read
  from git's history of config/decisions.json, since the answers file holds only the id, the choice and the words.
- **notes**: what agents wrote down for later sessions, where a program's row in agent-programs.json says it keeps such notes.
- **chats**: what the person and the agent wrote in past sessions, and what the person chose on a question card (1.395.0), through
  `session_records.talk`; never what any other tool was told or answered.

**notes and chats are private** (`PRIVATE`), behind three switches kept in `private-search.json` in D'thorga Companion's folder, each off at first:

- one for each of the two. While it is off nothing of that source is read, and switching it off deletes its index.
- `sessions` (owner, 1 Jan 2027, by card: "Me, and sessions if I switch it on"): whether an agent session may search those of the two that are on.

Who asks decides what is looked at: `sources(PERSON)` is the `private-search` command's, for the person alone, offered to no AI program and refused
inside an agent's session; `sources(SESSION)` is `record-search`'s, which looks at the switches each time it runs; `sources(HELPER)` is the same
command asked by a page's Help (`mcp call`), which never gets either, whatever is switched on. The indexes stay in the kit's cache on this PC.

`refresh` brings one source's index up to date: a file whose size and time are as they were is not opened, a conversation that grew is read on from
where the last reading ended, and a file that went has its rows taken out. The answers come from `search.py`'s own functions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Callable
import zlib

from . import __version__, agent_programs, agent_setup, changes, decisions, design_queue, games_list, search, session_records
from . import cache as derived
from . import search_engine as engine
from .files import atomic_write
from .paths import companion_data, repository_name
from .report import home_redactor
from .search import Entry, Missing, Source

RECORDS, ANSWERS, NOTES, CHATS = "records", "answers", "notes", "chats"
SOURCE_IDS = (RECORDS, ANSWERS, NOTES, CHATS)
PRIVATE = (NOTES, CHATS)
SESSIONS = "sessions"
SWITCHES = (*PRIVATE, SESSIONS)
PERSON, SESSION, HELPER = "person", "session", "helper"
CONTEXT = "records"
# A source's number is raised when what is read of it, or how it is cut, changes: its index is then made anew. 2: what was chosen on a card (1.395.0).
FORMATS = {RECORDS: 1, ANSWERS: 1, NOTES: 1, CHATS: 2}
CHOICE_FILE = "private-search.json"
TITLES = {RECORDS: "Design records, docs, changelogs and handoffs", ANSWERS: "Decision cards and your answers",
          NOTES: "Agents' notes for later sessions", CHATS: "Your past conversations with agents"}
BUILT_FROM = {RECORDS: "docs, rules, AGENTS.md, README.md and CHANGELOG.md in every repository on the games list, and the handoff queue",
              ANSWERS: "config/decisions.json as it is and as it was, and your answers", NOTES: "the notes agent programs keep on this PC",
              CHATS: "what you and the agent wrote in each session on this PC, and what you chose on question cards"}
OFF = {NOTES: "Switched off. Agents' notes are read only once you switch them on in D'thorga Companion's Settings.",
       CHATS: "Switched off. Your conversations are read only once you switch them on in D'thorga Companion's Settings."}
WHOSE = {session_records.PERSON: "You", session_records.PICKED: "Your pick on a card", session_records.AGENT: "The agent"}
NOT_SESSIONS = "Kept for the person: they have not let agent sessions search this. Ask them if it is needed; only they can switch it on."
NEVER_HELP = "Kept for the person: Help on a page never searches this."
NOT_FOR_AGENTS = ("private-search is the person's own: an agent session, or a program that answers one, asks record-search. That answers from design "
                  "records, changelogs, handoffs and decision cards, and from notes and conversations where the person let sessions search them.")
DOC_FOLDERS = ("docs", "rules")
DOC_NAMES = ("AGENTS.md", "README.md")
SKIP = changes.SKIP_FOLDERS | {"build", "vendor", "venv", "site-packages"}
MAX_FILE = 4 * 1024 * 1024
MAX_TEXT = 60_000               # of one section or message; what is past it is not searched, and the panel says it was cut
COMMIT_EVERY = 100              # files: what was read stays read when a long first build is stopped
AROUND = 100                    # the most entries shown on each side of a match
FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
MARKUP = re.compile(r"\*\*|`|^#{1,6}\s+|^\s*\|?[\s:|-]{5,}\|?\s*$", re.M)


# ---------------------------------------------------------------- what the person switched on

def choices(environ=None):
    """{"notes": False, "chats": False, "sessions": False}, as the person has them. A file that cannot be read switches nothing on."""
    try:
        told = json.loads((companion_data(environ) / CHOICE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        told = None
    return {name: isinstance(told, dict) and told.get(name) is True for name in SWITCHES}


def switch(name, on, cache, environ=None):
    """Keeps the person's choice; switching a source off deletes its index, every format's. (the choices as they are then, whether an index went)."""
    if name not in SWITCHES:
        raise search.SearchError(f"{name} is not one of the switches")
    now = {**choices(environ), name: bool(on)}
    folder = companion_data(environ)
    folder.mkdir(parents=True, exist_ok=True)
    # The choice first: a build that is at work looks at it again before it keeps anything more.
    atomic_write(folder / CHOICE_FILE, (json.dumps(now, indent=2) + "\n").encode("utf-8"))
    return now, name in PRIVATE and not on and _delete(name, cache)


def _delete(source, cache):
    cache, had = Path(cache), False
    if cache.is_dir():
        with derived.one_builder(cache / index_name(source), search.SearchError):
            for file in cache.glob(f"own-{source}.*.sqlite"):
                had = True
                engine.forget_index(file)
    return had


def asker(environ=None):
    """Who a command runs for, as its surroundings say: HELPER for a page's Help, SESSION for an agent's session or a program that answers one,
    else PERSON."""
    environ = os.environ if environ is None else environ
    if environ.get(agent_setup.SERVED) == agent_setup.HELP:
        return HELPER
    return SESSION if environ.get(agent_setup.SERVED) or agent_programs.current(environ) is not None else PERSON


# ---------------------------------------------------------------- cutting a text

def sections(text):
    """[(line, the heading, the headings above it, what stands under it)]: a Markdown text cut at its headings, those inside code left alone. What
    comes before the first heading is a section with none."""
    found, fence, trail = [], None, []
    line, heading, above, body = 1, "", [], []

    def close():
        words = "\n".join(body).strip()
        if heading or words:
            found.append((line, heading, list(above), words[:MAX_TEXT]))

    for at, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        mark = FENCE.match(raw)
        head = HEADING.match(raw) if fence is None and not mark else None
        if mark and fence is None:
            fence = mark.group(1)
        elif mark and mark.group(1).startswith(fence):
            fence = None
        if head:
            close()
            level = len(head.group(1))
            trail = [(depth, h) for depth, h in trail if depth < level]
            line, heading, above, body = at, plain(head.group(2)), [h for _, h in trail], []
            trail.append((level, heading))
        else:
            body.append(raw)
    close()
    return found


def plain(text):
    """A text without the marks Markdown draws with, as a list shows a piece of it."""
    return MARKUP.sub("", text or "")


# ---------------------------------------------------------------- one source, a file at a time

@dataclass
class Unit:
    """One thing a source reads: `stamp` says whether it changed, and `read(state)` gives (its entries, whether they are all of it, where it left off).
    Entries that are not all of it are added to those it has."""
    key: str
    stamp: str
    read: Callable


def _key(*names):
    """A unit's name: a mark made from what it is. A path, or what a file's name says its note is about, would else stand in a page's address."""
    return hashlib.sha256("\n".join(names).encode("utf-8", "replace")).hexdigest()[:20]


def _stamp(file):
    info = file.stat()
    return f"{info.st_size}:{info.st_mtime_ns}"


def repositories(environ=None):
    """[(name, folder, the game that lists it)] of the games list, and no other folder: a person's records are searched only where they listed them."""
    try:
        listed = games_list.entries(games_list.games_file(environ=environ))
    except games_list.GamesListError:
        return []
    found, names = [], set()
    for one in listed:
        if one.folder.is_dir():
            name = repository_name(one.folder)
            name = f"{one.folder.resolve().parent.name}/{name}" if name in names else name
            names.add(name)
            found.append((name, one.folder, one.game))
    return found


def _markdown(root):
    """Every doc of a repository as (its path there, the file): what lies in docs/ and rules/, and each AGENTS.md and README.md. Another repository
    inside it, its worktrees and what was fetched or built are left out."""
    stack = [(Path(root), "", False)]
    while stack:
        folder, inside, docs = stack.pop()
        try:
            held = sorted(os.scandir(folder), key=lambda e: e.name.lower())
        except OSError:
            continue
        for one in held:
            path = f"{inside}{one.name}"
            try:
                if one.is_dir(follow_symlinks=False):
                    if not one.name.startswith(".") and one.name not in SKIP and not (Path(one.path) / ".git").exists():
                        stack.append((Path(one.path), f"{path}/", docs or one.name in DOC_FOLDERS))
                elif one.name in DOC_NAMES or (docs and one.name.lower().endswith(".md") and one.name != changes.CHANGELOG):
                    if one.stat().st_size <= MAX_FILE:
                        yield path, Path(one.path)
            except OSError:
                continue


def _doc(name, root, game, path, file):
    def read(_):
        cut = sections(file.read_text(encoding="utf-8-sig", errors="replace"))
        title = next((heading for _, heading, above, _ in cut if heading and not above), "") or path
        kind = "Rules" if file.name == "AGENTS.md" or path.startswith("rules/") else "README" if file.name == "README.md" else "Design record or doc"
        # Its path is searched once, with its first section: in each, a word of the path would match all of them.
        return [Entry(name=heading, label=path if n == 0 else "", description=words, group=name, mods=(game or "",), kind=kind, spot=line,
                      target={"kind": "doc", "repository": name, "game": game, "path": path, "line": line, "title": title, "above": above[1:]})
                for n, (line, heading, above, words) in enumerate(cut)], True, None
    return Unit(_key("doc", name, path), _stamp(file), read)


def _changelog(name, root, game, path):
    def read(_):
        log = changes.read_listed(root, path)
        product = changes.product_name(log.title, path, root)
        # Counted from the oldest, so an entry keeps its place as newer ones are written above it.
        return [Entry(name=entry.lead or plain(entry.text)[:120], label=entry.version, description=entry.text[:MAX_TEXT], group=name,
                      mods=(game or "", product), kind="Changelog entry", spot=len(log.entries) - n,
                      target={"kind": "entry", "repository": name, "game": game, "changelog": path, "product": product, "version": entry.version,
                              "section": entry.section, "lead": entry.lead, "title": f"{product} {entry.version}"})
                for n, entry in enumerate(log.entries)], True, None
    return Unit(_key("changelog", name, path), _stamp(Path(root) / path), read)


def _handoff(file):
    def read(_):
        record = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or not isinstance(record.get("prompt"), str):
            return [], True, None
        taken = record.get("taken") if isinstance(record.get("taken"), dict) else {}
        name = str(record.get("name") or record.get("slice") or file.stem)
        return [Entry(name=name, label=str(record.get("slice") or ""), description=record["prompt"][:MAX_TEXT],
                      group=str(record.get("repository") or ""), kind="Handoff", spot=1,
                      target={"kind": "handoff", "id": file.stem, "title": name, "at": record.get("queued"), "taken": taken.get("time")})], True, None
    return Unit(_key("handoff", file.stem), _stamp(file), read)


def record_units(environ=None):
    for name, root, game in repositories(environ):
        for path, file in _markdown(root):
            yield from _sure(lambda: _doc(name, root, game, path, file))
        for path in changes.changelogs(root):
            yield from _sure(lambda: _changelog(name, root, game, path))
    for file in sorted(design_queue.folder(environ).glob("*.json")):
        yield from _sure(lambda: _handoff(file))


def _sure(make):
    """A unit, or nothing where its file went between the listing and the look."""
    try:
        return [make()]
    except OSError:
        return []


def _once(root, known):
    """(the commit read up to, {card id: the card as git last had it}), from every version of the decisions file since the commit `known` was read at.
    A version that does not read is passed over: its cards are in the versions before and after it too."""
    where = decisions.CONFIG.as_posix()
    head = changes.git(root, "rev-parse", "HEAD", check=False).strip()
    known = known if isinstance(known, dict) and known.get("at") else {}
    if not head or known.get("at") == head:
        return head or None, dict(known.get("cards") or {})
    follows = bool(known) and changes.git(root, "merge-base", known["at"], head, check=False).strip() == known["at"]
    cards = dict(known.get("cards") or {}) if follows else {}
    commits = changes.git(root, "log", "--reverse", "--format=%H", f"{known['at']}..{head}" if follows else head, "--", where, check=False).split()
    if not commits:
        return head, cards
    asked = "".join(f"{commit}:{where}\n" for commit in commits).encode()
    told = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), "cat-file", "--batch"], input=asked,
                          capture_output=True, timeout=changes.GIT_TIMEOUT, check=True).stdout
    at = 0
    while at < len(told):
        end = told.index(b"\n", at)
        said, at = told[at:end].split(), end + 1
        if len(said) != 3 or said[1] != b"blob":
            continue                                            # a commit that took the file away
        size = int(said[2])
        try:
            cards.update({card["id"]: card for card in decisions.parse_config(told[at:at + size].decode("utf-8", "replace"))})
        except decisions.DecisionError:
            pass
        at += size + 1
    return head, cards


def _answer(card, given):
    if given["option"] == decisions.OTHER:
        return given["words"]
    label = next((o["label"] for o in card.get("options") or () if o["id"] == given["option"]), given["option"])
    return f"{label}: {given['words']}" if given["words"] else label


def _card(name, card, given, standing):
    """One card; `given` is its own answer, or None."""
    options = card.get("options") or ()
    answer = _answer(card, given) if given else ""
    words = [f"Your answer: {answer}" if answer else "", card.get("context") or "",
             "\n".join(f"- {o['label']}{': ' + o['detail'] if o.get('detail') else ''}" for o in options)]
    if card.get("lean"):
        lean = next((o["label"] for o in options if o["id"] == card["lean"]), card["lean"])
        words.append(f"The agent's lean: {lean}. {card.get('why') or ''}".strip())
    return Entry(name=card["question"], label=answer, description="\n\n".join(filter(None, words))[:MAX_TEXT], group=name,
                 kind="Card, answered" if answer else "Card, waiting" if standing else "Card, taken off the list", spot=zlib.crc32(card["id"].encode()),
                 target={"kind": "card", "repository": name, "id": card["id"], "standing": standing, "title": card["question"],
                         "asked": card.get("asked") or None, "at": given["time"] if given else None, "from": card.get("from") or ""})


def _cards(name, root, given, raised):
    def read(state):
        try:
            at, cards = _once(root, state)
        except (changes.ChangesError, subprocess.SubprocessError):      # no git here: the cards that stand are still read
            at, cards = None, {}
        try:
            standing = {card["id"]: card for card in decisions.read_config(root)}
        except decisions.DecisionError:
            standing = {}
        asked = {r["id"]: {**r, "options": [dict(o) for o in decisions.RAISED_OPTIONS], "asked": r["time"][:10]}
                 for r in decisions.read_raised(raised).values()}
        answers, when = decisions.read_answers(given), decisions._raised_when(raised)
        entries = []
        for key, card in {**cards, **asked, **standing}.items():
            own = answers.get(key)
            if own and decisions._not_its_answer({**card, "asked": card.get("asked") or ""}, own, when):
                own = None
            entries.append(_card(name, card, own, key in standing or key in asked))
        for key in answers.keys() - cards.keys() - asked.keys() - standing.keys():      # no card of that id is known: its answer still is
            entries.append(_card(name, {"id": key, "question": key}, answers[key], False))
        return entries, True, {"at": at, "cards": cards} if at else None
    return read


def answer_units(environ=None):
    """One unit for each repository that has a decisions file, an answer or a question raised."""
    for name, root, _ in repositories(environ):
        given, raised = decisions.answers_file(root, environ), decisions.raised_file(root, environ)
        present = [file for file in (Path(root) / decisions.CONFIG, given, raised) if file.is_file()]
        if not present:
            continue
        try:
            head = changes.git(root, "rev-parse", "HEAD", check=False).strip()
        except changes.ChangesError:
            head = ""
        yield from _sure(lambda: Unit(_key("answers", name), "|".join([head, *(f"{f.name}:{_stamp(f)}" for f in present)]), _cards(name, root, given, raised)))


def _slug(path):
    """A folder's path as Claude Code writes it into one name: what is not a letter or a digit becomes a dash."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path)).casefold()


def _project_of(folder, known):
    """A project's name from the folder an agent program names after its path: the repository it is, or whose worktree it is, else its own spelling."""
    slug = folder.casefold()
    fits = [(len(written), name) for written, name in known if slug == written or slug.startswith(f"{written}-")]
    return max(fits)[1] if fits else folder


def _note(program, file, project):
    def read(_):
        text, front = file.read_text(encoding="utf-8-sig", errors="replace"), {}
        above = 0                                               # lines, so a place in the file is still a place in the file
        if text.startswith("---\n") and "\n---" in text[4:]:
            top, rest = text[4:].split("\n---", 1)
            above, text = text.count("\n") - rest.count("\n"), rest
            front = {key: value.strip("\"' ") for key, value in re.findall(r"^(name|description):\s*(.+?)\s*$", top, re.M)}
        title = front.get("name") or re.sub(r"[-_]+", " ", file.stem)
        when = datetime.fromtimestamp(file.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        cut = sections(text) or [(1, "", [], "")]
        return [Entry(name=heading or (title if n == 0 else ""), label=title if n == 0 and heading else "",
                      description="\n\n".join(filter(None, [front.get("description") if n == 0 else "", words])), group=project, kind="Note",
                      spot=line + above, target={"kind": "note", "program": program, "title": title, "at": when, "line": line + above})
                for n, (line, heading, _, words) in enumerate(cut)], True, None
    return read


def note_units(environ=None):
    known = [(_slug(root.resolve()), name) for name, root, _ in repositories(environ)]
    for program, folder, file in agent_programs.note_files(environ):
        inside = file.relative_to(folder).parts
        project = _project_of(inside[1], known) if len(inside) > 2 else ""
        yield from _sure(lambda: Unit(_key("note", program, *inside), _stamp(file), _note(program, file, project)))


def _project_at(cwd, known):
    """The project a session worked in: the repository its folder lies in, the longest that fits, else that folder's own name."""
    if not cwd:
        return ""
    here = str(cwd).replace("\\", "/").rstrip("/")
    fits = [(len(root), name) for root, name in known if f"{here.casefold()}/".startswith(f"{root}/")]
    if fits:
        return max(fits)[1]
    home = str(Path.home()).replace("\\", "/").casefold()
    return "~" if here.casefold() == home else here.split("/.claude/worktrees/")[0].rsplit("/", 1)[-1]


def _chat(program, identity, file, known):
    """A session is read on from where the last reading ended. Its name and project stand in every row, so a new name has it read from the start."""
    def read(state):
        left = state if isinstance(state, dict) and state.get("read", 0) <= file.stat().st_size else {}
        told = session_records.talk(program, file, left.get("read", 0))
        given, own = told["given"] or left.get("given"), told["name"] or left.get("name")
        title, project = given or own or "", left.get("project") or _project_at(told["cwd"], known)
        if left and (title, project) != (left.get("given") or left.get("name") or "", left.get("project") or ""):
            left, told = {}, session_records.talk(program, file, 0)
        said = told["said"]
        began = left.get("began") or (said[0][1] if said else None)
        target = {"kind": "chat", "program": program, "session": identity, "title": title, "began": began}
        entries = [Entry(name="", description=words[:MAX_TEXT], group=project, kind=WHOSE[whose], spot=spot + 1,
                         target={**target, "at": when, "who": session_records.AGENT if whose == session_records.AGENT else session_records.PERSON,
                                 **({"picked": True} if whose == session_records.PICKED else {})}) for spot, when, whose, words in said]
        if not left and said:
            entries.insert(0, Entry(name=title, group=project, kind="Session", spot=0, target={**target, "at": began}))
        return entries, not left, {"read": told["read"], "name": own, "given": given, "project": project, "began": began}
    return read


def chat_units(environ=None):
    known = [(str(root.resolve()).replace("\\", "/").rstrip("/").casefold(), name) for name, root, _ in repositories(environ)]
    for program, identity, file in session_records.talks(environ):
        yield from _sure(lambda: Unit(_key("chat", program, identity), _stamp(file), _chat(program, identity, file, known)))


UNITS = {RECORDS: record_units, ANSWERS: answer_units, NOTES: note_units, CHATS: chat_units}


# ---------------------------------------------------------------- the sources, and keeping their indexes

def index_name(source):
    return derived.shared_name(f"own-{source}", f"{search.INDEX_FORMAT}-{FORMATS[source]}")


def _closed(source, on, who):
    """Why whoever asks may not look at a source now, or ""."""
    if source not in PRIVATE:
        return ""
    if who == HELPER:
        return NEVER_HELP
    if who == SESSION and not on[SESSIONS]:
        return NOT_SESSIONS
    return "" if on[source] else OFF[source]


def sources(who=PERSON, environ=None):
    """The four sources as `search` asks them, those closed to whoever asks said so in words. The switches are read at each call."""
    on = choices(environ)
    found = []
    for source in SOURCE_IDS:
        why = _closed(source, on, who)
        found.append(Source(source, TITLES[source], BUILT_FROM[source], context=CONTEXT, index=index_name(source), plain=plain, off=bool(why), missing=why))
    return found


def refresh(source, cache, environ=None, rebuild=False, progress=None, now=None):
    """Brings one source's index up to date, reading only what changed: {"state", "entries", "read", "gone", "seconds", "builtAt"}. Raises Missing for one
    that is closed."""
    if source.missing:
        raise Missing(source.missing)
    progress, redact = progress or (lambda *a, **k: None), home_redactor()
    target = Path(cache) / source.index
    target.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    with derived.one_builder(target, search.SearchError):
        if rebuild:
            engine.forget_index(target)
        began = (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
        with engine.Writer(target) as index:
            had, read = index.units(), 0
            units = list(UNITS[source.id](environ))
            waiting = [unit for unit in units if had.get(unit.key, ("",))[0] != unit.stamp]
            for step, unit in enumerate(waiting, 1):
                if step % 10 == 1:
                    progress(f"Reading: {source.title}", step, len(waiting))
                try:
                    entries, whole, left = unit.read(had.get(unit.key, (None, None))[1])
                except (OSError, ValueError, TypeError, KeyError, AttributeError):
                    continue                                    # a file nobody can read now: it is tried again next time
                for entry in entries:                           # before it is indexed, so a mark on a word still stands on it when shown
                    entry.name, entry.description = redact(entry.name), redact(entry.description)
                if whole:
                    index.replace(unit.key, entries)
                else:
                    index.add(entries, unit.key)
                index.keep(unit.key, unit.stamp, left)
                read += 1
                if not read % COMMIT_EVERY:
                    _still_on(source, environ)
                    index.commit()
            gone = had.keys() - {unit.key for unit in units}
            for key in gone:
                index.forget(key)
            _still_on(source, environ)
            entries = index.entries()
            index.finish({"index_format": search.INDEX_FORMAT, "kit_version": __version__, "source": source.id, "title": source.title,
                          "entries": entries, "units": len(units), "built_at": began, "built_seconds": f"{time.monotonic() - started:.2f}"})
    return {"state": "built" if read or gone else "reused", "entries": entries, "read": read, "gone": len(gone), "builtAt": began,
            "seconds": round(time.monotonic() - started, 2)}


def _still_on(source, environ):
    """A build stops where the person switched its source off meanwhile, and keeps nothing it had not kept before."""
    if source.id in PRIVATE and not choices(environ)[source.id]:
        raise Missing(OFF[source.id])


def state(source, cache):
    """Whether a source can be read, and how old its index is. Whether files changed since is for `refresh` to find, which costs the same."""
    found = {"id": source.id, "title": source.title, "builtFrom": source.built_from, "context": source.context, "private": source.id in PRIVATE,
             "off": source.off}
    if source.missing:
        return {**found, "available": False, "reason": source.missing, "built": False}
    told = engine.meta(Path(cache) / source.index)
    return {**found, "available": True, "built": bool(told), "entries": int(told.get("entries") or 0), "builtAt": told.get("built_at")}


def open_at(source, cache, unit, spot, before=2, after=4):
    """A match with what stands around it, from the index alone: {"found", "title", "group", "kind", "target", "items": [{"spot", "name", "text", "target",
    "kind", "here"}], "before", "after"}, the last two how many more there are on each side."""
    if not (0 <= before <= AROUND and 0 <= after <= AROUND):
        raise search.SearchError(f"at most {AROUND} are shown on each side")
    none = {"found": False, "source": source.id, "items": [], "before": 0, "after": 0}
    target = Path(cache) / source.index
    if source.missing or not engine.meta(target):
        return none
    with engine.Reader(target) as index:
        found = index.around(unit, spot, before, after)
    if found is None:
        return none
    first, one, then, (earlier, later) = found

    def item(row, here=False):
        return {"spot": row["spot"], "name": row["name"], "text": row["description"], "label": row["label"], "kind": row["kind"], "here": here,
                "cut": len(row["description"]) >= MAX_TEXT, "target": json.loads(row["target"])}

    told = json.loads(one["target"])
    return {"found": True, "source": source.id, "unit": unit, "spot": one["spot"], "title": told.get("title") or one["name"], "group": one["grp"],
            "kind": one["kind"], "target": told, "items": [*map(item, first), item(one, True), *map(item, then)],
            "before": earlier - len(first), "after": later - len(then)}
