"""Working out a plugin's chart (1.173.0): one report of the kit's is run, one of its tables taken, and the plugin's sums done on it row
by row. `plugins/parts.py` says what such a file may hold. The Companion asks for this with `plugins chart`.

**A number that is missing is never counted as nothing**: a sum of it has no value either, and neither has one divided by nothing.
"""
from __future__ import annotations

import json
import math

from ..manifest import READS, manifest as read_manifest
from ..mcp import run_report
from ..report import CHART_ROLES, Chart, ChartSeries, Fact, Report, Table
from . import parts
from .form import Refused

MACHINE = "machine"
ROWS = 5000
WIDTH = 4               # the digits kept after the point in the table; the charts are drawn from the whole number
ROLES = ("accent", "comparison", "observed", "success", "neutral", "risk")
assert set(ROLES) == set(CHART_ROLES)


def source(chart, held=None):
    """The report it is worked out from, as the manifest has it: one the Companion itself may offer for that game, that only reads."""
    reads = chart["reads"]
    named = " ".join(filter(None, (reads["command"], reads.get("report"))))
    held = read_manifest() if held is None else held
    for command in held["commands"]:
        if command["name"] != reads["command"]:
            continue
        for report in command["reports"]:
            if report["name"] != reads.get("report"):
                continue
            for_it = command["game"] == chart.get("game") if command["game"] else report.get("scope") == MACHINE
            if not for_it or report["effect"] != READS or not report.get("question") or any(o["required"] for o in report["options"]):
                raise Refused(f"the tool kit's report {named} is not one that may be read for it: it must be listed on Reports, for the "
                              "same game, and only read")
            return report
    raise Refused(f"the tool kit has no report {named}")


def answered(chart, declared, run=run_report):
    """The report's own answer: its envelope."""
    reads = chart["reads"]
    options = {option["name"]: option for option in declared["options"]}
    argv = [reads["command"], *filter(None, [reads.get("report")]), "--json"]
    if options.get("--json", {}).get("kind") not in (None, "flag"):
        argv.append("-")
    if "--top" in options:
        argv.append(f"--top={ROWS}")
    _, said, heard = run(argv, None)
    try:
        answer = json.loads(said)
        answer["report"]["sections"], answer["report"]["blocks"]
    except (ValueError, TypeError, KeyError):
        raise Refused(f"the report it is worked out from did not answer: {heard.strip()[-600:] or 'it said nothing'}") from None
    return answer


def table_of(chart, report):
    """The table it is worked out from: the first with every heading it names, under the heading it names if any."""
    wanted = [chart["label"], *(column["heading"] for column in chart["columns"])]
    under = chart.get("table")
    places = [(None, report["blocks"]), *((section["heading"], section["blocks"]) for section in report["sections"])]
    tables = [block for heading, blocks in places if under is None or heading == under for block in blocks if block["type"] == "table"]
    found = next((table for table in tables if all(heading in table["headers"] for heading in wanted)), None)
    if found is None:
        raise Refused(f"the report has no table with {', '.join(wanted)}" + (f" under {under}" if under else "")
                      + ". It may have changed since the plugin was made, or have nothing to show just now")
    return found


def worked(chart, table):
    """[(a row's label, {name: its value or None})], in the order and as many as the chart keeps."""
    place = {heading: at for at, heading in reversed(list(enumerate(table["headers"])))}
    rows = [(str(cells[place[chart["label"]]] if cells[place[chart["label"]]] is not None else ""),
             {column["name"]: values[place[column["heading"]]] for column in chart["columns"]})
            for cells, values in zip(table["rows"], table["values"])]
    for one in chart.get("sums", []):
        _add_sum(one, [values for _, values in rows])
    by = chart.get("by")
    if by is not None:
        rows.sort(key=lambda row: (row[1][by] is None, -(row[1][by] or 0)))
    rows = rows[:chart.get("first") or parts.FIRST]
    # A report lists the newest first, and a line is read from the oldest on.
    return rows[::-1] if chart.get("backwards") else rows


def _add_sum(one, rows):
    if one["do"] == "total":
        there = [row[one["of"][0]] for row in rows if row[one["of"][0]] is not None]
        whole = _sound(math.fsum, there) if there else None
        for row in rows:
            row[one["name"]] = whole
        return
    for row in rows:
        row[one["name"]] = _done(one, [row[name] for name in one["of"]])


def _done(one, of):
    if None in of:
        return None
    do, times = one["do"], one.get("times")
    if do == "divide":
        return _sound(lambda two: two[0] / two[1] * (1 if times is None else times), of) if of[1] else None
    if do == "scale":
        return _sound(lambda one: one[0] * times, of)
    return _sound({"add": sum, "subtract": lambda two: two[0] - two[1], "multiply": math.prod}[do], of)


def _sound(do, of):
    """What it comes to, or None for a number too large to be one."""
    try:
        value = float(do(of))
    except OverflowError:
        return None
    return value if math.isfinite(value) else None


def report(chart, answer, declared):
    """(the report the Companion shows, its data)."""
    table = table_of(chart, answer["report"])
    rows = worked(chart, table)
    found = Report(chart["question"], facts=[Fact("Worked out from", declared["question"])])
    kept, there, total = len(rows), len(table["rows"]), table["total"]
    if there < total:
        found.lines.append(f"Worked out from the first {there:,} of the {total:,} rows that report has.")
    if not rows:
        found.lines.append("That report's table has no rows just now.")
    for one in chart["charts"] if rows else []:
        shown = [(each, [values[each["of"]] for _, values in rows]) for each in one["shows"]]
        if all(value is None for _, values in shown for value in values):
            found.lines.append(f"{one['title']}: none of the rows has a number for it.")
            continue
        found.blocks.append(Chart(
            title=one["title"], description=one["description"], kind=one["kind"], unit=one.get("unit") or "",
            stacked=one.get("stacked", False), categories=[label for label, _ in rows],
            series=[ChartSeries(each["title"], values, role=each.get("role") or ROLES[at % len(ROLES)])
                    for at, (each, values) in enumerate(shown)]))
    sums = chart.get("sums", [])
    titles = [column["heading"] for column in chart["columns"]]
    titles += [f"{one['title']} ({one['unit']})" if one.get("unit") else one["title"] for one in sums]
    names = [one["name"] for one in [*chart["columns"], *sums]]
    if rows:
        found.section("Every number", Table([chart["label"], *titles], [
            [label, *(None if values[name] is None else round(values[name], WIDTH) for name in names)] for label, values in rows],
            total=there, more="the plugin keeps no more"))
    return found, {"reads": {**chart["reads"], "question": declared["question"]}, "rows": kept, "of": there, "total": total}
