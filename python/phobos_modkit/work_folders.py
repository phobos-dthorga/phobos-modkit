"""Which repositories to look in when nobody names one: those on the games list, those the agent sessions at work stand in, and those where a
question was turned back in the last week (1.376.0). One choice for `clashes`, `sessions checkouts` and `decisions list --at-work`, so a person
with an agent program and git, and no list, is answered by all of them alike.
"""
from __future__ import annotations

from pathlib import Path

from . import checkout_state, file_lock, games_list


def listed(environ=None):
    """The repositories on the games list; none where there is no list yet. A list that is there and cannot be read is refused, in words."""
    file = Path(games_list.games_file(environ=environ))
    return games_list.repositories(file) if file.exists() else []


def standing(environ=None, running=file_lock.running):
    """Every folder a session at work stands in, or a question was turned back in, that is still there. For one in a submodule, the checkout
    that holds it comes too: its questions and its pin are part of the same work."""
    from . import away, sessions_report
    found = [s["cwd"] for s in sessions_report.own_files(sessions_report.own_folder(environ), running)[0] if s["cwd"]]
    found += [t["folder"] for t in away.turned(environ) if t.get("folder")]
    found = [f for f in dict.fromkeys(found) if Path(f).is_dir()]
    outer = [(checkout_state._git(f, "rev-parse", "--show-superproject-working-tree") or "").strip() for f in found]
    return [Path(f) for f in dict.fromkeys([*found, *filter(None, outer)])]


def first_checkout(folder):
    """(the checkout a folder lies in, the first one of its repository), or None outside any. A bare repository's first worktree is its first,
    from the folder that holds its worktrees too."""
    top = (checkout_state._git(folder, "rev-parse", "--show-toplevel") or "").strip()
    trees = checkout_state.trees(top or folder)
    if not top and not trees:
        return None
    return Path(top) if top else trees[0], trees[0] if trees else Path(top)


def everywhere(environ=None, running=file_lock.running):
    """The first checkout of every such repository, each once, the listed ones first."""
    found = {checkout_state._key(f): Path(f) for f in listed(environ)}
    for folder in standing(environ, running):
        known = first_checkout(folder)
        if known:
            found.setdefault(checkout_state._key(known[1]), known[1])
    return list(found.values())


def worktrees(environ=None, running=file_lock.running):
    """[(a worktree a session stands in, or was turned back in, the first checkout of its repository)]."""
    found = {}
    for folder in standing(environ, running):
        known = first_checkout(folder)
        if known and checkout_state._key(known[0]) != checkout_state._key(known[1]):
            found[checkout_state._key(known[0])] = known
    return list(found.values())
