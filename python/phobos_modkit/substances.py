"""Substances: where each figure of a substance came from, and an estimate for a molecule nobody has measured. Game-free.

A chemistry mod gives each substance a few figures (its heat of formation, its entropy, its heat capacity, its density) and works
everything else out from them. For a real compound they are read from a table. For one that does not exist, such as a game's own
medicine, they have to come from somewhere too, and a reader should be able to tell which: so every figure says one of three words.

- **measured**: read from a published measurement, which it cites.
- **estimated**: worked out by a named method from the molecule's structure, with the library and version that did it.
- **authored**: ours, and said so.

`check` holds a repository's substances to that, and works every estimated figure out again. `estimate` does the estimating:
Joback's and Benson's group methods, each of which adds up a share for every group of atoms in the molecule.

**The rule that matters most is coverage.** A group method knows only the groups in its table. Asked about a molecule with atoms it
has no group for, one implementation here (Joback's, in the thermo library) still answers with a confident figure built from the
atoms it did recognise: given a cage of thirteen borons and a carbon it matched the carbon alone. So a method gives a figure only
when its groups account for every atom, and otherwise says which atoms were left over.

The chemistry libraries are other people's (thermo and chemicals, RDKit, pgradd) and are not part of the kit: `substance_methods`
loads them when they are installed, and without them `check` still holds the three words and says what it could not work out.
A game's adapter (`games/<game>/substances.py`, its `read` and `paste`) finds the substances; this file never names a game.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re

CONFIG = Path("config") / "substances.json"
KINDS = ("measured", "estimated", "authored")
PHASES = ("gas", "liquid", "solid")
STANDARD_KELVIN = 298.15
# How far a figure worked out again may lie from the one written down, where the repository's table names no other: kJ/mol,
# J/(mol K), and a share of the heat capacity at each temperature tried.
TOLERANCE = {"formationKj": 0.05, "entropy": 0.05, "heat": 0.001}
HEAT_PROBES = (300.0, 500.0, 800.0)

# Abridged standard atomic weights, IUPAC Commission on Isotopic Abundances and Atomic Weights (2021), for a formula's weight.
WEIGHTS = {"H": 1.0080, "He": 4.0026, "Li": 6.94, "Be": 9.0122, "B": 10.81, "C": 12.011, "N": 14.007, "O": 15.999, "F": 18.998,
           "Na": 22.990, "Mg": 24.305, "Al": 26.982, "Si": 28.085, "P": 30.974, "S": 32.06, "Cl": 35.45, "Ar": 39.95,
           "K": 39.098, "Ca": 40.078, "Ti": 47.867, "V": 50.942, "Cr": 51.996, "Mn": 54.938, "Fe": 55.845, "Co": 58.933,
           "Ni": 58.693, "Cu": 63.546, "Zn": 65.38, "Br": 79.904, "Ag": 107.87, "Sn": 118.71, "I": 126.90, "Ba": 137.33,
           "Pt": 195.08, "Au": 196.97, "Hg": 200.59, "Pb": 207.2, "U": 238.03}

# One kind of atom of an element, where a formula names it ("[2H]2O"): its protons, its protons and neutrons together, grams a mole
# of the neutral atom, and its share of the element as nature has it. Only what the owner's mods use; add a line to name another.
# Weights: the Ame2026 atomic mass evaluation, Huang, Chakma, Wang, Kondev and Naimi, Chinese Physics C 50, 120003 (2026), by the
# Atomic Mass Data Center's file mass_1.mas26. Shares: NIST, Atomic Weights and Isotopic Compositions (version 4.1).
NUCLIDES = {"1H": (1, 1, 1.00782503191, 0.999885), "2H": (1, 2, 2.01410177784, 0.000115), "3H": (1, 3, 3.01604928140, 0.0),
            "3He": (2, 3, 3.01602932199, 0.00000134), "4He": (2, 4, 4.00260325465, 0.99999866),
            "6Li": (3, 6, 6.01512288740, 0.0759), "7Li": (3, 7, 7.01600343429, 0.9241),
            "10B": (5, 10, 10.012936861, 0.199), "11B": (5, 11, 11.009305166, 0.801),
            "12C": (6, 12, 12.0, 0.9893), "13C": (6, 13, 13.00335483522, 0.0107), "14C": (6, 14, 14.00324198852, 0.0),
            "14N": (7, 14, 14.00307400414, 0.99636), "15N": (7, 15, 15.00010889826, 0.00364), "16O": (8, 16, 15.99491461902, 0.99757)}

# Standard entropies of the elements for each mole of atoms, J/(mol K) at 298.15 K and 1 bar: CODATA Key Values for Thermodynamics
# (Cox, Wagman and Medvedev, 1989). They turn a method's free energy of formation into an entropy.
ELEMENT_ENTROPY = {"H": 130.680 / 2, "C": 5.74, "N": 191.609 / 2, "O": 205.152 / 2, "F": 202.791 / 2, "S": 32.054,
                   "Cl": 223.081 / 2, "Br": 152.21 / 2, "I": 116.14 / 2}


class SubstanceError(ValueError):
    """A table, a formula or a request that cannot be used; the words say why."""


class NotCovered(Exception):
    """A method that cannot answer for this molecule; the words say what it could not account for."""


# --- formulas ---------------------------------------------------------------------------------------------------------------

def parse_formula(formula: str) -> dict[str, int]:
    """A formula's atoms, read as chemists write it: "NH3", "Ca(OH)2", "CO(NH2)2". Any element symbol is taken; brackets nest.

    A square bracket names one kind of atom: "[2H]2O" is heavy water. It is counted as its own kind, "2H", apart from the
    element's natural mix, since no chemistry turns one into the other. The kinds known are `NUCLIDES`.
    """
    stack: list[dict[str, int]] = [{}]
    i = 0
    while i < len(formula):
        c = formula[i]
        if c == "(":
            stack.append({})
            i += 1
            continue
        if c == ")":
            if len(stack) < 2:
                raise SubstanceError(f"a bracket closes that was never opened in {formula}")
            group = stack.pop()
            i += 1
        elif c == "[":
            end = formula.find("]", i)
            if end < 0:
                raise SubstanceError(f"a square bracket is never closed in {formula}")
            nuclide = formula[i + 1:end]
            if nuclide not in NUCLIDES:
                raise SubstanceError(f"no nuclide called [{nuclide}] is known, in {formula} (known: {', '.join(NUCLIDES)})")
            group = {nuclide: 1}
            i = end + 1
        elif c.isascii() and c.isupper():
            end = i + 1
            while end < len(formula) and formula[end].isascii() and formula[end].islower():
                end += 1
            group = {formula[i:end]: 1}
            i = end
        else:
            raise SubstanceError(f"{c!r} cannot be read in {formula}")
        digits = i
        while digits < len(formula) and formula[digits].isascii() and formula[digits].isdigit():
            digits += 1
        count = int(formula[i:digits]) if digits > i else 1
        i = digits
        for element, n in group.items():
            stack[-1][element] = stack[-1].get(element, 0) + n * count
    if len(stack) != 1:
        raise SubstanceError(f"a bracket is never closed in {formula}")
    if not stack[0]:
        raise SubstanceError("the formula is empty")
    return stack[0]


def named(atom: str) -> bool:
    """Whether a formula named this atom's nuclide ("2H"), rather than the element as nature mixes it ("H")."""
    return atom[0].isdigit()


def hill(atoms: dict[str, int]) -> str:
    """The atoms in Hill order (carbon, hydrogen, then by letter), as a formula."""
    order = [e for e in ("C", "H") if e in atoms] if "C" in atoms else []
    order += sorted((e for e in atoms if e not in order), key=lambda e: (e.lstrip("0123456789"), len(e), e))
    return "".join((f"[{e}]" if named(e) else e) + (str(atoms[e]) if atoms[e] != 1 else "") for e in order)


def weight(atoms: dict[str, int]) -> float | None:
    """Grams a mole, or None where an element is not in the kit's table."""
    if any(e not in WEIGHTS and e not in NUCLIDES for e in atoms):
        return None
    return sum((NUCLIDES[e][2] if e in NUCLIDES else WEIGHTS[e]) * n for e, n in atoms.items())


# --- what a game's adapter reads ----------------------------------------------------------------------------------------------

@dataclass
class Source:
    """Where one figure came from."""
    kind: str = ""        # "measured", "estimated" or "authored"; anything else is a problem
    text: str = ""        # the citation, or how it was placed
    method: str = ""      # for an estimate: "Joback", "Benson"
    library: str = ""     # for an estimate: "thermo 0.6.1"


@dataclass
class Entry:
    """One substance as a repository writes it."""
    name: str
    file: str = ""
    formula: str = ""
    phase: str = "gas"
    invented: bool = False
    structure: str = ""                                  # SMILES, where it can be written
    figures: dict = field(default_factory=dict)          # formation (kJ/mol), entropy (J/(mol K)), heat ([ranges]), density...
    sources: dict[str, Source] = field(default_factory=dict)
    overall: str = ""                                    # one line for every figure, as older substances have


@dataclass
class Reading:
    entries: list[Entry]
    notes: list[str] = field(default_factory=list)
    # The figures a substance of this game must write when it is invented (for a liquid or a solid, the last too).
    needed: tuple[str, ...] = ("formation", "entropy", "heat")
    needed_condensed: tuple[str, ...] = ("density",)


# --- methods ------------------------------------------------------------------------------------------------------------------

@dataclass
class Estimate:
    """What one method makes of one molecule, as an ideal gas at 298.15 K."""
    method: str
    library: str
    formation_kj: float
    entropy: float | None = None
    heat: dict | None = None             # {"from", "to", "a", "b", "c", "d", "e"}: A + Bt + Ct² + Dt³ + E/t², t in thousands of K
    boiling_k: float | None = None
    melting_k: float | None = None
    vaporisation_kj: float | None = None  # at the boiling point
    fusion_kj: float | None = None
    groups: dict[str, int] = field(default_factory=dict)
    citation: str = ""
    notes: list[str] = field(default_factory=list)


@dataclass
class Molecule:
    """A structure as the molecule reader took it."""
    smiles: str
    atoms: dict[str, int]
    heavy: int
    key: str = ""       # an InChIKey, where the reader gives one


@dataclass
class Measured:
    """One published value a library holds for a molecule."""
    figure: str         # "formation" or "entropy"
    phase: str
    value: float
    source: str         # the library's own name for where it is from
    caution: str = ""   # why it may not be used as it stands


@dataclass
class Tools:
    """The chemistry the kit could load on this machine. Every member may be missing; `missing` says why."""
    read: object = None                 # smiles -> Molecule, or raises SubstanceError
    methods: dict = field(default_factory=dict)      # lower-case name -> a method with .name, .library, .estimate(smiles)
    measured: object = None             # molecule -> (list[Measured], library's formula or "", library's weight or None)
    versions: dict[str, str] = field(default_factory=dict)
    missing: list[str] = field(default_factory=list)


def heat_capacity(heat: dict, kelvin: float) -> float:
    t = min(max(kelvin, heat["from"]), heat["to"]) / 1000.0
    return heat["a"] + heat.get("b", 0) * t + heat.get("c", 0) * t * t + heat.get("d", 0) * t ** 3 + heat.get("e", 0) / (t * t)


def entropy_from_free_energy(formation_kj: float, free_energy_kj: float, atoms: dict[str, int]) -> float | None:
    """A standard entropy from a formation enthalpy and free energy, through the elements' own entropies; None for an element
    the table lacks."""
    if any(e not in ELEMENT_ENTROPY for e in atoms):
        return None
    of_formation = (formation_kj - free_energy_kj) * 1000.0 / STANDARD_KELVIN
    return of_formation + sum(ELEMENT_ENTROPY[e] * n for e, n in atoms.items())


def condensed(estimate: Estimate, phase: str, boiling: Estimate | None) -> tuple[Estimate | None, str]:
    """The estimate carried from the gas to a liquid or a solid by a method's own heats of boiling and melting, or None and why.

    A group method answers for the ideal gas. A liquid lies below it by its heat of boiling and a solid by its heat of melting
    too, which only Joback's method estimates here, at the boiling and melting points and not at 25 °C: a rough step, said as one.
    Heat capacity is not carried: no method here gives a liquid's or a solid's.
    """
    if phase == "gas":
        return estimate, ""
    b = boiling
    if b is None or b.vaporisation_kj is None or not b.boiling_k:
        return None, "no method here gave a heat of boiling to carry the gas's figures to a liquid"
    formation = estimate.formation_kj - b.vaporisation_kj
    entropy = None if estimate.entropy is None else estimate.entropy - b.vaporisation_kj * 1000.0 / b.boiling_k
    how = f"less {b.method}'s heat of boiling ({b.vaporisation_kj:.1f} kJ/mol at {b.boiling_k:.0f} K)"
    if phase == "solid":
        if b.fusion_kj is None or not b.melting_k:
            return None, "no method here gave a heat of melting to carry the gas's figures to a solid"
        formation -= b.fusion_kj
        entropy = None if entropy is None else entropy - b.fusion_kj * 1000.0 / b.melting_k
        how += f" and of melting ({b.fusion_kj:.1f} kJ/mol at {b.melting_k:.0f} K)"
    made = Estimate(estimate.method, estimate.library, formation, entropy, None, b.boiling_k, b.melting_k, b.vaporisation_kj,
                    b.fusion_kj, estimate.groups, estimate.citation, estimate.notes + [f"The gas's figures, {how}."])
    return made, ""


def run_method(tools: Tools, name: str, smiles: str) -> Estimate:
    """One method's estimate, or NotCovered: no such method on this machine, atoms it has no group for, or a nuclide named."""
    method = tools.methods.get(name.strip().lower())
    if method is None:
        known = ", ".join(sorted(m.name for m in tools.methods.values())) or "none"
        raise NotCovered(f"no method called {name} is loaded here (loaded: {known})")
    nuclides = [atom for atom in tools.read(smiles).atoms if named(atom)] if tools.read is not None else []
    if nuclides:
        raise NotCovered(f"no group method tells one kind of an element's atoms from another, and it names {', '.join(nuclides)}")
    return method.estimate(smiles)


# --- the table and the check ---------------------------------------------------------------------------------------------------

def load_table(root: Path, path: Path | None = None) -> dict:
    path = path or root / CONFIG
    try:
        table = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SubstanceError(f"no table at {path}: a repository's config/substances.json names its game (docs/substance-estimate.md)")
    except json.JSONDecodeError as fault:
        raise SubstanceError(f"{path} is not JSON: {fault}")
    if not isinstance(table, dict) or not isinstance(table.get("game"), str):
        raise SubstanceError(f"{path} must be an object that names its \"game\"")
    tolerance = table.get("tolerance", {})
    if not isinstance(tolerance, dict) or any(k not in TOLERANCE or not isinstance(v, (int, float)) or v < 0
                                              for k, v in tolerance.items()):
        raise SubstanceError(f"{path}: \"tolerance\" may hold only {', '.join(TOLERANCE)}, each a number that is not negative")
    return table


def tolerance(table: dict) -> dict[str, float]:
    return {**TOLERANCE, **table.get("tolerance", {})}


def _library_name(text: str) -> tuple[str, tuple[int, ...]]:
    """("thermo", (0, 6, 1)) of "thermo 0.6.1"."""
    found = re.match(r"\s*([A-Za-z][\w.-]*)\s+v?(\d+(?:\.\d+)*)", text)
    if not found:
        return text.strip().lower(), ()
    return found.group(1).lower(), tuple(int(p) for p in found.group(2).split("."))


@dataclass
class Checked:
    entry: Entry
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class Judgement:
    rows: list[Checked]
    notes: list[str] = field(default_factory=list)

    @property
    def problems(self) -> list[tuple[Entry, str]]:
        return [(r.entry, p) for r in self.rows for p in r.problems]

    def count(self, kind: str) -> int:
        return sum(1 for r in self.rows for s in r.entry.sources.values() if s.kind == kind)


def _carried(entry: Entry) -> list[str]:
    return [f for f, v in entry.figures.items() if v not in (None, [], "")]


def _check_words(row: Checked, reading: Reading, every: bool):
    entry = row.entry
    for figure, source in entry.sources.items():
        if source.kind not in KINDS:
            row.problems.append(f"{figure}: its source's kind is {source.kind or 'not written'}, which is none of {', '.join(KINDS)}")
        elif source.kind == "measured" and not source.text.strip():
            row.problems.append(f"{figure}: says measured and cites nothing")
        elif source.kind == "estimated" and not (source.method.strip() and source.library.strip()):
            row.problems.append(f"{figure}: says estimated and does not name its method and the library that worked it out")
        if figure not in entry.figures:
            row.problems.append(f"{figure}: has a source and no figure")
    if entry.invented:
        needed = list(reading.needed) + (list(reading.needed_condensed) if entry.phase != "gas" else [])
        for figure in needed:
            if entry.figures.get(figure) in (None, [], ""):
                row.problems.append(f"{figure}: an invented substance must write it, and it is not written")
    if entry.invented or every:
        for figure in _carried(entry):
            if figure not in entry.sources:
                row.problems.append(f"{figure}: no source of its own" + (" (an invented substance's every figure says where it came from)"
                                                                           if entry.invented else ""))
    elif not entry.sources and not entry.overall.strip():
        row.problems.append("does not say where its figures come from")


def _rework(row: Checked, tools: Tools, allowed: dict[str, float]):
    """Works every estimated figure of one substance out again: coverage first, then agreement."""
    entry = row.entry
    estimated = {f: s for f, s in entry.sources.items() if s.kind == "estimated" and s.method.strip() and f in entry.figures}
    if not estimated:
        return
    if not entry.structure.strip():
        row.problems.append("says a figure is estimated and gives no structure to work it out from")
        return
    if tools.read is None:
        row.notes.append("its estimated figures were not worked out again: " + "; ".join(tools.missing))
        return
    try:
        molecule = tools.read(entry.structure)
        atoms = parse_formula(entry.formula)
    except SubstanceError as fault:
        row.problems.append(str(fault))
        return
    if molecule.atoms != atoms:
        row.problems.append(f"its structure is {hill(molecule.atoms)}, and its formula says {hill(atoms)}")
        return
    done: dict[str, Estimate | None] = {}
    for figure, source in estimated.items():
        name = source.method.strip().lower()
        if name not in tools.methods:
            row.notes.append(f"{figure}: not worked out again, as {source.method} is not loaded here")
            continue
        if name not in done:
            try:
                done[name] = _for_phase(tools, name, entry)
            except NotCovered as fault:
                done[name] = None
                row.problems.append(f"says it is estimated by {source.method}, which cannot answer for this molecule: {fault}")
        made = done[name]
        if made is None:
            continue
        wrote, now = _library_name(source.library), _library_name(made.library)
        if wrote[0] == now[0] and wrote[1] and now[1] and now[1] != wrote[1]:
            row.notes.append(f"{figure}: written with {source.library}; worked out again with {made.library}")
        _compare(row, figure, entry.figures[figure], made, allowed)


def _for_phase(tools: Tools, name: str, entry: Entry) -> Estimate:
    gas = run_method(tools, name, entry.structure)
    if entry.phase == "gas":
        return gas
    boiling = gas if gas.vaporisation_kj is not None else None
    if boiling is None:
        for other in tools.methods:
            try:
                tried = run_method(tools, other, entry.structure)
            except NotCovered:
                continue
            if tried.vaporisation_kj is not None:
                boiling = tried
                break
    made, why = condensed(gas, entry.phase, boiling)
    if made is None:
        raise NotCovered(why)
    return made


def _compare(row: Checked, figure: str, written, made: Estimate, allowed: dict[str, float]):
    if figure == "formation":
        if abs(float(written) - made.formation_kj) > allowed["formationKj"]:
            row.problems.append(f"formation: written {float(written):g} kJ/mol; {made.method} gives {made.formation_kj:.2f}")
    elif figure == "entropy":
        if made.entropy is None:
            row.problems.append(f"entropy: says it is estimated by {made.method}, which gives no entropy for this molecule")
        elif abs(float(written) - made.entropy) > allowed["entropy"]:
            row.problems.append(f"entropy: written {float(written):g} J/(mol K); {made.method} gives {made.entropy:.2f}")
    elif figure == "heat":
        if made.heat is None:
            row.problems.append(f"heat: says it is estimated by {made.method}, which gives no heat capacity for this phase")
            return
        for kelvin in HEAT_PROBES:
            ours = next((heat_capacity(r, kelvin) for r in written if r["from"] <= kelvin <= r["to"]), None)
            if ours is None:
                continue
            theirs = heat_capacity(made.heat, kelvin)
            if abs(ours - theirs) > allowed["heat"] * max(abs(theirs), 1.0):
                row.problems.append(f"heat: at {kelvin:g} K written {ours:.2f} J/(mol K); {made.method} gives {theirs:.2f}")
                break
    else:
        row.problems.append(f"{figure}: says it is estimated, and no method here estimates it")


def judge(reading: Reading, table: dict, tools: Tools) -> Judgement:
    """Every substance against the three words; every estimated figure worked out again where the libraries are loaded."""
    allowed = tolerance(table)
    every = bool(table.get("everySubstance"))
    rows = []
    seen: set[str] = set()
    for entry in sorted(reading.entries, key=lambda e: e.name):
        row = Checked(entry)
        if entry.name in seen:
            row.problems.append("is written twice")
        seen.add(entry.name)
        try:
            parse_formula(entry.formula)
        except SubstanceError as fault:
            row.problems.append(str(fault))
        _check_words(row, reading, every)
        if not row.problems:
            _rework(row, tools, allowed)
        rows.append(row)
    return Judgement(rows, list(reading.notes))
