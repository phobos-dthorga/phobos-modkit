"""plugins: make a plugin for D'thorga Companion, check and try it, pack and sign it, and read or keep the public list (1.167.0).

    plugins new FOLDER --id org.example.name --name TEXT --author TEXT [--page]   a small plugin that already works
    plugins check PLACE                                                           what is wrong with a folder or a packed file
    plugins chart FILE                                                            work out one chart of a plugin, from its file in charts/
    plugins try FOLDER COMMAND [REPORT]                                           run one report as the Companion would
    plugins try FOLDER COMMAND JOB [--do --into FOLDER]                           plan one job as it would, and do it only with --do
    plugins pack FOLDER [--sign KEYFILE] [--author-card FILE]                     one .dthorgaplugin file
    plugins authorise --name TEXT --ids org.example --key FILE.pub --sign KEYFILE a card that lets an author's own key count
    plugins publish FILE --into FOLDER                                            put a signed plugin on a public list's folder
    plugins withdraw --plugin ID | --key FILE.pub --why TEXT --into FOLDER        say it must no longer run
    plugins list --source OWNER/REPO                                              the public list, as it stands on GitHub
    plugins fetch ID VERSION --source OWNER/REPO                                  one plugin from it, into the kit's cache

How to make one is in phobos-companion's docs/plugin-authors.md. The Companion is the authority on what a plugin may hold; `check`
follows the same rules, and the same cases hold both to them. `try` runs the plugin's own program as you. Signing asks for the key's
password in Tauri's own signer; nothing here sees it. `publish` and `withdraw` write only the folder named, and send nothing.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile
import time

from .. import cache as derived
from .. import github
from ..manifest import ONLINE, OWNER_ONLY, READS, RUNS, WRITES, manifest as read_manifest
from ..report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown
from . import form, packing, parts, public_list, sums, trying
from .form import Refused

EXIT_OK, EXIT_USAGE, EXIT_REFUSED = 0, 2, 3
COMPANION = "0.136.0"       # the first Companion that installs what these make


def _parser():
    p = argparse.ArgumentParser(prog="plugins", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="report", required=True)
    n = sub.add_parser("new", help="writes a small plugin that already works, to change into your own")
    n.add_argument("folder", help="a new or empty folder")
    n.add_argument("--id", required=True, help="its id for good, such as org.example.name: a name of yours first, then the plugin's")
    n.add_argument("--name", required=True, help="what people see it called")
    n.add_argument("--author", required=True, help="who made it, as people see it")
    n.add_argument("--page", action="store_true", help="with a page of its own in the Companion")
    n.add_argument("--data-only", action="store_true", help="with no program: themes, Guide entries, charts, translations and games")
    c = sub.add_parser("check", help="what is wrong with a plugin, and what would not work")
    c.add_argument("place", help="the plugin's folder, or a packed file")
    c.add_argument("--english", metavar="FILE", help="the Companion's locales/en-AU.json, to say what its translations lack")
    h = sub.add_parser("chart", help="works out one chart a plugin holds, from the kit's report it names")
    h.add_argument("file", help="the chart's file, in the plugin's charts/")
    t = sub.add_parser("try", help="runs one of your plugin's reports, or plans one of its jobs, as the Companion would, and shows its answer")
    t.add_argument("folder", help="the plugin's folder")
    t.add_argument("command", help="the command, as plugin.json names it")
    t.add_argument("name", nargs="?", help="the report when it has a name, or the job")
    t.add_argument("--input", help="what its page would send, as JSON")
    t.add_argument("--repository", action="append", default=[], metavar="NAME=FOLDER",
                   help="a repository to tell it of, when it asks for them (repeatable)")
    t.add_argument("--keep-in", help="the folder of its own, when it asks for one")
    t.add_argument("--setting", action="append", default=[], metavar="NAME=VALUE",
                   help="one of its settings, in place of its default, as the person would choose it (repeatable)")
    t.add_argument("--top", type=int, help="how many rows to ask for, when the report takes it")
    t.add_argument("--do", action="store_true", help="do the job it planned: it really runs, and spends money if it says so")
    t.add_argument("--into", help="with --do, the folder what it makes is left in; nothing goes into a repository")
    t.add_argument("--answer", action="append", default=[], metavar="REQUEST=FILE",
                   help="with --do, a file to stand in for an AI service's answer to one of the plan's requests (repeatable; others get a "
                        "plain one)")
    k = sub.add_parser("pack", help="packs a plugin's folder into one .dthorgaplugin file, signed when a key is named")
    k.add_argument("folder", help="the plugin's folder")
    k.add_argument("--out", default=".", help="where the file goes (default: the folder you are in)")
    k.add_argument("--author-card", help="the .author card House D'thorga made for you, when your key is an authorised author's")
    a = sub.add_parser("authorise", help="signs a card that lets an author's own key count as authorised")
    a.add_argument("--name", required=True, help="the author, as people will see it")
    a.add_argument("--ids", required=True, help="what their plugins' ids must begin with, such as org.example")
    a.add_argument("--out", default=".", help="where the card goes (default: the folder you are in)")
    for parser in (k, a):
        parser.add_argument("--sign", metavar="KEYFILE", required=parser is a,
                            help="the private key file to sign with; the signer asks for its password")
        parser.add_argument("--signer", help="Tauri's tauri.js, or its program (default: tauri on the path)")
    u = sub.add_parser("publish", help="puts a signed plugin into a public list's folder, in place of its older version")
    u.add_argument("file", help="the signed .dthorgaplugin file")
    w = sub.add_parser("withdraw", help="says on a public list that a plugin or an author's key must no longer run")
    w.add_argument("--plugin", help="the plugin's id")
    w.add_argument("--version", action="append", default=[], help="only this version of it (repeatable; default: all)")
    w.add_argument("--why", required=True, help="why, in one plain line that people who use it are shown")
    for parser in (u, w):
        parser.add_argument("--into", required=True, help="the list's folder (the repository's plugins/)")
    for parser in (a, w):
        parser.add_argument("--key", required=parser is a, help="the author's public key file (.pub)")
    l = sub.add_parser("list", help="the public list as it stands on GitHub, with the last good copy kept")
    f = sub.add_parser("fetch", help="fetches one plugin the list names, checked against it, into the kit's cache")
    f.add_argument("id", help="the plugin's id")
    f.add_argument("version", help="its version, as the list says")
    for parser in (l, f):
        parser.add_argument("--source", required=True, help="OWNER/REPO, then :FOLDER when the list isn't in plugins/")
        parser.add_argument("--refresh", action="store_true", help="ask GitHub again even when the last answer is under a day old")
        parser.add_argument("--cache", help="the kit's cache folder (default: the setting, then the temporary folder)")
    for parser in sub.choices.values():
        parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
        parser.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


# ---- Each report: (report, data) ----

def _new(args):
    if args.page and args.data_only:
        raise Refused("a page needs a program to ask; leave out one of --page and --data-only")
    files = trying.begin(args.folder, args.id, args.name, args.author, COMPANION, tool=not args.data_only, page=args.page)
    report = Report(f"Started {args.name}", [f"In {Path(args.folder).resolve()}."])
    report.section("Files", Bullets(files))
    steps = ["plugins check FOLDER says what is wrong.", "plugins pack FOLDER makes the file the Companion reads."]
    if not args.data_only:
        steps.insert(0, "plugins try FOLDER hello runs its report.")
    report.section("Next", Bullets(steps))
    return report, {"files": files}


def _check(args):
    _, manifest, files, signed = trying.read(args.place)
    data = parts.check(files)
    advice = [*form.advice(manifest, files), *_chart_advice(data)]
    english = _english(args.english)
    named = {kind: [one for path, one in data.items() if parts.kind_of(path) == kind] for kind in parts.KINDS}
    report = Report(f"{manifest['name']} {manifest['version']}: nothing is wrong with its form",
                    ["Its themes' colours, and who signed it, are for the Companion to check: Look at a plugin file."])
    asks = manifest.get("asks", {})
    report.section("What it is", Table(["", ""], [
        ["Id", manifest["id"]], ["Files", str(len(files))], ["Signed", "yes" if signed else "no"],
        ["Commands", ", ".join(one["name"] for one in manifest.get("commands", [])) or "none"],
        ["Jobs", ", ".join(job["title"] for one in manifest.get("commands", []) for job in one.get("jobs", [])) or "none"],
        ["Pages", ", ".join(one["title"] for one in manifest.get("pages", [])) or "none"],
        ["Charts", "; ".join(one["question"] for one in named[parts.CHARTS]) or "none"],
        ["Translations", ", ".join(f"{one['name']} ({len(one['messages']):,} messages)" for one in named[parts.WORDS]) or "none"],
        ["Details of games", ", ".join(one["name"] for one in named[parts.GAMES]) or "none"],
        ["Asks for", ", ".join([key for key in ("games", "repositories", "folder", "changes", "money", "ai") if asks.get(key)]
                               + [one["name"] for key in ("online", "programs") for one in asks.get(key, [])]) or "nothing more"]]))
    lacks = {}
    for words in named[parts.WORDS] if english else []:
        lacks[words["locale"]] = found = parts.beside_english(words, english)
        report.section(f"{words['name']} beside English", Table(["", "Messages", "Such as"], [
            [what, len(found[key]), ", ".join(found[key][:5])] for what, key in (
                ("Not there, so shown in English", "missing"), ("Not in English, so never shown", "unknown"),
                ("With other blanks than English, so shown in English", "blanks"))]))
    if advice:
        report.section("Worth a look", Bullets(advice))
    return report, {"id": manifest["id"], "version": manifest["version"], "signed": signed, "advice": advice, "beside_english": lacks}


def _chart_advice(data):
    """Each chart whose report the kit hasn't, or may not read for it."""
    charts = [(path, one) for path, one in data.items() if parts.kind_of(path) == parts.CHARTS]
    held = read_manifest() if charts else None
    for path, one in charts:
        try:
            sums.source(one, held)
        except Refused as why:
            yield f"{path}: {why}."


def _english(file):
    if not file:
        return None
    try:
        return json.loads(Path(file).read_text(encoding="utf-8"))["messages"]
    except (ValueError, KeyError, TypeError) as problem:
        raise Refused(f"--english is the Companion's locales/en-AU.json, and {file} is not ({problem})") from None


def _chart(args):
    file = Path(args.file)
    if not file.is_file():
        raise Refused(f"there is no {file}")
    chart = parts.read(f"{parts.CHARTS}/{file.name}", file.read_bytes())
    declared = sums.source(chart)
    return sums.report(chart, sums.answered(chart, declared), declared)


def _repositories(named):
    for one in named:
        name, between, folder = one.partition("=")
        if not between or not Path(folder).is_dir():
            raise Refused(f"--repository is NAME=FOLDER, with a folder that is there: {one}")
        yield {"name": name, "path": str(Path(folder).resolve()), "game": "example"}


def _settings(manifest, named):
    kinds = {one["name"]: one["kind"] for one in manifest.get("settings", [])}
    chosen = {}
    for one in named:
        name, between, text = one.partition("=")
        if not between:
            raise Refused(f"--setting is NAME=VALUE: {one}")
        try:
            chosen[name] = json.loads(text) if kinds.get(name) in ("switch", "number") else text
        except ValueError:
            raise Refused(f"its setting {name} is true or false, or a whole number, not {text}") from None
    return chosen


def _answers(named):
    """{a request's id: the file to stand in for its answer}."""
    given = {}
    for one in named:
        name, between, file = one.partition("=")
        if not between or not Path(file).is_file():
            raise Refused(f"--answer is REQUEST=FILE, with a file that is there: {one}")
        given[name] = file
    return given


def _try(args):
    folder, manifest, _, _ = trying.read(args.folder)
    if not folder:
        raise Refused("name the plugin's folder, not a packed file")
    try:
        said = json.loads(args.input) if args.input else None
    except ValueError as problem:
        raise Refused(f"--input is not JSON: {problem}") from None
    told = trying.context(manifest, COMPANION, _repositories(args.repository), kept=args.keep_in, said=said,
                          chosen=_settings(manifest, args.setting))
    command = next((one for one in manifest.get("commands", []) if one["name"] == args.command), {})
    if any(job["name"] == args.name for job in command.get("jobs", [])):
        return _try_job(args, folder, manifest, told)
    if args.do or args.into or args.answer:
        raise Refused("--do, --into and --answer are for a job, and that is a report")
    began = time.monotonic()
    answer, heard = trying.run(folder, manifest, args.command, args.name, told, args.top)
    seconds = time.monotonic() - began
    report = Report(f"{args.command} {args.name or ''}".strip() + f" answered in {seconds:.1f} s",
                    [f"Its report's title: {answer['report'].get('title') or '(none)'}"])
    shown = sum(line.startswith("{") for line in heard.splitlines())
    if shown:
        report.lines.append(f"It said how far it was {shown} times.")
    joins = trying.joined(manifest, args.command, args.name, answer)
    if isinstance(joins, list):
        report.section("On Home", Bullets([f"{note['title']}: {note.get('text', '')}" for note in joins] or ["nothing"]))
    elif joins is not None:
        report.section("On the Atlas", Bullets([f"{len(joins.get('places', []))} places", f"{len(joins.get('lines', []))} lines"]))
    return report, {"answer": answer, "seconds": round(seconds, 1), "joins": joins}


def _try_job(args, folder, manifest, told):
    if args.do and not args.into:
        raise Refused("--do needs --into: the folder what it makes is left in")
    answer, _ = trying.run_job(folder, manifest, args.command, args.name, {**told, "job": {"name": args.name, "step": "plan"}})
    plan = trying.planned(answer, manifest)
    report = Report(f"{args.command} {args.name}: its plan", ["This is what the person would be asked to say yes to."])
    report.section("What it would do", Bullets(plan["does"]))
    cost = plan.get("cost")
    report.section("What it may use", Table(["", ""], [
        ["At most", f"{plan['minutes']} minutes"], ["Cost", f"{cost['most']} {cost['currency']} at most" if cost else "none"]]))
    for title, things, words in (("Files", plan.get("files") or [], "path"), ("Picks", plan.get("picks") or [], "title")):
        if things:
            report.section(title, Bullets([f"{one['repository']}: {one[words]}" for one in things]))
    if plan.get("requests"):
        report.section("What it would ask AI services for", Table(["Request", "Makes", "With", "Times", "Asks"], [
            [one["id"], one["makes"], one.get("with") or "the model the person chose", str(one.get("tries", 1)), one["prompt"]]
            for one in plan["requests"]]))
        report.lines.append("The Companion works out the price and asks; here nothing is asked, and answers are stood in for.")
    if not args.do:
        if args.answer:
            raise Refused("--answer goes with --do")
        return report, {"plan": plan}
    out = Path(args.into).resolve()
    if out.exists() and any(out.iterdir()):
        raise Refused(f"{out} has something in it already; name a new folder")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="plugin-answers-") as answers:
        job = {"name": args.name, "step": "do", "plan": plan, "out": str(out),
               "answers": trying.stand_ins(plan, answers, _answers(args.answer))}
        answer, _ = trying.run_job(folder, manifest, args.command, args.name, {**told, "input": None, "job": job}, plan["minutes"] * 60)
    files, missing, extra = trying.made(out, plan)
    said = (answer.get("data") or {}).get("said")
    if isinstance(said, list) and said:
        report.section("What it said", Bullets([str(one) for one in said]))
    report.section("What it made", Bullets(files or ["nothing"]))
    for title, things in (("Planned, and not made", missing), ("Made, and not planned: the Companion would leave these out", extra)):
        if things:
            report.section(title, Bullets(things))
    return report, {"plan": plan, "answer": answer, "made": files, "missing": missing, "extra": extra}


def _pack(args):
    manifest, files, target = packing.pack(args.folder, args.out, args.sign, args.author_card, args.signer)
    state = "Signed." if args.sign else "Not signed: the Companion installs it after a warning when it has a program or a page of its own."
    report = Report(f"Packed {manifest['name']} {manifest['version']}", [f"{target.resolve()}", state])
    advice = form.advice(manifest, files)
    if advice:
        report.section("Worth a look", Bullets(advice))
    return report, {"file": str(target.resolve()), "id": manifest["id"], "version": manifest["version"], "signed": bool(args.sign)}


def _authorise(args):
    target = packing.authorise(args.name, args.ids, args.key, args.sign, args.out, args.signer)
    return Report(f"{args.name} may sign plugins whose ids begin with {args.ids}.", [
        f"Give them {target.resolve()}. It isn't secret. They pack with --sign and --author-card."]), {"file": str(target.resolve())}


def _publish(args):
    entry, place = public_list.publish(args.file, args.into)
    return Report(f"On the list: {entry['name']} {entry['version']}", [
        f"{place.resolve()} and {entry['file']} are written. Commit and push them, and it is public."]), {"entry": entry}


def _withdraw(args):
    entry, place = public_list.withdraw(args.into, args.why, args.plugin, args.version, args.key)
    what = entry.get("plugin") or "everything that key signed"
    return Report(f"Withdrawn: {what}", [
        f"{place.resolve()} is written. Commit and push it; each Companion that uses it reads the list about once a day."]), {"entry": entry}


def _list(args, reader, _cache):
    held, since = public_list.read(reader, args.source)
    report = Report(f"The public list: {len(held['plugins'])} plugins")
    if since:
        report.lines.append("GitHub could not be reached; this is the last good copy.")
    if held["plugins"]:
        report.section("Plugins", Table(["Plugin", "Version", "By", "What it is for"], [
            [str(one.get(key, "")) for key in ("name", "version", "author", "summary")] for one in held["plugins"]]))
    if held.get("withdrawn"):
        report.section("Withdrawn", Table(["What", "Why"], [
            [" ".join([str(one.get("plugin") or "an author's key"), *map(str, one.get("versions") or [])]), str(one.get("why", ""))]
            for one in held["withdrawn"]]))
    return report, {"list": held, "stale": since}


def _fetch(args, reader, cache):
    target = public_list.fetch(reader, args.source, args.id, args.version, cache)
    return Report(f"Fetched {args.id} {args.version}", [str(target)]), {"file": str(target)}


REPORTS = {"new": _new, "check": _check, "chart": _chart, "try": _try, "pack": _pack, "authorise": _authorise, "publish": _publish,
           "withdraw": _withdraw}
FROM_GITHUB = {"list": _list, "fetch": _fetch}


def main(argv=None, out=None, environ=None, get=None, clock=time.time, settings_file=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    redact = keep if args.no_redact else home_redactor()
    try:
        if args.report in FROM_GITHUB:
            reader = public_list.client(derived.folder(github.CACHE_FOLDER, args.cache, environ, settings_file), get, clock, args.refresh)
            report, data = FROM_GITHUB[args.report](args, reader,
                                                    derived.folder(public_list.KEPT, args.cache, environ, settings_file))
        else:
            report, data = REPORTS[args.report](args)
    except (Refused, OSError) as problem:
        report, data = Report("Refused", [str(problem)]), {"ok": False, "refusal": str(problem)}
        out.write((envelope_text("plugins", report, redact, data) if args.json else render_markdown(report, redact)) + "\n")
        return EXIT_REFUSED
    out.write((envelope_text("plugins", report, redact, {"ok": True, **data}) if args.json else render_markdown(report, redact)) + "\n")
    return EXIT_OK


MANIFEST = {"game": None, "parser": _parser, "effect": READS,
            "reports": {"new": {"effect": WRITES, "note": "writes the new folder named"},
                        "chart": {"effect": READS, "note": "runs the one report of the kit's that the chart names, which must only read"},
                        "try": {"effect": RUNS, "note": "runs the plugin's own program as you, as the Companion would"},
                        "pack": {"effect": WRITES, "note": "writes one file; with --sign, Tauri's signer asks for the key's password"},
                        "authorise": {"effect": OWNER_ONLY, "note": "signs with House D'thorga's key, which is the owner's alone"},
                        "publish": {"effect": WRITES, "note": "writes the list and its copy of the plugin in the folder named; sends nothing"},
                        "withdraw": {"effect": WRITES, "note": "writes the list in the folder named; sends nothing"},
                        "list": {"effect": ONLINE, "note": "GitHub's raw files, keyless; asked at most about once a day"},
                        "fetch": {"effect": ONLINE, "note": "GitHub's raw files, keyless; keeps the plugin in the kit's cache"}}}
