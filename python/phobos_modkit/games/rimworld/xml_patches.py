"""A mod's XML patches applied to a combined <Defs> document without the game, so far as ElementTree's XPath can follow them.

For checks of a mod's own files (phobos-rimworld's vehicle schema checker is the first). patched_defs.py reads the result the game
itself wrote; this applies the operations here, so a check sees what a patch would make of the Defs it targets, and which patch
to blame. Summarised in our own words from the 1.7 game code (Verse.PatchOperation and its subclasses):

- Followed: PatchOperationAdd (order Prepend or Append), Insert, Remove, Replace, AttributeSet, AttributeAdd, AttributeRemove,
  Sequence, Conditional (match or nomatch), and FindMod, which is taken as if the mods it looks for are active. A Sequence
  applies every operation in it, where the game stops at the first that fails, so each one is checked.
- An xpath is followed when it starts at Defs (or with //) and ElementTree's XPath can read it: no '|' and no functions. Anything
  else, and any other operation class, is noted, never guessed at.
- A patch that matches nothing fails at load unless its <success> is Always or Invert.

Which patches count is the caller's: `mentions(xpath)` says whether an xpath concerns the Defs being checked, and only those
are reported. Python 3.9 or newer, standard library only: a bundled tool promises 3.9.
"""
from __future__ import annotations

import copy
import re

from .mod_xml import FROM, items, line_of, text


# An xpath that picks one top-level Def by its defName, as most patches begin: answered from an index of the document's Defs by
# defName, with the same result as ElementPath's predicate (a defName child whose whole text is the name).
BY_NAME = re.compile(r'^/?Defs/([A-Za-z_][\w.]*)\[defName=(["\'])([^"\']*)\2\](/.*)?$')


def xpath_targets(document, xpath):
    """What an xpath selects in the combined Defs, or None when it uses XPath this module cannot follow."""
    path = (xpath or '').strip()
    if not path or '|' in path or re.search(r'\w\(', path):
        return None
    if path.startswith('//'):
        path = './/' + path[2:]
    else:
        path = path.lstrip('/')
        if path == 'Defs':
            return [document]
        if not path.startswith('Defs/'):
            return None
        path = './' + path[5:]
    try:
        return document.findall(path)
    except (SyntaxError, KeyError, TypeError):
        return None


class Patcher:
    """Patch operations applied to a combined <Defs> document as the game applies them, in the order given.

    findings lists (severity, source, line, problem): 'error' for a patch that changes nothing, 'note' for one not followed,
    only for xpaths `mentions` accepts. touched maps id(top-level Def) to (source, line) of the first patch that changed it, and
    each element a patch put in carries FROM, its patch file."""

    SIMPLE = {'PatchOperationAdd', 'PatchOperationInsert', 'PatchOperationRemove', 'PatchOperationReplace',
              'PatchOperationAttributeSet', 'PatchOperationAttributeAdd', 'PatchOperationAttributeRemove'}

    def __init__(self, document, mentions=None):
        self.document = document
        self.mentions = mentions if mentions is not None else (lambda xpath: True)
        self.touched, self.findings = {}, []
        self._parents = None  # each element's parent, made once and kept up to date as patches change the document
        self._by_name = None  # (tag, defName) -> the document's top-level Defs, made again when a patch may change it

    def concerns(self, xpath):
        return bool(xpath) and self.mentions(xpath)

    def apply(self, patch, source):
        """Every <Operation> of a <Patch> document, from the file named source."""
        for operation in patch:
            if isinstance(operation.tag, str) and operation.tag == 'Operation':
                self.run(operation, source)

    def run(self, operation, source):
        """One operation; whether it succeeded, as a Sequence or Conditional needs it."""
        kind = operation.attrib.get('Class', '').rsplit('.', 1)[-1]
        xpath = text(operation, 'xpath')
        if kind == 'PatchOperationSequence':
            results = [self.run(li, source) for li in items(operation, 'operations')]
            return all(results)
        if kind == 'PatchOperationFindMod':  # taken as if the mods it looks for are active
            match = operation.find('match')
            return True if match is None else self.run(match, source)
        if kind == 'PatchOperationConditional':
            targets = self.targets(xpath)
            branch = operation.find('match' if targets or targets is None else 'nomatch')
            return True if branch is None else self.run(branch, source)
        if kind not in self.SIMPLE:
            if self.concerns(xpath):
                self.note(operation, source, f'a {kind or "patch"} on {xpath} was not followed')
            return True
        targets = self.targets(xpath)
        if targets is None:
            if self.concerns(xpath):
                self.note(operation, source, f'the patch on {xpath} was not followed: its XPath is beyond this check')
            return True
        if not targets:
            if self.concerns(xpath) and text(operation, 'success', 'Normal') not in ('Always', 'Invert'):
                self.findings.append(('error', source, line_of(operation), f'the patch on {xpath} changes nothing: no Def matches it'))
            return False
        parents = self.parents()
        for target in targets:
            self.change(kind, operation, target, parents.get(target), source)
            top = target
            while parents.get(top) is not None and parents[top] is not self.document:
                top = parents[top]
            if top is not self.document:
                self.touched.setdefault(id(top), (source, line_of(operation)))
        return True

    def targets(self, xpath):
        """What an xpath selects, as xpath_targets says, from the defName index when the xpath begins with one Def (1.239.0)."""
        found = BY_NAME.match((xpath or '').strip())
        if found is None:
            return xpath_targets(self.document, xpath)
        if self._by_name is None:
            self._by_name = {}
            self.index(self.document)
        tag, _, name, rest = found.groups()
        candidates = self._by_name.get((tag, name), [])
        if not rest:
            return list(candidates)
        try:
            return [hit for node in candidates for hit in node.findall('.' + rest)]
        except (SyntaxError, KeyError, TypeError):
            return None

    def index(self, nodes):
        """Add top-level Defs, in document order, to the defName index."""
        for node in nodes:
            for name in node.findall('defName'):
                self._by_name.setdefault((node.tag, ''.join(name.itertext())), []).append(node)

    def keep_index(self, kind, operation, target, parent):
        """Before a change: drop the defName index when it may no longer hold the document's order or names, or take out a
        Def the change removes. Whole Defs appended to the document are added after the change."""
        if self._by_name is None:
            return
        value = operation.find('value')
        names_added = kind == 'PatchOperationAdd' and value is not None and any(node.tag == 'defName' for node in value)
        if target.tag == 'defName' or (names_added and target is not self.document) or (
                parent is self.document and kind in ('PatchOperationInsert', 'PatchOperationReplace')) or (
                target is self.document and kind == 'PatchOperationAdd' and text(operation, 'order') == 'Prepend'):
            self._by_name = None
        elif parent is self.document and kind == 'PatchOperationRemove':
            for name in target.findall('defName'):
                nodes = self._by_name.get((target.tag, ''.join(name.itertext())), [])
                if any(node is target for node in nodes):
                    nodes[:] = [node for node in nodes if node is not target]

    def parents(self):
        """Each element's parent in the document. Made on the first patch that needs it, then changed with the document, so a
        large document (the game's own Defs) is walked once rather than at every operation (1.239.0)."""
        if self._parents is None:
            self._parents = {child: parent for parent in self.document.iter() for child in parent}
        return self._parents

    def placed(self, values, parent):
        """Record where the elements a patch put in now sit."""
        if self._parents is None:
            return
        for value in values:
            self._parents[value] = parent
            for element in value.iter():
                for child in element:
                    self._parents[child] = element

    def values(self, operation, source):
        copies = [copy.deepcopy(node) for node in (operation.find('value') if operation.find('value') is not None else [])]
        for node in copies:
            for element in node.iter():
                element.attrib[FROM] = source
        return copies

    def change(self, kind, operation, target, parent, source):
        order = text(operation, 'order')
        self.keep_index(kind, operation, target, parent)
        if kind == 'PatchOperationAdd':
            values = self.values(operation, source)
            for value in (reversed(values) if order == 'Prepend' else values):
                target.insert(0, value) if order == 'Prepend' else target.append(value)
            self.placed(values, target)
            if target is self.document and self._by_name is not None:
                self.index(values)
        elif kind in ('PatchOperationInsert', 'PatchOperationReplace') and parent is not None:
            at = list(parent).index(target) + (1 if kind == 'PatchOperationInsert' and order == 'Append' else 0)
            values = self.values(operation, source)
            for offset_, value in enumerate(values):
                parent.insert(at + offset_, value)
            self.placed(values, parent)
            if kind == 'PatchOperationReplace':
                parent.remove(target)
        elif kind == 'PatchOperationRemove' and parent is not None:
            parent.remove(target)
        elif kind in ('PatchOperationAttributeSet', 'PatchOperationAttributeAdd'):
            if kind == 'PatchOperationAttributeSet' or text(operation, 'attribute') not in target.attrib:
                target.attrib[text(operation, 'attribute')] = text(operation, 'value', '')
        elif kind == 'PatchOperationAttributeRemove':
            target.attrib.pop(text(operation, 'attribute'), None)

    def note(self, operation, source, problem):
        self.findings.append(('note', source, line_of(operation), problem))
