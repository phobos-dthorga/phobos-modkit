"""The reports of `code guards` and `code repeats`: what each found, in a few lines for a person and as data for a program.

Each builder returns (report, data, failed). `data` is the envelope's `data`, its fields documented in docs/code-guards.md and
docs/code-repeats.md, for D'thorga Companion to read.
"""
from __future__ import annotations

from pathlib import Path

from ..report import Bullets, Fact, Finding, Findings, Report, Table
from . import guards, repeats

TEXT_WIDTH = 110
DRIFTS_SHOWN = 10          # drifted families shown with their differing lines
MEMBERS_SHOWN = 4          # members side by side in a drift's table


# ---------------------------------------------------------------- guards

def guards_report(root: Path, config_path=None, everything=False, pieces=None):
    root = Path(root)
    name = root.resolve().name
    config, found = guards.load(root, Path(config_path) if config_path else None)
    result = guards.check(root, found, pieces)
    by_id = {g.id: g for g in found}
    new = len(result.hits)
    report = Report(f"Code guards: {new:,} new {'copy' if new == 1 else 'copies'} in {name}" if new
                    else f"Code guards: no new copies in {name}")
    report.lines.append(f"{len(found):,} guards read {result.files:,} files; {len(result.excused):,} matches lie in their "
                        f"exceptions.")
    if config.get("description"):
        report.lines.append(config["description"])
    if result.hits:
        report.section("New copies", Table(
            ["Where", "Rule", "Use instead", "Line"],
            [[f"{h.path}:{h.line}", by_id[h.guard].rule, by_id[h.guard].use, h.text] for h in result.hits],
            widths={1: TEXT_WIDTH, 3: TEXT_WIDTH}))
        report.lines.append("Each new copy fails the gate: use the shared place instead, or, when this file must hold its own, add "
                            "it to the guard's \"except\" list with why.")
    counts = {g.id: [0, 0] for g in found}
    for hit in result.hits:
        counts[hit.guard][0] += 1
    for hit, _ in result.excused:
        counts[hit.guard][1] += 1
    report.section("The guards", Table(["Guard", "Rule", "Use instead", "New", "Excused"],
                                       [[g.id, g.rule, g.use, counts[g.id][0], counts[g.id][1]] for g in found],
                                       widths={1: TEXT_WIDTH}))
    if everything and result.excused:
        report.section("Excused", Table(["Where", "Guard", "Why"],
                                        [[f"{h.path}:{h.line}", h.guard, why] for h, why in result.excused],
                                        widths={2: TEXT_WIDTH}))
    if result.stale:
        report.section("Exceptions that excuse nothing now", Bullets(
            [f"{s['guard']}: {s['path']} (take it out of the guard's \"except\" list, or leave it while the shared place is "
             f"being built)" for s in result.stale]))
    if result.unread:
        report.section("Read as written", Bullets(
            [f"{p}: no language row reads it, so its comments and strings were matched too" for p in result.unread]))
    report.lines.append("A guard matches text, never meaning: comments and strings are blanked first (but a guard's strings, "
                        "when it asks for them).")
    data = {
        "repository": name, "files": result.files,
        "guards": [{"id": g.id, "rule": g.rule, "use": g.use, "pattern": g.pattern.pattern, "files": g.files,
                    "strings": g.strings, "except": g.exceptions, "new": counts[g.id][0], "excused": counts[g.id][1]}
                   for g in found],
        "new": [{"guard": h.guard, "path": h.path, "line": h.line, "text": h.text, "rule": by_id[h.guard].rule,
                 "use": by_id[h.guard].use} for h in result.hits],
        "excused": [{"guard": h.guard, "path": h.path, "line": h.line, "text": h.text, "why": why} for h, why in result.excused],
        "stale": result.stale, "unread": result.unread, "waiting": new,
    }
    return report, data, bool(new)


# ---------------------------------------------------------------- repeats

KIND_WORDS = {"copy": "Copy", "drift": "Drifted", "shape": "Same shape"}


def _member_json(run, texts, member):
    item = run.files[member.file]
    start, end = item.numbers[member.start], item.numbers[member.end]
    return {"path": item.path, "start": start, "end": end, "in": texts.holder(item.path, start, end)}


def _differences(run, texts, family):
    """Each difference as, per member, the lines it holds there: [{"line", "text"}], maybe empty (a line one copy lacks)."""
    found = []
    for row in family.differing:
        per_member = []
        for member, indexes in zip(family.members, row):
            item = run.files[member.file]
            per_member.append([{"line": item.numbers[i], "text": texts.line(item.path, item.numbers[i])} for i in indexes])
        found.append(per_member)
    return found


def _where(members, limit=2):
    shown = ", ".join(f"{m['path']}:{m['start']}" for m in members[:limit])
    return shown + (f" and {len(members) - limit} more" if len(members) > limit else "")


def _names(members):
    names = []
    for m in members:
        if m["in"] and m["in"] not in names:
            names.append(m["in"])
    return ", ".join(names[:3]) + (" ..." if len(names) > 3 else "")


def _family_json(run, texts, family):
    members = [_member_json(run, texts, m) for m in family.members]
    found = {"shape": family.shape, "kind": family.kind, "lines": family.lines, "places": len(members),
             "saving": family.saving, "same": round(family.same, 3), "members": members,
             "differences": _differences(run, texts, family) if family.kind != "copy" else []}
    if family.why:
        found["why"] = family.why
    return found


def _sentence(item):
    words = {"copy": "copied", "drift": "drifted apart", "shape": "the same shape"}[item["kind"]]
    holders = _names(item["members"])
    sentence = (f"{item['lines']} lines in {item['places']} places, {words}"
                + (f" ({holders})" if holders else "") + f": {_where(item['members'])}")
    if item["kind"] == "drift":
        sentence += f"; {len(item['differences'])} {'place differs' if len(item['differences']) == 1 else 'places differ'}"
    return sentence + f". Saves about {item['saving']} lines."


def _cell(lines):
    return " / ".join(f"{d['line']}: {d['text']}" for d in lines) if lines else "(not here)"


def repeats_report(root: Path, config_path=None, cache=None, size=None, include=(), exclude=(), min_same=None, top=40,
                   everything=False):
    root = Path(root)
    name = root.resolve().name
    config = repeats.load_config(root, Path(config_path) if config_path else None)
    run = repeats.find(root, config, cache, size, include, exclude, min_same)
    texts = repeats.Texts(root)
    shown = run.families[:top] if top else run.families
    items = [_family_json(run, texts, f) for f in shown]
    drifted = [f for f in run.families if f.kind == "drift"]
    saving = sum(f.saving for f in run.families)
    report = Report(f"Repeats in {name}: {len(run.families):,} families, about {saving:,} lines a shared version would save"
                    if run.families else f"Repeats in {name}: none of {run.size} lines or more")
    report.facts += [Fact("Files", f"{len(run.files):,}"), Fact("Lines of code", f"{run.lines:,}"),
                     Fact("Smallest block", f"{run.size} lines")]
    if items:
        report.blocks.append(Findings([Finding(_sentence(i), "risk" if i["kind"] == "drift" else "observed", i["saving"],
                                               "lines") for i in items[:5]]))
    report.lines.append(f"{len(drifted):,} drifted (the same rule, changed in a few places), "
                        f"{sum(f.kind == 'copy' for f in run.families):,} copied as they stand, "
                        f"{sum(f.kind == 'shape' for f in run.families):,} the same shape with other names and values; "
                        f"{len(run.accepted):,} left on purpose.")
    if run.faint:
        report.lines.append(f"{run.faint:,} more share only a shape, with almost no line the same (--min-same 0 shows them).")
    if items:
        report.section("Families", Table(
            ["Kind", "Lines", "Places", "Saves", "Same text", "In", "Where", "Shape"],
            [[KIND_WORDS[i["kind"]], i["lines"], i["places"], i["saving"], f"{i['same']:.0%}", _names(i["members"]),
              _where(i["members"]), i["shape"]] for i in items],
            total=len(run.families), widths={5: 60, 6: TEXT_WIDTH}))
    for item in [i for i in items if i["kind"] == "drift"][:DRIFTS_SHOWN]:
        members = item["members"][:MEMBERS_SHOWN]
        headers = [f"{m['path']}:{m['start']}" for m in members]
        rows = [[_cell(d) for d in difference[:MEMBERS_SHOWN]] for difference in item["differences"]]
        more = f" (and {len(item['members']) - MEMBERS_SHOWN} more places)" if len(item["members"]) > MEMBERS_SHOWN else ""
        report.section(f"Drifted: {item['lines']} lines, shape {item['shape']}{more}",
                       Table(headers, rows, widths={i: 90 for i in range(len(headers))}), level=3)
    if everything and run.accepted:
        report.section("Left on purpose", Table(
            ["Lines", "Places", "Where", "Shape", "Why"],
            [[f.lines, len(f.members), _where([_member_json(run, texts, m) for m in f.members]), f.shape, f.why]
             for f in run.accepted], widths={2: TEXT_WIDTH, 4: TEXT_WIDTH}))
    if run.stale:
        report.section("Left on purpose, but no longer found", Bullets(
            [f"{e.get('shape') or ''} {e.get('files') or ''}: {e['why']} (take it out of \"accepted\")".strip()
             for e in run.stale]))
    report.lines.append("Lines are lines of code: blank lines, comments and lines of brackets alone are not counted. Matching is by "
                        "shape, never by meaning; it reports and never fails.")
    data = {
        "repository": name, "files": len(run.files), "lines": run.lines, "minLines": run.size, "readNow": run.read_now,
        "families": len(run.families), "saving": saving, "drifted": len(drifted), "faint": run.faint,
        "shown": items,
        "accepted": len(run.accepted),
        "acceptedFamilies": [_family_json(run, texts, f) for f in run.accepted] if everything else [],
        "stale": run.stale, "waiting": len(drifted),
    }
    return report, data, False
