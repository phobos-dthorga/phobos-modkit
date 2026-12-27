"""rimworld-sources and the keyless GitHub client: links, checking a repository against a package ID, the cache, the
rate limit and the register. GitHub and Steam are made-up answers here; nothing reaches the network."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import support  # noqa: F401  (the package on the import path)
from phobos_modkit.github import API, RAW, Client, RateLimited, links
from phobos_modkit.games.rimworld.sources_cli import (DOCUMENTS_NOTE, EXIT_OK, OWNERS_PLACE, WIDER_PLACE, WIDER_RESULTS,
                                                     documents_only, main, name_match, search_terms)

ABOUT = "<ModMetaData><name>{name}</name><packageId>{pid}</packageId>{extra}</ModMetaData>"


def about(pid, extra=""):
    return ABOUT.format(name=pid, pid=pid, extra=extra)


def search_page(query, count=3):
    return f"{API}/search/repositories?q={query.replace(' ', '%20')}&per_page={count}"


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class FakeGitHub:
    """URL -> (status, body); anything not listed is a 404. Counts the calls."""

    def __init__(self, pages=None, limit_after=None):
        self.pages = dict(pages or {})
        self.calls = []
        self.limit_after = limit_after

    def repo(self, name, root_about=None, tree=None, branch="main", pushed="2026-11-01T00:00:00Z", licence="MIT"):
        self.pages[f"{API}/repos/{name}"] = json.dumps({"full_name": name, "html_url": f"https://github.com/{name}",
                                                        "pushed_at": pushed, "archived": False, "default_branch": branch,
                                                        "license": {"spdx_id": licence}})
        if root_about is not None:
            self.pages[f"{RAW}/{name}/HEAD/About/About.xml"] = root_about
        if tree is not None:
            self.pages[f"{API}/repos/{name}/git/trees/{branch}?recursive=1"] = json.dumps(
                {"tree": [{"path": p, "type": "blob"} for p in tree]})
            for path, text in tree.items():
                self.pages[f"{RAW}/{name}/{branch}/{path}"] = text

    def __call__(self, url):
        self.calls.append(url)
        if self.limit_after is not None and len(self.calls) > self.limit_after:
            return 403, b"rate limited", {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"}
        if url in self.pages:
            return 200, self.pages[url].encode("utf-8"), {}
        return 404, b"", {}


def steam(descriptions):
    """A made-up Steam details API answering with these descriptions by Workshop ID."""
    def post(url, data):
        ids = [v for k, v in data.items() if k.startswith("publishedfileids")]
        details = [{"publishedfileid": i, "result": 1, "title": i, "creator": "1", "description": descriptions.get(i, "")} for i in ids]
        return 200, json.dumps({"response": {"publishedfiledetails": details}}).encode("utf-8")
    return post


class LinkTests(unittest.TestCase):
    def test_links_keep_owner_and_repository_only(self):
        text = ("See https://github.com/Dubwise56/Rimefeller/wiki and [url=https://github.com/a-b/c.d.git]x[/url], "
                "again github.com/a-b/C.D, and https://github.com/orgs/someone")
        self.assertEqual(links(text), ["Dubwise56/Rimefeller", "a-b/c.d"])


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"

    def tearDown(self):
        self.tmp.cleanup()

    def test_an_answer_and_a_missing_file_are_both_cached(self):
        fake = FakeGitHub({f"{RAW}/a/b/HEAD/About/About.xml": about("x")})
        client = Client(self.cache, get=fake, sleep=lambda s: None)
        self.assertIsNotNone(client.raw("a/b", "HEAD", "About/About.xml"))
        self.assertIsNone(client.raw("a/c", "HEAD", "About/About.xml"))
        again = Client(self.cache, get=fake, sleep=lambda s: None)
        again.raw("a/b", "HEAD", "About/About.xml")
        again.raw("a/c", "HEAD", "About/About.xml")
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(again.reused, 2)

    def test_the_rate_limit_stops_further_calls_and_says_so(self):
        fake = FakeGitHub(limit_after=0)
        client = Client(self.cache, get=fake, sleep=lambda s: None)
        with self.assertRaises(RateLimited):
            client.repository("a/b")
        with self.assertRaises(RateLimited):
            client.repository("a/c")
        self.assertEqual(len(fake.calls), 1)

    def test_search_terms_drop_bracketed_tags(self):
        class Mod:
            name, package_id = "[sbz] Fridge (Continued)", "sbz.fridge"
        self.assertEqual(search_terms(Mod), "fridge rimworld")

    def test_search_terms_drop_marks_that_empty_a_search(self):
        class Mod:
            package_id = "some.mod"
        for name, terms in (("Bright Copper 2: ReForged", "bright copper 2 reforged"), ("Bright - Copper", "bright copper"),
                            ("Bright \u2014 Copper", "bright copper"), ("Copper & Tin/Zinc, \"Alloys\"!", "copper tin zinc alloys"),
                            ("The Smith's Forge", "the smith forge"), ("The Smith\u2019s Forge", "the smith forge"),
                            ("Copper NOT Tin", "copper not tin"), ("\u94dc\u2014\u2014\u9521", "\u94dc \u9521"), ("[x] !", "some.mod")):
            Mod.name = name
            self.assertEqual(search_terms(Mod), f"{terms} rimworld")


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.project = root / "project"
        write(self.project / "mods" / "Ours" / "About" / "About.xml",
              ABOUT.format(name="Ours", pid="our.mod", extra="<loadAfter><li>linked.mod</li><li>workshop.mod</li>"
                                                             "<li>mono.mod</li><li>searched.mod</li><li>closed.mod</li></loadAfter>"))
        game = root / "steamapps" / "common" / "RimWorld"
        write(game / "Assembly-CSharp.dll", "x")
        shop = root / "steamapps" / "workshop" / "content" / "294100"
        # Its About.xml links Harmony's repository (another mod) before its own.
        write(shop / "1" / "About" / "About.xml",
              about("linked.mod", "<description>Needs https://github.com/pardeike/HarmonyRimWorld</description>"
                                  "<url>https://github.com/me/Linked</url>"))
        write(shop / "2" / "About" / "About.xml", about("workshop.mod"))
        write(shop / "3" / "About" / "About.xml", about("mono.mod", "<url>https://github.com/team/AllMods/tree/main</url>"))
        write(shop / "4" / "About" / "About.xml", ABOUT.format(name="Searched Mod", pid="searched.mod", extra=""))
        write(shop / "5" / "About" / "About.xml", about("closed.mod"))
        write(root / "Config" / "ModsConfig.xml", "<ModsConfigData><version>1.7.5013 rev95</version><activeMods>"
              "<li>ludeon.rimworld</li><li>linked.mod</li><li>workshop.mod</li><li>mono.mod</li><li>searched.mod</li>"
              "<li>closed.mod</li></activeMods></ModsConfigData>")
        self.fake = FakeGitHub()
        self.fake.repo("pardeike/HarmonyRimWorld", root_about=about("brrainz.harmony"))
        self.fake.repo("me/Linked", root_about=about("linked.mod"))
        self.fake.repo("you/FromWorkshop", root_about=about("workshop.mod"))
        self.fake.repo("team/AllMods", tree={"Mono/About/About.xml": about("mono.mod"), "Other/About/About.xml": about("other")})
        self.fake.pages[search_page("searched mod rimworld")] = json.dumps(
            {"items": [{"full_name": "found/SearchedMod"}]})
        self.fake.repo("found/SearchedMod", root_about=about("searched.mod"))
        self.fake.pages[search_page("closed mod rimworld")] = json.dumps({"items": []})
        self.post = steam({"2": "Source: [url=https://github.com/you/FromWorkshop]GitHub[/url]"})
        self.argv = ["--root", str(self.project), "--game", str(game), "--workshop", str(shop), "--config", str(root / "Config"),
                     "--cache", str(root / "cache"), "--no-redact"]

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, extra=(), fake=None):
        out = io.StringIO()
        code = main(self.argv + list(extra), environ={}, out=out, get=fake or self.fake, post=self.post,
                    sleep=lambda s: None, clock=lambda: 1_800_000_000)
        return code, out.getvalue()

    def test_each_mod_is_confirmed_from_the_cheapest_place_that_holds_it(self):
        code, text = self.run_main(["--write"])
        self.assertEqual(code, EXIT_OK, text)
        self.assertIn("5 mods: 4 with a confirmed public repository, 0 with only unconfirmed candidates, 1 with none found", text)
        register = json.loads((self.project / "config" / "source-repos.json").read_text(encoding="utf-8"))["mods"]
        self.assertEqual(register["linked.mod"]["repository"], "https://github.com/me/Linked")
        self.assertEqual(register["linked.mod"]["found"], "About.xml")
        self.assertEqual(register["linked.mod"]["candidates"][0]["note"], "it is brrainz.harmony's repository")
        self.assertEqual(register["workshop.mod"]["found"], "Workshop page")
        self.assertEqual(register["mono.mod"]["confirmed"], "Mono/About/About.xml")
        self.assertEqual(register["searched.mod"]["found"], "GitHub search")
        self.assertEqual(register["searched.mod"]["licence"], "MIT")
        self.assertFalse(register["closed.mod"]["repository"])
        self.assertIn("closed.mod", text)

    def test_a_search_is_made_only_when_no_link_holds_the_mod(self):
        self.run_main()
        searches = [u for u in self.fake.calls if "/search/" in u]
        # The searched mod and the closed one, which gets the wider search too; never the three found by links.
        self.assertEqual(searches, [search_page("searched mod rimworld"), search_page("closed mod rimworld"),
                                    search_page("closed", WIDER_RESULTS)])

    def test_the_register_spares_confirmed_mods_a_second_look(self):
        self.run_main(["--write"])
        fresh = FakeGitHub()
        code, text = self.run_main(["--refresh"], fake=fresh)
        self.assertIn("4 taken from the register", text)
        self.assertFalse([u for u in fresh.calls if "me/Linked" in u])

    def register(self):
        return json.loads((self.project / "config" / "source-repos.json").read_text(encoding="utf-8"))["mods"]

    def test_documents_only_shipped_source_and_the_last_update_are_recorded(self):
        self.fake.repo("dev/Papers", tree={"README.md": "x", "Hooks.md": "x", "LICENSE": "x"})
        shop = self.project.parent / "steamapps" / "workshop" / "content" / "294100"
        write(shop / "5" / "About" / "About.xml", about("closed.mod", "<url>https://github.com/dev/Papers</url>"))
        write(shop / "5" / "Source" / "One.cs", "class One { }")
        write(shop / "5" / "Source" / "obj" / "Made.cs", "class Made { }")
        code, text = self.run_main(["--write"])
        self.assertEqual(code, EXIT_OK, text)
        row = self.register()["closed.mod"]
        self.assertEqual(row["candidates"][0]["note"], DOCUMENTS_NOTE)
        self.assertEqual((row["confirmed"], row["shipped"]), ("", 1))

    def test_documents_only_needs_documents_and_no_code(self):
        self.assertTrue(documents_only(["README.md", "a/Guide.md", "LICENSE", "pic.png"]))
        self.assertFalse(documents_only(["README.md", "Source/A.cs"]))
        self.assertFalse(documents_only(["README.md", "Defs/A.xml"]))
        self.assertFalse(documents_only([]))

    def test_installed_takes_in_mods_switched_off_and_names_those_not_here(self):
        shop = self.project.parent / "steamapps" / "workshop" / "content" / "294100"
        write(shop / "6" / "About" / "About.xml", about("off.mod"))
        write(self.project / "mods" / "Ours" / "LoadFolders.xml", "<loadFolders><v1.7><li IfModActive=\"Off.Mod\">a</li>"
              "<li IfModActive=\"gone.mod\">b</li><li IfModActive=\"ludeon.rimworld.biotech\">c</li></v1.7></loadFolders>")
        self.run_main(["--write"])
        self.assertNotIn("off.mod", self.register())
        self.run_main(["--write", "--installed"])
        rows = self.register()
        self.assertTrue(rows["off.mod"]["checked"])
        self.assertEqual(rows["gone.mod"]["missing"], "not installed when last looked")
        self.assertNotIn("ludeon.rimworld.biotech", rows)

    def test_a_known_authors_other_repositories_are_checked_by_name_and_package_id(self):
        shop = self.project.parent / "steamapps" / "workshop" / "content" / "294100"
        write(shop / "5" / "About" / "About.xml", ABOUT.format(name="The Closed Door", pid="closed.mod", extra=""))
        self.fake.pages[f"{API}/users/me/repos?per_page=100&page=1"] = json.dumps(
            [{"full_name": "me/Closed-Door-Extras"}, {"full_name": "me/Closed-Door"}, {"full_name": "me/Else"}])
        self.fake.repo("me/Closed-Door-Extras", root_about=about("extras.mod"))
        self.fake.repo("me/Closed-Door", root_about=about("Closed.Mod"))
        self.run_main(["--write"])
        row = self.register()["closed.mod"]
        self.assertEqual((row["repository"], row["found"]), ("https://github.com/me/Closed-Door", OWNERS_PLACE))
        self.assertFalse([u for u in self.fake.calls if "me/Else" in u])

    def rename_closed(self, name):
        shop = self.project.parent / "steamapps" / "workshop" / "content" / "294100"
        write(shop / "5" / "About" / "About.xml", ABOUT.format(name=name, pid="closed.mod", extra=""))

    def test_a_mod_with_a_colon_in_its_name_is_found(self):
        self.rename_closed("Closed Door 2: ReOpened")
        self.fake.pages[search_page("closed door 2 reopened rimworld")] = json.dumps({"items": [{"full_name": "far/ClosedDoor2"}]})
        self.fake.repo("far/ClosedDoor2", root_about=about("Closed.Mod"))
        self.run_main(["--write"])
        row = self.register()["closed.mod"]
        self.assertEqual((row["repository"], row["found"]), ("https://github.com/far/ClosedDoor2", "GitHub search"))

    def test_the_wider_search_follows_a_first_one_that_found_only_others(self):
        self.rename_closed("The Closed Door - Chapter 1")
        self.fake.pages[search_page("the closed door chapter 1 rimworld")] = json.dumps({"items": [{"full_name": "else/AddOn"}]})
        self.fake.repo("else/AddOn", root_about=about("addon.mod"))
        # GitHub's first, the source, before a shorter-named copy; an unlike name is never opened.
        self.fake.pages[search_page("closed door", WIDER_RESULTS)] = json.dumps({"items": [
            {"full_name": "else/Nothing"}, {"full_name": "the-author/ClosedDoor"}, {"full_name": "z/ClosedDoor"}]})
        self.fake.repo("the-author/ClosedDoor", root_about=about("closed.mod"))
        self.fake.repo("z/ClosedDoor", root_about=about("closed.mod"))
        self.run_main(["--write"])
        row = self.register()["closed.mod"]
        self.assertEqual((row["repository"], row["found"]), ("https://github.com/the-author/ClosedDoor", WIDER_PLACE))
        self.assertEqual([c["repository"] for c in row["candidates"]], ["else/AddOn"])
        self.assertFalse([u for u in self.fake.calls if "else/Nothing" in u or "z/ClosedDoor" in u])

    def test_the_wider_search_never_confirms_another_package(self):
        self.rename_closed("Closed Door")
        self.fake.pages[search_page("closed door", WIDER_RESULTS)] = json.dumps({"items": [{"full_name": "z/ClosedDoor"}]})
        self.fake.repo("z/ClosedDoor", root_about=about("another.mod"))
        self.run_main(["--write"])
        self.assertFalse(self.register()["closed.mod"]["confirmed"])

    def test_no_search_makes_no_wider_one_either(self):
        self.run_main(["--no-search"])
        self.assertFalse([u for u in self.fake.calls if "/search/" in u])

    def test_names_are_matched_by_whole_words(self):
        self.assertEqual(name_match("The Dead Man's Switch", "x/Dead-Man-Switch"), 1)
        self.assertEqual(name_match("[sbz] Fridge", "x/Lamps"), 0)

    def test_an_older_confirmed_row_learns_whether_issues_are_open(self):
        self.run_main(["--write"])
        path = self.project / "config" / "source-repos.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["mods"]["linked.mod"]["issues"]
        path.write_text(json.dumps(data), encoding="utf-8")
        self.run_main(["--write"])
        self.assertIs(self.register()["linked.mod"]["issues"], False)

    def test_hand_written_notes_are_kept(self):
        self.run_main(["--write"])
        path = self.project / "config" / "source-repos.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["mods"]["closed.mod"]["notes"] = {"note": "ask on Discord"}
        path.write_text(json.dumps(data), encoding="utf-8")
        self.run_main(["--write", "--recheck"])
        self.assertEqual(self.register()["closed.mod"]["notes"], {"note": "ask on Discord"})

    def unnamed(self, name, tree, truncated=False):
        """A repository GitHub names no licence for, holding these files."""
        self.fake.repo(name, root_about=self.fake.pages[f"{RAW}/{name}/HEAD/About/About.xml"], licence="")
        self.fake.pages[f"{API}/repos/{name}/git/trees/HEAD?recursive=1"] = json.dumps(
            {"tree": [{"path": p, "type": "blob"} for p in tree], "truncated": truncated})
        for path, text in tree.items():
            self.fake.pages[f"{RAW}/{name}/HEAD/{path}"] = text

    def licence(self, package_id, *extra):
        code, text = self.run_main(["--write", *extra])
        self.assertEqual(code, EXIT_OK, text)
        return self.register()[package_id]["licence_read"]

    def test_a_licence_github_does_not_name_is_read_from_the_readme(self):
        self.unnamed("me/Linked", {"README.md": "### License\nThis mod is used under [CC](https://creativecommons.org/licenses/by-nc-sa/4.0/)."})
        read = self.licence("linked.mod")
        self.assertEqual((read["state"], read["licence"], read["place"]), ("named", "CC-BY-NC-SA-4.0", "README.md"))
        self.assertIn("used under", read["words"])
        self.assertNotIn("licence_read", self.register()["workshop.mod"])   # GitHub names that one's

    def test_then_from_the_mods_folder_and_the_workshop_page(self):
        self.unnamed("me/Linked", {"README.md": "# Linked"})
        self.post = steam({"1": "[url=https://creativecommons.org/licenses/by-nc-nd/4.0/](CC BY-NC-ND 4.0)[/url]"})
        self.assertEqual(self.licence("linked.mod")["place"], "Workshop page")
        shop = self.project.parent / "steamapps" / "workshop" / "content" / "294100"
        write(shop / "5" / "Sounds" / "LICENSE.txt", "Creative Commons Attribution 4.0 International")
        read = self.licence("closed.mod", "--recheck")
        self.assertEqual((read["state"], read["place"]), ("part", "the mod's folder: Sounds/LICENSE.txt"))

    def test_none_is_said_only_when_every_place_was_read(self):
        self.unnamed("me/Linked", {"README.md": "# Linked"})
        self.assertEqual(self.licence("linked.mod")["state"], "none")
        self.unnamed("me/Linked", {"README.md": "# Linked"}, truncated=True)
        read = self.licence("linked.mod", "--recheck", "--refresh")
        self.assertEqual((read["state"], read["place"]), ("unread", "the repository's list of files"))

    def test_a_workshop_page_steam_no_longer_gives_was_not_read(self):
        def gone(url, data):
            ids = [v for k, v in data.items() if k.startswith("publishedfileids")]
            return 200, json.dumps({"response": {"publishedfiledetails": [{"publishedfileid": i, "result": 9} for i in ids]}}).encode()
        self.post = gone
        read = self.licence("closed.mod")
        self.assertEqual((read["state"], read["place"]), ("unread", "Workshop page"))

    def test_a_licence_file_github_does_not_recognise_has_terms_to_read(self):
        self.unnamed("me/Linked", {"LICENSE": "Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International\n\nOne more term."})
        page = json.loads(self.fake.pages[f"{API}/repos/me/Linked"])
        self.fake.pages[f"{API}/repos/me/Linked"] = json.dumps({**page, "license": {"spdx_id": "NOASSERTION"}})
        read = self.licence("linked.mod")
        self.assertEqual((read["state"], read["licence"]), ("terms", "CC-BY-NC-ND-4.0"))

    def test_an_older_row_is_read_once_and_a_failed_read_keeps_the_last(self):
        self.unnamed("me/Linked", {"README.md": "This mod is licensed under CC BY 4.0."})
        first = self.licence("linked.mod")
        limited = FakeGitHub(self.fake.pages, limit_after=0)
        self.run_main(["--write"], fake=limited)
        self.assertFalse(limited.calls and [u for u in limited.calls if "me/Linked" in u])
        self.run_main(["--write", "--recheck", "--refresh"], fake=limited)
        self.assertEqual(self.register()["linked.mod"]["licence_read"], first)

    def test_a_linked_repository_not_confirmed_never_names_the_mods_licence(self):
        self.fake.repo("dev/Papers", tree={"README.md": "This work is licensed under CC BY 4.0"})
        self.fake.pages[f"{API}/repos/dev/Papers/git/trees/HEAD?recursive=1"] = json.dumps(
            {"tree": [{"path": "README.md", "type": "blob"}]})
        self.fake.pages[f"{RAW}/dev/Papers/HEAD/README.md"] = "This work is licensed under CC BY 4.0"
        shop = self.project.parent / "steamapps" / "workshop" / "content" / "294100"
        write(shop / "5" / "About" / "About.xml", about("closed.mod", "<url>https://github.com/dev/Papers</url>"))
        read = self.licence("closed.mod")
        self.assertEqual((read["state"], read["place"]), ("part", "dev/Papers: README.md"))

    def test_a_limited_run_records_every_mod_and_looks_at_the_rest_first_next_time(self):
        self.run_main(["--write"], fake=FakeGitHub(self.fake.pages, limit_after=3))
        rows = self.register()
        self.assertEqual(len(rows), 5)
        waiting = [k for k, r in rows.items() if r.get("missing")]
        self.assertTrue(waiting)
        self.run_main(["--write"])
        self.assertFalse([k for k, r in self.register().items() if r.get("missing")])

    def test_a_rate_limit_keeps_what_was_found_and_says_what_is_left(self):
        limited = FakeGitHub(self.fake.pages, limit_after=3)
        code, text = self.run_main(fake=limited)
        self.assertEqual(code, EXIT_OK, text)
        self.assertIn("limiting keyless requests", text)
        self.assertIn("Not looked up yet", text)


if __name__ == "__main__":
    unittest.main()
