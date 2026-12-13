"""Def XML read against the classes it fills: each element a field the class has, each value one the field can take, each class
named found, and each Def a field names defined somewhere.

The engine of rimworld-def-check (1.239.0) and of phobos-rimworld's vehicle schema checker, which had its first copy. It reads a
type index (dotnet_metadata.TypeIndex, from assemblies read as files, never loaded) and Def elements as mod_xml reads them; which
Defs to check, and whose elements a finding may name, are the caller's. Summarised in our own words from the 1.7 game code:

- An element names a field of the class it fills (or a LoadAlias of one); a class that reads its own XML
  (LoadDataFromXmlCustom) is not looked inside.
- A Class attribute, and a Def's own tag, may name a type without its namespace when the type lies in one of the game's own
  namespaces (Verse.GenTypes.IgnoredNamespaceNames), in the game's assembly or any mod's.
- A field holding a Def takes the Def's defName; a name no loaded Def has is an error at load ("could not resolve
  cross-reference"). Some Defs are made by code as the game loads rather than read from XML: made-in-code.json's defNames.
- StatModifier and SkillRequirement read their own XML: the element's tag is a Def's name and its text a figure.
  ThingDefCountClass does too, and also takes an <li> with thingDef and count.

Python 3.9 or newer, standard library only: a bundled tool promises 3.9.
"""
from __future__ import annotations

import difflib
import fnmatch
import json
import re
from pathlib import Path

# Where the game looks for a type its XML names without a namespace (Verse.GenTypes, 1.7).
SHORT_NAME_SPACES = ('RimWorld', 'Verse', 'LudeonTK', 'Verse.AI', 'Verse.AI.Group', 'Verse.Sound', 'Verse.Grammar',
                     'RimWorld.Planet', 'RimWorld.BaseGen', 'RimWorld.QuestGen', 'RimWorld.SketchGen', 'System')
# List items that read their own XML with the element's tag naming a Def: the Def's type and what the text holds.
NAMED_BY_TAG = {'StatModifier': ('StatDef', 'float'), 'SkillRequirement': ('SkillDef', 'int'),
                'ThingDefCountClass': ('ThingDef', 'int')}
COUNT_ITEM = 'ThingDefCountClass'  # also takes <li><thingDef>..</thingDef><count>..</count></li>
DEF_BASE = 'Verse.Def'
MADE_IN_CODE = Path(__file__).with_name('made-in-code.json')


def short(type_name):
    """A type's name without its namespace (and without a generic's arity)."""
    return (type_name or '').split('#')[0].rsplit('.', 1)[-1]


def made_names(path=MADE_IN_CODE):
    """[(pattern, made by)] for Def names made in code (made-in-code.json's defNames), * standing for another Def's defName."""
    try:
        rules = json.loads(Path(path).read_text(encoding='utf-8')).get('defNames', [])
    except (OSError, ValueError):
        return []
    return [(rule['name'], rule['madeBy']) for rule in rules]


class DefNames:
    """Every defName known, with the Def types it is defined as; and the names made in code from them."""

    def __init__(self, made=()):
        self.types = {}  # name -> {type name, or None for a Def type no assembly read describes}
        self.made = list(made)

    def add(self, name, type_name):
        if name:
            self.types.setdefault(name, set()).add(type_name)

    def __len__(self):
        return len(self.types)

    def known(self, name, wanted, is_a):
        """Whether a Def of the wanted type (or one built on it) has this name, as XML defines it or code makes it from
        another Def's name. A Def whose own type is unknown counts by its name alone."""
        found = self.types.get(name)
        if found and any(kind is None or is_a(kind, wanted) for kind in found):
            return True
        for pattern, _ in self.made:
            if fnmatch.fnmatchcase(name, pattern):
                head, _, tail = pattern.partition('*')
                if name[len(head):len(name) - len(tail)] in self.types:
                    return True
        return False

    def near(self, name, wanted, is_a):
        """The nearest known name of a Def of that type, for a hint, or None."""
        candidates = [n for n, kinds in self.types.items() if any(k is not None and is_a(k, wanted) for k in kinds)]
        found = difflib.get_close_matches(name, candidates, n=1)
        return found[0] if found else None


class FieldChecker:
    """Checks Def elements against a type index, sending each problem to report(element, problem).

    short_names: look a type named without a namespace up as the game does, and count a name found nowhere as a fault; give it
    only when the game's own assembly was read. names: a DefNames, to check every Def a field names; None leaves them.
    quiet(element): whether faults that depend on other mods' files (a class or Def found nowhere) are left unjudged at this
    element and below, as when it loads only with a mod that was not read. mine(element): whether a fault at this element is the
    caller's to hear (an element inherited from another mod's parent Def is not)."""

    def __init__(self, index, report, short_names=False, names=None, quiet=None, mine=None):
        self.index, self.send = index, report
        self.short_names, self.names = short_names, names
        self.quiet = quiet or (lambda element: False)
        self.mine = mine or (lambda element: True)
        self._defs = {}

    def report(self, element, problem):
        if self.mine(element):
            self.send(element, problem)

    def type_name(self, name):
        """The type a name in XML means, as the index names it, or None when no assembly read has it."""
        if name in self.index.types:
            return name
        if self.short_names and '.' not in name:
            for space in SHORT_NAME_SPACES:
                if f'{space}.{name}' in self.index.types:
                    return f'{space}.{name}'
        return None

    def is_a(self, type_name, wanted):
        """Whether a type is wanted or built on it, by the bases the index knows."""
        name, seen = self.type_name(type_name) or type_name, set()
        wanted = self.type_name(wanted) or wanted
        while name and name not in seen:
            if name == wanted:
                return True
            seen.add(name)
            info = self.index.types.get(name)
            name = info['base'] if info else None
        return False

    def is_def(self, type_name):
        if type_name not in self._defs:
            self._defs[type_name] = self.is_a(type_name, DEF_BASE)
        return self._defs[type_name]

    def unknown(self, name, quiet):
        """Whether a type name found in no assembly read is a fault: it lies in our own namespaces, or (with the game read) the
        game would look for it in its own, and no unread mod could hold it."""
        if self.index.ours(name):
            return True
        if not self.short_names or quiet:
            return False
        return '.' not in name or name.rsplit('.', 1)[0] in SHORT_NAME_SPACES

    # --- Values ---------------------------------------------------------------------------------------------------------

    def value(self, element, kind, quiet=False):
        """One element's value against the field it fills: a number, a true or false, an enum's value, a Def's name, or an
        object whose own fields are then checked in turn."""
        if element.attrib.get('IsNull') == 'True':
            return
        quiet = quiet or self.quiet(element)
        class_name = element.attrib.get('Class')
        if class_name is not None:
            found = self.type_name(class_name)
            if found is not None:
                self.object(element, found, quiet)
            elif self.unknown(class_name, quiet):
                self.report(element, f'no class {class_name}')
            return
        what, of = kind
        value = (element.text or '').strip()
        if what == 'prim':
            if not len(element) and value:
                self.figure(element, element.tag, value, of)
        elif what == 'list':
            named = NAMED_BY_TAG.get(short(of[1])) if of and of[0] == 'type' else None
            for item in element:
                if not isinstance(item.tag, str):
                    continue
                if named is not None and (item.tag != 'li' or short(of[1]) == COUNT_ITEM):
                    self.named_item(item, short(of[1]), named, quiet or self.quiet(item))
                elif item.tag == 'li':
                    self.value(item, of, quiet)
        elif what == 'type' and of in self.index.types:
            info = self.index.types[of]
            if info['enum']:
                members = info['members']
                wrong = [part.strip() for part in value.split(',') if part.strip() and part.strip() not in members
                         and not re.fullmatch(r'-?\d+', part.strip())]
                if value and not len(element) and wrong:
                    self.report(element, f'<{element.tag}> {", ".join(wrong)} is not one of: {", ".join(members)}')
            elif self.names is not None and self.is_def(of):
                if value and not len(element) and not quiet:
                    self.reference(element, element.tag, value, of)
            elif info['abstract']:
                self.report(element, f'<{element.tag}> needs a Class: {short(of)} is only a base for other classes')
            else:
                self.object(element, of, quiet)

    def figure(self, element, tag, value, of):
        if of == 'float':
            try:
                float(value)
            except ValueError:
                self.report(element, f'<{tag}> is not a number ({value})')
        elif of == 'int' and not re.fullmatch(r'[+-]?\d+', value):
            self.report(element, f'<{tag}> is not a whole number ({value})')
        elif of == 'bool' and value.lower() not in ('true', 'false'):
            self.report(element, f'<{tag}> is not true or false ({value})')

    def named_item(self, item, item_type, named, quiet):
        """A list item whose tag names a Def and whose text is a figure (<Steel>50</Steel>), or a count's <li> form."""
        def_type, figure = named
        if item.tag == 'li':  # only ThingDefCountClass takes this form
            for child in item:
                if child.tag == 'thingDef' and self.names is not None and not quiet and (child.text or '').strip():
                    self.reference(child, 'thingDef', child.text.strip(), def_type)
                elif child.tag == 'count' and (child.text or '').strip():
                    self.figure(child, 'count', child.text.strip(), 'int')
            return
        value = (item.text or '').strip()
        if value and not len(item):
            self.figure(item, item.tag, value, figure)
        if self.names is not None and not quiet:
            self.reference(item, item.tag, item.tag, def_type, named_by_tag=True)

    def reference(self, element, tag, name, def_type, named_by_tag=False):
        if self.names.known(name, def_type, self.is_a):
            return
        near = self.names.near(name, def_type, self.is_a)
        hint = f' (did you mean {near}?)' if near else ''
        what = f'<{tag}>' if named_by_tag else f'<{tag}> {name}'
        self.report(element, f'{what} names no {short(def_type)}: none is defined by the game, these mods or the mods they '
                             f'name{hint}')

    # --- Objects and Defs -----------------------------------------------------------------------------------------------

    def object(self, element, type_name, quiet=False):
        """Every child element names a field of the class, and holds what that field can take."""
        info = self.index.types.get(type_name)
        if info is None or info['custom']:
            return
        fields, complete = self.index.fields(type_name)
        for child in element:
            if not isinstance(child.tag, str) or child.tag == 'li':
                continue
            kind = fields.get(child.tag)
            if kind is None:
                if complete:
                    near = difflib.get_close_matches(child.tag, list(fields), n=1) or \
                        [name for name in fields if name.lower() == child.tag.lower()]
                    hint = f' (did you mean <{near[0]}>?)' if near else ''
                    self.report(child, f'<{child.tag}> is not a field of {short(type_name)}{hint}')
                continue
            self.value(child, kind, quiet)

    def def_node(self, node):
        """A whole Def of any type: its fields when its type is known, else every object inside it whose class is."""
        quiet = self.quiet(node)
        found = self.type_name(node.tag)
        if found is not None:
            self.object(node, found, quiet)
            return
        if self.unknown(node.tag, quiet):
            self.report(node, f'no Def type {node.tag}')
            return
        self.inside(node)

    def inside(self, node):
        for element in node.iter():
            class_name = element.attrib.get('Class')
            if class_name and (self.type_name(class_name) is not None or self.index.ours(class_name)):
                self.value(element, ('other', None))


def check_value(element, kind, index, report):
    """One element's value against the field it fills (FieldChecker.value, with only the index's own namespaces judged)."""
    FieldChecker(index, report).value(element, kind)


def check_object(element, type_name, index, report):
    """Every child element names a field of the class, and holds what that field can take."""
    FieldChecker(index, report).object(element, type_name)


def check_fields(node, index, report):
    """A whole Def: its own fields when it is one of the index's Def types, else every object of the index's placed inside it,
    with only the index's own namespaces judged (as the vehicle schema checker reads another author's mod)."""
    checker = FieldChecker(index, report)
    if node.tag in index.types:
        checker.object(node, node.tag)
    elif index.ours(node.tag):
        report(node, f'no Def type {node.tag}')
    else:
        checker.inside(node)
