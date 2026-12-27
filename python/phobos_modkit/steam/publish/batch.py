"""Several mods at once: a batch's plan, which only reads, and its run, one mod at a time through the single-item uploader.

The owner asked on 7 Dec 2026 for "some method of publishing and updating ALL or MULTIPLE mods in one go, with appropriate
warnings and such", and chose by card (docs/workshop-publishing.md, "Several mods at once"):

- **Visibility**: an update keeps its item's own visibility and a new item goes up Private; a batch may also make its items
  public (public=True), which D'thorga Companion sends only after a second, stronger yes naming every item.
- **On failure**: a mod that fails skips every mod in the batch that needs it; the others carry on, and the end says all.
- **Always blocks**: work on the mod not committed or not pushed; a library of the repository the mod needs that Steam has at an
  older version than the repository, when the library is not in the batch.
- **Settings** (Checks): the installed copy differs from the repository (on by default); a test row for this version has no
  verdict (off by default).
- **Order**: libraries first, the repository's own publication order (an agent default the owner saw on the card).

**A mod whose page alone changed** (1.344.0) is in the batch as one with a version waiting is, and goes as an upload of its page
(page_only.py; the owner's card of 27 Dec 2026, "Yes, ticked"). No file of it is sent, so only its page, its pictures and its hold are
looked at, it waits for no library, and nothing waits for it.

A held mod still goes up only privately, as the single upload's acknowledge-hold allows. Nothing here reaches Steam except
run(), and run() only through upload.upload: the owner's press or console alone (the manifest's owner-press).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess

from . import gallery, notes, page_only, presence, record_commits, stage, upload
from .project import PublishError

GO, BLOCKED, NOT_CHOSEN, NOTHING = "go", "blocked", "not-chosen", "nothing"
SENT, FAILED, SKIPPED, WOULD = "sent", "failed", "skipped", "would-send"
DONE_VERDICTS = ("passed", "partial", "failed")


@dataclass(frozen=True)
class Checks:
    """The two blockers the owner made settings: installed (on by default) and verdicts (off by default); and past_hold, the
    yes that takes held mods too, privately (the single upload's acknowledge-hold)."""
    installed: bool = True
    verdicts: bool = False
    past_hold: bool = False


# ---------------------------------------------------------------- the run's log

LOG_KEY = "PHOBOS_BATCH_LOGS"
LOGS_KEPT = 30


def run_log(environ=None, now=datetime.now):
    """A new log file for one batch run (1.221.0), so a stalled or closed run can still be read afterwards: PHOBOS_BATCH_LOGS,
    else %LOCALAPPDATA% (or XDG_DATA_HOME)/phobos-modkit/batch-runs. None when neither is set. Keeps the newest LOGS_KEPT."""
    environ = os.environ if environ is None else environ
    base = environ.get("LOCALAPPDATA") or environ.get("XDG_DATA_HOME")
    folder = Path(environ[LOG_KEY]) if environ.get(LOG_KEY) else Path(base) / "phobos-modkit" / "batch-runs" if base else None
    if folder is None:
        return None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for old in sorted(folder.glob("batch-*.log"))[:-(LOGS_KEPT - 1)]:
            old.unlink(missing_ok=True)
    except OSError:
        return None
    return folder / f"batch-{now():%Y%m%d-%H%M%S}.log"


def logged(say, path, now=datetime.now):
    """say, with each line also added to path at once (flushed, so a stall leaves every line before it)."""
    if path is None:
        return say

    def both(words, **options):
        try:
            with open(path, "a", encoding="utf-8") as log:
                log.write(f"{now():%H:%M:%S} {words}\n")
        except OSError:
            pass
        return say(words, **options) if options else say(words)
    both(f"This run's log: {path}")
    return both


# ---------------------------------------------------------------- git, read only

def git(root, *arguments):
    """git's output, or None when it fails. Read with no optional locks and no background watcher."""
    try:
        done = subprocess.run(["git", "-c", "core.fsmonitor=false", "--no-optional-locks", *arguments], cwd=root,
                              capture_output=True, check=False)
    except OSError:
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def mod_paths(project, mod, builds=None):
    """The repository paths a mod's package comes from: its scope, changelog, page, content and the code projects that build it."""
    paths = [entry.format(mod=mod) for entry in project.layout.get("scope") or []]
    for key in ("changelog", "page", "content", "mod"):
        try:
            paths.append(project.rel(project.path(key, mod)))
        except (ValueError, KeyError):
            continue
    for build in (builds or {}).get(project.path("mod", mod).name, []):
        paths += [str(p) for p in build.get("inputs", [])]
    return sorted({p.rstrip("/") or "." for p in paths if p})


def exempt(project, mod):
    """Paths whose changes never block: the catalogue and the release notes an upload writes, and the layout's dirtyExempt."""
    return (project.rel(project.catalogue_path), project.rel(project.path("releases", mod)) + "/",
            *(project.layout.get("dirtyExempt") or []))


def page_paths(project, mod):
    """The repository paths a page sent alone comes from: the page and its pictures."""
    path = project.path("page", mod)
    return [project.rel(path), *page_only.image_tags.picture_paths(project, path.read_text(encoding="utf-8-sig"))]


def uncommitted(project, mod, paths):
    out = git(project.root, "status", "--porcelain", "--untracked-files=all", "--", *paths)
    if out is None:
        return None
    leave = exempt(project, mod)
    found = [line[3:].strip().strip('"') for line in out.splitlines() if len(line) > 3]
    return [f for f in found if f != leave[0] and not f.startswith(tuple(leave[1:]))]


def unpushed(project, paths):
    """(commits on these paths not on the branch's remote copy, the remote copy's name), or (None, None) with no remote copy."""
    upstream = git(project.root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if not upstream or not upstream.strip():
        return None, None
    out = git(project.root, "rev-list", "--count", "@{u}..HEAD", "--", *paths)
    return (int(out.strip()) if out and out.strip().isdigit() else 0), upstream.strip()


# ---------------------------------------------------------------- the two checks that are settings

def installed_check(project, mods, builds=None):
    """({mod: blocker or None}, a note when it cannot be checked): the installed copy against the repository's, file by file, and
    whether its code changed since it was built. Needs the repository's install list (config/installs.json)."""
    from ... import install_checks, installs
    try:
        where = installs.place(project.root)
        builds = install_checks.build_states(where.root, where.config) if builds is None else builds
    except (installs.InstallsError, OSError, ValueError, KeyError) as error:
        return {}, f"the installed copies cannot be compared here ({error})"
    install_only = [installs.RECORD, *where.config.get("installOnly", [])]
    found = {}
    for mod in mods:
        folder = project.path("mod", mod).name
        installed, source = where.installed(folder), where.source(folder)
        if not installed.is_dir():
            found[mod] = "It is not installed in the game, so what would go up is not what you play"
            continue
        files = install_checks.compare_files(installed, source, install_only)
        stale = [b["project"] for b in builds.get(folder, []) if b.get("needsBuild")]
        if files["total"]:
            found[mod] = (f"The installed copy differs from the repository in {files['total']} "
                          f"{'file' if files['total'] == 1 else 'files'}: install it and play it before it goes up")
        elif stale:
            found[mod] = f"Its code changed since it was last built and installed ({', '.join(stale)})"
        else:
            found[mod] = None
    return found, None


def verdict_check(project, versions, environ=None):
    """({mod: blocker or None}, a note when it cannot be checked): test rows written for the mod's version that have no verdict.
    A mod with no rows for its version is not blocked (agent default)."""
    from ... import products, testpass
    from ...testpass_cli import verdicts_path
    try:
        config = testpass.load_config(project.root)
        evidence = testpass.gather(project.root, [], [verdicts_path(project.root, None, environ)], config)
    except (testpass.TestPassError, OSError, ValueError, KeyError) as error:
        return {}, f"the test list cannot be read here ({error})"
    names = {p.folder: p.name for p in (products.load_or_none(project.root) or []) if p.folder and not p.merged_into}
    found = {}
    for mod, version in versions.items():
        folder = project.path("mod", mod).name
        name, wanted = names.get(folder, folder), testpass.version_tuple(version)
        rows = [r for r in evidence.rows if wanted and evidence.versions.get(r.line, {}).get(name) == wanted]
        open_rows = [r.id for r in rows if r.id not in evidence.verdicts and r.status not in DONE_VERDICTS]
        found[mod] = (f"{len(open_rows)} of its {len(rows)} test rows for {version} have no verdict "
                      f"(rows {', '.join(open_rows[:8])}{', ...' if len(open_rows) > 8 else ''})") if open_rows else None
    return found, None


# ---------------------------------------------------------------- the plan

def needs(project, mod):
    """Every mod of the repository this one needs, directly or through another."""
    found, stack = [], list(project.requires(mod))
    while stack:
        other = stack.pop(0)
        if other not in found:
            found.append(other)
            stack += project.requires(other)
    return found


def notes_state(project, mod, version):
    """(problem, stale): a changelog or page problem that stops the notes being written, and whether they still need writing."""
    try:
        _, outputs = notes.plan(project, [mod], version)
    except (PublishError, ValueError, OSError) as error:
        return str(error), False
    return None, any(before != after for before, after in outputs.values())


def page_alone(row, item, public):
    """Whether a mod of the batch goes up as its page alone: no version waits, its page does, and it is not to become public."""
    becomes_public = public and not item.get("hold") and (item.get("uploadedVisibility") or "private") != "public"
    return bool(row["pageWaiting"] and not row["waiting"] and not becomes_public)


def plan(project, mods=None, public=False, checks=Checks(), environ=None, progress=None, build=True):
    """Every mod of the repository in publication order, each with its state in this batch. Reads only.

    mods: the batch, by name; none named takes every mod with a version waiting (one Steam has not got, or a new item) and every
    one whose page alone does (1.344.0).
    build: whether the run builds first, so a package that cannot be made before the build is not yet a blocker."""
    progress = progress or (lambda **_: None)
    order = project.order()
    rows, versions, pages = {}, {}, {}
    try:
        pages = {row["mod"]: row["page"] for row in stage.pending(project)}
    except (PublishError, ValueError, OSError, KeyError):
        pass      # a mod that cannot be read is said where it is read below
    for name in order:
        item = project.mods[name]
        row = {"mod": name, "version": None, "title": None, "itemId": item.get("itemId"),
               "uploadedVersion": item.get("uploadedVersion"), "visibility": item.get("uploadedVisibility"),
               "hold": item.get("hold"), "requires": project.requires(name), "waiting": False,
               "pageWaiting": bool((pages.get(name) or {}).get("waiting")), "pageFingerprint": None,
               "chosen": False, "state": NOT_CHOSEN, "operation": None, "sendAs": None, "pastHold": False,
               "blockers": [], "notes": [], "onSteam": None}
        try:
            info = project.info(name)
            row.update(version=info.version, title=info.title)
            versions[name] = info.version
            row["waiting"] = not item.get("itemId") or item.get("uploadedVersion") != info.version
        except (PublishError, ValueError, OSError, KeyError) as error:
            row["blockers"].append(f"Not ready: {error}")
        rows[name] = row
    chosen = set(project.select(mods)) if mods else {n for n, r in rows.items() if r["waiting"] or r["pageWaiting"]}
    for name in chosen:
        rows[name]["chosen"] = True

    picked = [n for n in order if n in chosen]
    builds = {}
    try:
        from ... import install_checks, installs
        builds = install_checks.build_states(project.root, installs.load_config(project.root))
    except (ValueError, OSError, KeyError):
        builds = {}
    repository_dirty = None
    alone = {n for n in picked if page_alone(rows[n], project.mods[n], public)}      # no file of these goes up
    whole = [n for n in picked if n not in alone]
    installed, installed_note = installed_check(project, whole, builds) if checks.installed and whole else ({}, None)
    verdicts, verdict_note = (verdict_check(project, {n: versions[n] for n in whole if n in versions}, environ)
                              if checks.verdicts and whole else ({}, None))

    for position, name in enumerate(picked, 1):
        row, item = rows[name], project.mods[name]
        try:
            pictures = gallery.pending(project, name)
            row["galleryFingerprint"] = pictures["fingerprint"] if pictures else None
            if pictures:
                row["notes"].append("Its prepared gallery plan goes with this version (Steam client only)" if row["waiting"] else
                                    "Its prepared gallery plan waits: a page sent alone does not take it")
        except (PublishError, OSError, ValueError) as error:
            row["blockers"].append(f"Its gallery plan needs attention: {error}")
        progress(label=f"Checking {name}", step=position, of=len(picked))
        if row["blockers"]:                       # not readable: nothing else can be said
            row["state"] = BLOCKED
            continue
        version, held = row["version"], bool(item.get("hold"))
        recorded = item.get("uploadedVisibility") or "private"
        row["operation"] = "update" if item.get("itemId") else "create"
        said = presence.latest(project, name)
        row["onSteam"] = said
        if row["operation"] == "update" and said and said["state"] == presence.GONE:
            row["blockers"].append(f"Your Steam client says its item {item['itemId']} is gone from Steam: start it over first, so it "
                                   "goes up as a new item")
            row["state"] = BLOCKED
            continue
        if row["operation"] == "create":
            row["sendAs"] = "private"
        elif public and not held:
            row["sendAs"] = "public"
        else:
            row["sendAs"] = recorded
        if not row["waiting"] and row["sendAs"] == recorded and name not in alone:
            row["state"] = NOTHING
            row["notes"].append(f"Already on Steam at {version}, {recorded}")
            continue
        blockers = row["blockers"]
        if name in alone:
            row["operation"] = page_only.OPERATION
        if held:
            row["pastHold"] = True
            if not checks.past_hold:
                blockers.append(f"{item['hold']} (a held mod goes up only privately, after a yes past its hold)")
            elif row["operation"] != "create" and recorded != "private":
                blockers.append(f"It is held, and its item is {recorded} on Steam: a held mod goes up only privately")
            elif public:
                row["notes"].append("Held, so it goes up private, not public")
        if row["operation"] == "create":
            row["notes"].append("A new item: it goes up private" + (", and can be made public once you have tried it"
                                                                    if public else ""))

        paths = page_paths(project, name) if name in alone else mod_paths(project, name, builds)
        dirty = uncommitted(project, name, paths)
        if dirty is None:
            blockers.append("Its files could not be read from version control")
        elif dirty:
            blockers.append(f"Work on it is not committed ({len(dirty)} {'file' if len(dirty) == 1 else 'files'}, "
                            f"such as {dirty[0]})")
        ahead, upstream = unpushed(project, paths)
        if upstream is None:
            blockers.append("The branch has no copy on a remote, so its work cannot be known to be pushed")
        elif ahead:
            blockers.append(f"{ahead} {'commit' if ahead == 1 else 'commits'} on it {'is' if ahead == 1 else 'are'} "
                            f"not pushed to {upstream}")

        if name in alone:
            if not dirty:
                try:
                    made = page_only.plan(project, name)
                    row["pageFingerprint"] = made["fingerprint"]
                    row["notes"].append(f"Its page alone: {page_only.changed_words(made)} changed"
                                        + (f"; pictures at the tag {made['tag']}" if made["tag"] else ""))
                    if made["modFiles"]:
                        row["notes"].append("Its own files changed too: they wait for its next version")
                except (PublishError, ValueError, OSError) as error:
                    blockers.append(f"Its page cannot go: {error}")
            row["state"] = BLOCKED if blockers else GO
            continue

        try:
            payload = project.payload(name)
            found = stage.package_blockers(project, name, payload, version)
        except (PublishError, ValueError, OSError, KeyError) as error:
            found = []
            if build and upload.build_command(project, name):
                # The run builds first, and a package made from an old build is only out of date (Ostranauts' "rebuild first").
                row["notes"].append(f"Its package is checked again after the build: {error}")
            else:
                found = [f"Not ready: {error}"]
        for blocker in found:
            if held and blocker == item["hold"]:
                continue                          # a hold allows a private upload (acknowledge-hold)
            if stage.UNPUBLISHED_DEPENDENCY in blocker:
                continue                          # judged below, with the batch's other mods
            blockers.append(blocker)

        problem, stale = notes_state(project, name, version)
        if problem:
            blockers.append(f"Its release notes cannot be written: {problem}")
        if row["sendAs"] != "private":
            if repository_dirty is None:
                repository_dirty = project.dirty()
            if repository_dirty:
                blockers.append(f"It would go up {row['sendAs']}, and that needs every change in the repository committed")
            elif stale:
                blockers.append(f"It would go up {row['sendAs']}, and its release notes for {version} are not written and "
                                "committed yet: prepare it on its own and commit them first")
        elif stale:
            row["notes"].append(f"Its release notes for {version} are written as it goes")
        if installed.get(name):
            blockers.append(installed[name])
        if verdicts.get(name):
            blockers.append(verdicts[name])
        row["state"] = BLOCKED if blockers else GO

    # Libraries: judged in publication order, so a library's own state is known before the mods that need it.
    for name in picked:
        row = rows[name]
        if row["state"] != GO or row["operation"] == page_only.OPERATION:
            continue
        for library in row["requires"]:
            other = rows[library]
            if other["chosen"] and other["state"] == BLOCKED:
                row["blockers"].append(f"It needs {library}, which is blocked in this batch")
            elif other["chosen"] and other["state"] == GO:
                continue
            elif not other["itemId"]:
                row["blockers"].append(f"It needs {library}, which is not on Steam yet: add it to the batch")
            elif other["waiting"]:
                row["blockers"].append(f"It needs {library} {other['version']} from the repository, and Steam has "
                                       f"{other['uploadedVersion'] or 'an unknown version'}: add {library} to the batch")
        if row["blockers"]:
            row["state"] = BLOCKED

    listed = [rows[n] for n in order]
    result = {"public": bool(public), "build": bool(build), "mods": listed, "order": [r["mod"] for r in listed if r["state"] == GO],
              "checks": {"installed": "off" if not checks.installed else installed_note or "on",
                         "verdicts": "off" if not checks.verdicts else verdict_note or "on"}}
    result["fingerprint"] = fingerprint(result)
    return result


def fingerprint(found):
    """What a yes is for: every chosen mod's state, version, upload and blockers, and whether the batch goes public."""
    shown = [[r["mod"], r["state"], r["version"], r["operation"], r["sendAs"], r["pastHold"], r["blockers"],
              r.get("galleryFingerprint"), r["pageFingerprint"]]
             for r in found["mods"] if r["chosen"]]
    text = json.dumps({"public": found["public"], "build": found["build"], "mods": shown}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- the run

@dataclass
class Sending:
    """How every upload of the batch is sent, as the single upload takes it."""
    via: str = "steam"
    steam_user: str = None
    steamcmd: str = None
    steam_library: str = None
    new_console: bool = False


def run(project, mods=None, say=print, public=False, checks=Checks(), expect=None, what_if=False, no_build=False,
        sending=Sending(), steamcmd_run=upload.run_steamcmd, build_run=subprocess.run, environ=None, sender=None, progress=None):
    """The batch, after a fresh plan: each mod that may go, libraries first, through upload.upload. A mod that fails skips the
    mods that need it; the rest carry on. expect: the plan's fingerprint the owner said yes to; any other plan is refused.
    Returns (plan, results)."""
    progress = progress or (lambda **_: None)
    say = logged(say, run_log(environ))
    found = plan(project, mods, public, checks, environ, build=not no_build)
    if expect and found["fingerprint"] != expect:
        raise PublishError("The batch's plan changed since it was shown (a version, a blocker or the choice of mods): nothing "
                           "was sent. Look at the new plan, then say yes again.")
    go = [r for r in found["mods"] if r["state"] == GO]
    results = [{"mod": r["mod"], "version": r["version"], "outcome": BLOCKED, "why": "; ".join(r["blockers"])}
               for r in found["mods"] if r["state"] == BLOCKED]
    for row in go:
        say(f"In the batch: {row['mod']} {row['version']}, "
            + ({"create": "a new item, private", page_only.OPERATION: f"its page alone, {row['sendAs']}"}.get(
                row["operation"], f"an update, {row['sendAs']}"))
            + (", past its hold" if row["pastHold"] else ""))
    for row in found["mods"]:
        if row["state"] == BLOCKED:
            say(f"Left out: {row['mod']}: {'; '.join(row['blockers'])}")
    if not go:
        say("Nothing in this batch can go up.")
        return found, results
    if what_if:
        say("What-if: nothing built, prepared or uploaded.")
        return found, in_order(found, results + [{"mod": r["mod"], "version": r["version"], "outcome": WOULD, "why": ""}
                                                 for r in go])

    lost, built, broken, records = {}, set(), {}, []
    before = record_commits.snapshot(project, say)   # 1.257.0: before the release notes, so one commit carries the batch
    names = [r["mod"] for r in go if r["operation"] != page_only.OPERATION]   # a build command's "{mods}": one build for the whole batch (1.221.0)
    for position, row in enumerate(go, 1):
        name, version = row["mod"], row["version"]
        progress(label=f"Sending {name} {version} ({position} of {len(go)})", step=position, of=len(go) + 1)
        alone = row["operation"] == page_only.OPERATION
        failed_first = [n for n in needs(project, name) if n in lost] if not alone else []
        if failed_first:
            why = f"Skipped: it needs {failed_first[0]}, which did not go up"
            lost[name] = why
            results.append({"mod": name, "version": version, "outcome": SKIPPED, "why": why})
            say(f"--- {name} {version}: {why}")
            continue
        say(f"--- {name} {version}")

        def step(words):
            # Each step is shown and logged (1.221.0): a slow build or a wait for Steam never looks like a frozen bar.
            progress(label=f"{name} {version} ({position} of {len(go)}): {words}", step=position, of=len(go) + 1)
            say(words)
        try:
            if alone:
                step("Its page alone: waiting for Steam…")
                receipt = page_only.send(project, upload.Request(
                    name, page_only.OPERATION, steam_user=sending.steam_user, steamcmd=sending.steamcmd,
                    acknowledge_hold=row["pastHold"], via=sending.via, steam_library=sending.steam_library,
                    new_console=sending.new_console), say, steamcmd_run, environ=environ, sender=sender, progress=progress,
                    records=records, expect=row["pageFingerprint"])
                if receipt is None or not upload.read_receipt(receipt).get("senderOk"):
                    raise PublishError("Steam did not confirm its page; look at the item on Steam")
                results.append({"mod": name, "version": version, "outcome": SENT, "why": "its page alone"})
                continue
            command = upload.build_command(project, name, names)
            if command in broken:
                raise PublishError(broken[command])
            if not no_build and command and command not in built:
                step(f"Building (at most {upload.BUILD_SECONDS // 60} minutes)…")
                try:
                    upload.build(project, name, build_run, names)
                except PublishError as error:
                    broken[command] = str(error)
                    raise
                built.add(command)
            step("Writing its release notes…")
            notes.run(project, [name], write=True)
            step("Preparing the upload…")
            stage.prepare(project, name, say)
            step("Waiting for Steam…")
            upload.upload(project, upload.Request(
                name, row["operation"], row["sendAs"], steam_user=sending.steam_user, steamcmd=sending.steamcmd,
                acknowledge_hold=row["pastHold"], confirm_public=row["sendAs"] == "public", via=sending.via,
                steam_library=sending.steam_library, new_console=sending.new_console),
                say, steamcmd_run, environ=environ, sender=sender, progress=progress, records=records)
            item = project.mods[name]
            if item.get("uploadedVersion") != version or item.get("uploadedVisibility") != row["sendAs"]:
                raise PublishError(f"{version} was not recorded as uploaded {row['sendAs']}; check the item on Steam")
            results.append({"mod": name, "version": version, "outcome": SENT, "why": ""})
        except Exception as error:        # noqa: BLE001 - one mod's failure is reported, and the batch carries on
            if not alone:      # nothing in the batch waits for a page
                lost[name] = str(error)
            results.append({"mod": name, "version": version, "outcome": FAILED, "why": str(error)})
            say(f"Failed: {name} {version}: {error}")
    if records:
        progress(label="Committing the upload's record", step=len(go) + 1, of=len(go) + 1)
        upload.commit_records(project, before, records, say=say)
    progress(label="Batch finished", step=len(go) + 1, of=len(go) + 1)
    counts = {kind: sum(r["outcome"] == kind for r in results) for kind in (SENT, FAILED, SKIPPED, BLOCKED)}
    say(f"Batch finished: {counts[SENT]} sent, {counts[FAILED]} failed, {counts[SKIPPED]} skipped, {counts[BLOCKED]} left out."
        + (f" Commit {project.rel(project.catalogue_path)}." if counts[SENT] and not record_commits.enabled(project) else ""))
    return found, in_order(found, results)


def in_order(found, results):
    """Results in the batch's publication order, libraries first."""
    place = {r["mod"]: index for index, r in enumerate(found["mods"])}
    return sorted(results, key=lambda r: place.get(r["mod"], len(place)))


def failed(results):
    return any(r["outcome"] in (FAILED, SKIPPED) for r in results)
