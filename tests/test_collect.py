"""G2: the collector, its lock, its freshness check, its kept counters and the files it writes."""
import json
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

T0 = 1_800_000_000.0


class Collector(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        self.put("/proc/stat", "cpu  100 0 100 700 100 0 0 0\ncpu0 100 0 100 700 100 0 0 0\n")
        self.put("/proc/uptime", "50.0 10.0\n")

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def snap(self):
        with open(os.path.join(self.folder, "snapshot.json")) as f:
            return json.load(f)

    def test_G2_2_every_value_carries_its_age(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "written")
        s = self.snap()
        self.assertEqual((s["tool"], s["format"], s["at"]), ("windstorm-machine-dashboard", 1, T0))
        rows = s["panels"]["machine"]
        self.assertIn("uptime", rows)
        for name, row in rows.items():
            self.assertIn(row["answer"], (d.VALUE, d.NOT_PRESENT, d.UNREADABLE), name)
            self.assertIsInstance(row["at"], (int, float), name)
        self.assertEqual(rows["uptime"]["value"], 50.0)
        self.assertEqual(rows["power"]["answer"], d.NOT_PRESENT)  # a planted root with nothing: not drawn, not empty

    def test_G2_3_the_collector_keeps_counters_across_runs_for_a_window_of_three_seconds(self):
        d.collect(self.root, self.folder, path="", now=T0)
        self.assertEqual(self.snap()["panels"]["machine"]["cpu_busy"]["answer"], d.UNREADABLE)
        self.put("/proc/stat", "cpu  150 0 150 750 100 0 0 0\ncpu0 150 0 150 750 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 1, force=True)  # too close: no rate, and the first readings stay
        busy = self.snap()["panels"]["machine"]["cpu_busy"]
        self.assertEqual(busy["answer"], d.UNREADABLE)
        self.assertIn("1.0 s apart", busy["why"])
        self.put("/proc/stat", "cpu  200 0 200 800 100 0 0 0\ncpu0 200 0 200 800 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 4, force=True)
        busy = self.snap()["panels"]["machine"]["cpu_busy"]
        self.assertEqual((busy["answer"], busy["value"]["total"], busy["window_s"]), (d.VALUE, 66.7, 4.0))
        self.put("/proc/stat", "cpu  300 0 300 900 100 0 0 0\ncpu0 300 0 300 900 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 4 + d.MAX_WINDOW + 1, force=True)  # the kept readings are too old
        self.assertEqual(self.snap()["panels"]["machine"]["cpu_busy"]["answer"], d.UNREADABLE)
        self.put("/proc/stat", "cpu  400 0 400 1000 100 0 0 0\ncpu0 400 0 400 1000 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 4 + d.MAX_WINDOW + 5, force=True)  # a new window from that run
        self.assertEqual(self.snap()["panels"]["machine"]["cpu_busy"]["answer"], d.VALUE)

    def test_G2_7_a_fresh_snapshot_starts_no_run(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "written")
        self.put("/proc/uptime", "99.0 10.0\n")
        self.assertEqual(d.collect(self.root, self.folder, path="", interval=5, now=T0 + 4.9), "fresh")
        self.assertEqual(self.snap()["panels"]["machine"]["uptime"]["value"], 50.0)
        self.assertEqual(d.collect(self.root, self.folder, path="", interval=5, now=T0 + 5), "written")
        self.assertEqual(self.snap()["panels"]["machine"]["uptime"]["value"], 99.0)
        # a snapshot from the future (a clock set back) is not fresh
        self.assertEqual(d.collect(self.root, self.folder, path="", interval=5, now=T0 - 60), "written")

    @unittest.skipIf(fcntl is None, "no fcntl on this system: the tool runs on Linux and macOS only")
    def test_G2_4_one_collector_at_a_time(self):
        os.makedirs(self.folder)
        lock = os.path.join(self.folder, "collector.lock")
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "busy")
            self.assertFalse(os.path.exists(os.path.join(self.folder, "snapshot.json")))
        finally:
            os.close(fd)
        with open(lock, "w") as f:
            f.write("424242")  # a run that ended before it finished left its number
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "written")
        with open(os.path.join(self.folder, "collector.log")) as f:
            self.assertIn("process 424242) ended before it finished", f.read())
        with open(lock) as f:
            self.assertEqual(f.read(), "")  # a run that finished leaves the lock file empty

    def test_G2_8_the_state_folder_is_700_and_its_files_600(self):
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "collector.lock"), "w") as f:
            f.write("424242")  # so this run writes a log line too
        d.collect(self.root, self.folder, path="", now=T0)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["collector.lock", "collector.log", "counters.json", "drive-temperatures.json", "snapshot.json"])
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        for name in sorted(os.listdir(self.folder)):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.folder, name)).st_mode), 0o600, name)
        os.chmod(self.folder, 0o755)  # widened by hand: the next run narrows it again
        d.collect(self.root, self.folder, path="", now=T0 + 10)
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
