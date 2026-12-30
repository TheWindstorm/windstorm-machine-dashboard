"""G14.12: the marks of a test that does not run on every system, each with its reason, counted, and never a pass.

Three marks, and a form for a whole file (the maintainer's rulings of 2026-12-03 and 2026-12-05):

- not_on_windows_yet(row, reason): the test's subject is read on Windows from 0.2.0; the row named is that version's
  row (open, due 0.2.0) that makes it run there. From 0.2.0 the gate refuses every such mark left.
- unix_only(reason, subject, windows_twin=None): the test's subject is a Unix one. Where Windows reads the same thing
  its own way, windows_twin names the Windows test, which must exist and, from 0.2.0, pass on Windows. Where the
  subject has no Windows counterpart (/var, macmon, Apple's python3), windows_twin is None.
- windows_only(reason, subject, unix_twin=None): the test's subject is Windows' own (a job object). It runs where
  os.name is "nt" and is not run here anywhere else; it counts toward a row or a codon only by its own pass on
  Windows. unix_twin, where given, names the Unix test of the same promise, which must exist and pass elsewhere.
- link(target, path): every link a test makes. A Windows account that may not make links (WinError 1314: a standard
  account without Developer Mode) is a condition of the machine: the test is not run here, in words that name the
  refusal, never a pass. Any other failure is the test's own and is raised.
- node(what) and needs_node(what): Node, which runs the page's and the mod's own scripts in the tests and is never
  needed by the dashboard itself, is a condition of the machine too: without it the test is not run here, by name,
  never an error and never a pass with its page part left out (G14.18).
- whole_file(mark): as a file's first act, for a file that cannot even be imported on Windows. On Windows, run as a
  script, it writes the file's finish line (no test ran, why, and how many tests the file holds, counted by reading
  it) and ends 0; imported by a test loader, it raises SkipTest with the same words. Elsewhere it does nothing. It
  takes the two marks that keep a test from Windows, never windows_only.

read_marks, here, reads every mark from the files' text: the gate (tests/test_strand.py) holds each to its row, and no
test of a row whose promise names Windows may carry one of the two that keep it from Windows; tests/windows_alone.py
runs every windows_only test on Windows by itself, by its node id. The two act only where
os.name is "nt"; windows_only acts only where it is not.
"""
import ast
import functools
import json
import os
import sys
import unittest

ON_WINDOWS_DUE = "0.2.0"
HERE = os.path.dirname(os.path.abspath(__file__))


class Mark:
    def __init__(self, kind, reason, row=None, subject=None, windows_twin=None, unix_twin=None):
        self.kind, self.reason, self.row, self.subject = kind, reason, row, subject
        self.twin = unix_twin if kind == "win" else windows_twin

    def words(self):
        if self.kind == "yet":
            return f"not on Windows yet ({self.row}, due {ON_WINDOWS_DUE}): {self.reason}"
        if self.kind == "win":
            twin = f"; its Unix twin: {self.twin}" if self.twin else "; nothing like it elsewhere"
            return f"only on Windows ({self.subject}{twin}): {self.reason}"
        twin = f"; its Windows twin: {self.twin}" if self.twin else "; nothing like it on Windows"
        return f"only on Unix ({self.subject}{twin}): {self.reason}"

    def __call__(self, fn):
        if self.kind == "win":
            return unittest.skipIf(os.name != "nt", self.words())(fn)
        return unittest.skipIf(os.name == "nt", self.words())(fn)


def not_on_windows_yet(row, reason):
    return Mark("yet", reason, row=row)


def unix_only(reason, subject, windows_twin=None):
    return Mark("unix", reason, subject=subject, windows_twin=windows_twin)


def windows_only(reason, subject, unix_twin=None):
    return Mark("win", reason, subject=subject, unix_twin=unix_twin)


def link(target, path):
    try:
        os.symlink(target, path)
    except OSError as e:
        if getattr(e, "winerror", None) == 1314:
            raise unittest.SkipTest("this Windows account may not make a link (WinError 1314: the privilege is not "
                                    "held, as for a standard account without Developer Mode); the test needs one, "
                                    "so it is not run here") from None
        raise


def where_node(path=None):
    import shutil  # here: a test that plays Windows by os.name imports this file, and shutil then asks for Windows' own
    return shutil.which("node", path=path)


def node(what):
    """The program name a test starts Node by, the one place that asks whether it is there (G14.18): where it is not,
    the test is not run here, in words that name Node and what it would have run. A test that asks inside a subTest
    carries needs_node as well, so that the whole test is named, not a part of it."""
    if not where_node():
        raise unittest.SkipTest(f"no node program here to run {what}")
    return "node"


def needs_node(what):
    """The mark of a test that reaches node() inside a subTest or after other checks: asked before its first line."""
    def mark(fn):
        @functools.wraps(fn)
        def asked(*args, **kw):
            node(what)
            return fn(*args, **kw)
        return asked
    return mark


def browser(what):
    """The Chrome, Chromium or Edge a test starts to read what the page's own style makes (row D167), the one place that asks
    whether it is there: where none is, the test is not run here, in words that name it."""
    import shutil
    for name in ("google-chrome", "chromium", "chromium-browser"):
        if shutil.which(name):
            return name
    if os.name == "nt":  # their installers put neither on the PATH; Edge is built on Chromium and comes with Windows
        for top in filter(os.path.isabs, (os.environ.get(k, "") for k in ("ProgramFiles", "ProgramFiles(x86)"))):
            for rest in (("Google", "Chrome", "Application", "chrome.exe"), ("Microsoft", "Edge", "Application", "msedge.exe")):
                if os.path.isfile(os.path.join(top, *rest)):
                    return os.path.join(top, *rest)
    raise unittest.SkipTest(f"no Chrome, Chromium or, on Windows, Edge program here to run {what}")


def tests_in(path):
    """How many tests a file holds, read from its text: what a run would have run."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    return sum(1 for c in tree.body if isinstance(c, ast.ClassDef)
               for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"))


def whole_file(mark):
    if mark.kind == "win":
        raise ValueError("whole_file takes a mark that keeps a test from Windows, never windows_only")
    if os.name != "nt":
        return
    caller = sys._getframe(1).f_globals
    if caller.get("__name__") != "__main__":
        raise unittest.SkipTest(mark.words())
    path = caller.get("__file__") or sys.argv[0]
    where = os.environ.get("DASHBOARD_FINISH")
    if where:
        with open(where, "w", encoding="utf-8") as f:
            f.write(json.dumps({"file": os.path.basename(path), "ran": 0, "ok": False, "failures": 0, "errors": 0,
                                "skipped": 0, "tests": tests_in(path), "not_run_here": mark.words()}) + "\n")
    print(f"not run here: {os.path.basename(path)}, {tests_in(path)} tests: {mark.words()}")
    sys.exit(0)


def _call_name(node) -> str:
    f = node.func if isinstance(node, ast.Call) else node
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""


MARKS = ("not_on_windows_yet", "unix_only", "windows_only")


def _mark_of(call, where) -> tuple:
    """One mark's call read from the text: its kind and arguments, or a problem when an argument is not plain text."""
    name = _call_name(call)
    params = {"not_on_windows_yet": ("row", "reason"), "unix_only": ("reason", "subject", "windows_twin"),
              "windows_only": ("reason", "subject", "unix_twin")}[name]
    got = dict(zip(params, call.args))
    got.update({k.arg: k.value for k in call.keywords})
    if set(got) - set(params) or not all(isinstance(x, ast.Constant) for x in got.values()):
        return None, f"{where}: its {name} mark is not plain text in the order {params}"
    val = {k: x.value for k, x in got.items()}
    if name == "not_on_windows_yet":
        if not (isinstance(val.get("row"), str) and val.get("reason")):
            return None, f"{where}: not_on_windows_yet names a row and a reason"
        return {"kind": "yet", "row": val["row"], "reason": val["reason"]}, ""
    if not (val.get("reason") and val.get("subject")):
        return None, f"{where}: {name} names a reason and a subject"
    if name == "windows_only":
        return {"kind": "win", "subject": val["subject"], "twin": val.get("unix_twin"), "reason": val["reason"]}, ""
    return {"kind": "unix", "subject": val["subject"], "twin": val.get("windows_twin"), "reason": val["reason"]}, ""


def read_marks(tests_dir: str = HERE) -> tuple:
    """G14.12: every mark in the test files, read from their text: {test name: mark}, and the problems found."""
    marks, problems = {}, []
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        with open(os.path.join(tests_dir, name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        whole = None
        for st in tree.body:
            if (isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and _call_name(st.value) == "whole_file"):
                inner = st.value.args[0] if st.value.args else None
                if not (isinstance(inner, ast.Call) and _call_name(inner) in MARKS):
                    problems.append(f"{name}: whole_file takes one mark")
                    continue
                if _call_name(inner) == "windows_only":
                    problems.append(f"{name}: whole_file takes a mark that keeps a test from Windows")
                    continue
                whole, p = _mark_of(inner, name)
                problems += [p] if p else []
        for c in tree.body:
            if not isinstance(c, ast.ClassDef):
                continue
            for fn in c.body:
                if not (isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith("test")):
                    continue
                own = [d for d in fn.decorator_list if isinstance(d, ast.Call) and _call_name(d) in MARKS]
                if len(own) + bool(whole) > 1:
                    problems.append(f"{name}: {fn.name} carries more than one mark")
                    continue
                if whole:
                    marks[fn.name] = dict(whole, file=name, cls=c.name, whole=True)
                elif own:
                    m, p = _mark_of(own[0], f"{name}: {fn.name}")
                    if p:
                        problems.append(p)
                    else:
                        marks[fn.name] = dict(m, file=name, cls=c.name, whole=False)
    return marks, problems
