"""private-search: your own records, agents' notes and your past conversations, for you alone, and the switches for the last two.

    private-search switch --what notes|chats|sessions --to on|off    lets a source be read, or lets agent sessions search those that are on
    private-search sources | build | overview | group | all | open   as record-search, with your notes and conversations where they are on

Every switch is off at first (1.394.0; owner, 1 Jan 2027: "Me, and sessions if I switch it on"). Switching notes or chats off deletes that source's
index, and takes it from sessions too. No AI program is offered this command, and it refuses inside an agent's session: that asks `record-search`.
"""
from __future__ import annotations

import os
import sys

from . import record_search, search_records
from .manifest import OWNER_PRESS, READS
from .report import Bullets, Report, envelope_text, home_redactor, render_markdown
from .search_cli import EXIT_REFUSED

NAME = "private-search"
SAYS = {search_records.NOTES: ("Agents' notes are read and searched, for you.", "Agents' notes are not read."),
        search_records.CHATS: ("Your past conversations are read and searched, for you.", "Your past conversations are not read."),
        search_records.SESSIONS: ("Agent sessions may search those of the two that are on; what a session finds goes to its AI service.",
                                  "No agent session may search either.")}


def _parser():
    made, sub = record_search.parser(NAME, __doc__)
    s = sub.add_parser("switch", help="lets a private source be read, or lets agent sessions search those that are on")
    s.add_argument("--what", required=True, choices=search_records.SWITCHES, help="notes, chats, or whether sessions may search those that are on")
    s.add_argument("--to", required=True, choices=("on", "off"), help="on or off; off deletes that source's index")
    record_search.common(s)
    return made


def main(argv=None, out=None, environ=None):
    environ, out = os.environ if environ is None else environ, out or sys.stdout
    args, stopped = record_search.parsed(_parser(), argv)
    if args is None:
        return stopped
    if search_records.asker(environ) != search_records.PERSON:
        report = Report(f"Refused: {search_records.NOT_FOR_AGENTS}")
        out.write((envelope_text(NAME, report, home_redactor(), {"ok": False, "refusal": search_records.NOT_FOR_AGENTS}) if args.json
                   else render_markdown(report, home_redactor())) + "\n")
        return EXIT_REFUSED

    def switch(args, cache):
        now, went = search_records.switch(args.what, args.to == "on", cache, environ)
        report = Report(f"{args.what}: {args.to}")
        report.section("Now", Bullets([*(SAYS[name][0 if on else 1] for name, on in now.items()), *(["Its index was deleted."] if went else [])]))
        return report, {"ok": True, "switches": now, "deleted": went}

    return record_search.run(args, search_records.PERSON, NAME, out, environ, switch)


MANIFEST = {"game": None, "parser": _parser, "effect": READS, "surface": "search", "offered": False,
            "note": "for the person alone: no AI program is offered it, and it refuses inside an agent's session",
            "reports": {"switch": {"effect": OWNER_PRESS, "note": "keeps the choice in D'thorga Companion's folder; off deletes that source's index"}}}


if __name__ == "__main__":
    sys.exit(main())
