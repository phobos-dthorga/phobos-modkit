"""What is known about a mod in the mod list (1.394.0): do we patch it or tie in with it, did its last update change what we patch, and
did the last run's errors name it (JS18 to JS20). Game-free: which mod holds which method, and what its update changed, come from the
game's adapter. Most of a list of hundreds has nothing to say, and then a mod has no line.
"""
from __future__ import annotations

from pathlib import Path

from . import connections
from .known import BY_NAME, EXACT, LOOK, WARN, Statement, cant_tell, choose_line, iso, listed, plural

TOUCHED, NAMED = "mod-update-touched", "mod-in-errors"
LINE_ORDER = (TOUCHED, NAMED)
PATCHED = "SELECT DISTINCT target FROM edges WHERE kind = 'patches' ORDER BY target"


def our_targets(roots, environ=None, settings=None):
    """{Type.Member, with its namespace: [repository roots that patch it]} from each repository's code map."""
    found = {}
    for root in roots:
        try:
            conn = connections.open_graph(root, environ, settings)
        except connections.ConnectionsError:
            continue
        try:
            for (target,) in conn.execute(PATCHED):
                found.setdefault(target.split(":", 1)[-1].lstrip("."), []).append(root)
        finally:
            conn.close()
    return found


def update_touched(identity, answer, why, read):
    """JS19, from the adapter's `touched` answer. A mod the archive keeps no earlier build of can't be told."""
    source = "the assembly archive and our patches"
    if why:
        return cant_tell("JS19", "mod-update-unknown", why, source, read)
    found = answer["mods"].get(identity)
    if found:
        first = max(found["changed"], key=lambda c: c["when"])
        methods = list(dict.fromkeys(c["target"] for c in found["changed"]))
        short = ".".join(methods[0].split(".")[-2:])
        return Statement("JS19", TOUCHED, f"Its last update changed {plural(len(methods), 'method')} we patch ({short}: {first['change']}).",
                         {"count": len(methods), "method": short, "change": first["change"], "when": first["when"]}, EXACT, source, read,
                         [{"kind": "patched", "id": methods[0]}], WARN)
    if identity in answer["compared"]:
        return Statement("JS19", "mod-update-clear", "Its last update changed nothing we patch.", {}, EXACT, source, read)
    return cant_tell("JS19", "mod-update-unknown", "no update of it in the last 30 days is kept in the assembly archive", source, read)


def in_errors(identity, runs, read):
    """JS20: whether the errors of the last finished run named it."""
    source = "the last finished run"
    if not runs:
        return cant_tell("JS20", "mod-errors-unknown", "no finished run has been kept yet", source, read)
    run = runs[-1]
    if identity in run.get("error_mods", []):
        row = 0
        for earlier in reversed(runs):
            if identity not in earlier.get("error_mods", []):
                break
            row += 1
        return Statement("JS20", NAMED, "Named by errors in your last run. Named is not the same as at fault.",
                         {"run": run["started"], "runs": row}, BY_NAME, source, read, [{"kind": "log", "id": identity}], LOOK)
    return Statement("JS20", "mod-not-in-errors", "No error of your last run named it.", {"run": run["started"]}, BY_NAME, source, read)


def lines(answer, why, runs, read):
    """{package ID: Statement} for the mods worth a line. The mods our patches touch and those the last errors name: nobody else."""
    found = {}
    for identity in {*(answer["mods"] if not why else ()), *(runs[-1].get("error_mods", []) if runs else ())}:
        line = choose_line([update_touched(identity, answer, why, read), in_errors(identity, runs, read)], LINE_ORDER)
        if line is not None:
            found[identity] = line
    return found


def joined_with(identity, adapter, targets, roots, environ, settings, read):
    """JS18: the methods of it that we patch, and which of our mods need it or tie in with it."""
    source = "our patches and our mods' own files"
    mod = adapter.mods_by_id(environ, settings).get(identity)
    if mod is None:
        return [cant_tell("JS18", "mod-patched-unknown", "it is not installed here", source, read)]
    patched, tied = adapter.patched(mod["folder"], list(targets)), {}
    for root in roots:
        for name, how in adapter.ties(root).get(identity, []):
            tied[name] = how
    found = []
    if patched:
        short = [".".join(t.split(".")[-2:]) for t in patched]
        found.append(Statement("JS18", "mod-patched", f"We patch {plural(len(patched), 'method')} of it: {listed(short)}.",
                               {"count": len(patched), "methods": listed(short)}, EXACT, source, read, [{"kind": "patched", "id": patched[0]}]))
    if tied:
        needs = sorted(n for n, how in tied.items() if how == "needs")
        optional = sorted(n for n, how in tied.items() if how != "needs")
        words = [f"{listed(needs)} {'needs' if len(needs) == 1 else 'need'} it"] * bool(needs) \
            + [f"{listed(optional)} {'ties' if len(optional) == 1 else 'tie'} in with it"] * bool(optional)
        found.append(Statement("JS18", "mod-tied", "; ".join(words) + ".", {"needs": listed(needs), "optional": listed(optional),
                                                                           "needCount": len(needs), "optionalCount": len(optional)},
                               EXACT, source, read))
    return found or [Statement("JS18", "mod-not-joined", "We neither patch it nor tie in with it.", {}, EXACT, source, read)]


def focus(identity, adapter, targets, answer, why, runs, roots, environ=None, settings=None, read=""):
    found = [update_touched(identity, answer, why, read), in_errors(identity, runs, read),
             *joined_with(identity, adapter, targets, roots, environ, settings, iso())]
    for to in (to for statement in found for to in statement.to):
        if to["kind"] == "patched" and targets.get(to["id"]):
            to["repository"] = Path(targets[to["id"]][0]).name
    choose_line(found, LINE_ORDER)
    return found
