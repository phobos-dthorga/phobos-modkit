"""steam-publish: release notes, staging, the owner-run uploader and records for a repository's Workshop items.

    python -m phobos_modkit steam-publish notes --check           release notes current? pages valid?
    python -m phobos_modkit steam-publish notes --write           write the per-version change notes
    python -m phobos_modkit steam-publish status                  every mod: package ready? blockers, sizes, order
    python -m phobos_modkit steam-publish pending                 which items have a newer version than uploaded
    python -m phobos_modkit steam-publish prepare Framework       stage a checked candidate, offline
    python -m phobos_modkit steam-publish upload Framework --create          OWNER ONLY: through the Steam client
    python -m phobos_modkit steam-publish upload Framework --update --via steamcmd   OWNER ONLY: SteamCMD asks for login
    python -m phobos_modkit steam-publish send-page Framework --what-if      OWNER ONLY without --what-if: its page alone
    python -m phobos_modkit steam-publish update --what-if        OWNER ONLY without --what-if: every due update
    python -m phobos_modkit steam-publish batch-plan [MODS] [--public]     several mods at once: order, blockers, skips
    python -m phobos_modkit steam-publish batch-run [MODS] --what-if       OWNER ONLY without --what-if: send that batch
    python -m phobos_modkit steam-publish pull --visibility --changelog      bring Steam's live state back
    python -m phobos_modkit steam-publish on-steam [--client]    are the items still on Steam? (--client: OWNER'S PRESS, as them)
    python -m phobos_modkit steam-publish start-over MODS|--all-gone [--apply]   forget items your Steam client named gone
    python -m phobos_modkit steam-publish change-notes            worksheets for tidying Change Notes tabs
    python -m phobos_modkit steam-publish page Framework [--check|--write] [--stdin|--from FILE]   the Workshop page
    python -m phobos_modkit steam-publish show Framework          one mod's card: next change note, tags, receipts
    python -m phobos_modkit steam-publish uploads --backfill [--apply]   each mod's upload history, rebuilt from receipts
    python -m phobos_modkit steam-publish welcome Framework [--out DIR]  the in-game news and card features it would ship

Run from the repository (or pass --root); the catalogue is config/workshop-publishing.json unless --catalogue says
otherwise. Mods are named in full or by a unique ending (Framework for PhobosFramework). Only upload, send-page, update and
reconcile write Steam's answers, and only upload, send-page and update reach Steam with the owner's account, through the running Steam
client (--via steam, the default) or SteamCMD (--via steamcmd): those are for the owner's own press or console alone, never
for an agent, a test or CI. pull reads Steam's public API without a key. on-steam reads it too, or with --client asks the running
Steam client as the owner (their press alone: Steam shows them playing the game meanwhile); start-over --apply writes, and only for
items that client named as gone.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

from ... import cache as derived
from ...report import Bullets, Code, Report, Table, envelope_text, home_redactor, keep, render_markdown
from .. import workshop
from . import batch, editor, gallery, notes, older, page_only, presence, pull, senders, stage, upload, welcome_files, worksheets
from ..client import SteamError
from .project import STAGING_CACHE, Project, PublishError
from ...manifest import OWNER_PRESS, READS, RUNS, WRITES
from ...progress import Progress

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    g = common.add_argument_group("project")
    g.add_argument("--root", help="the repository (default: the current folder)")
    g.add_argument("--catalogue", help="the Workshop catalogue, relative to the root (default config/workshop-publishing.json)")
    g.add_argument("--cache", help="the kit's cache folder, where candidates are staged (else PHOBOS_MODKIT_CACHE, settings, temp)")
    g.add_argument("--settings", help="a JSON settings file with modkitCachePath")
    o = common.add_argument_group("output")
    o.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    o.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")

    p = argparse.ArgumentParser(prog="steam-publish", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", metavar="command")
    s = sub.add_parser("notes", parents=[common], help="check or write per-version change notes from changelogs")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: every one it applies to)")
    s.add_argument("--version", help="one version only (needs one mod)")
    s.add_argument("--base", help="also require changelog and page edits for content changed since this commit")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fail when generated files are missing or stale")
    mode.add_argument("--write", action="store_true", help="write missing or stale files")
    sub.add_parser("status", parents=[common], help="every mod's package, blockers, sizes and publication order")
    sub.add_parser("pending", parents=[common], help="which items have a newer version than the one uploaded, or a changed page")
    s = sub.add_parser("prepare", parents=[common], help="stage a checked candidate for one mod, offline")
    s.add_argument("mod", help="the mod, in full or by a unique ending (Framework for PhobosFramework)")
    s.add_argument("--build", action="store_true", help="run the catalogue's build command first")
    s = sub.add_parser("verify", parents=[common], help="re-check a staged candidate's files")
    s.add_argument("candidate", help="the staged candidate's folder")
    s = sub.add_parser("upload", parents=[common], help="OWNER ONLY: send one candidate to Steam")
    s.add_argument("mod", help="the mod, in full or by a unique ending (Framework for PhobosFramework)")
    op = s.add_mutually_exclusive_group(required=True)
    op.add_argument("--create", action="store_const", const="create", dest="operation", help="a new item (always private)")
    op.add_argument("--update", action="store_const", const="update", dest="operation", help="the mod's existing item")
    s.add_argument("--visibility", choices=sorted(upload.VISIBILITY_ALIASES), help="default: private, or the recorded one")
    s.add_argument("--candidate", help="a staged candidate folder (default: the newest)")
    s.add_argument("--confirm-public", action="store_true", help="needed the first time an item goes public")
    s.add_argument("--force", action="store_true", help="send a version already on Steam again")
    upload_options(s)
    s = sub.add_parser("send-page", parents=[common], help="OWNER ONLY: send a mod's changed page and its pictures alone, at the "
                                                           "version Steam has")
    s.add_argument("mod", help="the mod, in full or by a unique ending (Framework for PhobosFramework)")
    s.add_argument("--force", action="store_true", help="send a page Steam already has again")
    s.add_argument("--expect", metavar="FINGERPRINT", help="refuse a page other than the one shown (page.fingerprint in show --json)")
    upload_options(s)
    s = sub.add_parser("update", parents=[common], help="OWNER ONLY: build, prepare and update every due item")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: every one it applies to)")
    s.add_argument("--no-build", action="store_true", help="stage what is already built")
    upload_options(s)
    s = sub.add_parser("batch-plan", parents=[common], help="several mods at once: what would go up, in which order, and why "
                                                           "any is left out")
    batch_options(s)
    s.add_argument("--acknowledge-hold", action="store_true", help="take held mods too, private only (as batch-run's)")
    s = sub.add_parser("batch-run", parents=[common], help="OWNER ONLY: send a batch, one mod at a time, libraries first")
    batch_options(s)
    s.add_argument("--expect", help="the plan's fingerprint the owner said yes to; any other plan is refused")
    upload_options(s)
    s = sub.add_parser("reconcile", parents=[common], help="settle an uncertain upload's receipt")
    s.add_argument("receipt", help="the upload's receipt folder")
    who = s.add_mutually_exclusive_group(required=True)
    who.add_argument("--item-id", help="the item Steam shows")
    who.add_argument("--not-created", action="store_true", help="Steam shows no such item")
    s = sub.add_parser("pull", parents=[common], help="bring Steam's live visibility, page and release dates back")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: every one it applies to)")
    for area in pull.AREAS:
        s.add_argument(f"--{area}", action="store_true", help=f"bring back the item's {area}; without any of the three, only report")
    s.add_argument("--write", action="store_true", help="apply; default only reports")
    s = sub.add_parser("on-steam", parents=[common], help="whether each item is still on Steam; keeps the answer for the "
                                                         "Publish page")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: every one it applies to)")
    s.add_argument("--client", action="store_true", help="OWNER'S PRESS: ask the running Steam client as its signed-in owner, "
                                                         "which sees private items too; else Steam's public pages")
    s.add_argument("--steam-library", help="the game's steam_api library, when it cannot be found")
    s = sub.add_parser("start-over", parents=[common], help="forget items your own Steam client named as gone, so the next "
                                                           "upload makes new ones")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: show every mod's state)")
    s.add_argument("--all-gone", action="store_true", help="every mod your Steam client named as gone")
    s.add_argument("--apply", action="store_true", help="do it, keeping a copy of what it replaces; default only plans")
    s = sub.add_parser("page", parents=[common], help="a mod's Workshop page with its problems; check or save a new text")
    s.add_argument("mod", help="the mod, in full or by a unique ending (Framework for PhobosFramework)")
    mode = s.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="check the text given, without writing")
    mode.add_argument("--write", action="store_true", help="save the text given, only when it has no problems")
    source = s.add_mutually_exclusive_group()
    source.add_argument("--stdin", action="store_true", help="the text, as UTF-8 on standard input")
    source.add_argument("--from", dest="source", help="the text, from a file")
    s.add_argument("--expect", metavar="FINGERPRINT", help="with --write: save only when the page file still has this fingerprint, "
                   "as page gave it when the editing began")
    s = sub.add_parser("show", parents=[common], help="one mod's card: next change note, tags, Required items, receipts")
    s.add_argument("mod", help="the mod, in full or by a unique ending (Framework for PhobosFramework)")
    s = sub.add_parser("uploads", parents=[common], help="each mod's upload history, the in-game news is built from")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: every one it applies to)")
    s.add_argument("--backfill", action="store_true", help="rebuild it from the upload receipts, each marked archive")
    s.add_argument("--apply", action="store_true", help="with --backfill: save it in the catalogue (else a preview)")
    s = sub.add_parser("welcome", parents=[common], help="the welcome kit's files a mod would ship: in-game news, card features")
    s.add_argument("mod", help="the mod, in full or by a unique ending (Framework for PhobosFramework)")
    s.add_argument("--out", help="write them into this folder, such as the installed copy (else only a summary)")
    s = sub.add_parser("change-notes", parents=[common], help="worksheets for tidying each item's Change Notes tab")
    s.add_argument("mods", nargs="*", help="the mods, in full or by a unique ending (none named: every one it applies to)")
    s.add_argument("--no-write", action="store_true", help="only count entries")
    s = sub.add_parser("gallery", parents=[common], help="plan a Workshop image gallery; refresh and send use the owner's Steam client")
    s.add_argument("action", choices=("show", "plan", "discard", "send"), help="show local state, save wanted order, discard it, or send pictures only")
    s.add_argument("mod", help="the mod, in full or by a unique ending")
    s.add_argument("--refresh", action="store_true", help="OWNER'S PRESS: read the current gallery through Steam (show only)")
    source = s.add_mutually_exclusive_group()
    source.add_argument("--stdin", action="store_true", help="wanted order as a JSON list on standard input (plan only)")
    source.add_argument("--from", dest="source", help="wanted order as a JSON list from a file (plan only)")
    s.add_argument("--ffmpeg", help="FFmpeg for smaller JPEG copies; else ffmpegPath, PHOBOS_FFMPEG, or PATH")
    s.add_argument("--via", choices=senders.CHOICES, default="steam", help="gallery sending requires steam; steamcmd is refused")
    s.add_argument("--steam-library", help="the game's steam_api library, when it cannot be found")
    s.add_argument("--what-if", action="store_true", help="send only: verify the local plan, write nothing and never ask Steam")
    s.add_argument("--expect", help="send only: refuse a plan with a different fingerprint from the one shown")
    return p


def upload_options(s):
    s.add_argument("--via", choices=senders.CHOICES, default="steam",
                   help="steam: the running, signed-in Steam client (default); steamcmd: Valve's SteamCMD")
    s.add_argument("--steam-library", help="the game's steam_api library, when it cannot be found; remembered locally")
    s.add_argument("--new-console", action="store_true", help="SteamCMD in a console window of its own (for a program)")
    s.add_argument("--steam-user", help="SteamCMD: the Steam account name, remembered locally; never a password")
    s.add_argument("--steamcmd", help="SteamCMD: its program, remembered locally")
    s.add_argument("--acknowledge-hold", action="store_true", help="private only: pass holds and unpublished dependencies")
    s.add_argument("--what-if", action="store_true", help="show the plan; write nothing and never ask Steam")


def batch_options(s):
    s.add_argument("mods", nargs="*", help="the batch, in full or by a unique ending (none named: every mod with a version or a page waiting)")
    s.add_argument("--public", action="store_true", help="make the batch's items public too (new items still go up private)")
    s.add_argument("--check-installed", action=argparse.BooleanOptionalAction, default=True,
                   help="leave out a mod whose installed copy differs from the repository (default: on)")
    s.add_argument("--check-verdicts", action=argparse.BooleanOptionalAction, default=False,
                   help="leave out a mod with a test row for its version that has no verdict (default: off)")
    s.add_argument("--no-build", action="store_true", help="stage what is already built, without building first")


def batch_checks(args):
    return batch.Checks(installed=args.check_installed, verdicts=args.check_verdicts, past_hold=args.acknowledge_hold)


# ---- reports ----

def gallery_report(project, args, say, environ, stdin):
    import json
    mod = project.resolve(args.mod)
    if args.refresh and args.action != "show" or (args.stdin or args.source) and args.action != "plan":
        raise PublishError("--refresh belongs to gallery show; --stdin and --from belong to gallery plan.")
    if (args.what_if or args.expect) and args.action != "send":
        raise PublishError("--what-if and --expect belong to gallery send.")
    with gallery.locked(project, mod):
        if args.action == "discard":
            state = gallery.discard(project, mod)
        elif args.action == "plan":
            if not args.stdin and not args.source:
                raise PublishError("Give the wanted gallery order with --stdin or --from FILE.")
            text = stdin.read() if args.stdin else Path(args.source).read_text(encoding="utf-8-sig")
            state = gallery.plan(project, mod, json.loads(text), ffmpeg=args.ffmpeg, environ=environ,
                                 settings_file=project.root / ".local/install-settings.json", progress=Progress(environ))
        elif args.action == "send":
            found = gallery.send(project, mod, args.via, args.what_if, say, named=args.steam_library,
                                 saved=upload.settings(project), environ=environ, expect=args.expect, progress=Progress(environ))
            message = ("What-if: nothing written or sent." if args.what_if else
                       "Nothing to send." if found.get("nothingToSend") else
                       "Steam accepted the gallery update. Check the item's gallery on Steam." if found["ok"] else
                       "Steam did not confirm the gallery update. Check Steam before trying again.")
            return Report("Workshop gallery", [message]), EXIT_OK if found["ok"] else EXIT_FAILED, found
        elif args.refresh:
            state = gallery.refresh(project, mod, named=args.steam_library, saved=upload.settings(project), environ=environ,
                                    progress=Progress(environ))
        else:
            state = gallery.read(project, mod)
    report = Report(f"Workshop gallery: {mod}")
    report.lines.append("Only additional gallery previews are listed; the item's cover is separate.")
    if state["base"] is None:
        report.lines.append("Read the current gallery with show --refresh before planning changes.")
    else:
        report.section("On Steam at the last reading", Table(["Index", "File", "Type", "URL"],
            [[r["index"], r["filename"], r["type"], r["url"]] for r in state["base"]]))
    if state["wanted"] is not None:
        report.section("Wanted order", Table(["Position", "Existing index", "Prepared copy", "Original bytes", "Sent bytes", "Converted"],
            [[i, r.get("index", ""), r.get("prepared", "kept on Steam"), r.get("sourceBytes", ""),
              r.get("bytes", ""), r.get("converted", False)] for i, r in enumerate(state["wanted"])]))
    return report, EXIT_OK, {"mod": mod, **state, "hasChanges": gallery.changes(state)}


def notes_report(project, args):
    state, checked, rows = notes.run(project, args.mods, args.version, args.write, args.base)
    if state == "stale" and not args.check:
        state = "preview"
    report = Report(f"Release notes: {state}")
    report.lines.append(f"{checked} release entries checked; " + (
        f"{len(rows)} generated files written." if state == "written" else
        f"{len(rows)} generated files missing or stale." if rows else "every generated file is current."))
    cleared = sum(r[1] == notes.LEFTOVER for r in rows)
    if cleared:
        report.lines.append(f"{cleared} of them {'is a leftover draft' if cleared == 1 else 'are leftover drafts'} with no changelog "
                            f"entry, {'removed' if state == 'written' else 'removed by --write'}.")
    if rows:
        report.section("Files", Table(["File", "SHA-256"], [r[:2] for r in rows]))
    if state == "preview":
        for path, _, text in rows:
            if text:
                report.section(path, Code(text.splitlines(), "bbcode"), level=3)
        report.lines.append("Nothing written. Add --write to save them.")
    data = {"state": state, "checked": checked, "files": [r[0] for r in rows]}
    return report, EXIT_FAILED if state == "stale" else EXIT_OK, data


def status_report(project):
    rows = stage.status(project)
    data = {"game": project.adapter.title if hasattr(project.adapter, "title") else project.adapter.name,
            "appId": str(project.config["appId"]), "mods": rows}
    report = Report("Workshop status")
    report.lines.append("Publication order, dependencies first: " + ", ".join(r["mod"] for r in rows) + ".")
    report.section("Mods", Table(["Mod", "Version", "Item", "Next", "Package", "Description bytes", "Change note bytes"],
                                 [[r["mod"], r.get("version", ""), r["itemId"] or "none", r.get("operation", ""),
                                   r["package"], r.get("sizes", {}).get("descriptionBytes", ""),
                                   r.get("sizes", {}).get("changeNoteBytes", "")] for r in rows]))
    problems = [f"{r['mod']}: {b}" for r in rows for b in r["blockers"]] + \
               [f"{r['mod']}: {r['error']}" for r in rows if r.get("error")]
    report.section("Blockers and errors", Bullets(problems) if problems else "None.")
    return report, EXIT_OK, data


def pending_report(project):
    rows = stage.pending(project)
    report = Report("Workshop updates due")
    due = [r["mod"] for r in rows if r["needsUpload"]]
    pages = [r["mod"] for r in rows if r["page"]["waiting"]]
    report.lines.append(f"{len(due)} of {len(rows)} items need an upload" + (f": {', '.join(due)}." if due else "."))
    if pages:
        report.lines.append(f"{len(pages)} more {'has' if len(pages) == 1 else 'have'} only a changed page, which can go alone "
                            f"(steam-publish send-page): {', '.join(pages)}.")
    report.section("Mods", Table(["Mod", "Version", "Item", "Uploaded", "Visibility", "Due"],
                                 [[r["mod"], r["version"], r["itemId"] or "none", r["uploadedVersion"] or "",
                                   r["uploadedVisibility"] or "", "yes" if r["needsUpload"] else "page alone" if r["page"]["waiting"]
                                   else ""] for r in rows]))
    return report, EXIT_OK, {"mods": rows}


STATE_WORDS = {batch.GO: "goes up", batch.BLOCKED: "left out", batch.NOT_CHOSEN: "not chosen",
               batch.NOTHING: "nothing to send"}


def batch_plan_report(found):
    report = Report("Workshop batch: plan")
    going = [r for r in found["mods"] if r["state"] == batch.GO]
    report.lines.append(f"{len(going)} {'mod goes' if len(going) == 1 else 'mods go'} up, libraries first"
                        + (": " + ", ".join(r["mod"] for r in going) + "." if going else "."))
    if found["public"]:
        report.lines.append("The batch makes its items public; new items still go up private.")
    report.lines.append(f"Installed copies: {found['checks']['installed']}. Test verdicts: {found['checks']['verdicts']}. "
                        f"Plan {found['fingerprint']}.")
    report.section("Mods", Table(["Mod", "Version", "On Steam", "In this batch", "Goes up as"], [
        [r["mod"], r["version"] or "", r["uploadedVersion"] or ("none" if not r["itemId"] else ""), STATE_WORDS[r["state"]],
         (r["sendAs"] or "") + (", its page alone" if r["operation"] == page_only.OPERATION else "") + (", past its hold" if r["pastHold"] and r["state"] == batch.GO else "")]
        for r in found["mods"]]))
    why = [f"{r['mod']}: {b}" for r in found["mods"] for b in r["blockers"] if r["chosen"]]
    report.section("Left out, and why", Bullets(why) if why else "None.")
    said = [f"{r['mod']}: {n}" for r in found["mods"] for n in r["notes"] if r["chosen"]]
    if said:
        report.section("Notes", Bullets(said))
    return report


def batch_run_report(found, results, lines, what_if):
    title = "Workshop batch: what-if" if what_if else "Workshop batch"
    report = Report(title, list(lines))
    report.section("Results", Table(["Mod", "Version", "Outcome", "Why"],
                                    [[r["mod"], r["version"] or "", r["outcome"], r["why"]] for r in results])
                   if results else "Nothing was in the batch.")
    data = {"ok": not batch.failed(results), "plan": found, "results": results, "lines": lines}
    if what_if:
        data["whatIf"] = True
    return report, EXIT_FAILED if batch.failed(results) else EXIT_OK, data


def manifest_report(title, folder, manifest):
    report = Report(title)
    report.lines += [f"{manifest['mod']} {manifest['version']}: {manifest['operation']}"
                     + (f" of item {manifest['itemId']}" if manifest["itemId"] else " of a new item") + ".",
                     f"Candidate: {folder}",
                     f"{len(manifest['files'])} files; change note covers {', '.join(manifest['changeNoteVersions'])}."]
    if manifest.get("workingTreeDirty"):
        report.lines.append("Prepared from uncommitted changes: good for a private test only.")
    report.section("Blockers", Bullets(manifest["blockers"]) if manifest["blockers"] else "None.")
    required = [f"{r['name']} ({r['itemId'] or 'not published yet'})" for r in manifest["requiredItemDetails"]]
    report.section("Required items to set on Steam", Bullets(required) if required else "None.")
    return report


def pull_report(project, args, post):
    areas = {a for a in pull.AREAS if getattr(args, a)}
    rows, changes = pull.plan(project, args.mods, areas, post)
    if args.write and changes:
        pull.apply(project, changes)
    state = "written" if args.write and changes else "preview" if changes else "unchanged"
    report = Report(f"Pull from Steam: {state}")
    for row in rows:
        live = f"{row['visibility']} on Steam, last updated {row['updated']}" if row.get("visibility") else ""
        report.section(row["mod"], *( [live] if live else []), Bullets(row["changes"] + row["notes"]) if
                       row["changes"] or row["notes"] else "Nothing to change.")
    if not areas:
        report.lines.append("Report only: add --visibility, --description and/or --changelog to choose what to pull.")
    elif state == "preview":
        report.lines.append("Nothing written. Add --write to apply, then review and commit.")
    elif state == "written":
        report.lines.append("Written: " + ", ".join(sorted(project.rel(p) for p in changes)) + ". Review and commit.")
    written = sorted(project.rel(p) for p in changes) if state == "written" else []
    return report, EXIT_OK, {"rows": rows, "written": written}


def on_steam_report(project, args, post, say, environ):
    from .upload import settings
    found = presence.read(project, args.mods, args.client, say, post, environ, args.steam_library, settings(project))
    rows = found["items"]
    gone = [m for m, r in rows.items() if r["state"] == presence.GONE]
    hidden = [m for m, r in rows.items() if r["state"] == presence.HIDDEN]
    report = Report("On Steam: as you" if found["via"] == presence.CLIENT else "On Steam: public pages")
    if found["why"]:
        report.lines.append(found["why"])
    report.lines.append("Asked your own Steam client, which sees your private items too." if found["via"] == presence.CLIENT
                        else "Read Steam's public pages, which show no private or friends-only item, so a hidden item may be "
                             "deleted or only private. Asking your own Steam client tells which.")
    if gone:
        report.lines.append(f"{len(gone)} gone from Steam: {', '.join(gone)}. Start them over to make new items "
                            "(steam-publish start-over --all-gone --apply).")
    elif hidden:
        report.lines.append(f"{len(hidden)} not visible publicly: {', '.join(hidden)}.")
    report.section("Items", Table(["Mod", "Item", "On Steam", "Steam's code"],
                                  [[m, r["itemId"] or "none", r["words"], "" if r["result"] is None else r["result"]]
                                   for m, r in rows.items()]))
    return report, EXIT_OK, found


def start_over_report(project, args):
    if args.apply and not (args.mods or args.all_gone):
        raise PublishError("Name the mods to start over, or pass --all-gone")
    rows = presence.start_over(project, args.mods, args.all_gone, args.apply)
    done = [r for r in rows if r["kept"]]
    ready = [r for r in rows if r["ready"]]
    title = "Start over: done" if args.apply and done else "Start over: plan"
    report = Report(title)
    if args.apply:
        report.lines.append(f"{len(done)} started over: " + (", ".join(r["mod"] for r in done) if done else "none") + ". Each "
                            "one's next upload makes a new private item. Review and commit the changed files.")
    else:
        report.lines.append(f"{len(ready)} can start over" + (": " + ", ".join(r["mod"] for r in ready) if ready else "")
                            + ". Nothing written; add --apply to do it.")
    report.lines.append("Changelogs keep their Released marks: Start over never touches them.")
    report.section("Mods", Table(["Mod", "Item", "Start over", "Copy kept in"],
                                 [[r["mod"], r["itemId"] or "none", "done" if r["kept"] else "ready" if r["ready"] else
                                   f"no: {r['why']}", r["kept"] or ""] for r in rows]))
    said = [f"{r['mod']}: {n}" for r in rows for n in r["notes"] if r["ready"]]
    if said:
        report.section("Notes", Bullets(said))
    return report, EXIT_OK, {"rows": rows, "applied": bool(args.apply)}


def page_report(project, args, stdin):
    mod = project.resolve(args.mod)
    text = None
    if args.stdin:
        text = stdin.buffer.read().decode("utf-8-sig") if hasattr(stdin, "buffer") else stdin.read()
    elif args.source:
        text = Path(args.source).read_text(encoding="utf-8-sig")
    if (args.check or args.write) and text is None:
        raise PublishError("Give the text with --stdin or --from FILE")
    if args.expect is not None and not args.write:
        raise PublishError("--expect belongs to --write")
    found = editor.page_write(project, mod, text, args.expect) if args.write else editor.page_info(project, mod, text)
    report = Report(f"Workshop page: {mod}" + (" (saved)" if args.write else ""))
    report.lines.append(f"{found['path']}: {found['bytes']:,} of {found['budget']:,} bytes"
                        + ("" if found["exists"] else "; not written yet, a starter is shown") + ".")
    report.section("Problems", Bullets(found["problems"]) if found["problems"] else "None.")
    return report, EXIT_FAILED if args.check and found["problems"] else EXIT_OK, found


def show_report(project, args):
    found = editor.show(project, project.resolve(args.mod))
    report = Report(f"Workshop card: {found['mod']}")
    if found.get("error"):
        report.lines.append(f"Not ready: {found['error']}")
        if found.get("page"):
            report.lines.append(page_line(found["page"], found["mod"]))
    else:
        report.lines.append(f"{found['title']} {found['version']}: {found['operation']}"
                            + (f" of item {found['itemId']}" if found["itemId"] else " of a new item") + ".")
        report.lines.append(page_line(found["page"], found["mod"]))
        report.lines.append("Tags: " + (", ".join(found["tags"]) or "none") + ".")
        report.section("Change note", Code(found["changeNote"].splitlines(), "bbcode"))
        welcome = welcome_lines(project, found["mod"])
        if welcome:
            report.section("Welcome kit", Bullets(welcome))
    report.section("Uploads", Table(["When", "Version", "How", "Visibility", "Status"],
                                    [[r["startedAt"] or r["folder"], r["version"], r["via"] or "steamcmd",
                                      r["visibility"], r["status"]] for r in found["receipts"]]) if found["receipts"]
                   else "None yet.")
    return report, EXIT_OK, found


def page_line(page, mod):
    """The card's line on its page alone (1.344.0)."""
    if page["problem"]:
        return f"Page alone: it changed, and cannot go yet: {page['problem']}"
    if not page["waiting"]:
        return f"Page alone: {page['why']}."
    return (f"Page alone: ready. Changed since Steam was sent it: {page_only.changed_words(page)}."
            + (f" Its pictures go at the tag {page['tag']}." if page["tag"] else "")
            + (" The mod's own files changed too, and wait for its next version." if page["modFiles"] else "")
            + f" steam-publish send-page {mod} sends it: the owner's press or console only.")


def welcome_lines(project, mod):
    """The welcome kit's lines on a card, or none for a game without its renderer (1.244.0)."""
    found = welcome_files.summary(project, mod)
    if not found:
        return []
    newest = found["newest"]
    lines = [f"In-game news: {found['newsPages']} pages, {len(found['opensByItself'])} opening by themselves."]
    if newest:
        lines.append(f"Newest page, {newest['version']}" + (" (the next upload)" if newest["pending"] else "")
                     + f": {newest['headline'] or '(no bold opening: a plain headline)'}; "
                     + ", ".join(s["heading"] for s in newest["sections"] + newest["modders"]) + ".")
    facing = found.get("ownerFacing") or []
    if facing:
        lines.append(f"{len(facing)} item{'s' if len(facing) != 1 else ''} on the newest page still speak{'' if len(facing) != 1 else 's'} "
                     "to maintainers (the owner, a session, a file or a record's code): reword for players before the upload. "
                     "First: " + facing[0][:160])
    lines.append(f"Setup card: {found['features']} features" + (f" in {len(found['groups'])} groups." if found["groups"] else "."))
    steps = found.get("firstSteps")
    if steps is not None:
        lines.append(first_steps_line(steps))
    return lines


def first_steps_line(steps):
    """The first-steps line on a card (1.247.0): when they last changed, and how much was added since."""
    if not steps["files"]:
        return "First steps: none."
    added = steps["addedSince"]
    if not added:
        return f"First steps: last changed {steps['changed']}; nothing added since."
    versions = len({a["version"] for a in added})
    return (f"First steps: last changed {steps['changed']}; {len(added)} Added item{'s' if len(added) != 1 else ''} in {versions} "
            f"version{'s' if versions != 1 else ''} since: worth a look before the release.")


def uploads_report(project, args):
    names = project.select(args.mods, default=sorted(project.mods))
    rows, data, changed = [], {}, False
    for mod in names:
        if not args.backfill:
            history = project.mods[mod].get("uploads") or []
            rows.append([mod, len(history), history[-1]["version"] if history else "", ""])
            data[mod] = history
            continue
        history, added = welcome_files.backfill(project, mod)
        rows.append([mod, len(history), history[-1]["version"] if history else "", len(added)])
        data[mod] = history
        if args.apply and added:
            project.mods[mod]["uploads"] = history
            changed = True
    if changed:
        project.save()
    title = "Upload history" + (" rebuilt from the receipts" if args.backfill else "")
    report = Report(title, ["Saved in the catalogue." if changed else
                            "A preview: add --apply to save it." if args.backfill else "As the catalogue keeps it."])
    report.section("Mods", Table(["Mod", "Uploads", "Last", "From receipts"], rows))
    return report, EXIT_OK, {"uploads": data, "saved": changed}


def welcome_report(project, args):
    mod = project.resolve(args.mod)
    files = welcome_files.generated(project, mod)
    report = Report(f"Welcome files: {mod}", welcome_lines(project, mod) or ["This game has no welcome renderer."])
    written = []
    if args.out:
        folder = Path(args.out)
        for relative, data in sorted(files.items()):
            target = folder / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_file() or target.read_bytes() != data:
                target.write_bytes(data)
            written.append(relative)
        report.section("Written", Bullets([f"{folder.name}/{r}" for r in written]))
    else:
        report.section("Files", Bullets([f"{r}: {len(d):,} bytes" for r, d in sorted(files.items())]))
    return report, EXIT_OK, {"files": sorted(files), "written": written, "summary": welcome_files.summary(project, mod)}


def worksheets_report(project, args):
    rows = worksheets.run(project, args.mods, not args.no_write)
    report = Report("Change-note worksheets")
    report.section("Items", Table(["Mod", "Change notes", "To replace", "Worksheet"],
                                  [[m, n, r, "" if args.no_write else w] for m, n, r, w in rows]))
    return report, EXIT_OK


# ---- running ----

def main(argv=None, root=None, payload=None, settings_file=None, environ=None, out=None, post=None, run=None,
         build_run=None, adapters=None, sender=None, stdin=None):
    """Run the command. A game repository's wrapper passes root, settings_file and, if it has one, a payload hook
    (project, mod) -> {relative path: bytes}. Tests pass stand-ins for Steam (post, run and build_run)."""
    out = out or sys.stdout
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help(out)
        return EXIT_USAGE
    redact = keep if args.no_redact else home_redactor()
    lines = []      # with --json, what the uploader says goes into the envelope instead of loose lines (1.101.0)

    def say(line):
        if args.json:
            lines.append(redact(str(line)))
        else:
            print(redact(str(line)), file=out, flush=True)
    if adapters is None:
        from ...games import publish_adapters
        adapters = publish_adapters()
    try:
        cache = derived.folder(STAGING_CACHE, args.cache, environ, args.settings or settings_file)
        project = Project.load(args.root or root or Path.cwd(), adapters, args.catalogue, payload, cache)
        result = dispatch(project, args, say, post or workshop.http_post, run or upload.run_steamcmd,
                          build_run or subprocess.run, environ, sender, stdin or sys.stdin, lines)
        report, code, data = (*result, None) if len(result) == 2 else result
    except (PublishError, ValueError, OSError, KeyError, subprocess.SubprocessError, workshop.WorkshopError, SteamError) as error:
        report, code = Report("steam-publish: error", [*lines, str(error)]), EXIT_FAILED
        data = {"ok": False, "refusal": redact(str(error)), "lines": lines}
    if report is not None:
        print(envelope_text("steam-publish", report, redact, data) if args.json
              else render_markdown(report, redact), file=out)
    return code


def sent_report(title, receipt_dir, lines, what_if, extra=None):
    """An upload's answer as data: ok means nothing was due, a what-if, or a receipt whose sender said it went up."""
    receipt = upload.read_receipt(receipt_dir) if receipt_dir else None
    ok = receipt is None or bool(receipt.get("senderOk"))
    data = {"ok": ok, "receipt": str(receipt_dir) if receipt_dir else None, "itemId": (receipt or {}).get("itemId"),
            "status": (receipt or {}).get("status"), "lines": lines, **(extra or {})}
    if what_if:
        data["whatIf"] = True
    return Report(title, list(lines)), EXIT_OK if ok else EXIT_FAILED, data


def dispatch(project, args, say, post, run, build_run, environ, sender=None, stdin=None, lines=None):
    command = args.command
    if command == "gallery":
        return gallery_report(project, args, say, environ, stdin)
    if command == "notes":
        return notes_report(project, args)
    if command == "status":
        return status_report(project)
    if command == "pending":
        return pending_report(project)
    if command == "prepare":
        mod = project.resolve(args.mod)
        if args.build and not upload.build(project, mod, build_run):
            raise PublishError("--build needs a build command in the catalogue")
        folder, manifest = stage.prepare(project, mod, say)
        return (manifest_report("Candidate prepared (offline)", folder, manifest), EXIT_OK,
                {"candidate": str(folder), "manifest": manifest})
    if command == "verify":
        manifest = stage.verify(older.rebuilt(project, args.candidate))
        return manifest_report("Candidate verified (offline)", args.candidate, manifest), EXIT_OK
    if command == "upload":
        request = upload.Request(args.mod, args.operation, args.visibility, args.candidate, args.steam_user,
                                 args.steamcmd, args.acknowledge_hold, args.confirm_public, args.what_if, args.force,
                                 args.via, args.steam_library, args.new_console)
        receipt_dir = upload.upload(project, request, say, run, environ=environ, sender=sender, progress=Progress(environ))
        if not args.json:
            return None, EXIT_OK
        return sent_report("Workshop upload", receipt_dir, lines, args.what_if)
    if command == "send-page":
        request = upload.Request(args.mod, page_only.OPERATION, steam_user=args.steam_user, steamcmd=args.steamcmd,
                                 acknowledge_hold=args.acknowledge_hold, what_if=args.what_if, force=args.force, via=args.via,
                                 steam_library=args.steam_library, new_console=args.new_console)
        receipt_dir = page_only.send(project, request, say, run, environ=environ, sender=sender, progress=Progress(environ),
                                     expect=args.expect)
        if not args.json:
            return None, EXIT_OK
        return sent_report("Workshop page", receipt_dir, lines, args.what_if)
    if command == "update":
        done = upload.update_all(project, args.mods, say, args.no_build, args.what_if, args.acknowledge_hold,
                                 args.steam_user, args.steamcmd, run, build_run, environ, args.via, sender,
                                 args.steam_library, args.new_console, Progress(environ))
        if not args.json:
            return None, EXIT_OK
        return sent_report("Workshop updates", None, lines, args.what_if, {"updated": done})
    if command == "batch-plan":
        found = batch.plan(project, args.mods, args.public, batch_checks(args), environ, Progress(environ), not args.no_build)
        return batch_plan_report(found), EXIT_OK, found
    if command == "batch-run":
        sending = batch.Sending(args.via, args.steam_user, args.steamcmd, args.steam_library, args.new_console)
        found, results = batch.run(project, args.mods, say, args.public, batch_checks(args), args.expect, args.what_if,
                                   args.no_build, sending, run, build_run, environ, sender, Progress(environ))
        report, code, data = batch_run_report(found, results, [] if not args.json else lines, args.what_if)
        return report, code, data
    if command == "reconcile":
        said = []
        state = upload.reconcile(project, args.receipt, args.item_id, args.not_created, say=said.append)
        return Report("Receipt reconciled", [f"Marked {state}.", *said]), EXIT_OK
    if command == "pull":
        return pull_report(project, args, post)
    if command == "on-steam":
        return on_steam_report(project, args, post, say, os.environ if environ is None else environ)
    if command == "start-over":
        return start_over_report(project, args)
    if command == "change-notes":
        return worksheets_report(project, args)
    if command == "page":
        return page_report(project, args, stdin)
    if command == "show":
        return show_report(project, args)
    if command == "uploads":
        return uploads_report(project, args)
    if command == "welcome":
        return welcome_report(project, args)
    raise PublishError(f"Unknown command {command}")


MANIFEST = {"game": None, "parser": build_parser, "effect": READS, "reports": {
    "gallery": {"effect": OWNER_PRESS, "note": "local plans and prepared copies; refresh and send ask the owner's Steam client; never an agent"},
    "notes": {"effect": WRITES, "when": "--write"},
    "prepare": {"effect": RUNS, "when": "--build", "note": "stages a candidate in the kit's cache"},
    "upload": {"effect": OWNER_PRESS, "note": "only on the owner's press or in their own console; never an agent"},
    "send-page": {"effect": OWNER_PRESS, "note": "only on the owner's press or in their own console; never an agent"},
    "update": {"effect": OWNER_PRESS, "note": "only on the owner's press or in their own console; never an agent"},
    "batch-plan": {"effect": READS, "note": "reads git, the installed copies and the test list; never Steam"},
    "batch-run": {"effect": OWNER_PRESS, "note": "only on the owner's press or in their own console; never an agent"},
    "reconcile": {"effect": WRITES, "note": "settles an upload's receipt"},
    "pull": {"effect": WRITES, "when": "--write", "note": "reads Steam"},
    "on-steam": {"effect": OWNER_PRESS, "when": "--client", "note": "reads Steam's public pages; --client asks the running "
                 "Steam client as the owner, who shows as playing the game meanwhile: only on their press"},
    "start-over": {"effect": WRITES, "when": "--apply", "note": "forgets items the owner's own Steam client named gone, "
                   "keeping a copy"},
    "change-notes": {"effect": WRITES, "note": "--no-write only counts"},
    "page": {"effect": WRITES, "when": "--write", "note": "writes only the page file, only without problems"},
    "show": {"effect": READS},
    "uploads": {"effect": WRITES, "when": "--apply", "note": "writes only the catalogue's upload history"},
    "welcome": {"effect": WRITES, "when": "--out", "note": "writes the welcome files into the folder named, such as an installed copy"},
}}
