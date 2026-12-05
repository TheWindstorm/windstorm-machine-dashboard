"""G14.4: run every test file in a process of its own and decide green OUTSIDE the test processes.

Run: python3 -I tests/run_all.py            (what CI runs; every test file with -v, so the log names each test)

A file is green only when its process exits 0 AND it wrote its finish line (tests/finish.py) saying it ran at
least one test and succeeded. Exit 0 with no finish line is a run that ended early: refused, whatever it printed.
The last line printed here is "all N test files finished green" only when every file did. A test not run here (a
machine skip, or a Windows mark, tests/marks.py) is listed with its reason and counted in the last line, never as a
pass; a whole file marked on Windows ran nothing, is never green, and is counted by its tests. Each file has a time
limit (FILE_LIMIT_S, or DASHBOARD_FILE_LIMIT_S where it is set): a file that does not finish in it is ended with every
process it started (its own process group on Unix, a job of its own on Windows), is not green, and the run goes on.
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
FILE_LIMIT_S = 900  # one test file's time limit; the slowest file takes about a minute


def file_limit():
    try:
        return max(1, int(os.environ.get("DASHBOARD_FILE_LIMIT_S", "")))
    except ValueError:
        return FILE_LIMIT_S


class _Job:
    """Windows: a job of the runner's own that holds a test file's process and every process it starts, ended whole
    at the limit and when its handle closes (kill on close). The handle is never inherited."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as w
        self.c, k = ctypes, ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.argtypes, k.CreateJobObjectW.restype = [ctypes.c_void_p, w.LPCWSTR], w.HANDLE
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
        k.CloseHandle.argtypes = [w.HANDLE]

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD), ("SchedulingClass", w.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", ctypes.c_uint64 * 6),
                        ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
        self.k, self.h = k, k.CreateJobObjectW(None, None)
        if not self.h:
            raise ctypes.WinError(ctypes.get_last_error())
        info = Extended()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(self.h, 9, ctypes.byref(info), ctypes.sizeof(info)):
            e = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise e

    def hold(self, p):
        if not self.k.AssignProcessToJobObject(self.h, int(p._handle)):
            raise self.c.WinError(self.c.get_last_error())

    def end(self):
        self.k.TerminateJobObject(self.h, 1)

    def close(self):
        if self.h:
            self.k.CloseHandle(self.h)
            self.h = None


def run_file(argv, limit, **kw):
    """A test file's process, held with every process it starts: (its exit code, its output, None) when it finished
    in time, or (None, its output so far, how its tree was ended) when it did not."""
    job, why_not = None, ""
    if os.name == "nt":
        p = subprocess.Popen(argv, **kw)
        try:
            job = _Job()
            job.hold(p)
        except Exception as e:  # any failure to hold the tree: the file still runs, and its line says so
            if job:
                job.close()
            job, why_not = None, (f" (the processes it started could not be held: {type(e).__name__}"
                                  + (f", Windows error {e.winerror})" if getattr(e, "winerror", None) else ")"))
    else:
        p = subprocess.Popen(argv, start_new_session=True, **kw)
    try:
        try:
            out, _ = p.communicate(timeout=limit)
            return p.returncode, out, None
        except subprocess.TimeoutExpired:
            if job:
                job.end()
            elif os.name == "nt":
                p.kill()
            else:
                os.killpg(p.pid, 9)  # SIGKILL to the file's own process group: it and what it started
            try:
                out, _ = p.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                out = ""
            ended = ("its process and every process it started were ended" if (job or os.name != "nt")
                     else "its process was ended" + why_not)
            return None, out or "", ended
    finally:
        if job:
            job.close()


def suite_root():
    """None off Windows; on Windows the first of ROOT_NAMES that is set, or "" for none, or for one that sits inside
    the person's profile (checked before anything is made, as the guard checks it)."""
    if os.name != "nt":
        return None
    root = next((os.environ[k] for k in ROOT_NAMES if os.environ.get(k)), "")
    home = os.path.normcase(os.path.realpath(os.environ.get("USERPROFILE") or os.path.expanduser("~")))
    at = os.path.normcase(os.path.realpath(root)) if root else ""
    return "" if not root or at == home or at.startswith(home + os.sep) else root


def run_all(tests_dir=HERE, out=sys.stdout):
    files = sorted(n for n in os.listdir(tests_dir) if n.startswith("test_") and n.endswith(".py"))
    if not files:
        print("no test files found: nothing ran, so this is not green", file=out)
        return 1
    bad, skips, whole = [], [], []
    root, limit = suite_root(), file_limit()
    if root == "":
        print("on Windows the suite's own folders go outside the person's profile: set DASHBOARD_TEST_ROOT to a folder "
              "outside it (none was set, or the one set is inside it); nothing ran, so this is not green", file=out)
        return 1
    with tempfile.TemporaryDirectory(prefix="dashboard-finish-", dir=root) as d:
        for n in files:
            finish = os.path.join(d, n + ".json")
            env = dict(os.environ, DASHBOARD_FINISH=finish)
            print(f"=== {n}", file=out, flush=True)
            # what a file printed is shown, never decided on (its finish line decides): on Windows a test process
            # writes its pipe in the code page, so a byte that is not UTF-8 is shown as its escape and the run goes on
            code, printed, ended = run_file([sys.executable, "-I", os.path.join(tests_dir, n), "-v"], limit, env=env,
                                            cwd=tests_dir, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                            errors="backslashreplace")
            out.write(shown(closed(printed), out))
            if ended:
                bad.append(f"{n}: did not finish in {limit} s; {ended}")
                continue
            said = finish_of(finish)
            if said is not None and code == 0 and isinstance(said.get("not_run_here"), str):
                # G14.12: a whole file marked on Windows ran nothing: listed with its reason and count, never green
                whole.append((n, said.get("tests", 0), said["not_run_here"]))
                continue
            if said is None:
                bad.append(f"{n}: exit {code} and no finish line: the run ended before its last test")
            else:
                # G14.12: a reader adds the counts, so a file's tests not run here are listed, green or not
                skips += [(n, why) for why in said.get("not_run_here") or []]
                if code != 0 or not said.get("ok"):
                    bad.append(f"{n}: exit {code}; ran {said.get('ran')}, failures {said.get('failures')}, "
                               f"errors {said.get('errors')}")
                else:
                    print(f"--- {n}: finished, {said['ran']} ran, {said['skipped']} skipped", file=out)
    for n, why in skips:
        print(shown(f"not run here: {n}: {why}", out), file=out)
    for n, count, why in whole:
        print(shown(f"not run here: {n}, {count} tests: {why}", out), file=out)
    for line in bad:
        print(f"NOT GREEN: {line}", file=out)
    if bad:
        return 1
    print(last_line(len(files) - len(whole), len(skips), whole), file=out)
    return 0


def closed(text):
    """A file's output with its last line closed: a run that ends early may leave it open, and the next line of ours
    (the next file's "=== ", a NOT GREEN line) must start a line of its own, so a log read by name never runs two
    lines together."""
    return text + "\n" if text and not text.endswith("\n") else text


def shown(text, out):
    """The text as the runner's own output can carry it: on Windows that output is the code page (cp1252 on the hosted
    runner), so a character it has no room for is written as its escape (\\u2713), never a stop."""
    encoding = getattr(out, "encoding", None) or "utf-8"
    return text.encode(encoding, "backslashreplace").decode(encoding)


def finish_of(path):
    """A file's finish line, as its own result wrote it; None when there is none or it cannot be read."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.loads(f.read())
    except (OSError, ValueError):
        return None


def last_line(green, skipped, whole):
    """G14.12: green counts only the files that ran; a test not run here is counted and said, never a pass."""
    if not skipped and not whole:
        return f"all {green} test files finished green"
    in_whole = sum(count for _, count, _ in whole)
    head = f"all {green} test files that ran finished green" if whole else f"all {green} test files finished green"
    said = f"{head}; {skipped + in_whole} tests not run here"
    if whole:
        files = f"{len(whole)} whole file" + ("s" if len(whole) > 1 else "")
        said += f", in {files}" if not skipped else f", {in_whole} of them in {files}"
    return said


if __name__ == "__main__":
    sys.exit(run_all(sys.argv[1] if len(sys.argv) > 1 else HERE))
