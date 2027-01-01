"""What is known about a test row (1.394.0): can I test it now, has its code changed since my verdict, has the game seen it working,
did its code fail in the last run, and which design slice or changelog entry does it come from (JS7 to JS11). Game-free.

Two speeds. **The page's lines** need only the rows as `test-pass report` has just judged them and the versions installed, so that report
carries them, and keeps a short account of every row (`keep`) for the one row in focus and for `known_versions`. **The one row in focus**
may follow its code through git and read the last log.
"""
from __future__ import annotations

from pathlib import Path
import re

from . import cache as derived, changes, connections, design_progress, history, products, testpass, testpass_code
from .connections import lineage
from .known import (BY_NAME, BY_TIME, EXACT, GOOD, LOOK, WARN, Statement, cant_tell, choose_line, iso, listed, moment, plural, rows_named,
                    version_text)

ACCOUNT_WAY = 1             # raised when the account of the rows is made differently, so none made another way is taken
NAMESPACE = "known"
THINGS_FOLLOWED = 6         # the code a row's notes sit in, followed through git for the one in focus (agent default)
COMMITS_READ = 25
WAITING, ACCEPTED = "waiting", "accepted"
NOT_IN_GAME, NOT_INSTALLED, CHANGED, SEEN_ASK, READY, NO_VERSION = (
    "row-not-in-game", "row-not-installed", "row-code-changed", "row-seen-ask", "row-ready", "row-no-version")
LINE_ORDER = (NOT_IN_GAME, NOT_INSTALLED, CHANGED, SEEN_ASK, READY, NO_VERSION)
TAKEN_BACK_ORDER = (NOT_IN_GAME, NOT_INSTALLED)     # a fault took it back: a newer version has to show it, so "ready" would mislead
VERDICT_ORDER = (CHANGED,)
_DEVICE = re.compile(r"[+/]")
_MADE = re.compile(r"\.<>c(?:__DisplayClass[\w]*)?\.<(\w+)>[\w|]*|\.<(\w+)>d__\d+\.MoveNext$")


# ---------------------------------------------------------------- the account of every row

def account_of(evidence, row):
    """One row in short, as JSON can keep it."""
    verdict, standing = evidence.verdicts.get(row.id), evidence.standing.get(row.line)
    seen = evidence.sightings(row.id)
    last = max(seen, key=lambda s: s.last) if seen else None
    waits = evidence.waits(row)
    return {"title": row.title, "state": WAITING if waits else verdict.verdict if verdict is not None else ACCEPTED if standing is not None and standing.way
            else row.status,
            "versions": {name: version_text(v) for name, v in sorted(evidence.versions.get(row.line, {}).items())},
            "takenBack": bool(standing is not None and (standing.taken_back or standing.by_owner)),
            "keys": bool(evidence.keys(row.id)),
            "seen": None if last is None else {"count": sum(s.count for s in seen), "first": min(s.first for s in seen), "last": last.last,
                                               "mod": last.mod, "version": last.version},
            "verdict": _verdict(verdict)}


def accounts_of(evidence):
    return {row.id: account_of(evidence, row) for row in evidence.rows}


def _verdict(verdict):
    return None if verdict is None else {"verdict": verdict.verdict, "time": verdict.time, "versions": dict(verdict.versions)}


def waiting(accounts):
    """{product: {version: [row ids]}}: the rows still asking for the owner's word, by the newest version of each product they name."""
    found = {}
    for identity, account in accounts.items():
        if account["state"] == WAITING:
            for name, version in account["versions"].items():
                found.setdefault(name, {}).setdefault(version, []).append(identity)
    return found


def _depends(root, config):
    from .remembered import digest
    stamps = []
    for path in (config["doc"], testpass.CONFIG, products.CONFIG):
        try:
            stamps.append(derived.file_stamp(Path(root) / path))
        except OSError:
            stamps.append(None)
    return digest("rows", ACCOUNT_WAY, stamps)


def _answers(root, environ, settings):
    from .remembered import Answers
    return Answers(NAMESPACE, root, environ, settings)


def keep(root, config, accounts, now, environ=None, settings=None):
    """Keeps the account of every row, for one row's focus and for the versions' lines. What the game has noted since is not in it, so it
    says when it was read."""
    _answers(root, environ, settings).put("rows", _depends(root, config), {"read": iso(now), "rows": accounts})


def accounts(root, config, environ=None, settings=None, now=None):
    """{"read", "rows"}: the account kept, with the owner's verdicts as they are now; worked out afresh (as slow as `test-pass report`)
    when the test list, its evidence map or the products changed since."""
    from . import testpass_cli
    answers, depends = _answers(root, environ, settings), _depends(root, config)
    kept = answers.get("rows", depends)
    if kept is None:
        evidence = testpass_cli.read_evidence(root, config, environ, settings, now).evidence
        kept = {"read": iso(now), "rows": accounts_of(evidence)}
        answers.put("rows", depends, kept)
    verdicts, _ = testpass.read_verdicts([testpass_cli.verdicts_path(root, None, environ, settings)])
    for identity, verdict in verdicts.items():
        account = kept["rows"].get(identity)
        if account is not None and account["verdict"] is None:
            account.update(verdict=_verdict(verdict), state=verdict.verdict)
    return kept


# ---------------------------------------------------------------- the quick statements

def by_name(root, installed):
    """{product's newest name: the version installed} from {product ID: version}."""
    return {p.name: installed[p.id] for p in products.load_or_none(root) if p.id in installed}


def in_game(account, installed, read):
    """JS7: whether the versions a row names are in the game."""
    wanted = {name: testpass.version_tuple(v) for name, v in account["versions"].items()}
    if not wanted:
        return cant_tell("JS7", NO_VERSION, "the row names no version, so it may or may not be in your game", "the test list", read)
    if not installed:
        return cant_tell("JS7", "row-install-unknown", "what is installed could not be read", "the install records", read)
    missing = [(name, v, installed.get(name)) for name, v in wanted.items()
               if installed.get(name) is None or (testpass.version_tuple(installed[name]) or ()) < v]
    source = "the test list and the install records"
    if missing:
        name, version, have = min(missing, key=lambda m: m[2] is not None)
        values = {"product": name, "version": version_text(version), "have": have or "", "more": len(missing) - 1}
        more = f", and {plural(len(missing) - 1, 'other')}" if len(missing) > 1 else ""
        to = [{"kind": "version", "product": name, "version": values["version"]}]
        if have is None:
            return Statement("JS7", NOT_INSTALLED, f"Not in your game yet: waits on {name} {values['version']}{more}, which is not installed.",
                             values, EXACT, source, read, to, LOOK)
        return Statement("JS7", NOT_IN_GAME, f"Not in your game yet: waits on {name} {values['version']}{more}. You have {have}.", values,
                         EXACT, source, read, to, LOOK)
    name, version = max(wanted.items(), key=lambda item: item[0] in installed and item[1])
    values = {"product": name, "version": version_text(version), "have": installed[name]}
    to = [{"kind": "version", "product": name, "version": values["version"]}]
    if account["state"] == WAITING:
        return Statement("JS7", READY, f"Ready to test: {name} {values['version']} is in your game.", values, EXACT, source, read, to, GOOD)
    return Statement("JS7", "row-in-game", f"{name} {values['version']} is in your game. You have {installed[name]}.", values, EXACT, source,
                     read, to)


def seen_working(account, read):
    """JS9: whether the game itself noted the row working, and on which version."""
    seen, source = account["seen"], "the game's own notes"
    if seen:
        asks = account["state"] == WAITING and not account["takenBack"]
        values = {"count": seen["count"], "product": seen["mod"], "version": seen["version"], "last": seen["last"]}
        on = f" on {seen['mod']} {seen['version']}" if seen["mod"] and seen["version"] else ""
        return Statement("JS9", SEEN_ASK if asks else "row-seen",
                         f"Seen working by the game{on}, {plural(seen['count'], 'time')}" + (": say so?" if asks else "."), values, EXACT,
                         source, read, [], GOOD)
    if not account["keys"]:
        return cant_tell("JS9", "row-no-notes", "the game notes nothing for this row, so only you can say", source, read)
    return Statement("JS9", "row-not-seen", "The game has not noted it working yet.", {}, EXACT, source, read)


def order_for(account):
    if account["takenBack"]:
        return TAKEN_BACK_ORDER
    if account["state"] == WAITING:
        return LINE_ORDER
    return VERDICT_ORDER if account["verdict"] else ()


def lines(accounts_, installed, read):
    """{row id: Statement}: the one line of each row that has one, from what is quick to join. Whether a row's code changed since its
    verdict is not among them: that is worked out for the one in focus."""
    found = {}
    for identity, account in accounts_.items():
        order = order_for(account)
        if not order or order is VERDICT_ORDER or (not installed and account["versions"]):
            continue
        line = choose_line([in_game(account, installed, read), seen_working(account, read)], order)
        if line is not None:
            found[identity] = line
    return found


# ---------------------------------------------------------------- the one in focus

def things_noting(root, config, conn, identity):
    """The methods, functions and types whose code notes the row: [connections node], each once, in the order the code holds them."""
    found = {}
    for place in testpass_code.places(root, config, conn):
        if place["thing"] and identity in place["rows"] and place["thing"]["id"] not in found:
            node = connections.node(conn, place["thing"]["id"])
            if node and node.get("line"):
                found[node["id"]] = node
    return list(found.values())


def _product_of(declared, path):
    return next((p for p in declared if not p.merged_into and products.owns(p, path)), None)


def _installed_commit(facts, product, version, before):
    """(commit, whether a verdict's own version named it): the commit that was installed when a verdict was given."""
    here = [f for f in facts if f.get("kind") == "installed" and f.get("commit")
            and (f.get("productId") == product.id or f.get("changelog") == product.changelog)]
    if version:
        same = [f for f in here if f.get("version") == version and (moment(f["time"]) or before) <= before]
        if same:
            return same[-1]["commit"], True
    earlier = [f for f in here if (moment(f["time"]) or before) <= before]
    return (earlier[-1]["commit"], False) if earlier else (None, False)


def code_changed(root, config, things, verdict, facts, read):
    """JS8: whether the code that notes the row changed since the verdict. Exact when the verdict kept the version it was given on and
    that install is on record; by time otherwise."""
    source, when = "your verdict, the install records and git", moment(verdict["time"])
    if when is None:
        return cant_tell("JS8", "row-code-unknown", "the verdict says no time", source, read)
    if not things:
        return cant_tell("JS8", "row-code-unknown", "no code notes this row, so nothing says which code it tests", source, read)
    declared, sure, changed, last = products.load_or_none(root), EXACT, [], None
    for thing in things[:THINGS_FOLLOWED]:
        product = _product_of(declared, thing["file"])
        commit, exact = _installed_commit(facts, product, verdict["versions"].get(product.id), when) if product else (None, False)
        known = bool(commit) and bool(changes.git(root, "cat-file", "-t", commit, check=False).strip())
        sure = sure if known and exact else BY_TIME
        found = lineage.commits_touching(root, thing["file"], thing["line"], thing["end"] or thing["line"], COMMITS_READ,
                                         commit if known else None)
        found = found if known else [c for c in found if c[1] > when.timestamp()]
        if found:
            changed.append((thing, found))
            last = max([last, found[0]] if last else [found[0]], key=lambda c: c[1])
    left = max(0, len(things) - THINGS_FOLLOWED)
    if not changed:
        names = [t["name"] for t in things[:THINGS_FOLLOWED]]
        return Statement("JS8", "row-code-same", f"Its code has not changed since your verdict ({listed(names)}).",
                         {"count": len(names), "left": left, "thing": names[0]}, sure, source, read, [], GOOD)
    commits = {c[0] for _, found in changed for c in found}
    day = iso(_at(last[1]))
    values = {"count": len(commits), "things": len(changed), "thing": changed[0][0]["name"], "subject": last[2], "last": day, "left": left}
    to = [{"kind": "code", "id": changed[0][0]["id"], "file": changed[0][0]["file"], "line": changed[0][0]["line"]},
          {"kind": "commit", "id": last[0][:12]}]
    return Statement("JS8", CHANGED, f"Its code changed since your verdict: {plural(len(commits), 'commit')} to "
                     f"{listed([t['name'] for t, _ in changed])}. Your verdict stands.", values, sure, source, read, to, LOOK)


def _at(seconds):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(seconds, timezone.utc)


def method_name(text):
    """A method as the code map names it, whether a log wrote it with its nested types' plus signs or as the compiler's own class."""
    made = _MADE.sub(lambda m: "." + (m.group(1) or m.group(2)), _DEVICE.sub(".", text or ""))
    return made


def failed_last_run(things, log, read):
    """JS10: whether an error's stack in the last log goes through the code that notes the row."""
    source = "the last log and the code that notes the row"
    if log is None:
        return cant_tell("JS10", "row-log-unknown", "this game's log could not be read with its methods", source, read)
    if not things:
        return cant_tell("JS10", "row-log-unknown", "no code notes this row, so no error can be matched to it", source, read)
    names = {t["id"].split(":", 1)[-1]: t["name"] for t in things}
    hits = [(group, method) for group in log["groups"] if group["error"]
            for method in [next((m for m in map(method_name, group["methods"]) if m in names), None)] if method]
    if hits:
        group, method = hits[0]
        count = sum(g["count"] for g, _ in hits)
        return Statement("JS10", "row-failed", f"Its code is in {plural(count, 'error')} of the last run ({names[method]}).",
                         {"count": count, "thing": names[method], "message": group["message"][:200]}, EXACT, source, log["read"],
                         [{"kind": "signature", "id": group["id"]}], WARN)
    return Statement("JS10", "row-no-failure", "No error of the last run goes through its code.", {"count": len(names)}, EXACT, source,
                     log["read"], [], GOOD)


def comes_from(root, identity, account, read):
    """JS11: the design slice whose list names the row (exact), and the changelog entry that does (by name), or else the version."""
    found = []
    try:
        projects = design_progress.load(root)
    except design_progress.DesignError:
        projects = []
    for project in projects:
        for one in project["slices"]:
            if any(identity == test for each in (one, *one["pieces"]) for test in each.get("tests", []) if isinstance(test, str)):
                record = (project["records"] or [""])[0]
                found.append(Statement("JS11", "row-slice", f"From {project['title']}, slice {one['id']}: {one['name']}",
                                       {"project": project["title"], "slice": one["id"], "name": one["name"]}, EXACT, "the design lists",
                                       read, [{"kind": "design", "id": one["id"], "record": record}]))
    declared = {p.name: p for p in products.load_or_none(root)}
    for name, version in account["versions"].items():
        product = declared.get(name)
        try:
            log = changes.read(root, product.changelog) if product else None
        except (changes.ChangesError, OSError):
            log = None
        to = [{"kind": "version", "product": name, "version": version, **({"changelog": product.changelog} if product else {})}]
        if log is None or version not in log.headings:
            found.append(cant_tell("JS11", "row-entry-unknown", f"{name} {version} is not in a changelog here", "the changelogs", read))
            continue
        entries = [e for e in log.entries if e.version == version]
        naming = [e for e in entries if identity in rows_named(e.text)]
        if naming:
            found.append(Statement("JS11", "row-entry", f"Named in {name} {version}: {naming[0].lead}",
                                   {"product": name, "version": version, "entry": naming[0].lead}, BY_NAME, "the changelog's own words",
                                   read, to))
        else:
            found.append(Statement("JS11", "row-version", f"It names {name} {version}, which has {plural(len(entries), 'entry', 'entries')}.",
                                   {"product": name, "version": version, "count": len(entries)}, BY_NAME, "the version the row names", read,
                                   to))
    return found


def focus(root, config, identity, account, installed, log=None, environ=None, settings=None, read="", graph=None):
    """Every statement about one row, the one line marked. `log` is the game adapter's reading of the last log, or None."""
    found = [in_game(account, installed, iso())]
    conn = (graph or connections.open_graph)(root, environ, settings)
    try:
        things = things_noting(root, config, conn, identity)
    finally:
        conn.close()
    if account["verdict"]:
        facts = history.read_log(config.get("game") or "", environ, settings) if config.get("game") else []
        found.append(code_changed(root, config, things, account["verdict"], facts, iso()))
    found += [seen_working(account, read), failed_last_run(things, log, iso()), *comes_from(root, identity, account, iso())]
    choose_line(found, order_for(account))
    return found
