"""Replay a repository's own rule over a history, to tune its figures before they reach a game: which state each place was in,
period by period, how often it changed, and what a different figure would have made of the same history.

    python -m phobos_modkit replay list --root REPO                      the replays a repository has
    python -m phobos_modkit replay run NAME --root REPO                  the history through the rule, at its own figures
    python -m phobos_modkit replay run NAME --root REPO --set gap=0.08   with one figure changed
    python -m phobos_modkit replay run NAME --root REPO --sweep gap=0.02,0.05,0.08    one line of results a value
    python -m phobos_modkit replay history                               the last run, over its whole history, as pictures
    python -m phobos_modkit replay figures NAME --root REPO              every figure: the rule's, the owner's, a slider's steps
    python -m phobos_modkit replay compare NAME --root REPO --set gap=0.08   the figures in use now against changed ones
    python -m phobos_modkit replay own NAME --root REPO --set gap=0.08 --write   keep a figure as the owner's own

**The rule itself is never written here.** A repository names two programs of its own in config/replays.json: one prints the
history (places, periods and what was measured at each), the other runs the real rule over a history handed to it and prints what
came out. This command joins them, changes figures by name, and reports. docs/replay.md gives both shapes.

Each run (never a sweep) is also kept in the kit's cache, one file a replay, so `history` can show it again with no repository and
nothing run: the whole's line against its trend, each time it left its ordinary state and what moved its places then, and each
group's story.
"""
from __future__ import annotations

import argparse
import fnmatch
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

from . import cache
from .manifest import READS, RUNS
from .report import Chart, ChartLine, ChartSeries, Fact, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
CONFIG = "config/replays.json"
STATE_ROLES = ("neutral", "success", "risk", "comparison", "observed", "accent")
TIMEOUT_S = 900
KEPT = "replays"                 # the kit cache's folder of kept runs, one file a replay (1.229.0)
KEPT_FORMAT = 1
CAUSES_SHOWN = 5                 # causes a chart names; the rest are summed as "Other causes"


class ReplayError(ValueError):
    pass


def load(root):
    """A repository's replays from config/replays.json, checked: [{name, title, inputs, runner, build, place, period, group,
    whole}]. An empty list with no file."""
    path = Path(root) / CONFIG
    if not path.is_file():
        return []
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as problem:
        raise ReplayError(f"{CONFIG} cannot be read: {problem}") from None
    found = []
    for entry in config.get("replays", []) if isinstance(config, dict) else []:
        if not isinstance(entry, dict) or not entry.get("name"):
            raise ReplayError(f"{CONFIG}: every replay needs a name.")
        for key in ("inputs", "runner"):
            if not isinstance(entry.get(key), list) or not all(isinstance(word, str) for word in entry[key]) or not entry[key]:
                raise ReplayError(f"{CONFIG}: replay {entry['name']} needs {key}, a command as a list of words.")
        own = entry.get("own") or []
        if not isinstance(own, list) or not all(isinstance(word, str) for word in own):
            raise ReplayError(f"{CONFIG}: replay {entry['name']}'s own is a command as a list of words.")
        found.append({"name": entry["name"], "title": entry.get("title", entry["name"]), "inputs": entry["inputs"],
                      "runner": entry["runner"], "build": entry.get("build") or [], "place": entry.get("place", "place"),
                      "period": entry.get("period", "period"), "group": entry.get("group", "group"),
                      "whole": entry.get("whole", "whole"), "own": own, "figures": _offered(entry)})
    return found


def _offered(entry):
    """The figures a replay offers to change, from its config (1.231.0): [{name, label, about, steps}], steps the round values a
    slider stops at, least first. Figures it does not list can still be changed by name; they get no slider."""
    found = []
    for each in entry.get("figures") or []:
        steps = each.get("steps") if isinstance(each, dict) else None
        if not isinstance(each, dict) or not each.get("name") or not isinstance(steps, list) or len(steps) < 2 \
                or not all(isinstance(s, (int, float)) and not isinstance(s, bool) for s in steps):
            raise ReplayError(f"{CONFIG}: replay {entry['name']}: every offered figure needs a name and two steps or more.")
        found.append({"name": str(each["name"]), "label": str(each.get("label") or each["name"]),
                      "about": str(each.get("about") or ""), "steps": sorted(float(s) for s in steps)})
    return found


def _command(words):
    return [sys.executable if word == "{python}" else word for word in words]


def _run(words, root, text=None, run=subprocess.run):
    try:
        done = run(_command(words), cwd=str(root), input=text, capture_output=True, text=True, encoding="utf-8",
                   errors="replace", timeout=TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as problem:
        raise ReplayError(f"{' '.join(words)} could not be run: {problem}") from None
    if done.returncode != 0:
        raise ReplayError(f"{' '.join(words)} failed (exit {done.returncode}): {(done.stderr or done.stdout).strip()[-2000:]}")
    return done.stdout


def _json(text, what):
    try:
        found = json.loads(text)
    except ValueError as problem:
        raise ReplayError(f"{what} did not print JSON: {problem}") from None
    if not isinstance(found, dict):
        raise ReplayError(f"{what} printed JSON that is not an object.")
    return found


def gather(replay, root, extra=(), run=subprocess.run):
    """The history, from the repository's inputs program (with any extra words passed on)."""
    inputs = _json(_run([*replay["inputs"], *extra], root, run=run), "The inputs program")
    if not isinstance(inputs.get("periods"), list) or not isinstance(inputs.get("places"), list):
        raise ReplayError("The inputs need periods (a list of names) and places (a list).")
    return inputs


def build(replay, root, run=subprocess.run):
    if replay["build"]:
        _run(replay["build"], root, run=run)


def play(replay, root, inputs, figures, run=subprocess.run):
    """One run of the rule over the history with these figures changed: the runner's answer, checked for its lengths."""
    result = _json(_run(replay["runner"], root, json.dumps({"figures": figures, "inputs": inputs}), run=run), "The runner")
    periods = len(inputs["periods"])
    if not isinstance(result.get("states"), list) or not result["states"]:
        raise ReplayError("The runner's answer names no states.")
    series = [*result.get("places", []), *result.get("groups", []), *([result["whole"]] if result.get("whole") else [])]
    for each in series:
        if len(each.get("states", [])) != periods or len(each.get("values", [])) != periods:
            raise ReplayError(f"The runner gave {each.get('key', 'the whole')} a different number of periods than the inputs' {periods}.")
    return result


def parse_figures(pairs):
    """{name: number} from name=value words."""
    figures = {}
    for pair in pairs:
        name, sep, value = pair.partition("=")
        try:
            figures[name.strip()] = float(value)
        except ValueError:
            sep = ""
        if not sep or not name.strip():
            raise ReplayError(f"--set takes NAME=NUMBER, not {pair!r}.")
    return figures


def parse_sweep(text):
    """(name, [numbers]) from name=a,b,c."""
    name, sep, values = text.partition("=")
    try:
        numbers = [float(v) for v in values.split(",") if v.strip()]
    except ValueError:
        numbers = []
    if not sep or not name.strip() or not numbers:
        raise ReplayError(f"--sweep takes NAME=NUMBER,NUMBER,..., not {text!r}.")
    return name.strip(), numbers


# ---- Figures, the owner's own, and two runs side by side (1.231.0) ----

EMPTY = {"periods": [], "places": []}


def rule_figures(replay, root, run=subprocess.run):
    """The rule's own figures by name, from the runner asked over an empty history: nothing is gathered."""
    result = _json(_run(replay["runner"], root, json.dumps({"figures": {}, "inputs": EMPTY}), run=run), "The runner")
    defaults = result.get("defaults") or result.get("figures") or {}
    return {str(k): float(v) for k, v in defaults.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def own(replay, root, changes=None, remove=(), run=subprocess.run):
    """The owner's own figures through the repository's `own` program: {path, text, figures}. Handed {"figures": changes,
    "remove": names}, it answers the file it would write with them, relative to the repository, and the figures in it; handed
    nothing to change, the file as it stands. None when the replay names no such program."""
    if not replay["own"]:
        return None
    found = _json(_run(replay["own"], root, json.dumps({"figures": changes or {}, "remove": list(remove)}), run=run),
                  "The own program")
    path = str(found.get("path") or "")
    parts = Path(path).parts
    if not path or Path(path).is_absolute() or ".." in parts or any(p.startswith(".") for p in parts) or ":" in path:
        raise ReplayError(f"The own program named {path!r}: it must be a path inside the repository, with no folder starting "
                          "with a dot.")
    figures = found.get("figures") or {}
    if not isinstance(figures, dict) or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in figures.values()):
        raise ReplayError("The own program's figures must be numbers by name.")
    return {"path": path, "text": str(found.get("text") or ""), "figures": {str(k): float(v) for k, v in figures.items()}}


def outside(replay, figures):
    """[(name, value, least, most)] of the figures set outside their offered steps: past what anyone swept."""
    found = []
    for offer in replay["figures"]:
        value = figures.get(offer["name"])
        if value is not None and not offer["steps"][0] <= value <= offer["steps"][-1]:
            found.append((offer["name"], value, offer["steps"][0], offer["steps"][-1]))
    return found


def figure_rows(replay, defaults, owned):
    """Each figure as a page would offer it: offered ones first, in the config's order, then the rest by name."""
    offered = {o["name"]: o for o in replay["figures"]}
    names = [o["name"] for o in replay["figures"] if o["name"] in defaults] + sorted(n for n in defaults if n not in offered)
    rows = []
    for name in names:
        offer = offered.get(name, {})
        rows.append({"name": name, "label": offer.get("label", name), "about": offer.get("about", ""), "default": defaults[name],
                     "own": owned.get(name), "now": owned.get(name, defaults[name]), "steps": offer.get("steps", []),
                     "offered": name in offered})
    return rows


def turned(kept, changed, inputs):
    """Period by period, the places whose state differs between two runs of one history: [[{key, name, group, from, to}]]."""
    names = {p.get("key"): p for p in inputs["places"]}
    theirs = {p.get("key"): p for p in changed.get("places", [])}
    found = [[] for _ in inputs["periods"]]
    for place in kept.get("places", []):
        other = theirs.get(place.get("key"))
        if not other:
            continue
        for i, (a, b) in enumerate(zip(place["states"], other["states"])):
            if a != b and a is not None and b is not None:
                info = names.get(place.get("key"), {})
                found[i].append({"key": place.get("key"), "name": info.get("name", place.get("key")), "group": info.get("group", ""),
                                 "from": a, "to": b})
    return found


def _at(series, key, i):
    values = series.get(key) or []
    return values[i] if i < len(values) else None


def compare_data(replay, inputs, kept, changed, base, figures):
    """The two runs as data, for a page: each period's counts and whole in both, and what turned."""
    kinds = len(kept["states"])
    places_a, places_b = kept.get("places", []), changed.get("places", [])
    moved = turned(kept, changed, inputs)
    whole_a, whole_b = kept.get("whole") or {}, changed.get("whole") or {}
    periods = []
    for i, name in enumerate(inputs["periods"]):
        periods.append({"period": name, "kept": counts([p["states"][i] for p in places_a], kinds),
                        "changed": counts([p["states"][i] for p in places_b], kinds),
                        "wholeKept": _at(whole_a, "states", i), "wholeChanged": _at(whole_b, "states", i),
                        "gapKept": gap(_at(whole_a, "values", i), _at(whole_a, "trends", i)),
                        "gapChanged": gap(_at(whole_b, "values", i), _at(whole_b, "trends", i)),
                        "turned": moved[i]})
    return {"replay": replay["name"], "states": kept["states"], "base": base, "figures": figures,
            "defaults": kept.get("defaults", {}),
            "outside": [{"name": n, "value": v, "least": lo, "most": hi} for n, v, lo, hi in outside(replay, {**base, **figures})],
            "kept": summary(kept), "changed": summary(changed), "periods": periods,
            "turnedPlaces": len({t["key"] for each in moved for t in each})}


def _outside_lines(replay, figures):
    return [f"**{name} at {_format(value)} is outside the range anyone swept** ({_format(lo)} to {_format(hi)}): nothing says how "
            "the rule behaves there." for name, value, lo, hi in outside(replay, figures)]


def report_compare(replay, inputs, data, top=30):
    states, place, period = data["states"], replay["place"], replay["period"]
    report = Report(f"Replay: {replay['title']}, two runs side by side")
    report.facts = [Fact(str(label), str(value)) for label, value in inputs.get("facts", [])]
    report.lines.append("The same history twice: the **kept** run, at the figures in use now"
                        + (" (the rule's own, with the owner's kept ones)" if data["base"] else " (the rule's own)")
                        + ", and the **changed** run. " + f"{data['turnedPlaces']:,} {place}s were in another state in at least one "
                        + f"{period}.")
    report.lines += [str(note) for note in inputs.get("notes", [])]
    report.lines += _outside_lines(replay, {**data["base"], **data["figures"]})
    defaults = data["defaults"]
    rows = [[name, _format(defaults.get(name, 0)), _format(data["base"].get(name, defaults.get(name, 0))), _format(value)]
            for name, value in sorted(data["figures"].items())]
    if rows:
        report.section("Figures changed", Table(["Figure", "The rule's own", "Kept run", "Changed run"], rows))
    report.section("Both runs in a few figures", Table(
        ["Run", *(f"{s}, of {place}-{period}s" for s in states), f"Never left {states[0]}", f"Changes of state a {place}"],
        [[label, *(f"{share * 100:.1f}%" for share in found["shares"]), f"{found['still']:,} of {found['places']:,}",
          f"{found['flips']:.1f}"] for label, found in (("Kept", data["kept"]), ("Changed", data["changed"]))]))
    shown = data["periods"][-top:]

    def state(k):
        return "-" if k is None else states[k]
    report.section(f"{period.capitalize()} by {period}", Table(
        [period.capitalize(), *(f"{s}, kept / changed" for s in states[1:]), f"The {replay['whole']}, kept",
         f"The {replay['whole']}, changed", f"{place.capitalize()}s that turned"],
        [[p["period"], *(f"{p['kept'][k]} / {p['changed'][k]}" for k in range(1, len(states))), state(p["wholeKept"]),
          state(p["wholeChanged"]), len(p["turned"])] for p in shown]),
        Chart(f"{place.capitalize()}s out of {states[0]}, both runs",
              f"How many {place}s were in each state but {states[0]}, {period} by {period}, in the kept run and the changed one.",
              [p["period"] for p in shown],
              [ChartSeries(f"{states[k]}, {label}", [p[label][k] for p in shown],
                           STATE_ROLES[(2 * (k - 1) + j + 1) % len(STATE_ROLES)])
               for k in range(1, len(states)) for j, label in enumerate(("kept", "changed"))],
              kind="line", value_label=period.capitalize()))
    tally = {}
    for p in data["periods"]:
        for t in p["turned"]:
            row = tally.setdefault(t["key"], {"name": t["name"], "group": t["group"], "n": 0, "ways": {}})
            row["n"] += 1
            way = f"{states[t['from']]} to {states[t['to']]}"
            row["ways"][way] = row["ways"].get(way, 0) + 1
    if tally:
        ranked = sorted(tally.values(), key=lambda r: (-r["n"], str(r["name"])))[:top]
        report.section(f"The {place}s that turned most", Table(
            [place.capitalize(), replay["group"].capitalize(), f"{period.capitalize()}s in another state", "How"],
            [[r["name"], r["group"], r["n"], ", ".join(f"{w} ({n})" for w, n in sorted(r["ways"].items(), key=lambda x: (-x[1], x[0])))]
             for r in ranked]))
    else:
        report.lines.append(f"No {place} was in another state in any {period}.")
    return report


def report_figures(replay, rows, owned):
    report = Report(f"Replay: {replay['title']}, its figures")
    report.lines.append("Each figure the rule has, at its own value and, where the owner kept one, theirs. An offered figure has "
                        "steps, the round values a page's slider stops at; its least and most are the range swept so far.")
    if owned:
        report.lines.append(f"The owner's own figures are kept in {owned['path']}.")
    elif replay["own"]:
        report.lines.append("The owner has kept no figure of their own.")
    report.lines += _outside_lines(replay, {r["name"]: r["own"] for r in rows if r["own"] is not None})
    report.section("Figures", Table(["Figure", "Label", "The rule's own", "The owner's", "Steps"],
                                    [[r["name"], r["label"], _format(r["default"]), "-" if r["own"] is None else _format(r["own"]),
                                      ", ".join(_format(s) for s in r["steps"]) or "-"] for r in rows]))
    return report


def report_own(replay, found, write, written):
    report = Report(f"Replay: {replay['title']}, the owner's own figures")
    report.lines.append(f"Written to {found['path']}." if written else
                        f"It would be written to {found['path']}." + ("" if write else " Add --write to write it."))
    report.lines += _outside_lines(replay, found["figures"])
    if found["figures"]:
        report.section("Kept figures", Table(["Figure", "Value"], [[n, _format(v)] for n, v in sorted(found["figures"].items())]))
    else:
        report.lines.append("No figure of the owner's own is kept: the rule's own are used.")
    return report


def write_own(root, found):
    """Writes the owner's own file inside the repository. Returns its path."""
    target = (Path(root) / found["path"]).resolve()
    if Path(root).resolve() not in target.parents:
        raise ReplayError(f"{found['path']} is not inside the repository.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(found["text"], encoding="utf-8", newline="\n")
    return target


# ---- What a run shows ----

def flips(states):
    """How often a series changed state, between periods it was measured in."""
    seen = [s for s in states if s is not None]
    return sum(a != b for a, b in zip(seen, seen[1:]))


def spells(states, kinds):
    """How long a series stayed in each state, each stay's length in periods: [[lengths] for each state]. A period it was not
    measured in ends a stay."""
    found = [[] for _ in range(kinds)]
    current, length = None, 0
    for state in [*states, None]:
        if state == current and state is not None:
            length += 1
            continue
        if current is not None and 0 <= current < kinds:
            found[current].append(length)
        current, length = state, 1
    return found


def _middle(lengths):
    ordered = sorted(lengths)
    return ordered[(len(ordered) - 1) // 2] if ordered else None


def counts(states, kinds):
    found = [0] * kinds
    for state in states:
        if state is not None and 0 <= state < kinds:
            found[state] += 1
    return found


def gap(value, trend):
    return None if value is None or not trend else value / trend - 1.0


def _gaps(series):
    return [g for g in (gap(v, t) for v, t in zip(series.get("values", []), series.get("trends", []))) if g is not None]


def _percent(value):
    return "-" if value is None else f"{value * 100:+.1f}%"


def _number(value):
    return "-" if value is None else f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.2f}"


def _format(value):
    return f"{value:g}"


def summary(result):
    """A run in a few figures, for a sweep's line: share of place-periods in each state, places that never left the first state,
    changes of state a place, and the whole's periods in each state."""
    kinds = len(result["states"])
    places = result.get("places", [])
    total = [0] * kinds
    still = 0
    changes = 0
    for place in places:
        found = counts(place["states"], kinds)
        total = [a + b for a, b in zip(total, found)]
        still += sum(found[1:]) == 0
        changes += flips(place["states"])
    measured = sum(total)
    whole = result.get("whole") or {"states": []}
    stays = [[] for _ in range(kinds)]
    for place in places:
        for k, lengths in enumerate(spells(place["states"], kinds)):
            stays[k] += lengths
    whole_stays = spells(whole["states"], kinds)
    return {"shares": [n / measured if measured else 0.0 for n in total], "still": still, "places": len(places),
            "flips": changes / len(places) if places else 0.0, "whole": counts(whole["states"], kinds),
            "wholeFlips": flips(whole["states"]),
            "stays": [{"times": len(s), "middle": _middle(s), "longest": max(s, default=0)} for s in stays],
            "wholeStays": [{"times": len(s), "middle": _middle(s), "longest": max(s, default=0), "lengths": s}
                           for s in whole_stays]}


def spread(values):
    """(least, a tenth of the way, middle, nine tenths, most) of some numbers."""
    ordered = sorted(values)
    if not ordered:
        return None
    return [ordered[min(len(ordered) - 1, int(share * (len(ordered) - 1) + 0.5))] for share in (0.0, 0.1, 0.5, 0.9, 1.0)]


def report_run(replay, inputs, result, figures, place_filter=None, top=30):
    states = result["states"]
    kinds = len(states)
    periods = inputs["periods"]
    names = {p.get("key"): p for p in inputs["places"]}
    places = result.get("places", [])
    report = Report(f"Replay: {replay['title']}")
    report.facts = [Fact(str(label), str(value)) for label, value in inputs.get("facts", [])]
    found = summary(result)
    report.lines.append(
        f"{found['places']:,} {replay['place']}s over {len(periods):,} {replay['period']}s, through the repository's own rule. "
        + "Of every " + replay["place"] + "'s measured " + replay["period"] + "s: "
        + ", ".join(f"{share * 100:.1f}% {state}" for state, share in zip(states, found["shares"])) + ". "
        + f"**{found['still']:,} of {found['places']:,} never left {states[0]}**; a {replay['place']} changed state "
        + f"{found['flips']:.1f} times on average.")
    report.lines += [str(note) for note in inputs.get("notes", [])]

    defaults, used = result.get("defaults", {}), result.get("figures", {})
    changed = [[name, _format(defaults.get(name, 0)), _format(used[name])] for name in figures if name in used]
    if changed:
        report.section("Figures changed for this run", Table(["Figure", "The rule's own", "This run"], changed))
    else:
        report.lines.append("Every figure is the rule's own; --set NAME=NUMBER changes one, and the JSON lists them all.")

    sums = [(replay["whole"].capitalize(), result["whole"])] if result.get("whole") else []
    sums += [(g.get("name") or g.get("key"), g) for g in result.get("groups", [])]
    if sums:
        rows = []
        for name, each in sums:
            found_counts = counts(each["states"], kinds)
            gaps = _gaps(each)
            rows.append([name, *found_counts, flips(each["states"]), _percent(min(gaps) if gaps else None),
                         _percent(max(gaps) if gaps else None)])
        rows[1:] = sorted(rows[1:], key=lambda r: (-r[kinds + 1], str(r[0])))
        report.section(f"The {replay['whole']} and each {replay['group']}", Table(
            ["Name", *(f"{s} {replay['period']}s" for s in states), "Changes of state", "Furthest below trend", "Furthest above"],
            rows[:top + 1]))

    if kinds > 1:
        rows = []
        for k in range(1, kinds):
            ours, theirs = found["wholeStays"][k], found["stays"][k]
            rows.append([states[k], ours["times"], ours["middle"] if ours["times"] else "-", ours["longest"] if ours["times"] else "-",
                         ", ".join(str(n) for n in ours["lengths"]) or "-", theirs["times"],
                         theirs["middle"] if theirs["times"] else "-", theirs["longest"] if theirs["times"] else "-"])
        report.section(f"How long each state lasts, in {replay['period']}s", Table(
            ["State", f"Times, the {replay['whole']}", "Usual length", "Longest", "Each, oldest first",
             f"Times, all {replay['place']}s", "Usual length", "Longest"], rows))

    by_period = [counts([p["states"][i] for p in places], kinds) for i in range(len(periods))]
    shown = list(range(len(periods)))[-top:]
    whole = result.get("whole")
    table = Table([replay["period"].capitalize(), *(f"{s} {replay['place']}s" for s in states),
                   *([f"The {replay['whole']}'s state", "Against its trend"] if whole else [])],
                  [[periods[i], *by_period[i],
                    *([states[whole["states"][i]] if whole["states"][i] is not None else "-",
                       _percent(gap(whole["values"][i], whole["trends"][i]))] if whole else [])] for i in shown])
    chart = Chart(f"{replay['place'].capitalize()}s in each state",
                  f"How many {replay['place']}s were in each state, {replay['period']} by {replay['period']}.",
                  [periods[i] for i in shown],
                  [ChartSeries(state, [by_period[i][k] for i in shown], STATE_ROLES[k % len(STATE_ROLES)])
                   for k, state in enumerate(states)], kind="area", stacked=True, value_label=replay["period"].capitalize())
    report.section(f"{replay['period'].capitalize()} by {replay['period']}", table, chart)

    rows = []
    causes = result.get("causes", [])
    tally = {}
    for place in places:
        info = names.get(place.get("key"), {})
        if place_filter and not fnmatch.fnmatch(str(info.get("name", place.get("key"))).lower(), place_filter.lower()):
            continue
        found_counts = counts(place["states"], kinds)
        gaps = _gaps(place)
        own = {}
        for cause, state in zip(place.get("causes", []), place["states"]):
            if cause and state is not None and cause < len(causes):
                own[causes[cause]] = own.get(causes[cause], 0) + 1
                tally[causes[cause]] = tally.get(causes[cause], 0) + 1
        rows.append([info.get("name", place.get("key")), info.get("group", ""), *found_counts, flips(place["states"]),
                     _percent(min(gaps) if gaps else None), _percent(max(gaps) if gaps else None),
                     max(sorted(own), key=own.get) if own else "-"])
    rows.sort(key=lambda r: (-r[kinds + 2], str(r[0])))
    report.section(f"The {replay['place']}s that changed state most", Table(
        [replay["place"].capitalize(), replay["group"].capitalize(), *states, "Changes of state", "Furthest below trend",
         "Furthest above", "Commonest cause"], rows[:top]))
    if tally:
        report.section("What moved them", Table(
            ["Cause", f"{replay['place'].capitalize()}-{replay['period']}s"],
            sorted(([cause, n] for cause, n in tally.items()), key=lambda r: (-r[1], r[0]))))

    extra = {}
    for place in places:
        for name, values in (place.get("series") or {}).items():
            extra.setdefault(name, []).extend(v for v in values if v is not None)
    if extra:
        report.section("Other figures the rule gives", Table(
            ["Figure", "Least", "A tenth are below", "Middle", "A tenth are above", "Most"],
            [[name, *(_number(v) for v in spread(values))] for name, values in sorted(extra.items()) if values]))
    return report


# ---- Kept runs (1.229.0) ----

def _file_name(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", str(name)).strip("-.") or "replay"


def kept_folder():
    return cache.folder(KEPT)


def keep_run(replay, inputs, result, figures, root, from_file, folder=None, now=None):
    """Keeps one run for `history`: the replay, the history's names (never its measures), the rule's answer and what it was
    run with. One file a replay; a later run replaces it. Returns its path."""
    folder = Path(folder) if folder else kept_folder()
    folder.mkdir(parents=True, exist_ok=True)
    kept = {"format": KEPT_FORMAT, "replay": replay, "repository": Path(root).name,
            "kept": (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec="seconds"),
            "figures": figures, "fromFile": bool(from_file), "periods": inputs["periods"],
            "facts": inputs.get("facts", []), "notes": inputs.get("notes", []),
            "places": [{"key": p.get("key"), "name": p.get("name"), "group": p.get("group")} for p in inputs["places"]],
            "result": result}
    path = folder / f"{_file_name(replay['name'])}.json"
    path.write_text(json.dumps(kept), encoding="utf-8")
    return path


def kept_runs(folder=None):
    """[(path, kept)] of every kept run that can be read, newest first."""
    folder = Path(folder) if folder else kept_folder()
    found = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            kept = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(kept, dict) and kept.get("format") == KEPT_FORMAT and isinstance(kept.get("result"), dict):
            found.append((path, kept))
    return sorted(found, key=lambda pair: str(pair[1].get("kept", "")), reverse=True)


def words(name):
    """A cause as the runner names it (PoorHarvest, trade_down) in words: Poor harvest, Trade down."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(name)).replace("_", " ").strip()
    return spaced[:1].upper() + spaced[1:].lower() if spaced else str(name)


def episodes(states, kinds):
    """Each stay outside the first state: [(state, first period index, last period index)], oldest first."""
    found, start = [], None
    for i, state in enumerate([*states, None]):
        current = states[start] if start is not None else None
        if start is not None and state != current:
            found.append((current, start, i - 1))
            start = None
        if start is None and state is not None and 0 < state < kinds:
            start = i
    return found


def _cause_counts(places, kinds, causes, state, periods):
    """{cause index: place-periods} of the places in `state` over these period indexes."""
    tally = {}
    for place in places:
        own = place.get("causes") or []
        for i in periods:
            if i < len(place["states"]) and place["states"][i] == state and i < len(own) and own[i] and own[i] < len(causes):
                tally[own[i]] = tally.get(own[i], 0) + 1
    return tally


def _named(tally, causes, shown=3):
    ranked = sorted(tally.items(), key=lambda pair: (-pair[1], pair[0]))
    return ", ".join(f"{words(causes[k])} ({n})" for k, n in ranked[:shown]) or "-"


def report_history(kept, others=(), top=30):
    """One kept run, over its whole history: what a page would show of it."""
    replay, result = kept["replay"], kept["result"]
    states, causes = result["states"], result.get("causes", [])
    kinds, periods = len(states), kept["periods"]
    place, period, group, whole_name = replay["place"], replay["period"], replay["group"], replay["whole"]
    places = result.get("places", [])
    names = {p.get("key"): p for p in kept.get("places", [])}
    report = Report(f"History: {replay['title']}")
    changed = ", ".join(f"{name} {_format(value)}" for name, value in sorted((kept.get("figures") or {}).items()))
    report.facts = [Fact("Run", str(kept.get("kept", "?")).replace("T", " ").replace("+00:00", " UTC")),
                    Fact("Repository", str(kept.get("repository", "?"))),
                    Fact(f"{period.capitalize()}s", f"{len(periods):,}" + (f", {periods[0]} to {periods[-1]}" if periods else "")),
                    Fact("Figures", f"changed: {changed}" if changed else "the rule's own"),
                    Fact("History", "read from a file, so it may have been changed by hand" if kept.get("fromFile")
                         else "gathered by the repository's own program"),
                    *(Fact(str(label), str(value)) for label, value in kept.get("facts", []))]
    found = summary(result)
    report.lines.append(
        f"The latest run of this replay, kept when it ran: {found['places']:,} {place}s over {len(periods):,} {period}s, through "
        f"the repository's own rule. A new `replay run {replay['name']}` replaces it. Of every {place}'s measured {period}s: "
        + ", ".join(f"{share * 100:.1f}% {state}" for state, share in zip(states, found["shares"])) + ".")
    report.lines += [str(note) for note in kept.get("notes", [])]
    if others:
        report.lines.append("Other kept runs: " + ", ".join(f"{o['replay']['name']} ({str(o.get('kept', '?'))[:10]})"
                                                             for o in others) + "; name one to see it.")
    every = list(range(len(periods)))
    whole = result.get("whole")
    if whole:
        line = Chart(f"The {whole_name}'s output against its trend",
                     f"What the {whole_name} made each {period}, beside the trend the rule measured it against; the gap between "
                     f"them decides its state.", list(periods),
                     [ChartSeries("Output", whole["values"], "observed"), ChartSeries("Trend", whole["trends"], "comparison")],
                     kind="line", value_label=period.capitalize())
        gaps = [gap(v, t) for v, t in zip(whole["values"], whole["trends"])]
        gap_chart = Chart(f"The {whole_name} above or below its trend",
                          f"How far the {whole_name}'s output was from its trend each {period}, in percent.", list(periods),
                          [ChartSeries("Against its trend", [None if g is None else round(g * 100, 2) for g in gaps], "accent")],
                          kind="line", unit="%", value_label=period.capitalize(), lines=[ChartLine("Trend", 0.0)])
        rows = []
        for state, first, last in episodes(whole["states"], kinds):
            span = range(first, last + 1)
            share = max((counts([p["states"][i] for p in places], kinds)[state] / max(1, sum(
                counts([p["states"][i] for p in places], kinds))) for i in span), default=0)
            rows.append([states[state], periods[first], periods[last], last - first + 1, f"{share * 100:.1f}%",
                         _named(_cause_counts(places, kinds, causes, state, span), causes)])
        blocks = [line, gap_chart]
        if rows:
            blocks.append(Table(["State", "From", "To", f"{period.capitalize()}s", f"Most {place}s in it at once",
                                 f"What moved its {place}s then"], rows))
        report.section(f"The {whole_name}", *blocks)
        if not rows:
            report.lines.append(f"The {whole_name} never left {states[0]} in this history.")

    by_period = [counts([p["states"][i] for p in places], kinds) for i in every]
    report.section(f"{place.capitalize()}s in each state", Chart(
        f"{place.capitalize()}s in each state", f"How many {place}s were in each state, {period} by {period}, over the whole history.",
        list(periods), [ChartSeries(state, [by_period[i][k] for i in every], STATE_ROLES[k % len(STATE_ROLES)])
                        for k, state in enumerate(states)], kind="area", stacked=True, value_label=period.capitalize()))

    for k in range(1, kinds):
        per = [_cause_counts(places, kinds, causes, k, [i]) for i in every]
        total = {}
        for each in per:
            for cause, n in each.items():
                total[cause] = total.get(cause, 0) + n
        if not total:
            continue
        shown = [c for c, _ in sorted(total.items(), key=lambda pair: (-pair[1], pair[0]))[:CAUSES_SHOWN]]
        series = [ChartSeries(words(causes[c]), [each.get(c, 0) for each in per], STATE_ROLES[(n + 1) % len(STATE_ROLES)])
                  for n, c in enumerate(shown)]
        rest = [sum(n for c, n in each.items() if c not in shown) for each in per]
        if any(rest):
            series.append(ChartSeries("Other causes", rest, "neutral"))
        report.section(f"What put {place}s in {states[k]}", Chart(
            f"What put {place}s in {states[k]}", f"The {place}s in {states[k]} each {period}, by the cause the rule gave.",
            list(periods), series, kind="area", stacked=True, value_label=period.capitalize()),
            Table(["Cause", f"{place.capitalize()}-{period}s"],
                  [[words(causes[c]), n] for c, n in sorted(total.items(), key=lambda pair: (-pair[1], pair[0]))]))

    groups = result.get("groups", [])
    if groups:
        rows = []
        for each in groups:
            name = each.get("name") or each.get("key")
            stays = spells(each["states"], kinds)
            members = [p for p in places if names.get(p.get("key"), {}).get("group") in (each.get("key"), name)]
            tally = {}
            for k in range(1, kinds):
                for cause, n in _cause_counts(members, kinds, causes, k, every).items():
                    tally[cause] = tally.get(cause, 0) + n
            rows.append([name, *counts(each["states"], kinds), *(max(stays[k], default=0) for k in range(1, kinds)),
                         flips(each["states"]), _named(tally, causes, 2)])
        rows.sort(key=lambda r: (-sum(r[2:kinds + 1]), str(r[0])))
        report.section(f"Each {group}", Table(
            [group.capitalize(), *(f"{s} {period}s" for s in states), *(f"Longest {s}" for s in states[1:]), "Changes of state",
             f"What moved its {place}s most"], rows[:top]))
    return report


def report_sweep(replay, inputs, name, runs):
    """One line a value: runs is [(value, result)]."""
    states = runs[0][1]["states"]
    report = Report(f"Replay: {replay['title']}, with {name} at {len(runs)} values")
    report.facts = [Fact(str(label), str(value)) for label, value in inputs.get("facts", [])]
    default = runs[0][1].get("defaults", {}).get(name)
    report.lines.append(f"The same history through the rule once for each value of {name}"
                        + (f" (the rule's own is {_format(default)})." if default is not None else "."))
    report.lines += [str(note) for note in inputs.get("notes", [])]
    rows = []
    for value, result in runs:
        found = summary(result)
        rows.append([_format(value), *(f"{share * 100:.1f}%" for share in found["shares"]), f"{found['still']:,} of {found['places']:,}",
                     f"{found['flips']:.1f}", " / ".join(str(n) for n in found["whole"]), found["wholeFlips"],
                     " / ".join(f"{s['times']}x, longest {s['longest']}" if s["times"] else "never" for s in found["wholeStays"][1:])])
    report.section(f"By {name}", Table(
        [name, *(f"{s}, of {replay['place']}-{replay['period']}s" for s in states), f"Never left {states[0]}",
         f"Changes of state a {replay['place']}", f"The {replay['whole']}'s {replay['period']}s: " + " / ".join(states),
         f"The {replay['whole']}'s changes", f"The {replay['whole']}'s stays: " + " / ".join(states[1:])], rows))
    return report


def _parser():
    p = argparse.ArgumentParser(prog="replay", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=".", help="the repository whose replays are run (default: here)")
    common.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    common.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    sub = p.add_subparsers(dest="report", required=True)
    sub.add_parser("list", parents=[common], help="the replays the repository has, from its config/replays.json")
    r = sub.add_parser("run", parents=[common], help="a history through the repository's own rule: which state each place was in, "
                                                    "period by period, and how often it changed")
    r.add_argument("name", help="the replay's name, as list gives it")
    r.add_argument("--set", action="append", default=[], metavar="NAME=NUMBER", help="one of the rule's figures changed for this "
                                                                                     "run (repeatable)")
    r.add_argument("--sweep", metavar="NAME=NUMBER,NUMBER", help="the same history once for each value of one figure, a line of "
                                                                 "results each")
    r.add_argument("--pass", dest="passed", action="append", default=[], metavar="WORDS",
                   help="words handed on to the repository's inputs program, in one quoted piece, such as \"--save PG19\" "
                        "(repeatable)")
    r.add_argument("--inputs", metavar="FILE", help="read the history from this JSON file instead of running the inputs program: "
                                                    "a history kept with --keep and changed by hand, to ask what if")
    r.add_argument("--keep", metavar="FILE", help="also write the history gathered to this file")
    r.add_argument("--place", help="in the table of places, only those whose name matches; * and ? are wildcards")
    r.add_argument("--top", type=int, default=30, help="rows in each table, and periods shown (default 30)")
    f = sub.add_parser("figures", parents=[common], help="the rule's figures: each at the rule's own value and the owner's, with the "
                                                         "round steps a page's slider stops at and the range swept so far")
    f.add_argument("name", help="the replay's name, as list gives it")
    c = sub.add_parser("compare", parents=[common], help="the same history run twice, at the figures in use now and with some "
                                                         "changed: period by period, and which places turned")
    c.add_argument("name", help="the replay's name, as list gives it")
    c.add_argument("--set", action="append", default=[], metavar="NAME=NUMBER", help="a figure changed in the second run "
                                                                                     "(repeatable)")
    c.add_argument("--rule-own", action="store_true", help="run the first at the rule's own figures, leaving out the owner's")
    c.add_argument("--pass", dest="passed", action="append", default=[], metavar="WORDS",
                   help="words handed on to the repository's inputs program, in one quoted piece (repeatable)")
    c.add_argument("--inputs", metavar="FILE", help="read the history from this JSON file instead of running the inputs program")
    c.add_argument("--keep", metavar="FILE", help="also write the history gathered to this file")
    c.add_argument("--top", type=int, default=30, help="rows in each table, and periods shown (default 30)")
    o = sub.add_parser("own", parents=[common], help="the owner's own figures, kept in a file of the repository's choosing that "
                                                     "its game reads: shown, or with --set and --write, changed")
    o.add_argument("name", help="the replay's name, as list gives it")
    o.add_argument("--set", action="append", default=[], metavar="NAME=NUMBER", help="a figure to keep as the owner's own "
                                                                                     "(repeatable)")
    o.add_argument("--remove", action="append", default=[], metavar="NAME", help="a figure to give back to the rule (repeatable)")
    o.add_argument("--write", action="store_true", help="write the file; default only shows what it would hold")
    h = sub.add_parser("history", parents=[common], help="the latest run of a replay over its whole history, as pictures: the "
                                                         "whole against its trend, each time it left its ordinary state and why, "
                                                         "and each group")
    h.add_argument("name", nargs="?", help="the replay's name (default: the newest run kept)")
    h.add_argument("--top", type=int, default=30, help="rows in the table of groups (default 30)")
    return p


def main(argv=None, out=None, run=subprocess.run):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root).resolve()
    try:
        if args.report == "history":
            runs = kept_runs()
            chosen = [pair for pair in runs if pair[1]["replay"].get("name") == args.name] if args.name else runs[:1]
            if not chosen:
                raise ReplayError((f"No run of {args.name} is kept" if args.name else "No replay run is kept yet")
                                  + ": `replay run NAME --root REPO` keeps one as it runs.")
            path, kept = chosen[0]
            report = report_history(kept, [k for p, k in runs if p != path], max(1, args.top))
            whole = kept["result"].get("whole") or {"states": []}
            data = {"replay": kept["replay"].get("name"), "kept": kept.get("kept"), "periods": len(kept["periods"]),
                    "episodes": [{"state": kept["result"]["states"][s], "from": kept["periods"][a], "to": kept["periods"][b]}
                                 for s, a, b in episodes(whole["states"], len(kept["result"]["states"]))]}
            out.write((envelope_text("replay", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
            return EXIT_OK
        replays = load(root)
        if args.report == "list":
            report = Report("Replays: histories a repository can run through its own rules")
            if not replays:
                report.lines.append(f"This repository has none: it has no {CONFIG}.")
            else:
                report.section("Replays", Table(["Name", "What it replays"], [[r["name"], r["title"]] for r in replays]))
            data = {"replays": replays}
        else:
            replay = next((r for r in replays if r["name"] == args.name), None)
            if replay is None:
                raise ReplayError(f"No replay is named {args.name}" + (": " + ", ".join(r["name"] for r in replays) + "."
                                                                        if replays else f"; this repository has no {CONFIG}."))
        if args.report == "figures":
            build(replay, root, run)
            owned = own(replay, root, run=run)
            owned = owned if owned and owned["figures"] else None
            rows = figure_rows(replay, rule_figures(replay, root, run), owned["figures"] if owned else {})
            report = report_figures(replay, rows, owned)
            data = {"replay": replay["name"], "figures": rows, "own": owned and owned["path"],
                    "keeps": bool(replay["own"])}
        elif args.report == "own":
            if not replay["own"]:
                raise ReplayError(f"Replay {replay['name']} names no own program in {CONFIG}: the owner's figures cannot be kept.")
            changes = parse_figures(args.set)
            if changes:
                build(replay, root, run)
                unknown = sorted(set(changes) - set(rule_figures(replay, root, run)))
                if unknown:
                    raise ReplayError("The rule has no figure named " + ", ".join(unknown) + ".")
            found = own(replay, root, changes, args.remove, run)
            written = bool(args.write and (changes or args.remove))
            if written:
                write_own(root, found)
            report = report_own(replay, found, args.write, written)
            data = {"replay": replay["name"], "path": found["path"], "figures": found["figures"], "text": found["text"],
                    "written": written, "outside": [{"name": n, "value": v, "least": lo, "most": hi}
                                                    for n, v, lo, hi in outside(replay, found["figures"])]}
        elif args.report == "compare":
            changes = parse_figures(args.set)
            if args.inputs:
                inputs = _json(Path(args.inputs).read_text(encoding="utf-8"), args.inputs)
            else:
                inputs = gather(replay, root, [word for piece in args.passed for word in shlex.split(piece)], run)
            if args.keep:
                Path(args.keep).write_text(json.dumps(inputs), encoding="utf-8")
            build(replay, root, run)
            owned = None if args.rule_own else own(replay, root, run=run)
            base = owned["figures"] if owned else {}
            kept = play(replay, root, inputs, base, run)
            changed = play(replay, root, inputs, {**base, **changes}, run)
            data = compare_data(replay, inputs, kept, changed, base, changes)
            report = report_compare(replay, inputs, data, max(1, args.top))
        elif args.report == "run":
            figures = parse_figures(args.set)
            sweep = parse_sweep(args.sweep) if args.sweep else None
            if args.inputs:
                inputs = _json(Path(args.inputs).read_text(encoding="utf-8"), args.inputs)
            else:
                inputs = gather(replay, root, [word for piece in args.passed for word in shlex.split(piece)], run)
            if args.keep:
                Path(args.keep).write_text(json.dumps(inputs), encoding="utf-8")
            build(replay, root, run)
            if sweep:
                runs = [(value, play(replay, root, inputs, {**figures, sweep[0]: value}, run)) for value in sweep[1]]
                report = report_sweep(replay, inputs, sweep[0], runs)
                data = {"replay": replay["name"], "figure": sweep[0],
                        "runs": [{"value": value, "figures": result.get("figures", {}), **summary(result)} for value, result in runs]}
            else:
                result = play(replay, root, inputs, figures, run)
                report = report_run(replay, inputs, result, figures, args.place, max(1, args.top))
                try:
                    keep_run(replay, inputs, result, figures, root, bool(args.inputs))
                    report.lines.append(f"Kept for `replay history {replay['name']}`, which shows it over the whole history.")
                except OSError as problem:
                    report.lines.append(f"Not kept for `replay history`: {problem}")
                data = {"replay": replay["name"], "periods": inputs["periods"], "result": result, **summary(result)}
    except ReplayError as problem:
        print(redact(str(problem)), file=sys.stderr)
        return EXIT_FAILED
    except OSError as problem:
        print(redact(f"A file could not be read or written: {problem}"), file=sys.stderr)
        return EXIT_FAILED
    out.write((envelope_text("replay", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"run": {"effect": RUNS, "note": "runs the two programs the repository names for the replay; --keep writes "
                                                         "the one file you name, and the run is kept in the kit's cache for history"},
                        "history": {"question": "What has the latest replay's world been through?", "scope": "machine",
                                    "note": "reads the run kept in the kit's cache; needs no repository"},
                        "list": {"note": "needs a repository with config/replays.json"},
                        "figures": {"effect": RUNS, "note": "runs the replay's build, its runner over an empty history and its own "
                                                            "program, which only answers"},
                        "compare": {"effect": RUNS, "note": "runs the two programs the repository names for the replay, and its own "
                                                            "program; --keep writes the one file you name"},
                        "own": {"effect": RUNS, "note": "runs the replay's own program, which only answers; --write writes the one "
                                                        "file it names, inside the repository"}}}
