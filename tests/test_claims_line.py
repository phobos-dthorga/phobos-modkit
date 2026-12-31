"""claims_line: who goes next (1.365.0; phobos-companion docs/session-coordination.md, SC28 to SC38), rule by rule, over random lines
checked another way, and answer for answer against the design mock-up's own rules (fixtures/claims-line/rules.js; needs Node.js)."""
import json
from pathlib import Path
import random
import shutil
import subprocess
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import claims_line as line

NODE = shutil.which("node")
RULES = Path(__file__).resolve().parents[1] / "fixtures" / "claims-line" / "rules.js"
ASK = """
const R = new Function(require("fs").readFileSync(process.argv[1], "utf8") + ";return {forecast, ringOf, waitersOn}")();
const cases = JSON.parse(require("fs").readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(cases.map(({ line, world, last }) => ({
  order: R.forecast(line, world, null).map((x) => [x.entry.who, x.why, Boolean(x.stuck)]),
  ring: R.ringOf(last, line, world), waiters: line.map((e) => R.waitersOn(e, line, world)) }))));
"""


def entry(who, joined, **more):
    return {"who": who, "joined": joined, "after": [], "lands": [], "passedBy": 0, **more}


def world(**landed):
    return {"passed": [], "landed": {"fw": "0.1014.0", **landed}}


def names(entries, around=None, running=None):
    return " ".join(e["who"] for e, _, _ in line.forecast(entries, around or world(), running))


def random_line(chance, size=8):
    """A line as sessions could join it (nobody closes a circle), and one more that may."""
    around = world()
    entries = []
    count = 2 + chance.randrange(size - 1)
    for n in range(count + 1):
        one = entry(f"s{n}", n)
        for _ in range(chance.randrange(3)):
            other = f"s{chance.randrange(count + 1)}"
            one["after"].append(other if chance.random() < 0.7 else f"fw 0.{1012 + chance.randrange(9)}.0")
        one["after"] = [w for w in one["after"] if w != one["who"]]
        if chance.random() < 0.5:
            one["lands"] = [f"fw 0.{1015 + chance.randrange(5)}.0"] + (["q 1.%d.0" % chance.randrange(3)] if chance.random() < 0.3 else [])
        one["marked"] = chance.random() < 0.1
        one["passedBy"] = chance.choice([0, 0, 0, 2, 3])
        one["alive"] = chance.random() > 0.15
        if n == count:
            return entries, around, one
        if not line.ring(one, entries, around):
            entries.append(one)
    raise AssertionError("never reached")


class CourtesyTests(unittest.TestCase):
    """`lets`: one that lets another go first (1.384.0)."""

    def test_it_gives_way_only_while_the_other_could_go(self):
        big, small = entry("big", 1, lets=["small"]), entry("small", 2)
        self.assertEqual(names([big, small]), "small big")
        self.assertEqual(names([big]), "big")                                                # it never came, or left
        self.assertEqual(names([big, {**small, "alive": False}]).split()[0], "big")
        self.assertEqual(names([big, {**small, "after": ["fw 0.1099.0"]}]).split()[0], "big")
        self.assertEqual(line.passed_over(small, [big, small], world()), [])                # nobody was passed: it was asked for

    def test_two_that_let_each_other_past_do_not_wait_for_ever(self):
        self.assertEqual(sorted(names([entry("a", 1, lets=["b"]), entry("b", 2, lets=["a"])]).split()), ["a", "b"])

    def test_a_version_names_whoever_brings_it_and_the_owners_mark_goes_before(self):
        big, small = entry("big", 1, lets=["fw 0.1015.0"]), entry("small", 2, lands=["fw 0.1015.0"])
        self.assertEqual(names([big, small]), "small big")
        self.assertEqual(names([{**big, "marked": True}, small]), "big small")


class OrderTests(unittest.TestCase):
    def test_the_longest_wait_goes_first(self):
        self.assertEqual(names([entry("a", 2), entry("b", 1)]), "b a")

    def test_the_lower_version_of_one_product_goes_first(self):
        self.assertEqual(names([entry("c", 1, lands=["fw 0.1016.0"]), entry("a", 2, lands=["fw 0.1015.0"])]), "a c")
        self.assertEqual(line.pick([entry("c", 1, lands=["fw 0.1016.0"]), entry("a", 2, lands=["fw 0.1015.0"])], world())[1][0],
                         line.LOWER_VERSION)

    def test_two_products_numbered_crosswise_hold_nobody(self):
        self.assertEqual(names([entry("a", 1, lands=["p 1.1.0", "q 1.2.0"]), entry("b", 2, lands=["p 1.2.0", "q 1.1.0"])]), "a b")

    def test_the_one_most_others_wait_for_goes_first(self):
        self.assertEqual(names([entry("x", 1), entry("a", 2), entry("b", 3, after=["a"]), entry("c", 4, after=["b"])]), "a b x c")

    def test_a_sessions_own_next_run_does_not_put_it_ahead(self):
        first, own = entry("b", 2, id="b1", lands=["kit 1.1"], more=True), entry("b", 3, id="b2", after=["kit 1.1"])
        self.assertEqual(names([entry("a", 1), first, own]), "a b b")
        # Another's wait on it still does, and one that waits through the session's own next run too.
        self.assertEqual(names([entry("a", 1), first, own, entry("c", 4, after=["kit 1.1"])]).split()[0], "b")
        self.assertEqual(names([entry("a", 1), first, {**own, "lands": ["mod 2.0"]}, entry("c", 4, after=["mod 2.0"])]).split()[0], "b")

    def test_a_stated_wait_is_never_overtaken_even_by_the_owners_press(self):
        self.assertEqual(names([entry("a", 1), entry("b", 2, after=["a"], marked=True), entry("c", 3, marked=True)]), "c a b")

    def test_a_version_is_met_by_a_newer_one_and_by_the_run_going_now(self):
        self.assertEqual(line.unmet(entry("a", 1, after=["fw 0.1013.0"]), world()), [])
        waiting = [entry("a", 2, after=["fw 0.1015.0"])]
        self.assertTrue(line.forecast(waiting, world())[0][2])
        self.assertFalse(line.forecast(waiting, world(), entry("r", 0, lands=["fw 0.1016.0"]))[0][2])

    def test_one_that_said_another_run_is_coming_does_not_meet_the_wait(self):
        found = line.forecast([entry("a", 1, more=True), entry("b", 2, after=["a"])], world())
        self.assertEqual([(e["who"], stuck) for e, _, stuck in found], [("a", False), ("b", True)])

    def test_nobody_is_passed_for_ever(self):
        waiting, around, order, joined = [entry("x", 0)], world(), [], 0
        for n in range(5):
            waiting += [entry(f"n{n}", joined + 1), entry(f"m{n}", joined + 2, after=[f"n{n}"])]
            joined += 2
            chosen, _ = line.pick(waiting, around)
            for other in line.passed_over(chosen, waiting, around):
                other["passedBy"] += 1
            waiting = [e for e in waiting if e is not chosen]
            around = line.after_pass(chosen, around)
            order.append(chosen["who"])
        self.assertEqual(order.index("x"), line.PASSED_LIMIT)

    def test_a_circle_is_named(self):
        self.assertEqual(line.ring(entry("a", 3, after=["b"]), [entry("b", 1, after=["a"])], world()), ["a", "b", "a"])
        self.assertIsNone(line.ring(entry("a", 3, after=["b"]), [entry("b", 1)], world()))
        # Through a version newer than the one waited for.
        self.assertEqual(line.ring(entry("a", 3, after=["fw 0.1015.0"]), [entry("b", 1, after=["a"], lands=["fw 0.1016.0"])], world()),
                         ["a", "b", "a"])
        # One that lands the next version waits for the one before, never for itself; and two such still find their circle.
        self.assertIsNone(line.ring(entry("a", 3, after=["fw 0.1015.0"], lands=["fw 0.1016.0"]), [], world()))
        self.assertEqual(line.ring(entry("a", 3, after=["fw 0.1015.0"], lands=["fw 0.1016.0"]),
                                   [entry("b", 1, after=["a"], lands=["fw 0.1015.0"])], world()), ["a", "b", "a"])

    def test_versions_compare_by_number_and_other_words_are_names(self):
        self.assertTrue(line.older("1.9.0", "1.10.0"))
        self.assertFalse(line.older("1.9", "1.9.0"))
        self.assertEqual(line.split("d thorga framework 1.2.0"), ("d thorga framework", "1.2.0"))
        self.assertEqual(line.split("gs-s6 build"), ("gs-s6 build", None))

    def test_every_reason_has_words(self):
        for why in [(line.PUT_NEXT, None), (line.PATIENT, 3), (line.WAITED_FOR, 1), (line.WAITED_FOR, 2), (line.LOWER_VERSION, None),
                    (line.LONGEST, None), (line.AWAY, None), (line.WAITS, "x")]:
            self.assertTrue(line.words(why))

    def test_random_lines_everybody_who_can_go_goes_once_and_never_before_what_it_waits_for(self):
        chance = random.Random(7)
        for _ in range(5000):
            entries, around, _last = random_line(chance)
            for one in entries:                              # names only: a version's bringer is checked by the mock-up's rules below
                one["after"] = [w for w in one["after"] if line.split(w)[1] is None]
            found = line.forecast(entries, around)
            self.assertEqual(sorted(e["who"] for e, _, _ in found), sorted(e["who"] for e in entries))
            place = {e["who"]: n for n, (e, _, stuck) in enumerate(found) if not stuck}
            able, grew = set(), True
            while grew:
                fresh = {e["who"] for e in entries if e["alive"] and all(w in able for w in e["after"])} - able
                able, grew = able | fresh, bool(fresh)
            self.assertEqual(set(place), able)
            for one in entries:
                self.assertTrue(one["who"] not in place or all(place[w] < place[one["who"]] for w in one["after"]))

    @unittest.skipUnless(NODE, "node is not on the PATH")
    def test_the_answers_are_the_mock_ups_own(self):
        chance = random.Random(30)
        cases = [dict(zip(("line", "world", "last"), random_line(chance))) for _ in range(3000)]
        done = subprocess.run([NODE, "-e", ASK, str(RULES)], input=json.dumps(cases), capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        rings = 0
        for case, theirs in zip(cases, json.loads(done.stdout), strict=True):
            entries, around = case["line"], case["world"]
            ours = [[e["who"], line.words(why), stuck] for e, why, stuck in line.forecast(entries, around)]
            said = [[who, {"you put it next": "the owner put it next", "its session is not running: its place is kept":
                           "its place is kept"}.get(why, why), stuck] for who, why, stuck in theirs["order"]]
            self.assertEqual(ours, said, case)
            self.assertEqual(line.ring(case["last"], entries, around), theirs["ring"], case)
            self.assertEqual([line.waiters_on(e, entries, around) for e in entries], theirs["waiters"], case)
            rings += theirs["ring"] is not None
        self.assertGreater(rings, 100)


if __name__ == "__main__":
    unittest.main()
