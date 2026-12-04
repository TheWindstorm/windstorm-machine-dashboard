"""G14.12: the marks of a test that does not run on Windows, each with its reason, counted, and never a pass.

Two marks, and a form for a whole file (the maintainer's ruling of 2026-12-03):

- not_on_windows_yet(row, reason): the test's subject is read on Windows from 0.2.0; the row named is that version's
  row (open, due 0.2.0) that makes it run there. From 0.2.0 the gate refuses every such mark left.
- unix_only(reason, subject, windows_twin=None): the test's subject is a Unix one. Where Windows reads the same thing
  its own way, windows_twin names the Windows test, which must exist and, from 0.2.0, pass on Windows. Where the
  subject has no Windows counterpart (/var, macmon, Apple's python3), windows_twin is None.
- link(target, path): every link a test makes. A Windows account that may not make links (WinError 1314: a standard
  account without Developer Mode) is a condition of the machine: the test is not run here, in words that name the
  refusal, never a pass. Any other failure is the test's own and is raised.
- whole_file(mark): as a file's first act, for a file that cannot even be imported on Windows. On Windows, run as a
  script, it writes the file's finish line (no test ran, why, and how many tests the file holds, counted by reading
  it) and ends 0; imported by a test loader, it raises SkipTest with the same words. Elsewhere it does nothing.

The gate (tests/test_strand.py) reads every mark from the files' text, and holds each to its row, and no test of a
row whose promise names Windows may carry one. Every mark acts only where os.name is "nt".
"""
import ast
import json
import os
import sys
import unittest

ON_WINDOWS_DUE = "0.2.0"


class Mark:
    def __init__(self, kind, reason, row=None, subject=None, windows_twin=None):
        self.kind, self.reason, self.row, self.subject, self.twin = kind, reason, row, subject, windows_twin

    def words(self):
        if self.kind == "yet":
            return f"not on Windows yet ({self.row}, due {ON_WINDOWS_DUE}): {self.reason}"
        twin = f"; its Windows twin: {self.twin}" if self.twin else "; nothing like it on Windows"
        return f"only on Unix ({self.subject}{twin}): {self.reason}"

    def __call__(self, fn):
        return unittest.skipIf(os.name == "nt", self.words())(fn)


def not_on_windows_yet(row, reason):
    return Mark("yet", reason, row=row)


def unix_only(reason, subject, windows_twin=None):
    return Mark("unix", reason, subject=subject, windows_twin=windows_twin)


def link(target, path):
    try:
        os.symlink(target, path)
    except OSError as e:
        if getattr(e, "winerror", None) == 1314:
            raise unittest.SkipTest("this Windows account may not make a link (WinError 1314: the privilege is not "
                                    "held, as for a standard account without Developer Mode); the test needs one, "
                                    "so it is not run here") from None
        raise


def tests_in(path):
    """How many tests a file holds, read from its text: what a run would have run."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    return sum(1 for c in tree.body if isinstance(c, ast.ClassDef)
               for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"))


def whole_file(mark):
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
