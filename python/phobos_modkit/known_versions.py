"""What is known about a version of a product, or one entry of its changelog (1.394.0): is it in my game, is it tested, did new errors come
with its first run, which settings came with it, did it change what the mod costs, is it on the Workshop (JS1 to JS6). Game-free.

**The page's lines** join the changelogs with the versions installed, the rows' account (`known_rows`) and the game's kept runs
(`mod_runs`). **The one in focus** may also read the settings' history, the recordings and the Workshop catalogue.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import changes, install_checks, installs, products, testpass
from .known import (BY_NAME, BY_TIME, EXACT, GOOD, LOOK, WARN, Statement, cant_tell, choose_line, iso, listed, plural, rows_named)
from .known_rows import ACCEPTED, WAITING
from .mod_runs import NEW_SHOWN
from .paths import companion_data

NOT_IN_GAME, NOT_INSTALLED, NEW_ERRORS, ROWS_WAIT, ROWS_PASSED, ROWS_SETTLED = (
    "version-not-in-game", "version-not-installed", "version-new-errors", "version-rows-wait", "version-rows-passed", "version-rows-settled")
LINE_ORDER = (NOT_IN_GAME, NOT_INSTALLED, NEW_ERRORS, ROWS_WAIT, ROWS_PASSED, ROWS_SETTLED)
ROWS_LINKED = 5
SETTINGS_WAY = 1
CATALOGUE = "config/workshop-publishing.json"


def _older(have, version):
    return (testpass.version_tuple(have) or ()) < (testpass.version_tuple(version) or ())


def in_game(product, version, have, read):
    """JS1: whether this version, or a newer one, is installed."""
    source, name = "the install records", product.name
    if have is None:
        return Statement("JS1", NOT_INSTALLED, f"{name} is not in your game.", {"product": name, "version": version}, EXACT, source, read,
                         [{"kind": "mod", "id": name, "folder": product.folder}], LOOK)
    values = {"product": name, "version": version, "have": have}
    if _older(have, version):
        return Statement("JS1", NOT_IN_GAME, f"Not in your game yet. You have {have}.", values, EXACT, source, read,
                         [{"kind": "mod", "id": name, "folder": product.folder}], LOOK)
    return Statement("JS1", "version-in-game", "In your game." if have == version else f"In your game: you have {have}.", values, EXACT, source,
                     read, [], GOOD)


def loaded(product, version, runs, read):
    """JS1's other half: the version the last run said it loaded."""
    source = "the game's log"
    last = next((r for r in reversed(runs) if r.get("versions")), None)
    said = next((last["versions"][n] for n in product.names if n in last["versions"]), None) if last else None
    if said is None:
        return cant_tell("JS1", "version-loaded-unknown", f"no kept run's log says which {product.name} it loaded", source, read)
    values = {"product": product.name, "version": version, "loaded": said, "run": last["started"]}
    if _older(said, version):
        return Statement("JS1", "version-not-loaded", f"Your last run loaded {said}, so this has not been in play yet.", values, EXACT, source,
                         read, [], LOOK)
    return Statement("JS1", "version-loaded", f"Your last run loaded {said}.", values, EXACT, source, read)


def rows_naming(accounts, product, version):
    """{state: [row ids]} of the rows whose newest version of the product is this one."""
    found = {}
    for identity, account in accounts.items():
        if account["versions"].get(product.name) == version:
            found.setdefault(account["state"], []).append(identity)
    return found


def tested(product, version, naming, repository, read):
    """JS2: what the test rows naming this version have of the owner's word."""
    source, every = "the test list", sum(len(ids) for ids in naming.values())
    waits, passed = naming.get(WAITING, []), naming.get("passed", [])
    values = {"product": product.name, "version": version, "count": len(waits), "rows": waits[:ROWS_LINKED], "every": every,
              "passed": len(passed), "accepted": len(naming.get(ACCEPTED, []))}

    def to(ids):
        return [{"kind": "row", "id": i, "repository": repository} for i in ids[:ROWS_LINKED]]
    if not every:
        return Statement("JS2", "version-no-rows", "No test row names this version.", values, EXACT, source, read)
    if waits:
        return Statement("JS2", ROWS_WAIT, f"{plural(len(waits), 'row')} {'waits' if len(waits) == 1 else 'wait'} for your word.", values,
                         EXACT, source, read, to(waits), LOOK)
    if len(passed) == every:
        return Statement("JS2", ROWS_PASSED, f"In your game, and every row passed ({every:,}).", values, EXACT, source, read, to(passed), GOOD)
    return Statement("JS2", ROWS_SETTLED, f"None of its {every:,} rows waits for your word: {len(passed):,} passed, "
                     f"{values['accepted']:,} accepted.", values, EXACT, source, read, [], GOOD)


def first_run(product, version, runs):
    """The first kept run that loaded exactly this version of the product, or None."""
    return next((r for r in runs if any((r.get("versions") or {}).get(n) == version for n in product.names)), None)


def first_errors(product, version, runs, read):
    """JS4: the errors first noted in the first run that loaded this version. By time: they came with that run, not from this version."""
    source = "the game's kept runs"
    if not any(n in (r.get("versions") or {}) for r in runs for n in product.names):
        return cant_tell("JS4", "version-run-unknown", f"no kept run's log says which {product.name} it loaded", source, read)
    run = first_run(product, version, runs)
    if run is None:
        return cant_tell("JS4", "version-not-run", "no finished run that is kept loaded this version", source, read)
    if not run.get("compared"):
        return cant_tell("JS4", "version-run-not-compared", "its first run could not be compared with the one before: only runs that both "
                         "loaded a save, or both did not, are", source, read)
    every, kept = run.get("new_errors", 0), run.get("new", [])
    naming = [e for e in kept if any(n in (m or "") for m in e.get("mods", []) for n in product.names)]
    values = {"product": product.name, "version": version, "count": len(naming), "every": every, "run": run["started"],
              "kept": min(every, NEW_SHOWN), "message": naming[0]["message"][:200] if naming else ""}
    to = [{"kind": "signature", "id": e["id"]} for e in (naming or kept)[:3]]
    capped = f" Only the first {NEW_SHOWN} of each run are kept." if every > NEW_SHOWN else ""
    if naming:
        return Statement("JS4", NEW_ERRORS, f"{plural(len(naming), 'new error')} naming it, first noted in its first run.{capped}", values,
                         BY_TIME, source, read, to, WARN)
    if every:
        return Statement("JS4", "version-other-errors", f"{plural(every, 'new error')} in its first run, none of those kept naming it.{capped}",
                         values, BY_TIME, source, read, to)
    return Statement("JS4", "version-clean-run", "Its first run brought no new errors.", values, BY_TIME, source, read, [], GOOD)


def lines(root, accounts, installed, runs, read, top=0):
    """[(changelog, version, Statement)] for every version with a line, each changelog's newest `top` versions (0 for all)."""
    found = []
    declared = {p.changelog: p for p in products.load_or_none(root) if not p.merged_into}
    for path in changes.changelogs(root):
        product = declared.get(path)
        if product is None:
            continue
        named = {}
        for identity, account in accounts.items():
            version = account["versions"].get(product.name)
            if version:
                named.setdefault(version, {}).setdefault(account["state"], []).append(identity)
        versions = [v for v in changes.read_listed(root, path).headings if testpass.version_tuple(v)]
        for version in versions[:top] if top else versions:
            statements = []
            if product.folder and installed:
                statements.append(in_game(product, version, installed.get(product.id), read))
            if runs:
                statements.append(first_errors(product, version, runs, read))
            if named.get(version):
                statements.append(tested(product, version, named[version], Path(root).name, read))
            line = choose_line(statements, LINE_ORDER)
            if line is not None:
                found.append((path, version, line))
    return found


# ---------------------------------------------------------------- the one in focus

def settings_of(root, environ=None, settings=None):
    """(the settings' history as the repository's own command gives it, kept by commit; why there is none)."""
    from .remembered import Answers, digest
    try:
        config = installs.load_config(root)
    except installs.InstallsError as error:
        return None, str(error)
    answers, depends = Answers("known", root, environ, settings), digest("settings", SETTINGS_WAY, installs.head(root))
    kept = answers.get("settings", depends)
    if kept is not None:
        return kept, None
    found, why = install_checks.settings_history(root, config)
    if found is None:
        return None, why
    answers.put("settings", depends, found)
    return found, None


def looked_at(repository, environ=None):
    """The settings changes the owner has marked as looked at, by their ids, from D'thorga Companion's own file."""
    found = set()
    try:
        text = (companion_data(environ) / "settings-seen" / f"{repository}.jsonl").read_text(encoding="utf-8")
    except OSError:
        return found
    for line in text.splitlines():
        try:
            mark = json.loads(line)
        except ValueError:
            continue
        if isinstance(mark, dict) and mark.get("id"):
            (found.add if mark.get("seen") else found.discard)(mark["id"])
    return found


def settings_brought(root, product, commits, what, environ, settings, read):
    """JS3: the settings that came with the commits that wrote the version's entries (or the one entry's), and which are not looked at."""
    source = "git and your Looked at marks"
    if not product.folder:
        return None
    if not commits:
        return cant_tell("JS3", "version-settings-unknown", f"no commit holds {what} yet", source, read)
    history, why = settings_of(root, environ, settings)
    if history is None:
        return cant_tell("JS3", "version-settings-unknown", why, source, read)
    came = [c for c in history if (c.get("commit") or "")[:12] in commits and c.get("mod") in (product.folder, product.name)]
    seen = looked_at(Path(root).name, environ)
    new = [c for c in came if f"{c['key']}|{c['what']}|{c.get('commit') or 'now'}" not in seen]
    values = {"count": len(new), "every": len(came), "setting": (new or came)[0].get("label") or (new or came)[0]["key"] if came else ""}
    if not came:
        return Statement("JS3", "version-no-settings", "No setting came with it.", values, EXACT, source, read)
    to = [{"kind": "mod", "id": product.name, "folder": product.folder}]
    if new:
        return Statement("JS3", "version-settings", f"{plural(len(new), 'setting')} came with it that you have not looked at: "
                         f"{listed([c.get('label') or c['key'] for c in new])}.", values, EXACT, source, read, to, LOOK)
    return Statement("JS3", "version-settings-seen", f"{plural(len(came), 'setting')} came with it, all looked at.", values, EXACT, source, read,
                     to)


def cost(product, version, recordings, read):
    """JS5: the mod's share of ticking in the newest recording before this version and the first on it. A measurement, never a verdict."""
    source = "your performance recordings"
    if recordings is None:
        return cant_tell("JS5", "version-cost-unknown", "this game's recordings cannot be read", source, read)
    mine = [(r, next((r["versions"][n] for n in product.names if r["versions"].get(n)), None)) for r in recordings]
    mine = [(r, v) for r, v in mine if v]
    before, after = [r for r, v in mine if _older(v, version)], [r for r, v in mine if not _older(v, version)]
    if not before or not after:
        why = "no recording was made on it or a newer version" if before else "no recording was made before it with its version kept"
        return cant_tell("JS5", "version-cost-unknown", why, source, read)

    def share(recording):
        return next((recording["shares"][n] for n in product.names if n in recording["shares"]), 0.0)
    old, new = before[-1], after[0]
    values = {"before": round(share(old), 2), "after": round(share(new), 2), "sameSave": bool(old["save"] and old["save"] == new["save"])}
    unlike = "" if values["sameSave"] else " The two were made on different saves."
    return Statement("JS5", "version-cost", f"{values['before']:.2f}% of ticking before it, {values['after']:.2f}% after: a measurement, which "
                     f"moves with what was on screen.{unlike}", values, EXACT, source, read,
                     [{"kind": "recording", "id": new["id"]}, {"kind": "recording", "id": old["id"]}])


def on_workshop(root, product, version, read):
    """JS6: whether the Workshop has this version. None for a product that is no mod."""
    source = "the Workshop catalogue"
    if not product.folder:
        return None
    try:
        item = json.loads((Path(root) / CATALOGUE).read_text(encoding="utf-8-sig"))["mods"].get(product.folder)
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        return cant_tell("JS6", "version-workshop-unknown", "this repository has no Workshop catalogue that could be read", source, read)
    up = (item or {}).get("uploadedVersion")
    if not item or not item.get("itemId") or not up:
        return Statement("JS6", "version-never-up", f"{product.name} has never been uploaded.", {"product": product.name}, EXACT, source, read)
    values = {"uploaded": up, "version": version, "visibility": item.get("uploadedVisibility") or ""}
    to = [{"kind": "publish", "id": product.folder}]
    if _older(up, version):
        return Statement("JS6", "version-not-up", f"Not on the Workshop yet: {up} is.", values, EXACT, source, read, to)
    return Statement("JS6", "version-up", f"On the Workshop ({up}).", values, EXACT, source, read, to, GOOD)


def entry_opening(log, version, opening):
    """The version's entry that opens with these words, or None."""
    wanted = " ".join(opening.split()).casefold()
    return next((e for e in log.entries if e.version == version
                 and (e.lead.casefold() == wanted or e.key.replace("**", "").startswith(wanted.replace("**", "")))), None)


def focus(root, changelog, version, entry, accounts, installed, runs, recordings, environ=None, settings=None, read=""):
    """Every statement about one version, or about one entry of it, the one line marked. Raises changes.ChangesError for a changelog or a
    version the repository has not got."""
    from .changes_cli import kept_commits
    product = next((p for p in products.load_or_none(root) if p.changelog == changelog and not p.merged_into), None)
    log = changes.read(root, changelog)
    if version not in log.headings:
        raise changes.ChangesError(f"{changelog} has no version {version}.")
    if product is None:
        return [cant_tell("JS1", "version-no-product", f"{changelog} belongs to no product in {products.CONFIG}, so nothing can be joined to it",
                          products.CONFIG, iso())]
    chosen = entry_opening(log, version, entry) if entry else None
    if entry and chosen is None:
        raise changes.ChangesError(f"{changelog} {version} has no entry opening with {entry!r}.")
    found, now = [], iso()
    if not testpass.version_tuple(version):
        found.append(cant_tell("JS1", "version-unreleased", "it has no version number yet", "the changelog", now))
    elif product.folder and not installed:
        found.append(cant_tell("JS1", "version-install-unknown", "what is installed could not be read", "the install records", now))
    elif product.folder:
        found += [in_game(product, version, installed.get(product.id), now), loaded(product, version, runs, now)]
    naming = rows_naming(accounts, product, version)
    if chosen is not None:
        named = [i for i in rows_named(chosen.text) if i in accounts]
        if named:
            states = {}
            for identity in named:
                states.setdefault(accounts[identity]["state"], []).append(identity)
            statement = tested(product, version, states, Path(root).name, read)
            statement.sure = BY_NAME
            found.append(statement)
        else:
            found.append(cant_tell("JS2", "version-entry-rows", "the entry names no test row; its version has "
                                   + plural(sum(map(len, naming.values())), "row"), "the changelog's own words", read))
    else:
        found.append(tested(product, version, naming, Path(root).name, read))
    if product.folder and testpass.version_tuple(version):
        found.append(first_errors(product, version, runs, now))
    commits = kept_commits(root, [changelog], environ)(changelog)
    wrote = {c[:12] for e in ([chosen] if chosen else [e for e in log.entries if e.version == version])
             if (c := changes.commit_of(e, commits))}
    found.append(settings_brought(root, product, wrote, "this entry" if chosen else "this version", environ, settings, now))
    if product.folder and testpass.version_tuple(version):
        found += [cost(product, version, recordings, now), on_workshop(root, product, version, now)]
    found = [s for s in found if s is not None]
    choose_line(found, LINE_ORDER)
    return found
