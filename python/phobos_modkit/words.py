"""Every text a repository shows its players: where it is, what asks for it, what looks wrong, and what was judged of it (1.178.0).
Game-free; `words_cli` is the command.

Three questions are asked of a text, each on its own: is it **true** (what it says is what the code and data do), is it **worth**
saying (a player needs it, there), and is it **plain** (a player who knows none of our words understands it). A program can answer none
of them. What it can do is read every text, show beside each the code or the data that decides, point at what is likely to be wrong,
and remember the answers.

**An answer is for what was read.** It names the text and its proof (the lines that ask for it, or the whole data thing it belongs to),
each by a hash. When either changes, the text is asked about again, and says which of the two changed.

**Which files hold texts is a table of the game's**, `games/<game>/words.json`, never this module. Two ways of reading are built in: a
file of keys, each with its words (`keys-xml`, `keys-json`), and data files whose things have fields that are shown (`fields-xml`).
Limits, said in every report: a key built from pieces is found by its beginning only; a figure in a text is pointed at, never checked;
and words a program puts together are judged as the pieces they are.
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import re
from xml.parsers import expat

from .connections import source_files
from .data_names import _glob, _plain
from .paths import companion_data, main_checkout, resolve

KEPT = ("companionWordsPath", "PHOBOS_WORDS")
CONFIG = "config/words.json"
FORMAT = 1
QUESTIONS = ("true", "worth", "plain")
ANSWERS = ("yes", "no", "unsure")
#: How a text stands, in the order they are asked about.
STATES = ("doubted", "wrong", "changed", "new", "read", "settled")
OWNER = "owner"
MAX_NOTE = 2000
MAX_PROOF_LINES = 60
MAX_ASKS = 12
#: A beginning shorter than this would make half of all keys "built from pieces".
LEAST_PREFIX = 6
LONG = 600
TWICE_FROM = 40


class WordsError(ValueError):
    """A request this reader refuses, with the reason in words."""


@dataclass
class Place:
    """Where something is: a file, its first and last line, and those lines."""
    file: str
    line: int
    lines: list = field(default_factory=list)


@dataclass
class Text:
    """One text. `id` is its key, or its thing's type, name and field; `group` says what kind it is, in the table's words."""
    id: str
    group: str
    text: str
    file: str
    line: int
    proof: list = field(default_factory=list)      # Places: the lines that ask for it, or the thing it belongs to
    from_pieces: bool = False                      # only a beginning of its key was found in the code
    findings: list = field(default_factory=list)   # (kind, words)
    asks: int = 0

    @property
    def text_hash(self):
        return short_hash(self.text)

    @property
    def proof_hash(self):
        # Where the lines stand does not matter, nor how they are spaced: only what they say.
        return short_hash("\n".join(sorted({" ".join(" ".join(place.lines).split()) for place in self.proof})))


def short_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- the game's table and the repository's own notes

def table_for(game, folder=None):
    folder = Path(folder) if folder else Path(__file__).parent / "games"
    known = []
    for path in sorted(folder.glob("*/words.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        known.append(path.parent.name)
        if _plain(game) in {_plain(i) for i in raw.get("ids", [])} | {_plain(path.parent.name)}:
            return raw
    raise WordsError(f"no table says where {game or 'this game'}'s texts are; there is one for {', '.join(known) or 'no game'}")


def own_notes(root):
    """The repository's `config/words.json`: its game, words its texts avoid, and names that are the game's own."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise WordsError(f"{CONFIG} could not be read ({error})") from None
    if not isinstance(raw, dict):
        raise WordsError(f"{CONFIG} must be one object")
    for one in raw.get("avoid", []):
        try:
            re.compile(one["match"])
        except (KeyError, TypeError, re.error) as error:
            raise WordsError(f"{CONFIG}: an entry of avoid needs a match that is a pattern, and why ({error})") from None
    for one in raw.get("accept", []):
        if not (isinstance(one, dict) and isinstance(one.get("id"), str) and one.get("finding") in GATE_FINDINGS
                and isinstance(one.get("why"), str) and one["why"].strip()):
            raise WordsError(f"{CONFIG}: an entry of accept needs the text's id, a finding check fails on ({', '.join(GATE_FINDINGS)}) "
                             f"and why: {one!r}")
    return raw


def check(texts, notes, findings=None):
    """(failed, accepted, unused) for `words check` (1.234.0): every text with one of these findings (the gate's, by default) that
    config/words.json does not accept, as (text, kind, what was seen); the accepted ones, as (text, kind, why); and the accept entries
    that excuse nothing now."""
    findings = tuple(findings or GATE_FINDINGS)
    accept = {(one["id"], one["finding"]): one["why"] for one in notes.get("accept", [])}
    failed, accepted, used = [], [], set()
    for text in sorted(texts.values(), key=lambda one: (one.file, one.line, one.id)):
        for kind, said in text.findings:
            if kind not in findings:
                continue
            if (text.id, kind) in accept:
                accepted.append((text, kind, accept[(text.id, kind)]))
                used.add((text.id, kind))
            else:
                failed.append((text, kind, said))
    unused = [{"id": key[0], "finding": key[1], "why": why} for key, why in accept.items() if key not in used and key[1] in findings]
    return failed, accepted, unused


# ---------------------------------------------------------------- reading the files that hold texts

_XML_COMMENT = re.compile(r"<!--.*?-->", re.S)


def _blank(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def _keys_xml(text):
    bare = _XML_COMMENT.sub(_blank, text)
    for match in re.finditer(r"<(?P<name>[A-Za-z_][\w.\-]*)>(?P<words>[^<]*)</(?P=name)>", bare):
        yield match["name"], html.unescape(match["words"]).strip().replace("\\n", "\n"), bare.count("\n", 0, match.start()) + 1


def _keys_json(text):
    values = json.loads(text)
    if not isinstance(values, dict):
        return
    for match in re.finditer(r'^[ \t]*("(?:\\.|[^"\\\n])+")\s*:', text, re.M):
        name = json.loads(match.group(1))
        if isinstance(values.get(name), str):
            yield name, values[name], text.count("\n", 0, match.start()) + 1


def _fields_xml(data, fields, named):
    """(type and name, field, words, line, first line, last line) of every shown field of every thing, the children of the root."""
    wanted = re.compile(fields)
    found, stack, things = [], [], []
    parser = expat.ParserCreate()

    def start(tag, _attributes):
        if len(stack) == 1:
            things.append({"tag": tag, "name": "", "first": parser.CurrentLineNumber, "last": 0, "found": []})
        stack.append([tag, "", parser.CurrentLineNumber, 0])
        if len(stack) > 1:
            stack[-2][3] += 1

    def words(data_):
        if stack:
            stack[-1][1] += data_

    def end(tag):
        _tag, text, line, children = stack.pop()
        text = text.strip()
        if len(stack) >= 2 and things:
            thing = things[-1]
            if len(stack) == 2 and tag == named:
                thing["name"] = text
            elif text and not children and wanted.fullmatch(tag):
                path = [one[0] for one in stack[2:]] + [tag]
                thing["found"].append((".".join(path), text.replace("\\n", "\n"), line))
        elif len(stack) == 1 and things:
            things[-1]["last"] = parser.CurrentLineNumber

    parser.StartElementHandler, parser.CharacterDataHandler, parser.EndElementHandler = start, words, end
    parser.Parse(data, True)
    for thing in things:
        counted = {}
        for path, text, line in thing["found"]:
            counted[path] = counted.get(path, 0) + 1
            # A second of the same field (a list of stages, each with a label) is told apart by its place in the list.
            shown = path if counted[path] == 1 else f"{path}#{counted[path]}"
            found.append((f"{thing['tag']}/{thing['name'] or '(no name)'}", shown, text, line, thing["first"], thing["last"]))
    return found


def read_texts(root, table, skip=(), only=None):
    """Every text the table's files hold, as {id: Text}; what could not be read is listed, never passed over in silence."""
    root = Path(root)
    found, unread = {}, []
    skipped = [_glob(pattern) for pattern in skip]
    suffixes = tuple({"." + pattern.rsplit(".", 1)[-1] for source in table["texts"] for pattern in source["files"]})
    files = [(relative, path) for relative, path in source_files(root, suffixes) if not any(one.fullmatch(relative) for one in skipped)]
    for source in table["texts"]:
        patterns = [_glob(pattern) for pattern in source["files"]]
        for relative, path in files:
            if not any(one.fullmatch(relative) for one in patterns) or only and not any(relative.startswith(one) for one in only):
                continue
            try:
                if source["read"] == "fields-xml":
                    data = path.read_bytes()
                    lines = data.decode("utf-8-sig").splitlines()
                    for thing, shown, words, line, first, last in _fields_xml(data, source["fields"], source.get("named", "defName")):
                        one = Text(f"{thing}.{shown}", source["group"], words, relative, line)
                        one.proof = [Place(relative, first, lines[first - 1:min(last, first - 1 + MAX_PROOF_LINES)])]
                        one.asks = 1
                        found.setdefault(one.id, one)
                else:
                    reader = {"keys-xml": _keys_xml, "keys-json": _keys_json}[source["read"]]
                    scope = re.match(source["scope"], relative) if source.get("scope") else None
                    for name, words, line in reader(path.read_text(encoding="utf-8-sig")):
                        found.setdefault(f"{scope['scope']}/{name}" if scope else name, Text(f"{scope['scope']}/{name}" if scope else name, source["group"], words, relative, line))
            except (OSError, ValueError, expat.ExpatError) as error:
                unread.append((relative, str(error)))
    return found, unread


# ---------------------------------------------------------------- who asks for a key

_STRINGS = re.compile(r'//[^\n]*|/\*.*?\*/|(?P<verbatim>\$?@\$?"(?:[^"]|"")*")|(?P<plain>\$?"(?:\\.|[^"\\\n])*")|\'(?:\\.|[^\'\\\n])+\'', re.S)


def strings_in(code):
    """(words, offset, joined, ending) of each string: joined when it is a beginning, with something put after it; `ending` is what stands
    after the last thing put into it, or the whole string when something stands before it."""
    for match in _STRINGS.finditer(code):
        token = match["plain"] or match["verbatim"]
        if not token:
            continue
        lead = len(token) - len(token.lstrip("$@"))
        words, joined = token[lead + 1:-1], False
        ending = words if code[max(0, match.start() - 40):match.start()].rstrip().endswith("+") else ""
        if "$" in token[:lead]:
            at = words.find("{")
            if at >= 0:
                ending = words[words.rfind("}") + 1:]
                words, joined = words[:at], True
        if code[match.end():match.end() + 40].lstrip().startswith("+"):
            joined = True
        yield words, match.start(), joined, ending


def _statement(lines, index):
    """The lines of the statement a line is in: back to the one before that ends one, on to its own end, a dozen at most."""
    ends = (";", "{", "}", "*/")
    first = index
    while first > 0 and index - first < 6 and lines[first - 1].strip() and not lines[first - 1].rstrip().endswith(ends) and not lines[first - 1].lstrip().startswith(("//", "[")):
        first -= 1
    last = index
    while last + 1 < len(lines) and last - index < 6 and not lines[last].rstrip().endswith(ends):
        last += 1
    return first, lines[first:last + 1]


def find_asks(root, table, texts):
    """Puts beside each key the statements that ask for it, by its whole name, or by a beginning the rest is put to."""
    by_name = {}
    for one in texts.values():
        if not one.proof:
            by_name.setdefault(one.id.rsplit("/", 1)[-1], []).append(one)
    if not by_name:
        return
    names = sorted(by_name)
    beginnings, handed, endings = {}, {}, set()
    for relative, path in source_files(root, tuple(table["code"])):
        try:
            code = path.read_text(encoding="utf-8-sig")
        except (OSError, ValueError):
            continue
        lines, number, at = None, 0, 0
        if path.suffix.lower() in (".xml", ".json"):
            # A name that holds a value ("name": ...) is a text's own place, in this language or another, never somebody asking for it.
            asked = [(match.group(1), match.start(1), False, "") for match in re.finditer(r"[>\"]([A-Za-z_][\w.\-]{4,})[<\"](?!\s*:)", code)]
        else:
            asked = strings_in(code)
        for words, offset, joined, ending in asked:
            # An ending may stand by itself and be put to its beginning later: state switch { Waiting => "LostHold" }, then prefix + after.
            endings.update(one for one in (ending, words) if len(one) >= 4)
            whole = by_name.get(words)
            if not whole and not (len(words) >= LEAST_PREFIX and (joined or _begins(names, words))):
                continue
            # Names come in the order they stand, so lines are counted on from the last one: from the top each time took 9 s over big data files.
            number, at = number + code.count("\n", at, offset), offset
            lines = lines or code.splitlines()
            first, statement = _statement(lines, number)
            place = Place(relative, first + 1, statement)
            if whole:
                for one in whole:
                    one.asks += 1
                    if len(one.proof) < MAX_ASKS:
                        one.proof.append(place)
            if not whole or joined:
                (beginnings if joined else handed).setdefault(words, []).append(place)
            elif _begins(names, words):
                handed.setdefault(words, []).append(place)
    for beginning, places in beginnings.items():
        _from_beginning(by_name, names, beginning, places, lambda _rest: True)
    # A beginning handed on whole, for other code to put the rest to (Row("Setting_Calls") asks for Setting_Calls10): only where nothing
    # else asks, and a beginning that is no more than a family's name ("PhobosRoute") only with an ending the code has ("_LostLabel").
    for beginning, places in sorted(handed.items(), key=lambda one: -len(one[0])):
        family = not re.search(r"[_.].", beginning)
        _from_beginning(by_name, names, beginning, places, lambda rest, family=family: rest in endings or not family and not rest.startswith("_"), only_unasked=True)


def _begins(names, words):
    """Whether a key is longer than these words and begins with them."""
    at = bisect.bisect_right(names, words)
    return at < len(names) and names[at].startswith(words)


def _from_beginning(by_name, names, beginning, places, takes, only_unasked=False):
    at = bisect.bisect_left(names, beginning)
    while at < len(names) and names[at].startswith(beginning):
        for one in by_name[names[at]]:
            if (not one.proof or one.from_pieces and not only_unasked) and takes(names[at][len(beginning):]):
                one.from_pieces = True
                one.asks += len(places)
                one.proof.extend(places[:MAX_ASKS - len(one.proof)])
        at += 1


# ---------------------------------------------------------------- what is likely to be wrong

_PLACEHOLDER = re.compile(r"\{[^{}]*\}|\[[^\[\]]*\]|<[^<>]*>")
_QUOTED = re.compile(r"\"([^\"\n]{3,60})\"|“([^”\n]{3,60})”|\*\*([^*\n]{3,60})\*\*")
_FIGURE = re.compile(r"(?<![\w#])\d[\d,.]*")
_PROMISE = re.compile(r"\b(?:will|won't|never|always|only|cannot|can't|every|nothing|nobody|at once|by itself)\b", re.I)
#: What each finding means and how much it raises a text in the queue.
FINDINGS = {
    "nobody-asks": (20, "Nothing in the repository asks for it, as far as its name can be followed"),
    "names-nothing": (20, "It quotes a name that no text of this repository has"),
    "avoided": (12, "It has words this repository's texts avoid"),
    "figure": (3, "It states a figure that nothing shown beside it has: check where it comes from"),
    "promise": (2, "It promises something (will, never, always, only): check that it holds"),
    "long": (2, f"It is long, over {LONG} characters: is all of it worth reading?"),
    "twice": (1, "The same words stand under another key"),
    "bracket-hole": (6, "A placeholder stands alone in brackets, and no text has the words without it: an empty value shows as \"()\""),
    "repeated": (12, "A word stands twice in a row (\"the the\")"),
}
#: The findings `words check` fails on (1.234.0): each is wrong whenever it is seen, so a repository's gate can refuse it; the others
#: are reasons to look. A text one of them is right about anyway is listed in config/words.json's accept, with why.
GATE_FINDINGS = ("avoided", "nobody-asks", "repeated")
#: A word written twice in a row, the same case both times ("the the"; "S-meter" after "receiver's" is two words that only look alike).
_REPEATED = re.compile(r"(?<![\w'])([A-Za-z]+)[ \t]+\1(?![\w'])")
#: A placeholder alone in brackets, such as " ({TRADER})", with the space before it.
_BRACKETED = re.compile(r" ?\(\{[^{}]+\}\)")


def _bare(words):
    return " ".join(re.sub(r"[^\w\s{}%+\-]", " ", re.sub(r"<[^<>]*>", "", words)).lower().split())


def look(texts, notes):
    """Adds to each text what a program can see in it."""
    same, names = {}, {_bare(name) for name in notes.get("names", [])}
    for one in texts.values():
        same.setdefault(one.text, []).append(one.id)
        if len(one.text) <= 80:
            names.add(_bare(one.text))
    # A label with a placeholder is quoted with its figure filled in: "Up to 500 W".
    shapes = [re.compile(".+?".join(re.escape(part) for part in re.split(r"\{[^{}]*\}", name))) for name in names if "{" in name and len(re.sub(r"\{[^{}]*\}|\s", "", name)) >= 4]
    avoid = [(re.compile(one["match"], re.I), one.get("why", "")) for one in notes.get("avoid", [])]
    for one in texts.values():
        words = _PLACEHOLDER.sub(" ", one.text)
        if not one.proof:
            one.findings.append(("nobody-asks", FINDINGS["nobody-asks"][1]))
        for match in _QUOTED.finditer(one.text):
            quoted = next(part for part in match.groups() if part)
            bare = _bare(quoted)
            if bare and bare not in names and not any(shape.fullmatch(bare) for shape in shapes) and _looks_like_name(quoted):
                one.findings.append(("names-nothing", f"It quotes \"{quoted}\", and no text here is called that"))
        for pattern, why in avoid:
            if match := pattern.search(one.text):
                one.findings.append(("avoided", f"\"{match.group(0)}\": {why}" if why else f"\"{match.group(0)}\""))
        if figures := [figure for figure in dict.fromkeys(found.rstrip(".,") for found in _FIGURE.findall(words)) if not _shown(figure, one)]:
            one.findings.append(("figure", f"It states {', '.join(figures[:6])}, which nothing shown beside it has"))
        if promises := _PROMISE.findall(words):
            one.findings.append(("promise", "It says " + ", ".join(dict.fromkeys(word.lower() for word in promises[:6]))))
        if len(one.text) > LONG:
            one.findings.append(("long", f"{len(one.text)} characters"))
        if repeated := _REPEATED.search(_PLACEHOLDER.sub(" | ", one.text)):
            one.findings.append(("repeated", f"\"{repeated.group(0)}\""))
        if (hole := _BRACKETED.search(one.text)) and _BRACKETED.sub("", one.text) not in same:
            one.findings.append(("bracket-hole", f"\"{hole.group(0).strip()}\" shows as \"()\" when its value is empty, and no text has the words without it"))
        others = [other for other in same[one.text] if other != one.id]
        if others and len(one.text) >= TWICE_FROM:
            one.findings.append(("twice", "The same words are " + ", ".join(others[:3])))


def _shown(figure, one):
    """Whether the proof has this figure, as it is or as a share (30 for 0.3), outside the text's own line."""
    bare = figure.replace(",", "")
    wanted = {bare}
    try:
        wanted |= {f"{float(bare) / 100:g}", f"{float(bare):g}"}
    except ValueError:
        pass
    for place in one.proof:
        for number, line in enumerate(place.lines, place.line):
            if not (place.file == one.file and number == one.line) and wanted & {found.rstrip("f").rstrip(".") for found in re.findall(r"\d[\d.]*", line.replace("_", ""))}:
                return True
    return False


def _looks_like_name(quoted):
    """A button, setting or thing: it begins with a capital and is not a sentence, which is somebody speaking."""
    quoted = quoted.strip()
    return quoted[:1].isupper() and quoted[-1:] not in ".!?,:;" and len(quoted.split()) <= 8 and "{" not in quoted


# ---------------------------------------------------------------- what was judged

def kept_file(root, environ=None):
    """The answers for a repository: companionWordsPath (a folder), else words/<repository>.jsonl in the Companion's folder."""
    folder = resolve(*KEPT, companion_data(environ) / "words", None, environ)
    return Path(folder) / f"{_repository_name(root)}.jsonl"


def _repository_name(root):
    """The repository's folder name, also for one of its worktrees, so that an answer given there is kept with the rest."""
    return main_checkout(root).name


def read_kept(path):
    """{id: {by: the last answer of each}}: the owner's and every session's, apart. A line that is no answer is passed over."""
    found = {}
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return found
    for raw in lines:
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if isinstance(line, dict) and isinstance(line.get("id"), str) and isinstance(line.get("by"), str):
            if line.get("clear"):
                found.get(line["id"], {}).pop(line["by"], None)
            else:
                found.setdefault(line["id"], {})[line["by"]] = line
    return found


def judge(root, text, by, answers, note="", against="", read_text=None, environ=None, now=None):
    """Appends one answer. Whoever says that something is wrong says what; a session that says that it is true says against what."""
    by = " ".join((by or "").split())
    if not re.fullmatch(r"owner|agent:[\w.\-]{1,60}", by):
        raise WordsError("by must be owner, or agent: and the session's name")
    given = {question: answers.get(question) for question in QUESTIONS if answers.get(question)}
    if not given or any(value not in ANSWERS for value in given.values()):
        raise WordsError("at least one of true, worth and plain must be answered, each with yes, no or unsure")
    note, against = " ".join((note or "").split())[:MAX_NOTE], " ".join((against or "").split())[:MAX_NOTE]
    if by != OWNER and any(value != "yes" for value in given.values()) and not note:
        raise WordsError("an answer of no or unsure needs a note that says what is wrong")
    if by != OWNER and given.get("true") == "yes" and not re.search(r"[\w/\\.\-]+\.\w+:\d+", against):
        raise WordsError("true: yes needs --against, the file and line that show it (src/Thing.cs:120)")
    if read_text and read_text != text.text_hash:
        raise WordsError("the text has changed since it was read: look at it again")
    line = {"format": FORMAT, "id": text.id, "by": by, **given, "note": note, "against": against, "text": text.text_hash, "proof": text.proof_hash, "words": text.text[:400],
            "time": (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")}
    _append(kept_file(root, environ), line)
    return line


def take_back(root, text_id, by, environ=None, now=None):
    line = {"format": FORMAT, "id": text_id, "by": by, "clear": True, "time": (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")}
    _append(kept_file(root, environ), line)
    return line


def _append(path, line):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")


def state_of(text, kept):
    """(state, why) of a text. The owner's answer outweighs every session's; an answer for other words or other proof is not one."""
    answers = kept.get(text.id, {})
    held = {by: line for by, line in answers.items() if line.get("text") == text.text_hash and line.get("proof") == text.proof_hash}
    ours = held.get(OWNER)
    if ours:
        bad = [question for question in QUESTIONS if ours.get(question) == "no"]
        if bad:
            return "wrong", ", ".join(bad) + ": " + (ours.get("note") or "no note")
        if any(ours.get(question) == "unsure" for question in QUESTIONS):
            return "doubted", "you were unsure: " + (ours.get("note") or "no note")
        return "settled", ""
    for by, line in held.items():
        doubts = [f"{question} {line[question]}" for question in QUESTIONS if line.get(question) in ("no", "unsure")]
        if doubts:
            return "doubted", f"{by.removeprefix('agent:')}: {', '.join(doubts)}. {line.get('note', '')}".strip()
    if held:
        return "read", "by " + ", ".join(sorted(by.removeprefix("agent:") for by in held))
    if answers:
        last = max(answers.values(), key=lambda line: line.get("time", ""))
        return "changed", "its words changed since it was judged" if last.get("text") != text.text_hash else "what shows it changed since it was judged"
    return "new", ""


def score(text):
    return sum(FINDINGS[kind][0] for kind in {kind for kind, _words in text.findings})


def queue(texts, kept):
    """Every text with its state, in the order they are worth looking at: doubts first, then what changed, then by what was seen in it."""
    rows = [(text, *state_of(text, kept)) for text in texts.values()]
    rows.sort(key=lambda row: (STATES.index(row[1]), -score(row[0]), row[0].id))
    return rows


def read(root, game=None, only=None):
    """(texts, unread, notes) of a repository."""
    if not Path(root).is_dir():
        raise WordsError(f"{root} is not a folder")
    notes = own_notes(root)
    table = table_for(game or notes.get("game"))
    texts, unread = read_texts(root, table, notes.get("skip", ()))
    find_asks(root, table, texts)
    look(texts, notes)
    return within(texts, only), unread, notes


def within(texts, folders):
    """The texts that stand in files whose path begins as one of these; all of them without any."""
    return {key: one for key, one in texts.items() if any(one.file.startswith(start) for start in folders)} if folders else texts


def folder_of(text):
    """The part of the repository a text belongs to: its file's first two folders, which is a mod's own where mods stand side by side."""
    return "/".join(text.file.split("/")[:-1][:2])


def shown_by(text, path):
    """Whether this file, or one in this folder, shows whether the text is true, or holds it."""
    path = path.replace("\\", "/").rstrip("/")
    return any(file == path or file.startswith(path + "/") for file in (text.file, *(place.file for place in text.proof)))
