"""test-pass brief: a short list a session shows the owner at its end, of a few rows for what it just built (1.293.0).

phobos-rimworld's card rv-judging-pace, the owner's "Both" (20 Dec 2026): building adds test rows far faster than anyone could judge
them, so a session that built something ends with a few rows of its own work, each answered with a yes or no in a line. The rows
are those the session's commits wrote or changed in the test list (`--since REV`) or named ones (`--rows`), still without the
owner's verdict. Rows the owner's saves have shown come first, seen often before seen once; then rows no note has shown yet, with
what to do and what passes, for a look when the owner next plays. Game-free: the test list and its evidence come from the repository.
"""
from __future__ import annotations

import re

from . import testpass
from .report import Bullets, Report

TOP = 5
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")


def changed_lines(diff):
    """The new side's line numbers (0-based) that a `git diff -U0` adds or changes."""
    found = set()
    for line in diff.splitlines():
        hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if hunk:
            start, count = int(hunk.group(1)), int(hunk.group(2) or "1")
            found.update(range(start - 1, start - 1 + count))
    return found


def plain(markdown, limit=None):
    """A cell's Markdown as plain words, cut at about <limit> characters on a word."""
    text = " ".join(_LINK.sub(r"\1", markdown).replace("**", "").replace("`", "").replace("\\|", "|").split())
    if limit and len(text) > limit:
        text = text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def _waiting(row, evidence):
    return evidence.waits(row)


def pick(evidence, lines=(), ids=(), top=TOP):
    """(rows the saves have shown, rows no note has shown yet), from the rows on <lines> or named in <ids>, together at most <top>.
    Seen often comes first, then seen once, each newest sighting first; then rows not seen, the newest in the list first."""
    lines, ids = set(lines), set(ids)
    chosen = [r for r in evidence.rows if (r.line in lines or r.id in ids) and _waiting(r, evidence)]
    seen = [r for r in chosen if evidence.sightings(r.id)]
    seen.sort(key=lambda r: (evidence.often(r.id), max(s.last for s in evidence.sightings(r.id))), reverse=True)
    unseen = sorted((r for r in chosen if not evidence.sightings(r.id)), key=lambda r: r.line, reverse=True)
    seen = seen[:top]
    return seen, unseen[:max(0, top - len(seen))], len(chosen)


def _steps(row):
    """The row's "what to do" and "what passes" cells: the third, and the one under a heading that says "pass", or else the last
    cell that holds anything (a row may carry an empty cell past its table's columns)."""
    todo = row.cells[2] if len(row.cells) > 3 else ""
    named = [n for n, heading in enumerate(row.columns or []) if "pass" in heading.lower() and n < len(row.cells)]
    filled = [cell for cell in row.cells[3:] if cell.strip()]
    passes = row.cells[named[-1]] if named and row.cells[named[-1]].strip() else (filled[-1] if filled else "")
    return plain(todo, 140), plain(testpass._STATUS_SENTENCE.sub("", passes), 180)


def _seen_line(row, evidence):
    sightings = evidence.sightings(row.id)
    last = max(sightings, key=lambda s: s.last)
    steady = evidence.steadiness(row.id)
    made = f" ({last.mod} {last.version})" if last.mod or last.version else ""
    how = "seen often" if steady and steady.often else "seen working"
    count = f", {steady.notes:,} note{'' if steady.notes == 1 else 's'} on {steady.days} day{'' if steady.days == 1 else 's'}" \
        if steady else ""
    _, passes = _steps(row)
    return (f"**{row.id}. {row.title}**: {how}, last {testpass.day(last.last)}{made}{count}. "
            f"What passes: {passes or 'as the row says'} **Yes or no?**")


def _unseen_line(row):
    todo, passes = _steps(row)
    return f"**{row.id}. {row.title}**: " + (f"{todo}. " if todo else "") + f"What passes: {passes or 'as the row says'}"


def build(evidence, seen, unseen, chosen, since=None):
    total = len(seen) + len(unseen)
    report = Report(f"Short list: {total} row{'' if total == 1 else 's'} from this work for your word")
    where = f"since {since}" if since else "named"
    report.lines.extend(taken_back_lines(evidence))
    if not total:
        report.lines.append(f"No row {where} waits for your word.")
        return report
    report.lines.append(f"From {chosen:,} row{'' if chosen == 1 else 's'} {where} still without your verdict; a note never passes a "
                        "row, only your word does.")
    if seen:
        report.section("Your saves have shown these: a yes or no each", Bullets([_seen_line(r, evidence) for r in seen]))
    if unseen:
        report.section("No note has shown these yet: worth a look when you next play", Bullets([_unseen_line(r) for r in unseen]))
    first = (seen or unseen)[0].id
    report.section("How to answer", Bullets([
        f'In a line, such as "{first} yes" or "{first} no: what you saw"; a row you have not looked at needs no answer.',
        "A session writes each answer with test-pass apply --verdict ROW:passed --apply (or ROW:failed:NOTE).",
    ]))
    return report


def taken_back_lines(evidence):
    """A line for each row a fault took back (1.315.0): a session's work, not the owner's."""
    found = [(r, evidence.standing[r.line]) for r in evidence.rows if r.line in evidence.standing and evidence.standing[r.line].taken_back]
    return [f"**{r.id}. {r.title}** was taken back by a fault, for a session to look into: {plain(s.faults[-1].text, 160)} "
            f"({s.faults[-1].made or 'no version'}, {testpass.day(s.faults[-1].time)})." for r, s in found]


def data(evidence, seen, unseen, chosen, since=None):
    def row(r):
        todo, passes = _steps(r)
        steady = evidence.steadiness(r.id)
        return {"id": r.id, "title": r.title, "section": r.section, "todo": todo, "passes": passes,
                "seen_often": bool(steady and steady.often),
                "last_seen": max((s.last for s in evidence.sightings(r.id)), default=None)}
    return {"since": since, "chosen": chosen, "seen": [row(r) for r in seen], "unseen": [row(r) for r in unseen]}
