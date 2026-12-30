"""G14.19 (row D188): whether Claude Code updates this plugin by itself, from planted files of Claude Code's own."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import dashboard as d  # noqa: E402

CAT = "the-catalog"
GITHUB = {"source": "github", "repo": "owner/name"}
ON, OFF, UNREAD = "on in your settings for the catalog", "off in your settings for the catalog", "could not be read"


class Updates(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.system = os.path.join(self.folder, "of-the-system")  # stands in for Claude Code's system folder; not there yet
        place = mock.patch.object(d, "_company_folder", lambda: self.system, create=True)
        place.start()
        self.addCleanup(place.stop)
        os.mkdir(os.path.join(self.folder, "plugins"))
        self.write("plugins/installed_plugins.json", {"version": 2, "plugins": {f"{d.NAME}@{CAT}": [{"scope": "user"}],
                                                                                 "other@elsewhere": [{"scope": "user"}]}})
        self.write("plugins/known_marketplaces.json", {CAT: {"source": GITHUB}, "elsewhere": {"autoUpdate": True}})
        self.write("settings.json", {"extraKnownMarketplaces": {CAT: {"source": {}}}, "env": {"SECRET_NAME": "secret-value"}})

    def write(self, name, what):
        with open(os.path.join(self.folder, name), "w", encoding="utf-8") as f:
            f.write(what if isinstance(what, str) else json.dumps(what))

    def said(self, **env):
        before = {n: os.stat(os.path.join(t, n)).st_mtime_ns for t, _, fs in os.walk(self.folder) for n in fs}
        line = d.update_said(dict(env, CLAUDE_CONFIG_DIR=self.folder))
        self.assertEqual(before, {n: os.stat(os.path.join(t, n)).st_mtime_ns for t, _, fs in os.walk(self.folder) for n in fs})
        self.assertEqual(sum(w in line for w in (" on in your settings", " off ", UNREAD, "not by Claude Code")), 1, line)
        self.assertNotIn("\n", line)
        self.assertNotIn("secret", line.lower())
        self.assertNotIn(self.folder, line)
        return line

    def test_G14_19_a_catalog_a_person_adds_is_off_and_the_line_says_how_to_switch_it_on(self):
        line = self.said()
        self.assertIn(f"{OFF} {CAT}", line)
        for w in ("/plugin", "Marketplaces", f"choose {CAT}", '"Turn on auto-update"'):  # Claude Code 2.1.355's own words
            self.assertIn(w, line)

    def test_G14_19_the_settings_entry_wins_over_claude_codes_own_record_both_ways(self):
        for mine, record, want in ((None, True, ON), (None, False, OFF), (True, None, ON), (True, False, ON),
                                   (False, True, OFF), (False, None, OFF)):
            with self.subTest(settings=mine, record=record):
                self.write("settings.json", {"extraKnownMarketplaces": {CAT: {} if mine is None else {"autoUpdate": mine}}})
                self.write("plugins/known_marketplaces.json", {CAT: dict({"source": GITHUB}, **({} if record is None else {"autoUpdate": record}))})
                self.assertIn(want, self.said())

    def test_G14_19_a_variable_that_stops_every_catalog_is_named_and_the_one_that_keeps_plugins_on_wins(self):
        self.write("plugins/known_marketplaces.json", {CAT: {"autoUpdate": True}})
        for name in ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"):
            self.write("settings.json", {})
            self.assertIn(f"off for every catalog here, because {name} is set", self.said(**{name: "1"}))
            self.assertIn(ON, self.said(**{name: "1", "FORCE_AUTOUPDATE_PLUGINS": "1"}))
            self.assertIn(ON, self.said(**{name: ""}))
            self.write("settings.json", {"env": {name: "true"}})  # Claude Code's own settings set it too
            self.assertIn(f"because {name} is set", self.said())
        self.write("settings.json", {})
        self.assertIn(ON, self.said(DISABLE_AUTOUPDATER="0"))
        self.assertIn("because CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC is set",
                      self.said(CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="0"))  # set at all is enough, by its page

    def test_G14_19_a_file_that_could_not_be_read_is_never_said_as_off(self):
        good = {}
        for n in ("settings.json", "plugins/known_marketplaces.json", "plugins/installed_plugins.json"):
            with open(os.path.join(self.folder, n), encoding="utf-8") as f:
                good[n] = f.read()
        for name in good:
            for bad in ("{", "[]", "[" * 100000):
                with self.subTest(name=name, bad=bad[:3]):
                    self.write(name, bad)
                    line = self.said()
                    self.assertIn(UNREAD, line)
                    self.assertIn(name, line)
            self.write(name, good[name])
        self.write("settings.json", {"extraKnownMarketplaces": {CAT: {"autoUpdate": "yes"}}})
        self.assertIn(UNREAD, self.said())
        os.remove(os.path.join(self.folder, "settings.json"))  # no settings file at all is no error: the default stands
        self.assertIn(OFF, self.said())

    def test_G14_19_the_default_is_off_only_for_a_source_known_as_added_by_hand(self):
        """Claude Code's page: off for a catalog added from GitHub, on for one added from claude.ai."""
        for kind in ("github", "git", "directory", "file"):
            self.write("plugins/known_marketplaces.json", {CAT: {"source": {"source": kind}}})
            self.assertIn(OFF, self.said(), kind)
        for record in ({"source": {"source": "claude.ai"}}, {"source": {"source": "url"}}, {"source": {}}, {"source": "github"}, {}):
            with self.subTest(record=record):
                self.write("plugins/known_marketplaces.json", {CAT: record})
                self.assertIn(UNREAD, self.said())
                self.write("plugins/known_marketplaces.json", {CAT: dict(record, autoUpdate=True)})
                self.assertIn(ON, self.said())  # what a file says needs no default
        self.write("plugins/known_marketplaces.json", {})
        self.assertIn(UNREAD, self.said())

    def test_G14_19_the_first_line_keeps_its_form_and_the_exit_is_0_whatever_the_second_line_says(self):
        def fails(*_):
            raise RuntimeError("planted")
        kinds = {OFF: lambda: None, UNREAD: lambda: self.write("settings.json", "{"),
                 "not by Claude Code": lambda: self.write("plugins/installed_plugins.json", {})}
        for want, make in kinds.items():
            self.setUp()
            make()
            with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.folder}), contextlib.redirect_stdout(io.StringIO()) as out:
                code = d.main(["dashboard.py", "--version"])
            lines = out.getvalue().split("\n")
            self.assertEqual((code, lines[0], len(lines), lines[2]), (0, f"{d.NAME} {d.VERSION}", 3, ""), want)
            self.assertIn(want, lines[1])
        with mock.patch.object(d, "update_switch", fails):
            self.assertIn(UNREAD, self.said())

    def test_G14_19_a_copy_claude_code_did_not_install_says_so_and_two_catalogs_are_not_guessed_between(self):
        self.write("plugins/installed_plugins.json", {"plugins": {"other@elsewhere": [{}]}})
        self.assertIn("not by Claude Code", self.said())
        os.remove(os.path.join(self.folder, "plugins", "installed_plugins.json"))
        self.assertIn("not by Claude Code", self.said())
        self.write("plugins/installed_plugins.json", {"plugins": {f"{d.NAME}@a": [{}], f"{d.NAME}@b": [{}]}})
        self.write("plugins/known_marketplaces.json", {"a": {"source": GITHUB}, "b": {"source": GITHUB, "autoUpdate": True}})
        self.assertIn("more than one catalog", self.said())


    COMPANYS = ("remote-settings.json", "of-the-system/managed-settings.json", "of-the-system/managed-settings.d/20-acme-security.json")
    SHOWN = "Claude Code shows it: type /plugin, open the Marketplaces tab, choose this plugin's catalog."

    def test_G14_19_a_companys_settings_that_bear_on_updates_are_could_not_be_read_with_the_place_that_shows_it(self):
        """The maintainer's ruling of 2026-12-22: they stand above the person's own, and this version does not work out what they say."""
        os.makedirs(os.path.join(self.system, "managed-settings.d"))
        self.assertIn(OFF, self.said())  # the folder alone says nothing
        bearing = ({"extraKnownMarketplaces": {CAT: {"autoUpdate": True}}}, {"extraKnownMarketplaces": {}}, {"a-form-not-known": [{CAT: 1}]},
                   {"env": {"DISABLE_AUTOUPDATER": "secret-value"}}, {"env": {"disable_updates": "1"}}, {"env": {"FORCE_AUTOUPDATE_PLUGINS": "1"}},
                   {"env": {"CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "0"}}, '{"env": {"DISABLE_\\u0055PDATES": "1"}}')
        for name in self.COMPANYS:
            for what in bearing:
                with self.subTest(name=name, what=what):
                    self.write(name, what)
                    for mine in (True, False):  # whatever the person's own settings say
                        self.write("settings.json", {"extraKnownMarketplaces": {CAT: {"autoUpdate": mine}}})
                        line = self.said()
                        self.assertIn(UNREAD, line)
                        self.assertIn("a company's settings", line)
                        self.assertIn(name.split("/")[-1] if "20-" not in name else "managed-settings.d", line)
                        self.assertTrue(line.endswith(self.SHOWN), line)
                        self.assertNotIn("acme", line)  # a file's name there is the company's own text
            self.write(name, {"model": "opus", "permissions": {"deny": ["Read(secret)"]}})  # nothing on updates: read on
            self.assertIn(OFF, self.said())
        for other in ("notes.txt", ".hidden.json"):  # Claude Code passes over these two itself
            self.write("of-the-system/managed-settings.d/" + other, bearing[0])
            self.assertIn(OFF, self.said())

    def test_G14_19_a_companys_settings_that_could_not_be_read_are_said_so_never_as_on_or_off(self):
        os.makedirs(os.path.join(self.system, "managed-settings.d"))
        for name in self.COMPANYS:
            for bad in ("{", "[]", "", "[" * 100000):
                with self.subTest(name=name, bad=bad[:3]):
                    self.write(name, bad)
                    line = self.said()
                    self.assertIn(UNREAD, line)
                    self.assertIn("a company's settings", line)
                    self.assertTrue(line.endswith(self.SHOWN), line)
                    self.assertNotIn("acme", line)
            os.remove(os.path.join(self.folder, name))
            self.assertIn(OFF, self.said())
        with mock.patch.object(d, "list_dir", side_effect=PermissionError(13, "secret")):  # the folder of them, refused
            line = self.said()
        self.assertIn(UNREAD, line)
        self.assertIn("managed-settings.d", line)

    def test_G14_19_the_systems_folder_for_a_companys_settings_is_the_one_claude_codes_page_names(self):
        self.doCleanups()  # the real function again; it only names a folder, it reads nothing
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        for windows, platform, want in ((True, "win32", "C:\\Program Files\\ClaudeCode"), (False, "linux", "/etc/claude-code"),
                                        (False, "darwin", "/Library/Application Support/ClaudeCode")):
            with mock.patch.object(d, "IS_WINDOWS", windows), mock.patch.object(d.sys, "platform", platform):
                self.assertEqual(d._company_folder(), want)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
