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
    return dict(os.environ, HOME=home, USERPROFILE=home, XDG_STATE_HOME=os.path.join(home, "state"),
                XDG_DATA_HOME=os.path.join(home, "data"), XDG_CONFIG_HOME=os.path.join(home, "config"),
                XDG_CACHE_HOME=os.path.join(home, "cache"))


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


def folder_of(home):
    """The state folder the command uses under this home (Linux's place; the suite's Mac runs are mac_real.py)."""
    return os.path.join(home, "data", d.NAME)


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
        self.said(["show", "--line"], d.WINDOWS_EXIT if WINDOWS else 0)

    def test_G13_5_a_stop_line_into_a_closed_reader_ends_with_its_code(self):
        self.said(["no-such-command"], d.WINDOWS_EXIT if WINDOWS else 2)
        self.said(["show", "--width", "x"], d.WINDOWS_EXIT if WINDOWS else 2)

    def test_G13_5_a_line_that_needs_the_person_into_a_closed_reader_ends_with_its_code(self):
        """collect beside a newer version at work: its numbered block asks the person to start a new session; the
        block goes to a reader that has stopped, and the code is the block's own, the snapshot untouched."""
        folder = plant(self.home, version="9.9.9")
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            before = f.read()
        self.said(["collect"], d.WINDOWS_EXIT if WINDOWS else d.NEWER_EXIT)
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            self.assertEqual(f.read(), before)

    def test_G13_5_the_floor_line_into_a_closed_reader_ends_7_and_makes_nothing(self):
        self.said(["collect"], 7, old=True)
        self.assertEqual(os.listdir(self.home), [])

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
                         (d.WINDOWS_EXIT if WINDOWS else 0, ""))
        if not WINDOWS:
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
