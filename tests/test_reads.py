"""G1 and G2: reads have three answers, take the root they are handed, and the snapshot is written whole."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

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
        with open(path) as f:
            self.assertEqual(f.read(), '{"n": 1}')
        self.assertEqual(sorted(os.listdir(folder)), ["snapshot.json"])  # the cut write cleaned its own file
        # litter a killed run would leave, and a person's file that only looks alike
        for name in (".snapshot.json.4242.tmp", ".snapshot.json.mine.tmp", "notes.tmp"):
            open(os.path.join(folder, name), "w").close()
        self.assertEqual(d.clear_litter(path), 1)
        self.assertEqual(sorted(os.listdir(folder)), [".snapshot.json.mine.tmp", "notes.tmp", "snapshot.json"])


class Rates(unittest.TestCase):
    def test_G2_3_a_rate_needs_a_window_of_three_seconds(self):
        before = d.Answer(d.VALUE, {"eth0": (0, 0)})
        now = d.Answer(d.VALUE, {"eth0": (3000, 300)})
        everything = lambda name: True  # noqa: E731
        for seconds, kind in ((None, d.UNREADABLE), (0, d.UNREADABLE), (2.9, d.UNREADABLE), (3, d.VALUE)):
            self.assertEqual(d._rates(before, now, seconds, everything).kind, kind, seconds)
        self.assertEqual(d._rates(before, now, 3, everything).value, {"eth0": [1000, 100]})
        one = d._rates(None, now, 3, everything)
        self.assertEqual((one.kind, one.value), (d.UNREADABLE, None))  # never a number, never zero
        self.assertIn("one reading", one.why)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
