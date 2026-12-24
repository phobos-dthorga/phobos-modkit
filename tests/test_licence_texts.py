"""licence-texts: the texts gathered from made-up packages of every kind, and a refusal where one has none (1.320.0). Every package here
is made up, and cargo and rustc are stand-ins."""
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

import support  # noqa: F401  (puts the kit on the path)
from phobos_modkit import licence_texts as lt

NUSPEC = """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2013/05/nuspec.xsd"><metadata><id>{id}</id><version>1.0.0</version>
<authors>Someone</authors>{licence}<copyright>(c) Someone Ltd</copyright></metadata></package>"""


def put(root, files):
    for name, content in files.items():
        path = Path(root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return Path(root)


class Case(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.here = Path(held.name)


class ReadingTests(Case):
    def test_a_packages_texts_are_its_licences_then_its_notices_with_those_of_what_it_carries(self):
        put(self.here, {"LICENSE-MIT": "mit", "LICENSE-APACHE": "apache", "NOTICE": "notice", "vendor/LICENSE.txt": "vendored",
                        "licenses/LICENSE-d3": "d3", "src/license.rs": "code", "tests/LICENSE": "a test's", "README.md": "read me",
                        "MIT-LICENSE.txt": "other", "UNLICENSE": "un", "node_modules/x/LICENSE": "x's", "licence_key.py": "code"})
        licences, notices = lt.texts_in(self.here)
        self.assertEqual(sorted(licences), ["apache", "d3", "mit", "other", "un", "vendored"])
        self.assertEqual(notices, ["notice"])

    def test_a_notice_alone_is_no_licence(self):
        put(self.here, {"NOTICE": "notice"})
        self.assertEqual(lt._all(lt.texts_in(self.here)), [])
        self.assertEqual(lt._all(lt.texts_in(self.here, "NOTICE")), ["notice"], "unless the package names it as its licence")

    def test_words_are_read_from_whatever_they_were_written_in(self):
        self.assertEqual(lt.words_of("\ufeffa ©\r\nb".encode("utf-8")), "a ©\nb")
        self.assertEqual(lt.words_of("a ©".encode("cp1252")), "a ©")
        self.assertEqual(lt.words_of("a ©".encode("utf-16")), "a ©")
        self.assertEqual(lt.words_of(rb"{\rtf1{\fonttbl{\f0 Arial;}}{\*\gen x}One\par two \'a9 \{3\}}", "n.rtf"), "One\ntwo © {3}")
        self.assertEqual(lt.words_of(b"<html><title>t</title><style>x{}</style><p>One &amp; two</p><pre>three</pre></html>", "a.html").split(),
                         ["One", "&", "two", "three"])


class KindTests(Case):
    def cargo_run(self, crates, deps):
        said = {"packages": [{"id": n, "name": n, "version": "1.0.0", "license": "MIT", "source": None if n == "app" else "registry",
                              "manifest_path": str(self.here / n / "Cargo.toml"), "license_file": None} for n in crates],
                "resolve": {"nodes": [{"id": n, "deps": [{"pkg": d, "dep_kinds": [{"kind": k}]} for d, k in deps.get(n, [])]} for n in crates]}}
        sysroot = put(self.here / "rust", {"share/doc/rust/COPYRIGHT-library.html": "<p>std</p>", "share/doc/rust/licenses/MIT.txt": "mit",
                                           "share/doc/rust/licenses/Apache-2.0.txt": "apache"})

        def run(command, **kwargs):
            out = json.dumps(said) if "metadata" in command else str(sysroot) if "--print" in command else "rustc 1.2.3 (x)"
            return subprocess.CompletedProcess(command, 0, out, "")
        return run

    def test_cargo_takes_what_is_linked_in_and_not_what_only_builds_or_tests(self):
        put(self.here, {f"{n}/LICENSE": n for n in ("used", "deep", "built", "tested", "ours")})
        run = self.cargo_run(["app", "used", "deep", "built", "tested", "ours"],
                             {"app": [("used", None), ("built", "build"), ("tested", "dev"), ("ours", None)], "used": [("deep", None)]})
        found = lt.cargo(self.here / "Cargo.toml", "app", own=["ours"], run=run)
        self.assertEqual([(c.name, c.texts) for c in found], [("deep", ["deep"]), ("used", ["used"])])
        with self.assertRaises(lt.Missing):
            lt.cargo(self.here / "Cargo.toml", "another", run=run)
        library = lt.rust_library(self.here, run)
        self.assertEqual((library.version, library.texts), ("1.2.3", ["std", "mit", "apache"]))

    def test_npm_takes_what_is_not_only_for_development(self):
        put(self.here, {"node_modules/a/LICENSE": "a", "node_modules/a/node_modules/b/LICENSE": "b", "package-lock.json": json.dumps({
            "packages": {"": {"name": "app"}, "node_modules/a": {"version": "1.0.0", "license": "MIT"},
                         "node_modules/a/node_modules/b": {"version": "2.0.0"}, "node_modules/dev": {"version": "1.0.0", "dev": True},
                         "node_modules/left": {"version": "1.0.0"}, "node_modules/mac-only": {"version": "1.0.0", "optional": True}}})})
        self.assertEqual([(c.name, c.version, c.texts) for c in lt.npm(self.here, {"left": "why"})], [("a", "1.0.0", ["a"]), ("b", "2.0.0", ["b"])])
        with self.assertRaisesRegex(lt.Missing, "npm ci"):
            lt.npm(self.here)

    def packages(self):
        mit = '<license type="expression">MIT</license>'
        return put(self.here / "packages", {
            "one/1.0.0/one.nuspec": NUSPEC.format(id="One", licence=mit), "one/1.0.0/NOTICE": "one's notice",
            "two/1.0.0/two.nuspec": NUSPEC.format(id="Two", licence='<license type="file">terms.md</license>'), "two/1.0.0/terms.md": "terms",
            "bare/1.0.0/bare.nuspec": NUSPEC.format(id="Bare", licence='<license type="expression">Apache-2.0</license>')})

    def test_nuget_uses_the_packages_text_and_mits_own_words_only_where_it_names_mit(self):
        packages = self.packages()
        one, two, bare = (lt.nuget(packages / n / "1.0.0") for n in ("one", "two", "bare"))
        self.assertIn("(c) Someone Ltd\n\nPermission is hereby granted", one.texts[0])
        self.assertEqual((one.texts[1], one.note), ("one's notice", lt.STANDARD))
        self.assertEqual((two.texts, two.note), (["terms"], ""))
        self.assertEqual(lt.lacking([one, two, bare]), ["Bare 1.0.0"], "no text is made up for another licence")

    def test_terms_given_by_address_alone_are_taken_only_from_the_packages_named(self):
        address = "<licenseUrl>https://example.com/terms</licenseUrl>"
        put(self.here, {f"{n}/x.nuspec": NUSPEC.format(id=n, licence=address) for n in (lt.ONLY_AN_ADDRESS[0], "Another")})
        named, another = lt.nuget(self.here / lt.ONLY_AN_ADDRESS[0]), lt.nuget(self.here / "Another")
        self.assertIn("https://example.com/terms", named.texts[0])
        self.assertEqual((named.note, another.texts), (lt.BY_ADDRESS, []))

    def test_a_published_tool_says_what_it_carries(self):
        put(self.here, {"tool/Tool.deps.json": json.dumps({"libraries": {
            "Tool/1.0.0": {"type": "project", "path": ""}, "Two/1.0.0": {"type": "package", "path": "two/1.0.0"}}})})
        found = lt.dotnet(self.here / "tool", self.packages(), host=lambda: lt.Component("host", texts=["host"]))
        self.assertEqual([c.name for c in found], ["Two", "host"])

    def test_an_add_ons_assemblies_are_followed_to_their_packages(self):
        packages = self.packages()
        assets = self.here / "project.assets.json"
        assets.write_text(json.dumps({"packageFolders": {str(packages): {}}, "project": {"restore": {"projectPath": "x/Ours.csproj"}},
                                      "libraries": {"Two/1.0.0": {"type": "package", "path": "two/1.0.0", "files": ["lib/net8.0/Two.dll"]}}}),
                          encoding="utf-8")
        vsix = self.here / "a.vsix"
        with zipfile.ZipFile(vsix, "w") as made:
            made.writestr("Ours.dll", b"")
            made.writestr("Two.dll", b"")
        self.assertEqual([c.name for c in lt.extension(vsix, assets)], ["Two"])
        with zipfile.ZipFile(vsix, "a") as made:
            made.writestr("Stranger.dll", b"")
        with self.assertRaisesRegex(lt.Missing, "stranger.dll"):
            lt.extension(vsix, assets)


class WritingTests(Case):
    def test_a_shared_text_is_kept_once_and_everything_comes_back(self):
        made = [lt.Component("a", "1", "MIT", part="P", texts=["same  text", "own"]), lt.Component("b", "2", "MIT", part="P", texts=["same\ntext"])]
        data = lt.as_data(made)
        self.assertEqual((len(data["texts"]), [c["texts"] for c in data["components"]]), (2, [[0, 1], [0]]))
        self.assertEqual([c.texts for c in lt.from_data(data)], [["same  text", "own"], ["same  text"]])
        text = lt.as_text("Title", made)
        self.assertIn("a 1: MIT [1, 2]", text)
        self.assertIn("[1] a 1, b 2", text)

    def repository(self, **changed):
        config = {"schemaVersion": 1, "title": "T", "parts": [
            {"name": "Given", "kind": "given", "components": [{"name": "x", "licence": "MIT", "files": ["x.txt"]}]},
            {"name": "Python", "kind": "wheels", "folder": "runtime", "path": "site"}], **changed}
        return put(self.here / "repo", {lt.CONFIG: json.dumps(config), "x.txt": "x's words", "w.txt": "w's words"})

    def runtime(self, licence=True):
        files = {"site/w-1.dist-info/METADATA": "Name: w\nVersion: 1\nLicense-Expression: MIT\n\nwords"}
        return put(self.here / "runtime", files | ({"site/w-1.dist-info/licenses/LICENSE": "w"} if licence else {}))

    def asked(self, *argv):
        out = io.StringIO()
        code = lt.main([*argv, "--json"], out)
        return code, json.loads(out.getvalue())

    def test_check_says_what_it_could_not_read_and_make_then_writes_nothing(self):
        repo = self.repository()
        code, said = self.asked("check", "--root", str(repo))
        self.assertEqual((code, said["data"]["components"], len(said["data"]["skipped"])), (0, 1, 1))
        code, _ = self.asked("make", "--root", str(repo), "--out", str(self.here / "out"))
        self.assertEqual((code, (self.here / "out").exists()), (1, False))

    def test_make_writes_both_files(self):
        out = self.here / "out"
        code, said = self.asked("make", "--root", str(self.repository()), "--folder", f"runtime={self.runtime()}", "--out", str(out))
        self.assertEqual((code, said["data"]["components"]), (0, 2))
        self.assertIn("x's words", (out / lt.TEXT_FILE).read_text(encoding="utf-8"))
        self.assertEqual(len(json.loads((out / lt.DATA_FILE).read_text(encoding="utf-8"))["texts"]), 2)

    def test_a_missing_text_fails_by_name_and_writes_nothing_until_the_repository_gives_it(self):
        runtime = self.runtime(licence=False)
        argv = ("make", "--root", str(self.repository()), "--folder", f"runtime={runtime}", "--out", str(self.here / "out"))
        code, said = self.asked(*argv)
        self.assertEqual((code, said["data"]["lacking"], (self.here / "out").exists()), (1, ["w 1"], False))
        self.repository(texts={"w": {"file": "w.txt", "note": "from its author"}})
        self.assertEqual(self.asked(*argv)[0], 0)

    def test_a_config_that_cannot_be_read_is_said(self):
        self.assertEqual(self.asked("check", "--root", str(self.here))[0], lt.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
