"""rimworld-def-check: a repository's own Defs read against the classes they fill, as the game would read them at load.

    rimworld-def-check --root REPO           every Def of the repository's mods, with the game's and tied mods' files when installed
    rimworld-def-check --root REPO --gate    the same, exiting 1 on a finding the repository has not accepted
    rimworld-def-check --root REPO --no-game only the repository's own assemblies, as on a machine without the game

Each element must be a field of its class and hold what the field can take; each class named must exist; and, with the game
installed, each Def a field names must be defined by the game, the repository's mods, a mod they name (in About.xml, LoadFolders.xml
or MayRequire) that is installed, or made in code (made-in-code.json's defNames). The repository's patches are applied first, so
what they put into the game's and other mods' Defs is checked too; inheritance is followed through the game's own parents. What
loads only with a mod that is not installed is not judged for classes and Def names.

Reads only: XML files, and assemblies opened as files and never loaded or run. The repository's config/def-check.json may name the
mods (`mods`, a glob, default mods/*), the game version (`version`, default the newest each mod provides for) and findings accepted
with why (`accept`: `says`, words of the problem, and optionally `def` and `file`). The game logs the same faults at start-up; this
finds them before a commit.
"""
from __future__ import annotations

import argparse
from contextlib import closing, nullcontext
import json
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from ... import __version__, cache as derived
from ...dotnet_metadata import read_assembly_types
from ...manifest import READS
from ...report import Report, Table, envelope_text, home_redactor, keep, render_markdown
from . import loading, paths
from .def_fields import SHORT_NAME_SPACES, DefNames, FieldChecker, made_names
from .mod_xml import FROM, DefTypeIndex, ModXml, line_of, package_id, resolve_defs, text
from .mods import default_roots
from .xml_patches import Patcher

EXIT_OK, EXIT_FOUND, EXIT_USAGE = 0, 1, 2
CONFIG = Path('config') / 'def-check.json'
OURS = '{urn:phobos-modkit}ours'  # the file of ours an element was read from
GAME_ASSEMBLY = 'Assembly-CSharp.dll'
NAMED_IN_ABOUT = ('modDependencies', 'loadAfter', 'forceLoadAfter')
WAITS = (('MayRequire', 'all'), ('MayRequireAnyOf', 'any'))
HEADERS = ['File', 'Line', 'Def', 'Problem']
CACHE_FOLDER, CACHE_NAME, CACHE_FORMAT = 'rimworld-def-check', 'assemblies.sqlite', '1'


def _parser():
    p = argparse.ArgumentParser(prog='rimworld-def-check', description=__doc__.split('\n\n')[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split('\n\n', 1)[1])
    p.add_argument('--root', default='.', help='the repository whose mods are checked (default: here)')
    p.add_argument('--version', help='the game version whose load folders are read (default: config, else each mod\'s newest)')
    p.add_argument('--game', help='the RimWorld folder (else RIMWORLD_PATH, the settings file, Steam\'s default)')
    p.add_argument('--workshop', help='the Workshop content folder (else RIMWORLD_WORKSHOP_PATH, settings, beside the game)')
    p.add_argument('--settings', help='a JSON settings file with rimworldPath and workshopPath')
    p.add_argument('--cache', help='where what was read from assemblies is kept (else PHOBOS_MODKIT_CACHE, settings, the temp folder)')
    p.add_argument('--no-game', action='store_true', help='read only the repository\'s own files, as where the game is not installed')
    p.add_argument('--gate', action='store_true', help='exit 1 on a finding config/def-check.json does not accept')
    p.add_argument('--top', type=int, default=40, help='findings shown (default 40)')
    p.add_argument('--json', action='store_true', help='print JSON instead of Markdown')
    p.add_argument('--no-redact', action='store_true', help='show the home folder instead of ~')
    return p


# --- What is read ----------------------------------------------------------------------------------------------------------

def _ids(value):
    return {loading.bare_id(part) for part in (value or '').split(',') if part.strip()}


def named_in_about(folder):
    """Every package ID a mod's About.xml depends on or loads after (bare), and the ones it depends on."""
    try:
        root = ET.parse(Path(folder, 'About', 'About.xml')).getroot()
    except (OSError, ET.ParseError):
        return set(), set()
    named, needed = set(), set()
    for tag in NAMED_IN_ABOUT:
        for element in root.iter():
            if isinstance(element.tag, str) and element.tag.lower() == tag.lower():
                for li in element:
                    found = _ids(li.findtext('packageId') if len(li) else li.text)
                    named |= found
                    if tag == 'modDependencies':
                        needed |= found
    named.discard('')
    needed.discard('')
    return named, needed


class OurMod:
    """One mod of the repository at one game version: its files, what it needs, and which of its folders wait for which mods."""

    def __init__(self, folder, version):
        self.folder = Path(folder)
        sets = loading.load_folders_by_version(self.folder)
        self.version = version if version in sets else max(sets, key=loading.version_key) if version is None and sets else None
        self.label = self.folder.name
        self.package = loading.bare_id(package_id(self.folder))
        self.named, self.needs = named_in_about(self.folder)
        self.xml = ModXml(self.folder, self.label, sets[self.version]) if self.version is not None else None
        self.folders = sets.get(self.version, [])
        _, conditional = loading.conditional_folders(self.folder, self.version) if self.version is not None else (None, [])
        self.waits = [(path.strip('/'), conditions) for path, conditions in conditional]
        for path, conditions in self.waits:
            for rule, ids in conditions:
                if rule != 'none':
                    self.named |= {loading.bare_id(i) for i in ids}
        if self.xml is not None:
            for node, source in self.xml.defs:
                for element in node.iter():
                    element.attrib[OURS] = source
                    for attribute, _ in WAITS:
                        self.named |= _ids(element.get(attribute))

    def assemblies(self):
        return [dll for folder in self.folders for dll in sorted(Path(folder, 'Assemblies').glob('*.dll'))]

    def waits_for(self, path):
        """The conditions of the load folder a file of this mod lies in (path inside the mod folder)."""
        found = [(rule, ids) for folder, conditions in self.waits if folder and path.startswith(folder + '/')
                 for rule, ids in conditions]
        return found + ([('all', tuple(self.needs))] if self.needs else [])


def installed_mods(game, workshop):
    """{bare package ID: (folder, source)} of every mod installed: the game's Data folders (source Ludeon), its Mods folder and
    the Workshop's, the first found winning, as a local copy is usually the newer."""
    found = {}
    for source, root in default_roots(game, workshop):
        if not Path(root).is_dir():
            continue
        for folder in sorted(Path(root).iterdir(), key=lambda p: p.name):
            package = loading.bare_id(package_id(folder)) if (folder / 'About' / 'About.xml').is_file() else ''
            if package and package not in found:
                found[package] = (folder, source)
    return found


def _tuples(value):
    return tuple(_tuples(v) for v in value) if isinstance(value, list) else value


def read_types(paths, cache_file=None):
    """(types, assemblies read) as TypeIndex.from_assemblies reads them (a later file's type replaces an earlier one's), each
    assembly's types kept in cache_file by its size and time, so an unchanged one is not read again."""
    kept, fresh = {}, {}
    conn = None
    if cache_file is not None:
        try:
            Path(cache_file).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(cache_file, timeout=30)
            conn.execute('CREATE TABLE IF NOT EXISTS assembly (path TEXT PRIMARY KEY, size TEXT, mtime_ns TEXT, types TEXT)')
            if derived.read_meta(cache_file).get('format') != CACHE_FORMAT:
                conn.execute('DELETE FROM assembly')
                derived.write_meta(conn, {'format': CACHE_FORMAT, 'kit_version': __version__})
                conn.commit()
            kept = {row[0]: row[1:] for row in conn.execute('SELECT path, size, mtime_ns, types FROM assembly')}
        except (OSError, sqlite3.Error):
            conn = None
    types, read = {}, []
    with closing(conn) if conn is not None else nullcontext():
        for path in paths:
            try:
                stamp = derived.file_stamp(path)
            except OSError:
                continue
            key = str(Path(path).resolve())
            row = kept.get(key)
            if row and (row[0], row[1]) == (stamp['source_size'], stamp['source_mtime_ns']):
                found = json.loads(row[2])
                for info in found.values():  # JSON keeps a field's kind as a list; the checker reads tuples
                    info['fields'] = {field: _tuples(kind) for field, kind in info['fields'].items()}
            else:
                found = read_assembly_types(path)
                fresh[key] = (stamp['source_size'], stamp['source_mtime_ns'], json.dumps(found))
            if found:
                read.append(path)
                types.update(found)
        if conn is not None and fresh:
            try:
                conn.executemany('INSERT OR REPLACE INTO assembly VALUES (?, ?, ?, ?)',
                                 [(key, *values) for key, values in fresh.items()])
                conn.commit()
            except sqlite3.Error:
                pass
    return types, read


def game_assembly(game):
    """The game's own assembly: in the game's folder on some builds, else under its *_Data/Managed."""
    direct = Path(game, GAME_ASSEMBLY)
    if direct.is_file():
        return direct
    return next(iter(sorted(Path(game).glob(f'*_Data/Managed/{GAME_ASSEMBLY}'))), None)


def _met(conditions, read):
    """Whether every mod these conditions wait for was read ('any': one of them; 'none' never waits)."""
    for rule, ids in conditions:
        bare = {loading.bare_id(i) for i in ids}
        if rule == 'all' and not bare <= read:
            return False
        if rule == 'any' and bare and not bare & read:
            return False
    return True


# --- The check -------------------------------------------------------------------------------------------------------------

def own_namespaces(types):
    """The namespaces of the repository's own types, leaving out the game's own: a class named in one of them that no
    assembly read defines is a mistake, not another author's class."""
    return {name.rsplit('.', 1)[0] for name in types if '.' in name and '+' not in name} - set(SHORT_NAME_SPACES)


def check(root, version=None, game=None, workshop=None, config=None, types=None, our_types=None, cache_file=None):
    """Every finding over the repository's mods, and what was read. types and our_types, for tests: every type, and the
    repository's own, in place of the assemblies. cache_file keeps what was read from each assembly."""
    root, config = Path(root), config or {}
    version = version or config.get('version')
    mods = [OurMod(folder, version) for folder in sorted(root.glob(config.get('mods', 'mods/*')))
            if (folder / 'About' / 'About.xml').is_file()]
    skipped = [mod.label for mod in mods if mod.xml is None]
    mods = [mod for mod in mods if mod.xml is not None]
    ours = {mod.package for mod in mods}
    by_label = {mod.label: mod for mod in mods}
    findings = [{'file': source, 'line': line, 'def': None, 'problem': problem}
                for mod in mods for source, line, problem in mod.xml.broken]

    others, read, game_dll, missing_mods = [], set(ours), None, []
    our_dlls = dlls = [dll for mod in mods for dll in mod.assemblies()]
    if game is not None and Path(game, 'Data').is_dir():
        game_dll = game_assembly(game)
        installed = installed_mods(game, workshop)
        named = set().union(*(mod.named for mod in mods)) - ours if mods else set()
        for package, (folder, source) in sorted(installed.items()):
            if source == 'Ludeon':
                others.append(ModXml(folder, package, [folder], lines=False))
                read.add(package)
        for package in sorted(named):
            if package not in installed:
                missing_mods.append(package)
            else:
                read.add(package)
        newest = version or max((m.version for m in mods), key=loading.version_key, default=None)
        for package in sorted(named & set(installed)):
            folder, source = installed[package]
            if source == 'Ludeon':
                continue
            folders = loading.load_folders(folder, newest, read)
            others.append(ModXml(folder, package, folders, lines=False))
            dlls += [dll for folder in folders for dll in sorted(Path(folder, 'Assemblies').glob('*.dll'))]
        if game_dll is not None:
            dlls = [game_dll] + dlls
    if types is not None:
        index = DefTypeIndex(types)
    else:
        our_types = read_types(list(dict.fromkeys(our_dlls)), cache_file)[0]
        found, assemblies = read_types(list(dict.fromkeys(dlls)), cache_file)
        index = DefTypeIndex(found, assemblies) if found else None
    if index is not None:
        index.namespaces = own_namespaces(our_types or {})
    game_read = game_dll is not None and index is not None and any(Path(p) == game_dll for p in index.assemblies) \
        or (types is not None and game is not None)
    summary = {'mods': [mod.label for mod in mods], 'skipped': skipped, 'assemblies': len(index.assemblies) if index else 0,
               'types': len(index.types) if index else 0, 'game': game_read, 'others': [m.label for m in others],
               'missing': missing_mods, 'ours': 0, 'theirs': 0, 'names': 0}
    if index is None:
        return findings, summary

    document, owner_of, source_of = ET.Element('Defs'), {}, {}
    for files in others + [mod.xml for mod in mods]:
        for node, source in files.defs:
            document.append(node)
            owner_of[id(node)], source_of[id(node)] = files.label, source
    our_nodes = {id(node) for mod in mods for node, _ in mod.xml.defs}
    patcher = Patcher(document, lambda xpath: False)
    for mod in mods:
        for patch, source in mod.xml.patches:
            patcher.apply(patch, source)
    nodes = []
    for node in document:
        if isinstance(node.tag, str):
            if id(node) not in owner_of:  # a whole Def a patch of ours added
                owner_of[id(node)], source_of[id(node)] = 'patched', node.attrib.get(FROM, '')
            nodes.append((node, source_of[id(node)]))

    def wanted(node):
        return id(node) in our_nodes or id(node) in patcher.touched or FROM in node.attrib

    resolved, parentless, _ = resolve_defs(nodes, owner_of, wanted=wanted)
    waits_of = {}

    def quiet(element):
        for attribute, rule in WAITS:
            if element.get(attribute) and not _met([(rule, tuple(_ids(element.get(attribute))))], read):
                return True
        source = element.attrib.get(OURS) or element.attrib.get(FROM)
        if not source:
            return False
        if source not in waits_of:
            label, _, path = source.partition('/')
            mod = by_label.get(label)
            waits_of[source] = mod is not None and not _met(mod.waits_for(path), read)
        return waits_of[source]

    def mine(element):
        return OURS in element.attrib or FROM in element.attrib

    names = None
    if game_read:
        names = DefNames(made_names())
    checker = FieldChecker(index, None, short_names=game_read, names=names, quiet=quiet, mine=mine)
    if names is not None:
        for node in document:
            if isinstance(node.tag, str) and text(node, 'defName'):
                names.add(text(node, 'defName'), checker.type_name(node.tag))
        summary['names'] = len(names)
    for node in parentless:
        if OURS in node.attrib and not quiet(node) and game_read:
            findings.append({'file': node.attrib[OURS], 'line': line_of(node), 'def': text(node, 'defName'),
                             'problem': f'ParentName {node.attrib["ParentName"]} names no {node.tag} with that Name'})
    seen = {}
    for tag, entries in resolved.items():
        for node, _ in entries:
            summary['ours' if OURS in node.attrib or FROM in node.attrib else 'theirs'] += 1

            def report(element, problem, node=node):
                where = element.attrib.get(OURS) or element.attrib.get(FROM)
                key = (where, line_of(element), problem)
                if key in seen:
                    seen[key]['times'] += 1
                    return
                seen[key] = {'file': where, 'line': line_of(element), 'def': text(node, 'defName'), 'problem': problem,
                             'times': 1}
                findings.append(seen[key])
            checker.send = report
            checker.def_node(node)
    findings.sort(key=lambda f: (f['file'] or '', f['line'] or 0, f['problem']))
    return findings, summary


def accepted(findings, accept):
    """(findings no entry accepts, entries that accepted nothing)."""
    used, left = set(), []
    for finding in findings:
        hit = next((i for i, entry in enumerate(accept) if entry.get('says', '') in finding['problem']
                    and entry.get('def') in (None, finding.get('def'))
                    and (not entry.get('file') or entry['file'] in (finding.get('file') or ''))), None)
        if hit is None:
            left.append(finding)
        else:
            used.add(hit)
    return left, [entry for i, entry in enumerate(accept) if i not in used]


def build_report(findings, unused, summary, version, top):
    report = Report('Our Defs against the classes they fill', [
        f'{summary["ours"]:,} Defs of {len(summary["mods"])} mod{"" if len(summary["mods"]) == 1 else "s"} were checked, and {summary["theirs"]:,} of the game\'s and other '
        f'mods\' Defs that their patches change, against {summary["types"]:,} types from {summary["assemblies"]} '
        f'assembl{"y" if summary["assemblies"] == 1 else "ies"}.',
        ('The game was read, so short class names, the game\'s own classes and Def references were checked too: '
         f'{summary["names"]:,} Def names are known, from the game, these mods and {len(summary["others"]) } others.')
        if summary['game'] else
        'The game was not read, so only these mods\' own classes were checked: not the game\'s classes, short class names '
        'or the Defs a field names.'])
    if not summary['assemblies']:
        report.lines.append('No assembly could be read: build the mods first.')
    if findings:
        rows = [(f['file'], f['line'] or '', f['def'] or '', f['problem'] + (f' (and {f["times"] - 1} more Defs inheriting it)'
                                                                              if f.get('times', 1) > 1 else ''))
                for f in findings[:top]]
        report.section('Findings', Table(HEADERS, rows, len(findings)))
    else:
        report.section('Findings', 'None.')
    if unused:
        report.section('Accepted findings that no longer happen', Table(['Says', 'Def', 'Why'], [
            (entry.get('says', ''), entry.get('def') or '', entry.get('why', '')) for entry in unused]))
    if summary['missing']:
        report.section('Named but not installed', 'What loads only with these mods was not judged for classes and Def names: '
                       + ', '.join(summary['missing']) + '.')
    if summary['skipped']:
        report.section('Not read', f'No load folders for {version}: ' + ', '.join(summary['skipped']) + '.')
    report.section('Not checked', 'Classes that read their own XML are not looked inside. Other mods\' patches are not applied, '
                   'and a patch whose XPath this check cannot follow changes nothing here. A Def a mod makes in code, other than '
                   'those made-in-code.json names, counts as missing.')
    return report


def main(argv=None, settings_file=None, environ=None, out=None):
    out = out or sys.stdout
    try:
        args = _parser().parse_args(list(sys.argv[1:] if argv is None else argv))
    except SystemExit as stop:
        return EXIT_USAGE if stop.code else EXIT_OK
    settings_file = args.settings or settings_file
    redact = keep if args.no_redact else home_redactor()
    root = Path(args.root)
    config_file = root / CONFIG
    config = json.loads(config_file.read_text(encoding='utf-8')) if config_file.is_file() else {}
    game = workshop = None
    if not args.no_game:
        game = paths.game_path(args.game, environ, settings_file)
        workshop = paths.workshop_path(game, args.workshop, environ, settings_file)
    cache_file = derived.folder(CACHE_FOLDER, args.cache, environ, settings_file) / CACHE_NAME
    findings, summary = check(root, args.version, game, workshop, config, cache_file=cache_file)
    left, unused = accepted(findings, config.get('accept', []))
    report = build_report(left, unused, summary, args.version or config.get('version'), args.top)
    print(envelope_text('rimworld-def-check', report, redact, {'findings': left, 'summary': summary}) if args.json
          else render_markdown(report, redact), file=out)
    return EXIT_FOUND if args.gate and left else EXIT_OK


MANIFEST = {'game': 'rimworld', 'parser': _parser, 'effect': READS,
            'question': 'Does every element of our Defs fill a real field, and does every class and Def it names exist?'}
