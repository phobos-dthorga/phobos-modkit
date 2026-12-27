"""rimworld-sources: where the public source of each mod a project ties into lives, checked, not guessed.

    rimworld-sources --root .                       every active mod the project's mods tie into
    rimworld-sources --root . --mod some.packageid  this mod too (or only it, with --only-named)
    rimworld-sources --root . --write               record the answers in config/source-repos.json
    rimworld-sources --root . --recheck             look again at mods the register already confirmed

Candidates come from the cheapest place first: the mod's About.xml, then its Workshop page's description (the Workshop
tool's cache, refreshed when an hour old), then, only when neither gives one, a GitHub search by the mod's name. A
candidate counts only when the repository holds an About.xml naming the mod's own package ID, so a link to another
mod (Harmony's, most often) is ruled out by the check, not by a list. A repository that exists but holds no such
About.xml is listed as unconfirmed: it may hold the source alone, or only documents, and the report says which.

Then, for a mod still without one, the other repositories of the authors already known from the tied mods, where a repository's
name is like the mod's (1.305.0): an author with one public repository often has more. Last, one wider search by the name's main
words alone (1.344.2), where again only a repository with a name like the mod's is checked.

With --installed, every tied mod is looked up, switched on or not, and one not installed here is recorded as that. Mods never
looked up go first. A row's "notes" (guide, licence, report, source, note) are written by hand, and --write keeps them; doc-tables'
third-party-sources table shows them beside what was found (1.305.0).

Where GitHub names no licence, the author's own words are read (1.308.0): a licence file, the README, the mod's own folder, then its
Workshop page. The row's "licence_read" keeps what was found, where, and the words. Nothing is guessed: "none" is said only when
every place was read. A licence found by hand goes in the row's notes, as "licence".

Keyless and slow on purpose: GitHub allows 60 API calls an hour and 10 searches a minute without logging in, so calls
are paced and cached for a week, and a run that meets the limit says so and keeps what it found. Writes nothing
unless --write is given, and then only the register in the project.
"""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import xml.etree.ElementTree as ET

from ... import cache as derived
from ...github import Client, GitHubError, RateLimited, http_get, links
from ...github import CACHE_FOLDER as GITHUB_CACHE
from ...manifest import ONLINE
from ...report import Bullets, Report, Table, envelope_text, home_redactor, keep, render_markdown
from ... import licence_words, source_clones
from ...steam import workshop
from . import loading, paths
from .archive_cli import tied_active, tied_mods
from .mods import ModIndex, _about_root, _text, default_roots

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
REGISTER = Path("config") / "source-repos.json"
REGISTER_FORMAT = 1
TREE_ABOUT_LIMIT = 6
WORKSHOP_PLACE = "Workshop page"
LICENCE_FILES_READ = 6   # licence files read in one repository or folder: the work's own first, then those lying deeper
OWNERS_PLACE = "the author's other repositories"
OWNER_TRIES, OWNER_MATCH = 3, 0.6   # how many of a known author's repositories to check, and how alike the names must be
SMALL_WORDS = {"the", "a", "an", "of", "and", "for", "continued", "mod", "rimworld", "chapter", "1"}
DOCUMENTS_NOTE = "documents only: no source code in it"
DOCUMENTS = (".md", ".txt", ".pdf", ".rst", ".html", ".docx")
# What an unlisted repository may hold beside its documents without being anyone's source.
BESIDE_DOCUMENTS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".gitignore", ".gitattributes")
BRACKETED = re.compile(r"\[[^\]]*\]|\([^)]*\)")
POSSESSIVE = re.compile(r"['\u2019]s\b", re.I)
WIDER_PLACE = "GitHub search by the name's main words"
WIDER_RESULTS = 10   # how many results of the wider search to compare by name; asking for more costs no more


def _parser():
    p = argparse.ArgumentParser(prog="rimworld-sources", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    p.add_argument("--root", default=".", help="the project whose mods' tie-ins decide what to look up (default: here)")
    p.add_argument("--mod", action="append", default=[], metavar="PACKAGE_ID", help="look up this installed mod too; may repeat")
    p.add_argument("--only-named", action="store_true", help="look up only the mods named with --mod")
    p.add_argument("--installed", action="store_true", help="look up every tied mod installed, switched on or not, and record those not "
                                                            "installed as that (1.305.0)")
    p.add_argument("--write", action="store_true", help="record the answers in config/source-repos.json under the root")
    p.add_argument("--recheck", action="store_true", help="look again at mods the register already confirmed")
    p.add_argument("--refresh", action="store_true", help="ignore cached GitHub answers")
    p.add_argument("--no-search", action="store_true", help="never search GitHub by name; links only")
    p.add_argument("--clone-into", metavar="DIR", help="keep a lean clone of each confirmed repository here (under the root), "
                                                    "as <Name>-src; says what they and the drive cost")
    p.add_argument("--update-clones", action="store_true", help="with --clone-into, also bring existing clones up to date")
    p.add_argument("--budget-gb", type=float, default=source_clones.BUDGET_BYTES / 1e9,
                   help="warn when the clones together pass this many GB (default %(default)s)")
    p.add_argument("--floor-gb", type=float, default=source_clones.FLOOR_BYTES / 1e9,
                   help="no new clone while the drive has less free than this many GB (default %(default)s)")
    p.add_argument("--floor-percent", type=float, default=source_clones.FLOOR_FRACTION * 100,
                   help="no new clone while the drive has less free than this share of its size (default %(default)s)")
    p.add_argument("--game", help="the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam's default)")
    p.add_argument("--workshop", help="the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game)")
    p.add_argument("--config", help="the folder holding ModsConfig.xml (else RIMWORLD_CONFIG_PATH, settings, default)")
    p.add_argument("--cache", help="the kit's cache folder (else PHOBOS_MODKIT_CACHE, settings, the system's temp folder)")
    p.add_argument("--settings", help="a JSON settings file with the paths above")
    p.add_argument("--top", type=int, default=80, help="rows per table (default %(default)s)")
    p.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    p.add_argument("--no-redact", action="store_true", help="show the home folder instead of ~")
    return p


# ---- One mod ----

def _package_of(about_text):
    try:
        root = ET.fromstring(about_text)
    except ET.ParseError:
        match = re.search(r"<packageId>\s*([^<]+?)\s*</packageId>", about_text or "", re.I)
        return loading.bare_id(match.group(1)) if match else ""
    return loading.bare_id(_text(root, "packageId"))


def documents_only(files):
    """Whether a repository's files are documents (and pictures) and nothing else. A LICENSE is neither way a sign."""
    named = [f.lower() for f in files if f.rsplit("/", 1)[-1].lower() not in ("license", "licence")]
    return any(f.endswith(DOCUMENTS) for f in named) and all(f.endswith(DOCUMENTS + BESIDE_DOCUMENTS) for f in named)


def shipped_source(folder):
    """How many C# source files the mod ships in its own folder: some authors publish their source only there."""
    return sum(1 for p in Path(folder).rglob("*.cs") if p.is_file() and "obj" not in p.parts)


def verify(client, name, package_id):
    """(confirmed path or None, repository facts or None, note). Confirmed when an About.xml in the repository names
    the package ID."""
    text = client.raw(name, "HEAD", "About/About.xml")
    if text is not None:
        named = _package_of(text)
        if named == package_id:
            return "About/About.xml", client.repository(name), ""
        # A repository whose own About.xml is another mod's is that mod (Harmony's, most often): no need to look further.
        return None, {"full_name": name}, f"it is {named or 'another mod'}'s repository"
    facts = client.repository(name)
    if facts is None:
        return None, None, "no such repository"
    full = facts.get("full_name") or name
    files = client.tree(full, facts.get("default_branch") or "HEAD")
    if documents_only(files):
        return None, facts, DOCUMENTS_NOTE
    abouts = [p for p in files if p.lower().endswith("about/about.xml")]
    for path in abouts[:TREE_ABOUT_LIMIT]:
        text = client.raw(full, facts.get("default_branch") or "HEAD", path)
        if text is not None and _package_of(text) == package_id:
            return path, facts, ""
    seen = ", ".join(sorted({_package_of(client.raw(full, facts.get("default_branch") or "HEAD", p) or "") or "?" for p in abouts[:2]}))
    return None, facts, (f"its About.xml names {seen}" if abouts else "no About.xml in it; it may hold the source alone")


def name_words(mod_name):
    """A mod's name as lower-case words, without bracketed tags, marks or a possessive's 's."""
    return re.findall(r"\w+", POSSESSIVE.sub("", BRACKETED.sub(" ", mod_name)).lower())


def main_words(mod_name):
    """The words a repository's name may hold: those in plain letters and digits, small words left out."""
    return [w for w in name_words(mod_name) if w.isascii() and w not in SMALL_WORDS]


def name_match(mod_name, repository):
    """How much of a mod's name a repository's name holds, 0 to 1, by whole words, small words and marks left out."""
    words = main_words(mod_name)
    squashed = re.sub(r"[^a-z0-9]", "", repository.rsplit("/", 1)[-1].lower())
    return sum(1 for w in words if w in squashed) / len(words) if words else 0.0


def known_owners(rows):
    """The GitHub owners whose repository was checked to be a mod's, by name."""
    return sorted({r["repository"].removeprefix("https://github.com/").split("/")[0] for r in rows
                   if r.get("confirmed") and r.get("repository", "").startswith("https://github.com/")}
                  | {c["repository"].split("/")[0] for r in rows for c in r.get("candidates") or []
                     if (c.get("note") or "").startswith("it is ") and c.get("found") != "GitHub search"}, key=str.lower)


def confirm(finding, where, confirmed, facts, label):
    """Fills a finding in with the repository an About.xml confirmed."""
    facts = facts or {}
    finding.update(repository=facts.get("html_url") or f"https://github.com/{label}", found=where, confirmed=confirmed,
                   pushed=(facts.get("pushed_at") or "")[:10], licence=((facts.get("license") or {}).get("spdx_id") or ""),
                   archived=bool(facts.get("archived")), issues=bool(facts.get("has_issues")))


def look_by_name(client, finding, repositories, where):
    """Checks the few repositories whose names are most like the mod's, in the order given where they are equally like it; fills the
    finding in when one is the mod's. Only the top About.xml is read, which GitHub's hourly count leaves out."""
    scored = sorted(((name_match(finding["name"], r), r) for r in repositories), key=lambda s: -s[0])
    for score, name in scored[:OWNER_TRIES]:
        if score < OWNER_MATCH:
            return
        if _package_of(client.raw(name, "HEAD", "About/About.xml") or "") == finding["package_id"]:
            confirm(finding, where, "About/About.xml", client.repository(name), name)
            finding["candidates"] = [c for c in finding["candidates"] if c["repository"].lower() != name.lower()]
            return


def look_among_owners(client, finding, repositories):
    """Checks the repositories of known authors by name, the shortest name first."""
    look_by_name(client, finding, sorted(repositories, key=lambda r: (len(r), r.lower())), OWNERS_PLACE)


def look_wider(client, finding):
    """One more search, by the name's main words alone, without "rimworld": GitHub wants every word of a search to match, and many
    a mod's repository never says RimWorld. GitHub's own order is kept, since copies of a mod's repository exist."""
    words = main_words(finding["name"])
    if words:
        look_by_name(client, finding, client.search(" ".join(words), WIDER_RESULTS), WIDER_PLACE)


def search_terms(mod):
    """A GitHub search for a mod: the words of its name, with RimWorld. Marks go, because one standing alone or ending a word
    (a colon, dash, ampersand, comma) empties the search (measured 27 Dec 2026), and a colon, AND, OR and NOT are search syntax."""
    return " ".join(name_words(mod.name) or [mod.package_id]) + " rimworld"


def look_up(client, mod, description, search=True):
    """A finding for one mod: its candidates in order, stopping at the first confirmed."""
    about = _about_root(mod.folder)
    about_text = ET.tostring(about, encoding="unicode") if about is not None else ""
    places = [("About.xml", links(about_text)), (WORKSHOP_PLACE, links(description))]
    finding = {"name": mod.name, "package_id": loading.bare_id(mod.package_id), "workshop_id": mod.workshop_id,
               "repository": "", "found": "", "confirmed": "", "pushed": "", "licence": "", "archived": False,
               "issues": False, "shipped": shipped_source(mod.folder), "updated": "", "candidates": []}
    tried = set()

    def attempt(where, candidates):
        for name in candidates:
            if name.lower() in tried:
                continue
            tried.add(name.lower())
            confirmed, facts, note = verify(client, name, finding["package_id"])
            label = (facts or {}).get("full_name") or name
            if confirmed:
                confirm(finding, where, confirmed, facts, label)
                return True
            finding["candidates"].append({"repository": label, "found": where, "note": note})
        return False

    for where, candidates in places:
        if attempt(where, candidates):
            return finding
    if search and attempt("GitHub search", client.search(search_terms(mod))):
        return finding
    return finding


# ---- Its licence, in the author's own words (licence_words) ----

def _depth_first(paths):
    return sorted(paths, key=lambda p: (p.count("/"), p.lower()))


def word_files(paths, homes):
    """(licence files, READMEs) among a tree's paths, each [(path, whether it speaks for the whole mod)]. A file speaks for the mod
    when it lies in one of `homes`, the folders the mod or its repository starts in ("" for the top); a licence file deeper down
    speaks for what is beside it, and a README deeper down is not read."""
    licences, readmes = [], []
    for path in _depth_first(paths):
        folder, _, name = path.rpartition("/")
        dot = name.rfind(".")
        if (name[dot:].lower() if dot > 0 else "") not in licence_words.TEXT_ENDINGS \
                and not licence_words.LICENCE_FILE.fullmatch(name.split(".")[0]):
            continue
        home = folder.lower() in homes
        if licence_words.LICENCE_FILE.match(name) and not name.lower().endswith((".cs", ".xml", ".dll", ".png", ".meta")):
            licences.append((path, home))
        elif home and licence_words.README_FILE.match(name):
            readmes.append((path, True))
    return sorted(licences, key=lambda f: not f[1])[:LICENCE_FILES_READ], readmes


def linked_repositories(row):
    """The repositories the author links that may be the mod's but were not confirmed: a guide's, or source with no About.xml."""
    return [] if row.get("confirmed") else [c["repository"] for c in row.get("candidates") or []
                                            if c.get("found") in ("About.xml", WORKSHOP_PLACE)
                                            and (c.get("note") or "").startswith((DOCUMENTS_NOTE, "no About.xml"))]


def repository_words(client, row):
    """(readings, places not read) of a confirmed repository's licence files and READMEs."""
    name = row["repository"].removeprefix("https://github.com/")
    paths_in, complete = client.listing(name, "HEAD")
    own = row["confirmed"].lower().removesuffix("about/about.xml").rstrip("/")
    licences, readmes = word_files(paths_in, {"", ".github", "docs", own})
    readings, unread = [], [] if complete else ["the repository's list of files"]
    for read, files in ((lambda t, p, w: licence_words.read_file(t, p, w), licences),
                        (lambda t, p, w: licence_words.read_prose(t, p), readmes)):
        for path, whole in files:
            text = client.raw(name, "HEAD", path)
            if text is None:
                unread.append(path)
            else:
                readings.append(read(text, path, whole))
    # GitHub knows a licence file here but not its text, so the text is not a known licence's unchanged.
    if row.get("licence") == "NOASSERTION":
        for reading in readings:
            if reading.state == licence_words.NAMED:
                reading.state = licence_words.TERMS
    return readings, unread


def folder_words(folder):
    """(readings, places not read) of the mod's own folder: its licence files, READMEs and About.xml's description."""
    folder = Path(folder)
    found = [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()]
    licences, readmes = word_files(found, {"", "about"})
    readings, unread = [], []
    for files, prose in ((licences, False), (readmes, True)):
        for path, whole in files:
            place = f"the mod's folder: {path}"
            try:
                text = (folder / path).read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                unread.append(place)
                continue
            readings.append(licence_words.read_prose(text, place) if prose else licence_words.read_file(text, place, whole))
    about = _about_root(folder)
    if about is None:
        unread.append("the mod's folder: About/About.xml")
    else:
        readings.append(licence_words.read_prose(_text(about, "description"), "the mod's folder: About/About.xml"))
    return readings, unread


def read_licence(client, row, folder, workshop_id, description):
    """The row's "licence_read": what the author's own words say, from every place there is. `description` is None when the
    Workshop page could not be read. Raises when GitHub refuses, so the row is left for the next run."""
    readings, unread = repository_words(client, row) if row.get("confirmed") else ([], [])
    for name in linked_repositories(row):
        said, missed = repository_words(client, {"repository": name, "confirmed": "", "licence": ""})
        for reading in said:       # not known to be the mod's own, so what it says may not cover the mod
            if reading.state in (licence_words.NAMED, licence_words.TERMS):
                reading.state = licence_words.PART
            reading.place = f"{name}: {reading.place}"
        readings, unread = readings + said, unread + missed
    here, missed = folder_words(folder)
    readings, unread = readings + here, unread + missed
    if workshop_id and description is None:
        unread.append(WORKSHOP_PLACE)
    elif workshop_id:
        readings.append(licence_words.read_prose(description, WORKSHOP_PLACE))
    answer = licence_words.settle(readings, unread)
    return {k: v for k, v in (("state", answer.state), ("licence", answer.licence), ("place", answer.place),
                              ("words", answer.words)) if v}


def wants_licence(row, again, updated=""):
    """Whether the author's words are to be read: GitHub names no licence, and they were not read, not all read, or the mod was
    updated since."""
    if (row.get("licence") or "") not in ("", "NOASSERTION"):
        return False
    read = row.get("licence_read") or {}
    return again or not read or read.get("state") == licence_words.UNREAD or (updated or "") >= (read.get("checked") or "")


# ---- The register ----

def not_looked_up(package_id, name="", workshop_id="", why="not looked up yet"):
    """A row for a mod with no answer yet, so the register names every tied mod: "missing" says why."""
    return {"name": name or package_id, "package_id": package_id, "workshop_id": workshop_id, "repository": "", "found": "",
            "confirmed": "", "pushed": "", "licence": "", "archived": False, "issues": False, "shipped": 0, "updated": "",
            "candidates": [], "missing": why, "checked": ""}


def merged_row(old, new):
    """The new row with the old one's hand-written notes, and its licence reading when this run could not make one."""
    kept = {key: old[key] for key in ("notes", "licence_read") if old and old.get(key) and not new.get(key)}
    return {**new, **kept}


def read_register(path):
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("mods", {})


def write_register(path, mods, now):
    data = {"format": REGISTER_FORMAT,
            "description": "Where the public source of each mod this project ties into lives, from phobos-modkit's "
                           "rimworld-sources. A repository counts as confirmed only when an About.xml in it names the mod's "
                           "package ID. Read a mod's source here before decompiling it (AGENTS.md). A row's \"notes\" (guide, licence, "
                           "report, source, note) are written by hand and kept; everything else is the tool's.",
            "updated": now, "mods": dict(sorted(mods.items()))}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ---- Report ----

def build_report(findings, kept, client, problems, top, written):
    blank = {"name": "?", "package_id": "", "repository": "", "found": "", "confirmed": "", "pushed": "", "licence": "",
             "archived": False, "candidates": []}
    every = sorted(({**blank, **f} for f in list(findings.values()) + list(kept.values())), key=lambda f: f["name"].lower())
    confirmed = [f for f in every if f["confirmed"]]
    unconfirmed = [f for f in every if not f["confirmed"] and f["candidates"]]
    none = [f for f in every if not f["confirmed"] and not f["candidates"]]
    report = Report("rimworld-sources")
    report.lines.append(f"{len(every)} mods: {len(confirmed)} with a confirmed public repository, {len(unconfirmed)} with only "
                        f"unconfirmed candidates, {len(none)} with none found. {len(kept)} taken from the register without "
                        f"looking again.")
    report.lines.append(f"GitHub: {client.fetched} fetched now, {client.reused} from the cache. Keyless; nothing logged in.")
    if written:
        report.lines.append(f"Recorded in {written}.")
    if problems:
        report.blocks.append(Bullets(problems))
    if confirmed:
        rows = [[f["name"], f["repository"], f["found"], f["pushed"] or "-", licence_words.shown(f),
                 "archived" if f["archived"] else ""] for f in confirmed]
        report.section("Confirmed: read these before decompiling",
                       Table(["Mod", "Repository", "Found in", "Last push", "Licence", ""], rows[:top], total=len(rows)))
    if unconfirmed:
        rows = [[f["name"], c["repository"], c["found"], c["note"]] for f in unconfirmed for c in f["candidates"]]
        report.section("Not confirmed: a repository exists, but no About.xml in it names the mod",
                       Table(["Mod", "Candidate", "Found in", "Why not"], rows[:top], total=len(rows)))
    if none:
        report.section("No public source found", Bullets([f"{f['name']} ({f['package_id']})" for f in none][:top]))
    return report


def _gb(n):
    return f"{n / 1e9:.2f} GB" if n >= 1e8 else f"{n / 1e6:.0f} MB"


def clones_section(report, outcomes, into, budget, floor, fraction, space, top):
    """What each clone did and costs, the total against the budget, the drive's free space, and the owner's choices
    when either runs short. Never deletes anything."""
    every = source_clones.existing(into)
    total = sum(size for _, size in every)
    free, size_of_drive = space(into)
    short = source_clones.short_of_space(free, size_of_drive, floor, fraction)
    over = total > budget
    rows = [[o.name, o.folder.name, o.action, _gb(o.size) if o.size else "-", o.sources if o.sources >= 0 else "-", o.detail]
            for o in outcomes]
    section = report.section("Source clones", Table(["Mod", "Folder", "Now", "Size", "C# files", "Note"], rows[:top], total=len(rows)))
    section.blocks.insert(0, Bullets([
        f"{len(every)} clones in {into}: {_gb(total)} together (budget {_gb(budget)}).",
        f"The drive has {_gb(free)} free of {_gb(size_of_drive)} ({free / size_of_drive:.0%})." if size_of_drive else "The drive's size is unknown."]))
    if short or over:
        largest = ", ".join(f"{name} ({_gb(size)})" for name, size in every[:5]) or "none yet"
        why = []
        if short:
            why.append(f"the drive is short of space (under {_gb(floor)} or {fraction:.0%} free), so no new clone was made")
        if over:
            why.append(f"the clones pass their budget of {_gb(budget)}")
        report.section("Storage needs a decision: nothing was deleted", Bullets([
            "Why: " + "; ".join(why) + ".",
            f"Largest clones: {largest}. Each can be cloned again at any time from its repository.",
            "Choices for the owner: free space elsewhere on the drive; remove some or all clones (they come back with "
            "--clone-into); keep clones on another drive (--clone-into elsewhere); raise --budget-gb, or lower --floor-gb or --floor-percent.",
        ]))
    return short or over


def main(argv=None, settings_file=None, environ=None, out=None, get=None, post=None, sleep=None, clock=None, run=None, disk=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    settings_file = args.settings or settings_file
    redact = keep if args.no_redact else home_redactor()
    code = EXIT_OK
    try:
        game = paths.game_path(args.game, environ, settings_file)
        workshop_folder = paths.workshop_path(game, args.workshop, environ, settings_file)
        mods_config = Path(paths.config_path(args.config, environ, settings_file)) / "ModsConfig.xml"
        if not mods_config.is_file():
            raise GitHubError(f"No ModsConfig.xml at {mods_config}. Name the folder with --config.")
        named, absent = {loading.bare_id(m) for m in args.mod}, []
        if args.only_named:
            installed = {loading.bare_id(m.package_id): m for m in ModIndex.scan(default_roots(game, workshop_folder)).mods}
            mods = [installed[m] for m in sorted(named) if m in installed]
        else:
            mods, watched, _, _ = tied_active(args.root, game, workshop_folder, mods_config, args.mod)
            if args.installed:
                every = {loading.bare_id(m.package_id): m for m in ModIndex.scan(default_roots(game, workshop_folder)).mods
                         if m.source != "Ludeon"}
                have = {loading.bare_id(m.package_id) for m in mods}
                mods = list(mods) + [every[i] for i in sorted(watched - have) if i in every]
                absent = [i for i in sorted(watched) if i not in every and not i.startswith("ludeon.")]
        register_path = Path(args.root) / REGISTER
        register = read_register(register_path)
        kept = {m.package_id: register[loading.bare_id(m.package_id)] for m in mods
                if not args.recheck and register.get(loading.bare_id(m.package_id), {}).get("confirmed")}
        # The never looked up first, then the longest ago: a run GitHub's hourly limit ends has done the most useful part.
        wanted = sorted((m for m in mods if m.package_id not in kept),
                        key=lambda m: register.get(loading.bare_id(m.package_id), {}).get("checked") or "")

        options = {k: v for k, v in (("sleep", sleep), ("clock", clock)) if v is not None}
        client = Client(derived.folder(GITHUB_CACHE, args.cache, environ, settings_file), get=get or http_get,
                        refresh=args.refresh, **options)
        # A register being written shows each mod's last Workshop update, the confirmed ones' too; Steam is asked, never GitHub.
        ids = [m.workshop_id for m in (mods if args.write else wanted) if m.workshop_id]
        descriptions, updated, problems = {}, {}, []
        if ids:
            wcache = derived.folder(workshop.CACHE_FOLDER, args.cache, environ, settings_file)
            done = workshop.refresh(ids, wcache, comments=False, **({"post": post} if post else {}))
            problems += done.problems
            with closing(sqlite3.connect(workshop.index_path(wcache))) as conn:
                # A page Steam no longer gives (result not 1) is kept as an empty row, which is not a page read.
                descriptions = {i: d or "" for i, d in conn.execute("SELECT id, description FROM item WHERE result = 1")}
                updated = {i: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")
                           for i, t in conn.execute("SELECT id, time_updated FROM item") if t}
        findings = {}
        for mod in wanted:
            try:
                findings[mod.package_id] = look_up(client, mod, descriptions.get(mod.workshop_id) or "", not args.no_search)
            except RateLimited as limited:
                problems.append(f"{limited} Not looked up yet: {len(wanted) - len(findings)} mods.")
                break
            except GitHubError as error:
                problems.append(f"{mod.name}: {error}")
        try:
            seekers = [f for f in findings.values() if not f["confirmed"]]
            if seekers and not args.no_search:
                everyone = {**register, **{f["package_id"]: f for f in findings.values()}}
                repositories = [r for owner in known_owners(everyone.values()) for r in client.repositories(owner)]
                for finding in seekers:
                    look_among_owners(client, finding, repositories)
                for finding in seekers:
                    if not finding["confirmed"]:
                        look_wider(client, finding)
            for key, row in kept.items():     # rows from before 1.305.0, which never asked whether issues are open
                if args.write and "issues" not in row:
                    facts = client.repository(row["repository"].removeprefix("https://github.com/")) or {}
                    kept[key] = register[loading.bare_id(key)] = dict(row, issues=bool(facts.get("has_issues")))
        except GitHubError as error:
            problems.append(f"The authors' other repositories and the wider search were not all checked: {error}")
        stamp = (clock() if clock else None)
        now = (datetime.fromtimestamp(stamp, timezone.utc) if stamp else datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        # The author's own words where GitHub names no licence. Rows already confirmed are read too when the register is written.
        folders, unfinished = {m.package_id: m for m in mods}, 0
        for key, row in list(findings.items()) + (list(kept.items()) if args.write else []):
            if not wants_licence(row, args.recheck or key in findings, updated.get(row.get("workshop_id"))):
                continue
            mod = folders[key]
            try:
                read = read_licence(client, row, mod.folder, mod.workshop_id, descriptions.get(mod.workshop_id))
            except GitHubError as error:
                if not unfinished:
                    problems.append(f"Not every licence was read: {error}")
                unfinished += 1
                continue
            row = dict(row, licence_read=dict(read, checked=now))
            if key in findings:
                findings[key] = row
            else:
                kept[key] = register[loading.bare_id(key)] = row
        if unfinished:
            problems.append(f"Licences still to read: {unfinished} mods. Run again later.")
        written = None
        if args.write:
            merged = dict(register)
            for finding in findings.values():
                key = finding["package_id"]
                merged[key] = merged_row(register.get(key), dict(finding, checked=now))
            for mod in mods:
                key = loading.bare_id(mod.package_id)
                if key not in merged or (merged[key].get("missing") and mod.package_id not in findings):
                    merged[key] = merged_row(register.get(key), not_looked_up(key, mod.name, mod.workshop_id))
                if updated.get(mod.workshop_id):
                    merged[key] = dict(merged[key], updated=updated[mod.workshop_id])
            for key in absent:
                if key not in merged:
                    merged[key] = not_looked_up(key, why="not installed when last looked")
            write_register(register_path, merged, now)
            written = str(REGISTER)
        report = build_report(findings, kept, client, problems, args.top, written)
        if args.clone_into:
            into = Path(args.root) / args.clone_into
            every = list(findings.values()) + list(kept.values())
            repos = sorted({(f["name"], f["repository"]) for f in every if f.get("confirmed") and f.get("repository")})
            space = disk or source_clones.drive
            outcomes = source_clones.ensure(repos, into, args.update_clones, run=run or subprocess.run,
                                            space=space, floor=args.floor_gb * 1e9, fraction=args.floor_percent / 100)
            clones_section(report, outcomes, into, args.budget_gb * 1e9, args.floor_gb * 1e9, args.floor_percent / 100,
                           space, args.top)
    except (GitHubError, OSError, ET.ParseError) as error:
        report, code = Report("rimworld-sources: error", [str(error)]), EXIT_FAILED
    print(envelope_text("rimworld-sources", report, redact) if args.json else render_markdown(report, redact), file=out)
    return code


MANIFEST = {"game": "rimworld", "parser": _parser, "effect": ONLINE,
            "note": "reads GitHub and Steam keyless, paced and cached; with --write, writes config/source-repos.json in the project"}
