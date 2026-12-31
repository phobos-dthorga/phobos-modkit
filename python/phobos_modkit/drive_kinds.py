"""What a folder or file on a drive is, in plain words, from its name and what stands beside or in it (1.385.0). Game-free.

The table is drive-kinds.json: a new thing to recognise is a row there. A folder is recognised once, by the first row that fits; everything
beneath it counts as part of it, and nothing beneath is looked at again, but for a kind that `holds` things of their own (a git repository,
a synced folder, the installed programs), where what is inside is told apart. So each byte counts under one kind only: the nearest. Files are
looked at one by one only when large (drive_walk.KEEP): there are millions of small ones, and they weigh little.

A kind's words say what the thing is and whether it can come back. They never say it may go: that is Clean up's and the person's.
"""
from __future__ import annotations

import json
from pathlib import Path

TABLE = Path(__file__).with_name("drive-kinds.json")


def table():
    return json.loads(TABLE.read_text(encoding="utf-8"))


class Kinds:
    """The table made ready for a walk, and what each kind came to."""

    def __init__(self, data=None, own=()):
        data = data or table()
        self.kinds = data["kinds"]
        self.own = {str(path).casefold().rstrip("\\/") for path in own}     # the tool kit's own folders on this PC
        self.own_names = {path.replace("\\", "/").rsplit("/", 1)[-1] for path in self.own}
        self.named, self.under, self.has, self.ends = {}, {}, {}, []
        for order, row in enumerate(data["folders"]):
            row = {**row, "order": order}
            if "name" in row:
                self.named.setdefault(row["name"], []).append(row)
            elif "under" in row:
                self.under.setdefault(row["under"].rsplit("/", 1)[-1], []).append(row)
            elif "has" in row:
                self.has.setdefault(row["has"][0], row)
            else:
                self.ends.append(row)
        self.top_files = {name: row["kind"] for row in data["files"] if row.get("top") for name in row["names"]}
        self.endings = {ending: row["kind"] for row in data["files"] for ending in row.get("endings", ())}

    # ---- a folder

    def _fits_above(self, tree, parent, wanted):
        """Whether the folders above, from the nearest up, are those named: "steamapps/common", a "*" standing for any one."""
        for part in reversed(wanted.split("/")):
            if parent <= 0 or (part != "*" and tree.name[parent].casefold() != part):
                return False
            parent = tree.parent[parent]
        return True

    def by_name(self, tree, parent, name, beside):
        """The kind of a folder from its name, where it stands and what stands beside it, before it is listed."""
        if self.closed(tree.near[parent]):
            return None
        low = name.casefold()
        if low in self.own_names and tree.path_of(parent, name).casefold() in self.own:
            return "tool-cache"
        rows = self.named.get(low, ())
        if parent > 0:
            rows = [*rows, *self.under.get(tree.name[parent].casefold(), ())]
        if not rows:
            return None
        near = None
        for row in rows:
            if row.get("top") and parent != 0:
                continue
            if "under" in row and not self._fits_above(tree, parent, row["under"]):
                continue
            if "has" in row:            # settled once it is listed
                continue
            if "beside" in row or "besideEnding" in row:
                near = near if near is not None else {n.casefold() for n in beside}
                if not (near & set(row.get("beside", ()))) and not any(n.endswith(tuple(row.get("besideEnding", ("\0",)))) for n in near):
                    continue
            return row["kind"]
        return None

    def settle(self, tree, folder, listing):
        """A folder's kind from what is in it, where its name said nothing."""
        if tree.kind[folder] is None and not self.closed(tree.near[folder]):
            tree.kind[folder] = self._by_content(tree, folder, listing.names)
            tree.near[folder] = tree.kind[folder] or tree.near[folder]

    def closed(self, kind):
        """Whether everything beneath a folder of this kind is simply part of it."""
        return kind is not None and not self.kinds[kind].get("holds")

    def _by_content(self, tree, folder, names):
        if folder == 0:
            return None
        best = None
        low = [name.casefold() for name in names]
        for row in self.named.get(tree.name[folder].casefold(), ()):
            if "has" in row and set(row["has"]) <= set(low) and (not row.get("top") or tree.parent[folder] == 0):
                best = row
        for name in low:
            row = self.has.get(name)
            if row and set(row["has"]) <= set(low) and (best is None or row["order"] < best["order"]):
                best = row
            elif name.endswith((".db", ".info")):
                for row in self.ends:
                    if name.endswith(row["hasEnding"]) and name.startswith(tuple(row.get("hasStart", ("",)))) and (
                            best is None or row["order"] < best["order"]):
                        best = row
        return best["kind"] if best else None

    # ---- a file

    def of_file(self, name, top=False):
        low = name.casefold()
        if top and low in self.top_files:
            return self.top_files[low]
        dot = low.rfind(".")
        return self.endings.get(low[dot:]) if dot > 0 else None

    def label(self, kind):
        return self.kinds[kind]["label"]

    # ---- the whole

    def totals(self, tree):
        """[(kind or None, bytes)], largest first: each folder's own files under its nearest kind, a large file under its own where the folder
        holds things of their own. Call before the tree is added up."""
        sums = {}
        for kind, room in zip(tree.near, tree.room):
            sums[kind] = sums.get(kind, 0) + room
        for folder, name, room, _ in tree.large:
            kind = None if self.closed(tree.near[folder]) else self.of_file(name, folder == 0)
            if kind:
                sums[tree.near[folder]] -= room
                sums[kind] = sums.get(kind, 0) + room
        sums = {kind: room for kind, room in sums.items() if room > 0}
        return sorted(sums.items(), key=lambda s: (-s[1], s[0] or ""))
