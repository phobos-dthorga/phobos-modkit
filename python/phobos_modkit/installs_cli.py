"""installs: what each of a repository's mods has installed, in the repository and in its backups, and what moving between them
would gain or lose by their changelogs; and the three ways to move.

    installs status --root REPO                     every mod: installed, repository, backups, and what you would gain or lose
    installs status --root REPO --mod NAME          one mod
    installs backup --root REPO --mod NAME          copy the installed mod into the backups folder (safe while the game runs)
    installs restore --root REPO --mod NAME --backup BACKUP
                                                    put a backup back; the install it replaces becomes a backup first,
                                                    then the mod's repeated backups are removed, as dedupe does
    installs install --root REPO --mod NAME         run the repository's own install command (it builds, backs up, copies);
                                                    --mod again for more mods, installed in one run
    installs build --root REPO                      run the repository's own build command (writes only inside the repository)
    installs committed --root REPO                  what installing only what is committed, on GitHub and safe would bring,
                                                    and why each other update waits (only reads)
    installs install-committed --root REPO --plan FINGERPRINT
                                                    build and install that plan from a clean copy of the last pushed commit;
                                                    refused when the plan changed since its fingerprint was read

The repository's config/installs.json names its game, its mods folder, its backups folder and its install command
(docs/installs.md). restore and install refuse while the game runs. Nothing here touches saves or a mod manager's lists.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sys

from . import changes, install_checks as checks, installs, installs_committed as committed, products
from .manifest import READS, RUNS, WRITES
from .progress import Progress
from .report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown

EXIT_OK, EXIT_REFUSED, EXIT_USAGE = 0, 1, 2
MB = 1024 ** 2


def _parser():
    p = argparse.ArgumentParser(prog="installs", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    sub = p.add_subparsers(dest="report", required=True)
    helps = {"status": "every mod's installed copy, repository copy and backups, and what moving between them gains or loses",
             "backup": "copy the installed mod into the backups folder",
             "restore": "put a backup back as the installed mod; the replaced install becomes a backup first",
             "install": "run the repository's own install command for one or more mods",
             "build": "run the repository's own build command; it writes only inside the repository",
             "dedupe": "remove every backup that repeats the one before it (the same, or only rebuilt), keeping the oldest of each run",
             "pack": "keep each file of the backups still kept as folders once, each backup checked file for file before its folder goes",
             "export": "give a backup back as one zip, to keep elsewhere; the backup stays",
             "settings": "every setting the repository's mods ever added, removed or gave a new default, with when, newest first",
             "committed": "what installing only what is committed, on GitHub and safe would bring, and why each other update waits",
             "install-committed": "build and install the committed plan from a clean copy of the last pushed commit"}
    for name, helptext in helps.items():
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--root", help="the repository (default: the current folder)")
        if name == "install":
            s.add_argument("--mod", action="append", required=True, help="a mod's folder name (repeatable)")
        elif name == "install-committed":
            s.add_argument("--plan", required=True, help="the plan's fingerprint, as committed gives it")
        elif name not in ("build", "settings", "committed"):
            s.add_argument("--mod", required=name not in ("status", "dedupe", "pack"),
                           help="the mod's folder name" + (" (default: every mod)" if name in ("status", "dedupe", "pack") else ""))
        if name == "pack":
            s.add_argument("--zips", action="store_true", help="the backups kept as zips (before 1.336.0) too, on the owner's word")
        if name == "export":
            s.add_argument("--to", required=True, help="the zip to write, or the folder to write it in; a full path")
        if name in ("restore", "export"):
            s.add_argument("--backup", required=True, help="the backup's folder name, as status lists it")
        if name == "dedupe":
            s.add_argument("--identical-only", action="store_true",
                           help="remove only backups that are the same file for file, not those only rebuilt")
        s.add_argument("--settings", help="a JSON settings file naming the game's folder (default: the one installs.json names)")
        s.add_argument("--top", type=int, default=12, help="entries shown per list in the summary (default 12)")
        s.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        s.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


def _product_of_mod(where, mod):
    """A mod folder's product name, from its changelog's title, as the history and changes tools name products."""
    path = f"{where.config['mods']}/{mod}/{installs.CHANGELOG}"
    try:
        return changes.product_name(changes.read_listed(where.root, path).title, path, where.root)
    except OSError:
        return mod


# ---------------------------------------------------------------- data for programs

def _entry(entry, commits=None):
    commit = changes.commit_of(entry, commits) if commits else None
    return {"version": entry.version, "section": entry.section, "text": entry.text, "lead": entry.lead,
            "aboutSaves": entry.about_saves, "commit": commit[:12] if commit else None}


def _delta(delta, *logs, commits=None):
    summaries = {}
    for log in logs:
        if log is not None:
            for version, line in log.summaries.items():
                summaries.setdefault(version, line)
    used = ({e.version for e in delta.gain + delta.lose + delta.unlisted + delta.trimmed}
            | {pair[1].version for pair in delta.reworded})
    return {"gain": [_entry(e, commits) for e in delta.gain], "lose": [_entry(e, commits) for e in delta.lose],
            "reworded": [{"now": _entry(a, commits), "would": _entry(b, commits)} for a, b in delta.reworded],
            "trimmed": [_entry(e, commits) for e in delta.trimmed],
            "unlisted": [_entry(e, commits) for e in delta.unlisted], "unlistedWhy": dict(delta.unlisted_why),
            "saveNotes": [_entry(e, commits) for e in delta.save_notes],
            "summaries": {v: s for v, s in summaries.items() if v in used}}


def _copy(copy, against=None):
    return {"kind": copy.kind, "name": copy.name, "version": copy.version, "folder": str(copy.folder),
            "record": copy.record, "backup": copy.backup or None,
            "taken": copy.taken or None, "size": copy.size, "form": _form(copy) if copy.backup else None,
            "sameAs": copy.same_as or None, "sameKind": copy.same_kind or None,
            "hasChangelog": copy.changelog is not None,
            "direction": installs.direction(against.version, copy.version) if against is not None else None}


def state_of(state, update):
    if state.installed is None:
        return "not-installed"
    if not (update.gain or update.lose or update.reworded or update.unlisted or update.trimmed):
        files = state.files or {"total": 0}
        if not files["total"]:
            return "up-to-date"
        # Only the files the comparison kept are known: when it kept them all and every one was only rebuilt, say so.
        shown = files.get("paths", [])
        if len(shown) == files["total"] and all(p.get("rebuilt") for p in shown):
            return "rebuilt"
        return "unlogged"
    if update.gain and not update.lose:
        return "behind"
    if update.lose and not update.gain:
        return "ahead"
    if update.lose:
        return "differs"
    if update.unlisted:
        return "unlisted"
    # Only words differ (1.259.0): entries reworded or trimmed, none gained or lost. Before, this read as "unlisted".
    return "reworded"


def _build_data(state):
    return {"needsBuild": state.needs_build,
            "projects": [{**b, "built": _iso(b["built"]), "newest": _iso(b["newest"])} for b in state.builds]}


def _iso(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec="seconds") if stamp else None


def mod_data(state, root=None, entry_commits=None):
    installed = state.installed
    # Every entry the mod's changelog ever held, with the commit that wrote it: lost entries too, since the history keeps them.
    # entry_commits (a changes.KeptEntryCommits) answers from the kit's cache where nothing it depends on changed (1.211.0).
    commits = None
    if root and state.changelog:
        commits = entry_commits(state.changelog) if entry_commits else changes.entry_commits(root, state.changelog)
    update = installs.compare(installed.changelog, state.repository.changelog) if installed else installs.Delta()
    if installed:
        installs.set_aside(update, installed.changelog, state.repository.changelog, installed.record)
        installs.trim(update, installed.changelog, state.repository.changelog)
    backups = []
    for b in state.backups:
        moved = installs.compare(installed.changelog, b.changelog) if installed else installs.Delta()
        if installed:
            installs.trim(moved, installed.changelog, b.changelog)
        backups.append({**_copy(b, installed),
                        "delta": _delta(moved, installed.changelog if installed else None, b.changelog, commits=commits)})
    return {"mod": state.mod, "name": state.repository.name or (installed.name if installed else "") or state.mod,
            "changelog": state.changelog,
            "productId": products.by_folder(products.load_or_none(root)).get(state.mod) if root else None,
            "state": state_of(state, update),
            "repository": _copy(state.repository, installed),
            "installed": _copy(installed) if installed else None,
            "update": _delta(update, installed.changelog if installed else None, state.repository.changelog, commits=commits),
            "uncommitted": state.uncommitted[:50], "uncommittedCount": len(state.uncommitted),
            "commitsSince": state.commits_since, "backups": backups,
            "installedCommit": {"commit": state.commit, "exact": state.commit_exact} if state.commit else None,
            "files": state.files, "build": _build_data(state), "settings": state.settings, "settingsNote": state.settings_note,
            "lookOut": state.look_out}


# ---------------------------------------------------------------- words for people

_STATE_WORDS = {"not-installed": "not installed", "up-to-date": "up to date", "behind": "repository has more",
                "ahead": "installed copy has entries the repository lacks", "differs": "both have entries the other lacks",
                "unlisted": "installed copy has entries the repository's changelog does not hold now",
                "reworded": "only the changelog's words differ: no entry is new or gone",
                "rebuilt": "only rebuilt: its own code is unchanged", "unlogged": "files differ; the changelog says nothing new"}


_UNLISTED_WORDS = {
    installs.REUSED: "a number used twice: the repository's {version} is other work, so this one has been or will be renumbered. "
                     "The changelog cannot say whether its code is still there.",
    installs.UNCOMMITTED: "installed from changes not committed then; the repository's changelog does not hold {version} now. It "
                          "may have been renumbered, not yet written up again, or set aside: the changelog cannot say which."}


def _form(copy):
    """How a backup is kept: a list whose files are kept once, a zip, or a plain folder."""
    return "folder" if copy.archive is None else "list" if installs.archives.is_list(copy.archive) else "zip"


def _size(size):
    return "" if size is None else f"{size / MB:,.0f} MB"


def status_report(where, states, running, top, progress=None):
    datas = []
    kept = changes.KeptEntryCommits(where.root, [s.changelog for s in states if s.changelog], installs.answers_of(where))
    for position, state in enumerate(states, 1):
        if progress:
            progress(f"Matching {state.repository.name or state.mod}'s changelog entries to their commits", position, len(states))
        datas.append(mod_data(state, where.root, kept))
    behind = sum(d["state"] in ("behind", "differs") for d in datas)
    report = Report(f"Installs: {len(datas):,} mod{'' if len(datas) == 1 else 's'}, {behind:,} with changes in the repository "
                    "not yet installed")
    report.lines.append("What you would gain or lose is read from the changelogs the two copies carry: an entry one has and the "
                        "other lacks. A changelog says what changed, not that it works in game.")
    if running:
        report.lines.append(f"**The game is running ({', '.join(running)}): going back and installing wait until it closes.**")
    report.section("Mods", Table(
        ["Mod", "Installed", "Repository", "To gain", "To lose", "Files", "Build", "Backups", "State"],
        [[d["name"], (d["installed"] or {}).get("version") or "-", d["repository"]["version"] or "-", f"{len(d['update']['gain']):,}",
          f"{len(d['update']['lose']):,}", f"{(d['files'] or {}).get('total', 0):,}", "needed" if d["build"]["needsBuild"] else "",
          f"{len(d['backups']):,}", _STATE_WORDS[d["state"]]] for d in datas]))
    for d in datas:
        update = d["update"]
        if not (update["gain"] or update["lose"] or update["unlisted"] or update["reworded"] or update["trimmed"]):
            continue
        items = [f"**Saves:** {e['text']} ({e['version']})" for e in update["saveNotes"]]
        items += [f"**Setting:** {c.get('label') or c.get('key')} {c.get('what')}" for c in d["settings"] or []]
        items += [f"Look out for, in play: row {r['id']}, {r['title']}" for r in d["lookOut"]]
        items += [f"Gain ({e['version']}, {e['section'] or 'no section'}): {e['lead']}" for e in update["gain"][:top]]
        items += [f"Lose ({e['version']}, {e['section'] or 'no section'}): {e['lead']}" for e in update["lose"][:top]]
        items += [f"Not in the repository's changelog now: {version}, {_UNLISTED_WORDS[why].format(version=version)}"
                  for version, why in sorted(update["unlistedWhy"].items())]
        if update["reworded"] or update["trimmed"]:
            items.append(f"Words only: {len(update['reworded']):,} entries reworded, {len(update['trimmed']):,} lines trimmed from "
                         "older versions both copies hold.")
        report.section(f"{d['name']}: installing from the repository", Bullets(items))
    alone, shared = sum(b["size"] or 0 for d in datas for b in d["backups"]), installs.archives.shared_size(where.backups)
    report.section("Space", Bullets([
        f"Backups: {(alone + shared) / MB:,.0f} MB in {where.backups}, {shared / MB:,.0f} MB of it files several share.",
        f"Free on the backups' drive: {_size(installs.free_bytes(where.backups)) or 'unknown'}; "
        f"on the game's drive: {_size(installs.free_bytes(where.target)) or 'unknown'}.",
        "Old backups are listed by the cleanup tool; it deletes only when the owner runs it with --apply."]))
    data = {"repository": where.root.name, "target": str(where.target), "backupsFolder": str(where.backups),
            "gameRunning": running, "installCommand": " ".join(where.config.get("install") or []),
            "canBuild": bool((where.config.get("build") or {}).get("command")),
            "needsBuild": any(d["build"]["needsBuild"] for d in datas),
            "space": {"backups": alone + shared, "backupsShared": shared,
                      "zips": sum(1 for d in datas for b in d["backups"] if b["form"] == "zip"),
                      "duplicates": sum(1 for d in datas for b in d["backups"] if b["sameAs"]),
                      "duplicatesSize": sum(b["size"] or 0 for d in datas for b in d["backups"] if b["sameAs"]),
                      "backupsFree": installs.free_bytes(where.backups), "targetFree": installs.free_bytes(where.target),
                      "spare": installs.SPARE_BYTES},
            "mods": datas}
    return report, data


_WAIT_WORDS = {committed.CLAIMED: "a session is partway through it", committed.SAVES: "a save warning",
               committed.GOES_BACK: "it would go back", committed.UNKNOWN: "what changed cannot be told"}


def committed_report(where, found, running, top):
    goes, waits = found.goes, [c for c in found.choices if c.state == committed.WAITS]
    report = Report(f"Committed and safe: {len(goes):,} mod{'' if len(goes) == 1 else 's'} to install, {len(waits):,} waiting")
    report.lines.append(f"From commit {found.commit[:12]}, the newest on both this branch and {found.upstream}. Work not committed "
                        "and commits not pushed are left out: the install is built from a clean copy of that commit.")
    if found.behind:
        report.lines.append(f"{found.behind:,} commit{'' if found.behind == 1 else 's'} on this branch {'is' if found.behind == 1 else 'are'} "
                            "not on GitHub yet, so they wait.")
    if not found.guarded:
        report.lines.append("**This repository's commit guard is off** (core.hooksPath is not set), so a commit may not have passed its checks.")
    if not found.claims_read:
        report.lines.append("**The claims board could not be read**, so no mod was held back for a session's claim.")
    if running:
        report.lines.append(f"**The game is running ({', '.join(running)}): installing waits until it closes.**")
    report.section("To install", Table(["Mod", "Installed", "Becomes", "New entries", "Left out"],
                                       [[c.name, c.installed or "-", c.version or "-", f"{len(c.gain):,}",
                                         f"{c.left_out:,} files not committed" if c.left_out else ""] for c in goes[:top]],
                                       total=len(goes)))
    if waits:
        report.section("Waiting", Bullets([f"**{c.name}** ({_WAIT_WORDS[c.reasons[0]['kind']]}): "
                                           + "; ".join(r["words"] for r in c.reasons) for c in waits[:top]]))
    data = {"repository": where.root.name, "gameRunning": running, "cleanCopy": str(committed.clean_copy_path(where)),
            **found.data()}
    return report, data


def _done(title, lines, data):
    report = Report(title)
    report.lines.extend(lines)
    return report, data


def main(argv=None, environ=None, out=None, now=None, running=None, run=None):
    out = out or sys.stdout
    environ = os.environ if environ is None else environ
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    running = running or installs.game_running
    progress = Progress(environ)
    code = EXIT_OK

    def emit(report, data):
        out.write((envelope_text("installs", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")

    try:
        where = installs.place(Path(args.root or "."), args.settings, environ)
        if args.report == "status":
            mods = [args.mod] if args.mod else None
            if args.mod and args.mod not in installs.mods_of(where.root, where.config):
                raise installs.InstallsError(f"{args.mod!r} is not one of this repository's mods.")
            states = installs.survey(where, mods, progress=progress)
            report, data = status_report(where, states, running(where.game.PROCESSES), args.top, progress)
        elif args.report == "backup":
            progress(f"Copying the installed {args.mod} into the backups")
            name = installs.backup(where, args.mod, now)
            report, data = _done(f"Backed up {args.mod}", [f"The installed copy was copied to {where.backups / name}."],
                                 {"ok": True, "mod": args.mod, "backup": name})
        elif args.report == "settings":
            progress("Reading the history of the mods' settings")
            found, why = checks.settings_history(where.root, where.config)
            if found is None:
                raise installs.InstallsError(why)
            names = {m: _product_of_mod(where, m) for m in {c.get("mod") for c in found} if m}
            found = [{**c, "product": names.get(c.get("mod")) or c.get("mod")} for c in reversed(found)]
            report = Report(f"Settings: {len(found):,} changes in the history of {where.root.name}'s mods")
            report.section("Newest", Table(["When", "Mod", "Setting", "What", "Default"],
                                           [[(c["time"] or "")[:10], c["product"] or "", c.get("label") or c["key"], c["what"],
                                             c.get("after") if c["what"] != "removed" else c.get("before")] for c in found[:args.top]],
                                           total=len(found)))
            data = {"repository": where.root.name, "settings": found}
        elif args.report == "dedupe":
            kinds = (installs.IDENTICAL,) if args.identical_only else (installs.IDENTICAL, installs.REBUILT)
            removed = installs.dedupe(where, [args.mod] if args.mod else None, kinds, progress)
            freed = sum(r["size"] for r in removed)
            lines = [f"{len(removed):,} duplicate backups removed, {freed / MB:,.0f} MB freed. The oldest of each identical run was kept."
                     if removed else "No backup repeats the one before it file for file, so nothing was removed."]
            report, data = _done("Removed duplicate backups" if removed else "No duplicate backups", lines,
                                 {"ok": True, "removed": removed, "freed": freed})
        elif args.report == "pack":
            packed, left = installs.pack(where, [args.mod] if args.mod else None, progress, args.zips)
            before, after = sum(p["before"] for p in packed), sum(p["after"] for p in packed)
            lines = ([f"{len(packed):,} backups packed: {before / MB:,.0f} MB now takes {after / MB:,.0f} MB, each file kept once. Each "
                      "was checked file for file before its old form went."] if packed else ["Nothing was waiting to be packed."])
            lines += [f"{item['backup']} stays as it is: {item['problem']}" for item in left]
            zipped = 0 if args.zips else sum(1 for m in installs.mods_of(where.root, where.config)
                                             for n in installs.backups_of(where.backups, m) if installs.archives.archive_of(
                                                 where.backups, n).is_file())
            if zipped:
                lines.append(f"{zipped:,} older backups are still zips; --zips keeps their files once too.")
            report, data = _done("Packed backups" if packed else "Nothing to pack", lines,
                                 {"ok": not left, "zips": zipped, "packed": packed, "left": left, "before": before, "after": after})
        elif args.report == "export":
            progress(f"Writing {args.backup} as a zip")
            to, size = installs.export(where, args.mod, args.backup, args.to)
            report, data = _done(f"Exported {args.backup}", [f"{to}, {size / MB:,.1f} MB. The backup itself stays."],
                                 {"ok": True, "mod": args.mod, "backup": args.backup, "zip": str(to), "size": size})
        elif args.report == "restore":
            progress(f"Putting {args.backup} back; the install it replaces becomes a backup")
            replaced = installs.restore(where, args.mod, args.backup, now, running)
            progress(f"Removing repeated backups of {args.mod}")
            removed, problem = installs.tidy(where, [args.mod], progress)
            # Packing keeps a backup, in another form: only what was removed is gone.
            gone = {r["backup"] for r in removed if r["kind"] != installs.PACKED}
            lines = [f"{args.backup} is now the installed copy of {args.mod}" + ("." if args.backup in gone else "; the backup itself is kept.")]
            if not replaced:
                lines.append("Nothing was installed before.")
            elif replaced not in gone:
                lines.append(f"The install it replaced was kept as the backup {replaced}.")
            lines += installs.tidy_lines(removed, problem)
            report, data = _done(f"Went back to {args.backup}", lines, {
                "ok": True, "mod": args.mod, "backup": args.backup, "replacedBy": replaced,
                "removedRepeats": [r for r in removed if r["kind"] != installs.PACKED],
                "packed": [r for r in removed if r["kind"] == installs.PACKED], "tidyProblem": problem})
        elif args.report == "committed":
            progress("Reading which updates are committed, on GitHub and safe")
            found = committed.plan(where)
            report, data = committed_report(where, found, running(where.game.PROCESSES), args.top)
        elif args.report == "install-committed":
            progress("Starting the install of what is committed and safe")
            found, exit_code, lines, copy = committed.install(where, args.plan, run, running, progress)
            ok = exit_code == 0
            code = EXIT_OK if ok else EXIT_REFUSED
            names = ", ".join(c.name for c in found.goes)
            report, data = _done(f"Installed {names} from commit {found.commit[:12]}" if ok
                                 else f"The install from commit {found.commit[:12]} failed (exit {exit_code})",
                                 [f"Built in the clean copy, {copy}. Its last lines of output follow."],
                                 {"ok": ok, "commit": found.commit, "mods": [c.mod for c in found.goes], "exitCode": exit_code,
                                  "output": lines, "cleanCopy": str(copy)})
            report.blocks.append(Bullets(lines or ["(no output)"]))
        elif args.report == "build":
            progress("Starting the build")
            exit_code, lines = installs.build(where, run, progress)
            ok = exit_code == 0
            code = EXIT_OK if ok else EXIT_REFUSED
            report, data = _done("Built every project" if ok else f"The build failed (exit {exit_code})",
                                 ["Its last lines of output follow."], {"ok": ok, "exitCode": exit_code, "output": lines})
            report.blocks.append(Bullets(lines or ["(no output)"]))
        else:
            progress("Starting the build and install")
            exit_code, lines = installs.install(where, args.mod, run, running=running, progress=progress)
            ok = exit_code == 0
            code = EXIT_OK if ok else EXIT_REFUSED
            names = ", ".join(args.mod)
            report, data = _done(f"Installed {names} from the repository" if ok else f"The install of {names} failed (exit {exit_code})",
                                 ["Its last lines of output follow."], {"ok": ok, "mods": args.mod, "exitCode": exit_code, "output": lines})
            report.blocks.append(Bullets(lines or ["(no output)"]))
    except installs.InstallsError as error:
        if not args.json:
            print(redact(str(error)), file=sys.stderr)
            return EXIT_REFUSED
        report, data = _done("Refused", [str(error)], {"ok": False, "refusal": str(error)})
        code = EXIT_REFUSED
    emit(report, data)
    return code


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"status": {"question": "What would updating or going back change in my installed mods?"},
                        "backup": {"effect": WRITES, "note": "keeps an installed mod in the repository's backups folder, each file once"},
                        "export": {"effect": WRITES, "note": "writes one backup as a zip where the owner names"},
                        "restore": {"effect": WRITES,
                                    "note": "replaces an installed mod with a backup; the replaced install is kept as a backup, "
                                            "then the mod's backups that repeat the one before them are removed and the rest "
                                            "packed, each file kept once"},
                        "install": {"effect": RUNS, "note": "runs the repository's own install command, which builds and copies"},
                        "build": {"effect": RUNS, "note": "runs the repository's own build command, which writes only inside it"},
                        "settings": {"note": "the history of the mods' settings; for a program to list"},
                        "committed": {"question": "Which of my mods' updates are committed, on GitHub and safe to install now?"},
                        "install-committed": {"effect": RUNS,
                                              "note": "builds and installs the committed plan from a clean copy of the last pushed "
                                                      "commit, in the kit's cache; its backups go to the repository's own folder"},
                        "dedupe": {"effect": WRITES,
                                   "note": "deletes backups that repeat the one before them file for file; the oldest of each run is kept"},
                        "pack": {"effect": WRITES,
                                 "note": "keeps each file of the backups once, each checked file for file before its folder (or, with --zips, "
                                         "its zip) goes"}}}
