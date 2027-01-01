"""design-progress plan: which slices are ready, the waves they can be built in side by side, and where two would clash (1.289.0).

phobos-rimworld's slice ho-s2, row HO4 of its docs/development/design-handoffs.md, across every repository on the owner's games list
that has design lists (the owner's card ho-across-repositories, 19 Dec 2026). Deterministic, with no AI:

- **Ready**: firm slices not built, with a go, every slice in `after` built, and every other wait cleared (an answered card or a
  picked pick counts as cleared, to act on first; an open card, an open pick or a list's own `waits` words do not), as the handoff's
  "build" mode reads it, so a slice ready here is one `handoff` hands off without a warning. **Judged on what is left to build**
  (1.389.0): a slice whose every unbuilt piece waits is held back with those reasons, and a built piece's files clash with nothing.
- **Waves**: the ready slices, then those that wait only on slices placed in an earlier wave, sorted greedily in the order the
  lists plan them: each goes in the first wave after its `after` where no slice changes the same files. The best sort is not needed
  for a handful of slices (HO4).
- **Clashes**, each with its reason: one comes after the other (hard), the same files (hard: `touches` that overlap, one path
  inside the other, or the same record), the same mod (soft: both raise one product, so one after the other or one shared version;
  it never splits a wave, as a batch may share a version; said once per mod, in `sameMod`, never on every slice's row, since
  most slices raise a game's framework (1.295.0)), and held now (a claim on the board covering the slice's list file, a path
  it touches, or its mod's next version; shown, never moving a slice, as a claim is let go once committed).

A slice that names no `touches` clashes with nothing that can be known, and says so: never read as safe (HO5). Everything is read
through design_progress's reader (`progress`), its `touches`, and the claims module, never a second copy.

**The git cross-check** (1.291.0, phobos-rimworld's slice ho-s3, HO5) is design_crosscheck's: what each built slice's commits
changed against its `touches`, and which planned slices touch what a built slice changed. The plan carries it as `crossCheck`, each
slice in a wave its `builtOverlaps`, and the report its sections.
"""
from __future__ import annotations

from pathlib import Path

from . import claims as claims_mod
from . import design_crosscheck as crosscheck
from . import design_progress as dp
from .report import Bullets, Report, Table

AFTER, FILES, MOD, HELD = "after", "files", "mod", "held"
NO_TOUCHES = "names no `touches`, so which files and mods it shares with another cannot be known"
UNKNOWN = "touches not named: file and mod clashes unknown"
GREEDY = ("The waves are a greedy sort in the order the lists plan the slices: a slice goes in the first wave after the slices it "
          "comes after where nothing changes the same files. A same-mod clash never splits a wave (a batch may share a version), and "
          "a claim held now is shown, never moving a slice.")


def _key(repository, slice_id):
    return repository, slice_id


def _label(entry):
    return entry["id"] if entry.get("single") else f"{entry['repository']} {entry['id']}"


def _open_waits(one):
    """A slice's waits not cleared, other than another slice in `after`."""
    return [w for w in one["waitsFor"] if not w["done"] and w["kind"] != dp.SLICE]


def claimed_touch(what, touches, home):
    """The touch a claim's words cover, or None: they name one file or folder, in the touch's repository or in none, and the two overlap. <home>
    is the repository of a touch that names none. The one rule for it (next_work.py asks it too, 1.391.0)."""
    claimed_in, claimed = claims_mod.file_of(what)
    if not claimed:
        return None
    return next((t for t in touches if claimed_in in (None, (t.get("repository") or home).casefold()) and dp.paths_overlap(claimed, t["path"])), None)


def _held(entry, meanings):
    """Each claim on the board that covers the slice: its list file, a path or record it touches, or its mod's next version."""
    covered = [{"repository": None, "path": entry["file"]}, *entry["touchesRaw"]]
    found = []
    for claim in meanings:
        what = claim["what"]
        why = what if claimed_touch(what, covered, entry["repository"]) else None
        if why is None and claim.get("version"):
            for mod in entry["raises"]:
                newer = mod["latest"] is None or dp._version_key(claim["version"]) > dp._version_key(mod["latest"])
                if mod["id"] in claim.get("products", []) and newer:
                    why = f"{what} (the next version of {mod['mod']})"
                    break
        if why:
            found.append({"kind": HELD, "with": None, "hard": False, "by": claim["by"], "hours": claim.get("hours"),
                          "words": f"Held by {claim['by']}, {claims_mod.age_words(claim.get('hours'))}: {why}"})
    return found


def plan(repositories, meanings=(), environ=None, crossed=True, raw=False):
    """The plan (HO4) from <repositories> as design_progress's `_each(... progress ...)` gives them, and <meanings>, the board's
    claims as claims.meanings reads them. Returns data for the report and for D'thorga Companion's Run together view. Without
    <crossed>, what built slices changed is not asked of git, which is most of the time it takes. With <raw>, each slice keeps its touches as the list
    reader gives them (`touchesRaw`), for a caller that compares them again."""
    folders = {r["repository"]: Path(r["root"]) for r in repositories}
    single = len(repositories) == 1
    entries, held_back, waiting = {}, [], []
    for repository in repositories:
        name, root = repository["repository"], repository["root"]
        built = dp.built_ids(repository["projects"])
        # A slice may come after one piece of another: until that piece is built, it waits for the slice that holds it.
        holder = {p["id"]: s["id"] for r in repository["projects"] for s in r["slices"] for p in s["pieces"]}
        for project in repository["projects"]:
            for one in project["slices"]:
                if one["state"] != dp.FIRM or one["steps"]["built"]:
                    continue
                base = {"repository": name, "project": project["id"], "projectTitle": project["title"], "id": one["id"],
                        "name": one["name"], "single": single}
                if one["go"] == dp.WAITS:
                    waiting.append(base)
                    continue
                open_ = _open_waits(one)
                if open_:
                    held_back.append({**base, "waitsOn": [w["words"] for w in open_]})
                    continue
                touches = dp.slice_touches(one, left=True)
                raises, missing = dp.touched_mods(root, touches, environ, folders)
                entries[_key(name, one["id"])] = {
                    **base, "file": project["file"].replace("\\", "/"), "touchesRaw": touches,
                    "touches": [dp.touch_words(t, name) for t in touches], "knowsTouches": bool(touches),
                    "raises": raises, "notOnThisPc": missing,
                    "after": list(dict.fromkeys(_key(name, holder.get(a, a)) for a in one["after"] if a not in built)),
                    "waitingPieces": [{"id": p["id"], "waitsOn": p["waitsOn"]} for p in one["pieces"] if p["waitsOn"]]}
    # Keep only slices whose unbuilt `after` can itself be built: a slice after one held back waits with it.
    changed = True
    while changed:
        changed = False
        for key, entry in list(entries.items()):
            stuck = [a for a in entry["after"] if a not in entries]
            if stuck:
                held_back.append({k: v for k, v in entry.items() if k in ("repository", "project", "projectTitle", "id", "name",
                                                                           "single")}
                                 | {"waitsOn": [f"slice {a[1]}, which cannot be built yet" for a in stuck]})
                del entries[key]
                changed = True
    order = list(entries)
    for entry in entries.values():
        entry["ready"] = not entry["after"]
        entry["clashes"] = []
    clashes = []
    for i, key in enumerate(order):
        entry = entries[key]
        for after in entry["after"]:
            clashes.append({"kind": AFTER, "slice": key, "with": after, "hard": True, "words": f"Build {_label(entries[after])} first"})
        for other_key in order[:i]:
            other = entries[other_key]
            shared = [(a, b) for a in entry["touchesRaw"] for b in other["touchesRaw"]
                      if dp.touches_overlap(a, b, entry["repository"], other["repository"])]
            if shared:
                a, b = shared[0]
                inner = a if len(a["path"]) >= len(b["path"]) else b
                words = dp.touch_words(inner, entry["repository"])
                clashes.append({"kind": FILES, "slice": key, "with": other_key, "hard": True,
                                "words": (f"Both touch the shared system of `{words}`" if inner["record"]
                                          else f"Both change `{words}`") + f" (with {_label(other)})"})
            mine = {(m["repository"] or entry["repository"], m["id"]): m["mod"] for m in entry["raises"]}
            theirs = {(m["repository"] or other["repository"], m["id"]) for m in other["raises"]}
            for both in sorted(set(mine) & theirs):
                clashes.append({"kind": MOD, "slice": key, "with": other_key, "hard": False,
                                "words": f"Both raise {mine[both]} (with {_label(other)}): one after the other, or one shared "
                                         "version"})
        for held in _held(entry, meanings):
            clashes.append({**held, "slice": key})
    for clash in clashes:
        entries[clash["slice"]]["clashes"].append(clash)
    # The greedy sort: after the slices it comes after, in the first wave where no hard clash with a slice already there.
    hard = {}
    for clash in clashes:
        if clash["kind"] == FILES:
            hard.setdefault(clash["slice"], set()).add(clash["with"])
            hard.setdefault(clash["with"], set()).add(clash["slice"])
    waves, placed, pending = [], {}, list(order)
    while pending:
        progress = False
        for key in list(pending):
            entry = entries[key]
            if any(a not in placed for a in entry["after"]):
                continue
            wave = max((placed[a] + 1 for a in entry["after"]), default=0)
            while wave < len(waves) and any(k in hard.get(key, ()) for k in waves[wave]):
                wave += 1
            while len(waves) <= wave:
                waves.append([])
            waves[wave].append(key)
            placed[key] = wave
            pending.remove(key)
            progress = True
        if not progress:
            for key in pending:
                entry = entries.pop(key)
                held_back.append({k: entry[k] for k in ("repository", "project", "projectTitle", "id", "name", "single")}
                                 | {"waitsOn": ["slices that come after one another in a ring: "
                                                + ", ".join(a[1] for a in entry["after"])]})
            clashes = [c for c in clashes if c["slice"] in entries]
            break

    cross = crosscheck.cross_check(repositories, environ) if crossed else {"built": [], "planned": [], "limits": []}

    def overlaps(entry):
        found = crosscheck.find(cross, entry["repository"], entry["id"], "planned")
        return found["overlaps"] if found else []

    def public(entry):
        return {k: v for k, v in entry.items() if k != "single" and (raw or k != "touchesRaw")} | {"builtOverlaps": overlaps(entry)} | {
            "after": [a[1] for a in entry["after"]], "wave": placed[(entry["repository"], entry["id"])] + 1,
            "clashes": [_public_clash(c) for c in entry["clashes"] if c["kind"] != MOD]}

    return {
        "single": single,
        "repositories": [{k: r[k] for k in ("repository", "root", "refusal") if k in r} for r in repositories],
        "ready": [public(entries[k]) for k in order if k in entries and entries[k]["ready"]],
        "waves": [[public(entries[k]) for k in wave] for wave in waves],
        "clashes": [_public_clash(c) for c in clashes],
        "sameMod": same_mod([entries[k] for wave in waves for k in wave], placed),
        "heldBack": [{k: v for k, v in h.items() if k != "single"} for h in held_back],
        "waitingForGo": [{k: v for k, v in w.items() if k != "single"} for w in waiting],
        "limit": GREEDY,
        "crossCheck": cross,
    }


def same_mod(placed_entries, placed):
    """Each mod two or more slices in the waves raise, once (1.295.0): the mod, its repository when it is another's, and its
    slices in wave order. A same-mod clash is soft (one after the other, or one shared version), and nearly every slice of a game
    raises its framework, so it is said once per mod rather than on every slice's row, where it buried the hard clashes."""
    found = {}
    for entry in placed_entries:
        for mod in entry["raises"]:
            key = (mod["repository"] or entry["repository"], mod["id"])
            group = found.setdefault(key, {"mod": mod["mod"], "repository": mod["repository"], "slices": []})
            group["slices"].append({"repository": entry["repository"], "id": entry["id"],
                                    "wave": placed[(entry["repository"], entry["id"])] + 1})
    return [g for g in found.values() if len(g["slices"]) > 1]


def _public_clash(clash):
    out = {k: v for k, v in clash.items() if k not in ("slice", "with")}
    out["slice"] = {"repository": clash["slice"][0], "id": clash["slice"][1]}
    out["with"] = {"repository": clash["with"][0], "id": clash["with"][1]} if clash.get("with") else None
    return out


def _name(entry, single):
    return entry["id"] if single else f"{entry['repository']} {entry['id']}"


def _not_yet(entry):
    """The pieces of a ready slice that still wait, so nobody starts one of them."""
    return "".join(f"; not yet {p['id']}, which waits on {'; '.join(p['waitsOn'])}" for p in entry["waitingPieces"])


def _raises(entry):
    return ", ".join(m["mod"] + (f" ({m['repository']})" if m["repository"] else "") for m in entry["raises"]) or (
        "not known" if not entry["knowsTouches"] else "no mod")


def _clash_words(entry):
    words = [c["words"] for c in entry["clashes"] if c["kind"] != MOD]
    if not entry["knowsTouches"]:
        words.append(UNKNOWN)
    if entry.get("notOnThisPc"):
        words.append(f"Touches {', '.join(entry['notOnThisPc'])}, not on this PC, so not read")
    words += [f"Touches what built {o['slice']['id']} changed ({len(o['files'])} file(s), below)" for o in entry.get("builtOverlaps", [])]
    return "; ".join(words)


def plan_report(data, how=None):
    single = data["single"]
    waves = data["waves"]
    rep = Report(f"Design plan: {len(data['ready'])} slice(s) ready, in {len(waves)} wave(s)")
    rep.lines.append("Read from the design lists, their `touches`, the cards and picks, and the claims board; nothing here is a "
                     "judgement. Whether two slices' designs agree is a question for Ask a session.")
    if how:
        rep.lines.append(how)
    for repository in data["repositories"]:
        if repository.get("refusal"):
            rep.section(f"{repository['repository']}: its design lists are refused", Bullets([repository["refusal"]]))
    if data["ready"]:
        rep.section("Ready to build now", Table(["Slice", "Project", "What it builds", "Raises", "Touches"], [
            [_name(e, single), e["projectTitle"], e["name"] + _not_yet(e), _raises(e), ", ".join(f"`{t}`" for t in e["touches"]) or "none named"]
            for e in data["ready"]]))
    else:
        rep.section("Ready to build now", Bullets(["No slice has a go with every wait cleared"]))
    for number, wave in enumerate(waves, 1):
        intro = "can be built side by side now" if number == 1 else f"once the slices it comes after, in wave {number - 1} or " \
                                                                     "before, are built"
        rep.section(f"Wave {number}: {intro}", Table(["Slice", "Project", "Raises", "Clashes"], [
            [_name(e, single), e["projectTitle"], _raises(e), _clash_words(e)] for e in wave]))
    if data["sameMod"]:
        lines = []
        for group in data["sameMod"]:
            by_wave = {}
            for one in group["slices"]:
                by_wave.setdefault(one["wave"], []).append(_name(one, single))
            lines.append(f"{group['mod']}" + (f" ({group['repository']})" if group["repository"] else "") +
                         f", raised by {len(group['slices'])} slices: " +
                         "; ".join(f"wave {w}: {', '.join(names)}" for w, names in sorted(by_wave.items())))
        rep.section("Soft: slices that raise the same mod, said once per mod", Bullets(
            lines + ["Slices in one wave that raise one mod build one after the other, or agree one shared version (a batch may "
                     "share one); it never splits a wave. The hard clashes, the order and the claims stay on each slice's row"]))
    if data["heldBack"]:
        rep.section("A go given, held back by waits", Bullets([
            f"{_name(h, single)}: {h['name']}; waits on {'; '.join(h['waitsOn'])}" for h in data["heldBack"]]))
    if data["waitingForGo"]:
        by = {}
        for w in data["waitingForGo"]:
            by.setdefault(w["repository"], []).append(w["id"])
        rep.section("Waiting for the owner's go", Bullets([f"{r}: {len(ids)}: {', '.join(ids)}" for r, ids in by.items()]))
    for title, lines in crosscheck.sections(data["crossCheck"], single):
        rep.section(title, Bullets(lines))
    unknown = sum(1 for wave in waves for e in wave if not e["knowsTouches"])
    rep.section("Limits", Bullets([data["limit"], *([f"{unknown} slice(s) in the waves {NO_TOUCHES}: \"{UNKNOWN}\" says so, "
                                                     "and such a slice is never read as safe"] if unknown else [])]))
    return rep
