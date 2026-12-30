"""decisions: the questions waiting for the owner, each with its options and the agent's lean, and the owner's answers (1.45.0).

    decisions list --root REPO [--root REPO ...]                    every decision, open ones first, with any answer
    decisions list --at-work                                        also every repository a session works in or was turned back in (1.376.0)
    decisions answer --root REPO --id ID --option OPTION [--words W]   records the owner's answer
    decisions raise --root REPO --id ID --question Q [--context C] [--from F]   a question the owner raised in the Companion (1.199.0)
    decisions settle --root REPO --id ID                            an agent wrote a raised question into the repository (1.199.0)
    decisions check --root REPO                                     the gate's step: refuses a file the reader would refuse (1.281.0)

A repository lists its open decisions in config/decisions.json; an agent adds one whenever it makes a choice the owner should be
able to revise, or needs the owner's word to go on. The owner answers on D'thorga Companion's Decisions page (or in conversation,
and an agent records it with `answer`). Answers are appended, one JSON line each, to a file per repository in the Companion's folder
(companionDecisionsPath, PHOBOS_DECISIONS); the last line for a decision decides, so an answer can be changed. **An agent acts on an
answer and removes the decision from config/decisions.json in the same commit**, so the list holds only what still waits.

config/decisions.json:

    {"schemaVersion": 1, "decisions": [
      {"id": "page-keys", "question": "Renumber the page keys to follow the grouped bar?",
       "context": "The bar is now grouped; the keys still follow the old order.",
       "options": [{"id": "renumber", "label": "Renumber them", "detail": "1 to 9 in the bar's order"},
                   {"id": "keep", "label": "Keep them", "detail": "No key changes"}],
       "lean": "renumber", "why": "The number keys would match what you see", "from": "docs/design-record.md", "asked": "2026-11-19"}]}

Every decision may also be answered "other", with words.

**The owner may raise a question too** (1.199.0; the owner's answer on the Decisions page, 6 Dec 2026: "The Companion keeps the
question; a session writes it"): a press of Make this a question on the Companion's Code health page runs `raise`, which appends the
finding to raised/<repository>.jsonl in the same folder as the answers, never to the repository. `list` shows it at once, marked
raised, with two options (put it right, or leave it and say why), and it can be answered like any other. **The next agent session
writes it into config/decisions.json with the same id**, adding its lean, then runs `settle`, so the Companion stops listing its copy;
an answer already given carries over, being kept by id.

**The gate reads the file as the reader does** (1.281.0; the owner's answer of 18 Dec 2026, card gate-reads-decisions): every
repository's gate runs `check` on its config/decisions.json, and on what is staged when the commit guard asks, so a card the
reader would refuse (an option id "x1.5") is refused at the commit, with the reader's reason, never later on the Decisions page.

**A card may name the design slices it blocks** (1.284.0; phobos-rimworld's slice dp-s2, DP6): `"slices": ["wi-s2", "wi-s3.1"]`,
carried through `list` and its JSON. `check` refuses a slice ID no list in config/designs holds (design_progress.py), and a slice
counts as answered once no card names it. Cards without the field still read.

**An answer counts only for the card it was given to** (1.348.0; phobos-rimworld's card yd-raid-aim, 28 Dec 2026, which took an id
answered ten days before and showed as answered with an option it never offered). An answer is set aside when its option is not one
of the card's (the owner's own words, "other", always are), or when it was given before the card's `asked` date: the card stays
open, and `list` says an older answer was set aside. `check` refuses such a card, so its id is changed before it is committed.
**`asked` is a day with no time zone and an answer's time is UTC**, so the day counts from its first moment anywhere on Earth
(ZONES_AHEAD): an answer given on the morning a card was asked in Australia is still the evening before in UTC. A question raised in
the Companion was asked when it was raised, whatever day a session wrote it in. Two uses of one id on one day with the same options
cannot be told apart: never reuse an id.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys

from . import agent_setup, design_progress
from .gate import tree
from .manifest import READS, WRITES
from .paths import companion_data, repository_name, resolve
from .picks import moment
from .report import Bullets, Report, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
ANSWERS = ("companionDecisionsPath", "PHOBOS_DECISIONS")
CONFIG = Path("config") / "decisions.json"
SCHEMA_VERSION = 1
ANSWER_FORMAT = 1
OTHER = "other"
ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
MAX_TEXT = 2000
MAX_WORDS = 4000
BRIEF_QUESTION, BRIEF_WORDS = 300, 1000      # what a session's start tells of one answer, at most
RAISED = "raised"
# How far ahead of UTC the first place on Earth to begin a day is, so an `asked` day is never read as beginning too late.
ZONES_AHEAD = timedelta(hours=14)
RAISED_OPTIONS = (
    {"id": "fix", "label": "Put it right", "detail": "A session changes the code so the finding goes"},
    {"id": "leave", "label": "Leave it as it is", "detail": "A session records why it stays, so it is not raised again"})


class DecisionError(ValueError):
    """A request or a config this command refuses, with the reason in words."""


class CardError(DecisionError):
    """Cards the reader can read but the gate refuses, as their answers would not be theirs (1.348.0)."""


def answers_file(root, environ=None):
    """The owner's answers for a repository: companionDecisionsPath (a folder), else decisions/<repository>.jsonl in the Companion's
    folder. A worktree's are its repository's (1.348.0), so a gate run in one checks its cards against them."""
    folder = resolve(*ANSWERS, companion_data(environ) / "decisions", None, environ)
    return Path(folder) / f"{repository_name(root)}.jsonl"


def raised_file(root, environ=None):
    """The questions the owner raised in the Companion for a repository: raised/<repository>.jsonl beside the answers."""
    path = answers_file(root, environ)
    return path.parent / RAISED / path.name


def _text(value, limit=MAX_TEXT):
    return value.strip()[:limit] if isinstance(value, str) else ""


def read_config(root):
    """The repository's decisions, checked; [] without config/decisions.json. Raises on a malformed one."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return []
    return parse_config(path.read_text(encoding="utf-8"), path)


def parse_config(text, where=CONFIG):
    """The decisions in a config/decisions.json's text, checked as read_config checks them; raises DecisionError with the reason
    (1.281.0: split out so the gate can read what is staged, `check`)."""
    path = where
    try:
        data = json.loads(text)
    except ValueError as error:
        raise DecisionError(f"{path} could not be read: {error}") from None
    found, seen = [], set()
    for item in data.get("decisions", []) if isinstance(data, dict) else []:
        decision_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(decision_id, str) or not ID.match(decision_id) or decision_id in seen:
            raise DecisionError(f"{path}: a decision needs a unique id of lower-case letters, digits and hyphens: {item}")
        options = item.get("options") or []
        option_ids = [o.get("id") for o in options if isinstance(o, dict)]
        bad = [o for o in option_ids if not (isinstance(o, str) and ID.match(o)) or o == OTHER]
        if bad:
            # 1.281.0: the option named, so the reason says which ("x1.5" stalled the Companion's page, 18 Dec 2026).
            raise DecisionError(f"{path}: {decision_id}'s option id {bad[0]!r} must be lower-case letters, digits and hyphens, "
                                "and not 'other'")
        if len(option_ids) < 2 or len(set(option_ids)) != len(option_ids):
            raise DecisionError(f"{path}: {decision_id} needs two or more options with unique ids (not 'other')")
        lean = item.get("lean")
        if lean is not None and lean not in option_ids:
            raise DecisionError(f"{path}: {decision_id}'s lean {lean!r} is not one of its options")
        if not _text(item.get("question")):
            raise DecisionError(f"{path}: {decision_id} has no question")
        slices = design_progress.parse_slices(item.get("slices"))
        if slices is None:
            raise DecisionError(f"{path}: {decision_id}'s slices must be a list of slice IDs, as [\"wi-s2\", \"wi-s3.1\"]")
        seen.add(decision_id)
        found.append({"id": decision_id, "question": _text(item.get("question")), "context": _text(item.get("context")),
                      "options": [{"id": o["id"], "label": _text(o.get("label"), 200) or o["id"],
                                   "detail": _text(o.get("detail"))} for o in options],
                      "lean": lean, "why": _text(item.get("why")), "from": _text(item.get("from"), 400),
                      "asked": _text(item.get("asked"), 40), "slices": slices})
    return found


def check(root, environ=None, now=None):
    """(the number of decisions, the tree read) of config/decisions.json read as the reader reads it, for the gate (1.281.0): the
    working tree, or what is staged when the commit guard asks; (None, tree) without one. Raises DecisionError with the reason, and
    CardError for cards whose id was answered before, or whose `asked` day has not begun (1.348.0)."""
    text, kind = tree.one_text(root, CONFIG.as_posix(), environ)
    if text is None:
        return None, kind
    found = parse_config(text, CONFIG.as_posix())
    # 1.284.0 (DP6): a slice no design list holds is refused, read from the same tree.
    wrong = design_progress.unknown_slices(root, [(d["id"], s) for d in found for s in d["slices"]], environ)
    if wrong:
        raise DecisionError(f"{CONFIG.as_posix()}: {wrong[0]}")
    answers, raised = read_answers(answers_file(root, environ)), _raised_when(raised_file(root, environ))
    wrong = []
    for card in found:
        given = answers.get(card["id"])
        why = _not_its_answer(card, given, raised) if given else None
        if why:
            wrong.append(f"{card['id']} was answered before ({_given(given)}), and that answer is {why}: choose a new id, one never used")
        elif _not_begun(card, raised, now):
            wrong.append(f"{card['id']}'s asked day, {card['asked']}, has not begun, so no answer to it would count: put the day right")
    if wrong:
        raise CardError(f"{CONFIG.as_posix()}: {'; '.join(wrong)}")
    return len(found), kind


def read_answers(path):
    """{decision id: the last answer for it}; lines that cannot be read are skipped."""
    found = {}
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return found
    for line in lines:
        try:
            answer = json.loads(line)
        except ValueError:
            continue
        if isinstance(answer, dict) and isinstance(answer.get("id"), str) and isinstance(answer.get("option"), str):
            found[answer["id"]] = {"option": answer["option"], "words": _text(answer.get("words"), MAX_WORDS),
                                   "time": _text(answer.get("time"), 40)}
    return found


def _lines(path):
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict) and isinstance(item.get("id"), str) and ID.match(item["id"]):
            found.append(item)
    return found


def read_raised(path):
    """{decision id: the question} for every raised question not yet settled, in the order raised; unreadable lines are skipped."""
    found = {}
    for item in _lines(path):
        if item.get("settled"):
            found.pop(item["id"], None)
        elif _text(item.get("question")):
            found[item["id"]] = {"id": item["id"], "question": _text(item.get("question")),
                                 "context": _text(item.get("context"), MAX_WORDS), "from": _text(item.get("from"), 400),
                                 "time": _text(item.get("time"), 40)}
    return found


def _raised_when(path):
    """{decision id: (when it was last raised, when that was settled or None)}, settled questions too: what _asked_from needs."""
    found = {}
    for item in _lines(path):
        if not item.get("settled"):
            found[item["id"]] = (moment(item.get("time")), None)
        elif item["id"] in found:
            found[item["id"]] = (found[item["id"]][0], moment(item.get("time")))
    return found


def _asked_from(card, raised):
    """The moment from which an answer can be this card's (1.348.0): when the owner raised it, for a card a session wrote from a
    raised question; else the first moment of its `asked` day anywhere on Earth, or its exact time when it gives one with a zone.
    None when it does not say."""
    asked = moment(card["asked"])
    if asked and datetime.fromisoformat(card["asked"]).tzinfo is None:
        asked -= ZONES_AHEAD
    at, settled = raised.get(card["id"], (None, None))
    # Settled before this card's day began: the raised question was another one, under the same id.
    return at if at and not (settled and asked and settled < asked) else asked


def _not_its_answer(card, given, raised):
    """Why the last answer under a card's id is not an answer to that card, in words; None when it is one (1.348.0)."""
    if given["option"] != OTHER and given["option"] not in [o["id"] for o in card["options"]]:
        return "not one of this card's options"
    asked, at = _asked_from(card, raised), moment(given["time"])
    return "from before this card was asked" if asked and at and at < asked else None


def _not_begun(card, raised, now=None):
    asked = _asked_from(card, raised)
    return bool(asked and asked > (now or datetime.now(timezone.utc)))


def _given(answer):
    """An answer named in a line: its option and its day, as recorded."""
    return repr(answer["option"]) + (f" on {answer['time'][:10]} UTC" if answer["time"] else "")


def _decisions(root, environ=None):
    """The repository's own decisions, then the raised ones it does not hold yet; each says whether it was raised."""
    raised = read_raised(raised_file(root, environ))
    own = [{**d, RAISED: d["id"] in raised} for d in read_config(root)]
    known = {d["id"] for d in own}
    return own + [{"id": r["id"], "question": r["question"], "context": r["context"],
                   "options": [dict(o) for o in RAISED_OPTIONS], "lean": None, "why": "", "from": r["from"],
                   "asked": r["time"][:10], "slices": [], RAISED: True} for r in raised.values() if r["id"] not in known]


def listed(root, environ=None):
    """The repository's decisions and the raised ones, open ones first, each with the owner's answer or None. An answer that was
    given to an earlier card under the same id is under setAside, with why, and the card is open (1.348.0)."""
    answers, raised = read_answers(answers_file(root, environ)), _raised_when(raised_file(root, environ))
    found = []
    for d in _decisions(root, environ):
        given = answers.get(d["id"])
        why = _not_its_answer(d, given, raised) if given else None
        found.append({**d, "answer": None if why else given, "setAside": {**given, "why": why} if why else None})
    return sorted(found, key=lambda d: d["answer"] is not None)


def to_act_on(root, environ=None):
    """What a session should act on now (1.254.0): the answered decisions, grouped by the record that asked them, and the questions raised in
    the Companion still to be written into the repository. Empty when there is nothing."""
    groups = {}
    for d in listed(root, environ):
        if d[RAISED]:
            groups.setdefault("raised in the Companion", []).append(d["id"])
        elif d["answer"] is not None:
            groups.setdefault(d.get("from") or "no record named", []).append(d["id"])
    return groups


def _brief_lines(root, environ, room=agent_setup.ROOM):
    """What a session reads of each decision it may act on (1.377.0): the question with the owner's answer in their own words, so nothing more has
    to be asked for. A session of someone who has only D'thorga Companion was told IDs, and had no command to ask with."""
    waiting = [d for d in listed(root, environ) if d[RAISED] or d["answer"] is not None]
    lines = []
    for d in waiting:
        chosen = d["answer"]
        said = f"{'RAISED' if d[RAISED] else d.get('from') or 'no record named'}, {d['id']}: {_cut(d['question'], BRIEF_QUESTION)}"
        if d[RAISED] and d["context"]:
            said += f" ({_cut(d['context'], BRIEF_QUESTION)})"
        if chosen:
            words = _cut(chosen["words"], BRIEF_WORDS)
            label = next((o["label"] for o in d["options"] if o["id"] == chosen["option"]), chosen["option"])
            said += f" ANSWERED in their own words: {words}" if chosen["option"] == OTHER else f" ANSWERED {label}" + (f": {words}" if words else "")
        lines.append(said)
    told = agent_setup.fitting(lines, len, room)
    return told + ([f"and {len(lines) - len(told)} more: decisions list --root REPO"] if len(told) < len(lines) else [])


def _cut(text, most):
    text = " ".join((text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "… (cut short: decisions list has it whole)"


def _now(now):
    return (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds")


def _append(path, line):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(line, ensure_ascii=False) + "\n")


def raise_question(root, decision_id, question, context=None, source=None, environ=None, now=None):
    """Appends a question the owner raised; refuses a bad id, no question, and an id the repository or a raised one already has."""
    if not isinstance(decision_id, str) or not ID.match(decision_id):
        raise DecisionError("a question needs an id of lower-case letters, digits and hyphens")
    question = _text(question)
    if not question:
        raise DecisionError("say what the question is (--question)")
    if decision_id in {d["id"] for d in _decisions(root, environ)}:
        raise DecisionError(f"{Path(root).resolve().name} already has a question {decision_id!r}")
    line = {"format": ANSWER_FORMAT, "id": decision_id, "question": question, "context": _text(context, MAX_WORDS),
            "from": _text(source, 400), "time": _now(now)}
    _append(raised_file(root, environ), line)
    return line


def settle(root, decision_id, environ=None, now=None):
    """Marks a raised question as written into the repository (or dropped); refuses one not raised, or already settled."""
    if decision_id not in read_raised(raised_file(root, environ)):
        raise DecisionError(f"{Path(root).resolve().name} has no raised question {decision_id!r} waiting")
    line = {"format": ANSWER_FORMAT, "id": decision_id, "settled": True, "time": _now(now)}
    _append(raised_file(root, environ), line)
    return line


def answer(root, decision_id, option, words=None, environ=None, now=None):
    """Appends the owner's answer; refuses an unknown decision or option, and "other" without words. Returns the answer."""
    decision = next((d for d in _decisions(root, environ) if d["id"] == decision_id), None)
    if decision is None:
        raise DecisionError(f"{Path(root).resolve().name} has no open decision {decision_id!r}")
    words = _text(words, MAX_WORDS)
    if option != OTHER and option not in [o["id"] for o in decision["options"]]:
        raise DecisionError(f"{option!r} is not one of {decision_id}'s options")
    if option == OTHER and not words:
        raise DecisionError("say what you would like instead (--words)")
    if _not_begun(decision, _raised_when(raised_file(root, environ)), now):
        # 1.348.0: it would be set aside as older than the card, and the card would stay open with no word why.
        raise DecisionError(f"{decision_id}'s asked day, {decision['asked']}, has not begun, so an answer now would not count: "
                            "put the day right in config/decisions.json first")
    line = {"format": ANSWER_FORMAT, "id": decision_id, "option": option, "words": words, "time": _now(now)}
    _append(answers_file(root, environ), line)
    return line


def _parser():
    p = argparse.ArgumentParser(prog="decisions", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    s = sub.add_parser("list", help="every decision, open ones first, with any answer")
    s.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: the current folder)")
    s.add_argument("--at-work", action="store_true", help="also every repository a session works in, or was turned back in in the last week, and no "
                                                          "default folder")
    a = sub.add_parser("answer", help="records the owner's answer")
    a.add_argument("--root", required=True, help="the repository the decision belongs to")
    a.add_argument("--id", required=True, help="the decision")
    a.add_argument("--option", required=True, help="the chosen option's id, or 'other' with --words")
    a.add_argument("--words", help="anything the owner added")
    r = sub.add_parser("raise", help="a question the owner raised in the Companion, kept in its folder")
    r.add_argument("--root", required=True, help="the repository the question is about")
    r.add_argument("--id", required=True, help="the question's id: lower-case letters, digits and hyphens")
    r.add_argument("--question", required=True, help="the question, in a line")
    r.add_argument("--context", help="what it is about: the finding, where it is")
    r.add_argument("--from", dest="source", help="where it was raised, such as the Companion's Code health page")
    b = sub.add_parser("brief", help="a few lines for a session's start: answers to act on, by the record that asked; nothing when none")
    b.add_argument("--root", action="append", default=[], help="a repository (repeatable; default: the current folder)")
    b.add_argument("--session-start", action="store_true",
                   help="for a start-up hook: silent in an agent program this kit does not know")
    t = sub.add_parser("settle", help="a raised question is written into the repository's config/decisions.json")
    t.add_argument("--root", required=True, help="the repository the question is about")
    t.add_argument("--id", required=True, help="the raised question")
    c = sub.add_parser("check", help="the gate's step: exit 1, with the reason, when the reader would refuse config/decisions.json, "
                                      "or a card's id was answered before")
    c.add_argument("--root", required=True, help="the repository")
    for parser in (s, a, r, t, b, c):
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("decisions", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    if args.report == "check":
        return _check_main(args.root, environ, write)
    try:
        if args.report == "answer":
            line = answer(args.root, args.id, args.option, args.words, environ)
            write(Report(f"Answered: {args.id}, {line['option']}"), {"ok": True, "answer": line})
            return EXIT_OK
        if args.report == "raise":
            line = raise_question(args.root, args.id, args.question, args.context, args.source, environ)
            write(Report(f"Raised: {args.id}"), {"ok": True, "raised": line})
            return EXIT_OK
        if args.report == "settle":
            line = settle(args.root, args.id, environ)
            write(Report(f"Settled: {args.id}"), {"ok": True, "settled": line})
            return EXIT_OK
        if args.report == "brief":
            briefs = [_each(root, "toActOn", lambda r: to_act_on(r, environ), {}) for root in args.root or [_here()]]
            count = sum(len(ids) for each in briefs for ids in each["toActOn"].values())
            refused = [each for each in briefs if each.get("refusal")]
            if args.json:
                write(Report(f"Decisions: {count} to act on"), {"toActOn": count, "repositories": briefs})
            elif count or refused:
                report = Report(f"Decisions: {count} answered by the owner, waiting for a session to act on them" if count
                                else "Decisions: a decisions file the kit cannot read")
                report.section("What to do", Bullets([
                    "This session may act on them: they belong to the record that asked, not to the session that did",
                    "act on an answer, then remove its question from config/decisions.json in the same commit; decisions list --root REPO shows "
                    "each whole, with its options",
                    "a RAISED question is written into config/decisions.json with your lean, then decisions settle --root REPO --id ID"]))
                room = agent_setup.ROOM
                for each in briefs:
                    if each["toActOn"]:
                        lines = _brief_lines(each["root"], environ, room)
                        room -= sum(map(len, lines))
                        report.section(each["repository"], Bullets(lines))
                    if each.get("refusal"):
                        report.section(f"{each['repository']}: its decisions file is refused", Bullets([
                            _cut(each["refusal"], BRIEF_WORDS), "Put it right first: until then the Decisions page shows none of its cards"]))
                out.write(agent_setup.with_begins(render_markdown(report, redact)) + "\n")
            return EXIT_OK
        repositories = [_told(root, environ) for root in args.root or ([] if args.at_work else ["."])]
        if args.at_work:
            repositories += _at_work({r["root"].casefold() for r in repositories}, environ)
    except DecisionError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    waiting = sum(1 for r in repositories for d in r["decisions"] if d["answer"] is None)
    report = Report(f"Decisions: {waiting} waiting")
    for repository in repositories:
        if repository.get("refusal"):
            report.section(f"{repository['repository']}: its decisions file is refused", Bullets([
                repository["refusal"], "None of its cards can be shown until the file is put right"]))
        if not repository["decisions"]:
            continue
        lines = []
        for d in repository["decisions"]:
            chosen = d["answer"]
            blocks = f" [blocks slice {', '.join(d['slices'])}]" if d.get("slices") else ""
            if d["setAside"]:
                blocks = f" [an older answer under this id was set aside: {_given(d['setAside'])}, {d['setAside']['why']}]{blocks}"
            if d[RAISED]:
                lines.append(f"RAISED {d['id']}: {d['question']}" + (f" ({d['context']})" if d["context"] else "")
                             + (f" ANSWERED {chosen['option']}" + (f": {chosen['words']}" if chosen["words"] else "")
                                if chosen else ""))
            elif chosen is None:
                lean = next((o["label"] for o in d["options"] if o["id"] == d["lean"]), None)
                lines.append(f"{d['id']}: {d['question']} (waiting" + (f"; lean: {lean})" if lean else ")"))
            else:
                label = next((o["label"] for o in d["options"] if o["id"] == chosen["option"]), chosen["option"])
                lines.append(f"{d['id']}: {d['question']} ANSWERED {label}" + (f": {chosen['words']}" if chosen["words"] else ""))
            lines[-1] += blocks
        report.section(repository["repository"] + (f", in the worktree {repository['worktree']}" if repository.get("worktree") else ""), Bullets(lines))
    if any(d[RAISED] for r in repositories for d in r["decisions"]):
        report.section("Raised in the Companion", Bullets([
            "Write each RAISED question into the repository's config/decisions.json with the same id, its options and your lean",
            "then run decisions settle --root REPO --id ID, so the Companion stops listing its own copy",
            "an answer already given carries over: act on it as on any other"]))
    write(report, {"waiting": waiting, "repositories": repositories})
    return EXIT_OK


def _here():
    """The checkout the current folder lies in, where a session may have been started in a folder inside it; else that folder. From a submodule
    that asks nothing itself, the checkout that holds it."""
    here, inner = Path.cwd(), None
    for folder in (here, *here.parents):
        marker = folder / ".git"
        if marker.exists():
            if (folder / CONFIG).is_file():
                return folder
            inner = inner or folder
            if not marker.is_file() or "/modules/" not in marker.read_text(encoding="utf-8", errors="replace").replace("\\", "/"):
                break
    return inner or here


def _told(root, environ):
    """One repository's entry for `list`, with whether a session is told of the answers there as it starts (agent_setup.py)."""
    return {**_each(root, "decisions", lambda r: listed(r, environ), []), "told": agent_setup.set_up(agent_setup.ANSWERS, environ, root)}


def _at_work(known, environ):
    """The repositories sessions work in, or were turned back in, beside those named. A session's own worktree adds only the questions that
    began there: one that main had when it was made, or at any time since, is main's to show, or was acted on. It is named by its repository,
    whose answers it shares, with its own folder beside it."""
    from . import checkout_state, clashes, games_list, work_folders
    try:
        folders = work_folders.everywhere(environ)
    except games_list.GamesListError as refused:
        raise DecisionError(str(refused)) from None
    found = [_told(root, environ) for root in folders if str(root.resolve()).casefold() not in known]
    for tree_, first in work_folders.worktrees(environ):
        if str(tree_.resolve()).casefold() in known or not (tree_ / CONFIG).is_file():
            continue                                            # one that was named itself is told whole already
        entry, ids = {**_told(tree_, environ), "worktree": tree_.name}, set()
        main = checkout_state.main_branch(first) or (checkout_state._git(first, "rev-parse", "HEAD") or "").strip()
        start = (checkout_state._git(tree_, "merge-base", "HEAD", main) or "").strip()
        file = CONFIG.as_posix()
        since = (checkout_state._git(tree_, "log", "--format=%H", f"{start}..{main}", "--", file) or "").split() if start else []
        for text in clashes._asked(tree_, [(commit, file) for commit in filter(None, (main, start, *since))]).values():
            try:
                ids |= {d["id"] for d in parse_config((text or b"{}").decode("utf-8"))}
            except (DecisionError, UnicodeDecodeError):
                continue                                        # main's own entry says so
        try:
            ids |= {d["id"] for d in _decisions(first, environ)}
        except DecisionError:
            pass
        entry["decisions"] = [d for d in entry["decisions"] if d["id"] not in ids]
        if entry["decisions"] or entry.get("refusal"):
            found.append(entry)
    return found


def _each(root, key, read, empty):
    """One repository's entry for `list` or `brief`: what read gives under key, or, when its file is refused, empty and the reason
    (1.281.0; the owner's card decisions-page-refusal: one repository's bad card emptied the whole Decisions page)."""
    entry = {"repository": repository_name(root), "root": str(Path(root).resolve())}
    try:
        entry[key] = read(root)
    except DecisionError as refused:
        entry[key], entry["refusal"] = empty, str(refused)
    return entry


def _check_main(root, environ, write):
    """The gate's step: exit 0 when the reader reads the file (or there is none), 1 with its reason when it refuses it."""
    try:
        count, kind = check(root, environ)
    except (DecisionError, tree.TreeError, OSError, UnicodeDecodeError) as refused:
        note = ("The Decisions page still shows the file's cards: put these right before committing." if isinstance(refused, CardError)
                else "The kit reads this file for the Decisions page and refuses the whole of it, so put it right before committing.")
        write(Report(f"Refused: {refused}", [note]), {"ok": False, "refusal": str(refused)})
        return EXIT_FAILED
    where = "as staged" if kind == tree.STAGED else "in the working tree"
    found = f"no {CONFIG.as_posix()}" if count is None else f"{count} decisions read"
    write(Report(f"Decisions file: {found} {where}"), {"ok": True, "decisions": count, "tree": kind})
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"list": {"question": "Which decisions are waiting for the owner?"},
                        "check": {"question": "Would the kit read this repository's decisions file, as it is or as staged?"},
                        "brief": {"question": "Which of the owner's answers should a session act on as it starts?"},
                        "answer": {"effect": WRITES, "note": "appends the owner's answer to the Companion's decisions file"},
                        "raise": {"effect": WRITES, "note": "appends a question the owner raised to the Companion's decisions folder"},
                        "settle": {"effect": WRITES,
                                   "note": "marks a raised question as written into the repository, in the Companion's folder"}}}
