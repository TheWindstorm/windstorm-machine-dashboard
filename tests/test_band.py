"""G10.13, G10.14, G10.15: what the collector does so that the band costs a session little. It writes the rows alone
in a small file for the mod; it holds the band's numbers for 30 seconds, while a change of a count, of a colour
class or of what the band says shows at once; and a good run clears the mark of failed starts."""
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

T0 = 1_800_000_000.0


class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        self.put("/proc/stat", "cpu  100 0 100 700 100 0 0 0\ncpu0 100 0 100 700 100 0 0 0\n")
        self.put("/proc/uptime", "50.0 10.0\n")
        self.put("/proc/loadavg", "0.42 0.30 0.20 1/100 999\n")

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(text)

    def load(self, name):
        with open(os.path.join(self.folder, name)) as f:
            return json.load(f)


class Views(Planted):
    def test_G10_13_the_collector_writes_the_rows_alone_in_a_small_file(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "written")
        v, snap = self.load("views.json"), self.load("snapshot.json")
        self.assertEqual(sorted(v), ["at", "format", "tool", "views"])
        self.assertEqual((v["tool"], v["format"], v["at"]), (d.NAME, d.FORMAT, T0))
        self.assertEqual(v["views"], snap["views"])
        self.assertLess(os.path.getsize(os.path.join(self.folder, "views.json")),
                        os.path.getsize(os.path.join(self.folder, "snapshot.json")))
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.folder, "views.json")).st_mode), 0o600)


class Held(Planted):
    def test_G10_14_the_bands_numbers_are_held_30_seconds(self):
        d.collect(self.root, self.folder, path="", now=T0)
        first = self.load("views.json")["views"]["line"][0]["items"]
        self.put("/proc/uptime", "55.0 10.0\n")
        self.put("/proc/loadavg", "0.99 0.30 0.20 1/100 999\n")
        d.collect(self.root, self.folder, path="", now=T0 + 10)
        self.assertEqual(self.load("views.json")["views"]["line"][0]["items"], first)  # the same text: no redraw
        self.assertNotEqual(self.load("views.json")["views"]["compact"], [])  # the pane's rows are never held
        d.collect(self.root, self.folder, path="", now=T0 + 10 + d.BAND_HOLD_S)
        later = [i[0] for i in self.load("views.json")["views"]["line"][0]["items"]]
        self.assertIn("load 0.99", later)
        self.assertEqual(d.BAND_HOLD_S, 30.0)

    def test_G10_14_a_count_a_colour_class_or_a_new_item_shows_at_once(self):
        folder = self.folder
        os.makedirs(folder, mode=0o700)
        held = d.settle_line(folder, ["up 1m", "CPU 3%", "agents 3", "hottest 50 C ok"], T0)
        self.assertEqual(held, ["up 1m", "CPU 3%", "agents 3", "hottest 50 C ok"])
        self.assertEqual(d.settle_line(folder, ["up 1m", "CPU 9%", "agents 3", "hottest 51 C ok"], T0 + 5),
                         ["up 1m", "CPU 3%", "agents 3", "hottest 50 C ok"])  # numbers only: held
        for now, items in ((T0 + 6, ["up 1m", "CPU 9%", "agents 4", "hottest 51 C ok"]),  # a count
                           (T0 + 7, ["up 1m", "CPU 9%", "agents 4", "hottest 71 C warm"]),  # a colour class
                           (T0 + 8, ["up 1m", "CPU 9%", "agents 4", "hottest 71 C warm", "top node 4%"]),  # an item
                           (T0 + 9, ["up 1m", "CPU could not be read", "agents 4", "hottest 71 C warm", "top node 4%"])):
            self.assertEqual(d.settle_line(folder, items, now), items, items)
        with open(os.path.join(folder, "band.json")) as f:
            self.assertEqual(sorted(json.load(f)), ["items", "made_at", "shape"])

    def test_G10_14_a_kept_band_that_does_not_read_is_made_anew(self):
        os.makedirs(self.folder, mode=0o700)
        with open(os.path.join(self.folder, "band.json"), "w") as f:
            f.write("{not json")
        self.assertEqual(d.settle_line(self.folder, ["up 1m"], T0), ["up 1m"])
        self.assertEqual(d.settle_line(self.folder, ["up 2m"], T0 - 100), ["up 2m"])  # a clock moved back: made anew


class Starts(Planted):
    def test_G10_15_a_good_run_clears_the_mark_of_failed_starts(self):
        os.makedirs(self.folder, mode=0o700)
        mark = os.path.join(self.folder, "starts.json")
        with open(mark, "w") as f:
            json.dump({"failed": 3, "next_at": T0 + 300}, f)
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, force=True), "written")
        self.assertFalse(os.path.exists(mark))
        self.assertEqual(d.STARTS_FILE, "starts.json")


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
