"""The kit's assembly reader (dotnet/PhobosModKit.Assemblies): built into the kit's build folder on first use, and again when the
kit's version changes. It reads .NET assemblies through their metadata and method bodies, never loading or running them: Harmony
patches (patches), a type's members (members), and which methods call which (calls). Game-free: a game's adapter chooses the files.
How it is built and found is `dotnet_tools`, shared with the heap reader.

What it could not read is told here for every caller (1.344.1): `unread` says whether a record is a true answer, and one that is not is
never kept as if it were (the file may be held by another program, or half written), but asked about again and said in the report.
"""
from __future__ import annotations

import re
import shutil
import subprocess

from .dotnet_tools import DotnetTool, ToolBuildError

READER_NAME = "PhobosModKit.Assemblies"
BUNDLED_FOLDER = "assemblies"   # inside native.bundled_dir: the reader as an installer brought it (programs bundle, 1.62.0)
NATIVE = "no .NET metadata"     # how the reader says a file is a native DLL (Unreadable.cs)
# Unreadable assemblies named in a limit, and the most of a reason it gives.
NAMED_UNREAD = 3
REASON_LENGTH = 300


class ReaderError(ToolBuildError):
    """The reader could not be built."""


TOOL = DotnetTool(READER_NAME, BUNDLED_FOLDER, "read assemblies", ReaderError)
READER_PROJECT = TOOL.project_file


def reader_folder(environ=None):
    return TOOL.build_folder(environ)


def reader_path(environ=None):
    return TOOL.built_path(environ)


def bundled_reader(environ=None):
    """The reader an installer brought ready-built, or None. It needs only the .NET runtime, and is the kit's own version."""
    return TOOL.bundled_path(environ)


def publish_reader(folder, environ=None, run=subprocess.run, which=shutil.which):
    """Builds the reader for an installer to carry: published into `folder`, needing only the .NET runtime where it runs."""
    TOOL.publish(folder, environ, run, which)


def build_reader(environ=None, run=subprocess.run):
    """Build the C# reader into the kit's build folder. Raises ReaderError without the .NET SDK or on failure."""
    TOOL.build(environ, run)


def ensure_reader(environ=None, run=subprocess.run):
    """The reader's path: the one an installer brought, else the kit's build, built first when it is missing or was built by
    another version of the kit."""
    return TOOL.ensure(environ, run)


def is_native(error):
    """Whether what the reader said of a file is that it is a native DLL: a true answer, which may be kept."""
    return (error or "").startswith(NATIVE)


def unread(record):
    """Why the reader could not read this record's file, or "" where it could or the file is a native DLL."""
    error = record.get("error") or ""
    return "" if is_native(error) else error


def reason(error):
    """A failure in one line: a build's first error where it names one, else its first words."""
    text = str(error).strip()
    named = re.search(r"\berror\b[^:\n]*:[^\n]*", text)
    said = named.group() if named else (text.splitlines() or [type(error).__name__])[0]
    return said[:REASON_LENGTH].rstrip(" .:")


def unread_words(files):
    """{what to call a file: why it could not be read}, in words for a report: the first few named, the rest counted."""
    named = [f"{name} ({reason(error)})" for name, error in list(files.items())[:NAMED_UNREAD]]
    more = len(files) - len(named)
    return ", ".join(named) + (f" and {more} more" if more else "")
