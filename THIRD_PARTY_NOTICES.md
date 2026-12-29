# Third-party notices

No third-party code is copied into this repository. The Rust tools download these crates from crates.io when
they are built, at the versions `Cargo.lock` pins; their licences are as their authors publish them. Nothing
from any game is included.

## Tools installed at run time, not shipped

[FFmpeg](https://ffmpeg.org/legal.html) is an optional, owner-installed program used to prepare smaller JPEG copies for
Workshop galleries. Its build's LGPL/GPL licence applies. It is invoked as a separate program and is not bundled here.

rimworld-perf installs Microsoft's [dotnet-trace](https://www.nuget.org/packages/dotnet-trace) and
[dotnet-counters](https://www.nuget.org/packages/dotnet-counters) (MIT, part of [dotnet/diagnostics](https://github.com/dotnet/diagnostics))
with `dotnet tool install` into the kit's build folder on first use, and runs them. Nothing of theirs is in this repository.

## The pictures' Python library (Pillow)

Allowed kit-wide for pictures by the owner's choice by card (14 December 2026), first for `workshop-cards`; installed by the person
(`python -m pip install Pillow`) and by CI, never copied into this repository. `png.py` also uses it, with numpy, when both are there.

| Package | Licence | Why it is used |
| --- | --- | --- |
| [Pillow](https://pypi.org/project/pillow/) 12.3.0 ([python-pillow/Pillow](https://github.com/python-pillow/Pillow)) | MIT-CMU | Opens, tints, scales and composes pictures, lays words on them in a font, and writes PNG and JPEG (`workshop-cards`); draws surfaces that repeat (`patterns`); cuts small parts out of pictures (`doc-tables`) |

## The chemistry libraries (substance-estimate)

Allowed for `substance-estimate` alone by the owner's answers by card in phobos-rimworld (24 December 2026, "Estimated by named
methods", through a kit tool; 30 December 2026, "Install pgradd and use it now"). The person installs them (`python -m pip install
rdkit thermo chemicals pgradd`); nothing of them is in this repository, only `substance_methods.py` imports them, and the kit and
its tests run without them. The versions are those the tool was written against on 30 December 2026. **A licence covers the
software, not the figures it works out**, which are the user's own. Values the chemicals library holds come from sources with
terms of their own (the CRC handbook and Yaws' collection among them): the tool marks those, and they are to be read at their
source before one is shipped.

| Package | Licence | Why it is used |
| --- | --- | --- |
| [RDKit](https://www.rdkit.org/) 2026.09.3 ([rdkit/rdkit](https://github.com/rdkit/rdkit)) | BSD-3-Clause, by its package's own description | Reads a structure written as SMILES |
| [thermo](https://pypi.org/project/thermo/) 0.6.1 ([CalebBell/thermo](https://github.com/CalebBell/thermo)) | MIT, © Caleb Bell and contributors | Joback's group method |
| [chemicals](https://pypi.org/project/chemicals/) 1.5.2 ([CalebBell/chemicals](https://github.com/CalebBell/chemicals)) | MIT, © Caleb Bell and contributors | Looks up published values for a molecule |
| [pgradd](https://pypi.org/project/pgradd/) 2.9.14 ([VlachosGroup/PythonGroupAdditivity](https://github.com/VlachosGroup/PythonGroupAdditivity)) | MIT, © 2016 Vlachos Research Group | Benson's group additivity. Its authors ask that work using it cite Wittreich and Vlachos, Computer Physics Communications 273 (2022) 108277, which the tool writes beside every Benson figure |

## The heap reader's package (dotnet/PhobosModKit.Heap)

The kit's one C# package reference (owner's yes, 20 November 2026), restored from NuGet when the reader is built; nothing of it is
in this repository, and an installer's bundle carries the built files.

| Package | Licence | Why it is used |
| --- | --- | --- |
| [Microsoft.Diagnostics.Runtime](https://www.nuget.org/packages/Microsoft.Diagnostics.Runtime) 4.2.751201 (ClrMD, [microsoft/clrmd](https://github.com/microsoft/clrmd)) | MIT | Reads a running .NET program's memory from a snapshot, through the program's own memory-reading library |
| [Microsoft.CodeAnalysis.CSharp](https://www.nuget.org/packages/Microsoft.CodeAnalysis.CSharp) 5.0.0, with Microsoft.CodeAnalysis.Common 5.0.0 (Roslyn, [dotnet/roslyn](https://github.com/dotnet/roslyn)) | MIT | The names reader (1.111.0, read 24 November 2026): reads a C# project's source and says what each name in a file is and where it is declared. Only `dotnet/PhobosModKit.Names` refers to it |

ClrMD brings Microsoft's own packages with it, for fetching symbols and logging: Azure.Core, Azure.Identity, Microsoft.Identity.Client
and its extensions, Microsoft.IdentityModel.Abstractions, Microsoft.Diagnostics.NETCore.Client, Microsoft.Security.AntiSSRF,
System.ClientModel, System.Memory.Data, System.Security.Cryptography.ProtectedData and the Microsoft.Extensions abstractions
(`dotnet list package --include-transitive`, 20 November 2026). Their NuGet pages give the MIT licence; each was not checked
one by one.

## The language server's Python library (lsp serve)

The language server's Python library from outside the standard library (the owner's choice by card, 5 December 2026), installed by the person
into the Python an editor runs (`python -m pip install pygls==3.0.0`); nothing of it is in this repository, and no other command needs
it.

| Package | Licence | Why it is used |
| --- | --- | --- |
| [pygls](https://pypi.org/project/pygls/) 3.0.0 ([openlawlibrary/pygls](https://github.com/openlawlibrary/pygls)) | Apache-2.0 | Speaks the Language Server Protocol for `lsp serve` |
| [lsprotocol](https://pypi.org/project/lsprotocol/) 2025.0.0 ([microsoft/lsprotocol](https://github.com/microsoft/lsprotocol)) | MIT | The protocol's message types, which pygls uses |
| [cattrs](https://pypi.org/project/cattrs/) 26.2.1 and [attrs](https://pypi.org/project/attrs/) 26.1.0 | MIT | What lsprotocol builds its types with (the versions pip chose on 5 December 2026) |

## The editor add-ons (editors/)

Built into files the person installs (a `.vsix` each), never into this repository; the build fetches these.

**VS Code** (`editors/vscode`, `package-lock.json` pins every version): [vscode-languageclient](https://www.npmjs.com/package/vscode-languageclient)
9.0.1 with vscode-jsonrpc, vscode-languageserver-protocol and vscode-languageserver-types (MIT, Microsoft,
[microsoft/vscode-languageserver-node](https://github.com/microsoft/vscode-languageserver-node)), with minimatch and semver (ISC)
and brace-expansion and balanced-match (MIT) as it needs them, bundled into the add-on's one file; `build.py` puts each one's own
licence text in the add-on's `THIRD_PARTY_NOTICES.txt`. Only to build: esbuild (MIT), TypeScript
(Apache-2.0), @vscode/vsce (MIT), @types/vscode and @types/node (MIT).

**Visual Studio** (`editors/visualstudio`): [Microsoft.VisualStudio.Extensibility.Sdk](https://www.nuget.org/packages/Microsoft.VisualStudio.Extensibility.Sdk)
and [.Build](https://www.nuget.org/packages/Microsoft.VisualStudio.Extensibility.Build) 17.14.40608. **Not MIT**: they and the
assemblies they put in the `.vsix` (Microsoft.VisualStudio.Extensibility, .Contracts and .Framework, ProjectSystem.Query, CoreUtility,
Utilities, RemoteControl, ServiceHub.Resources, Imaging.Interop) come under Microsoft's "Visual Studio Add-ons and Extensions" terms
(the packages' `LICENSE.txt`), which every extension of this kind ships with; read them before any Marketplace upload. The rest of
what it carries is MIT (Microsoft.VisualStudio.Composition and Validation, Microsoft.Extensions.DependencyInjection, System.*
packages). Nerdbank.Streams, StreamJsonRpc and Newtonsoft.Json are used but not carried: Visual Studio supplies them.

## Direct dependencies of xml-index

| Crate | Licence | Why it is used |
| --- | --- | --- |
| [quick-xml](https://crates.io/crates/quick-xml) | MIT | Fast streaming XML reading, so a 300 MB save is read in about a second |
| [rusqlite](https://crates.io/crates/rusqlite) | MIT | Writes the SQLite index |
| [libsqlite3-sys](https://crates.io/crates/libsqlite3-sys), with SQLite bundled | MIT; [SQLite](https://www.sqlite.org/copyright.html) is in the public domain | Builds SQLite into the program, so nothing needs installing |
| [serde](https://crates.io/crates/serde) | MIT OR Apache-2.0 | Reads the schema file into typed structures |
| [toml](https://crates.io/crates/toml) | MIT OR Apache-2.0 | The schema file's format |

## Their dependencies

Checked with `cargo metadata` on 7 November 2026; all permit use and redistribution.

| Licence | Crates |
| --- | --- |
| MIT OR Apache-2.0 | ahash, bitflags, cc, cfg-if, equivalent, fallible-iterator, fallible-streaming-iterator, find-msvc-tools, hashbrown, hashlink, indexmap, once_cell, pkg-config, proc-macro2, quote, serde_core, serde_derive, serde_spanned, shlex, smallvec, syn, toml_datetime, toml_edit, toml_write, vcpkg, version_check |
| MIT | winnow |
| Unlicense OR MIT | memchr |
| (MIT OR Apache-2.0) AND Unicode-3.0 | unicode-ident |
| BSD-2-Clause OR Apache-2.0 OR MIT | zerocopy, zerocopy-derive |
