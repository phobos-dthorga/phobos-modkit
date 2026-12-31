"""Joining one session's copy of a file with what main holds by now: only texts, no git and no files (1.369.0; phobos-companion's
docs/session-coordination.md, sc-s6). `land` asks here for every file both sides changed.

Three copies go in: `mine`, `base` (what mine was made from) and `theirs` (main's). What a repository knows of its own files is data
(config/landing.json), read by `Rules`:

- **`items`**: a file that is a list of numbered things is joined thing by thing, never line by line: a test list by its row numbers, a
  changelog by its versions. A line-by-line join has put another session's rows in twice without a word.
- **`versions`**: a line that states a version. Where both sides changed it, the higher version's line stands.
- **`both`**: where both sides added such lines at one place, all are kept: mine first, as the newer.
- **`lists`**: one line that holds a JSON list. What each side added to it or took out of it is done to one list.
- **`adds`**: a line that ends in a number both sides may raise, such as a page's word budget (1.384.0, slice sc-s14): 7,000 raised to 7,150 and
  to 7,325 becomes 7,475. Only two raises add up; the same new number on both sides is one change.
- **`generated`**: a block between generated marks is taken from main's side, since the repository's own tool writes it again.
- Anything else is git's own three-way join of text. **A side that already holds the other's change stands** (1.377.3): two sessions that share a
  checkout both write in one copy of a file, so what the first one landed is in the second one's too.

What cannot be joined so is a `Clash`, naming the place. Nothing is ever split or chosen by guess.
"""
from __future__ import annotations

from itertools import takewhile
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from .claims_line import number
from .gate.tree import compile_glob

GENERATED = re.compile(r"(<!-- generated: (.+?) -->\n)(.*?)(<!-- end generated -->)", re.S)
SHOWN = 110


class Clash(ValueError):
    """Two sides changed the same place; the words name it."""


def _shown(text):
    text = " ".join(str(text).split())
    return text if len(text) <= SHOWN else text[:SHOWN] + "..."


def lf(data):
    return data.replace(b"\r\n", b"\n")


def is_text(data):
    if data is None or b"\0" in data[:8000]:
        return data is None
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


class Rules:
    """config/landing.json's `items`, `versions`, `both`, `lists`, `adds` and `generated`."""

    def __init__(self, items=(), versions=(), generated=False, both=(), lists=(), adds=()):
        self.items = [(compile_glob(i["path"]), Items(**{k: v for k, v in i.items() if k != "path"})) for i in items]
        self.versions = [(compile_glob(v["path"]), re.compile(v["line"], re.M)) for v in versions]
        self.both = [(compile_glob(b["path"]), re.compile(b["line"])) for b in both]
        self.lists = [(compile_glob(i["path"]), re.compile(i["line"], re.M)) for i in lists]
        self.adds = [(compile_glob(a["path"]), re.compile(a["line"], re.M)) for a in adds]
        self.generated = generated

    def items_of(self, path):
        return next((rule for glob, rule in self.items if glob.match(path)), None)

    def join(self, path, mine, base, theirs):
        """The joined bytes, a text's with LF, or None when the file goes; Clash where both changed one place. None is a file that is not there."""
        texts = all(is_text(side) for side in (mine, base, theirs))
        if texts:       # a picture's first line holds CR LF, and is not a picture without it
            mine, base, theirs = (None if side is None else lf(side) for side in (mine, base, theirs))
        if mine == theirs or theirs == base:
            return mine
        if mine == base:
            return theirs
        if mine is None or theirs is None:
            raise Clash(f"{path} was changed on one side and deleted on the other")
        if not texts:
            raise Clash(f"{path} is not text, and both sides changed it")
        rule = self.items_of(path)
        if base is None and rule is None:
            raise Clash(f"{path} is new on both sides, with different words")
        mine, base, theirs = (("" if side is None else side.decode("utf-8")) for side in (mine, base, theirs))
        mine, base, theirs = self._lists(path, *self._adds(path, *self._versions(path, mine, base, theirs)))
        if self.generated:
            blocks = {m[2]: m[3] for m in GENERATED.finditer(theirs)}
            mine, base = (GENERATED.sub(lambda m: m[1] + blocks.get(m[2], m[3]) + m[4], side) for side in (mine, base))
        both = [line for glob, line in self.both if glob.match(path)]
        joined = rule.join(path, mine, base, theirs, both) if rule else three_way(path, mine, base, theirs, both)
        return joined.encode("utf-8")

    def _versions(self, path, mine, base, theirs):
        """The three with every version line as it will be: the side's that changed it, or the higher version's where both did. Lines of one
        pattern are matched by their order, so a file that lists many products' versions joins too."""
        for glob, line in self.versions:
            if not glob.match(path):
                continue
            found = [[(m[0], m[1]) for m in line.finditer(text)] for text in (mine, base, theirs)]
            if len({len(side) for side in found}) != 1:
                continue
            settled = [there if here == was else here if there == was else max(here, there, key=lambda v: number(v[1]) or ())
                       for here, was, there in zip(*found)]
            mine, base, theirs = (_put(line, text, settled) for text in (mine, base, theirs))
        return mine, base, theirs

    def _adds(self, path, *sides):
        """The three with every number both sides raised as the two raises together. A line is known by its words before the number."""
        for glob, line in self.adds:
            if not glob.match(path):
                continue
            mine, base, theirs = ({text[m.start():m.start(1)]: int(m[1]) for m in line.finditer(text)} for text in sides)
            sums = {name: mine[name] + theirs[name] - was for name, was in base.items()
                    if name in mine and name in theirs and mine[name] > was and theirs[name] > was and mine[name] != theirs[name]}
            if sums:
                def put(m, sums=sums):
                    name = m.string[m.start():m.start(1)]
                    return m[0] if name not in sums else f"{name}{sums[name]}{m.string[m.end(1):m.end()]}"
                sides = [line.sub(put, text) for text in sides]
        return sides

    def _lists(self, path, *sides):
        """The three with every line that holds a list as it will be, where both sides changed it."""
        for glob, line in self.lists:
            found = [list(line.finditer(text)) for text in sides] if glob.match(path) else [[]]
            if any(len(side) != 1 for side in found):
                continue
            held = [side[0][1] for side in found]
            if held[0] == held[1] or held[2] in (held[0], held[1]):
                continue
            try:
                read = [json.loads(text) for text in held]
            except ValueError:
                continue
            if all(isinstance(one, list) for one in read):
                said = json.dumps(_one_list(*read), ensure_ascii=False)
                sides = [text[:m.start(1)] + said + text[m.end(1):] for text, (m,) in zip(sides, found)]
        return sides


def _one_list(mine, base, theirs):
    """main's list with what mine took out gone and what mine added at its end."""
    return [*(x for x in theirs if x in mine or x not in base), *(x for x in mine if x not in base and x not in theirs)]


def _put(line, text, settled):
    lines = iter(settled)
    return line.sub(lambda _: next(lines)[0], text)


# ---------------------------------------------------------------- text

def _git_on(*named):
    """git with these words on texts written out for it: (name, text) pairs, then its words."""
    texts, words = [n for n in named if isinstance(n, tuple)], [n for n in named if isinstance(n, str)]
    with tempfile.TemporaryDirectory() as folder:
        for name, text in texts:
            (Path(folder) / name).write_bytes(text.encode("utf-8"))
        return subprocess.run(["git", *words, *(name for name, _ in texts)], capture_output=True, cwd=folder, stdin=subprocess.DEVNULL,
                              env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1"})


def _merge(mine, base, theirs, *options):
    return _git_on(("mine", mine), ("base", base), ("theirs", theirs), "merge-file", "-p", *options, "-L", "mine", "-L", "base", "-L", "main")


def three_way(path, mine, base, theirs, both=()):
    """git's own three-way join; Clash naming the first place both changed. Where both only added lines that match one of `both`, all are kept, and
    where one side holds the other's change already, that side stands."""
    done = _merge(mine, base, theirs)
    if 0 < done.returncode <= 127:
        kept = _all_kept(_merge(mine, base, theirs, "--diff3").stdout.decode("utf-8"), both)
        if kept is None:                        # git cuts up a file of brackets at places of its own, so the whole is asked too
            kept = next((one for one, other in ((mine, theirs), (theirs, mine)) if _holds_whole(one, base, other)), None)
        if kept is not None:
            return kept
    joined = done.stdout.decode("utf-8")
    if done.returncode == 0:
        return joined
    if done.returncode < 0 or done.returncode > 127:
        raise Clash(f"{path} could not be joined: {_shown(done.stderr.decode('utf-8', 'replace'))}")
    lines = joined.split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith("<<<<<<< mine"))
    middle = next(i for i in range(at, len(lines)) if lines[i] == "=======")
    after = next((i for i in range(middle, len(lines)) if lines[i].startswith(">>>>>>> main")), len(lines))
    raise Clash(f"{path}: both sides changed line {at + 1}. Mine: \"{_shown(' '.join(lines[at + 1:middle]))}\". "
                f"Main's: \"{_shown(' '.join(lines[middle + 1:after]))}\"")


PLACE = re.compile(r"^<<<<<<< mine\n(.*?)^\|\|\|\|\|\|\| base\n(.*?)^=======\n(.*?)^>>>>>>> main\n", re.S | re.M)


def _holds(one, before, other):
    """Whether one side of a place holds all that the other changed there: each line it added, in its order, and none that it took out."""
    added = [line for line in other if line not in before]
    left = iter(one)
    return any(re.search(r"\w", line) for line in added) and all(line in left for line in added) and not any(
        line in one for line in before if line not in other)


def _holds_whole(one, base, other):
    """The same of a whole file: each run of lines the other put in stands in it as one run, and none that it took out does. Where the other only
    took lines out it is no answer: whoever changed those lines may want them."""
    changes = []
    for line in _git_on(("base", base), ("other", other), "diff", "--no-index", "--no-color", "--no-ext-diff", "-U0").stdout.decode("utf-8").split("\n"):
        if line.startswith("@@"):
            changes.append({"-": "\n", "+": "\n"})
        elif changes and line[:1] in ("-", "+"):
            changes[-1][line[0]] += line[1:] + "\n"
    whole = f"\n{one}" + ("" if one.endswith("\n") else "\n")
    return bool(changes) and all(re.search(r"\w", put["+"]) and put["+"] in whole and (put["-"] == "\n" or put["-"] not in whole) for put in changes)


def _all_kept(joined, both):
    """git's join with every place settled where nothing stood before and both sides added only such lines: mine, then main's that are not
    among them; or where one side holds the other's change. None when one place is anything else."""
    other = False

    def settled(place):
        nonlocal other
        mine, before, theirs = (side.splitlines(keepends=True) for side in place.groups())
        for one, other_side in ((mine, theirs), (theirs, mine)):
            if _holds(one, before, other_side):
                return "".join(one)
        if before or not all(any(line.match(text) for line in both) for text in [*mine, *theirs]):
            other = True
            return place[0]
        return "".join([*mine, *(text for text in theirs if text not in mine)])

    found = PLACE.sub(settled, joined)
    return None if other else found


# ---------------------------------------------------------------- a list of numbered things

class Items:
    """A file that is a list of things with a number each. `start` finds a thing's first line, its number in group 1; a thing is that line
    alone, or with `until` everything up to the next line that matches it. `order` puts a new thing among the others: "up" or "down" by
    number, else after the one it stood after on its own side. `comma` for lines of a JSON object: only the last has none."""

    def __init__(self, start, until=None, order=None, comma=False):
        self.start, self.until = re.compile(start), re.compile(until) if until else None
        self.order, self.comma = order, comma

    def split(self, path, text):
        """[(number, or None for the words between, text)], each number once."""
        found, seen = [], set()
        for line in text.splitlines(keepends=True):
            begins = self.start.match(line)
            if begins:
                if begins[1] in seen:
                    raise Clash(f"{path} holds {begins[1]} twice")
                seen.add(begins[1])
                found.append([begins[1], line])
            elif found and found[-1][0] is not None and self.until and not self.until.match(line):
                found[-1][1] += line
            elif found and found[-1][0] is None:
                found[-1][1] += line
            else:
                found.append([None, line])
        return [(name, _bare(part) if self.comma and name is not None else part) for name, part in found]

    def join(self, path, mine, base, theirs, both=()):
        sides = [self.split(path, text) for text in (mine, base, theirs)]
        ours, was, main = ({n: t for n, t in side if n is not None} for side in sides)
        final = {}
        for name in dict.fromkeys([*main, *ours, *was]):
            kept = _one(path, name, ours.get(name), was.get(name), main.get(name))
            if kept is not None:
                final[name] = kept
        # The words outside the things are joined as text, with only the things all three share in them, each as it will be.
        shared = {n for n in final if n in ours and n in was and n in main}
        texts = ["".join(final[n] if n in shared else "" if n is not None else t for n, t in side) for side in sides]
        parts = self.split(path, three_way(path, *texts, both))
        for side in (sides[2], sides[0]):
            self._place(path, parts, side, final)
        placed = {p[0] for p in parts}
        lost = [n for n in final if n not in placed]
        if lost:
            raise Clash(f"{path}: no place was found for {', '.join(lost)}")
        joined = "".join(self._comma(parts)) if self.comma else "".join(t for _, t in parts)
        if path.endswith(".json"):
            try:
                json.loads(joined)
            except ValueError as error:
                raise Clash(f"{path} would no longer read as JSON once joined ({error})") from None
        return joined

    def _place(self, path, parts, side, final):
        """Puts one side's things that are not in yet where they stood on that side: after the one before, else before the one after."""
        own, there = {name for name, _ in side}, {name for name, _ in parts}
        for at, (name, _) in enumerate(side):
            if name is None or name not in final or name in there:
                continue
            here = {other: i for i, (other, _) in enumerate(parts) if other is not None}
            there.add(name)
            before = side[at - 1][0] if at else None
            # The first one after it, in the same run of them, that is in already.
            after = next((other for other, _ in takewhile(lambda part: part[0] is not None, side[at + 1:]) if other in here), None)
            if before in here:
                put = here[before] + 1
            elif after in here:
                put = here[after]
            else:
                put = self._after_words(path, parts, side[at - 1][1] if at else "", name)
            # Among things only the other side added there, by number.
            while self.order and put < len(parts) and self._comes_first(parts[put][0], name, own):
                put += 1
            while self.order and put > 0 and self._comes_first(name, parts[put - 1][0], own):
                put -= 1
            parts.insert(put, (name, final[name]))

    def _comes_first(self, a, b, own):
        """Whether a stands before b by number, where one of them is only the other side's."""
        if a is None or b is None or (a in own and b in own):
            return False
        x, y = _comparable(a), _comparable(b)
        return x < y if self.order == "up" else x > y

    @staticmethod
    def _after_words(path, parts, words, name):
        """The first thing of an empty list: after the line it stood after, cutting the words there."""
        lines = words.splitlines(keepends=True)
        said = next((i for i in range(len(lines) - 1, -1, -1) if lines[i].strip()), len(lines))
        last = "".join(lines[said:])                            # its last line with words, and the empty ones under it
        for i, (other, text) in enumerate(parts):
            at = text.find(last) if other is None and last else -1
            if at >= 0:
                cut = at + len(last)
                parts[i:i + 1] = [p for p in ((None, text[:cut]), (None, text[cut:])) if p[1]]
                return i + 1
        raise Clash(f"{path}: no place was found for {name}")

    @staticmethod
    def _comma(parts):
        """The texts, with a comma after every line of the object but its last."""
        found, following = [], ""
        for name, text in reversed(parts):
            if name is not None:
                text = _bare(text)[:-1] + ("\n" if following.lstrip().startswith(("}", "]")) else ",\n")
            found.append(text)
            following = text if text.strip() else following
        return found[::-1]


def _bare(text):
    """A line of a JSON object, or several, without the comma that ends it."""
    return text.rstrip().removesuffix(",") + "\n"


def _comparable(name):
    return number(name) or ((int(name),) if str(name).isdecimal() else (0,))


def _one(path, name, mine, base, theirs):
    """One thing as it will be, or None when it goes."""
    if mine == theirs or theirs == base:
        return mine
    if mine == base:
        return theirs
    if base is None:
        raise Clash(f"{path}: {name} is new on both sides, with different words. One of them needs another number")
    if mine is None or theirs is None:
        raise Clash(f"{path}: {name} was changed on one side and deleted on the other")
    raise Clash(f"{path}: both sides changed {name}. Mine: \"{_shown(mine)}\". Main's: \"{_shown(theirs)}\"")
