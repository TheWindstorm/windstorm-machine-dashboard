"""G1 and G2: reads have three answers, take the root they are handed, and the snapshot is written whole."""
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import standin  # noqa: E402  G1.7: one program of a test's own, on every system

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402


class Reads(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "proc"))

    def put(self, path, data, mode=0o644):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)
        os.chmod(full, mode)

    @marks.unix_only("a refusal is planted by mode 000 or 500, which Windows does not refuse by",
                     "a refusal planted by a mode",
                     windows_twin="test_G1_1_a_read_an_access_entry_refuses_is_could_not_be_read")
    def test_G1_1_every_read_has_three_answers(self):
        self.put("/proc/uptime", b"12.5 40.0\n")
        self.put("/proc/refused", b"x", mode=0o000)
        os.makedirs(os.path.join(self.root, "proc", "afolder"))
        self.put("/proc/binary", b"\xff\xfe\x00")
        got = {p: d.read_text(self.root, p).kind for p in ("/proc/uptime", "/proc/missing", "/proc/afolder", "/proc/binary")}
        self.assertEqual(got, {"/proc/uptime": d.VALUE, "/proc/missing": d.NOT_PRESENT,
                               "/proc/afolder": d.UNREADABLE, "/proc/binary": d.UNREADABLE})
        if os.getuid() != 0:  # root opens a 000 file: the refusal cannot be made as root
            self.assertEqual(d.read_text(self.root, "/proc/refused").kind, d.UNREADABLE)
        with self.assertRaises(ValueError):
            d.Answer("none")

    def test_G1_1_a_read_an_access_entry_refuses_is_could_not_be_read(self):
        """INV8's refusal on every system: the open of one planted file raises PermissionError (EACCES, "Access is
        denied"), as Windows answers a read an access entry refuses. The error is INJECTED: this proves the three
        answers, not that a real access rule on Windows reaches this open (that sighting is owed before 0.2.0)."""
        import builtins
        import errno
        from unittest import mock
        self.put("/proc/uptime", b"12.5 40.0\n")
        self.put("/proc/refused", b"12.5 40.0\n")
        refused = os.path.normcase(os.path.join(self.root, "proc", "refused"))
        real_open = builtins.open

        def denied(file, *a, **k):  # the access entry: a deny of read on this one file
            if isinstance(file, (str, bytes, os.PathLike)) and os.path.normcase(os.fsdecode(file)) == refused:
                raise PermissionError(errno.EACCES, "Access is denied", os.fsdecode(file))
            return real_open(file, *a, **k)
        with mock.patch("builtins.open", denied):
            a = d.read_text(self.root, "/proc/refused")
            b = d.read_text(self.root, "/proc/uptime")
        self.assertEqual((a.kind, a.value, a.why), (d.UNREADABLE, None, "/proc/refused: permission refused"))
        self.assertEqual((b.kind, b.value), (d.VALUE, "12.5 40.0\n"))  # the deny is on one file only

    def test_G1_2_missing_is_not_unreadable(self):
        self.put("/proc/empty", b"")
        self.assertEqual(d.read_text(self.root, "/proc/nothing/here").kind, d.NOT_PRESENT)
        self.assertEqual(d.read_text(self.root, "/proc/empty").kind, d.UNREADABLE)
        self.assertEqual(d.read_text(self.root, "/proc/empty", empty_ok=True).kind, d.VALUE)
        self.put("/proc/afile", b"x")
        self.assertEqual(d.read_text(self.root, "/proc/afile/below").kind, d.NOT_PRESENT)

    def test_G1_6_every_read_takes_the_root_it_is_handed(self):
        self.put("/proc/loadavg", b"planted 0 0\n")
        a = d.read_text(self.root, "/proc/loadavg")
        self.assertEqual(a.value.split()[0], "planted")
        self.assertNotIn(self.root, a.why)
        b = d.read_text(self.root, "/etc/os-release")  # not planted: the real one must not be read
        self.assertEqual(b.kind, d.NOT_PRESENT)

    def test_G1_8_a_file_longer_than_the_cap_is_could_not_be_read_never_cut(self):
        self.put("/proc/big", b"x" * d.READ_CAP)
        self.assertEqual(d.read_text(self.root, "/proc/big").kind, d.VALUE)
        self.put("/proc/big", b"x" * (d.READ_CAP + 1))
        a = d.read_text(self.root, "/proc/big")
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "/proc/big: longer than 1 MiB, so not read as if it were whole"))

    def test_G1_7_a_helper_runs_with_the_persons_environment_and_one_locale(self):
        b = tempfile.mkdtemp()
        standin.program(b, "nvidia-smi", "import os\ne = os.environ\n"
                        "say(f\"LC_ALL={e.get('LC_ALL', '')} LANGUAGE={e.get('LANGUAGE', 'unset')} \"\n"
                        "    f\"HOME_SET={'yes' if e.get('HOME') else ''} ARGS={' '.join(argv)}\\n\")",
                        os.path.join(b, "calls.log"))
        os.environ["LANGUAGE"] = "fr"
        try:
            a = d.helper("nvidia-smi", ["-q", "-d", "TEMPERATURE"], path=b)
        finally:
            del os.environ["LANGUAGE"]
        self.assertEqual(a.value.strip(), "LC_ALL=C.UTF-8 LANGUAGE=unset HOME_SET=yes ARGS=-q -d TEMPERATURE")
        self.assertEqual(d.helper("nvidia-smi", d.NVIDIA_LIMITS_ASK, path=tempfile.mkdtemp()).kind, d.NOT_PRESENT)


class Snapshot(unittest.TestCase):
    def test_G2_1_a_cut_run_leaves_a_whole_snapshot(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "snapshot.json")
        d.write_whole(path, '{"n": 1}')
        real_replace = os.replace

        def cut(*a, **k):
            raise KeyboardInterrupt("cut between the write and the rename")
        os.replace = cut
        try:
            with self.assertRaises(KeyboardInterrupt):
                d.write_whole(path, '{"n": 2}')
        finally:
            os.replace = real_replace
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"n": 1}')
        self.assertEqual(sorted(os.listdir(folder)), ["snapshot.json"])  # the cut write cleaned its own file
        # litter a killed run would leave, and a person's file that only looks alike
        for name in (".snapshot.json.4242.tmp", ".snapshot.json.mine.tmp", "notes.tmp"):
            open(os.path.join(folder, name), "w", encoding="utf-8").close()
        self.assertEqual(d.clear_litter(path), 1)
        self.assertEqual(sorted(os.listdir(folder)), [".snapshot.json.mine.tmp", "notes.tmp", "snapshot.json"])


class HeldFile(unittest.TestCase):
    """G2.13: Windows refuses a rename onto a file that any program holds open, also one that only reads it (error 5,
    seen on a real Windows 11 with Python's, Node's and Bun's reader). The refusals are injected here; the last test
    holds a real file open on the system it runs on."""

    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "views.json")
        d.write_whole(self.path, "old")

    def write(self, windows, code, times, limit=None):
        """(how often the rename was tried, the error that came out or None), the rename refused `times` times."""
        real, tried = os.replace, []

        def replace(a, b):
            tried.append(b)
            if len(tried) <= times:
                e = PermissionError(13, "injected")
                e.winerror = code
                raise e
            return real(a, b)
        with mock.patch.object(d, "IS_WINDOWS", windows), mock.patch("os.replace", replace), \
                mock.patch.object(d, "HELD_STEP_S", 0.001), \
                mock.patch.object(d, "HELD_S", d.HELD_S if limit is None else limit):
            try:
                d.write_whole(self.path, "new")
            except PermissionError as e:
                return len(tried), e
        return len(tried), None

    def text(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_G2_13_on_windows_a_rename_refused_by_a_reader_is_tried_again(self):
        for code in (5, 32):
            with self.subTest(code=code):
                d.write_whole(self.path, "old")
                self.assertEqual(self.write(True, code, 3), (4, None))
                self.assertEqual((self.text(), os.listdir(self.folder)), ("new", ["views.json"]))

    def test_G2_13_no_other_error_and_no_other_system_tries_again(self):
        for windows, code in ((True, 19), (True, None), (False, 5), (False, 32)):
            with self.subTest(windows=windows, code=code):
                tries, e = self.write(windows, code, 1)
                self.assertEqual((tries, type(e)), (1, PermissionError))
                self.assertEqual((self.text(), os.listdir(self.folder)), ("old", ["views.json"]))

    def test_G2_13_past_the_limit_the_old_file_stands_and_nothing_is_left_beside_it(self):
        self.assertLessEqual(d.HELD_S, 1.0)  # a run never waits long on one file
        began = time.monotonic()
        tries, e = self.write(True, 5, 10**9, limit=0.05)
        self.assertLess(time.monotonic() - began, 5)
        self.assertGreater(tries, 1)
        self.assertEqual((type(e), self.text(), os.listdir(self.folder)), (d.Held, "old", ["views.json"]))

    def test_G2_13_a_reader_that_holds_the_file_for_a_moment_costs_no_write_on_this_system(self):
        held, opened = open(self.path, encoding="utf-8"), threading.Event()

        def let_go():
            opened.wait(10)
            time.sleep(0.1)
            held.close()
        t = threading.Thread(target=let_go)
        t.start()
        try:
            opened.set()
            d.write_whole(self.path, "new")
        finally:
            t.join()
        self.assertEqual((self.text(), os.listdir(self.folder)), ("new", ["views.json"]))


class OwnFile(unittest.TestCase):
    """G2.14: a file of the tool's own is read in three answers: an error is never an absence. On Windows a read can
    be refused for the moment another run renames the file (seen on real Windows 11 and 10 with Python's reader)."""

    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "snapshot.json")
        d.write_whole(self.path, '{"n": 1}')

    def read(self, fn, windows, times, limit=None):
        """(the answer, how often the file was opened), its open refused `times` times."""
        real, opened = open, []

        def refuse(path, *a, **k):
            if path == self.path:
                opened.append(path)
                if len(opened) <= times:
                    raise PermissionError(13, "injected", path)
            return real(path, *a, **k)
        with mock.patch.object(d, "IS_WINDOWS", windows), mock.patch("builtins.open", refuse), \
                mock.patch.object(d, "HELD_STEP_S", 0.001), \
                mock.patch.object(d, "HELD_S", d.HELD_S if limit is None else limit):
            return fn(self.path), len(opened)

    def test_G2_14_a_file_of_our_own_reads_in_three_answers(self):
        self.assertEqual((d.read_own(self.path).kind, d.read_own(self.path).value), (d.VALUE, {"n": 1}))
        self.assertEqual(d.read_own(self.path + ".none").kind, d.NOT_PRESENT)
        for text in ('{"n"', ""):
            d.write_whole(self.path, text)
            a = d.read_own(self.path)
            self.assertEqual((a.kind, a.value, a.why), (d.UNREADABLE, None, "JSONDecodeError"), text)
        with open(self.path, "wb") as f:
            f.write(b"\xff\xfe{}")
        self.assertEqual(d.read_own(self.path).kind, d.UNREADABLE)

    def test_G2_14_a_refused_read_waits_a_short_limit_on_windows_alone(self):
        a, opened = self.read(d.read_own, True, 3)
        self.assertEqual((a.kind, a.value, opened), (d.VALUE, {"n": 1}, 4))
        a, opened = self.read(d.read_own, True, 10**9, limit=0.05)
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "PermissionError"))
        self.assertGreater(opened, 1)
        a, opened = self.read(d.read_own, False, 1)
        self.assertEqual((a.kind, a.why, opened), (d.UNREADABLE, "PermissionError", 1))

    def test_G2_14_no_other_file_is_waited_for(self):
        self.assertEqual(self.read(d.read_json, True, 1), (None, 1))  # each session's record is read by this one


class Rates(unittest.TestCase):
    def test_G2_3_a_rate_needs_a_window_of_three_seconds(self):
        before = d.Answer(d.VALUE, {"eth0": (0, 0)})
        now = d.Answer(d.VALUE, {"eth0": (3000, 300)})
        everything = lambda name: True  # noqa: E731
        for seconds, kind in ((None, d.NEXT_READ), (0, d.NEXT_READ), (2.9, d.NEXT_READ), (3, d.VALUE)):
            self.assertEqual(d._rates(before, now, seconds, everything).kind, kind, seconds)
        self.assertEqual(d._rates(before, now, 3, everything).value, {"eth0": [1000, 100]})
        one = d._rates(None, now, 3, everything)
        self.assertEqual((one.kind, one.value), (d.NEXT_READ, None))  # never a number, never zero
        self.assertIn("one reading", one.why)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
