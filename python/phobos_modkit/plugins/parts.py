"""The parts of a plugin that run nothing and are read as data (1.173.0): sums and charts worked out from a report of the kit's
(`charts/`), the Companion's words in another language (`words/`), and where a game keeps its files (`games/`).

The Companion is the authority (phobos-companion, `src-tauri/core/src/plugin_data.rs`), and `fixtures/plugins/parts.json` holds both to
the same verdicts.
"""
from __future__ import annotations

import json
import math
import re

from .. import game_places
from ..report import CHART_KINDS, CHART_ROLES
from . import form
from .form import Refused, _list, _only, line, word

CHARTS, WORDS, GAMES = "charts", "words", "games"
KINDS = (CHARTS, WORDS, GAMES)
MAX_OF_A_KIND = 32
MAX_PART, MAX_WORDS = 64 * 1024, 2 * 1024 * 1024

# ---- Charts ----
MAX_COLUMNS, MAX_SUMS, MAX_CHARTS, MAX_SHOWN, MAX_FIRST, MAX_HEADING = 16, 32, 8, 8, 100, 100
FIRST = 30
# How many each sum may be of, and the six there are. `total` is the whole column's, on every row, so a share can be worked out.
SUMS = {"add": (2, 8), "subtract": (2, 2), "multiply": (2, 8), "divide": (2, 2), "scale": (1, 1), "total": (1, 1)}
TIMES = ("divide", "scale")

# ---- Words ----
MAX_MESSAGES, MAX_MESSAGE = 10_000, 4_000
LOCALE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}")
KEY = re.compile(r"[a-z][a-z0-9-]{0,79}")
# A message may break its lines and join or part letters, as some scripts need; it may not turn the text round or hide any of it.
UNSEEN = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\u200b\u2028-\u202e\u2060-\u2069\ufeff]")
BLANK = re.compile(r"\$([A-Za-z][A-Za-z0-9_-]*)")

# ---- Games ----
MAX_APP = 2 ** 32 - 1


def kind_of(path):
    """charts, words or games for a file of such a part; None for any other."""
    folder, _, own = path.partition("/")
    return folder if folder in KINDS and "/" not in own and own.endswith(".json") else None


def most(path):
    """The largest such a file may be."""
    return MAX_WORDS if kind_of(path) == WORDS else MAX_PART


def read(path, content):
    """One such file, read strictly; raises Refused with the first thing wrong."""
    if len(content) > most(path):
        raise Refused(f"{path} is larger than such a file may be")
    try:
        held = json.loads(content.decode("utf-8"), parse_constant=_no_number)
    except (ValueError, RecursionError) as problem:
        raise Refused(f"{path} can't be read ({problem})") from None
    try:
        {CHARTS: check_chart, WORDS: check_words, GAMES: check_game}[kind_of(path)](held)
    except Refused as why:
        raise Refused(f"its {path} can't be used: {why}") from None
    return held


def _no_number(text):
    raise ValueError(f"{text} is no number")


def check(files):
    """Every such file of a plugin: {path: what it says}."""
    found = {path: read(path, content) for path, content in sorted(files.items()) if kind_of(path)}
    for kind in KINDS:
        if sum(kind_of(path) == kind for path in found) > MAX_OF_A_KIND:
            raise Refused(f"it has more than {MAX_OF_A_KIND} files in {kind}/")
    return found


def _whole(value, least, longest):
    return isinstance(value, int) and not isinstance(value, bool) and least <= value <= longest


def check_chart(chart):
    _only(chart, {"question", "game", "reads", "table", "label", "columns", "sums", "by", "first", "backwards", "charts"}, "a chart's file")
    if not line(chart.get("question")):
        raise Refused("it asks no plain question")
    form._check_game(chart.get("game"), "it")
    reads = _only(chart.get("reads"), {"command", "report"}, "reads")
    if not word(reads.get("command")) or (reads.get("report") is not None and not word(reads["report"])):
        raise Refused("reads names the command and, if it has one, the report of the tool kit it is worked out from")
    if chart.get("table") is not None and not line(chart["table"]):
        raise Refused("table is the heading its table stands under, or left out")
    if not line(chart.get("label"), MAX_HEADING):
        raise Refused("label is the heading of the column that says what each row is")
    names = _check_columns(chart.get("columns"))
    _check_sums(chart.get("sums", []), names)
    if chart.get("by") is not None and chart["by"] not in names:
        raise Refused(f"by is {chart['by']!r}, which is none of its columns or sums")
    if chart.get("first") is not None and not _whole(chart["first"], 1, MAX_FIRST):
        raise Refused(f"first is how many rows it keeps, from 1 to {MAX_FIRST}")
    if not isinstance(chart.get("backwards", False), bool):
        raise Refused("backwards is true, for rows the other way round, or left out")
    drawn = _list(chart.get("charts"), "charts", MAX_CHARTS)
    if not drawn:
        raise Refused("it draws no chart")
    for one in drawn:
        _check_drawn(one, names)


def _check_columns(columns):
    names = []
    for column in _list(columns, "columns", MAX_COLUMNS):
        _only(column, {"name", "heading"}, "a column")
        _name(column, names, "column")
        if not line(column.get("heading"), MAX_HEADING):
            raise Refused(f"its column {column['name']} doesn't say its heading in the report's table")
    if not names:
        raise Refused("it takes no column of the report's table")
    return names


def _name(thing, names, what):
    name = thing.get("name")
    if not word(name) or name in names:
        raise Refused(f"its {what} {name!r} has a name it may not, or one used twice")
    names.append(name)


def _check_sums(sums, names):
    for one in _list(sums, "sums", MAX_SUMS):
        _only(one, {"name", "title", "unit", "do", "of", "times"}, "a sum")
        do, of = one.get("do"), one.get("of")
        if not isinstance(do, str) or do not in SUMS:
            raise Refused(f"a sum does {do!r}; it is one of {', '.join(SUMS)}")
        least, longest = SUMS[do]
        # Only what stands before it, so no sum can wait for itself.
        if not isinstance(of, list) or not least <= len(of) <= longest or not all(isinstance(name, str) and name in names for name in of):
            raise Refused(f"a sum that does {do} is of {_how_many(least, longest)} columns or sums that stand before it")
        times = one.get("times")
        if (do == "scale" or times is not None) and (do not in TIMES or not _factor(times)):
            raise Refused("times is a number other than 0, up to a thousand million, for a sum that does scale (which needs it) or divide")
        _name(one, names, "sum")
        if not line(one.get("title"), form.MAX_NAME) or not _unit(one):
            raise Refused(f"its sum {one['name']} needs a title of one plain line, and a unit of up to {form.MAX_UNIT} characters if any")


def _how_many(least, longest):
    return str(least) if least == longest else f"from {least} to {longest}"


def _factor(times):
    return isinstance(times, (int, float)) and not isinstance(times, bool) and times != 0 and abs(times) <= form.MAX_NUMBER \
        and math.isfinite(times)


def _unit(thing):
    return thing.get("unit") is None or line(thing["unit"], form.MAX_UNIT)


def _check_drawn(chart, names):
    _only(chart, {"title", "description", "kind", "stacked", "unit", "shows"}, "a chart")
    if not line(chart.get("title"), form.MAX_NAME) or not line(chart.get("description")):
        raise Refused("a chart needs a title and a description of one plain line each; the description is read aloud in its place")
    if chart.get("kind") not in CHART_KINDS:
        raise Refused(f"a chart is one of {', '.join(CHART_KINDS)}, not {chart.get('kind')!r}")
    if not isinstance(chart.get("stacked", False), bool) or not _unit(chart):
        raise Refused(f"a chart's stacked is true or left out, and its unit up to {form.MAX_UNIT} characters if any")
    shows = _list(chart.get("shows"), "what a chart shows", MAX_SHOWN)
    if not shows:
        raise Refused("a chart shows nothing")
    for shown in shows:
        _only(shown, {"of", "title", "role"}, "what a chart shows")
        if not isinstance(shown.get("of"), str) or shown["of"] not in names:
            raise Refused(f"a chart shows {shown.get('of')!r}, which is none of its columns or sums")
        if not line(shown.get("title"), form.MAX_NAME):
            raise Refused(f"a chart's {shown['of']} needs a title of one plain line")
        if shown.get("role") is not None and shown["role"] not in CHART_ROLES:
            raise Refused(f"a chart's role is one of {', '.join(CHART_ROLES)}")


# ---- Words ----

def check_words(words):
    _only(words, {"locale", "name", "messages"}, "a translation")
    locale = words.get("locale")
    if not isinstance(locale, str) or not LOCALE.fullmatch(locale):
        raise Refused(f"its locale is {locale!r}; it is a language's short name, such as de or pt-BR")
    if not line(words.get("name"), form.MAX_NAME):
        raise Refused("it doesn't say the language's name, as its own speakers write it")
    messages = words.get("messages")
    if not isinstance(messages, dict) or not 1 <= len(messages) <= MAX_MESSAGES:
        raise Refused(f"it has no messages, or more than {MAX_MESSAGES:,}")
    for key, text in messages.items():
        if not KEY.fullmatch(key):
            raise Refused(f"{key!r} is no message's name")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE or UNSEEN.search(text):
            raise Refused(f"its message {key} is empty, longer than {MAX_MESSAGE:,} characters, or holds something that can't be seen")


def beside_english(words, english):
    """What an author would want to know of a translation beside the Companion's own words: {missing, unknown, blanks}. The Companion
    looks closer, at each message's whole form."""
    messages = words["messages"]
    blanks = lambda text: set(BLANK.findall(text))
    return {"missing": [key for key in english if key not in messages],
            "unknown": [key for key in messages if key not in english],
            "blanks": [key for key, text in messages.items() if key in english and blanks(text) != blanks(english[key])]}


# ---- Games ----

def check_game(game):
    _only(game, {"id", "name", "steam_app_id", "places"}, "a game's details")
    if game.get("id") is None:
        raise Refused("it doesn't say the game's id")
    form._check_game(game["id"], "it")
    if not line(game.get("name"), form.MAX_NAME):
        raise Refused("it doesn't say the game's name, as Steam shows it")
    if game.get("steam_app_id") is not None and not _whole(game["steam_app_id"], 1, MAX_APP):
        raise Refused("its Steam app ID is not one")
    places = _only(game.get("places"), game_places.PLACES, "places")
    if not places:
        raise Refused("it names no place where the game keeps anything")
    for kind, place in places.items():
        _only(place, {"in", "path"}, f"the place of its {kind}")
        wrong = game_places.check(kind, place.get("in"), place.get("path"))
        if wrong:
            raise Refused(f"the place of its {kind} {wrong}")
