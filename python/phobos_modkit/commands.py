"""Every command the kit has: the module that runs it and one line on what it does.

A module is imported only when its command runs, or when the manifest describes it. A game's own commands are listed beside its code,
in `games/<game>/commands.py` (1.169.0), so a kit without that game's tools has none of them.
"""
from __future__ import annotations

from importlib import import_module
import pkgutil

from . import games

# Listed before the games' own, as they always were.
_FIRST = {
    "crash-dump": (".crashdump_cli", "what a Windows crash dump says failed, whether a call loop ran away, and its methods from a full dump"),
    "windows-dumps": (".windows_dumps", "whether Windows keeps full crash dumps of a program, and asking it to"),
}

# Every other command no game owns.
_REST = {
    "steam-workshop": (".steam.workshop_cli", "what players report about Workshop items lately, by ID or URL"),
    "steam-reviews": (".steam.reviews", "what players say about a game or one of its DLCs on Steam: how many recommend it, and the newest reviews"),
    "steam-publish": (".steam.publish.cli", "release notes, staging and the owner-run Workshop uploader"),
    "release": (".release.cli", "changelog checks, version constants kept in step, history screen"),
    "code": (".code.cli", "find, outline and show C# declarations, every line using a name, new copies of what a repository keeps "
                          "in one place, and repeated or drifted blocks"),
    "bills": (".bill_tree", "what a work built in stages really costs: its goods opened down to raw goods and days at each bench"),
    "cleanup": (".cleanup_cli", "what the tools, builds and tests left behind; deletes only with --apply"),
    "drive-space": (".drive_space", "what fills a drive, opened level by level, what changed since the last look, and how full each drive is; never deletes"),
    "known": (".known_cli", "what is known about a test row, a version, an error or a mod, joined from the tools that hold each part, and how sure"),
    "changes": (".changes_cli", "what the changelogs say changed lately, and the code behind any one entry"),
    "connections": (".connections_cli", "how a repository's code fits together: calls, holds, builds on, overrides, patches, uses"),
    "history": (".history_cli", "what happened to a game's products over time, and any changelog as it stood at any moment"),
    "installs": (".installs_cli", "what each installed mod would gain or lose by updating or going back to a backup; backs up, goes back, installs"),
    "makeup": (".makeup_cli", "what a repository is made of, how it grew, where the work goes, and what each product holds"),
    "repos": (".repos", "each repository's commits not pushed, files changed, and whether GitHub's checks passed for its last push"),
    "issue-links": (".issue_links", "where a fault in a mod is reported, and GitHub's new-issue form filled in for a person to send"),
    "guide": (".guide_cli", "a repository's player guide as its in-game guide reads it: the pages each mod ships, what opens them, checks"),
    "feeds": (".feeds","a feed folder's index and checks, and reading feeds from GitHub with the last good copy kept"),
    "pins": (".pins", "which version of this tool kit each repository pins, and what moving the pin would bring"),
    "screen-notes": (".screen_notes", "what the owner flagged or asked about in D'thorga Companion; marks a note dealt with"),
    "claims": (".claims", "who is working on what: agent sessions take and release version numbers, test rows and files"),
    "land": (".landing", "a session's finished work checked, committed and pushed to main as one command, from a clean copy when others have work there"),
    "away": (".away", "whether the person is at this PC; turns agents' questions back and answers permissions no while they are not"),
    "sessions": (".sessions_report", "every agent session at work on this PC: who has it, who waits, what each one does and holds, "
                 "and whose each unfinished file is"),
    "phone-summary": (".phone_summary", "what needs the person, and how the PC and its sessions are, small enough for a phone and with nothing private in it"),
    "next-work": (".next_work", "what needs the person, which designed work can be started side by side now, and why the rest is held back"),
    "ideas": (".ideas", "unlisted ideas, which no design list holds: one a session leaves as it ends, or an AI is asked for; nothing starts one"),
    "messages": (".messages", "words left for an agent session, by the person or another session, which it hears of at its next step"),
    "clashes": (".clashes", "where two agent sessions' unfinished work would clash once both reach main, said before either gets there"),
    "story": (".night_story", "what every agent session did, landed, failed at and had turned back while the person was away, in order"),
    "decisions": (".decisions", "the questions waiting for the owner, with options and the agent's lean; records answers"),
    "design-progress": (".design_progress", "how far along each design project is, slice by slice, and what each slice waits on"),
    "picks": (".picks", "the pictures and sounds waiting for the owner to pick one, with their tries; records picks"),
    "patterns": (".patterns", "floors and other surfaces that repeat, drawn from a description so they meet themselves at every edge; "
                 "and whether any picture does"),
    "picture-budget": (".picture_budget", "the graphics memory a plan's pictures would hold, reckoned before any is drawn, and the canvas each should have"),
    "workshop-cards": (".workshop_cards", "a mod's Workshop page pictures drawn from its card list, each with a record of its sources; "
                       "and which pictures no longer match their lists"),
    "power-cut": (".power_cut", "after a power cut, which files came back empty or full of zero bytes, and how each comes back"),
    "game-runs": (".game_runs", "the game started by the tools to check itself at start-up, and what its log said; "
                  "refuses an upload while a finding stands"),
    "screen-preview": (".screen_preview", "our mods' own windows drawn to pictures without the game: what changed since last time, and what looks wrong"),
    "pictures": (".pictures", "whether the pictures a game takes of our own screens are older than the code that draws them; "
                             "starts the game to take them again"),
    "words": (".words_cli", "every text a repository shows its players: what asks for it, what looks wrong, and what was judged of it"),
    "reviews": (".reviews", "what the owner has marked as read, so a check stops asking about it until a newer build"),
    "search": (".search_cli", "everything the tools read for a game, overview first: counts by source and by mod, then the matches"),
    "record-search": (".record_search", "what your own records say: design records, changelogs, handoffs and decision cards, over every repository"),
    "private-search": (".private_search", "the same with agents' notes and your past conversations, for you alone, and the switches for those two"),
    "game-files": (".game_files", "what a game writes and what Steam records: what changed since you last played, saves, screenshots, space, how long it takes to start, what you made in it and its crashes"),
    "mod-review": (".mod_review", "which mods are new, switched or updated since the last review, and whether each is safe"),
    "place-trips": (".place_trips", "whether a place put away (closed, rested, asleep) comes back as it went: one trip, a run of many, "
                    "and a series of saves followed"),
    "patch-watch": (".patch_watch", "our patches waiting on another mod gaining a feature, and whether an update brought it"),
    "mod-list": (".mod_list_cli", "what is wrong with a game's list of active mods and why; safe changes, each after a backup"),
    "plugins": (".plugins.cli", "plugins for D'thorga Companion: start, check, try, pack and sign one, and the public list of them"),
    "game-tools": (".game_tools_cli", "a game's own tools as a package apart from the kit: make, check, sign, list and fetch one"),
    "programs": (".programs", "which other programs the tools use, whether each is on this PC, and where to get it"),
    "records": (".records", "a copy of D'thorga Companion's own records in a folder of your choosing, and how old the newest is"),
    "zeroed": (".zeroed", "files a crash left empty or filled with zero bytes (power-cut's look), what each is, and putting tracked ones back from git"),
    "safe-copies": (".safe_copies", "copies of what cannot be made again, kept apart by kind; checks them and copies them back"),
    "products": (".products_cli", "each mod, tool and program under one fixed ID, with every name it goes by, and what is installed"),
    "replay": (".replay", "a repository's own rule run over a history, to tune its figures: each place's state period by period, and what a changed figure would do"),
    "rules": (".rules_cli", "the rules every repository shares, and whether a repository reads them"),
    "effects": (".effects_cli", "what a repository's data says a thing does, and whether anything reads it"),
    "trade-stock": (".trade_stock_cli", "which of a repository's goods a trader can sell, against its table of who should"),
    "substance-estimate": (".substance_estimate_cli", "where each figure of a repository's substances came from, and figures for a molecule nobody has measured"),
    "settings": (".settings_cli", "the settings the tools read, where each value comes from, and the central settings file"),
    "timing": (".timing", "the timing blocks a game's own dev-mode timing wrote to its log, as a cost line for each section"),
    "test-pass": (".testpass_cli", "what a repository's in-game test list is waiting for, from the game's notes and the owner's verdicts"),
    "art-audit": (".artaudit_cli", "every shipped image with its record and how it was made, and every borrowed picture"),
    "command-docs": (".command_docs", "each command's doc lists its reports and options, and the README its commands, from the manifest"),
    "bundle": (".bundle_cli", "a script and the kit modules it imports as one file that runs with Python alone, for people without the kit"),
    "licence-texts": (".licence_texts", "the licence texts that must travel with a program, from what it was built with; fails when one is missing"),
    "doc-budget": (".doc_budget", "a word budget for each documentation page, so a tidied page stays tidy"),
    "doc-tables": (".doc_tables", "tables in a repository's own docs filled from its files: projects, Harmony patches, mod requirements, settings, and the fact columns and cells of hand-written tables"),
    "gate": (".gate.cli", "run a repository's checks before a commit and report only what failed"),
    "python-tests": (".python_tests", "a repository's Python tests, a test file to a process, several at once"),
    "mcp": (".mcp", "the kit's read-only reports offered to AI programs over the Model Context Protocol, and how to set one up"),
    "lsp": (".lsp_cli", "the kit's knowledge inside an editor (VS Code, Visual Studio) through the Language Server Protocol, "
                        "and whether it has what it needs"),
    "manifest": (".manifest", "every command, its reports and options, and what each one reads or changes"),
}


def of_games():
    """Every game's own commands, from each `games/<game>/commands.py` there is."""
    found = {}
    for name in sorted(module.name for module in pkgutil.iter_modules(games.__path__) if module.ispkg):
        package = import_module(f"{games.__name__}.{name}")
        if any(module.name == "commands" for module in pkgutil.iter_modules(package.__path__)):
            found.update(import_module(f"{package.__name__}.commands").COMMANDS)
    return found


COMMANDS = {**_FIRST, **of_games(), **_REST}
