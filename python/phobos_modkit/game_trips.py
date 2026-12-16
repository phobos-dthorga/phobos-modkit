"""game-runs' round trips (1.274.0): the game puts places away and brings them back on a copy of the player's save, many times, and
writes a print of each place before and after every trip; the tools compare them with place_trips.

A kind of run with `"save": true` lists them under `trips`, one line each:

    {"key": "cabins", "select": "cabin", "times": 100}

`key` names it; `select` and `times` are passed to the game in the run's `request.txt` as `trip KEY select=... times=N` (what
`select` names is the game's own: in phobos-rimworld, D'thorga Framework's `RoomTrips`, a kind of host registered there, with * for
any letters). The game writes every print as one JSON a line into `trips.jsonl` (place_trips' format 1; each print's `place` is the
trip's key, a colon and the place's own name, "cabins: cabin of Osprey"), and the tools judge them: a trip that came back changed, a trip refused, the whole run's drift, and
a trip line that found nothing to put away are each a finding of the run, so they hold the mod's upload as any run's finding does.
"""
from __future__ import annotations

from pathlib import Path
import re

from . import place_trips

TRIPS_FILE = "trips.jsonl"
KEY = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
TIMES = 100                      # trips a line asks for when it says none (SB6: "a hundred times")
MOST_TIMES = 1000


class TripsConfigError(ValueError):
    pass


def trips_of(run_kind):
    """A kind's trips, checked: [{key, select, times}]."""
    found, seen = [], set()
    for one in run_kind.get("trips") or []:
        key = str(one.get("key") or "") if isinstance(one, dict) else ""
        if not KEY.match(key) or key in seen:
            raise TripsConfigError(f"a trip needs a key of lower-case letters, digits and dashes, each once: {one!r}")
        if not one.get("select"):
            raise TripsConfigError(f"trip {key} needs select, what the game puts away")
        times = one.get("times", TIMES)
        if not isinstance(times, int) or not 1 <= times <= MOST_TIMES:
            raise TripsConfigError(f"trip {key}: times is a whole number from 1 to {MOST_TIMES}")
        seen.add(key)
        found.append({"key": key, "select": str(one["select"]), "times": times})
    return found


def request_lines(trips):
    return [f"trip\t{t['key']}\tselect={t['select']}\ttimes={t['times']}" for t in trips]


def clear(written):
    (Path(written) / TRIPS_FILE).unlink(missing_ok=True)


def _finding(headline, why, ident):
    return {"level": "ERROR", "headline": headline, "count": 1, "line": 0, "id": ident, "mods": [], "marks": [], "why": why}


def collect(written, trips):
    """(what the run's round trips came to, for the result; findings in game-runs' shape)."""
    path = Path(written) / TRIPS_FILE
    if not path.is_file():
        return ({"told": False, "places": [], "clean": False},
                [_finding(f"The game wrote no {TRIPS_FILE}, so no round trip was judged", "the run did not finish its trips",
                          "trips-not-written")])
    try:
        prints = place_trips.read_run(path)
    except place_trips.TripsError as problem:
        return ({"told": True, "places": [], "clean": False},
                [_finding(f"{TRIPS_FILE} cannot be read: {problem}", "the game wrote prints the tools cannot read", "trips-unreadable")])
    judged = place_trips.judge_run(prints)
    findings = []
    for trip in trips:
        if not any(p["place"].startswith(trip["key"] + ":") or p["place"] == trip["key"] for p in judged):
            findings.append(_finding(f"Round trip {trip['key']}: nothing on the save matched select={trip['select']}",
                                     "nothing was put away, so nothing was checked", f"trip-{trip['key']}-nothing"))
    for place in judged:
        if place["differing"]:
            first = place["differing"][0]
            findings.append(_finding(f"Round trip of {place['place']}: {len(place['differing'])} of {place['trips']} trips came back "
                                     f"changed; the first, trip {first['trip']}: " + "; ".join(
                                         f"{d['change']} {d['id']} ({d['def']})" for d in first["differences"][:3]),
                                     "a place put away and brought back must come back exactly", "trip-differs"))
        if place["refused"]:
            findings.append(_finding(f"Round trip of {place['place']}: {len(place['refused'])} trip(s) refused, the first: "
                                     f"{place['refused'][0]['why']}", "every trip asked for should run", "trip-refused"))
        if place["drift"] and not place["differing"]:
            findings.append(_finding(f"Round trip of {place['place']}: the first print and the last differ by {len(place['drift'])}",
                                     "small losses over many trips add up", "trip-drift"))
    return {"told": True, "places": judged, "clean": place_trips.run_is_clean(judged) and not findings}, findings


def summary_rows(result):
    """Rows for game-runs' report: place, things, trips, exact, differing, refused, drift."""
    return [[p["place"], p["things"], p["trips"], p["clean"], len(p["differing"]), len(p["refused"]), len(p["drift"])]
            for p in (result or {}).get("places") or []]
