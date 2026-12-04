"""G13.4: on Windows outside WSL this version reads nothing and makes nothing. Every command but --version says so in
the tool's own words before anything is read or made, and ends; --version still answers.

The stand-in here is this machine's Python told it is Windows: os.name is "nt", the calls Windows' Python does not
have are taken away (the person's user number, the system's counters, the lock call), and the lock module does not
import. It is not Windows' own Python: the tool is seen on a real Windows before its release (the maintainer's ruling
of 2026-12-03)."""
import os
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
            ["uninstall"], [], ["no-such-command"])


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
                self.assertIn("the README says which", said[-1], args)
                self.assertEqual(made(home), [], args)  # no state folder, no log, nothing at all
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
