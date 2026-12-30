"""Substances: the three words for where a figure came from, coverage before any estimate, and an estimate worked out again.

The chemistry libraries are not installed where the kit is tested, so the molecule reader and both methods are stand-ins written
here: a "structure" is its own formula, and a method has groups for some elements only. The last class runs the real libraries,
and only where PHOBOS_CHEMISTRY_LIBRARIES is set (they are other people's, and warn as they load)."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (puts the package on the path)
from phobos_modkit import substance_estimate_cli, substances
from phobos_modkit.games.rimworld import substances as rimworld
from phobos_modkit.substances import Estimate, Molecule, NotCovered, Source

CLASS = "My.SubstanceDef"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def read_stand_in(smiles):
    """A stand-in reader: the "structure" is the formula itself."""
    atoms = substances.parse_formula(smiles)
    return Molecule(smiles, atoms, sum(n for e, n in atoms.items() if e != "H"), "KEY-" + smiles)


class StandIn:
    """A group method that knows some elements only: 10 kJ/mol and 5 J/(mol K) for each atom that is not hydrogen."""

    def __init__(self, name, knows, library, boils=True):
        self.name, self.knows, self.library, self.boils = name, set(knows), library, boils

    def estimate(self, smiles):
        molecule = read_stand_in(smiles)
        left = sorted(e for e in molecule.atoms if e not in self.knows)
        if left:
            raise NotCovered(f"no group for {', '.join(left)}")
        heat = {"from": 273.0, "to": 1000.0, "a": 20.0 * molecule.heavy, "b": 10.0, "c": 0.0, "d": 0.0, "e": 0.0}
        return Estimate(self.name, self.library, -10.0 * molecule.heavy, 5.0 * molecule.heavy, heat,
                        boiling_k=400.0 if self.boils else None, melting_k=200.0 if self.boils else None,
                        vaporisation_kj=40.0 if self.boils else None, fusion_kj=10.0 if self.boils else None,
                        groups={e: n for e, n in molecule.atoms.items() if e != "H"}, citation="a stand-in")


def stand_ins(library="standin 1.0.0"):
    return substances.Tools(read=read_stand_in,
                            methods={"joback": StandIn("Joback", "CHNO", library), "benson": StandIn("Benson", "CHO", "other 2.0", boils=False)},
                            measured=lambda molecule: ([substances.Measured("formation", "gas", -25.0, "a table"),
                                                        substances.Measured("formation", "gas", -99.0, "a doubtful table", "doubtful")]
                                                       if molecule.smiles == "C2H6O" else [], "B10" if molecule.smiles == "B10H14" else "", None),
                            versions={"standin": "1.0.0"})


def substance(name, formula, phase="Gas", figures="", sources="", extra=""):
    return (f"<{CLASS}><defName>{name}</defName>{extra}<figures><formula>{formula}</formula><phase>{phase}</phase>{figures}"
            f"<heat><li><from>273</from><to>1000</to><a>60</a><b>10</b></li></heat></figures>{sources}</{CLASS}>")


def sourced(**kinds):
    inner = ""
    for figure, (kind, rest) in kinds.items():
        inner += f"<{figure}><kind>{kind}</kind>{rest}</{figure}>"
    return f"<sources>{inner}</sources>"


CITED = "<source>A table, 1989</source>"
BY_JOBACK = "<source>stand-in</source><method>Joback</method><library>standin 1.0.0</library>"


class Formulas(unittest.TestCase):
    def test_formulas_read_as_chemists_write_them(self):
        self.assertEqual(substances.parse_formula("CO(NH2)2"), {"C": 1, "O": 1, "N": 2, "H": 4})
        self.assertEqual(substances.parse_formula("C2B10H12"), {"C": 2, "B": 10, "H": 12})
        self.assertEqual(substances.hill({"H": 12, "B": 10, "C": 2}), "C2H12B10")
        self.assertAlmostEqual(substances.weight(substances.parse_formula("C2B10H12")), 144.218, places=2)
        for bad in ("", "C2)", "(C2", "c2"):
            with self.assertRaises(substances.SubstanceError):
                substances.parse_formula(bad)

    def test_a_square_bracket_names_one_kind_of_atom(self):
        heavy = substances.parse_formula("[2H]2O")
        self.assertEqual(heavy, {"2H": 2, "O": 1})
        self.assertAlmostEqual(substances.weight(heavy), 20.027, places=3)
        self.assertEqual(substances.hill({"O": 1, "2H": 1, "H": 1}), "H[2H]O")
        self.assertEqual(substances.hill(substances.parse_formula("[14C]O2")), "[14C]O2")
        for bad in ("[2H", "[5H]2O", "[n]", "[H]2O", "2HO"):
            with self.assertRaises(substances.SubstanceError):
                substances.parse_formula(bad)

    def test_the_nuclides_are_the_elements_the_weights_say(self):
        # Each element whose natural kinds are all here comes out at its standard weight, by the shares nature mixes them in.
        for element in ("H", "He", "Li", "B", "C", "N"):
            kinds = [n for name, n in substances.NUCLIDES.items() if name.lstrip("0123456789") == element]
            self.assertAlmostEqual(sum(n[3] for n in kinds), 1, places=6)
            self.assertAlmostEqual(sum(n[2] * n[3] for n in kinds), substances.WEIGHTS[element], delta=0.002)
        for name, (protons, nucleons, weight, _) in substances.NUCLIDES.items():
            self.assertEqual(name, f"{nucleons}{name.lstrip('0123456789')}")
            self.assertLess(protons, nucleons + 1)
            self.assertAlmostEqual(weight, nucleons, delta=0.02)

    def test_no_group_method_answers_for_a_named_nuclide(self):
        with self.assertRaisesRegex(NotCovered, "it names 2H"):
            substances.run_method(stand_ins(), "Joback", "C2H5[2H]O")

    def test_an_entropy_follows_from_a_free_energy(self):
        # Ethanol by Joback's own figures: -236.84 and -170.86 kJ/mol give about 285 J/(mol K); the measured value is 281.6.
        found = substances.entropy_from_free_energy(-236.84, -170.86, {"C": 2, "H": 6, "O": 1})
        self.assertAlmostEqual(found, 284.8, delta=0.5)
        self.assertIsNone(substances.entropy_from_free_energy(0, 0, {"B": 1}))


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.table = {"game": "rimworld", "defClass": CLASS}

    def judge(self, *defs, tools=None, **table):
        write(self.repo / "mods/A/Defs/Substances.xml", "<Defs>" + "".join(defs) + "</Defs>")
        write(self.repo / "mods/A/About/About.xml", f"<Defs>{substance('Ignored', 'H2')}</Defs>")
        table = {**self.table, **table}
        judged = substances.judge(rimworld.read(self.repo, table), table, tools or stand_ins())
        return {r.entry.name: r for r in judged.rows}

    def test_a_substance_with_every_word_passes(self):
        rows = self.judge(substance("Water", "H2O", "Liquid", "<formationKj>-285.83</formationKj><entropy>69.95</entropy><density>1</density>",
                                    sourced(formation=("Measured", CITED), entropy=("Measured", CITED), heat=("Authored", ""),
                                            density=("Authored", "<source>round</source>"))), everySubstance=True)
        self.assertEqual(rows["Water"].problems, [])
        self.assertNotIn("Ignored", rows)   # only Defs folders are read

    def test_an_older_substance_may_keep_one_line_unless_every_substance_is_held(self):
        old = substance("Old", "N2", figures="<entropy>191.6</entropy>", extra="<source>CODATA</source>")
        self.assertEqual(self.judge(old)["Old"].problems, [])
        self.assertTrue(any("no source of its own" in p for p in self.judge(old, everySubstance=True)["Old"].problems))
        self.assertIn("does not say where its figures come from", self.judge(substance("Bare", "N2"))["Bare"].problems[0])

    def test_the_three_words_are_the_only_words(self):
        rows = self.judge(
            substance("Guessed", "CO2", figures="<formationKj>-1</formationKj>", sources=sourced(formation=("Guessed", CITED), heat=("Authored", ""))),
            substance("Uncited", "CO2", figures="<formationKj>-1</formationKj>", sources=sourced(formation=("Measured", ""), heat=("Authored", ""))),
            substance("Unnamed", "CO2", figures="<formationKj>-1</formationKj>",
                      sources=sourced(formation=("Estimated", "<method>Joback</method>"), heat=("Authored", ""))),
            substance("Orphan", "CO2", sources=sourced(density=("Authored", ""), heat=("Authored", ""))))
        self.assertIn("none of measured, estimated, authored", rows["Guessed"].problems[0])
        self.assertIn("says measured and cites nothing", rows["Uncited"].problems[0])
        self.assertIn("does not name its method and the library", rows["Unnamed"].problems[0])
        self.assertIn("has a source and no figure", rows["Orphan"].problems[0])

    def test_an_invented_substance_writes_every_figure_and_a_word_for_each(self):
        rows = self.judge(substance("Thin", "C2B10H12", "Solid", "<formationKj>-200</formationKj>", sourced(formation=("Authored", "")),
                                    "<invented>true</invented>"))
        said = " | ".join(rows["Thin"].problems)
        for wanted in ("entropy: an invented substance must write it", "density: an invented substance must write it",
                       "heat: no source of its own"):
            self.assertIn(wanted, said)

    def test_coverage_comes_first_whatever_the_number(self):
        # The fault this check exists for: a boron cage "estimated by Joback", whose groups know no boron.
        cage = substance("Cage", "C2B10H12", figures="<formationKj>76.96</formationKj><entropy>60</entropy>",
                         sources=sourced(formation=("Estimated", BY_JOBACK), entropy=("Authored", ""), heat=("Authored", "")),
                         extra="<invented>true</invented><structure>C2B10H12</structure>")
        problems = self.judge(cage)["Cage"].problems
        self.assertEqual(len(problems), 1)
        self.assertIn("estimated by Joback, which cannot answer for this molecule: no group for B", problems[0])

    def test_an_estimate_is_worked_out_again(self):
        def ethanol(formation, entropy="15", a="60", library="standin 1.0.0", structure="C2H6O"):
            by = f"<source>s</source><method>Joback</method><library>{library}</library>"
            return substance("Ethanol", "C2H6O", figures=f"<formationKj>{formation}</formationKj><entropy>{entropy}</entropy>",
                             sources=sourced(formation=("Estimated", by), entropy=("Estimated", by), heat=("Estimated", by)),
                             extra=f"<invented>true</invented><structure>{structure}</structure>").replace("<a>60</a>", f"<a>{a}</a>")
        self.assertEqual(self.judge(ethanol("-30"))["Ethanol"].problems, [])
        self.assertEqual(self.judge(ethanol("-30.04"))["Ethanol"].problems, [])                 # within 0.05 kJ/mol
        self.assertIn("formation: written -31 kJ/mol; Joback gives -30.00", self.judge(ethanol("-31"))["Ethanol"].problems)
        self.assertEqual(self.judge(ethanol("-31"), tolerance={"formationKj": 2})["Ethanol"].problems, [])
        self.assertIn("entropy: written 16", self.judge(ethanol("-30", entropy="16"))["Ethanol"].problems[0])
        self.assertIn("heat: at 300 K written 68.00", self.judge(ethanol("-30", a="65"))["Ethanol"].problems[0])
        self.assertIn("its structure is CH4O, and its formula says C2H6O", self.judge(ethanol("-30", structure="CH4O"))["Ethanol"].problems[0])
        self.assertIn("gives no structure", self.judge(ethanol("-30", structure=""))["Ethanol"].problems[0])
        # A newer library is said, never failed.
        newer = self.judge(ethanol("-30", library="standin 0.9.0"))["Ethanol"]
        self.assertEqual(newer.problems, [])
        self.assertIn("written with standin 0.9.0; worked out again with standin 1.0.0", newer.notes[0])

    def test_a_liquid_lies_below_the_gas_by_the_heat_of_boiling(self):
        by = BY_JOBACK
        liquid = substance("Liquid", "C2H6O", "Liquid", "<formationKj>-70</formationKj><entropy>-85</entropy><density>0.8</density>",
                           sourced(formation=("Estimated", by), entropy=("Estimated", by), heat=("Authored", ""), density=("Authored", "")),
                           "<invented>true</invented><structure>C2H6O</structure>")
        self.assertEqual(self.judge(liquid)["Liquid"].problems, [])   # -30 - 40; 15 - 40000/400
        benson = liquid.replace("<method>Joback</method>", "<method>Benson</method>")
        self.assertEqual(self.judge(benson)["Liquid"].problems, [])   # Benson's gas, carried by Joback's heat of boiling
        asked_heat = liquid.replace("<heat><kind>Authored</kind>", f"<heat><kind>Estimated</kind>{by}")
        self.assertIn("gives no heat capacity for this phase", self.judge(asked_heat)["Liquid"].problems[0])

    def test_without_the_libraries_it_says_so_and_passes(self):
        ethanol = substance("Ethanol", "C2H6O", figures="<formationKj>-999</formationKj><entropy>15</entropy>",
                            sources=sourced(formation=("Estimated", BY_JOBACK), entropy=("Authored", ""), heat=("Authored", "")),
                            extra="<structure>C2H6O</structure>")
        row = self.judge(ethanol, tools=substances.Tools(missing=["RDKit is not installed"]))["Ethanol"]
        self.assertEqual(row.problems, [])
        self.assertIn("not worked out again: RDKit is not installed", row.notes[0])
        # A method that is not loaded is said too.
        row = self.judge(ethanol.replace("Joback", "Nobody"))["Ethanol"]
        self.assertEqual(row.problems, [])
        self.assertIn("Nobody is not loaded here", row.notes[0])

    def test_tables_that_cannot_be_used(self):
        for table in ({"defClass": CLASS}, {"game": "rimworld", "tolerance": {"other": 1}}, {"game": "rimworld", "tolerance": {"heat": -1}}):
            write(self.repo / "config/substances.json", json.dumps(table))
            with self.assertRaises(substances.SubstanceError):
                substances.load_table(self.repo)
        with self.assertRaises(substances.SubstanceError):
            rimworld.read(self.repo, {"game": "rimworld"})


class Command(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        write(self.repo / "config/substances.json", json.dumps({"game": "rimworld", "defClass": CLASS, "description": "Ours."}))

    def run_report(self, *argv):
        out = io.StringIO()
        code = substance_estimate_cli.main(list(argv) + ["--json"], out=out, tools=stand_ins())
        return code, json.loads(out.getvalue())

    def test_check_and_list(self):
        write(self.repo / "mods/A/Defs/S.xml", "<Defs>" + substance("Bare", "N2") + "</Defs>")
        code, answer = self.run_report("check", "--root", str(self.repo))
        self.assertEqual((code, answer["data"]["waiting"]), (1, 1))
        write(self.repo / "mods/A/Defs/S.xml", "<Defs>" + substance("Old", "N2", extra="<source>CODATA</source>") + "</Defs>")
        code, answer = self.run_report("list", "--root", str(self.repo))
        self.assertEqual((code, answer["data"]["waiting"]), (0, 0))
        self.assertEqual(answer["data"]["substances"][0]["overall"], "CODATA")

    def test_a_game_with_no_adapter_and_a_missing_table_fail_in_words(self):
        write(self.repo / "config/substances.json", json.dumps({"game": "nosuchgame"}))
        code, answer = self.run_report("check", "--root", str(self.repo))
        self.assertEqual(code, 1)
        self.assertIn("no substances adapter", answer["data"]["error"])
        (self.repo / "config/substances.json").unlink()
        self.assertIn("no table at", self.run_report("check", "--root", str(self.repo))[1]["data"]["error"])

    def test_estimate_puts_published_values_first_and_refuses_what_is_not_covered(self):
        code, answer = self.run_report("estimate", "--smiles", "C2H6O", "--relative", "C2H6O", "--game", "rimworld")
        data = answer["data"]
        self.assertEqual(code, 0)
        self.assertEqual(data["measured"][0]["value"], -25.0)
        self.assertEqual(sorted(data["methods"]), ["Benson", "Joback"])
        self.assertEqual({(r["method"], r["miss"]) for r in data["relatives"]}, {("Joback", -5.0), ("Benson", -5.0)})  # against the value with no caution
        text = json.dumps(answer)
        self.assertIn("<formationKj>-30.00</formationKj>", text)
        self.assertIn("<library>standin 1.0.0</library>", text)
        # Nitrogen: Benson's stand-in has no group for it. Boron: nobody has.
        self.assertEqual(sorted(self.run_report("estimate", "--smiles", "CH5N")[1]["data"]["refused"]), ["Benson"])
        code, answer = self.run_report("estimate", "--smiles", "B10H14")
        self.assertEqual((code, answer["data"]["methods"]), (0, {}))
        self.assertIn("No method here can answer for this molecule", json.dumps(answer))
        self.assertIn("The library's formula for it is B10, which is not ours", json.dumps(answer))

    def test_estimate_holds_the_structure_to_the_formula_given(self):
        code, answer = self.run_report("estimate", "--smiles", "C2H6O", "--formula", "C2H6")
        self.assertEqual(code, 1)
        self.assertIn("the formula given says C2H6", answer["data"]["error"])

    def test_paste_writes_a_def(self):
        text = rimworld.paste("liquid", {"formation": (-1.234, Source("estimated", "a & b", "Joback", "thermo 0.6.1")),
                                         "heat": ({"from": 273.0, "to": 1000.0, "a": 6.5, "b": 227.8, "c": 0.0, "d": 0.0, "e": 0.0},
                                                  Source("authored", "ours"))})
        self.assertIn("<phase>Liquid</phase>", text)
        self.assertIn("<formationKj>-1.23</formationKj>", text)
        self.assertIn("<li><from>273</from><to>1000</to><a>6.5</a><b>227.8</b></li>", text)
        self.assertIn("<formation><kind>Estimated</kind><source>a &amp; b</source><method>Joback</method><library>thermo 0.6.1</library></formation>", text)
        self.assertIn("<heat><kind>Authored</kind><source>ours</source></heat>", text)


@unittest.skipUnless(os.environ.get("PHOBOS_CHEMISTRY_LIBRARIES"), "the chemistry libraries are other people's: set PHOBOS_CHEMISTRY_LIBRARIES to run them")
class RealLibraries(unittest.TestCase):
    """What the real libraries did on 30 Dec 2026 (thermo 0.6.1, chemicals 1.5.2, RDKit 2026.09.3, pgradd 2.9.14)."""

    @classmethod
    def setUpClass(cls):
        from phobos_modkit import substance_methods
        cls.tools = substance_methods.load()

    def test_both_methods_answer_for_ethanol_near_the_measured_value(self):
        for name in ("joback", "benson"):
            made = substances.run_method(self.tools, name, "CCO")
            self.assertAlmostEqual(made.formation_kj, -234.6, delta=4)
            self.assertAlmostEqual(made.entropy, 281.6, delta=10)
            self.assertAlmostEqual(substances.heat_capacity(made.heat, 300), 65.6, delta=3)

    def test_neither_method_answers_for_a_boron_cage(self):
        for name in ("joback", "benson"):
            with self.assertRaises(NotCovered):
                substances.run_method(self.tools, name, "C1BBBBBBBBBBBBB1")

    def test_the_reader_tells_a_named_nuclide_from_its_element(self):
        self.assertEqual(self.tools.read("[2H]O[2H]").atoms, {"2H": 2, "O": 1})
        self.assertEqual(self.tools.read("O").atoms, {"H": 2, "O": 1})

    def test_an_estimate_under_another_name_is_not_a_published_value(self):
        found, formula, _ = self.tools.measured(self.tools.read("NC12CC3CC(CC(C3)C1)C2"))   # 1-aminoadamantane: only Joback's
        self.assertEqual([m for m in found if m.figure == "formation" and m.phase == "gas"], [])
        self.assertEqual(substances.parse_formula(formula), {"C": 10, "H": 17, "N": 1})


if __name__ == "__main__":
    unittest.main()
