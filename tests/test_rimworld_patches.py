"""rimworld-patches: choosing the assemblies the game loads, and (with the .NET SDK) reading a made-up mod's patches.

The reader and its fixture assembly are built from source in the kit's build folder. Without the .NET SDK the reading
tests are skipped, unless PHOBOS_REQUIRE_NATIVE is set, as for the Rust tools.
"""
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from support import FIXTURES
from phobos_modkit import assemblies, assembly_refs, file_lock, native
from phobos_modkit.games.rimworld import loading, perf_cli, readiness_cli
from phobos_modkit.games.rimworld.mods import ModIndex
from phobos_modkit.games.rimworld.patches import build_reader, mod_assemblies, read_assemblies, reader_path
from phobos_modkit.games.rimworld.patches_cli import EXIT_OK, main

ABOUT = "<ModMetaData><name>{name}</name><packageId>{pid}</packageId></ModMetaData>"
HAVE_DOTNET = shutil.which("dotnet") is not None
REQUIRE = bool(os.environ.get("PHOBOS_REQUIRE_NATIVE"))
FIXTURE_PROJECT = FIXTURES / "dotnet" / "PatchFixture" / "PatchFixture.csproj"


def fixture_dll():
    """Build the fixture assembly (once per run) and return its path."""
    out = native.build_dir() / "dotnet" / "fixtures" / "PatchFixture"
    dll = out / "PatchFixture.dll"
    if not getattr(fixture_dll, "built", False):
        # The gate runs the tests under two Pythons at once, and both build the fixture into the same folders: one waits for the
        # other (1.128.0: "Cannot open PatchFixture.dll for writing" failed gate runs at random).
        with file_lock.held(native.build_dir() / "dotnet" / "PatchFixture.lock", wait_s=300, stale_s=600):
            result = subprocess.run(["dotnet", "build", str(FIXTURE_PROJECT), "-c", "Release", "-o", str(out), "--nologo",
                                     "-v", "q"], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise AssertionError("the fixture did not build:\n" + result.stdout[-2000:])
        fixture_dll.built = True
    return dll


def make_mod(root, folder, name, pid, dlls=(), load_folders=None):
    mod = root / folder
    (mod / "About").mkdir(parents=True)
    (mod / "About" / "About.xml").write_text(ABOUT.format(name=name, pid=pid), encoding="utf-8")
    if load_folders:
        (mod / "LoadFolders.xml").write_text(load_folders, encoding="utf-8")
    for relative, source in dlls:
        target = mod / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if source is None:
            target.write_bytes(b"not a real assembly")
        else:
            shutil.copyfile(source, target)
    return mod


class Choosing(unittest.TestCase):
    def test_the_assemblies_the_game_loads_for_its_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Mods"
            make_mod(root, "A", "Mod A", "a.mod", [("1.7/Assemblies/A.dll", None), ("1.6/Assemblies/Old.dll", None),
                                                   ("1.7/Assemblies/0Harmony.dll", None)])
            make_mod(root, "B", "Mod B", "b.mod", [("Common/Assemblies/B.dll", None), ("Mods/CE/Assemblies/BCe.dll", None)],
                     load_folders="<loadFolders><v1.7><li>Common</li><li IfModActive=\"ceteam.combatextended\">Mods/CE</li>"
                                  "</v1.7></loadFolders>")
            index = ModIndex.scan([("Local", root)])
            active = loading.resolve_active(index.mods, ["a.mod", "b.mod"])
            found = [(entry.mod.package_id, dll.name) for entry, dll in mod_assemblies(active, "1.7")]
        self.assertEqual(found, [("a.mod", "A.dll"), ("b.mod", "B.dll")])


@unittest.skipUnless(HAVE_DOTNET or REQUIRE, "needs the .NET SDK")
class Reading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not reader_path().is_file():
            build_reader()
        cls.dll = fixture_dll()

    def test_every_kind_of_patch_in_the_fixture(self):
        record, = read_assemblies(reader_path(), [str(self.dll)])
        found = {(p["patchClass"].split(".")[-1], p["patchMethod"]): p for p in record["patches"]}
        kill = found[("KillPatch", "Prefix")]
        self.assertEqual((kill["kind"], kill["targetType"], kill["targetMember"], kill["canSkip"], kill["priority"]),
                         ("prefix", "Game.Pawn", "Kill", True, 800))
        self.assertFalse(found[("KillPatch", "Postfix")]["canSkip"])
        self.assertEqual(found[("DownedPatch", "Postfix")]["methodType"], "Getter")
        heal = found[("HealPatch", "Before")]
        self.assertEqual((heal["kind"], heal["argumentTypes"]), ("prefix", ["System.Collections.Generic.List<System.Int32>", "System.Single"]))
        self.assertEqual(found[("HealPatch", "After")]["kind"], "postfix")
        tick = found[("TickPatch", "Postfix")]
        self.assertEqual((tick["targetType"], tick["targetMember"], tick["note"]), ("Game.Map", "Tick", "target read from TargetMethod's code"))
        install = found[("Manual", "AfterInstall")]
        self.assertEqual((install["source"], install["targetType"], install["targetMember"]), ("call", "Other.Bridge", "Install"))
        downed = found[("Manual", "DownedPrefix")]
        self.assertEqual((downed["kind"], downed["targetType"], downed["methodType"]), ("prefix", "Game.Pawn", "Getter"))
        # A bool prefix applied by hand may skip the original, as an attribute's does (1.215.0, NF5).
        self.assertTrue(downed["canSkip"])
        freezer = found[("Manual", "Kill_PreFix")]
        self.assertEqual((freezer["kind"], freezer["targetType"], freezer["targetMember"], freezer["canSkip"]),
                         ("prefix", "Game.Pawn", "Kill", True))
        self.assertFalse(install["canSkip"])
        self.assertNotIn(("NotAPatch", "Postfix"), found)

    def test_a_file_that_is_not_an_assembly_is_an_error_not_a_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            junk = Path(tmp) / "junk.dll"
            junk.write_bytes(b"MZ but nothing else")
            records = read_assemblies(reader_path(), [str(junk), str(self.dll)])
        self.assertIn("error", records[0])
        self.assertTrue(records[1]["patches"])

    def test_only_a_whole_native_file_is_called_native(self):
        """1.344.1: a file of zeros was "a native DLL", and one with its tail still zeros an assembly with no name and no error, so both
        were kept as true answers."""
        whole = self.dll.read_bytes()
        header = bytearray(1024)     # a program file by its headers, with no .NET part: "MZ", then "PE" for x64 with one section
        header[0:2], header[60] = b"MZ", 64
        header[64:88] = b"PE\0\0" + (0x8664).to_bytes(2, "little") + b"\x01" + bytes(13) + (240).to_bytes(2, "little") + b"\x22\x20"
        header[88:90], header[196:200] = b"\x0b\x02", (16).to_bytes(4, "little")
        header[328:352] = b".text\0\0\0" + b"".join(n.to_bytes(4, "little") for n in (512, 4096, 512, 512))
        files = {"zeros": bytes(len(whole)), "native": bytes(header)}
        files.update({f"half{n}": whole[:len(whole) * n // 40] + bytes(len(whole) - len(whole) * n // 40) for n in range(1, 40)})
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / f"{name}.dll" for name in files]
            for path, data in zip(paths, files.values(), strict=True):
                path.write_bytes(data)
            for command in ("refs", "patches"):
                result = subprocess.run([str(reader_path()), command, *map(str, paths)], capture_output=True, check=False)
                records = {Path(r["path"]).stem: r for r in map(json.loads, result.stdout.decode("utf-8").splitlines())}
                self.assertEqual([n for n, r in records.items() if assemblies.is_native(r.get("error"))], ["native"])
                self.assertEqual(assemblies.unread(records["native"]), "")
                self.assertIn("not a whole program file", assemblies.unread(records["zeros"]))
                self.assertEqual([n for n, r in records.items() if not r.get("error") and not r["assembly"]], [])

    def install(self, root, dlls):
        """A made-up install with one mod holding these DLLs; returns the arguments naming it."""
        make_mod(root / "RimWorld" / "Mods", "Fixture", "Fixture Mod", "fixture.mod", dlls)
        (root / "Config").mkdir()
        (root / "Config" / "ModsConfig.xml").write_text("<ModsConfigData><version>1.7.1 rev1</version><activeMods>"
                                                        "<li>fixture.mod</li></activeMods></ModsConfigData>", encoding="utf-8")
        return ["--game", str(root / "RimWorld"), "--workshop", str(root / "none"), "--config", str(root / "Config"), "--cache",
                str(root / "cache")]

    def test_an_assembly_that_could_not_be_read_is_said_in_every_report_and_read_once_it_can_be(self):
        """The fault forced (1.344.1): a DLL half written when it was read, then whole with the same size and time. `who` answered
        "No active mod patches Pawn.Kill" and kept saying it."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            common = self.install(root, [("1.7/Assemblies/PatchFixture.dll", self.dll)])
            dll = root / "RimWorld" / "Mods" / "Fixture" / "1.7" / "Assemblies" / "PatchFixture.dll"
            whole, at = dll.read_bytes(), dll.stat().st_mtime_ns

            def put(data):
                dll.write_bytes(data)
                os.utime(dll, ns=(at, at))

            def ask(*args, command=main):
                out = io.StringIO()
                self.assertEqual(command([*args, *common, "--json"], environ={}, out=out), EXIT_OK)
                return json.loads(out.getvalue())

            said = "1 of the active mods' 1 assemblies could not be read"
            put(whole[:4096] + bytes(len(whole) - 4096))
            (root / "repo").mkdir()
            for report in (("summary",), ("who", "Pawn.Kill"), ("mod", "Fixture*"), ("hotspots",),
                           ("targets", "--root", str(root / "repo"))):
                found = ask(*report)
                self.assertEqual(len([limit for limit in found["data"]["limits"] if said in limit]), 1, report)
                self.assertIn("Fixture Mod's PatchFixture.dll (", json.dumps(found["report"]), report)
            self.assertIn(said, json.dumps(ask(command=readiness_cli.main)["report"]))
            lookup = perf_cli.patch_lookup_for(argparse.Namespace(cache=str(root / "cache")), {}, None)
            self.assertIn(said, lookup.limits[0])
            put(whole)
            found = ask("who", "Pawn.Kill")
            self.assertEqual(found["data"]["limits"], [])
            self.assertIn("3 patches from 1 mods.", json.dumps(found["report"]))
            after = json.dumps(ask(command=readiness_cli.main)["report"])
            self.assertNotIn("could not be read", after)
            self.assertIn("Nothing changed.", after, "the count missing before is no change")

    @unittest.skipUnless(os.name == "nt", "only Windows lets a program keep others from reading its file")
    def test_an_assembly_another_program_holds_is_read_once_let_go(self):
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        with tempfile.TemporaryDirectory() as tmp:
            held = Path(tmp) / "Held.dll"
            shutil.copyfile(self.dll, held)
            environ = {**os.environ, "PHOBOS_MODKIT_CACHE": str(Path(tmp) / "cache")}
            write, nobody_else, existing = 0x40000000, 0, 3
            handle = ctypes.c_void_p(kernel.CreateFileW(str(held), write, nobody_else, None, existing, 0, None))
            try:
                found, unread = assembly_refs.read_references([held], environ)
            finally:
                kernel.CloseHandle(handle)
            self.assertEqual((found, list(unread)), ({}, [str(held)]))
            found, unread = assembly_refs.read_references([held], environ)
            self.assertEqual((found[str(held)]["assembly"], unread), ("PatchFixture", {}))

    def test_the_command_on_a_made_up_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game = root / "RimWorld"
            make_mod(game / "Mods", "Fixture", "Fixture Mod", "fixture.mod", [("1.7/Assemblies/PatchFixture.dll", self.dll)])
            config = root / "Config"
            config.mkdir()
            (config / "ModsConfig.xml").write_text("<ModsConfigData><version>1.7.1 rev1</version><activeMods>"
                                                   "<li>fixture.mod</li></activeMods></ModsConfigData>", encoding="utf-8")
            common = ["--game", str(game), "--workshop", str(root / "none"), "--config", str(config), "--cache", str(root / "cache"),
                      "--no-redact"]
            out = io.StringIO()
            self.assertEqual(main(["who", "Pawn.Kill"] + common, environ={}, out=out), EXIT_OK)
            text = out.getvalue()
            self.assertIn("3 patches from 1 mods.", text)   # 1.215.0: the hand-applied Kill_PreFix too
            self.assertIn("may skip the original; priority 800", text)
            out = io.StringIO()
            main(["summary"] + common, environ={}, out=out)
            self.assertIn("Read now: 0 assemblies; 1 unchanged", out.getvalue())


if __name__ == "__main__":
    unittest.main()
