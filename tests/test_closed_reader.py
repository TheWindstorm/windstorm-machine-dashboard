"""G13.5: a line printed to a reader that has stopped reading still ends with the code that line promises.

Each kind of line goes through the command as a person runs it, under the floor tests' guard (any read of this
machine's own folders, and any program start, ends the run with REACHED), into a pipe whose reading end is already
closed: a stop, a line that needs the person, a success, the floor, and the page's link. Each ends with its own code,
writes nothing to stderr (no traceback, no "Exception ignored"), and leaves nothing half-made. On Linux a write to a
closed pipe fails with BrokenPipeError; on Windows with OSError [Errno 22]: the tool takes both (the maintainer's
word of 2026-12-05). On Windows this version reads nothing (G13.4): there every command but --version ends with the
Windows words' own code, into a closed reader too.
"""
import errno
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import finish  # noqa: E402
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
from test_floor import GUARD, OLD, RUN, TOOL  # noqa: E402  the guard the floor tests run the tool under
import test_show  # noqa: E402  its planted snapshot, every panel filled

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

WINDOWS = os.name == "nt"


def env_of(home):
    local = os.path.join(home, "AppData", "Local")  # Windows' place, never the runner's own
    if WINDOWS:  # a profile always has it; with none, every command rightly stops at "names no folder" (G15.2)
        os.makedirs(local, exist_ok=True)
    return dict(os.environ, HOME=home, USERPROFILE=home, XDG_STATE_HOME=os.path.join(home, "state"),
                XDG_DATA_HOME=os.path.join(home, "data"), XDG_CONFIG_HOME=os.path.join(home, "config"),
                XDG_CACHE_HOME=os.path.join(home, "cache"), LOCALAPPDATA=local)


def closed_run(args, home, old=False):
    """The command, its output into a pipe whose reading end is closed before it starts: (exit code, stderr)."""
    r, w = os.pipe()
    os.close(r)
    try:
        p = subprocess.run([sys.executable, "-I", "-c", GUARD + (OLD if old else "") + RUN, TOOL] + args, stdout=w,
                           stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env_of(home), timeout=60)
    finally:
        os.close(w)
    return p.returncode, p.stderr.decode("utf-8", "backslashreplace")


def held_by_the_guard(fds):
    """On Linux and a Mac, the guard's own imports (tempfile seeds random, which keeps /dev/urandom open) would take
    the lowest free descriptor, fd 1, before the tool starts; a run as a person starts it has no guard. So the closed
    descriptors are held while the guard is set up and let go before the tool runs: the tool finds them free, as
    Python's own start leaves them."""
    if WINDOWS:
        return "", ""
    return ("import os\n_held = [os.open(os.devnull, os.O_RDONLY) for _ in range(%d)]\n" % len(fds),
            "for _h in _held:\n    os.close(_h)\n")


def no_stream_run(argv, home, fds):
    """argv started with its standard streams fds (1, or 1 and 2) closed before it starts, as `cmd >&-` and
    `cmd >&- 2>&-` leave them, so Python finds no stream there and sys.stdout (and sys.stderr) is None: (exit code,
    stderr), stderr None where it was closed too. On Linux and a Mac the descriptors are closed between fork and
    exec; on Windows the child is started with no handle at all in their place (STARTUPINFO with
    STARTF_USESTDHANDLES, the closed stream's handle 0, the others inheritable, close_fds False). The road is the
    sister skill Windstorm Pit Board's (its tests/test_g6_3_p206_closed_reader.py, Apache-2.0), taken on the
    maintainer's word of 2026-12-05; the probe test holds that its child really starts with no stream there."""
    tmp = tempfile.mkdtemp()
    inp, err = os.path.join(tmp, "in"), os.path.join(tmp, "err")
    open(inp, "wb").close()
    with open(inp, "rb") as i, open(err, "wb") as e:
        if WINDOWS:
            import msvcrt
            hin, herr = msvcrt.get_osfhandle(i.fileno()), msvcrt.get_osfhandle(e.fileno())
            os.set_handle_inheritable(hin, True)
            os.set_handle_inheritable(herr, True)
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESTDHANDLES
            si.hStdInput, si.hStdOutput, si.hStdError = hin, 0, (0 if 2 in fds else herr)
            p = subprocess.run(argv, env=env_of(home), startupinfo=si, close_fds=False, timeout=60)
        else:
            def shut():
                for fd in fds:
                    os.close(fd)
            p = subprocess.run(argv, stdin=i, stderr=e, env=env_of(home), preexec_fn=shut, timeout=60)
    if 2 in fds:
        return p.returncode, None
    with open(err, encoding="utf-8", errors="backslashreplace") as f:
        return p.returncode, f.read()


def closed_before_run(code, args, home, fds, extra=(), first=""):
    """The command with its standard streams fds closed before the run (no_stream_run), under the floor tests' guard:
    (exit code, stderr). first: the child's own act before the tool's (a file it opens, on Unix)."""
    hold, let_go = held_by_the_guard(fds)
    return no_stream_run([sys.executable, "-I", "-c", hold + code[0] + let_go + first + code[1], TOOL] + list(extra)
                         + args, home, fds)


# the probe: the child says, by its code, whether its streams were None at its start (1: stdout had one; 2: stderr)
PROBE = ("import sys; out, err = sys.stdout is None, sys.stderr is None; "
         "err or sys.stderr.write('stdout None at its start: %s\\n' % out); sys.exit((not out) + 2 * (not err))")


def folder_of(home):
    """The state folder the command uses under this home: Linux's place, or Windows' under LOCALAPPDATA (G15.2); the
    suite's Mac runs are mac_real.py."""
    if WINDOWS:
        return os.path.join(home, "AppData", "Local", d.NAME)
    return os.path.join(home, "data", d.NAME)


def made_by_the_run(home):
    """Everything under the home but the profile's own AppData\\Local, laid by env_of on Windows (what is in it counts)."""
    laid = {"AppData", os.path.join("AppData", "Local")} if WINDOWS else set()
    return sorted(p for p in (os.path.relpath(os.path.join(w, n), home) for w, ds, fs in os.walk(home) for n in ds + fs)
                  if p not in laid)


def plant(home, **over):
    folder = folder_of(home)
    os.makedirs(folder, mode=0o700)
    with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
        json.dump(dict(test_show.planted(), at=time.time(), **over), f)
    return folder


class ClosedReader(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()

    def said(self, args, want, old=False):
        code, err = closed_run(args, self.home, old=old)
        self.assertEqual((code, err), (want, ""), args)

    def test_G13_5_a_success_line_into_a_closed_reader_ends_0(self):
        self.said(["--version"], 0)

    def test_G13_5_the_terminal_panel_line_into_a_closed_reader_ends_0(self):
        """show --line through the command, from a planted snapshot this version wrote a moment ago: the collector
        finds it fresh and reads nothing; the panel line goes to a reader that has stopped, and the code is 0."""
        plant(self.home)
        self.said(["show", "--line"], 0)

    def test_G13_5_a_stop_line_into_a_closed_reader_ends_with_its_code(self):
        self.said(["no-such-command"], 2)
        self.said(["show", "--width", "x"], 2)

    def test_G13_5_a_line_that_needs_the_person_into_a_closed_reader_ends_with_its_code(self):
        """collect beside a newer version at work: its numbered block asks the person to start a new session; the
        block goes to a reader that has stopped, and the code is the block's own, the snapshot untouched."""
        folder = plant(self.home, version="9.9.9")
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            before = f.read()
        self.said(["collect"], d.NEWER_EXIT)
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), before)

    def test_G13_5_the_floor_line_into_a_closed_reader_ends_7_and_makes_nothing(self):
        self.said(["collect"], 7, old=True)
        self.assertEqual(made_by_the_run(self.home), [])

    def test_G13_5_the_pages_link_into_a_closed_reader_stops_the_page_and_clears_its_key(self):
        """The page's link goes to a reader that has stopped: nobody can open the page, so it stops at once, as a
        page ended by a signal does: exit 0, nothing on stderr, and page.json carries no key. Its start reads the
        machine's table of connections, so here main() runs in a process of its own under the same guard with that
        one reader stood in (the page tests' own stand-in); the command itself is seen on a booked guest."""
        child = (GUARD + "sys.path.insert(0, os.path.dirname(sys.argv[1]))\nimport dashboard as d\n"
                 "d.table_owner = lambda root, me: (lambda peer, local: d.PEER_OWN)\n"
                 "sys.exit(d.main(['dashboard.py', 'page']))\n")
        r, w = os.pipe()
        os.close(r)
        try:
            p = subprocess.run([sys.executable, "-I", "-c", child, TOOL], stdout=w, stderr=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, env=env_of(self.home), timeout=60)
        finally:
            os.close(w)
        self.assertEqual((p.returncode, p.stderr.decode("utf-8", "backslashreplace")),
                         (0, ""))
        with open(os.path.join(folder_of(self.home), "page.json"), encoding="utf-8") as f:
            self.assertNotIn("key", json.loads(f.read()))

    def test_G13_5_a_write_that_fails_for_another_cause_is_raised_never_swallowed(self):
        """Only a reader that has stopped is let go (BrokenPipeError, errno EPIPE or EINVAL); a write that fails for
        another cause, here a full disk (ENOSPC), on write or on flush, is raised as before: a command whose output
        goes to a full disk never ends in silence with its code (the maintainer's word of 2026-12-05)."""
        class Failing:
            def __init__(self, err):
                self.err = err

            def write(self, text):
                raise OSError(self.err, os.strerror(self.err))

            def flush(self):
                raise OSError(self.err, os.strerror(self.err))

        for act in ("write", "flush"):
            out = d.Out(Failing(errno.ENOSPC))
            with self.assertRaises(OSError) as e:
                out.write("words\n") if act == "write" else out.flush()
            self.assertEqual((e.exception.errno, out.gone), (errno.ENOSPC, False), act)
            for gone in (errno.EPIPE, errno.EINVAL):
                out = d.Out(Failing(gone))
                self.assertEqual(out.write("words\n") if act == "write" else out.flush(),
                                 len("words\n") if act == "write" else None)
                self.assertTrue(out.gone, (act, gone))
        self.assertFalse(d.reader_gone(OSError(errno.ENOSPC, "full")))

    def test_G13_5_a_child_started_by_the_closed_before_road_finds_no_stream_there(self):
        """The probe under the tests of a stream closed before the run: a Python child started by their own road
        (no_stream_run; on Windows STARTUPINFO with no handle in its place) finds sys.stdout None at its start, and
        with both closed sys.stderr None too, so those tests read a stream closed before the run and never a stream
        the system gave anyway (the maintainer's word of 2026-12-05)."""
        for fds in ((1,), (1, 2)):
            code, err = no_stream_run([sys.executable, "-I", "-c", PROBE], tempfile.mkdtemp(), fds)
            self.assertEqual((code, err if err is None else err.strip()),
                             (0, None) if 2 in fds else (2, "stdout None at its start: True"), fds)

    def test_G13_5_every_kind_of_line_with_its_stream_closed_before_the_run_ends_with_its_code(self):
        """A stream closed before the run (`cmd >&-`, `cmd >&- 2>&-`; Python then starts with sys.stdout, and
        sys.stderr, None) is a reader already gone: the words are dropped and each kind of line ends with its own
        code; with stdout alone closed, stderr stays empty (no traceback); nothing is half-made (the maintainer's
        word of 2026-12-05). A stop, a line that needs the person, a success, the floor, the terminal panel line and
        the page's link, each with fd 1 closed and with fd 1 and 2 closed."""
        main = (GUARD, RUN)
        page = (GUARD, "sys.path.insert(0, os.path.dirname(sys.argv[1]))\nimport dashboard as d\n"
                       "d.table_owner = lambda root, me: (lambda peer, local: d.PEER_OWN)\n"
                       "sys.exit(d.main(['dashboard.py', 'page']))\n")
        cases = (("stop", main, ["no-such-command"], None, 2),
                 ("stop, a wrong width", main, ["show", "--width", "x"], None, 2),
                 ("needs the person", main, ["collect"], {"version": "9.9.9"}, d.NEWER_EXIT),
                 ("success", main, ["--version"], None, 0),
                 ("floor", (GUARD, OLD + RUN), ["collect"], None, 7),
                 ("terminal panel line", main, ["show", "--line"], {}, 0),
                 ("page's link", page, [], None, 0))
        for name, code, args, planted, want in cases:
            for fds in ((1,), (1, 2)):
                home = tempfile.mkdtemp()
                before = None
                if planted is not None:
                    with open(os.path.join(plant(home, **planted), "snapshot.json"), encoding="utf-8") as f:
                        before = f.read()
                got = closed_before_run(code, args, home, fds)
                self.assertEqual(got, (want, None if 2 in fds else ""), (name, fds))
                if name == "floor":
                    self.assertEqual(made_by_the_run(home), [], (name, fds))
                if before is not None:
                    with open(os.path.join(folder_of(home), "snapshot.json"), encoding="utf-8") as f:
                        self.assertEqual(f.read(), before, (name, fds))
                if name == "page's link":
                    with open(os.path.join(folder_of(home), "page.json"), encoding="utf-8") as f:
                        self.assertNotIn("key", json.loads(f.read()), fds)

    def test_G13_5_with_its_stream_closed_before_the_run_no_file_of_the_run_takes_the_streams_place(self):
        """With fd 1 closed before the run, the next file a run opens would take fd 1, and every word printed would
        go into it. The tool's first act gives fd 1 (and fd 2) a writer on os.devnull, before any other open: the
        page, which writes page.json in the run, ends with fd 1 still the null device and page.json not fd 1, its
        words only JSON (the maintainer's word of 2026-12-05). The child reads fd 1 after the run and ends 97 if it
        is page.json, 98 if it is not the null device, 99 if it is closed. On Linux and a Mac a third run: a file the
        child itself opened before the tool's first act already holds fd 1; it is left in its place, never written
        over and never written to (96 if fd 1 is not that file after the run, or the file is not empty)."""
        check = (GUARD, "sys.path.insert(0, os.path.dirname(sys.argv[1]))\nimport dashboard as d\n"
                        "d.table_owner = lambda root, me: (lambda peer, local: d.PEER_OWN)\n"
                        "code = d.main(['dashboard.py', 'page'])\n"
                        "try:\n    st = os.fstat(1)\nexcept OSError:\n    sys.exit(99)\n"
                        "pj = os.path.join(sys.argv[2], 'page.json')\n"
                        "if os.path.exists(pj) and os.path.samestat(st, os.stat(pj)):\n    sys.exit(97)\n"
                        "if len(sys.argv) > 3:\n"
                        "    if not os.path.samestat(st, os.stat(sys.argv[3])) or os.path.getsize(sys.argv[3]):\n"
                        "        sys.exit(96)\n"
                        "elif os.name != 'nt' and not os.path.samestat(st, os.stat(os.devnull)):\n    sys.exit(98)\n"
                        "sys.exit(code)\n")
        runs = [(fds, False) for fds in ((1,), (1, 2))] + ([] if WINDOWS else [((1,), True)])
        for fds, held_before in runs:
            home = tempfile.mkdtemp()
            extra = [folder_of(home)] + ([os.path.join(home, "held-before")] if held_before else [])
            first = "_mine = os.open(sys.argv[3], os.O_WRONLY | os.O_CREAT, 0o600)\n" if held_before else ""
            got = closed_before_run(check, [], home, fds, extra=extra, first=first)
            self.assertEqual(got, (0, None if 2 in fds else ""), (fds, held_before))
            with open(os.path.join(folder_of(home), "page.json"), encoding="utf-8") as f:
                self.assertNotIn("key", json.loads(f.read()), (fds, held_before))

    @marks.unix_only("a full disk is planted by /dev/full, which only Unix has",
                     "a full disk planted by /dev/full",
                     windows_twin="test_G13_5_a_write_that_fails_for_another_cause_is_raised_never_swallowed")
    def test_G13_5_a_command_whose_output_goes_to_a_full_disk_is_never_said_done(self):
        """Through the command, its output on /dev/full (every write: ENOSPC): the success line and the floor's
        words each fail out loud, never with 0 or 7."""
        for args, old in ((["--version"], False), (["collect"], True)):
            fd = os.open("/dev/full", os.O_WRONLY)
            try:
                p = subprocess.run([sys.executable, "-I", "-c", GUARD + (OLD if old else "") + RUN, TOOL] + args,
                                   stdout=fd, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                   env=env_of(self.home), timeout=60)
            finally:
                os.close(fd)
            err = p.stderr.decode("utf-8", "backslashreplace")
            self.assertNotIn(p.returncode, (0, 7), (args, err))
            self.assertIn("No space left on device", err, args)

if __name__ == "__main__":
    finish.main()
