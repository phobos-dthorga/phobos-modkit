"""design-progress queue-add, queue-list, queue-take and queue-brief: the handoff queue (1.295.0).

phobos-rimworld's slice ho-s4, piece ho-s4.1, row HO7 of its docs/development/design-handoffs.md (the owner's answer to card
ho-delivery, 19 Dec 2026, "Copy and a queue"; their go of 20 Dec 2026). A handoff can be saved as well as copied, so it waits for a
session even while none is open: D'thorga Companion's Hand off button saves one through `queue-add` (piece ho-s4.2), the
session-start hook lists those not taken (`queue-brief --session-start`, as `screen-notes brief` does), and a session that takes
one marks it taken, saying who and when, so the page can show who has it.

The queue lives in the Companion's own folder (`handoffs`), one JSON file per handoff; PHOBOS_HANDOFFS names another folder, for
tests. It is not a setting: the Companion and the kit must agree on it. **The prompt is the handoff's**: `queue-add` runs
design_progress.handoff through the same reader and saves the Markdown `handoff ID` prints. Nothing is ever deleted: taking one
rewrites its file whole, through a `.partial` file moved over it. docs/design-progress.md, "The handoff queue", holds the format.

The editor add-ons read the same queue through the language server (1.306.0, slice ho-s6, HO9): `listed` is what `queue-list` and
the server both answer, `to_give` the prompt with its first line, and `record_places` where a slice's rows are in its record.

**A handoff in somebody's own words** (1.382.0; phobos-companion's docs/starting-and-speaking.md, CC38) needs no design list: `queue-write` saves
a name, a project's folder and the words, as format 2, which an older kit lists as unread. D'thorga Companion's Sessions page opens a handoff in
an editor, and notes that (`queue-opened`): opened is not taken. handoff_page.py answers that page.

**Which session wrote it, and which took it** (1.388.0; phobos-companion's docs/what-next.md, slice cc-s26): `queuedSession` and `taken.session`,
each as agent_programs keeps a session, only where the command ran inside one. session_family.py joins sessions by them. An older kit passes
over `queuedSession`, and leaves it out of a file it writes again.

**Several slices, one handoff** (1.393.0; phobos-companion's docs/what-next.md, CC73, slice cc-s28): `queue-add ID ID ...` joins their prompts in the
order given, each slice with a commit of its own. `slice` is the first and `slices` the rest, which an older kit passes over. **`prepared` marks one
that next_work.prepare put there with nobody's press**: a press on the same slices takes its place, and prepare may take it back until it is opened.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re

from . import agent_programs, agent_setup
from .files import atomic_write
from .paths import companion_data
from .report import Bullets, Report, Table

FOLDER_NAME = "handoffs"
VARIABLE = "PHOBOS_HANDOFFS"
FORMAT, OWN_FORMAT = 1, 2
BUILD, PLAN = "build", "plan"
MODES = (BUILD, PLAN)
COMPANION = "D'thorga Companion"
# A handoff's id: the local time it was queued, `-N` when two land in one second, then the slice's ID.
HANDOFF_ID = re.compile(r"^(?P<time>[0-9]{8}-[0-9]{6})(?:-(?P<n>[1-9][0-9]{0,2}))?-(?P<slice>[a-z][a-z0-9-]*-s[1-9][0-9]*)$")
OWN_ID = re.compile(r"^[0-9]{8}-[0-9]{6}(-[1-9][0-9]{0,2})?-own$")
FIELDS = ("format", "id", "repository", "listRepository", "project", "slice", "name", "mode", "stops", "prompt", "queued", "queuedBy",
          "taken")
LIST = "listRepository"     # since 1.312.0 (HO10): the repository whose list holds the slice; a file without it, its `repository`
# Only where there is something to say: the project's folder (own words), when an editor last opened it, and that nobody needs it any more.
MAYBE = ("root", "opened", "notNeeded", "queuedSession", "slices", "prepared")
MAX_BY = 200
MAX_NAME, MAX_WORDS = 120, 60000
NOBODY = "nobody: it was not needed"
MAX_TOGETHER = 6            # slices in one handoff: an agent's choice, as a session given more forgets the first by the last
FROM_PERSON = "From the person, first:"
OPENS_IN = ("handoffOpensIn", "PHOBOS_HANDOFF_OPENS_IN")
PROJECT, FRONT, BOTH = "project", "front", "both"
OPENS_IN_CHOICES = ((PROJECT, "Its project's own window, opened or brought to the front first"),
                    (FRONT, "The window that is in front already"), (BOTH, "Two buttons, so I choose each time"))
ROW_RANGE = re.compile(r"^(?P<letters>[A-Za-z]+)(?P<first>[0-9]{1,4})-(?P=letters)(?P<last>[0-9]{1,4})$")    # LC7-LC14
MAX_RANGE = 200


class QueueError(ValueError):
    """A request the queue refuses, with the reason in words; `existing` names an untaken handoff of the same slice."""

    def __init__(self, words, existing=None):
        super().__init__(words)
        self.existing = existing


def folder(environ=None):
    """Where the queue is: PHOBOS_HANDOFFS, else `handoffs` in D'thorga Companion's own folder."""
    environ = os.environ if environ is None else environ
    named = environ.get(VARIABLE)
    return Path(named) if named else companion_data(environ) / FOLDER_NAME


def _utc(now=None):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")


def own(record):
    """Whether a handoff is in somebody's own words, with no slice of a design list."""
    return record.get("format") == OWN_FORMAT


def slices_of(record):
    """The ID of every slice a handoff is for, in the order they are built; none for one in somebody's own words."""
    return [] if own(record) else [record["slice"], *record.get("slices", [])]


def called(record):
    """A handoff in a few words: its slices and name, or its name alone."""
    return record["name"] if own(record) else f"{', '.join(slices_of(record))}: {record['name']}"


def _problem(record, name):
    """Why a file is not a handoff this reader takes, or None."""
    if not isinstance(record, dict):
        return "not a JSON object"
    if record.get("format") not in (FORMAT, OWN_FORMAT):
        return f"format {record.get('format')!r}, not {FORMAT} or {OWN_FORMAT}"
    missing = [f for f in FIELDS if f not in record and f != LIST]
    if missing:
        return "no " + ", ".join(missing)
    if record["id"] != name or not (OWN_ID if own(record) else HANDOFF_ID).match(name):
        return f"its id {record['id']!r} is not its file's name"
    if record["mode"] not in MODES:
        return f"mode {record['mode']!r}, not build or plan"
    for key in ("repository", "project", "slice", "name", "prompt", "queued", "queuedBy"):
        if not isinstance(record[key], str):
            return f"{key} is not text"
    if not isinstance(record.get(LIST, ""), str):
        return f"{LIST} is not text"
    if not isinstance(record.get("slices", []), list) or not all(isinstance(s, str) for s in record.get("slices", [])):
        return "slices is not a list of text"
    if not isinstance(record["stops"], list) or not all(isinstance(s, str) for s in record["stops"]):
        return "stops is not a list of text"
    taken = record["taken"]
    if taken is not None and not (isinstance(taken, dict) and isinstance(taken.get("by"), str)
                                  and isinstance(taken.get("time"), str)):
        return "taken is neither null nor {by, time}"
    if own(record) and not isinstance(record.get("root"), str):
        return "no root, the folder of its project"
    return None


def read_all(where):
    """(every handoff in the folder, newest first; the files it could not read, each with why)."""
    found, unread = [], []
    if not where.is_dir():
        return found, unread
    for child in sorted(where.glob("*.json")):
        name = child.name[:-len(".json")]
        try:
            record = json.loads(child.read_text(encoding="utf-8"))
        except (OSError, ValueError) as broken:
            unread.append({"file": child.name, "why": f"not JSON ({broken.__class__.__name__})"})
            continue
        why = _problem(record, name)
        if why:
            unread.append({"file": child.name, "why": why})
            continue
        found.append({k: record["repository"] if k == LIST and not record.get(k) else record[k] for k in FIELDS}
                     | {k: record[k] for k in MAYBE if record.get(k)})
    return sorted(found, key=lambda h: (h["queued"], h["id"]), reverse=True), unread


def _write(where, record):
    atomic_write(where / f"{record['id']}.json", (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def _new_id(where, slice_id, local):
    stamp = local.strftime("%Y%m%d-%H%M%S")
    for n in range(1, 1000):
        candidate = f"{stamp}-{slice_id}" if n == 1 else f"{stamp}-{n}-{slice_id}"
        if not (where / f"{candidate}.json").exists():
            return candidate
    raise QueueError(f"a thousand handoffs of {slice_id} in one second: refused")


def _from(record, session):
    """The record, with the session its command ran in where there was one."""
    return {**record, "queuedSession": session} if session else record


def _room(words):
    if len(words) > MAX_WORDS:
        raise QueueError(f"it has {len(words)} letters, and there is room for {MAX_WORDS}: write the rest in a file, and name that file")


def _together(parts):
    """One prompt for several slices: what the session is asked, then each slice's own, whole."""
    named = [f"{n}. {data['slice']['id']}: {data['slice']['name']}" for n, (data, _) in enumerate(parts, 1)]
    return "\n".join([f"# One handoff for {len(parts)} slices, built one after another", "", "This session builds all of these, in this order:", "", *named, "",
                      "**Each slice keeps a commit of its own**, with its own checks, its own changelog entry and its own mark in the design list. Finish one before you "
                      "begin the next. Where one cannot be finished, say so and leave it: the others stand without it.", "",
                      *(line for n, (_, prompt) in enumerate(parts, 1) for line in ("---", "", f"The handoff of slice {n} of {len(parts)}:", "", prompt.rstrip(), ""))])


def _one_place(parts):
    """Refuses slices that one session could not build as they stand."""
    ids = [data["slice"]["id"] for data, _ in parts]
    if len(set(ids)) != len(ids):
        raise QueueError("the same slice is named twice")
    if len(parts) > MAX_TOGETHER:
        raise QueueError(f"{len(parts)} slices in one handoff, and there is room for {MAX_TOGETHER}")
    for data, _ in parts if len(parts) > 1 else ():
        if data["mode"] == PLAN:
            raise QueueError(f"{data['slice']['id']} has no go to be built, so it is not joined with others")
        if data["repository"] != parts[0][0]["repository"]:
            raise QueueError(f"{ids[0]} is built in {parts[0][0]['repository']} and {data['slice']['id']} in {data['repository']}: one session works in one of them")


def add(where, parts, by=None, now=None, session=None, words="", name=None, prepared=False):
    """Queues one handoff for the slices of <parts>, each `design_progress.handoff`'s data and its rendered prompt, in the order they are built. The
    person's own <words> come first in it, whole (1.391.0). Refuses a built slice, and a slice with an untaken handoff already (QueueError.existing
    names it), unless that one was <prepared> by itself and nobody opened it: then this takes its place. Returns the record as saved."""
    for data, _ in parts:
        if data["mode"] == "built":
            raise QueueError(f"{data['slice']['id']} is already built: nothing to hand off")
    _one_place(parts)
    data, prompt = parts[0]
    ids, repository = [d["slice"]["id"] for d, _ in parts], data["repository"]
    listed_in = data.get(LIST) or repository
    replaced = []
    for h in read_all(where)[0]:
        same = [i for i in ids if i in slices_of(h)] if h["repository"] == repository and h[LIST] == listed_in and h["taken"] is None else []
        if same and h.get("prepared") and not h.get("opened") and not prepared:
            replaced.append(h)
        elif same:
            raise QueueError(f"{same[0]} is queued already, not taken: {h['id']}, by {h['queuedBy']}", existing=h["id"])
    words = str(words or "").replace("\r\n", "\n").strip()
    _room(words)
    if len(parts) > 1:
        prompt = _together(parts)
    if words:
        prompt = f"{FROM_PERSON}\n\n{words}\n\n{prompt}"
    by = (by or COMPANION).strip()[:MAX_BY] or COMPANION
    now = now or datetime.now(timezone.utc)
    first = (data["slice"].get("handed") or data["slice"])["name"]
    more = len(parts) - 1
    record = {"format": FORMAT, "id": _new_id(where, ids[0], now.astimezone()), "repository": repository,
              LIST: listed_in, "project": data["project"]["id"], "slice": ids[0],
              "name": " ".join(str(name or "").split())[:MAX_NAME] or (f"{first}, and {more} more" if more else first),
              "mode": PLAN if data["mode"] == PLAN else BUILD, "stops": [s for d, _ in parts for s in d["stops"]], "prompt": prompt,
              "queued": _utc(now), "queuedBy": by, "taken": None, **({"slices": ids[1:]} if more else {}), **({"prepared": True} if prepared else {})}
    record = _from(record, session)
    _write(where, record)
    for h in replaced:
        not_needed(where, h["id"], now)
    return record


def write_own(where, root, name, words, by=None, now=None, session=None):
    """Queues one in somebody's own <words>, for the project in the folder <root>. Returns the record as saved."""
    root, name, words = Path(root).resolve(), " ".join(str(name or "").split()), str(words or "").replace("\r\n", "\n").strip()
    if not root.is_dir():
        raise QueueError(f"{root} is not a folder on this PC")
    if not name or not words:
        raise QueueError("it needs a name" if not name else "it needs words: what the session should do")
    if len(name) > MAX_NAME:
        raise QueueError(f"its name has {len(name)} letters, and there is room for {MAX_NAME}")
    _room(words)
    now = now or datetime.now(timezone.utc)
    record = {"format": OWN_FORMAT, "id": _new_id(where, "own", now.astimezone()), "repository": root.name, LIST: root.name, "project": "", "slice": "",
              "name": name, "mode": BUILD, "stops": [], "prompt": words + "\n", "queued": _utc(now), "queuedBy": (by or COMPANION).strip()[:MAX_BY] or COMPANION,
              "taken": None, "root": str(root)}
    record = _from(record, session)
    _write(where, record)
    return record


def _waiting(where, wanted):
    """The handoff of this ID that nobody has taken; it is refused with who has it."""
    record = next((h for h in read_all(where)[0] if h["id"] == wanted), None)
    if record is None:
        raise QueueError(f"no queued handoff is {wanted}")
    if record["taken"] is not None:
        raise QueueError(f"{wanted} is taken already, by {record['taken']['by']}")
    return record


def opened(where, wanted, now=None):
    """Notes that an editor opened it, its words in a session's box. Nobody has it yet: whoever does says so with queue-take."""
    record = {**_waiting(where, wanted), "opened": {"time": _utc(now)}}
    _write(where, record)
    return record


def not_needed(where, wanted, now=None):
    """Marks one as needed no more. Nothing is deleted, and an older kit reads it as taken by nobody."""
    record = {**_waiting(where, wanted), "taken": {"by": NOBODY, "time": _utc(now)}, "notNeeded": True}
    _write(where, record)
    return record


def take(where, wanted, by, force=False, now=None, session=None):
    """Marks one handoff taken by <by>: <wanted> is its id, or a slice's ID for its newest untaken one. Refuses one taken already
    unless <force>. Returns the record as it now reads."""
    by = (by or "").strip()
    if not by:
        raise QueueError("say who takes it (--by, the session's name)")
    found, _ = read_all(where)
    record = next((h for h in found if h["id"] == wanted), None)
    if record is None:
        record = next((h for h in found if wanted in slices_of(h) and h["taken"] is None), None)
        if record is None:
            taken = next((h for h in found if wanted in slices_of(h)), None)
            if taken is None:
                raise QueueError(f"no queued handoff is {wanted}, by its id or its slice")
            if not force:
                raise QueueError(f"{wanted}'s handoff {taken['id']} is taken already, by {taken['taken']['by']}")
            record = taken
    if record["taken"] is not None and not force:
        raise QueueError(f"{record['id']} is taken already, by {record['taken']['by']} at {record['taken']['time']}")
    record = {**{k: v for k, v in record.items() if k != "notNeeded"}, "taken": {"by": by[:MAX_BY], "time": _utc(now), **({"session": session} if session else {})}}
    _write(where, record)
    return record


def listed(where, found, unread, every=True):
    """The queue as data, for `queue-list --json` and the editors' `dthorga/handoffs`: the folder, how many are not taken, the
    handoffs newest first (the taken ones too when <every>), and the files that could not be read."""
    return {"folder": str(where), "open": sum(1 for h in found if h["taken"] is None),
            "handoffs": found if every else [h for h in found if h["taken"] is None], "unread": unread}


def to_give(record):
    """A handoff's prompt as an editor gives it to a session: one first line telling the session to take it, then the prompt (the
    owner's card ho-ide-copy-takes, 20 Dec 2026: the session that gets it marks it taken, so a copy never pasted stays open)."""
    return f"{_first(record)}\n\n{record['prompt'].rstrip()}\n\n{_last()}"


def _first(record):
    return (f"Before anything else, take this handoff: run `{agent_setup.typed()} design-progress queue-take {record['id']} --by "
            f"\"<your session's name>\"` (in PowerShell, with & in front). If it says another has taken it, stop and say so.")


def _last():
    """What a session is told of unlisted ideas (phobos-companion's docs/what-next.md, CC77)."""
    return (f"As you end: if you saw something worth doing that no design list holds, leave it for the person, one at most: `{agent_setup.typed()} ideas leave --by "
            f"\"<your session's name>\"`, with the idea in a sentence on standard input's first line and why under it. Do not start it. Where you saw none, leave none.")


def to_give_short(record):
    """The same in two lines, for a way in that has no room for the whole: taking it prints the rest."""
    return f"{_first(record)}\nIt then prints the whole handoff, \"{called(record)}\": read that to its end, and do what it says."


def each_row(named):
    """The rows a slice's `rows` entry stands for: LC7-LC14 is LC7 to LC14, anything else itself."""
    found = ROW_RANGE.match(named)
    if not found or not 0 <= int(found["last"]) - int(found["first"]) < MAX_RANGE:
        return [named]
    return [f"{found['letters']}{n}" for n in range(int(found["first"]), int(found["last"]) + 1)]


def row_place(lines, row):
    """(how well, the line's index from 0, the column) of a design row such as HO7 in a record's lines, or None: its own heading
    (0), else a line that begins with it, as a table's row or a list's point does (1), else the first line naming it (2)."""
    named = re.compile(rf"(?<![\w-]){re.escape(row)}(?![\w-]|\.\d)")
    best = None
    for index, line in enumerate(lines):
        found = named.search(line)
        if not found:
            continue
        before = line[:found.start()]
        if re.fullmatch(r"\s{0,3}#{1,6}\s+[\W_]*", before):
            return 0, index, found.start()
        rank = 1 if re.fullmatch(r"[\W_]*", before) else 2
        if best is None or rank < best[0]:
            best = rank, index, found.start()
    return best


def record_places(where, wanted, environ=None):
    """Where a queued handoff's slice is written down: {"repository", "root", "slice", "records": [paths that are there],
    "places": [{"row", "record", "line" (from 0), "column", "text"}] in the rows' order, "missing": [what was not found]}. The
    records and rows are read from the slice's list as it is now, never from the handoff, in the repository that holds the list (its
    `listRepository`, not where the slice is built) as the games list names it. Raises QueueError with the reason in words."""
    from . import design_progress, games_list
    found, _ = read_all(where)
    record = next((h for h in found if h["id"] == wanted), None)
    if record is None:
        raise QueueError(f"no queued handoff is {wanted}")
    if own(record):
        raise QueueError("it is in somebody's own words, so no design record holds it")
    name = record[LIST]
    try:
        root = next((e.folder for e in games_list.entries(games_list.games_file(environ=environ))
                     if e.name.casefold() == name.casefold()), None)
    except games_list.GamesListError as refused:
        raise QueueError(str(refused)) from None
    if root is None or not root.is_dir():
        raise QueueError(f"{name} is not on D'thorga Companion's games list, or its folder is not there")
    try:
        projects = design_progress.load(root, environ)
    except (ValueError, OSError) as refused:
        raise QueueError(f"{name}'s design lists could not be read: {refused}") from None
    held = {s["id"]: (p, s) for p in projects for s in p["slices"]}
    found = [held[i] for i in slices_of(record) if i in held]
    if not found:
        raise QueueError(f"no design list in {name} holds {record['slice']} now")
    rows = list(dict.fromkeys(r for _, one in found for r in [*one["rows"], *(r for piece in one["pieces"] for r in piece["rows"])]))
    texts, missing = {}, []
    for path in dict.fromkeys(path for project, _ in found for path in project["records"]):
        file = (root / path).resolve()
        try:
            if not file.is_relative_to(root.resolve()):
                raise OSError("outside the repository")
            texts[path] = file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            missing.append(path)
    if not texts:
        raise QueueError(f"{record['slice']}'s record is not there: " + (", ".join(missing) or "its list names none"))
    places, placed = [], set()
    for named in rows:
        each = each_row(named)
        for row in each:
            spots = [(*spot, path) for path, lines in texts.items() if (spot := row_place(lines, row))]
            if spots and row not in placed:
                placed.add(row)
                _rank, line, column, path = min(spots, key=lambda s: s[0])      # the first record, when two do as well
                places.append({"row": row, "record": path, "line": line, "column": column,
                               "text": texts[path][line].strip()[:160]})
        if not placed.intersection(each):
            missing.append(named)
    return {"repository": name, "root": str(root), "slice": record["slice"], "records": list(texts), "places": places,
            "missing": missing}


def for_repositories(found, names):
    """The handoffs of the repositories named (by folder name, case ignored); every one when none is named."""
    if not names:
        return found
    wanted = {n.casefold() for n in names}
    return [h for h in found if h["repository"].casefold() in wanted]


def session_start(found, start, environ=None):
    """What the start-up hook tells a session opened in <start>, as `screen-notes brief --session-start` reads the folder:
    `(handoffs, repository)`. Inside a repository on the games list (a worktree or subfolder too), that repository's; under the
    list's root but in no listed repository, every one (repository None); anywhere else, or with no list to read, none."""
    from . import games_list
    from .screen_notes import _within
    try:
        path = games_list.games_file(None, environ)
        listed, top = games_list.entries(path), games_list.root(path)
    except games_list.GamesListError:
        listed, top = [], None                      # no list: a handoff in somebody's own words names its own folder
    mine = max((e for e in listed if _within(start, e.folder)), key=lambda e: len(str(e.folder)), default=None)
    if mine is None:
        if top is not None and _within(start, top):
            return found, None
        start = Path(start).resolve()               # as write_own keeps it: through a link, and past Windows' short names
        here = [h for h in found if h.get("root") and _within(start, Path(h["root"]))]
        return here, here[0]["repository"] if here else None
    return for_repositories(found, [mine.name]), mine.name


def _taken_words(h):
    return f"{h['taken']['by']}, {h['taken']['time']}" if h["taken"] else f"opened {h['opened']['time']}, not taken" if h.get("opened") else "not taken"


def list_report(found, unread, every):
    open_count = sum(1 for h in found if h["taken"] is None)
    shown = found if every else [h for h in found if h["taken"] is None]
    rep = Report(f"Handoff queue: {open_count} not taken" + (f", {len(found) - open_count} taken" if every else ""))
    if shown:
        rep.section("Handoffs", Table(["Handoff", "Repository", "Slice", "Mode", "Queued", "By", "Taken"], [
            [h["id"], h["repository"], called(h), "own words" if own(h) else h["mode"] + (" (with waits)" if h["stops"] else ""),
             h["queued"], h["queuedBy"], _taken_words(h)] for h in shown]))
        rep.section("Taking one", Bullets([
            "design-progress queue-take ID --by \"<your session's name>\" marks it yours; ID may be the slice's ID",
            "Its prompt is under `prompt` in queue-list --json, or in its file: follow it, claims included"]))
    else:
        rep.section("Handoffs", Bullets(["Nothing queued."]))
    if unread:
        rep.section("Files not read", Bullets([f"{u['file']}: {u['why']}" for u in unread]))
    return rep


def brief_report(found, repository):
    """A few lines for a session's start, or None when nothing is queued for it."""
    if not found:
        return None
    where = f"for {repository}" if repository else "across the owner's repositories"
    rep = Report(f"Handoffs: {len(found)} queued {where}, not taken yet")
    rep.section("Queued", Table(["Handoff", "Repository", "Slice", "Mode", "Queued"], [
        [h["id"], h["repository"], called(h), "own words" if own(h) else h["mode"] + (" (with waits)" if h["stops"] else ""), h["queued"]]
        for h in found]))
    rep.section("What to do", Bullets([
        "Mention them to the owner; take one only when the owner says so (\"take handoff ho-s4\")",
        "Taking: design-progress queue-take ID --by \"<your session's name>\", then follow its prompt (queue-list --json)"]))
    return rep


CHANGES = {"queue-write": "Not written", "queue-opened": "Not noted", "queue-not-needed": "Not marked"}


def _change(args, where, words, session):
    """(the record, the report's title) of queue-write, queue-opened and queue-not-needed."""
    if args.report == "queue-write":
        record = write_own(where, args.root, args.name, words(), args.by, session=session)
        return record, f"Written: {record['id']}, for {record['repository']}"
    record = opened(where, args.id) if args.report == "queue-opened" else not_needed(where, args.id)
    return record, f"{'Noted as opened' if args.report == 'queue-opened' else 'Marked as not needed'}: {record['id']}"


def run(args, write, environ, prompt_of, words=None):
    """design_progress.main's part for the queue's reports. <write>(report, data) prints; <prompt_of>(roots, slice_id) gives
    (handoff data, its Markdown) or raises design_progress.DesignError; <words>() what stands on standard input. Returns the exit code."""
    where, session = folder(environ), agent_programs.current(environ)
    if args.report in CHANGES:
        try:
            record, title = _change(args, where, words, session)
        except (QueueError, OSError, UnicodeDecodeError) as refused:
            write(Report(f"{CHANGES[args.report]}: {refused}"), {"ok": False, "refusal": str(refused)})
            return 1
        write(Report(title, [f"{called(record)}."]), {"ok": True, "handoff": record})
        return 0
    if args.report in ("queue-page", "queue-beside"):
        from . import handoff_page
        data = handoff_page.page(where, environ) if args.report == "queue-page" else handoff_page.beside(where, environ)
        write(handoff_page.report(data) if args.report == "queue-page" else handoff_page.beside_report(data), data)
        return 0
    if args.report == "queue-add":
        try:
            parts = [prompt_of(args.root, wanted) for wanted in args.ids]
            record = add(where, parts, args.by, session=session, words=words() if args.with_words else "", name=args.name)
        except QueueError as refused:
            write(Report(f"Not queued: {refused}"), {"ok": False, "refusal": str(refused), "existing": refused.existing})
            return 1
        except ValueError as refused:  # design_progress.DesignError, without importing it in a loop
            write(Report(f"Not queued: {refused}"), {"ok": False, "refusal": str(refused), "existing": None})
            return 1
        rep = Report(f"Queued: {record['id']}", [f"{called(record)} ({record['mode']}), for {record['repository']}, by {record['queuedBy']}."])
        write(rep, {"ok": True, "handoff": record})
        return 0
    if args.report == "queue-take":
        try:
            record = take(where, args.id, args.by, args.force, session=session)
        except QueueError as refused:
            write(Report(f"Not taken: {refused}"), {"ok": False, "refusal": str(refused)})
            return 1
        rep = Report(f"Taken: {record['id']}, by {record['taken']['by']}",
                     [f"{called(record)} ({record['mode']}), in {record.get('root') or record['repository']}. Its prompt follows."])
        write(rep, {"ok": True, "handoff": record}, None if args.json else record["prompt"])
        return 0
    found, unread = read_all(where)
    if args.report == "queue-list":
        found = for_repositories(found, [Path(r).resolve().name for r in args.root])
        write(list_report(found, unread, args.all), listed(where, found, unread, args.all))
        return 0
    waiting = [h for h in found if h["taken"] is None]
    if args.session_start:
        waiting, repository = session_start(waiting, args.root, environ)
    else:
        repository = Path(args.root).resolve().name
        waiting = for_repositories(waiting, [repository])
    rep = brief_report(waiting, repository)
    if args.json:
        write(rep or Report("Handoffs: none queued"), {"repository": repository, "open": len(waiting), "handoffs": waiting})
    elif rep is not None:
        write(rep, None)
    return 0

