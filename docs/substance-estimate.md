# substance-estimate: where a substance's figures came from, and figures for a molecule nobody has measured

For a chemistry mod whose substances carry real figures (a heat of formation, an entropy, a heat capacity, a density). It holds
every figure to one of three words, and estimates figures for a molecule that does not exist, such as a game's own medicine. Its
answers are read by a person drawing a molecule, by an agent session, and by a repository's gate.

## Read this first

- **Three words, and no others.** A figure is **measured** (and cites it), **estimated** (by a named method and the library and
  version that worked it out) or **authored** (ours, and said so).
- **A method answers only when its groups account for every atom.** Joback's method in the thermo library returns a confident
  figure for a molecule it cannot read: given a cage of thirteen borons and a carbon it matched the carbon alone. This command
  refuses instead, and names what was left over.
- **An estimate is for the ideal gas.** A liquid's or a solid's figures are carried from it by Joback's heats of boiling and
  melting, which is rough, and the report says so. No method here gives a liquid's or a solid's heat capacity, or a density.
- **A published value beats any estimate**, and is shown first. But the chemicals library answers "published" with **Joback's
  estimate** when it has nothing else: that is never shown as published here. Values from Yaws' collection and the CRC handbook
  carry a caution.
- **Never take a formula or a weight from the library.** It has decaborane as `B10`. The command compares the library's formula
  with yours and says when they differ.
- **Benson's method here adds no ring or symmetry corrections.** On rings and cages its heat of formation runs low by tens of
  kilojoules a mole and its entropy is far too low. `--relative` shows the miss on molecules like yours.
- **The chemistry libraries are not part of the kit.** Without them `check` still holds the three words, says what it could not
  work out again, and passes.

## Examples

```text
python -m phobos_modkit substance-estimate check --root REPO
    a gate step: fails on a figure with no word, or an estimate that cannot be worked out again
python -m phobos_modkit substance-estimate list --root REPO
    every substance, whether it is invented, and each figure's word
python -m phobos_modkit substance-estimate estimate --smiles "C1CN2CCC1CC2" --relative "C1CN2CCN1CC2" --game rimworld
    quinuclidine by both methods, how far each misses on a measured relative, and the figures to paste
```

## Reports and options

<!-- generated: command substance-estimate -->
<!-- end generated -->

## Inputs

### The table

`config/substances.json` in the repository:

| Key | What it holds |
| --- | --- |
| `game` | The game whose adapter finds the substances: `rimworld` |
| `description` | One line shown under the report's title |
| `defClass`, `mods` | For RimWorld: the substances' Def class, and the glob of the repository's mod folders (`mods/*` unless said) |
| `everySubstance` | `true` holds every substance to a source for each figure; otherwise only invented ones, and an older substance may keep one line for all its figures |
| `tolerance` | How far an estimate worked out again may lie from the figure written: `formationKj` (0.05 kJ/mol), `entropy` (0.05 J/(mol K)), `heat` (0.001, a share of the heat capacity at 300, 500 and 800 K) |

### What `check` asks of each substance

1. Its formula reads, and its name is written once. A square bracket names one kind of atom, as chemists write it: `[2H]2O` is
   heavy water, `[10B]` boron-10. The kinds known are the few our mods use (`NUCLIDES` in `substances.py`), with their weights from the
   Atomic Mass Evaluation of 2026.
2. Every source's word is one of the three; a measured figure cites something; an estimated one names its method and library.
3. **An invented substance** writes its formation, entropy and heat capacity (and a density, unless a gas), each with a source.
4. **Every estimated figure is worked out again.** Coverage comes first: a figure said to be estimated by a method that cannot
   answer for the molecule fails, whatever the number. The structure must be the formula. Then the figure must agree within the
   tolerance.

A library version other than the one a figure was written with is a note, never a failure.

### The methods

| Method | Library | Gives | Citation |
| --- | --- | --- | --- |
| Joback | [thermo](https://github.com/CalebBell/thermo) (Caleb Bell and contributors) | Formation, free energy, heat capacity, boiling and melting points and their heats. Entropy follows from its free energy and the elements' entropies (CODATA Key Values, 1989) | Joback and Reid, Chemical Engineering Communications 57 (1987) 233 |
| Benson | [pgradd](https://github.com/VlachosGroup/PythonGroupAdditivity) (the Vlachos group, University of Delaware) | Formation, entropy, and heat capacity at 300 to 1000 K, through which a cubic is put | Wittreich and Vlachos, Computer Physics Communications 273 (2022) 108277 |

[RDKit](https://www.rdkit.org/) reads the structure; [chemicals](https://github.com/CalebBell/chemicals) holds the published values.
None of them endorses this tool.

## Outputs

`estimate` shows, in order: the molecule and its weight; any published value; what each method gives, with its groups; what was
refused and why; how far the methods differ; the miss on each relative; and, with `--game`, the figures written as that game's file.
The JSON's `data` holds `measured`, `methods`, `refused` and `relatives`. `check` and `list` give `substances`, each with its
`sources`, `problems` and `notes`, and `waiting`, the number of problems.

## Effects

It reads the repository's files and, for `estimate`, asks the installed libraries. It writes nothing and fetches nothing.

## Failures and exit codes

0 when nothing is wrong; 1 for a problem found, a table that cannot be used, a structure that cannot be read or does not match the
formula given, or no adapter for the game; 2 for a wrong command line.

## Limits

- **Group methods are rough**: tens of kilojoules a mole is an ordinary miss. The promise is honesty about how a figure was got.
- **No method tells one kind of an element's atoms from another**, so a structure that names one (`[2H]`) is refused.
- **A molecule SMILES cannot write** (a boron cage, whose bonds are shared between three atoms) cannot be estimated at all.
- The methods cover carbon, hydrogen, nitrogen, oxygen, sulphur and the halogens, and Benson's library fewer groups than Joback's.
- **A next game** needs only an adapter, `games/<game>/substances.py`, with `read` returning a `substances.Reading` and `paste`
  writing figures as its files do.

<!-- generated: options substance-estimate -->
Generated from the command's own parser by `python -m phobos_modkit command-docs --write`: change a help text in the parser, not here.

| Report | What it does | Effect |
| --- | --- | --- |
| `check` | Every substance against the three words, and every estimate worked out again, for a gate. Fails on a figure with no word for where it came from, or an estimate that cannot be worked out again. | reads only |
| `list` | Every substance and where each of its figures came from. | reads only |
| `estimate` | A molecule's figures by each method, beside any published value. | reads only |

| Option | Reports | What it does | Default |
| --- | --- | --- | --- |
| `--root VALUE` | `check`, `list` | the repository (default: the current folder) |  |
| `--config VALUE` | `check`, `list` | the table (default: config/substances.json in the repository) |  |
| `--no-libraries` | `check`, `list` | work nothing out again, as where the chemistry libraries are not installed |  |
| `--smiles VALUE` | `estimate` | the molecule's structure, as SMILES. Required. |  |
| `--formula VALUE` | `estimate` | the formula you declare for it; the structure must match it |  |
| `--phase VALUE` | `estimate` | the state the figures are for (default: gas). One of `gas`, `liquid`, `solid`. | `gas` |
| `--relative SMILES` | `estimate` | a measured molecule like it, to show how far each method misses there; repeatable |  |
| `--game VALUE` | `estimate` | write the figures as this game's adapter does (rimworld), to paste |  |

- Every report also takes `--json` (print JSON instead of Markdown) and `--no-redact` (show the home folder instead of ~).
- [Common options](common-options.md) explains `--root`, `--game`, `--config`, `--json` and `--no-redact`, which many commands share.
<!-- end generated -->
