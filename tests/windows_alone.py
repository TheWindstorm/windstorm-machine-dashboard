"""G14.12: every test marked windows_only, run on Windows by itself, by its node id (the maintainer's word of 2026-12-05).

Run: python -I tests/windows_alone.py      (the windows job runs it after run_all, whether run_all held or not)

A windows_only test (tests/marks.py) counts toward a row or a codon only by its own pass on Windows, and that pass
counts only from a run where it ran by itself, by its node id, on that system, at that head: a pass inside the whole
suite is not enough. Every such test, read from the files' text by marks.read_marks (the gate's own reader), runs here
in a process of its own, `python -I tests/<file> -v <Class>.<test>`, held as run_all holds a file (its time limit,
and every process it starts ended with it). One line names each with its outcome: "alone: <file> <Class>.<test>:
PASSED", or NOT PASSED with why. PASSED only when the process exits 0 and its finish line (tests/finish.py) says one
test ran, none was skipped, and the run succeeded. Off Windows the mark keeps each from running, so each is NOT PASSED
there, never a pass. Ends 1 when any is not PASSED, when a mark cannot be read, or when none is found.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import marks  # noqa: E402
import run_all  # noqa: E402


def why_not(code, said, ended, limit):
    """None when the one test named passed by itself; otherwise why not, in words."""
    if ended:
        return f"did not finish in {limit} s; {ended}"
    if said is None:
        return f"exit {code} and no finish line: the run ended before its last test"
    if said.get("skipped"):
        return "not run here: " + "; ".join(said.get("not_run_here") or ["a skip"])
    if said.get("ran") != 1:
        return f"ran {said.get('ran')} tests, not the one named"
    if code != 0 or not said.get("ok"):
        return f"exit {code}; failures {said.get('failures')}, errors {said.get('errors')}"
    return None


def alone(tests_dir=HERE, out=sys.stdout):
    found, problems = marks.read_marks(tests_dir)
    own = sorted((m["file"], m["cls"], t) for t, m in found.items() if m["kind"] == "win")
    if problems:
        for p in problems:
            print(run_all.shown(f"NOT GREEN: a mark that cannot be read: {p}", out), file=out)
        return 1
    if not own:
        print("no windows_only test found: nothing ran, so this is not green", file=out)
        return 1
    root, limit = run_all.suite_root(), run_all.file_limit()
    if root == "":
        print("on Windows the suite's own folders go outside the person's profile: set DASHBOARD_TEST_ROOT to a folder "
              "outside it (none was set, or the one set is inside it); nothing ran, so this is not green", file=out)
        return 1
    lines, bad = [], 0
    with tempfile.TemporaryDirectory(prefix="dashboard-alone-", dir=root) as d:
        for i, (name, cls, test) in enumerate(own):
            node = f"{cls}.{test}"
            finish = os.path.join(d, f"{i}.json")
            print(f"=== {name} {node}", file=out, flush=True)
            code, printed, ended = run_all.run_file([sys.executable, "-I", os.path.join(tests_dir, name), "-v", node],
                                                    limit, env=dict(os.environ, DASHBOARD_FINISH=finish),
                                                    cwd=tests_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                                    text=True, encoding="utf-8", errors="backslashreplace")
            # a run that ends early may leave its last line open: closed here, so every line of ours starts a line
            out.write(run_all.shown(printed if printed.endswith("\n") or not printed else printed + "\n", out))
            why = why_not(code, None if ended else run_all.finish_of(finish), ended, limit)
            bad += why is not None
            lines.append(f"alone: {name} {node}: " + ("PASSED" if why is None else f"NOT PASSED ({why})"))
    for line in lines:
        print(run_all.shown(line, out), file=out)
    if bad:
        print(f"NOT GREEN: {bad} of {len(own)} windows_only tests not PASSED", file=out)
        return 1
    print(f"all {len(own)} windows_only tests PASSED, each run by itself", file=out)
    return 0


if __name__ == "__main__":
    sys.exit(alone(sys.argv[1] if len(sys.argv) > 1 else HERE))
