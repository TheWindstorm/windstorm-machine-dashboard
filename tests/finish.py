"""G14.4: a test file's own last word, written from the runner's own result, never from text a test can print.

Every test file ends with `finish.main()` in place of `unittest.main()`. It runs the file's tests, and only when
the run has finished it writes one line of JSON to the file that DASHBOARD_FINISH names: how many tests ran and
whether the run succeeded. A test that ends the process early (os._exit(0) in a test, or in a child that forked)
leaves no such file, and tests/run_all.py, which runs every file in a process of its own, refuses the run.
"""
import json
import os
import sys
import unittest


def main():
    prog = unittest.main(module="__main__", exit=False)
    r = prog.result
    ok = r.wasSuccessful() and r.testsRun > 0
    where = os.environ.get("DASHBOARD_FINISH")
    if where:
        with open(where, "w", encoding="utf-8") as f:
            f.write(json.dumps({"file": os.path.basename(sys.argv[0]), "ran": r.testsRun, "ok": ok,
                                "failures": len(r.failures), "errors": len(r.errors),
                                "skipped": len(r.skipped),
                                "not_run_here": [f"{t._testMethodName}: {why}" for t, why in r.skipped]}) + "\n")
    sys.exit(0 if ok else 1)
