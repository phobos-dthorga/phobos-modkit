"""Installing only what is committed, on GitHub and safe, from a clean copy of the repository (1.278.0).

The owner, 17 Dec 2026, for D'thorga Companion's Mods page: a button that "will only install/compile new updates ... that are both
safe and are fully committed", because agent sessions keep working in the repository while the owner waits to play. Their choices,
by card the same day: **build from a clean copy of the last commit**, kept in the kit's cache, so nothing a session is typing reaches
the game; **leave a mod out** when a session holds a claim on its next version, when its commits are not on GitHub yet, or when its
update speaks of saves; and **one yes** before it runs.

    plan(where)                  what would go in and what waits, with each reason, and the plan's fingerprint (only reads)
    install(where, fingerprint)  the plan again, refused if it changed; then the clean copy, and the repository's own install
                                 command run inside it for the mods that go

Which commit: the newest one both on the checked-out branch and on its upstream (`git merge-base HEAD @{upstream}`), so a commit
not pushed yet waits, as do any after it. Nothing is fetched: the upstream is as this checkout last saw it, which a push from here
keeps current.

The clean copy is a `git clone --shared` of the repository (it borrows the repository's stored history, never copying it), in
`cleanCopiesPath`, by default the kit's cache. It is checked out at the chosen commit with its submodules at their pinned commits,
cloned from the repository's own submodules. Two of the repository's ignored files are lent to it, from the paths installs.json
names: its local settings are copied in, and its backups folder is a link to the repository's own, so every backup an install makes
lands where the Mods page reads backups. The repository's working tree, index and branches are never touched: only read.

What counts as an update: an installed mod whose install record names another commit, where a file the mod is built from changed
between that commit and the chosen one: its mod folder, its product's paths (config/products.json) and its projects' inputs. An
install with no commit recorded is compared by its changelog. A mod never installed is not an update: the button never installs one
for the first time. Which files a mod is built from is read from the working tree's projects, not the chosen commit's: a project
added or moved since is missed (agent's simplification).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import claims, install_checks as checks, installs, products
from .paths import main_checkout, resolve

CLEAN = ("cleanCopiesPath", "PHOBOS_CLEAN_COPIES")
CLEAN_FOLDER = "clean-copies"

GOES, WAITS, SAME = "goes", "waits", "same"
# Why a mod waits: each is one of the owner's three choices, or a move this button never makes.
CLAIMED = "claimed"          # a session holds a claim on its next version
SAVES = "saves"              # its update has a Save compatibility entry
GOES_BACK = "goes-back"      # installing the chosen commit would take away entries the installed copy has
UNKNOWN = "unknown"          # git cannot say what changed since its install, and its changelog shows nothing new

# A Save compatibility sentence that warns (agent's reading of phobos-rimworld's 700-odd such entries, 17 Dec 2026: nearly all say
# "Safe ..." or "Nothing new is saved"; the warnings say something is not safe, needs a new save, is lost or fails to load). A
# sentence about removing a mod is advice for removing it, which an update never does, so it never holds one back.
_WARNS = re.compile(r"\bnot safe\b|\bunsafe\b|\bnew (?:game|save|colony)\b|\bstart (?:a )?new\b|\bbreaks?\b.*\bsaves?\b"
                    r"|\b(?:is|are|be|gets?|get) lost\b|\bfails? to load\b|\bcannot load\b|\bwon'?t load\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.;!?])\s+")


def warns(text):
    """Whether a Save compatibility entry warns about updating: one of its sentences does, and is not about removing the mod."""
    for sentence in _SENTENCE.split(" ".join(str(text).replace("**", "").split())):
        lowered = sentence.casefold()
        if "remov" in lowered or re.search(r"\bnothing\b[^.]*\blost\b", lowered):
            continue
        if _WARNS.search(sentence):
            return True
    return False


@dataclass
class Choice:
    """One installed mod's part in a plan."""
    mod: str
    name: str
    installed: str                  # the installed version
    version: str                    # the version at the chosen commit, by its changelog's newest numbered heading
    state: str                      # GOES, WAITS or SAME
    reasons: list = field(default_factory=list)      # [{"kind", "words", ...}] for one that waits
    gain: list = field(default_factory=list)         # the leads of the entries it would gain
    left_out: int = 0               # files with changes not committed, which the clean copy leaves out
    not_pushed: bool = False        # whether commits not on the upstream yet touched it: they wait

    def data(self):
        return {"mod": self.mod, "name": self.name, "installed": self.installed, "version": self.version, "state": self.state,
                "reasons": self.reasons, "gain": self.gain, "leftOut": self.left_out, "notPushed": self.not_pushed}


@dataclass
class Plan:
    commit: str
    upstream: str
    behind: int                     # commits on the branch not on its upstream yet
    choices: list
    guarded: bool                   # whether the repository's commit guard is on (core.hooksPath set)
    claims_read: bool

    @property
    def goes(self):
        return [c for c in self.choices if c.state == GOES]

    @property
    def fingerprint(self):
        """What a yes was given to: the commit, and each mod that goes with the copy it replaces."""
        wanted = [self.commit, *[(c.mod, c.installed, c.version) for c in self.goes]]
        return hashlib.sha256(json.dumps(wanted).encode("utf-8")).hexdigest()[:16]

    def data(self):
        return {"commit": self.commit, "upstream": self.upstream, "notPushed": self.behind, "guarded": self.guarded,
                "claimsRead": self.claims_read, "fingerprint": self.fingerprint, "mods": [c.data() for c in self.choices],
                "goes": [c.mod for c in self.goes]}


# ---------------------------------------------------------------- git

def _git(root, *arguments):
    """git's answer as text, read as UTF-8 (a changelog may hold any character); None when it fails."""
    command = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(root), *arguments]
    try:
        result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=120,
                                stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def _must(root, what, *arguments):
    out = _git(root, *arguments)
    if out is None:
        raise installs.InstallsError(f"git could not {what} in {root}. Nothing was changed.")
    return out


def pushed_commit(root):
    """(commit, upstream, commits not pushed): the newest commit both on the branch and on its upstream."""
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if not upstream or not upstream.strip():
        raise installs.InstallsError(f"{Path(root).name}'s branch has no upstream, so which commits are on GitHub cannot be told. "
                                     "Nothing was changed.")
    commit = _must(root, "find the newest pushed commit", "merge-base", "HEAD", "@{upstream}").strip()
    behind = _git(root, "rev-list", "--count", f"{commit}..HEAD")
    return commit, upstream.strip(), int(behind.strip()) if behind and behind.strip().isdigit() else 0


def _show(root, commit, path):
    return _git(root, "show", f"{commit}:{path}")


def _changed_between(root, older, newer):
    """Every path changed between two commits; None when git cannot say (a commit it does not have)."""
    out = _git(root, "-c", "core.quotepath=false", "diff", "--name-only", "--no-renames", older, newer)
    return None if out is None else [line.strip() for line in out.splitlines() if line.strip()]


def _touches(paths, inputs):
    """Whether any path is one of the inputs or inside one (inputs are repository paths or globs)."""
    from fnmatch import fnmatch
    for path in paths:
        for wanted in inputs:
            if path == wanted or path.startswith(wanted.rstrip("/") + "/") or fnmatch(path, wanted):
                return True
    return False


# ---------------------------------------------------------------- the plan

def _inputs(where, mod, builds, product):
    found = [f"{where.config['mods']}/{mod}"]
    found += list(getattr(product, "paths", ()) or ())
    for project in builds.get(mod, []):
        found += project.get("inputs") or []
    return sorted(set(found))


def _newest(log):
    numbered = [v for v in (log.headings if log else {}) if installs.version_tuple(v)]
    return max(numbered, key=installs.version_tuple) if numbered else ""


def _claims_on(mod_product, mod_name, newest, board):
    """Claims naming this mod's product at its newest version at the commit or later: a session partway through that version."""
    found = []
    floor = installs.version_tuple(newest) if newest else None
    for claim in board:
        version = installs.version_tuple(claim.get("version") or "")
        named = mod_product and mod_product in claim.get("products", [])
        if not named and not mod_product:
            named = claims._inside(claims._plain(mod_name), claims._plain(claim.get("what", "")))
        if named and version and (floor is None or version >= floor):
            found.append(claim)
    return found


def _board(environ):
    """The claims board, with what each claim names; (claims, read) where read says whether the board could be read."""
    path = claims.board_file(environ)
    try:
        return claims.meanings(path, claims.known_names(environ)), True
    except (OSError, ValueError):
        return [], False


def plan(where, board=None):
    """What installing only what is committed, pushed and safe would do now. Only reads. board is the claims board with meanings
    (claims.meanings), read from the machine's board when not given."""
    commit, upstream, behind = pushed_commit(where.root)
    claims_read = True
    if board is None:
        board, claims_read = _board(where.environ)
    builds = checks.build_states(where.root, where.config)
    by_folder = {p.folder: p for p in (products.load_or_none(where.root) or []) if getattr(p, "folder", "")}
    changed_by = {}
    head = installs.head(where.root)
    unpushed = (_changed_between(where.root, commit, head) or []) if head and head != commit else []
    status = _git(where.root, "status", "--porcelain", "--untracked-files=all") or ""
    dirty = [line[3:].strip().strip('"') for line in status.splitlines() if len(line) > 3]
    at_commit = set((_git(where.root, "ls-tree", "--name-only", f"{commit}:{where.config['mods']}") or "").split())
    choices = []
    for mod in installs.mods_of(where.root, where.config):
        folder = where.installed(mod)
        if not folder.is_dir() or mod not in at_commit:
            continue
        installed = installs.read_copy("installed", folder, where.game)
        text = _show(where.root, commit, f"{where.config['mods']}/{mod}/{installs.CHANGELOG}")
        log = installs.parse_changelog(text) if text is not None else None
        product = by_folder.get(mod)
        name = installed.name or (product.name if product else "") or mod
        inputs = _inputs(where, mod, builds, product)
        choice = Choice(mod, name, installed.version, _newest(log) or "", SAME,
                        left_out=sum(1 for p in dirty if _touches([p], inputs)),
                        not_pushed=bool(unpushed) and _touches(unpushed, inputs))
        record = installed.record or {}
        recorded = record.get("commit")
        delta = installs.compare(installed.changelog, log) if installed.changelog is not None and log is not None else installs.Delta()
        if installed.changelog is not None and log is not None:
            installs.set_aside(delta, installed.changelog, log, record)
            installs.trim(delta, installed.changelog, log)
        if recorded:
            if recorded not in changed_by:
                changed_by[recorded] = _changed_between(where.root, recorded, commit)
            paths = changed_by[recorded]
            update = (paths is None and bool(delta.gain)) or (paths is not None and recorded != commit and _touches(paths, inputs))
            if paths is None and not delta.gain:
                choice.reasons.append({"kind": UNKNOWN, "words": f"git does not have the commit it was installed from ({recorded[:12]}), "
                                                                  "so what changed since cannot be told"})
        else:
            update = bool(delta.gain) or (installed.version != choice.version and bool(choice.version))
        if not update and not choice.reasons:
            choices.append(choice)
            continue
        choice.gain = [e.lead for e in delta.gain]
        if delta.lose or delta.unlisted:
            choice.reasons.append({"kind": GOES_BACK, "words": f"the installed copy has {len(delta.lose) + len(delta.unlisted)} "
                                   "changelog entries the last pushed commit does not, so installing it would take them away"})
        warnings = [e for e in delta.save_notes if warns(e.text)]
        if warnings:
            choice.reasons.append({"kind": SAVES, "words": "its changelog warns about saves: "
                                   + "; ".join(f"{e.lead} ({e.version})" for e in warnings[:3])})
        for claim in _claims_on(product.id if product else None, name, choice.version, board):
            choice.reasons.append({"kind": CLAIMED, "words": f"{claim['by']} holds a claim on {claim['what']}",
                                   "claim": claim["what"], "by": claim["by"]})
        choice.state = WAITS if choice.reasons else GOES
        choices.append(choice)
    guarded = bool((_git(where.root, "config", "--get", "core.hooksPath") or "").strip())
    return Plan(commit, upstream, behind, choices, guarded, claims_read)


# ---------------------------------------------------------------- the clean copy

def clean_copy_path(where):
    """Where this repository's clean copy lives: a folder named for the repository, so its install records name it rightly."""
    base = resolve(*CLEAN, None, None, where.environ)
    if base is None:
        from . import cache
        base = cache.folder(CLEAN_FOLDER, environ=where.environ)
    own = main_checkout(where.root)
    return Path(base) / hashlib.sha256(str(own).casefold().encode("utf-8")).hexdigest()[:12] / own.name


def _same_folder(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


def _link_backups(where, copy):
    """Makes the clean copy's backups folder a link to the repository's own (a junction on Windows), so backups land there."""
    relative = where.config["backups"]
    if _git(copy, "check-ignore", "-q", relative) is None:
        raise installs.InstallsError(f"{relative} is not ignored by git, so the clean copy cannot lend it the repository's backups "
                                     "safely. Nothing was installed.")
    real, link = where.backups, copy / relative
    real.mkdir(parents=True, exist_ok=True)
    if link.is_symlink() or (hasattr(link, "is_junction") and link.is_junction()):
        if _same_folder(link, real):
            return
        os.unlink(link) if link.is_symlink() else os.rmdir(link)
    elif link.exists():
        if link.is_dir() and not any(link.iterdir()):
            link.rmdir()
        else:
            raise installs.InstallsError(f"The clean copy holds a backups folder of its own ({link}); move what it holds into {real}, "
                                         "then try again. Nothing was installed.")
    link.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        import _winapi
        _winapi.CreateJunction(str(real), str(link))
    else:
        link.symlink_to(real, target_is_directory=True)


def _lend_settings(where, copy):
    if where.settings and Path(where.settings).is_file():
        own = Path(where.settings)
        try:
            relative = own.resolve().relative_to(where.root)
        except ValueError:
            return       # a settings file outside the repository is read where it is
        (copy / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(own, copy / relative)


def _submodules(where, copy, progress):
    listing = _git(copy, "config", "--file", ".gitmodules", "--get-regexp", r"^submodule\..*\.path$") or ""
    for line in listing.splitlines():
        key, _, path = line.partition(" ")
        name = key[len("submodule."):-len(".path")]
        own = where.root / path
        if not (own / ".git").exists():
            raise installs.InstallsError(f"The repository's submodule {path} is not checked out, so the clean copy cannot take it from "
                                         "there. Run git submodule update --init in the repository, then try again. Nothing was "
                                         "installed.")
        progress(f"Checking out {path} in the clean copy")
        _must(copy, f"point {path} at the repository's copy", "config", f"submodule.{name}.url", str(own))
        _must(copy, f"check out {path}", "-c", "protocol.file.allow=always", "submodule", "update", "--init", "--force",
              "--checkout", "--", path)


def prepare(where, commit, progress=None):
    """The clean copy, checked out at commit with its submodules, the settings lent and the backups linked. Returns its folder."""
    progress = progress or (lambda *a, **k: None)
    copy = clean_copy_path(where)
    if not (copy / ".git").exists():
        progress("Making the clean copy (once): it borrows the repository's history, so it copies only the files")
        copy.parent.mkdir(parents=True, exist_ok=True)
        _must(copy.parent, "make the clean copy", "clone", "--shared", "--no-checkout", "--quiet", str(where.root), str(copy))
    progress(f"Checking out commit {commit[:12]} in the clean copy")
    # The copy borrows the repository's stored history, so every commit the repository has is already there: nothing is fetched.
    _must(copy, "find the commit", "cat-file", "-e", f"{commit}^{{commit}}")
    _must(copy, "check out the commit", "checkout", "--quiet", "--detach", "--force", commit)
    _must(copy, "clear files left from before", "clean", "-ffdq")
    _submodules(where, copy, progress)
    _lend_settings(where, copy)
    _link_backups(where, copy)
    return copy


# ---------------------------------------------------------------- the install

def install(where, fingerprint, run=None, running=installs.game_running, progress=None, board=None):
    """Installs the plan a yes was given to, from the clean copy. Returns (plan, exit code, last lines of output, copy's folder)."""
    progress = progress or (lambda *a, **k: None)
    installs._refuse_while_running(where, running)
    progress("Reading the plan again")
    now = plan(where, board)
    if now.fingerprint != fingerprint:
        raise installs.InstallsError("What would be installed changed since you said yes (a new commit, a push, a claim or an "
                                     "install). Read the plan again. Nothing was installed.")
    if not now.goes:
        raise installs.InstallsError("Nothing waits to be installed that is committed, on GitHub and safe. Nothing was changed.")
    copy = prepare(where, now.commit, progress)
    copied = installs.place(copy, None, where.environ)
    if not _same_folder(copied.target, where.target):
        raise installs.InstallsError(f"The clean copy would install into {copied.target}, not {where.target}. Nothing was installed.")
    mods = [c.mod for c in now.goes]
    progress(f"Building and installing {len(mods)} mod{'' if len(mods) == 1 else 's'} from the clean copy")
    code, lines = installs._run_command(copied, installs.install_command(copied, mods), "install", run, progress)
    installs.note(where, "installed-committed", commit=now.commit, mods=mods, ok=code == 0, exitCode=code)
    return now, code, lines, copy
