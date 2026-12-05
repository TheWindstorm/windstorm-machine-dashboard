"""G3.4 (row D94): what needs two readings says, until it has them, that it comes at the next read.

CPU busy, the drive rates, the network rates and throttling each come from two readings the collector keeps from run
to run. A first run, two readings under 3 s apart, kept readings too old, or counters that went backwards (a restart
between the readings) leave one reading only: the file answered, and the next read has the value. That is neither a
value nor "could not be read" (G1.1: a read that failed): it is the fourth answer, "at the next read", in the snapshot
and in every size, never a zero (the maintainer's ruling of 2026-12-05). For any decision the tool makes it counts as
not known, as "could not be read" does: nothing is shown as if a value were there. A read of the counters that really
failed still says "could not be read" with its why.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import finish  # noqa: E402
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import test_show  # noqa: E402  its planted snapshot, every panel filled

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = 1_800_000_000.0
NEXT = "at the next read"
ROWS = (("machine", "cpu_busy"), ("machine", "disk_rates"), ("machine", "net_rates"), ("heat", "throttling"))
COMPACT = ("CPU busy: at the next read", "drive rates: at the next read", "network rates: at the next read",
           "throttling: at the next read")
LABELS = ("CPU busy", "drive rates", "network rates", "throttling")
UNREAD = tuple(f"{label} could not be read" for label in LABELS)  # a planted home's other rows may truly be unread


class FirstReading(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        self.machine(1)

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def machine(self, n):
        """A planted machine whose counters stand at n: CPU, one drive, one link and the CPU's throttling counts."""
        self.put("/proc/uptime", "50.0 10.0\n")
        self.put("/proc/loadavg", "0.10 0.20 0.30 1/100 1000\n")
        self.put("/proc/stat", f"cpu  {100 * n} 0 {100 * n} {700 * n} 100 0 0 0\ncpu0 {100 * n} 0 {100 * n} {700 * n} 100 0 0 0\n")
        self.put("/sys/block/sda/queue/rotational", "0\n")
        self.put("/proc/diskstats", f"   8       0 sda 10 0 {1000 * n} 0 10 0 {2000 * n} 0 0 0 0\n")
        self.put("/sys/class/net/eth0/operstate", "up\n")
        self.put("/proc/net/dev", "Inter-|   Receive |  Transmit\n face |bytes packets errs drop fifo frame compressed "
                 f"multicast|bytes\n  eth0: {5000 * n} 1 0 0 0 0 0 0 {3000 * n} 1 0 0 0 0 0 0\n")
        for name in ("core_throttle_count", "package_throttle_count"):
            self.put(f"/sys/devices/system/cpu/cpu0/thermal_throttle/{name}", f"{n}\n")

    def snap(self):
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            return json.load(f)

    def run_at(self, now, force=True):
        d.collect(self.root, self.folder, path="", now=now, force=force)
        snap = self.snap()
        words = {size: "\n".join(d.draw(snap, size, 200, now)) for size in ("line", "compact", "full")}
        return snap, words

    def held(self, snap, words, case, why):
        """Every row of the four at the next read in the snapshot, with the why that says so; the line, compact and
        full words say it; none of the four "could not be read", and no number in their place."""
        for panel, name in ROWS:
            r = snap["panels"][panel][name]
            self.assertEqual(r["answer"], NEXT, (case, name, r))
            self.assertIn(why, r["why"], (case, name))
            self.assertTrue(r["why"].endswith("the next read has it"), (case, name, r["why"]))
        self.assertIn("CPU busy at the next read", words["line"], case)
        for w in COMPACT:
            self.assertIn(w, words["compact"], case)
        for label in LABELS:
            self.assertRegex(words["full"], rf"{label}: [^\n]*{why}[^\n]*the next read has it", case)
        for size, text in words.items():
            for unread in UNREAD:
                self.assertNotIn(unread, text, (case, size))
            for zero in ("CPU 0%", "0% busy", "read 0 B/s", "in 0 B/s", "throttled since the last run"):
                self.assertNotIn(zero, text, (case, size))

    @marks.not_on_windows_yet("D76",
                              "the state folder's owner is checked by the person's user number (os.getuid), which "
                              "Windows' Python does not have")
    def test_G3_4_a_first_reading_is_at_the_next_read_in_the_snapshot_and_in_every_size(self):
        """On a fresh home: the first run; a second under 3 s after it; one whose kept readings are too old; and one
        whose counters went backwards (a restart between the readings). Each of the four rows answers at the next
        read, with its own why, in the snapshot and in the line, compact and full words."""
        snap, words = self.run_at(T0, force=False)
        self.held(snap, words, "the first run", "one reading so far")
        self.assertIn("CPU busy: one reading so far, the next read has it", words["full"])
        self.machine(2)
        snap, words = self.run_at(T0 + 1)
        self.held(snap, words, "under 3 s", "the two readings are 1.0 s apart")
        self.machine(3)
        snap, words = self.run_at(T0 + 1 + d.MAX_WINDOW + 10)
        self.held(snap, words, "kept readings too old", "one reading so far")
        self.machine(4)
        snap, _ = self.run_at(T0 + 1 + d.MAX_WINDOW + 20)
        self.assertEqual(snap["panels"]["machine"]["cpu_busy"]["answer"], d.VALUE)  # the next read has the value
        self.machine(1)  # a restart: every counter is back where it began
        snap, words = self.run_at(T0 + 1 + d.MAX_WINDOW + 30)
        for panel, name in (("machine", "cpu_busy"), ("heat", "throttling")):
            r = snap["panels"][panel][name]
            self.assertEqual((r["answer"], r["why"]),
                             (NEXT, "the counters went back (a restart between the readings), the next read has it"))
        for size, text in words.items():
            for unread in UNREAD:
                self.assertNotIn(unread, text, size)

    def test_G3_4_the_macs_network_rates_take_the_same_answer(self):
        """The Mac's network rates come from two readings too (net_rates over netstat's counters): one reading, or
        two under 3 s apart, is at the next read there as well. The Mac's CPU busy is one iostat read: untouched."""
        links = d.Answer(d.VALUE, [{"name": "en0", "state": None, "speed_mbps": None, "wifi": True}])
        now = d.Answer(d.VALUE, {"en0": (5000, 3000)})
        one = d.net_rates(None, now, None, links)
        close = d.net_rates(d.Answer(d.VALUE, {"en0": (4000, 2000)}), now, 1.0, links)
        self.assertEqual((one.kind, close.kind), (NEXT, NEXT))
        self.assertEqual(one.why, "one reading so far, the next read has it")

    @marks.not_on_windows_yet("D76",
                              "the state folder's owner is checked by the person's user number (os.getuid), which "
                              "Windows' Python does not have")
    def test_G1_1_a_read_of_the_counters_that_failed_still_could_not_be_read_with_its_why(self):
        """The third answer stays apart: /proc/stat there but not readable (a folder in its place) is "could not
        be read", with the file named in its why, in the snapshot and in words; never "at the next read"."""
        os.remove(os.path.join(self.root, "proc", "stat"))
        os.makedirs(os.path.join(self.root, "proc", "stat"))
        snap, words = self.run_at(T0, force=False)
        r = snap["panels"]["machine"]["cpu_busy"]
        self.assertEqual(r["answer"], d.UNREADABLE)
        self.assertIn("/proc/stat", r["why"])
        self.assertIn("CPU busy could not be read", words["compact"])
        self.assertIn("/proc/stat", words["full"])
        self.assertNotIn("CPU busy at the next read", words["line"])

    def test_G1_1_at_the_next_read_counts_as_not_known_and_nothing_is_shown_as_if_a_value_were_there(self):
        """For any decision the tool makes, at the next read counts as not known, as could not be read does: rows
        at the next read that carry a value field anyway (a zero, a rate, "not throttled") are drawn in words only,
        in every size and on the page; no number and no "not throttled" stands in their place."""
        nxt = dict(test_show.row(None, NEXT, "one reading so far, the next read has it"), window_s=None)
        snap = test_show.planted(machine__cpu_busy=dict(nxt, value={"total": 0.0, "cores": [0.0, 0.0]}),
                                 machine__disk_rates=dict(nxt, value={"nvme0n1": [0, 0]}),
                                 machine__net_rates=dict(nxt, value={"eth0": [0, 0]}),
                                 heat__throttling=dict(nxt, value={"core_events": 0, "package_events": 0,
                                                                   "throttled": False}))
        snap = json.loads(json.dumps(snap))
        for size in ("line", "compact", "full"):
            text = "\n".join(test_show.draw(snap, size, 200))
            for shown in ("CPU 0%", "0% busy", "cores 0 0", "read 0 B/s", "in 0 B/s", "not throttled since the last run"):
                self.assertNotIn(shown, text, (size, shown))
            self.assertIn("the next read has it" if size == "full" else NEXT, text, size)  # full: its why
        self.assertEqual(d.Answer(NEXT, why="one reading so far, the next read has it").kind, NEXT)
        if not shutil.which("node"):
            self.skipTest("no node program here to run the page's script (the drawings above passed)")
        with open(os.path.join(ROOT, "page", "index.html"), encoding="utf-8") as f:
            page = f.read()
        tmp = tempfile.mkdtemp()
        script, planted_snap = os.path.join(tmp, "page.js"), os.path.join(tmp, "snapshot.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(page.split("<script>", 1)[1].split("</script>", 1)[0])
        with open(planted_snap, "w", encoding="utf-8") as f:
            json.dump(snap, f)
        out = subprocess.run(["node", os.path.join(ROOT, "tests", "js", "page_harness.js"), script, json.dumps(["ok"]),
                              planted_snap], capture_output=True, text=True, encoding="utf-8", timeout=30,
                              stdin=subprocess.DEVNULL)
        self.assertEqual(out.returncode, 0, out.stderr)
        texts = json.loads(out.stdout)["texts"]
        self.assertIn("at the next read", texts)
        for shown in ("0%", "read 0 B/s · write 0 B/s", "not throttled since the last run"):
            self.assertNotIn(shown, texts, shown)


if __name__ == "__main__":
    finish.main()
