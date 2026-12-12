"""G1.7: a helper is only ever started with an argument list written in the tool, its standard input closed."""
import ast
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import standin  # noqa: E402  G1.7: one program of a test's own, on every system

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "dashboard.py")
# The lists the tool asks, written out here a second time: a change to one is a change to this test too.
PINNED = {
    "crontab": {("-l",)},
    "nvidia-smi": {("--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,"
                    "fan.speed,clocks.sm,clocks.max.sm", "--format=csv,noheader,nounits"),
                   ("-q", "-d", "TEMPERATURE")},
    "tardigrade": {("census", "--json")},  # G6.1: run as python3 -I <its installed copy> census --json
    "python": {("-I", "-c", "import sys; print(sys.executable)")},  # D116: the band's read, on Windows only
}


class Helpers(unittest.TestCase):
    def setUp(self):
        self.bin = tempfile.mkdtemp()
        self.log = os.path.join(self.bin, "calls.log")
        for name in PINNED:  # each stand-in logs its arguments, and whether anything came on its input
            standin.program(self.bin, name, "", self.log)

    def calls(self):
        return [f"{c['name']} {len(c['argv'])} {' '.join(c['argv'])} stdin:{'closed' if c['stdin_closed'] else 'data'}"
                for c in standin.calls(self.log)]

    def test_G1_7_the_tool_holds_each_helpers_lists_and_every_call_names_one(self):
        self.assertEqual({k: set(v) for k, v in d.HELPER_LISTS.items()}, PINNED)
        self.assertEqual(d.NVIDIA_QUERY[0], "--query-gpu=" + ",".join(d.NVIDIA_FIELDS))  # the reader parses these fields
        with open(SOURCE, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        named = {n.targets[0].id for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "helper"]
        self.assertEqual(len(calls), 5)
        for c in calls:
            self.assertIsInstance(c.args[0], ast.Constant, ast.dump(c))
            self.assertIn(c.args[0].value, PINNED)
            self.assertIsInstance(c.args[1], ast.Name, "a helper's list is one of the tool's named lists")
            self.assertIn(c.args[1].id, named)
            self.assertIn(getattr(d, c.args[1].id), d.HELPER_LISTS[c.args[0].value])
        runs = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                and n.value.id == "subprocess" and n.attr in ("run", "Popen", "call", "check_call", "check_output")]
        starters = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("helper", "mac_ask")]
        self.assertEqual(len(starters), 2)  # helper() for the helpers; mac_ask() for a Mac's fixed paths (G3.11)
        inside = {id(n) for fn in starters for n in ast.walk(fn)}
        self.assertTrue(runs)
        for r in runs:
            self.assertIn(id(r), inside, "a program is started only by helper() or mac_ask()")

    def test_G15_6_python_is_read_with_the_bands_line_and_the_install_managers_setting_at_0(self):
        """D116: the uninstall's read of python on the PATH is a helper: started by the full path found there, with the
        band's line alone, its input closed, and PYTHON_MANAGER_AUTOMATIC_INSTALL at 0 in its environment, whatever
        the person's own environment says, so the install manager never installs a runtime for it."""
        standin.program(self.bin, "python", "import os\nsay(os.environ.get('PYTHON_MANAGER_AUTOMATIC_INSTALL', 'unset') + '\\n')",
                        self.log)
        old = os.environ.get("PYTHON_MANAGER_AUTOMATIC_INSTALL")
        os.environ["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = "1"
        try:
            a = d.helper("python", d.PYTHON_ASK, path=self.bin)
        finally:
            if old is None:
                os.environ.pop("PYTHON_MANAGER_AUTOMATIC_INSTALL", None)
            else:
                os.environ["PYTHON_MANAGER_AUTOMATIC_INSTALL"] = old
        self.assertEqual(a.kind, d.VALUE, a.why)  # the helper's own words where it was not read
        self.assertEqual(a.value.strip(), "0")
        self.assertEqual(self.calls(), ["python 3 -I -c import sys; print(sys.executable) stdin:closed"])
        self.assertFalse(d.python_answers(lambda: d.helper("python", d.PYTHON_ASK, path=self.bin)))  # "0": no .exe

    def test_G1_7_any_other_list_starts_nothing(self):
        for name, args in (("crontab", []), ("crontab", ["-l", "-u", "x"]), ("crontab", ["-e"]),
                           ("nvidia-smi", ["-q"]), ("nvidia-smi", []), ("sudo", ["-l"]),
                           ("tardigrade", ["census", "--json", "--save"]), ("tardigrade", ["revive"])):
            a = d.helper(name, args, path=self.bin)
            self.assertEqual((a.kind, a.why), (d.UNREADABLE, f"{name}: not one of the lists this tool asks; "
                                                             "nothing was started"), (name, args))
        self.assertEqual(self.calls(), [])

    def test_G1_7_a_helper_is_started_with_its_list_and_its_input_closed(self):
        seen = []
        real, real_popen = d.subprocess.run, d.subprocess.Popen

        def run(argv, **kw):
            seen.append((tuple(argv[1:]), kw.get("stdin")))
            return real(argv, **kw)

        def popen(argv, **kw):  # on Windows a helper is started by Popen, to be held by a job (row D88)
            seen.append((tuple(argv[1:]), kw.get("stdin")))
            return real_popen(argv, **kw)
        try:
            d.subprocess.run, d.subprocess.Popen = run, popen
            d.read_jobs(tempfile.mkdtemp(), 4242, path=self.bin)  # a planted user number: crontab is asked as on Linux
            d.read_gpus(tempfile.mkdtemp(), tempfile.mkdtemp(), 1_800_000_000.0, path=self.bin)
        finally:
            d.subprocess.run, d.subprocess.Popen = real, real_popen
        asked = {a for a, _ in seen}
        self.assertIn(("-l",), asked)
        self.assertLessEqual(asked, PINNED["crontab"] | PINNED["nvidia-smi"])
        self.assertTrue(all(stdin is subprocess.DEVNULL for _, stdin in seen))
        self.assertIn("crontab 1 -l stdin:closed", self.calls())


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
