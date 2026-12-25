"""G15.10: on Windows a program is looked for in the absolute folders of the PATH alone, never in the folder the
command was typed in, and is started by the full path found. Windows, its cmd.exe and Python's own shutil.which look
in the current folder first, and that folder may hold somebody else's files."""
import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402
import standin  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import dashboard as d  # noqa: E402

SWITCH = "NoDefaultCurrentDirectoryInExePath"
# The child is this same Python in the folder the stand-ins lie in: the two lookups the tool makes on Windows, then the
# same two with nothing of those names on the PATH.
CHILD = r"""
import json, sys
sys.path.insert(0, sys.argv[1])
import dashboard as d
out = []
for path in sys.argv[2:]:
    for name, args in (("nvidia-smi", d.NVIDIA_LIMITS_ASK), ("python", d.PYTHON_ASK)):
        a = d.helper(name, args, path=path)
        out.append([a.kind, (a.value or "").strip(), a.why])
print(json.dumps(out))
"""


class Lookup(unittest.TestCase):
    """The lookup itself, on planted names: the same on every machine."""

    def find(self, name, path, there, endings=".COM;.EXE;.BAT;.CMD"):
        asked = []

        def look(file):
            asked.append(file)
            return file.lower() in [t.lower() for t in there]
        return d.windows_find(name, path, endings, look), asked

    def test_G15_10_only_the_paths_absolute_folders_are_looked_in(self):
        got, asked = self.find("python", r".;;bin;..\x;\tools;C:rel;C:;D:\py;E:/more", [r"D:\py\python.exe"])
        self.assertEqual(got.lower(), r"d:\py\python.exe")
        self.assertEqual({os.path.dirname(a.replace("\\", "/")) for a in asked}, {"D:/py"})
        self.assertEqual(self.find("python", r".;bin;\tools;C:rel", [r".\python.exe", "python.exe"]), (None, []))
        self.assertEqual(self.find("python", "", ["python.exe"]), (None, []))
        self.assertEqual(self.find("python", None, ["python.exe"]), (None, []))

    def test_G15_10_the_first_folder_wins_and_in_it_the_first_of_windows_own_endings(self):
        there = [r"C:\a\py.cmd", r"C:\b\py.exe", r"C:\b\py.com", r"\\host\share\bin\py.exe", r"C:\a\py"]
        self.assertEqual(self.find("py", r"C:\a;C:\b", there)[0].lower(), r"c:\a\py.cmd")
        self.assertEqual(self.find("py", r'"C:\b";C:\a', there)[0].lower(), r"c:\b\py.com")  # an entry may be quoted
        self.assertEqual(self.find("py", r"C:\b", there, ".EXE;.COM")[0].lower(), r"c:\b\py.exe")
        self.assertEqual(self.find("py", r"C:\b", there, None)[0].lower(), r"c:\b\py.com")  # PATHEXT is not set
        self.assertEqual(self.find("py", r"\\host\share\bin", there)[0].lower(), r"\\host\share\bin\py.exe")

    def test_G15_10_a_command_file_whose_path_cmd_exe_would_act_on_is_not_started_and_says_why(self):
        for sign in "&|<>^%!()@;,=":
            why = d.cmd_acts_on(rf"C:\a{sign}b\python.cmd")
            self.assertIn(sign, why or "", sign)
            self.assertIn("cmd.exe", why)
            self.assertTrue(d.cmd_acts_on(rf"C:\a{sign}b\python.BAT"), sign)
            self.assertIsNone(d.cmd_acts_on(rf"C:\a{sign}b\python.exe"), sign)  # Windows starts an .exe itself
        self.assertIsNone(d.cmd_acts_on(r"C:\Users\A Person\bin\python.cmd"))

    def test_G15_10_no_other_lookup_is_left_on_the_road_windows_takes(self):
        """shutil.which is named once in the tool, in the lookup's own Unix half, and no start takes a bare name."""
        with open(os.path.join(ROOT, "scripts", "dashboard.py"), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        which = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr == "which"]
        self.assertEqual(len(which), 1)
        home = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "on_path"]
        self.assertEqual(len(home), 1)
        first = home[0].body[1]  # after its docstring
        self.assertIsInstance(first, ast.If)
        self.assertEqual(ast.dump(first.test), ast.dump(ast.parse('os.name != "nt"', mode="eval").body))
        self.assertIn(which[0], list(ast.walk(first)))
        bare = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                and n.func.attr in ("run", "Popen", "call", "check_call", "check_output", "system", "startfile")
                and isinstance(n.func.value, ast.Name) and n.func.value.id in ("subprocess", "os")
                and n.args and not isinstance(n.args[0], (ast.BinOp, ast.Name))]
        self.assertEqual([ast.dump(n)[:80] for n in bare], [])


class RealWindows(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        self.log = os.path.join(self.base, "calls.log")
        self.places = {}
        for place in ("typed-in", "on-the-path", "empty"):
            self.places[place] = os.path.join(self.base, place)
            os.mkdir(self.places[place])
        for place in ("typed-in", "on-the-path"):
            for name in ("nvidia-smi", "python"):
                standin.program(self.places[place], name, f"say({place!r})", self.log)

    def child(self, switch, path):
        env = {k: v for k, v in os.environ.items() if k.upper() != SWITCH.upper()}
        if switch:
            env[SWITCH] = "1"
        r = subprocess.run([sys.executable, "-I", "-c", CHILD, os.path.join(ROOT, "scripts"), path, self.places["empty"]],
                           cwd=self.places["typed-in"], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace")[-600:])
        return json.loads(r.stdout.decode("utf-8"))

    @marks.windows_only("a program of the same name in the folder the command is typed in is never the one started, "
                        "with Windows' own setting on and off",
                        "Windows, its cmd.exe and Python's lookup there take the current folder first")
    def test_G15_10_a_program_in_the_folder_a_command_is_typed_in_never_runs_on_windows(self):
        for switch in (False, True):
            for path in (self.places["on-the-path"], ".;" + self.places["on-the-path"]):
                with self.subTest(switch=switch, path=path[:2]):
                    got = self.child(switch, path)
                    self.assertEqual([g[:2] for g in got[:2]], [[d.VALUE, "on-the-path"]] * 2)
                    self.assertEqual(got[2:], [[d.NOT_PRESENT, "", "no nvidia-smi on this machine"],
                                               [d.NOT_PRESENT, "", "no python on this machine"]])

    @marks.windows_only("a program the tool starts is handed Windows' own setting against the current folder",
                        "the setting is Windows' own")
    def test_G15_10_a_program_the_tool_starts_is_told_the_same_on_windows(self):
        standin.program(self.places["on-the-path"], "python", f"import os\nsay(os.environ.get({SWITCH!r}, 'unset'))", self.log)
        self.assertEqual(self.child(False, self.places["on-the-path"])[1][:2], [d.VALUE, "1"])


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
