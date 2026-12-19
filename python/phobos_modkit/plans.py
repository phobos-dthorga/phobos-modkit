"""plans: a game's plans of attack and what each side knows, from one save, for any game whose mods keep them (1.290.0).

First built for phobos-rimworld's faction attacks (docs/development/faction-attacks.md there, FA121: "which plans are afoot, at what
stage, for what cause; what each faction knows of the colony, since when and how"). **Everything here is game-free**: a game's
adapter reads its save and hands over a **snapshot** in the shape below; RimWorld's is `rimworld-save plans`, which reads where a
repository's mods save them from that repository's `config/operations.json`.

**A snapshot** (format 1):

    {"format": 1, "tick": 74040000, "ticksPerDay": 60000,
     "plans": [{"id": 7, "sender": {"kind": "faction", "id": "39", "name": "The Cannibal Lineup", "standing": true},
                "from": {"kind": "place", "id": "521", "name": "Konohassett", "standing": true},
                "target": {"kind": "map", "id": "0", "name": "Amber Eyrie", "standing": true},
                "reason": "PhobosFramework_ReasonRaiding", "cause": "they live by raiding", "stage": "Gather", "state": "afoot",
                "since": 73900000, "tiles": 41.5, "stages": [["Look", 73780000], ["Gather", 73900000]],
                "commander": "", "campaign": null}],
     "facts": [{"knower": {"kind": "faction", "id": "39", "name": "The Cannibal Lineup", "standing": true},
                "subject": {"kind": "map", "id": "0", "name": "Amber Eyrie", "standing": true},
                "way": "PhobosRadio_WayPictured", "learned": 73000000, "until": null, "sure": 1.0, "detail": [12, 40]}]}

A plan's `state` is `afoot`, `struck` (it became an attack) or `ended` (it came to nothing); `standing` says whether what a plan or a
fact names is still in the save (false: gone; null: the adapter could not tell). A fact's `until` is null when it lasts until replaced.
A `plan` subject's `id` is a plan's own `id`.

**The report**: the plans afoot, those that struck and those that ended, each plan's stages with their days, what each knower holds,
and what was learned of each plan; and, worth a look but never a fault, a plan afoot whose sender, sending place or target is gone,
whose stage is not the last it reached or whose stages run backwards in time, and a fact about a plan or a knower no longer kept. A
state the game's own rules say is impossible inside one plan is a repository's save check, not this report's.
"""
from __future__ import annotations

from collections import Counter

from .report import Bullets, Fact, Finding, Findings, Report, Table

FORMAT = 1
AFOOT, STRUCK, ENDED = "afoot", "struck", "ended"
STATES = (AFOOT, STRUCK, ENDED)
STATE_WORDS = {AFOOT: "afoot", STRUCK: "became an attack", ENDED: "came to nothing"}


class PlansError(ValueError):
    """What is wrong with a snapshot, in words."""


def _named(value, where):
    if not isinstance(value, dict) or "kind" not in value or "id" not in value:
        raise PlansError(f"{where} must be an object with a kind and an id")
    return {"kind": str(value["kind"]), "id": str(value["id"]), "name": str(value.get("name") or value["id"]),
            "standing": value.get("standing")}


def read_snapshot(value):
    """The snapshot, checked: PlansError, in words, when it is not one."""
    if not isinstance(value, dict) or value.get("format") != FORMAT:
        raise PlansError(f"a plans snapshot must be an object of format {FORMAT}")
    plans, facts = [], []
    for number, plan in enumerate(value.get("plans") or []):
        where = f"plan {number + 1}"
        if not isinstance(plan, dict) or plan.get("state") not in STATES:
            raise PlansError(f"{where} must have a state, one of {', '.join(STATES)}")
        stages = []
        for stage in plan.get("stages") or []:
            if not isinstance(stage, (list, tuple)) or len(stage) != 2:
                raise PlansError(f"{where}: each stage is a name and its tick")
            stages.append([str(stage[0]), stage[1] if isinstance(stage[1], int) else None])
        plans.append({"id": plan.get("id"), "sender": _named(plan.get("sender"), f"{where}'s sender"),
                      "from": _named(plan["from"], f"{where}'s place") if plan.get("from") else None,
                      "target": _named(plan.get("target"), f"{where}'s target"), "reason": str(plan.get("reason") or ""),
                      "cause": str(plan.get("cause") or ""), "stage": str(plan.get("stage") or ""), "state": plan["state"],
                      "since": plan.get("since"), "tiles": plan.get("tiles"), "stages": stages,
                      "commander": str(plan.get("commander") or ""), "campaign": plan.get("campaign")})
    for number, fact in enumerate(value.get("facts") or []):
        where = f"fact {number + 1}"
        if not isinstance(fact, dict):
            raise PlansError(f"{where} must be an object")
        detail = fact.get("detail") or []
        facts.append({"knower": _named(fact.get("knower"), f"{where}'s knower"), "subject": _named(fact.get("subject"), f"{where}'s subject"),
                      "way": str(fact.get("way") or ""), "learned": fact.get("learned"), "until": fact.get("until"),
                      "sure": fact.get("sure", 1.0), "detail": list(detail) if isinstance(detail, list) else []})
    tick, per_day = value.get("tick"), value.get("ticksPerDay")
    if not isinstance(per_day, int) or per_day <= 0:
        raise PlansError("a plans snapshot must say how many ticks a day has (ticksPerDay)")
    return {"format": FORMAT, "tick": tick if isinstance(tick, int) else None, "ticksPerDay": per_day, "plans": plans, "facts": facts}


def _day(tick, per_day):
    return None if not isinstance(tick, int) else tick // per_day


def _ago(tick, now, per_day):
    """How long ago a tick was, in days with one decimal, as words."""
    if not isinstance(tick, int) or not isinstance(now, int):
        return "?"
    days = (now - tick) / per_day
    return "now" if abs(days) < 0.05 else (f"{days:.1f} days ago" if days >= 0 else f"in {-days:.1f} days")


def _plan_name(plan):
    where = f" from {plan['from']['name']}" if plan.get("from") else ""
    return f"{plan['sender']['name']}{where}"


def _gone(named):
    return named is not None and named.get("standing") is False


def looks(snapshot):
    """What is worth a look, never a fault: [{what, plan or fact, text}], in the snapshot's order."""
    found = []
    kept = {str(plan["id"]) for plan in snapshot["plans"]}
    for plan in snapshot["plans"]:
        name = f"plan {plan['id']} ({_plan_name(plan)})"
        if plan["state"] == AFOOT:
            for part, words in (("sender", "its sender is no longer in the save"), ("from", "the place it is sent from is gone"),
                                ("target", "its target is gone")):
                if _gone(plan.get(part)):
                    found.append({"what": f"{part}-gone", "plan": plan["id"], "text": f"{name} is afoot, but {words}"})
        if plan["stages"] and plan["stage"] and plan["stages"][-1][0] != plan["stage"]:
            found.append({"what": "stage", "plan": plan["id"],
                          "text": f"{name} is at {plan['stage']}, but the last stage it reached was {plan['stages'][-1][0]}"})
        ticks = [t for _, t in plan["stages"] if isinstance(t, int)]
        if any(b < a for a, b in zip(ticks, ticks[1:])):
            found.append({"what": "order", "plan": plan["id"], "text": f"{name}'s stages run backwards in time"})
    for number, fact in enumerate(snapshot["facts"]):
        subject, knower = fact["subject"], fact["knower"]
        if subject["kind"] == "plan" and subject["id"] not in kept:
            found.append({"what": "plan-gone", "fact": number, "text": f"{knower['name']} knows of plan {subject['id']}, which is no "
                                                                       "longer kept"})
        if _gone(knower):
            found.append({"what": "knower-gone", "fact": number, "text": f"a fact of {fact['way'] or 'no way'} is held by "
                                                                         f"{knower['name']}, who is no longer in the save"})
    return found


def _stage_line(plan, per_day):
    return " → ".join(f"{name} (day {_day(tick, per_day)})" if isinstance(tick, int) else name for name, tick in plan["stages"]) or "?"


def report(snapshot, top=30):
    """The plans and what is known, as a Report, with the snapshot and its looks for a program as `extra_data`."""
    snapshot = read_snapshot(snapshot)
    now, per_day = snapshot["tick"], snapshot["ticksPerDay"]
    plans, facts = snapshot["plans"], snapshot["facts"]
    counts = Counter(plan["state"] for plan in plans)
    found = looks(snapshot)
    rep = Report("Plans of attack and what is known")
    rep.facts.append(Fact("Plans", f"{len(plans)} kept: {counts[AFOOT]} afoot, {counts[STRUCK]} became attacks, {counts[ENDED]} came to nothing"))
    rep.facts.append(Fact("Facts", f"{len(facts)}, held by {len({(f['knower']['kind'], f['knower']['id']) for f in facts})} knowers"))
    if now is not None:
        rep.facts.append(Fact("Day", f"{_day(now, per_day):,}"))
    rep.lines.append("Read from the save as it was written: a plan is kept only while it is afoot and for a few after it ends, so this "
                     "is no full history. A look below is worth checking, never proof of a fault.")
    items = [Finding(f"{_plan_name(p)}: {p['stage']} for {_ago(p['since'], now, per_day).replace(' ago', '')}, "
                     f"against {p['target']['name']}" + (f", {p['cause']}" if p["cause"] else ""), role="risk")
             for p in plans if p["state"] == AFOOT][:5]
    items += [Finding(look["text"], role="neutral") for look in found[:max(0, 5 - len(items))]]
    if items:
        rep.blocks.append(Findings(items))

    afoot = [p for p in plans if p["state"] == AFOOT]
    rows = [[p["id"], p["sender"]["name"], p["from"]["name"] if p.get("from") else "", p["stage"], _ago(p["since"], now, per_day),
             p["target"]["name"], p["cause"] or p["reason"], "" if p["tiles"] is None else f"{float(p['tiles']):.0f}"] for p in afoot]
    rep.section("Plans afoot", Table(["Plan", "Who", "From", "Stage", "Since", "Against", "Cause", "Tiles"], rows[:top], total=len(rows))
                if rows else Bullets(["No plan is afoot."]))

    ended = [p for p in plans if p["state"] != AFOOT]
    rows = []
    for p in ended:
        first = next((t for _, t in p["stages"] if isinstance(t, int)), None)
        last = p["stages"][-1][1] if p["stages"] else None
        lasted = f"{(last - first) / per_day:.1f}" if isinstance(first, int) and isinstance(last, int) else "?"
        rows.append([p["id"], p["sender"]["name"], p["from"]["name"] if p.get("from") else "", STATE_WORDS[p["state"]],
                     _ago(last, now, per_day), lasted, p["target"]["name"], p["cause"] or p["reason"]])
    rep.section("Plans ended", Table(["Plan", "Who", "From", "How it ended", "When", "Days it lasted", "Against", "Cause"], rows[:top],
                                     total=len(rows)) if rows else Bullets(["No ended plan is kept."]))

    if plans:
        rep.section("Each plan's stages", Table(["Plan", "Who", "Stages"], [[p["id"], _plan_name(p), _stage_line(p, per_day)]
                                                                             for p in plans][:top], total=len(plans)))

    by_knower = Counter((f["knower"]["kind"], f["knower"]["name"]) for f in facts)
    rows = [[name, kind, count, ", ".join(sorted({f["way"] for f in facts if (f["knower"]["kind"], f["knower"]["name"]) == (kind, name)}))]
            for (kind, name), count in sorted(by_knower.items(), key=lambda item: (-item[1], item[0][1]))]
    rep.section("Who knows what", Table(["Knower", "Kind", "Facts", "Ways"], rows[:top], total=len(rows))
                if rows else Bullets(["No fact is kept."]))

    rows = []
    for f in sorted(facts, key=lambda f: (f["knower"]["name"], -(f["learned"] or 0))):
        until = "until replaced" if f["until"] is None else _ago(f["until"], now, per_day)
        sure = f["sure"] if isinstance(f["sure"], (int, float)) else 1.0
        rows.append([f["knower"]["name"], f"{f['subject']['name']} ({f['subject']['kind']})", f["way"], _ago(f["learned"], now, per_day),
                     until, f"{sure:.0%}"])
    if rows:
        rep.section("Every fact", Table(["Knower", "Of", "Way", "Learned", "Ends", "How sure"], rows[:top], total=len(rows)))

    by_id = {str(p["id"]): p for p in plans}
    rows = [[f["knower"]["name"], f"plan {f['subject']['id']}" + (f" ({_plan_name(by_id[f['subject']['id']])})" if f["subject"]["id"] in by_id else ""),
             f["way"], _ago(f["learned"], now, per_day)] for f in facts if f["subject"]["kind"] == "plan"]
    if rows:
        rep.section("What was learned of plans", Table(["Who learned it", "Plan", "Way", "When"], rows[:top], total=len(rows)))

    rep.section("Worth a look", Bullets([look["text"] for look in found[:top]]) if found
                else Bullets(["Nothing: every plan afoot has its sender, place and target, and every fact's plan and knower are kept."]))
    rep.extra_data = {"snapshot": snapshot, "looks": found,
                      "counts": {"plans": len(plans), AFOOT: counts[AFOOT], STRUCK: counts[STRUCK], ENDED: counts[ENDED],
                                 "facts": len(facts), "looks": len(found)}}
    return rep
