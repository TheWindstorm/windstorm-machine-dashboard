"""G13.4: on Windows outside WSL this version reads nothing and makes nothing. Every command but --version says so in
the tool's own words before anything is read or made, and ends; --version still answers.

The stand-in here is this machine's Python told it is Windows: os.name is "nt", the calls Windows' Python does not
have are taken away (the person's user number, the system's counters, the lock call), and the lock module does not
import. It is not Windows' own Python: the tool is seen on a real Windows before its release (the maintainer's ruling
of 2026-12-03)."""
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
from test_floor import GUARD, RUN, TOOL, made  # noqa: E402  the child's own guard and its start, as for the floor

import subprocess  # noqa: E402

# Windows' Python, as far as the tool can tell from inside: no fcntl, no user number, no counters by name
WINDOWS = ("sys.modules['fcntl'] = None\n"
           "os.name = 'nt'\n"
           "for _n in ('getuid', 'geteuid', 'getgid', 'sysconf', 'statvfs', 'uname', 'O_NOFOLLOW'):\n"
           "    if hasattr(os, _n):\n"
           "        delattr(os, _n)\n")
COMMANDS = (["collect"], ["collect", "--now"], ["collect", "--if-made"], ["show"], ["show", "--full"], ["page"],
            ["uninstall"], [])


def run(args, home, tool=TOOL):
    env = dict(os.environ, HOME=home, USERPROFILE=home, LOCALAPPDATA=os.path.join(home, "AppData", "Local"),
               XDG_STATE_HOME=os.path.join(home, "state"), XDG_DATA_HOME=os.path.join(home, "data"),
               XDG_CONFIG_HOME=os.path.join(home, "config"), XDG_CACHE_HOME=os.path.join(home, "cache"))
    line = [sys.executable, "-I", "-c", GUARD + WINDOWS + RUN, tool] + args
    return subprocess.run(line, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
                          stdin=subprocess.DEVNULL)


class Windows(unittest.TestCase):
    def test_G13_4_on_windows_every_command_says_so_in_our_words_and_makes_nothing(self):
        for args in COMMANDS:
            home = tempfile.mkdtemp()
            try:
                out = run(args, home)
                said = out.stdout.strip().splitlines()
                self.assertEqual(out.returncode, 8, (args, out.stdout, out.stderr))
                self.assertEqual(out.stderr, "", args)  # no traceback: the words are the tool's own
                self.assertRegex(said[0], r"^Windstorm Machine Dashboard [0-9.]+ does not read a Windows machine yet\.$")
                self.assertIn("On Windows only --version answers; under WSL the dashboard runs as on Linux.", said, args)
                self.assertIn("Nothing was read, made or changed.", said, args)
                self.assertTrue(said[-1].startswith("Next: "), args)  # the one next step, last
                self.assertEqual("Next: nothing to do now; reading Windows comes in v0.2.0.", said[-1], args)
                self.assertEqual(made(home), [], args)  # no state folder, no log, nothing at all
            finally:
                shutil.rmtree(home)

    def test_G13_7_on_windows_help_and_an_unknown_word_are_answered_before_the_windows_line(self):
        for args, code in ((["--help"], 0), (["-h"], 0), (["collect", "--help"], 0), (["uninstall", "-h"], 0),
                           (["page", "--help"], 0), (["no-such-command"], 2), (["uninstall", "--dry-run"], 2),
                           (["collect", "nosuch"], 2), (["show", "--width"], 2), (["--version", "nosuch"], 2)):
            home = tempfile.mkdtemp()
            try:
                out = run(args, home)
                self.assertEqual((out.returncode, out.stderr), (code, ""), (args, out.stdout))
                self.assertIn("\n  uninstall\n", out.stdout, args)
                # the list names commands that do not run there yet: the answer to help says that too
                self.assertEqual("does not read a Windows machine yet" in out.stdout, code == 0, args)
                self.assertEqual("nothing was read or changed" in out.stdout, code == 2, args)
                self.assertEqual(made(home), [], args)
            finally:
                shutil.rmtree(home)

    def test_G13_4_on_windows_the_version_still_answers(self):
        home = tempfile.mkdtemp()
        try:
            out = run(["--version"], home)
            self.assertEqual((out.returncode, out.stderr), (0, ""), out.stdout)
            self.assertRegex(out.stdout.strip().splitlines()[0], r"^windstorm-machine-dashboard [0-9.]+$")
            self.assertNotIn("Windows", out.stdout)
            self.assertEqual(made(home), [])
        finally:
            shutil.rmtree(home)

    def test_G13_4_the_readme_says_what_works_on_windows_feature_by_feature(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("- **On Windows", text)
        part = text[text.index("- **On Windows"):]
        part = part[:part.index("\n- **", 1)]
        for feature in ("--version", "band", "pane", "/machine-dashboard", "collect", "show", "page", "uninstall", "WSL"):
            self.assertIn(feature, part, feature)

    def test_G13_4_the_version_line_the_readme_hands_a_windows_reader_answers_as_typed(self):
        """D123: typed on Windows, the bare `dashboard.py --version` ran nothing (seen on Windows 11, 2026-12-12), so
        no Windows reader is handed it. The Windows words hand one whole line for each shell, the setting that keeps
        Python's own manager from putting a Python in first, in the same code span as the command, and the command,
        its path filled in, is run here."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            text = f.read()
        bare = "`dashboard.py --version`"
        rest, part = text.split("- **On Windows, in ", 1)
        part, after = part.split("\n- **", 1)
        self.assertNotIn(bare, part)
        command = 'py -3 -I "FULL PATH\\scripts\\dashboard.py" --version'  # D162: the launcher python.org's default answers to
        lines = {"PowerShell": "`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; " + command + "`",
                 "cmd": '`set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & ' + command + "`"}
        self.assertEqual(re.findall(r"`[^`]* --version`", part), list(lines.values()))  # these two, each on one line
        part = " ".join(part.split())
        for shell, line in lines.items():
            self.assertIn(f"in {shell} {line}", part)
        need = "it needs a Python on the machine"  # what the reader needs, said before the lines
        self.assertIn(need, part)
        self.assertLess(part.index(need), part.index(command))
        # anywhere else the bare form says where it is for, and sends a Windows reader to those lines
        elsewhere = " ".join((rest + "\n- **" + after).split())
        self.assertEqual(elsewhere.count(bare), 1)
        self.assertIn(bare + ' on Linux and on a Mac; on Windows, the line for your shell under "On Windows, in 0.1.0" '
                      'above)', elsewhere)
        # the command as handed, its path filled in, this Python in py -3's place: it answers with the version
        words = re.fullmatch(r'py -3 (-I) "FULL PATH\\scripts\\dashboard\.py" (--version)', command)
        out = subprocess.run([sys.executable, words.group(1), TOOL, words.group(2)], capture_output=True, text=True,
                             encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        self.assertRegex(out.stdout, r"^windstorm-machine-dashboard [0-9.]+\s")

    def test_G13_4_where_py_is_not_there_the_readme_sends_a_windows_reader_to_python_before_it_says_there_is_none(self):
        """D189: a Windows with a real python and no py (seen on three, 2026-12-22) was given only lines that start py."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            part = " ".join(f.read().split("- **On Windows, in ", 1)[1].split("\n- **", 1)[0].split())
        look = ["`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I -V`", '`set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & python -I -V`']
        with open(TOOL, encoding="utf-8") as f:
            floor = re.search(r"Python (3\.[0-9]+) or newer", f.read()).group(1)  # the tool's own words
        said = ["Where `py` is not recognized, a Python can still be there under the name `python`", *look,
                f"If it prints Python {floor} or newer, type the line above with `python` in place of `py`, and without the `-3`",
                "Where neither gives you one, there is none here that this version can use"]
        places = [part.find(w) for w in said]
        self.assertNotIn(-1, places, [w for w in said if w not in part])
        self.assertEqual(places, sorted(places))
        self.assertLess(part.index("py -3 -I"), places[0])

    def test_G13_4_the_readme_says_what_a_windows_reader_does_with_no_python_and_the_two_lines_that_take_it_off(self):
        """D159, D160: the Windows words say what a reader with no Python does (nothing to take away, read in the mod's
        code: on Windows it reads no file, writes none and starts nothing), and the two lines that take it off, there in
        the words, in the order the install made them: the plugin (the tool's own PLUGIN_LINE), then its catalog (the
        catalog's own name, read from marketplace.json)."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            text = f.read()
        part = text.split("- **On Windows, in ", 1)[1].split("\n- **", 1)[0]
        with open(TOOL, encoding="utf-8") as f:
            tool = f.read()
        name = re.search(r'^NAME = "([^"]+)"$', tool, re.M).group(1)
        self.assertIn('PLUGIN_LINE = f"claude plugin uninstall {NAME}"', tool)
        with open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            catalog = __import__("json").load(f)["name"]
        lines = [f"claude plugin uninstall {name}", f"claude plugin marketplace remove {catalog}"]
        flat = " ".join(part.split())
        said = ("With Python or without it, the dashboard makes nothing on Windows to take away: in Claude Code its band "
                "and pane read no file, write none and start nothing. To take it off, type these two lines in a terminal, "
                "the plugin first, then its catalog:")
        self.assertIn(said, flat)
        after = part[part.index("then its catalog:"):]
        self.assertEqual(re.findall(r"^\s*`([^`]+)`\s*$", after, re.M)[:2], lines)  # each on its own line, as typed
        self.assertLess(flat.index("and nothing is installed."), flat.index(said))  # after what no Python prints

    def test_G13_4_on_windows_the_skill_runs_nothing_and_names_the_two_lines_that_take_it_off(self):
        """D160: on Windows the skill's take-off runs nothing (the tool's uninstall is a Linux and Mac line) and tells
        the person the two lines, in a terminal of their own: the plugin (the tool's PLUGIN_LINE), then its catalog."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(TOOL, encoding="utf-8") as f:
            tool = f.read()
        name = re.search(r'^NAME = "([^"]+)"$', tool, re.M).group(1)
        self.assertIn('PLUGIN_LINE = f"claude plugin uninstall {NAME}"', tool)
        with open(os.path.join(root, "skills", name, "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        with open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            catalog = __import__("json").load(f)["name"]
        part = text[text.index("## Taking the machine dashboard off"):]
        self.assertIn("On Windows itself (not WSL)", part)  # said, so its absence fails here and is never an error
        win = part[part.index("On Windows itself (not WSL)"):part.index("1. On Linux and on a Mac only")]
        self.assertIn("run nothing", " ".join(win.split()))
        self.assertIn("in a terminal of their own", " ".join(win.split()))
        self.assertEqual(re.findall(r"^\s*`([^`]+)`\s*$", win, re.M),
                         [f"claude plugin uninstall {name}", f"claude plugin marketplace remove {catalog}"])


if __name__ == "__main__":
    import finish
    finish.main()
