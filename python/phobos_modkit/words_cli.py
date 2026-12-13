"""words: every text a repository shows its players, what asks for it, what looks wrong, and what was judged of it.

    words summary --root REPO [--game G]                  how many texts there are, how they stand, and what was seen in them
    words list --root REPO [--state S] [--finding F]      the texts most worth looking at first, each with why
    words list --root REPO --shown-by src/Thing.cs        the texts that this file shows to be true or not: ask with what you changed
    words show --root REPO --id ID                        one text, with the code or data that shows whether it is true
    words judge --root REPO --id ID --by WHO --true yes   keeps one answer; nothing in the repository changes
    words check --root REPO                               fails on avoided words, a text nobody asks for, a word twice in a row (a gate)

Three questions are asked of a text, each with yes, no or unsure: is it true, is it worth saying, and is it plain? An answer is for the
words and the proof that were read: when either changes, the text is asked about again. Answers are kept in D'thorga Companion's
folder (companionWordsPath, PHOBOS_WORDS). docs/words.md says how to judge well.
"""
from __future__ import annotations

import argparse
import os
import sys

from . import words
from .manifest import READS, WRITES
from .report import Bullets, Code, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_REFUSED = 0, 1, 2, 3
STATE_WORDS = {
    "doubted": "Doubted: an answer of no or unsure, for you or a session to settle",
    "wrong": "Wrong, on your word: waits to be put right",
    "changed": "Judged before, but its words or what shows them changed",
    "new": "Not judged yet",
    "read": "Read by a session, which found nothing wrong",
    "settled": "Settled by you",
}


def _parser():
    p = argparse.ArgumentParser(prog="words", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    made = {}
    for name, text in (("summary", "How many texts there are, how they stand, and what was seen in them."), ("list", "The texts most worth looking at, the doubted and the changed first."),
                       ("show", "One text with everything that shows whether it is true."), ("judge", "Keeps one answer about a text, or takes it back."),
                       ("check", "Fails on a text with a finding that is wrong whenever it is seen (avoided words, nobody asks for it, a word twice in a row), unless config/words.json accepts it; for a gate.")):
        made[name] = s = sub.add_parser(name, help=text)
        s.add_argument("--root", required=True, help="the repository")
        s.add_argument("--game", help="whose table says where the texts are (rimworld, ostranauts); without it, the repository's config/words.json says")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    for name in ("summary", "list", "check"):
        made[name].add_argument("--in", dest="folders", action="append", metavar="FOLDER", help="only texts in files whose path begins so; may be repeated")
    made["check"].add_argument("--finding", choices=words.GATE_FINDINGS, action="append",
                               help="fail only on this finding; may be repeated (default: " + ", ".join(words.GATE_FINDINGS) + ")")
    s = made["list"]
    s.add_argument("--state", choices=words.STATES, action="append", help="only texts that stand so; may be repeated")
    s.add_argument("--finding", choices=sorted(words.FINDINGS), action="append", help="only texts in which this was seen; may be repeated")
    s.add_argument("--shown-by", dest="shown_by", action="append", metavar="PATH", help="only texts that this file or folder holds, or shows to be true or not; may be repeated. Ask with the files you changed")
    s.add_argument("--find", help="only texts whose words or id hold this")
    s.add_argument("--top", type=int, default=20, help="how many to show (%(default)s)")
    made["show"].add_argument("--id", required=True, help="the text, as list names it")
    s = made["judge"]
    s.add_argument("--id", required=True, help="the text, as list names it")
    s.add_argument("--by", required=True, help="owner, or agent: and the session's name")
    for question, text in (("true", "is what it says what the code and data do?"), ("worth", "does a player need it, there?"), ("plain", "is it plain to somebody who knows none of our words?")):
        s.add_argument(f"--{question}", choices=words.ANSWERS, help=text)
    s.add_argument("--note", default="", help="what is wrong, or what to say instead")
    s.add_argument("--against", default="", help="the file and line that show that it is true (src/Thing.cs:120); a session must give it")
    s.add_argument("--text", help="the text's hash as show gave it: refused when the words have changed since")
    s.add_argument("--clear", action="store_true", help="take this one's answer back")
    return p


def _as_data(text, state, why, proof=False):
    data = {"id": text.id, "group": text.group, "text": text.text, "file": text.file, "line": text.line, "state": state, "why": why, "score": words.score(text), "asks": text.asks,
            "fromPieces": text.from_pieces, "hash": text.text_hash, "findings": [{"kind": kind, "words": said} for kind, said in text.findings]}
    if proof:
        data["proof"] = [{"file": place.file, "line": place.line, "lines": place.lines} for place in text.proof]
    return data


def _limits(unread):
    lines = ["A program finds and points; whether a text is true, worth saying and plain is for whoever reads it. A key built from pieces is found by its beginning only."]
    if unread:
        lines.append(f"{len(unread)} files could not be read: " + "; ".join(f"{file} ({why})" for file, why in unread[:5]) + ".")
    return lines


def _counts(rows):
    """({state: how many}, {finding: how many}) of these texts."""
    states, findings = dict.fromkeys(words.STATES, 0), {}
    for text, state, _why in rows:
        states[state] += 1
        for kind in {kind for kind, _said in text.findings}:
            findings[kind] = findings.get(kind, 0) + 1
    return states, {kind: findings[kind] for kind in words.FINDINGS if kind in findings}


def _summary(args, texts, unread, kept, write):
    texts = words.within(texts, args.folders)
    rows, groups = words.queue(texts, kept), {}
    states, findings = _counts(rows)
    for text in texts.values():
        groups[text.group] = groups.get(text.group, 0) + 1
    judged = len(rows) - states["new"] - states["changed"]
    report = Report(f"Words: {len(texts):,} texts, {judged:,} judged")
    report.lines.extend(_limits(unread))
    report.section("How they stand", Table(["State", "Texts"], [[STATE_WORDS[state], f"{count:,}"] for state, count in states.items()]))
    report.section("What was seen", Table(["Finding", "Texts", "What it means"], [[kind, f"{findings[kind]:,}", words.FINDINGS[kind][1]] for kind in words.FINDINGS if kind in findings]))
    report.section("Kinds", Table(["Kind", "Texts"], [[group, f"{count:,}"] for group, count in sorted(groups.items(), key=lambda one: (-one[1], one[0]))]))
    write(report, {"texts": len(texts), "judged": judged, "states": states, "findings": findings, "groups": groups, "waiting": states["doubted"] + states["wrong"], "unread": unread})


def _list(args, texts, unread, kept, write):
    folders = {}
    for text in texts.values():
        folders[words.folder_of(text)] = folders.get(words.folder_of(text), 0) + 1
    every = words.queue(words.within(texts, args.folders), kept)
    rows = [(text, state, why) for text, state, why in every
            if (not args.state or state in args.state) and (not args.finding or {kind for kind, _said in text.findings} & set(args.finding))
            and (not args.shown_by or any(words.shown_by(text, path) for path in args.shown_by))
            and (not args.find or args.find.lower() in text.text.lower() or args.find.lower() in text.id.lower())]
    top = rows[:max(0, args.top)]
    report = Report(f"Words: {len(top):,} of {len(rows):,} texts")
    report.lines.extend(_limits(unread))
    for text, state, why in top:
        body = [f"{text.group}, {text.file}:{text.line}. {STATE_WORDS[state]}" + (f": {why}" if why else "") + "."]
        report.section(text.id, *body, Code(text.text.split("\n")), *([Bullets([said for _kind, said in text.findings])] if text.findings else []), level=3)
    states, findings = _counts(every)
    write(report, {"total": len(rows), "all": len(every), "states": states, "findings": findings, "folders": folders, "unread": unread,
                   "texts": [{**_as_data(text, state, why, proof=True), "answers": kept.get(text.id, {})} for text, state, why in top]})


def _show(args, texts, kept, write):
    text = _wanted(args, texts)
    state, why = words.state_of(text, kept)
    report = Report(f"Words: {text.id}")
    report.lines.append(f"{text.group}, {text.file}:{text.line}. {STATE_WORDS[state]}" + (f": {why}" if why else "") + f". Hash {text.text_hash}.")
    report.section("What it says", Code(text.text.split("\n")))
    if text.findings:
        report.section("What was seen in it", Bullets([said for _kind, said in text.findings]))
    if text.proof:
        blocks = [f"{text.asks} place(s) ask for it" + (", by the beginning of its name only" if text.from_pieces else "") + "."]
        for place in text.proof:
            blocks += [f"{place.file}:{place.line}", Code(list(place.lines))]
        report.section("What shows whether it is true", *blocks)
    answers = kept.get(text.id, {})
    if answers:
        report.section("What was said of it", Bullets([f"{by}, {str(line.get('time', ''))[:10]}: " + ", ".join(f"{question} {line[question]}" for question in words.QUESTIONS if line.get(question))
                                                       + (f". {line['note']}" if line.get("note") else "") + (f" (against {line['against']})" if line.get("against") else "")
                                                       + ("" if line.get("text") == text.text_hash else " (of other words than these)") for by, line in sorted(answers.items())]))
    write(report, {**_as_data(text, state, why, proof=True), "answers": answers})


def _check(args, texts, notes, write):
    """Fails (1) on a text with one of the gate's findings that config/words.json does not accept."""
    findings = tuple(args.finding or words.GATE_FINDINGS)
    failed, accepted, unused = words.check(words.within(texts, args.folders), notes, findings)
    report = Report(f"Words check: {len(failed)} failed" if failed else f"Words check: passed, {len(accepted)} accepted")
    report.lines.append(f"Fails on {', '.join(findings)}; a text that is right anyway goes in {words.CONFIG}'s accept, with its id, the finding and why.")
    if failed:
        report.section("Failed", Table(["Text", "Where", "Finding", "What was seen"],
                                       [[text.id, f"{text.file}:{text.line}", kind, said] for text, kind, said in failed]))
    if accepted:
        report.section("Accepted", Table(["Text", "Finding", "Why"], [[text.id, kind, why] for text, kind, why in accepted]))
    if unused:
        report.section("Accepted, and excusing nothing now", Bullets([f"{one['id']} ({one['finding']}): take it out of accept" for one in unused]))
    write(report, {"ok": not failed, "findings": list(findings),
                   "failed": [{"id": text.id, "file": text.file, "line": text.line, "finding": kind, "words": said} for text, kind, said in failed],
                   "accepted": [{"id": text.id, "finding": kind, "why": why} for text, kind, why in accepted], "unused": unused})
    return EXIT_FOUND if failed else EXIT_OK


def _wanted(args, texts):
    if args.id in texts:
        return texts[args.id]
    near = [name for name in texts if args.id.lower() in name.lower()]
    raise words.WordsError(f"no text is called {args.id}" + (": perhaps " + ", ".join(near[:5]) if near else ""))


def main(argv=None, out=None, environ=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()

    def write(report, data):
        out.write((envelope_text("words", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    try:
        texts, unread, notes = words.read(args.root, args.game)
        if args.report == "check":
            return _check(args, texts, notes, write)
        kept = words.read_kept(words.kept_file(args.root, environ))
        if args.report == "summary":
            _summary(args, texts, unread, kept, write)
        elif args.report == "list":
            _list(args, texts, unread, kept, write)
        elif args.report == "show":
            _show(args, texts, kept, write)
        elif args.clear:
            write(Report(f"Taken back: {args.id}"), {"ok": True, "answer": words.take_back(args.root, args.id, args.by, environ)})
        else:
            line = words.judge(args.root, _wanted(args, texts), args.by, {question: getattr(args, question) for question in words.QUESTIONS}, args.note, args.against, args.text, environ)
            write(Report(f"Kept: {args.id}"), {"ok": True, "answer": line})
    except words.WordsError as refused:
        write(Report(f"Refused: {refused}"), {"ok": False, "refusal": str(refused)})
        return EXIT_REFUSED
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"summary": {"question": "How many of my mods' texts have been checked, and what looks wrong in them?"},
                        "check": {"question": "Does any text of my mods have a finding that is always wrong?"},
                        "judge": {"effect": WRITES, "note": "appends one answer to the Companion's words file; nothing in the repository changes"}}}
