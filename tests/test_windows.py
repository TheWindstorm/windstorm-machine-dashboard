"""Windows' own Python (outside WSL). In 0.1.x every command but --version stopped there with the tool's own words and
exit 8 (G13.4, D73); 0.2.0 lifts that stop (D75): the commands run, and no road says the old words any more.

The stand-in here is this machine's Python told it is Windows: os.name is "nt", the calls Windows' Python does not
have are taken away (the person's user number, the system's counters, the lock call), and the lock module does not
import. It is not Windows' own Python: what Windows itself does is seen by tests/windows_real.py in CI's Windows leg
and on a real Windows before the release (the maintainer's ruling of 2026-12-03)."""
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
from test_floor import GUARD, OLD, RUN, TOOL, made  # noqa: E402  the child's own guard and its start, as for the floor

import subprocess  # noqa: E402

# Windows' Python, as far as the tool can tell from inside: no fcntl, no user number, no counters by name
WINDOWS = ("sys.modules['fcntl'] = None\n"
           "os.name = 'nt'\n"
           "for _n in ('getuid', 'geteuid', 'getgid', 'sysconf', 'statvfs', 'uname', 'O_NOFOLLOW'):\n"
           "    if hasattr(os, _n):\n"
           "        delattr(os, _n)\n")
# the words of 0.1.x's stop on Windows (G13.4, D73), said nowhere from 0.2.0 (D75)
OLD_WORDS = ("does not read a Windows machine yet", "not on Windows yet", "not yet on Windows",
             "On Windows only --version answers", "reading Windows comes in v0.2.0",
             "what does the machine dashboard do on Windows?")
COMMANDS = (["collect"], ["collect", "--now"], ["collect", "--if-made"], ["show"], ["show", "--full"], ["page"],
            ["uninstall"], [])


def run(args, home, tool=TOOL, local=None):
    """The command under Windows' stand-in; LOCALAPPDATA names the home's AppData\\Local, which is made only where
    local is "made"; local "" leaves LOCALAPPDATA unset."""
    there = os.path.join(home, "AppData", "Local")
    if local == "made":
        os.makedirs(there)
    env = dict(os.environ, HOME=home, USERPROFILE=home, LOCALAPPDATA=there,
               XDG_STATE_HOME=os.path.join(home, "state"), XDG_DATA_HOME=os.path.join(home, "data"),
               XDG_CONFIG_HOME=os.path.join(home, "config"), XDG_CACHE_HOME=os.path.join(home, "cache"))
    if local == "":
        env.pop("LOCALAPPDATA")
    line = [sys.executable, "-I", "-c", GUARD + WINDOWS + RUN, tool] + args
    return subprocess.run(line, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
                          stdin=subprocess.DEVNULL)


class Windows(unittest.TestCase):
    def test_G15_1_at_0_2_0_neither_the_collector_nor_the_mod_says_the_old_not_on_windows_words(self):
        """The maintainer's ruling of 2026-12-11: with 0.1.x's stop lifted, no road keeps a stale stop. Read in the
        collector, the mod and the skill's text, and run: no command under the stand-in prints those words or ends 8."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for rel in (os.path.join("scripts", "dashboard.py"), os.path.join("hooks", "register.tsx"),
                    os.path.join("skills", "windstorm-machine-dashboard", "SKILL.md")):
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                text = f.read()
            for old in OLD_WORDS:
                self.assertNotIn(old, text, (rel, old))
        for args in COMMANDS:
            if args == ["page"]:
                continue  # it would serve until ended; the page's own tests hold it
            home = tempfile.mkdtemp()
            try:
                out = run(args, home, local="made")
                self.assertNotEqual(out.returncode, 8, args)
                for old in OLD_WORDS:
                    self.assertNotIn(old, out.stdout + out.stderr, (args, old))
            finally:
                shutil.rmtree(home)

    def test_G13_7_on_windows_help_and_an_unknown_word_are_answered_and_make_nothing(self):
        for args, code in ((["--help"], 0), (["-h"], 0), (["collect", "--help"], 0), (["uninstall", "-h"], 0),
                           (["page", "--help"], 0), (["no-such-command"], 2), (["uninstall", "--dry-run"], 2),
                           (["collect", "nosuch"], 2), (["show", "--width"], 2), (["--version", "nosuch"], 2)):
            home = tempfile.mkdtemp()
            try:
                out = run(args, home)
                self.assertEqual((out.returncode, out.stderr), (code, ""), (args, out.stdout))
                self.assertIn("\n  uninstall\n", out.stdout, args)
                for w in OLD_WORDS:
                    self.assertNotIn(w, out.stdout, args)
                self.assertEqual("nothing was read or changed" in out.stdout, code == 2, args)
                self.assertEqual(made(home), [], args)
            finally:
                shutil.rmtree(home)

    def test_G15_1_on_windows_the_version_answers_and_makes_nothing(self):
        home = tempfile.mkdtemp()
        try:
            out = run(["--version"], home)
            self.assertEqual((out.returncode, out.stderr), (0, ""), out.stdout)
            self.assertRegex(out.stdout.strip().splitlines()[0], r"^windstorm-machine-dashboard [0-9.]+$")
            self.assertNotIn("Windows", out.stdout)
            self.assertEqual(made(home), [])
        finally:
            shutil.rmtree(home)

    def test_G15_8_the_readme_says_what_reads_on_windows_feature_by_feature_and_that_wsl_is_linux(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("- **On Windows"), 1)
        part = text[text.index("- **On Windows"):]
        part = part[:part.index("\n- **", 1)]
        flat = " ".join(part.split())
        for feature in ("--version", "`collect`", "`show`", "`page`", "`uninstall`", "band", "pane", "/machine-dashboard",
                        "Machine", "Heat", "Burning now", "Agents and Fuel", "`python`", "`py -3`", "Type one whole line",
                        "Microsoft Store's stand-in", "waiting for Python", "Under WSL the dashboard is on Linux"):
            self.assertIn(feature, flat, feature)
        for said in ("Not read on Windows, and said so in words, never a zero: fans, drive temperatures",
                     "need a person at the keyboard", "exit 8; that code is never given again", "Not seen yet:"):
            self.assertIn(said, flat, said)
        # What was seen and what was not, each once: the first sighting in a Claude Code session on Windows (row D81)
        # left "not seen yet" standing over the band and the pane.
        seen, unseen = flat[flat.index("Seen on Windows 11"):].split("Not seen yet:", 1)
        self.assertIn("in a Claude Code session signed in there", seen)
        self.assertIn("a freshly installed Windows", unseen)
        self.assertNotIn("the band and the pane on Windows.", unseen)
        self.assertIn("any run under WSL", unseen)
        for old in OLD_WORDS:
            self.assertNotIn(old, flat, old)

    def test_G15_6_the_readmes_windows_line_answers_as_typed_and_its_version_is_asked_by_it(self):
        """D124: typed on Windows, the bare `dashboard.py --version` runs nothing (seen on Windows 11, 2026-12-12). The
        Windows words hand one whole line for each shell, the install manager's setting first, in the same code span as
        the command; the report line sends a Windows reader to it for the version; and the line, its path filled in and
        --version in show's place, is run here."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            text = f.read()
        bare = "`dashboard.py --version`"
        rest, part = text.split("- **On Windows: ", 1)
        part, after = part.split("\n- **", 1)
        self.assertNotIn(bare, part)
        command = 'python -I "FULL PATH\\scripts\\dashboard.py" show'
        lines = {"PowerShell": "`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; " + command + "`",
                 "cmd": '`set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & ' + command + "`"}
        self.assertEqual(re.findall(r"`[^`\n]*dashboard\.py\"[^`\n]*`", part), list(lines.values()))  # each on one line
        flat = " ".join(part.split())
        for shell, line in lines.items():
            self.assertIn(f"in {shell} {line}", flat)
        elsewhere = " ".join((rest + "\n- **" + after).split())
        self.assertEqual(elsewhere.count(bare), 1)
        self.assertIn(bare + ' on Linux and on a Mac; on Windows, the line for your shell under "On Windows" above, with '
                      '`--version` in place of `show`)', elsewhere)
        words = re.fullmatch(r'python (-I) "FULL PATH\\scripts\\dashboard\.py" show', command)
        out = subprocess.run([sys.executable, words.group(1), TOOL, "--version"], capture_output=True, text=True,
                             encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual((out.returncode, out.stderr), (0, ""))
        self.assertRegex(out.stdout, r"^windstorm-machine-dashboard [0-9.]+\s")

    def test_G15_2_with_no_folder_of_its_own_every_command_stops_with_words_and_exit_3_never_a_traceback(self):
        """LOCALAPPDATA not set, or naming no folder: every command that needs the state folder says the tool's own
        words with the cause and the way back, ends with exit 3 (refused, as a refused folder), writes nothing to
        stderr and makes nothing; --version still answers. Found at the lift of 0.1.x's stop (2026-12-11): the words
        were raised and never caught, so each command ended in Python's own traceback."""
        for local in ("", None):  # unset; set to a path that is no folder
            for args in (["collect"], ["collect", "--if-made"], ["show"], ["show", "--line"], ["page"], ["uninstall"]):
                home = tempfile.mkdtemp()
                try:
                    out = run(args, home, local=local)
                    said = out.stdout.strip()
                    self.assertEqual((out.returncode, out.stderr), (3, ""), (local, args, out.stdout, out.stderr[-300:]))
                    self.assertIn("nothing was read or made", said, (local, args))
                    self.assertIn("LOCALAPPDATA", said, (local, args))
                    self.assertIn("Next: ", said, (local, args))
                    self.assertEqual(made(home), [], (local, args))
                finally:
                    shutil.rmtree(home)

    def test_G15_6_the_tools_own_lines_on_windows_name_python_never_python3_and_its_floor_names_windows(self):
        """D80: what the tool itself hands a person on Windows names python, never python3 (the Store's stand-in
        there): the uninstall's line to run it again, its path in double quotes where it holds a space (cmd and
        PowerShell both read them), where python answers (D116); and the floor's next step, which names the Python that
        ran it by its path, since a machine may have py and no python (D116). Elsewhere both stay python3, the path in the shell's
        own quotes. The floor's first line names Windows among the systems it runs on. The stand-in here cannot collect
        (Windows' own calls are not in it), so the uninstall's lines on Windows are seen by tests/windows_real.py."""
        import importlib
        sys.path.insert(0, os.path.dirname(TOOL))
        d = importlib.import_module("dashboard")
        spaced = "C:\\Users\\Jane Doe\\plugins\\dashboard.py"
        here = "C:\\P\\python.exe"
        keep = dict(ask=lambda: d.Answer(d.VALUE, here + "\n"))  # python real (D116)
        self.assertEqual(d.again_line(spaced, windows=True, **keep), f'python -I "{spaced}" uninstall')
        self.assertEqual(d.again_line("C:\\x\\dashboard.py", windows=True, **keep), "python -I C:\\x\\dashboard.py uninstall")
        self.assertEqual(d.again_line("/a b/dashboard.py", windows=False), "python3 -I '/a b/dashboard.py' uninstall")
        with open(TOOL, encoding="utf-8") as f:
            code = f.read()
        self.assertEqual(code.count("python3 -I "), 1)  # in again_line alone; on Windows its runs are seen by windows_real
        self.assertIn("    again = again_line(script or os.path.abspath(__file__))\n", code)
        home = tempfile.mkdtemp()
        try:
            line = [sys.executable, "-I", "-c", GUARD + WINDOWS + OLD + RUN, TOOL, "show"]
            out = subprocess.run(line, capture_output=True, text=True, encoding="utf-8", timeout=60,
                                 stdin=subprocess.DEVNULL, env=dict(os.environ, HOME=home))
            said = out.stdout.strip().splitlines()
            self.assertEqual((out.returncode, out.stderr), (7, ""), out.stdout)
            self.assertEqual(said[0], "Windstorm Machine Dashboard runs on Python 3.9 or newer, on Linux, macOS and "
                                      "Windows.")
            self.assertEqual(said[-1], "Next: nothing to do now; the dashboard stays off here until the Python that "
                                       "ran it (" + sys.executable + ") is 3.9 or newer, or run it with one that is.")
            self.assertNotIn("python on this machine", out.stdout)  # D116: a py-only machine has no python to name
            self.assertEqual(made(home), [])
        finally:
            shutil.rmtree(home)

    def test_G15_6_the_uninstalls_line_on_windows_names_the_python_that_answers_there(self):
        """D116: seen 2026-12-12 on a Windows 11 seat read clean first, python.org's 3.14.11 Install Now with its
        defaults: py on the user PATH, no python; the uninstall's line to run it again named python, and that line fails
        there 'not recognized'. On Windows it names python only where the python on the PATH answers the band's own
        read (a helper, started by its full path with the band's line and the install manager's setting at 0: held by
        test_helpers; kept on exit 0, one line, the full path of an .exe file); on anything else it names py -3, in
        PowerShell's form with the setting first and its shell named, the path in PowerShell's single quotes. ask
        stands for that helper's answer."""
        import importlib
        sys.path.insert(0, os.path.dirname(TOOL))
        d = importlib.import_module("dashboard")
        real = "C:\\Users\\a\\AppData\\Local\\Programs\\Python\\Python314\\python.exe"
        script = "C:\\x\\dashboard.py"
        pyline = "in PowerShell: $env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I 'C:\\x\\dashboard.py' uninstall"
        cases = [("python real", d.Answer(d.VALUE, real + "\r\n"), "python -I C:\\x\\dashboard.py uninstall"),
                 ("no python, py only (seen)", d.Answer(d.NOT_PRESENT, why="no python on this machine"), pyline),
                 ("the Store's stand-in", d.Answer(d.UNREADABLE, why="python exit 9009"), pyline),
                 ("python did not answer in time", d.Answer(d.UNREADABLE, why="python did not answer in 15 s"), pyline),
                 ("python answers two lines", d.Answer(d.VALUE, real + "\n" + real + "\n"), pyline),
                 ("python answers no .exe", d.Answer(d.VALUE, "C:\\x\\python\n"), pyline),
                 ("python answers a relative path", d.Answer(d.VALUE, "python.exe\n"), pyline)]
        for name, answer, want in cases:
            self.assertEqual(d.again_line(script, windows=True, ask=lambda a=answer: a), want, name)
        odd = "C:\\Users\\Jo O'Neil $x\\dashboard.py"
        self.assertEqual(d.again_line(odd, windows=True, ask=lambda: d.Answer(d.NOT_PRESENT)),
                         "in PowerShell: $env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I "
                         "'C:\\Users\\Jo O''Neil $x\\dashboard.py' uninstall")

    def test_G15_3_on_windows_what_the_tool_prints_is_utf_8_whatever_the_code_page(self):
        """Windows' Python writes a pipe in the code page (cp1252 on the hosted runner, utf8_mode 0), which has no
        room for most names. The floor's words name the Python found by its path: here one outside cp1252. The child
        is started with -X utf8=0 (UTF-8 mode is Python's default from 3.15) and -I (no PYTHONIOENCODING or
        PYTHONUTF8); off Windows its streams are made cp1252 first, as Windows makes them. Its bytes are read raw:
        UTF-8, the name whole, the floor's exit, no traceback."""
        name = "C:\\Python38\\\u6f22\u5b57\\python.exe"
        pre = "" if os.name == "nt" else (WINDOWS + "import io\n" + "".join(
            f"sys.{s} = io.TextIOWrapper(sys.{s}.buffer, encoding='cp1252', errors='strict', line_buffering=True)\n"
            for s in ("stdout", "stderr")))
        code = GUARD + pre + OLD + f"sys.executable = {name!r}\n" + RUN
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        home = tempfile.mkdtemp()
        try:
            env.update(HOME=home, USERPROFILE=home)
            out = subprocess.run([sys.executable, "-I", "-X", "utf8=0", "-c", code, TOOL, "show"], capture_output=True,
                                 env=env, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(out.stderr, b"", out.stderr.decode("utf-8", "backslashreplace"))
            self.assertEqual(out.returncode, 7)
            said = out.stdout.decode("utf-8")  # strict: every byte is UTF-8
            self.assertIn(f"({name})", said)
            self.assertIn("Nothing was made or changed.", said)
            self.assertEqual(made(home), [])
            # past the floor too: the tool's streams are UTF-8 once it has started (said on stderr's own descriptor)
            tell = ("try:\n    " + RUN.replace("\n", "\n    ").rstrip() + "\nfinally:\n"
                    "    os.write(2, ('streams ' + sys.stdout.encoding + ' ' + sys.stderr.encoding).encode())\n")
            past = subprocess.run([sys.executable, "-I", "-X", "utf8=0", "-c", GUARD + pre + tell, TOOL, "--version"],
                                  capture_output=True, env=env, timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(past.returncode, 0, past.stderr)
            self.assertEqual(past.stderr, b"streams utf-8 utf-8")
        finally:
            shutil.rmtree(home)

    def test_G15_4_no_signal_is_set_or_sent_on_a_path_that_runs_on_windows(self):
        """Read from the tool's text: nothing sends a signal or a console event anywhere (no os.kill, no killpg, no
        raise_signal, no pthread_kill, no GenerateConsoleCtrlEvent), and a handler is set only under a not-Windows
        guard (if os.name != "nt"), never in its else. The mod starts the tool and ends nothing either."""
        import ast
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sends = {("os", "kill"), ("os", "killpg"), ("signal", "raise_signal"), ("signal", "pthread_kill")}

        def not_windows(test):
            return (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.NotEq)
                    and ast.unparse(test.left) == "os.name" and ast.unparse(test.comparators[0]) in ("'nt'", '"nt"'))

        found = []

        def walk(node, guarded, name):
            for child in ast.iter_child_nodes(node):
                if isinstance(node, ast.If) and not_windows(node.test):
                    inside = guarded or child in node.body
                else:
                    inside = guarded
                if isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name):
                    pair = (child.value.id, child.attr)
                    if pair in sends or "ConsoleCtrl" in child.attr:
                        found.append(f"{name}:{child.lineno} sends: {ast.unparse(child)}")
                    elif child.value.id == "signal" and child.attr in ("signal", "alarm", "setitimer") and not inside:
                        found.append(f"{name}:{child.lineno} sets a signal on a path that runs on Windows")
                if isinstance(child, ast.Name) and "ConsoleCtrl" in child.id:
                    found.append(f"{name}:{child.lineno} names {child.id}")
                walk(child, inside, name)

        scripts = os.path.join(root, "scripts")
        for n in sorted(os.listdir(scripts)):
            if n.endswith(".py"):
                with open(os.path.join(scripts, n), encoding="utf-8") as f:
                    walk(ast.parse(f.read()), False, n)
        with open(os.path.join(root, "hooks", "register.tsx"), encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                code = line.split("//")[0]
                if ".kill(" in code or "GenerateConsoleCtrlEvent" in code:
                    found.append(f"register.tsx:{i} ends a process: {code.strip()}")
        self.assertEqual(found, [])

if __name__ == "__main__":
    import finish
    finish.main()
