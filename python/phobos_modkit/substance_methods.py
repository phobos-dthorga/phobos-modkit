"""The chemistry libraries `substance-estimate` uses, loaded where they are installed. None is part of the kit.

- **RDKit** reads a structure written as SMILES.
- **thermo** (Caleb Bell and contributors) has Joback's method; **chemicals**, by the same authors, holds published values.
- **pgradd** (the Vlachos group, University of Delaware) has Benson's group additivity. Work using its figures cites Wittreich
  and Vlachos, "Python Group Additivity (pGrAdd) software for estimating species thermochemical properties", Computer Physics
  Communications 273 (2022) 108277.

`load()` returns what it could bring in, and for each library it could not, the words to say. Nothing else in the kit imports
them, and the kit's own tests use stand-ins, so the kit runs and is tested without any of them.

Three things learnt by running them, which this file guards against (docs/substance-estimate.md):

- thermo's Joback returns figures for a molecule whose atoms its groups do not all cover; its own `success` flag says so, and
  this file refuses on it.
- chemicals answers a request for a published heat of formation with **Joback's estimate** when it has nothing else, under the
  method name JOBACK. A value by that name is never called measured here, and Yaws' collection, which mixes measured values with
  estimated ones, is marked.
- chemicals' formulas for some boron compounds are wrong (decaborane as B10), so a formula or a weight is never taken from it:
  the library's is only compared with ours.
"""
from __future__ import annotations

import warnings

from .substances import Estimate, Measured, Molecule, NotCovered, SubstanceError, Tools, entropy_from_free_energy

PGRADD_CITATION = ("Wittreich and Vlachos, Computer Physics Communications 273 (2022) 108277 (pgradd), "
                   "after Benson's group additivity")
JOBACK_CITATION = "Joback and Reid, Chemical Engineering Communications 57 (1987) 233, as the thermo library implements it"
# Where chemicals says a value is from, and what to say of it. Anything not listed is shown under the library's own name.
NOT_MEASURED = {"JOBACK": "this is Joback's estimate under another name, not a measurement"}
CAUTIONS = {"YAWS": "Yaws' collection mixes measured values with estimated ones, and is a commercial compilation",
            "CRC": "a commercial compilation: read its terms before the value goes into a file that ships, or take it from a free source",
            "TRC": "a compilation: check the value at its own source before use"}
BENSON_FIT = (300.0, 400.0, 500.0, 600.0, 700.0, 800.0, 900.0, 1000.0)


def _quiet(call, *args, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return call(*args, **kwargs)


class _Reader:
    def __init__(self, chem, descriptors):
        self.chem, self.descriptors = chem, descriptors

    def mol(self, smiles):
        mol = _quiet(self.chem.MolFromSmiles, smiles)
        if mol is None:
            raise SubstanceError(f"the structure {smiles!r} cannot be read as SMILES")
        return mol

    def __call__(self, smiles) -> Molecule:
        mol = self.mol(smiles)
        atoms: dict[str, int] = {}
        for atom in self.chem.AddHs(mol).GetAtoms():
            kind = f"{atom.GetIsotope() or ''}{atom.GetSymbol()}"      # "2H" where the structure names the nuclide, else "H"
            atoms[kind] = atoms.get(kind, 0) + 1
        try:
            key = _quiet(self.chem.MolToInchiKey, mol) or ""
        except Exception:    # a build of RDKit without InChI
            key = ""
        return Molecule(smiles, atoms, mol.GetNumHeavyAtoms(), key)


class Joback:
    name = "Joback"

    def __init__(self, reader, joback, groups, version):
        self.reader, self.joback, self.group_names, self.library = reader, joback, groups, f"thermo {version}"

    def estimate(self, smiles) -> Estimate:
        molecule = self.reader(smiles)
        made = _quiet(self.joback, self.reader.mol(smiles))
        groups = {self.group_names.get(k, str(k)): n for k, n in sorted(made.counts.items())}
        if not made.success:
            raise NotCovered(f"its groups do not account for every atom ({made.status}); of {molecule.heavy} atoms that are not "
                             f"hydrogen it matched: {', '.join(f'{n} x {g}' for g, n in groups.items()) or 'none'}")
        figures = _quiet(made.estimate)
        formation, free = figures["Hf"] / 1000.0, figures["Gf"] / 1000.0
        a, b, c, d = figures["Cpig_coeffs"]
        # Joback's heat capacity is a + bT + cT² + dT³ over kelvin; the kit's ranges count T in thousands.
        heat = {"from": 273.0, "to": 1000.0, "a": a, "b": b * 1e3, "c": c * 1e6, "d": d * 1e9, "e": 0.0}
        return Estimate(self.name, self.library, formation, entropy_from_free_energy(formation, free, molecule.atoms), heat,
                        figures.get("Tb"), figures.get("Tm"), figures["Hvap"] / 1000.0, figures["Hfus"] / 1000.0, groups,
                        JOBACK_CITATION,
                        ["Entropy: from Joback's free energy of formation and the elements' entropies (CODATA Key Values, 1989)."])


class Benson:
    name = "Benson"

    def __init__(self, reader, library, numpy, version, errors):
        self.reader, self.groups_library, self.numpy, self.errors = reader, library, numpy, errors
        self.library = f"pgradd {version}"

    def estimate(self, smiles) -> Estimate:
        molecule = self.reader(smiles)
        try:
            found = _quiet(self.groups_library.GetDescriptors, smiles)
            made = _quiet(self.groups_library.Estimate, found, "thermochem")
            formation = float(made.get_H(298.15, units="kJ/mol"))
            entropy = float(made.get_S(298.15, units="J/mol/K"))
            capacities = [float(made.get_Cp(t, units="J/mol/K")) for t in BENSON_FIT]
        except self.errors as fault:
            raise NotCovered(" ".join(str(fault).split()) or type(fault).__name__)
        groups = {str(g): int(n) for g, n in sorted(dict(found).items())}
        # Every atom that is not hydrogen is the centre of one group; a library that matched fewer has left some out.
        if sum(groups.values()) < molecule.heavy:
            raise NotCovered(f"its groups account for {sum(groups.values())} of {molecule.heavy} atoms that are not hydrogen")
        d, c, b, a = (float(x) for x in self.numpy.polyfit([t / 1000.0 for t in BENSON_FIT], capacities, 3))
        heat = {"from": 298.0, "to": 1000.0, "a": a, "b": b, "c": c, "d": d, "e": 0.0}
        return Estimate(self.name, self.library, formation, entropy, heat, groups=groups, citation=PGRADD_CITATION,
                        notes=["Heat capacity: a cubic through Benson's values at 300 to 1000 K, a hundred kelvin apart.",
                               "This library adds no correction for the strain of a ring or a cage, nor for symmetry: on rings "
                               "its heat of formation runs low and its entropy far too low."])


class _Lookup:
    def __init__(self, search, reaction):
        self.search, self.reaction = search, reaction

    def __call__(self, molecule: Molecule):
        if not molecule.key:
            return [], "", None
        try:
            known = _quiet(self.search, "InChIKey=" + molecule.key)
        except Exception:    # not in the library
            return [], "", None
        found = []
        for name, figure, phase, scale in (("Hfg", "formation", "gas", 1e-3), ("Hfl", "formation", "liquid", 1e-3),
                                           ("Hfs", "formation", "solid", 1e-3), ("S0g", "entropy", "gas", 1.0),
                                           ("S0l", "entropy", "liquid", 1.0), ("S0s", "entropy", "solid", 1.0)):
            for method in _quiet(getattr(self.reaction, name + "_methods"), known.CASs):
                if method in NOT_MEASURED:
                    continue
                value = _quiet(getattr(self.reaction, name), known.CASs, method=method)
                if value is not None:
                    found.append(Measured(figure, phase, float(value) * scale, f"chemicals: {method}", CAUTIONS.get(method, "")))
        return found, known.formula or "", known.MW


def load() -> Tools:
    """Whatever of the chemistry libraries this machine has."""
    tools = Tools()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import rdkit
            from rdkit import Chem, RDLogger
            from rdkit.Chem import Descriptors
        RDLogger.DisableLog("rdApp.*")
    except ImportError:
        tools.missing.append("RDKit is not installed, so no structure can be read (pip install rdkit)")
        return tools
    reader = _Reader(Chem, Descriptors)
    tools.read = reader
    tools.versions["rdkit"] = rdkit.__version__
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import thermo
            from thermo.group_contribution import joback
        names = {group.group_id: group.group for group in joback.JOBACK_GROUPS_LIST}
        tools.methods["joback"] = Joback(reader, joback.Joback, names, thermo.__version__)
        tools.versions["thermo"] = thermo.__version__
    except ImportError:
        tools.missing.append("thermo is not installed, so Joback's method is not here (pip install thermo)")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import chemicals
            from chemicals import reaction
            from chemicals.identifiers import search_chemical
        tools.measured = _Lookup(search_chemical, reaction)
        tools.versions["chemicals"] = chemicals.__version__
    except ImportError:
        tools.missing.append("chemicals is not installed, so no published value is looked up (pip install chemicals)")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            import numpy
            import pgradd
            import pgradd.ThermoChem  # noqa: F401  (it registers the property set Benson's figures are read through)
            from pgradd import Error
            from pgradd.GroupAdd.Library import GroupLibrary
            library = GroupLibrary.Load("BensonGA")
        errors = (Error.GroupMissingDataError, Error.PatternMatchError, Error.IncompleteDataError, Error.OutsideCorrelationError)
        tools.methods["benson"] = Benson(reader, library, numpy, pgradd.__version__, errors)
        tools.versions["pgradd"] = pgradd.__version__
    except ImportError:
        tools.missing.append("pgradd is not installed, so Benson's method is not here (pip install pgradd)")
    return tools
