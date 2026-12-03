"""G14.4: run every test file in a process of its own and decide green OUTSIDE the test processes.

Run: python3 -I tests/run_all.py            (what CI runs; every test file with -v, so the log names each test)

A file is green only when its process exits 0 AND it wrote its finish line (tests/finish.py) saying it ran at
least one test and succeeded. Exit 0 with no finish line is a run that ended early: refused, whatever it printed.
The last line printed here is "all N test files finished green" only when every file did.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
# Windows keeps TEMP inside the person's profile: there the suite's own folders (the finish lines here, the guard's
# temporary home) go under a folder outside it, named by DASHBOARD_TEST_ROOT (a sitting sets it, and removes it after)
# or by RUNNER_TEMP (a hosted runner's own). Elsewhere: None, and the system's temporary folder is used.
ROOT_NAMES = ("DASHBOARD_TEST_ROOT", "RUNNER_TEMP")


def suite_root():
    if os.name != "nt":
        return None
    return next((os.environ[k] for k in ROOT_NAMES if os.environ.get(k)), "")


def run_all(tests_dir=HERE, out=sys.stdout):
    files = sorted(n for n in os.listdir(tests_dir) if n.startswith("test_") and n.endswith(".py"))
    if not files:
        print("no test files found: nothing ran, so this is not green", file=out)
        return 1
    bad = []
    root = suite_root()
    if root == "":
        print("on Windows the suite's own folders go outside the person's profile: set DASHBOARD_TEST_ROOT to a folder "
              "outside it; nothing ran, so this is not green", file=out)
        return 1
    with tempfile.TemporaryDirectory(prefix="dashboard-finish-", dir=root) as d:
        for n in files:
            finish = os.path.join(d, n + ".json")
            env = dict(os.environ, DASHBOARD_FINISH=finish)
            print(f"=== {n}", file=out, flush=True)
            r = subprocess.run([sys.executable, "-I", os.path.join(tests_dir, n), "-v"], env=env, cwd=tests_dir,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            out.write(r.stdout)
            try:
                with open(finish, encoding="utf-8") as f:
                    said = json.loads(f.read())
            except (OSError, ValueError):
                said = None
            if said is None:
                bad.append(f"{n}: exit {r.returncode} and no finish line: the run ended before its last test")
            elif r.returncode != 0 or not said.get("ok"):
                bad.append(f"{n}: exit {r.returncode}; ran {said.get('ran')}, failures {said.get('failures')}, "
                           f"errors {said.get('errors')}")
            else:
                print(f"--- {n}: finished, {said['ran']} ran, {said['skipped']} skipped", file=out)
    for line in bad:
        print(f"NOT GREEN: {line}", file=out)
    if bad:
        return 1
    print(f"all {len(files)} test files finished green", file=out)
    return 0


if __name__ == "__main__":
    sys.exit(run_all(sys.argv[1] if len(sys.argv) > 1 else HERE))
