"""G10.19: the band shows every value by default. G10.13, G10.14, G10.15: what the collector does so that the band costs a session little. It writes the rows alone
in a small file for the mod; it holds the band's and the pane's numbers for 30 seconds, while a change of a count,
of a colour class or of what they say shows at once; and a good run clears the mark of failed starts."""
import json
import os
import re
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import test_show  # noqa: E402  its planted snapshot, every panel filled (G10.19)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def load(self, name):
        with open(os.path.join(self.folder, name), encoding="utf-8") as f:
            return json.load(f)


class Views(Planted):
    @marks.not_on_windows_yet("D76",
                              "the state folder's owner is checked by the person's user number (os.getuid), which "
                              "Windows' Python does not have")
    def test_G10_13_the_collector_writes_the_rows_alone_in_a_small_file(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "written")
        v, snap = self.load("views.json"), self.load("snapshot.json")
        self.assertEqual(sorted(v), ["at", "format", "tool", "version", "views"])  # version: G2.12
        self.assertEqual((v["tool"], v["format"], v["at"]), (d.NAME, d.FORMAT, T0))
        self.assertEqual(v["views"], {k: snap["views"][k] for k in ("line", "compact")})
        self.assertLess(os.path.getsize(os.path.join(self.folder, "views.json")),
                        os.path.getsize(os.path.join(self.folder, "snapshot.json")))
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.folder, "views.json")).st_mode), 0o600)


class Held(Planted):
    @marks.not_on_windows_yet("D76",
                              "the state folder's owner is checked by the person's user number (os.getuid), which "
                              "Windows' Python does not have")
    def test_G10_14_the_bands_numbers_are_held_30_seconds(self):
        d.collect(self.root, self.folder, path="", now=T0)
        first = self.load("views.json")["views"]["line"][0]["items"]
        self.put("/proc/uptime", "55.0 10.0\n")
        self.put("/proc/loadavg", "0.99 0.30 0.20 1/100 999\n")
        d.collect(self.root, self.folder, path="", now=T0 + 10)
        self.assertEqual(self.load("views.json")["views"]["line"][0]["items"], first)  # the same text: no redraw
        self.assertNotEqual(self.load("views.json")["views"]["compact"], [])  # the pane's rows are written too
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
        with open(os.path.join(folder, "band.json"), encoding="utf-8") as f:
            self.assertEqual(sorted(json.load(f)), ["items", "made_at", "shape"])

    def test_G10_14_a_kept_band_that_does_not_read_is_made_anew(self):
        os.makedirs(self.folder, mode=0o700)
        with open(os.path.join(self.folder, "band.json"), "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(d.settle_line(self.folder, ["up 1m"], T0), ["up 1m"])
        self.assertEqual(d.settle_line(self.folder, ["up 2m"], T0 - 100), ["up 2m"])  # a clock moved back: made anew


class Pane(Planted):
    def test_G10_14_the_panes_numbers_are_held_and_a_count_or_a_word_shows_at_once(self):
        os.makedirs(self.folder, mode=0o700)
        rows = [{"head": "Machine   ", "items": [["up 1m", 5], ["CPU 3%", 6]], "age": True},
                {"head": "Agents    ", "items": [["3 Claude Code sessions", 22]], "age": False}]
        self.assertEqual(d.settle_rows(self.folder, "pane", rows, T0), rows)
        later = json.loads(json.dumps(rows))
        later[0]["items"][1] = ["CPU 9%", 6]
        self.assertEqual(d.settle_rows(self.folder, "pane", later, T0 + 5), rows)  # a number: held
        self.assertEqual(d.settle_rows(self.folder, "pane", later, T0 + 5 + d.BAND_HOLD_S), later)  # 30 s on: anew
        counted = json.loads(json.dumps(later))
        counted[1]["items"][0] = ["4 Claude Code sessions", 22]
        self.assertEqual(d.settle_rows(self.folder, "pane", counted, T0 + 40), counted)  # a count: at once
        worded = json.loads(json.dumps(counted))
        worded[0]["items"][1] = ["CPU busy could not be read", 26]
        self.assertEqual(d.settle_rows(self.folder, "pane", worded, T0 + 41), worded)  # a word: at once

    def test_G10_14_one_shape_rule_holds_measures_and_shows_counts(self):
        shape = d.view_shape
        self.assertEqual(shape("CPU 12%"), shape("CPU 99%"))
        self.assertEqual(shape("hottest 54 C ok"), shape("hottest 57 C ok"))
        self.assertEqual(shape("up 2h 3m"), shape("up 2h 9m"))
        self.assertEqual(shape("tokens today 5.1 M in"), shape("tokens today 12 M in"))
        self.assertEqual(shape("load 0.42"), shape("load 1.37"))
        self.assertEqual(shape("/ 71%"), shape("/ 72%"))
        for a, b in (("agents 3", "agents 4"), ("+4 more", "+5 more"), ("3 Claude Code sessions", "4 Claude Code sessions"),
                     ("hottest 54 C ok", "hottest 74 C warm"), ("CPU 12%", "CPU busy could not be read")):
            self.assertNotEqual(shape(a), shape(b), (a, b))

    @marks.not_on_windows_yet("D76",
                              "the state folder's owner is checked by the person's user number (os.getuid), which "
                              "Windows' Python does not have")
    def test_G10_13_the_small_file_carries_no_full_size(self):
        d.collect(self.root, self.folder, path="", now=T0)
        self.assertEqual(sorted(self.load("views.json")["views"]), ["compact", "line"])
        self.assertIn("full", self.load("snapshot.json")["views"])


class Starts(Planted):
    @marks.not_on_windows_yet("D76",
                              "the state folder's owner is checked by the person's user number (os.getuid), which "
                              "Windows' Python does not have")
    def test_G10_15_a_good_run_clears_the_mark_of_failed_starts(self):
        os.makedirs(self.folder, mode=0o700)
        mark = os.path.join(self.folder, "starts.json")
        with open(mark, "w", encoding="utf-8") as f:
            json.dump({"failed": 3, "next_at": T0 + 300}, f)
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, force=True), "written")
        self.assertFalse(os.path.exists(mark))
        self.assertEqual(d.STARTS_FILE, "starts.json")


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run



class EveryValue(unittest.TestCase):
    """G10.19 (row D96, a FALSE against the plan's own words): under the terminal, by default, the band shows every
    value this machine has, every panel's rows, not a line of a few of them; nobody but the person leaves one out."""

    def test_G10_19_the_bands_default_shows_every_panels_rows(self):
        """The rows the mod's band draws by default (the size it names, read from its own source) carry every head and
        every item of the full size, for a planted snapshot with every panel filled."""
        with open(os.path.join(ROOT, "hooks", "register.tsx"), encoding="utf-8") as f:
            mod = f.read()
        m = re.search(r"const nextBand[^\n]*?views\.(\w+)", mod)
        self.assertIsNotNone(m, "the band's size is not named where the mod makes its rows")
        snap = json.loads(json.dumps(test_show.planted()))
        v = d.views(snap, test_show.T0 + 2)
        band = v[m.group(1)]
        heads = {r["head"].strip() for r in band}
        items = {i[0] for r in band for i in r["items"]}
        lost_heads = [r["head"].strip() for r in v["full"] if r["head"].strip() and r["head"].strip() not in heads]
        lost_items = [i[0] for r in v["full"] for i in r["items"] if i[0] not in items]
        self.assertEqual((lost_heads, lost_items), ([], []),
                         f"the band ({m.group(1)}, {len(band)} rows) leaves out {len(lost_heads)} heads and "
                         f"{len(lost_items)} items of the full size's {len(v['full'])} rows")

    def test_G10_19_the_plan_promises_every_value_under_the_terminal_and_no_band_of_a_few_lines(self):
        with open(os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md"), encoding="utf-8") as f:
            plan = " ".join(f.read().split())
        for gone in ("a band of one to three lines", "a few lines under the terminal"):
            self.assertNotIn(gone, plan)
        g = re.search(r"\| G10\.19 \| ([^|]*)\|", plan)
        self.assertIsNotNone(g, "no G10.19 in the plan")
        for said in ("by default, the band shows every value this machine has", "every panel's rows",
                     "the pane and the page add detail, never replace it"):
            self.assertIn(said, g.group(1))


if __name__ == "__main__":
    import finish
    finish.main()
