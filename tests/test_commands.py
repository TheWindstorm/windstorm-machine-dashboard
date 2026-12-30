"""G13.7: a question for help does nothing, and a word a command does not know stops it before its first read or write.

Every command runs here through the tool's own main, in a made home with the dashboard's folder in it, on a planted
root: the home's files are read by name and bytes before and after. What a command would reach (the collector, the
drawing, the page, the uninstall) is counted as well, so a run that acts and leaves no trace is seen too."""
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TOP, "scripts"))
import dashboard as d  # noqa: E402

# every command this version has, each with the words it knows
KNOWN = {"--version": [], "collect": ["--now", "--if-made"], "show": ["--line", "--full", "--width"], "page": [],
         "uninstall": ["--folder"]}


class Page:
    """The page's stand-in: what the real one does to the folder first, and no listener."""
    made = None

    def __init__(self, folder, say=None):
        Page.made("page")
        self.folder, self.url, self.thread = folder, "http://127.0.0.1:1/x/", self
        with open(os.path.join(folder, "page.json"), "w", encoding="utf-8") as f:
            f.write("{}")

    def start(self):
        pass

    def wait(self):  # D141: the command waits by the server's own wait
        pass

    def stop(self):
        pass


class Commands(unittest.TestCase):
    def setUp(self):
        self.home, self.root, self.reached = tempfile.mkdtemp(), tempfile.mkdtemp(), []
        self.addCleanup(shutil.rmtree, self.home)
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, "proc"))
        with open(os.path.join(self.root, "proc", "uptime"), "w", encoding="utf-8") as f:
            f.write("50.0 10.0\n")
        for name in ("XDG_DATA_HOME", "LOCALAPPDATA"):  # Linux's and a Mac's, and Windows' (G15.2)
            old = os.environ.get(name)
            os.environ[name] = self.home
            self.addCleanup(lambda n=name, v=old: os.environ.pop(n, None) if v is None else os.environ.__setitem__(n, v))
        collect, uninstall = d.collect, d.uninstall
        if os.name == "nt":  # Windows' readers ask Windows, not a planted root: a stand-in that writes as a run does
            collect = self.collected
        Page.made = self.reached.append
        self.put("collect", lambda **k: self.went("collect", lambda: collect(self.root, path="", **k)))
        self.put("uninstall", lambda **k: self.went(f"uninstall {k['folder']}" if k else "uninstall", lambda: uninstall(**k)))
        self.put("show", lambda **k: self.went("show", lambda: (0, [f"shown {sorted(k.items())}"])))
        self.put("PageServer", Page)
        self.put("update_said", lambda: "Automatic updates: planted.")  # G14.19: its own tests are test_updates.py

    def collected(self, _root, **_):
        folder = os.path.join(self.home, d.NAME)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        return "written"

    def put(self, name, what):
        self.addCleanup(setattr, d, name, getattr(d, name))
        setattr(d, name, what)

    def went(self, name, run):
        self.reached.append(name)
        return run()

    def made(self):
        """The dashboard's folder as a run leaves it, with a kept setting and a file that is nobody's of ours."""
        folder = os.path.join(self.home, d.NAME)
        shutil.rmtree(folder, ignore_errors=True)
        os.mkdir(folder, 0o700)
        for name in ("snapshot.json", "views.json", "counters.json", "config.json", "collector.lock", "mine.txt"):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write('{"tool": "windstorm-machine-dashboard", "name": "%s"}' % name)

    def state(self):
        """Every file and folder of the home: its name, its bytes, its mode and its time."""
        out = {}
        for top, dirs, files in os.walk(self.home):
            for n in dirs + files:
                p = os.path.join(top, n)
                s = os.lstat(p)
                with open(p, "rb") if n in files else io.BytesIO() as f:
                    out[os.path.relpath(p, self.home)] = (f.read(), s.st_mode, s.st_mtime_ns)
        return out

    def run_it(self, *words):
        out, err = io.StringIO(), io.StringIO()
        del self.reached[:]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = d.main(["dashboard.py", *words])
        self.assertEqual(err.getvalue(), "", words)
        return code, out.getvalue()

    def quiet(self, words):
        """One line typed in a home with the folder and in one without it: its code and words, nothing touched."""
        for there in (True, False):
            self.made()
            if not there:
                shutil.rmtree(os.path.join(self.home, d.NAME))
            before = self.state()
            got = self.run_it(*words)
            self.assertEqual((self.reached, self.state() == before), ([], True), (words, there))
        return got

    def test_G13_7_a_question_for_help_is_answered_and_does_nothing_else(self):
        lines = [[w] for w in ("--help", "-h")]
        lines += [[c, *more, w] for c, known in KNOWN.items() for w in ("--help", "-h")
                  for more in [[]] + [[k] for k in known]]
        lines += [["uninstall", "-h", "now"], ["collect", "--help", "--now"], ["show", "--width", "80", "--help"]]
        for words in lines:
            with self.subTest(words=words):
                code, said = self.quiet(words)
                self.assertEqual(code, 0)
                for command, known in KNOWN.items():  # each command on a line of its own, with every word it knows
                    line = [x for x in said.splitlines() if re.match(rf"  {command}( |$)", x)]
                    self.assertEqual(len(line), 1, command)
                    for k in known:
                        self.assertIn(k, said)
                self.assertIn("--help", said)

    def test_G13_7_a_word_a_command_does_not_know_stops_it_before_it_reads_or_writes(self):
        cases = [(["nosuch"], "nosuch"), (["help"], "help"), (["--now"], "--now"), (["-v"], "-v"), ([""], ""),
                 (["Uninstall"], "Uninstall"), (["nosuch", "--help"], "nosuch")]
        for c, known in KNOWN.items():
            cases += [([c, "--nosuch"], "--nosuch"), ([c, "nosuch"], "nosuch"), ([c, ""], ""),
                      ([c, *[k for k in known if k not in ("--width", "--folder")], "--dry-run"], "--dry-run")]
            cases += [([c, k], k) for other, words in KNOWN.items() if other != c for k in words if k not in known]
        cases += [(["show", "--width=80"], "--width=80"), (["show", "--width", "80", "90"], "90"),
                  (["collect", "--if-made=no"], "--if-made=no")]
        for words, named in cases:
            with self.subTest(words=words):
                code, said = self.quiet(words)
                self.assertEqual(code, 2)
                self.assertIn(f'"{named}"', said.splitlines()[0])
                self.assertIn("nothing was read or changed", said.splitlines()[0])
                for command in KNOWN:
                    self.assertRegex(said, rf"\n  {command}( |\n)")

    def test_G13_7_a_value_that_is_missing_or_no_number_stops_the_command_the_same_way(self):
        for words in (["show", "--width"], ["show", "--full", "--width"], ["show", "--width", "wide"],
                      ["show", "--width", "--full"], ["show", "--width", "-5"], ["show", "--width", ""],
                      ["show", "--width", "²"], ["show", "--width", "9" * 5000]):
            with self.subTest(words=[w[:9] for w in words]):
                code, said = self.quiet(words)
                self.assertEqual(code, 2)
                self.assertIn("--width takes a number of columns", said.splitlines()[0])
                self.assertIn("nothing was read or changed", said.splitlines()[0])
                self.assertIn("\n  show ", said)

    def test_G13_8_the_uninstalls_folder_is_a_whole_path_of_its_own_name_or_nothing_is_read(self):
        good = os.path.join(self.home, d.NAME)
        for words in ([], [d.NAME], ["--folder"], [""], [self.home], [os.path.join("a", d.NAME)], [good + "x"],
                      [os.path.join(good, "..")], [good, "--folder", good], [good, good]):
            with self.subTest(words=words):
                code, said = self.quiet(["uninstall", "--folder", *words])
                self.assertEqual(code, 2)
                self.assertIn("nothing was read or changed", said.splitlines()[0])
        other = os.path.join(self.root, d.NAME)  # not the folder this window takes: that one stays as it is
        os.makedirs(other, 0o700)
        with open(os.path.join(other, "views.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.made()
        before = self.state()
        code, said = self.run_it("uninstall", "--folder", other + os.sep)
        self.assertEqual((code, self.reached), (0, [f"uninstall {other + os.sep}"]), said)
        self.assertEqual((self.state(), os.path.exists(other)), (before, False), said)

    def test_G13_7_a_word_with_an_escape_or_a_letter_no_terminal_has_is_named_in_plain_letters(self):
        for word in ("--\x1b[2Jx", "--日本", "--\udce9", "x" * 5000):
            code, said = self.quiet(["uninstall", word])
            self.assertEqual(code, 2)
            self.assertTrue(said.isascii())
            self.assertNotIn("\x1b", said)
            self.assertLess(len(said.splitlines()[0]), 200)

    def test_G13_7_what_a_command_knows_still_runs_it(self):
        cases = [(["collect"], "collect"), (["collect", "--now"], "collect"), (["collect", "--if-made"], "collect"),
                 (["collect", "--if-made", "--now"], "collect"), (["show"], "show"), (["show", "--line"], "show"),
                 (["show", "--full", "--width", "80"], "show"), (["show", "--width", "80", "--line"], "show"),
                 (["page"], "page"), (["uninstall"], "uninstall")]
        for words, name in cases:
            with self.subTest(words=words):
                self.made()
                code, said = self.run_it(*words)
                self.assertEqual(self.reached, [name])
                self.assertNotIn("The commands", said)
        self.made()
        self.assertEqual(self.run_it("show", "--width", "80", "--full"), (0, "shown [('height', None), ('size', 'full'), ('width', 80)]\n"))
        self.assertEqual(self.run_it("--version"), (0, f"{d.NAME} {d.VERSION}\nAutomatic updates: planted.\n"))

    def test_G13_7_every_line_the_mod_the_skill_and_the_readme_give_is_one_the_tool_knows(self):
        lines = []
        for path in ("README.md", "CHANGELOG.md", os.path.join("skills", d.NAME, "SKILL.md")):
            with open(os.path.join(TOP, path), encoding="utf-8") as f:
                for span in re.findall(r"`([^`\n]+)`", f.read()):
                    m = re.search(r"dashboard\.py[\"']?((?: [^;&|<>]+)?)$", span.strip())
                    if m and m.group(1).strip():
                        lines.append((path, m.group(1).split()))
        with open(os.path.join(TOP, "hooks", "register.tsx"), encoding="utf-8") as f:
            mod = re.findall(r"collectorFile\(\$\), ((?:'[a-z-]+'(?:, )?)+)\]", f.read())
        lines += [("the mod", re.findall(r"'([a-z-]+)'", m)) for m in mod]
        self.assertIn(("the mod", ["collect", "--if-made"]), lines)
        self.assertEqual({w[0] for _, w in lines}, set(KNOWN))  # each command is printed somewhere, and none that is not
        for where, words in lines:
            with self.subTest(where=where, words=words):
                self.made()
                code, said = self.run_it(*words)
                self.assertNotIn("The commands", said)
                self.assertEqual(self.reached, [] if words == ["--version"] else [words[0]])

    def test_G13_7_no_words_to_a_person_point_at_the_plan(self):
        for words in ([], ["--help"], ["nosuch"]):
            said = self.quiet(words)[1]
            self.assertNotIn("not built", said)
            self.assertNotIn("DNA", said)
        self.assertEqual(self.quiet([])[0], 2)


def tearDownModule():
    machine_guard.check()


if __name__ == "__main__":
    import finish
    finish.main()
