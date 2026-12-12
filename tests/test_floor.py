"""G13.1: the floor is Python's. Every command's first act reads the Python running it; below 3.9 it says the version
found and what the tool runs on, makes nothing, and ends; the whole file still reads under the older grammar, so the
words are printed and not a SyntaxError."""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "scripts", "dashboard.py")
# The child's own guard, first: the machine guard's hook is in this process only, so a child that got past the check
# (a red run, before the check was built) would read this machine. Here any open or listing of the machine's own
# folders, and any program start, ends the child at once with REACHED and the path. The tool's own tree and the run's
# own temp folder are not the machine's, even where they sit under /var (a release run's temp folder is under /var/tmp);
# nor is os.devnull, where a run whose reader has stopped sends what is left (G13.5).
GUARD = ("import os, runpy, sys, tempfile\n"
         "_own = tuple(p + os.sep for p in (os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))),\n"
         "                                  os.path.abspath(tempfile.gettempdir())))\n"
         "def _h(ev, a):\n"
         "    if ev in ('subprocess.Popen', 'os.exec', 'os.posix_spawn', 'os.spawn', 'os.system') or (\n"
         "            ev in ('open', 'os.listdir', 'os.scandir') and a and isinstance(a[0], str)\n"
         "            and a[0].startswith(('/proc', '/sys', '/dev', '/run', '/etc', '/var'))\n"
         "            and not a[0].startswith(_own) and a[0] != os.devnull):\n"
         "        raise SystemExit('REACHED ' + ev + ' ' + str(a[0] if a else ''))\n"
         "sys.addaudithook(_h)\n")
# the tool run as __main__ by a Python that says it is 3.8.10: the check reads sys.version_info, so this stands for one
OLD = "sys.version_info = (3, 8, 10, 'final', 0)\n"
RUN = "sys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')\n"


def run(args, home, python=sys.executable, old=True, tool=TOOL):
    env = dict(os.environ, HOME=home, XDG_STATE_HOME=os.path.join(home, "state"), XDG_DATA_HOME=os.path.join(home, "data"),
               XDG_CONFIG_HOME=os.path.join(home, "config"), XDG_CACHE_HOME=os.path.join(home, "cache"))
    line = [python, "-I", "-c", GUARD + (OLD if old else "") + RUN, tool] + args
    return subprocess.run(line, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
                          stdin=subprocess.DEVNULL)


def made(home):
    return sorted(os.path.relpath(os.path.join(w, n), home) for w, ds, fs in os.walk(home) for n in ds + fs)


class Floor(unittest.TestCase):
    def test_G13_1_below_pythons_floor_every_command_says_so_and_makes_nothing(self):
        for args in (["collect"], ["collect", "--now"], ["show"], ["show", "full"], ["page"], ["uninstall"], ["--version"],
                     [], ["no-such-command"]):
            home = tempfile.mkdtemp()
            out = run(args, home)
            self.assertEqual(out.returncode, 7, (args, out.stdout, out.stderr))
            said = out.stdout
            self.assertIn("Windstorm Machine Dashboard runs on Python 3.9 or newer, on Linux, macOS and Windows.", said, args)
            self.assertIn("The Python running it is 3.8.10 (" + sys.executable + ").", said, args)
            self.assertIn("Nothing was made or changed.", said, args)
            self.assertEqual(said.strip().splitlines()[-1], "Next: nothing to do now; the dashboard stays off here until "
                             + ("the Python that ran it (" + sys.executable + ") is 3.9 or newer, or run it with one "
                                "that is." if os.name == "nt" else  # G15.6, D116: a py-only machine has no python
                                "python3 on this machine is 3.9 or newer. The system's own python3 is never to be "
                                "replaced for it."), args)  # the one next step, last
            self.assertEqual(out.stderr, "", args)
            self.assertEqual(made(home), [], args)  # no state folder, no log, nothing at all
            shutil.rmtree(home)
        # at the floor and above, the check says nothing: the version line is the tool's own
        home = tempfile.mkdtemp()
        out = run(["--version"], home, old=False)
        self.assertEqual((out.returncode, out.stdout.split()[0]), (0, "windstorm-machine-dashboard"))
        self.assertNotIn("Python 3.9 or newer", out.stdout)

    @marks.unix_only("this test makes its copy under /var/tmp, a Unix place", "/var")
    def test_G13_1_the_floor_words_hold_for_a_copy_whose_folder_is_under_var(self):
        # A release run keeps its temp folder under /var/tmp: the child's guard stops the machine's own folders, never
        # the tool's own tree or the run's own temp folder, wherever they are.
        base, why = None, ""
        try:
            base = tempfile.mkdtemp(dir="/var/tmp")
        except OSError as e:
            why = type(e).__name__
        if base is None:  # one clear line, not a traceback: the copy this test needs is made under /var/tmp
            self.fail("/var/tmp cannot be written on this machine (%s), and this test makes its copy there" % why)
        try:
            shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(base, "scripts"))
            tool = os.path.join(base, "scripts", "dashboard.py")
            home = tempfile.mkdtemp(dir=base)
            out = run(["collect"], home, tool=tool)
            self.assertEqual(out.returncode, 7, out.stdout + out.stderr)
            self.assertIn("Nothing was made or changed.", out.stdout)
            self.assertEqual(made(home), [])
        finally:
            shutil.rmtree(base)

    def test_G13_1_ci_runs_the_tools_commands_under_a_real_python_below_the_floor(self):
        with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as f:
            wf = f.read()
        job = wf.split("\n  floor:\n", 1)
        self.assertEqual(len(job), 2, "no floor job")
        self.assertRegex(job[1], r'python-version: "3\.8\.[0-9]+"')
        self.assertRegex(job[1], r"(?m)^\s*run: python -I tests/floor_real\.py\s*$")
        with open(os.path.join(ROOT, "tests", "floor_real.py"), encoding="utf-8") as f:
            ast.parse(f.read(), feature_version=(3, 8))

    def test_G13_1_the_whole_file_reads_under_the_older_grammar(self):
        with open(TOOL, encoding="utf-8") as f:
            src = f.read()
        ast.parse(src, feature_version=(3, 6))  # no walrus, no positional-only marks, no match, no except*
        self.assertIsNone(re.search(r"\{[^{}\n]*=\}", src))  # no f-string self-documenting form (3.8)
        tree = ast.parse(src)
        for n in ast.walk(tree):  # parenthesized context managers (3.10) and decorators that are any expression (3.9)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                for dec in n.decorator_list:
                    self.assertIsInstance(dec, (ast.Name, ast.Attribute, ast.Call), ast.dump(dec)[:80])
        self.assertIsNone(re.search(r"^\s*with \(\s*$", src, re.M))
        # the check is the file's first act: the first statement after the imports (its block opens with G13.5's
        # writer for a stream closed before the run, which the floor's own words need too)
        body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
        first_if = next(i for i, n in enumerate(body) if isinstance(n, ast.If))
        self.assertTrue(all(isinstance(n, (ast.Import, ast.ImportFrom)) for n in body[:first_if]), "only imports before it")
        self.assertIn("version_info", ast.unparse(body[first_if].test))
        old = shutil.which("python3.8") or (os.path.expanduser("~/.local/bin/python3.8")
                                            if os.path.exists(os.path.expanduser("~/.local/bin/python3.8")) else None)
        if old:  # a real older Python where one is on this machine: it reads the whole file and says the words
            home = tempfile.mkdtemp()
            out = run(["collect"], home, python=old, old=False)
            self.assertEqual(out.returncode, 7, out.stdout + out.stderr)
            self.assertIn("The Python running it is 3.8.", out.stdout)
            self.assertEqual(made(home), [])
            shutil.rmtree(home)


if __name__ == "__main__":
    import finish
    finish.main()
