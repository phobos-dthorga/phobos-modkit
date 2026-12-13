"""rimworld-def-check (1.239.0): Defs read against the classes they fill, the Defs they name, and the patcher's indexes.

Every type, mod and game folder here is made up: types are written as the .NET metadata reader gives them, and the "game" is a
temporary folder with a Data/Core of a few Defs. Nothing reads an install.
"""
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

import support  # noqa: F401  (puts the package on the import path)
from phobos_modkit.games.rimworld import def_check_cli as cli
from phobos_modkit.games.rimworld.def_fields import DefNames, FieldChecker, check_fields, made_names
from phobos_modkit.games.rimworld.mod_xml import DefTypeIndex
from phobos_modkit.games.rimworld.xml_patches import Patcher, xpath_targets


def kind(base, fields=None, custom=False, abstract=False, members=None):
    return {'base': base, 'fields': fields or {}, 'members': members or [], 'custom': custom, 'enum': members is not None,
            'abstract': abstract, 'aliases': {}}


TYPES = {
    'Verse.ThingDef': kind('Verse.Def', {
        'tickerType': ('type', 'Verse.TickerType'), 'comps': ('list', ('type', 'Verse.CompProperties')),
        'costList': ('list', ('type', 'Verse.ThingDefCountClass')), 'statBases': ('list', ('type', 'RimWorld.StatModifier')),
        'researchPrerequisites': ('list', ('type', 'Verse.ResearchProjectDef')), 'minifiedDef': ('type', 'Verse.ThingDef'),
        'mass': ('prim', 'float'), 'tool': ('type', 'Verse.Tool')}),
    'Verse.TickerType': kind('System.Enum', members=['Never', 'Normal', 'Rare']),
    'Verse.CompProperties': kind('System.Object', {'compClass': ('type', 'System.Type')}),
    'RimWorld.CompProperties_Power': kind('Verse.CompProperties', {'basePowerConsumption': ('prim', 'float')}),
    'Verse.Tool': kind('System.Object', abstract=True),
    'Verse.ThingDefCountClass': kind('System.Object', custom=True),
    'RimWorld.StatModifier': kind('System.Object', custom=True),
    'Verse.ResearchProjectDef': kind('Verse.Def'),
    'RimWorld.StatDef': kind('Verse.Def'),
    'Verse.HediffDef': kind('Verse.Def'),
    'Mine.Things.CompProperties_Box': kind('Verse.CompProperties', {'size': ('prim', 'int')}),
}
OURS = {name: info for name, info in TYPES.items() if name.startswith('Mine.')}


def index():
    found = DefTypeIndex(dict(TYPES))
    found.namespaces = {'Mine.Things'}
    return found


def defs(xml):
    return list(ET.fromstring(f'<Defs>{xml}</Defs>'))


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')


class Checker(unittest.TestCase):
    def run_on(self, xml, **options):
        found = []
        names = options.pop('names', None)
        checker = FieldChecker(index(), lambda element, problem: found.append(problem), names=names, **options)
        for node in defs(xml):
            checker.def_node(node)
        return found

    def names(self):
        names = DefNames([('Blueprint_*', 'the game'), ('*_Blueprint', 'a mod')])
        for name, of in (('Steel', 'Verse.ThingDef'), ('Wall', 'Verse.ThingDef'), ('Electricity', 'Verse.ResearchProjectDef'),
                         ('Beauty', 'RimWorld.StatDef'), ('Iodide', 'Verse.HediffDef'), ('Truck', None),
                         ('Steel_Thing', None)):
            names.add(name, of)
        return names

    def test_fields_values_enums_and_classes(self):
        found = self.run_on("""<ThingDef><defName>A</defName><tickerTyp>Normal</tickerTyp><mass>heavy</mass>
            <comps><li Class="RimWorld.CompProperties_Power"><basePowerConsumption>x</basePowerConsumption></li>
            <li Class="Mine.Things.CompProperties_Missing"/><li Class="Other.Mod.Comp"/></comps><tool/></ThingDef>
            <ThingDef><defName>B</defName><tickerType>Often</tickerType></ThingDef>""", short_names=True)
        self.assertEqual(found, [
            '<tickerTyp> is not a field of ThingDef (did you mean <tickerType>?)', '<mass> is not a number (heavy)',
            '<basePowerConsumption> is not a number (x)', 'no class Mine.Things.CompProperties_Missing',
            '<tool> needs a Class: Tool is only a base for other classes',
            '<tickerType> Often is not one of: Never, Normal, Rare'])

    def test_short_names_only_with_the_game_read(self):
        xml = '<ThingDef><comps><li Class="CompProperties_Power"><basePowerConsumption>x</basePowerConsumption></li>' \
              '<li Class="CompProperties_Powr"/></comps></ThingDef><MissingDef/>'
        self.assertEqual(self.run_on(xml), [])
        self.assertEqual(self.run_on(xml, short_names=True), [
            '<basePowerConsumption> is not a number (x)', 'no class CompProperties_Powr', 'no Def type MissingDef'])

    def test_def_references_with_types_made_in_code_and_hints(self):
        found = self.run_on("""<ThingDef><minifiedDef>Blueprint_Wall</minifiedDef></ThingDef>
            <ThingDef><minifiedDef>Truck_Blueprint</minifiedDef></ThingDef>
            <ThingDef><minifiedDef>Blueprint_Nothing</minifiedDef></ThingDef>
            <ThingDef><minifiedDef>Iodide</minifiedDef></ThingDef>
            <ThingDef><minifiedDef>Truck</minifiedDef></ThingDef>
            <ThingDef><minifiedDef>Steel_Thing</minifiedDef></ThingDef>
            <ThingDef><researchPrerequisites><li>Electricty</li><li>Electricity</li></researchPrerequisites></ThingDef>""",
                            short_names=True, names=self.names())
        self.assertEqual(found, [
            '<minifiedDef> Blueprint_Nothing names no ThingDef: none is defined by the game, these mods or the mods they name',
            '<minifiedDef> Iodide names no ThingDef: none is defined by the game, these mods or the mods they name',
            '<li> Electricty names no ResearchProjectDef: none is defined by the game, these mods or the mods they name '
            '(did you mean Electricity?)'])

    def test_lists_named_by_tag(self):
        found = self.run_on("""<ThingDef><costList><Steel>5</Steel><Steell>5</Steell><Wall>many</Wall>
            <li><thingDef>Wal</thingDef><count>2.5</count></li></costList>
            <statBases><Beauty>2</Beauty><Beuty>2</Beuty><Beauty>x</Beauty></statBases></ThingDef>""",
                            short_names=True, names=self.names())
        self.assertEqual(found, [
            '<Steell> names no ThingDef: none is defined by the game, these mods or the mods they name (did you mean Steel?)',
            '<Wall> is not a whole number (many)',
            '<thingDef> Wal names no ThingDef: none is defined by the game, these mods or the mods they name (did you mean Wall?)',
            '<count> is not a whole number (2.5)',
            '<Beuty> names no StatDef: none is defined by the game, these mods or the mods they name (did you mean Beauty?)',
            '<Beauty> is not a number (x)'])

    def test_quiet_and_mine(self):
        xml = """<ThingDef><comps><li Class="CompProperties_Powr" MayRequire="other.mod"/></comps>
            <minifiedDef MayRequire="other.mod">Nothing</minifiedDef><mass mine="no">x</mass><tickerTyp/></ThingDef>"""
        found = self.run_on(xml, short_names=True, names=self.names(), quiet=lambda e: bool(e.get('MayRequire')),
                            mine=lambda e: e.get('mine') != 'no')
        self.assertEqual(found, ['<tickerTyp> is not a field of ThingDef (did you mean <tickerType>?)'])

    def test_the_vehicle_checkers_reading_is_kept(self):
        found = []
        for node in defs('<ThingDef><comps><li Class="Mine.Things.CompProperties_Box"><size>big</size></li>'
                         '<li Class="CompProperties_Powr"/></comps></ThingDef><Mine.Things.NoDef/>'):
            check_fields(node, index(), lambda element, problem: found.append(problem))
        self.assertEqual(found, ['<size> is not a whole number (big)', 'no Def type Mine.Things.NoDef'])

    def test_the_kits_made_in_code_names(self):
        made = dict(made_names())
        for pattern in ('Blueprint_*', 'Frame_*', 'Meat_*', 'Corpse_*', 'Techprint_*', '*_Blueprint'):
            self.assertIn(pattern, made)
        self.assertTrue(all('*' in pattern for pattern in made))


class PatcherIndexes(unittest.TestCase):
    XML = '<Defs><ThingDef><defName>A</defName><comps/></ThingDef><ThingDef><defName>B</defName></ThingDef>' \
          '<HediffDef><defName>A</defName></HediffDef></Defs>'

    def patch(self, operations):
        return ET.fromstring(f'<Patch>{operations}</Patch>')

    def test_the_defname_index_answers_as_the_full_xpath(self):
        document = ET.fromstring(self.XML)
        patcher = Patcher(document)
        for xpath in ('Defs/ThingDef[defName="A"]', '/Defs/ThingDef[defName="A"]/comps', "Defs/ThingDef[defName='B']//li",
                      'Defs/HediffDef[defName="A"]', 'Defs/ThingDef[defName="C"]'):
            self.assertEqual(patcher.targets(xpath), xpath_targets(document, xpath), xpath)

    def test_it_follows_defs_added_removed_and_renamed(self):
        document = ET.fromstring(self.XML)
        patcher = Patcher(document)
        patcher.targets('Defs/ThingDef[defName="A"]')  # the index is made
        patcher.apply(self.patch("""
            <Operation Class="PatchOperationAdd"><xpath>Defs</xpath><value><ThingDef><defName>C</defName><comps/></ThingDef>
            </value></Operation>
            <Operation Class="PatchOperationAdd"><xpath>Defs/ThingDef[defName="C"]/comps</xpath><value><li>x</li></value>
            </Operation>
            <Operation Class="PatchOperationRemove"><xpath>Defs/ThingDef[defName="B"]</xpath></Operation>
            <Operation Class="PatchOperationReplace"><xpath>Defs/ThingDef[defName="A"]/defName</xpath>
            <value><defName>D</defName></value></Operation>
            <Operation Class="PatchOperationInsert"><xpath>Defs/ThingDef[defName="C"]/comps/li</xpath>
            <value><li>y</li></value></Operation>"""), 'P.xml')
        self.assertEqual(patcher.findings, [])
        for xpath in ('Defs/ThingDef[defName="C"]/comps/li', 'Defs/ThingDef[defName="B"]', 'Defs/ThingDef[defName="A"]',
                      'Defs/ThingDef[defName="D"]'):
            self.assertEqual(patcher.targets(xpath), xpath_targets(document, xpath), xpath)
        self.assertEqual([li.text for li in document.findall('ThingDef/comps/li')], ['y', 'x'])
        self.assertEqual(len(patcher.touched), 3)  # C twice, B removed, A renamed


class Command(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.repo, self.game, self.workshop = self.root / 'repo', self.root / 'game', self.root / 'workshop'
        write(self.game / 'Data/Core/About/About.xml', '<ModMetaData><packageId>Ludeon.RimWorld</packageId></ModMetaData>')
        write(self.game / 'Data/Core/Defs/Things.xml', """<Defs>
            <ThingDef Name="BuildingBase" Abstract="True"><mass>oops</mass><tickerType>Never</tickerType></ThingDef>
            <ThingDef ParentName="BuildingBase"><defName>Wall</defName><comps/></ThingDef>
            <ThingDef><defName>Steel</defName></ThingDef>
            <ResearchProjectDef><defName>Electricity</defName></ResearchProjectDef></Defs>""")
        write(self.workshop / '1/About/About.xml', '<ModMetaData><packageId>Their.Mod</packageId></ModMetaData>')
        write(self.workshop / '1/Defs/Theirs.xml', '<Defs><ThingDef><defName>TheirThing</defName></ThingDef></Defs>')
        mod = self.repo / 'mods/MyMod'
        write(mod / 'About/About.xml', """<ModMetaData><packageId>Me.MyMod</packageId>
            <loadAfter><li>Their.Mod</li></loadAfter></ModMetaData>""")
        write(mod / 'LoadFolders.xml', """<loadFolders><v1.7><li>1.7</li><li IfModActive="Absent.Mod">1.7/Mods/Absent</li>
            </v1.7></loadFolders>""")
        write(mod / '1.7/Defs/Mine.xml', """<Defs>
  <ThingDef ParentName="BuildingBase">
    <defName>Box</defName>
    <costList><Steel>5</Steel><TheirThing>1</TheirThing><Stel>1</Stel></costList>
    <researchPrerequisites><li>Electricity</li></researchPrerequisites>
    <tickerTyp>Rare</tickerTyp>
    <comps><li Class="Mine.Things.CompProperties_Box"><size>big</size></li></comps>
  </ThingDef>
</Defs>""")
        write(mod / '1.7/Mods/Absent/Defs/Absent.xml', """<Defs>
  <ThingDef><defName>Waits</defName><minifiedDef>AbsentThing</minifiedDef><comps><li Class="AbsentComp"/></comps></ThingDef>
</Defs>""")
        write(mod / '1.7/Patches/Wall.xml', """<Patch>
  <Operation Class="PatchOperationAdd">
    <xpath>Defs/ThingDef[defName="Wall"]/comps</xpath>
    <value><li Class="CompProperties_Power"><basePowerConsumption>lots</basePowerConsumption></li></value>
  </Operation>
</Patch>""")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_ours_judged_through_the_games_parents_and_patches(self):
        findings, summary = cli.check(self.repo, '1.7', self.game, self.workshop, {}, types=dict(TYPES), our_types=OURS)
        self.assertEqual([(f['file'], f['line'], f['def'], f['problem']) for f in findings], [
            ('MyMod/1.7/Defs/Mine.xml', 4, 'Box', '<Stel> names no ThingDef: none is defined by the game, these mods or the '
                                                  'mods they name (did you mean Steel?)'),
            ('MyMod/1.7/Defs/Mine.xml', 6, 'Box', '<tickerTyp> is not a field of ThingDef (did you mean <tickerType>?)'),
            ('MyMod/1.7/Defs/Mine.xml', 7, 'Box', '<size> is not a whole number (big)'),
            ('MyMod/1.7/Patches/Wall.xml', 4, 'Wall', '<basePowerConsumption> is not a number (lots)')])
        self.assertEqual(summary['missing'], ['absent.mod'])
        self.assertEqual((summary['ours'], summary['theirs'], summary['game']), (2, 1, True))
        self.assertEqual(summary['others'], ['ludeon.rimworld', 'their.mod'])

    def test_without_the_game_only_our_own_classes(self):
        findings, summary = cli.check(self.repo, '1.7', None, None, {}, types=dict(TYPES), our_types=OURS)
        # The game's own types are unknown, so a ThingDef is judged only for the classes of ours inside it.
        self.assertEqual([f['problem'] for f in findings], ['<size> is not a whole number (big)'])
        self.assertFalse(summary['game'])

    def test_accepted_findings_and_the_gate(self):
        findings, _ = cli.check(self.repo, '1.7', self.game, self.workshop, {}, types=dict(TYPES), our_types=OURS)
        left, unused = cli.accepted(findings, [{'says': '<tickerTyp>', 'def': 'Box', 'why': 'a test'},
                                               {'says': 'never happens', 'why': 'gone'}])
        self.assertEqual(len(left), 3)
        self.assertEqual(unused, [{'says': 'never happens', 'why': 'gone'}])
        out = io.StringIO()
        with mock.patch.object(cli, 'check', return_value=(findings, {**{k: 0 for k in ('ours', 'theirs', 'types',
                                                                                         'assemblies', 'names')},
                                                                      'mods': ['MyMod'], 'game': True, 'others': [],
                                                                      'missing': [], 'skipped': []})):
            code = cli.main(['--root', str(self.repo), '--gate', '--no-game', '--cache', str(self.root / 'cache'),
                             '--json'], out=out)
        self.assertEqual(code, cli.EXIT_FOUND)
        self.assertEqual(len(json.loads(out.getvalue())['data']['findings']), 4)

    def test_assemblies_are_read_once_until_they_change(self):
        dll = self.root / 'A.dll'
        dll.write_bytes(b'MZ')
        cache_file = self.root / 'cache' / 'assemblies.sqlite'
        reader = mock.Mock(return_value={'Mine.Things.Box': kind('System.Object', {'items': ('list', ('type', 'X'))})})
        with mock.patch.object(cli, 'read_assembly_types', reader):
            first = cli.read_types([dll], cache_file)
            second = cli.read_types([dll], cache_file)
            os.utime(dll, ns=(1, 1))
            cli.read_types([dll], cache_file)
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(first, second)
        self.assertEqual(second[0]['Mine.Things.Box']['fields']['items'], ('list', ('type', 'X')))


if __name__ == '__main__':
    unittest.main()
