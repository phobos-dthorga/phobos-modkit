"""works: what is being built in stages in one save, what each waits for, and what wears and waits for a refit (1.347.0).

First built for phobos-rimworld's strategic submarine (its docs/development/strategic-submarine-yard.md, YD30a: "where is her build up
to, and what does it wait for?"). **Everything here is game-free**: a game's adapter reads its save and hands over a **snapshot** in the
shape below; RimWorld's is `rimworld-save works`, which reads where a repository's mods save them from its `config/works.json`.

**A snapshot** (format 1):

    {"format": 1,
     "works": [{"id": "Frame123", "name": "a great hull", "place": "Amber Eyrie", "spot": "map 0 at 12, 30", "ours": true, "before": 0,
                "done": 1, "share": 0.4, "paid": false, "brought": {"Section": 9},
                "stages": [{"name": "laying down", "days": 10.0, "needs": {"Section": 2}}, {"name": "her hulls", "days": 50.0,
                            "needs": {"Section": 16}}]}],
     "wear": [{"id": "Hull7", "name": "Audeamus", "place": "Amber Eyrie", "ours": true,
               "parts": [{"id": "Motors/wear", "name": "motors", "worn": 0.62, "due": 0.5, "dock": false, "days": 9.0,
                          "needs": {"Steel": 60}}]}],
     "goods": {"Section": "hull section"}, "notes": []}

`done` is how many of `stages` stand, `share` how much of the next one's work is done (0 to 1), and `brought` what lies ready for it;
`paid` says that stage's goods were all taken already, whatever `brought` holds. `before` counts stages that stood before these, under
another name (a frame that became a hull), and only moves the numbers a person sees. `spot` is where it stands, in any words two
works on one spot would share. `worn` runs from 0 to 1, `due` is where a refit
is due, `dock` whether it can only be done in a dock, `days` a whole refit's work by one person.

**The report**: each work under way with its stage, its goods, its work and the one thing it waits for; what each still takes; what
stands finished; what wears, by how near its refit; and, worth a look, a stage worked on before its goods were all there, more goods
than a stage takes, a share or a count outside what it can be, and two works on one spot (a frame that should have gone when its hull
was put there).
"""
from __future__ import annotations

from .report import Bullets, Fact, Finding, Findings, Report, Table

FORMAT = 1


class WorksError(ValueError):
    """What is wrong with a snapshot, in words."""


def _counts(value):
    return {str(k): int(n) for k, n in (value or {}).items()}


def read_snapshot(value):
    """The snapshot, checked: WorksError, in words, when it is not one."""
    if not isinstance(value, dict) or value.get("format") != FORMAT:
        raise WorksError(f"a works snapshot must be an object of format {FORMAT}")
    works, wear = [], []
    for number, work in enumerate(value.get("works") or []):
        if not isinstance(work, dict) or not isinstance(work.get("stages"), list):
            raise WorksError(f"work {number + 1} must be an object with its stages")
        stages = [{"name": str(s.get("name") or f"stage {i + 1}"), "days": float(s.get("days") or 0.0), "needs": _counts(s.get("needs"))}
                  for i, s in enumerate(work["stages"])]
        works.append({"id": str(work.get("id") or number + 1), "name": str(work.get("name") or work.get("id")), "place": str(work.get("place") or ""),
                      "spot": str(work.get("spot") or ""), "ours": work.get("ours"), "before": int(work.get("before") or 0), "done": int(work.get("done") or 0),
                      "share": float(work.get("share") or 0.0), "paid": bool(work.get("paid")), "brought": _counts(work.get("brought")), "stages": stages})
    for number, thing in enumerate(value.get("wear") or []):
        if not isinstance(thing, dict):
            raise WorksError(f"what wears {number + 1} must be an object")
        parts = [{"id": str(p.get("id") or i + 1), "name": str(p.get("name") or p.get("id")), "worn": float(p.get("worn") or 0.0),
                  "due": p.get("due"), "dock": bool(p.get("dock")), "days": p.get("days"), "needs": _counts(p.get("needs"))}
                 for i, p in enumerate(thing.get("parts") or [])]
        wear.append({"id": str(thing.get("id") or number + 1), "name": str(thing.get("name") or thing.get("id")), "place": str(thing.get("place") or ""),
                     "ours": thing.get("ours"), "parts": parts})
    return {"format": FORMAT, "works": works, "wear": wear, "goods": {str(k): str(v) for k, v in (value.get("goods") or {}).items()},
            "notes": [str(n) for n in value.get("notes") or []]}


def stage_of(work):
    """The stage under way, or None once every one stands."""
    return work["stages"][work["done"]] if 0 <= work["done"] < len(work["stages"]) else None


def missing(work):
    """{good: count} the stage under way still waits for."""
    stage = stage_of(work)
    if stage is None or work["paid"]:
        return {}
    return {good: count - work["brought"].get(good, 0) for good, count in stage["needs"].items() if count > work["brought"].get(good, 0)}


def later(work):
    """{good: count} of every stage after the one under way."""
    found = {}
    for stage in work["stages"][work["done"] + 1:]:
        for good, count in stage["needs"].items():
            found[good] = found.get(good, 0) + count
    return found


def waits(work):
    """The one thing a work waits for: `goods`, `builders`, or `nothing` once it stands."""
    if stage_of(work) is None:
        return "nothing"
    return "goods" if missing(work) else "builders"


def days_left(work):
    """The person-days of work still in it."""
    stage = stage_of(work)
    if stage is None:
        return 0.0
    return stage["days"] * (1.0 - min(max(work["share"], 0.0), 1.0)) + sum(s["days"] for s in work["stages"][work["done"] + 1:])


def looks(snapshot):
    """What is worth a look: [{what, id, text}], in the snapshot's order."""
    found = []

    def look(what, thing, text):
        found.append({"what": what, "id": thing["id"], "text": text})
    for work in snapshot["works"]:
        name = f"{work['name']} ({work['id']})"
        if not work["stages"]:
            look("no-stages", work, f"{name} has no stages in the data read, so what it takes is not known")
            continue
        if not 0 <= work["done"] <= len(work["stages"]):
            look("done", work, f"{name} has {work['done']} stages standing, of {len(work['stages'])}")
        if not 0.0 <= work["share"] <= 1.0:
            look("share", work, f"{name}'s stage is {work['share']:.0%} done")
        stage = stage_of(work)
        if stage is None:
            continue
        if work["share"] > 0.0 and missing(work):
            look("worked-early", work, f"{name} is {work['share']:.0%} through {stage['name']}, whose goods are not all there: "
                                       "they were taken out, or the stage asks for more than it did")
        extra = [good for good, count in work["brought"].items() if count > stage["needs"].get(good, 0)] if not work["paid"] else []
        if extra:
            look("too-much", work, f"{name} holds more than {stage['name']} takes: {', '.join(snapshot['goods'].get(g, g) for g in extra)}")
    standing = {}
    for work in snapshot["works"]:
        first = standing.setdefault(work["spot"], work) if work["spot"] else work
        if first is not work:
            look("same-spot", work, f"{work['name']} ({work['id']}) stands on the same spot as {first['name']} ({first['id']}): {work['spot']}")
    for thing in snapshot["wear"]:
        for part in thing["parts"]:
            if not 0.0 <= part["worn"] <= 1.0:
                look("worn", thing, f"{thing['name']}'s {part['name']} is {part['worn']:.0%} worn")
    return found


def _goods(snapshot, counts):
    return ", ".join(f"{count:,} {snapshot['goods'].get(good, good)}" for good, count in counts.items())


def _is_due(part):
    return part["due"] is not None and part["worn"] >= float(part["due"])


def report(snapshot, top=30):
    """The works and the wear, as a Report, with the snapshot and its looks for a program as `extra_data`."""
    snapshot = read_snapshot(snapshot)
    works, found = snapshot["works"], looks(snapshot)
    under_way = [w for w in works if stage_of(w) is not None]
    finished = [w for w in works if w["stages"] and stage_of(w) is None]
    due = [(t, p) for t in snapshot["wear"] for p in t["parts"] if _is_due(p)]
    rep = Report("Works in stages")
    rep.facts.append(Fact("Under way", f"{len(under_way)}"))
    rep.facts.append(Fact("Finished", f"{len(finished)}"))
    if snapshot["wear"]:
        rep.facts.append(Fact("Refits due", f"{len(due)}, on {len({t['id'] for t, _ in due})} of {len(snapshot['wear'])}"))
    rep.lines.append("Read from the save as it was written; what each stage takes is read from the mods' own data as it is now.")
    items = [Finding(f"{w['name']} waits for " + (f"{_goods(snapshot, missing(w))} for {stage_of(w)['name']}" if waits(w) == "goods"
                                                  else f"its builders: {stage_of(w)['name']}, {w['share']:.0%} done"), role="observed")
             for w in under_way][:4]
    items += [Finding(look["text"], role="risk") for look in found[:max(0, 6 - len(items))]]
    if items:
        rep.blocks.append(Findings(items))
    rows = []
    for w in under_way:
        stage, need = stage_of(w), sum(stage_of(w)["needs"].values())
        have = need - sum(missing(w).values())
        rows.append([w["name"], w["place"], f"{w['before'] + w['done'] + 1} of {w['before'] + len(w['stages'])}: {stage['name']}",
                     "all taken" if w["paid"] else f"{have:,} of {need:,}", f"{w['share']:.0%}", f"{days_left(w):.0f}", waits(w), w["id"]])
    rep.section("Under way", Table(["Work", "Where", "Stage", "Goods there", "Stage's work", "Person-days left", "Waits for", "ID"], rows[:top],
                                   total=len(rows)) if rows else Bullets(["Nothing is being built in stages."]))
    rows = []
    for w in under_way:
        rows.append([w["name"], _goods(snapshot, missing(w)) or "nothing more", _goods(snapshot, later(w)) or "nothing: it is the last"])
    if rows:
        rep.section("What they still take", Table(["Work", "This stage", "Later stages"], rows[:top], total=len(rows), widths={1: 300, 2: 500}))
    if finished:
        rep.section("Finished", Bullets([f"{w['name']}, {w['place']}" if w["place"] else w["name"] for w in finished[:top]]))
    rows = []
    for t in snapshot["wear"]:
        for p in sorted(t["parts"], key=lambda p: (-(p["worn"] / float(p["due"]) if p["due"] else p["worn"]), p["name"])):
            state = "due now" if _is_due(p) else ("" if p["due"] is None else f"due at {float(p['due']):.0%}")
            rows.append([t["name"], t["place"], p["name"], f"{p['worn']:.0%}", state, "in the dock" if p["dock"] else "at a berth",
                         _goods(snapshot, p["needs"]), "" if p["days"] is None else f"{float(p['days']):.0f}"])
    if rows:
        rep.section("What wears", Table(["What", "Where", "Part", "Worn", "Refit", "Done", "Takes", "Days if worn out"], rows[:top], total=len(rows)))
    rep.section("Worth a look", Bullets([look["text"] for look in found[:top]]) if found
                else Bullets(["Nothing: every stage under way holds no more than it takes, and none was worked on before its goods were there."]))
    if snapshot["notes"]:
        rep.section("Worth knowing", Bullets(snapshot["notes"]))
    rep.extra_data = {"snapshot": snapshot, "looks": found,
                      "works": [{"id": w["id"], "waits": waits(w), "missing": missing(w), "later": later(w), "daysLeft": round(days_left(w), 2)} for w in works],
                      "counts": {"underWay": len(under_way), "finished": len(finished), "refitsDue": len(due), "looks": len(found)}}
    return rep
