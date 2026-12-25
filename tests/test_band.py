"""G10.19: the band shows every value by default. G10.13, G10.14, G10.15: what the collector does so that the band costs a session little. It writes the rows alone
in a small file for the mod, each run's own numbers with none held from an earlier one; and a good run clears the mark
of failed starts."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import test_show  # noqa: E402  its planted snapshot, every panel filled (G10.19)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
PLANTED = {"platform": "linux", "uid": 4242}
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
    def test_G10_13_the_collector_writes_the_rows_alone_in_a_small_file(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        v, snap = self.load("views.json"), self.load("snapshot.json")
        self.assertEqual(sorted(v), ["at", "at_said", "format", "tool", "version", "views"])  # version: G2.12; at_said: D130
        self.assertEqual((v["tool"], v["format"], v["at"]), (d.NAME, d.FORMAT, T0))
        self.assertEqual(v["views"], {"full": json.loads(json.dumps(d._carried(d.band_rows(snap, snap["at"])))),
                                      "short": snap["views"]["short"]})
        self.assertLess(os.path.getsize(os.path.join(self.folder, "views.json")),
                        os.path.getsize(os.path.join(self.folder, "snapshot.json")))

    @marks.unix_only("the state folder 700 and its files 600 are POSIX modes",
                     "POSIX modes",
                     windows_twin="test_G15_2_no_mode_is_set_on_windows")
    def test_G10_13_the_small_file_is_600(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.folder, "views.json")).st_mode), 0o600)


class Newest(Planted):
    def test_G10_14_the_rows_are_the_newest_runs_own_and_no_number_is_held(self):
        d.collect(self.root, self.folder, path="", now=T0, **PLANTED)  # the first run: CPU busy at the next read (words)
        for at, idle, load in ((10, 1400, "0.42"), (20, 2100, "0.99"), (30, 2800, "1.07")):  # numbers alone change, run after run
            busy = 100 + at * 10
            self.put("/proc/stat", f"cpu  {busy} 0 {busy} {idle} 100 0 0 0\ncpu0 {busy} 0 {busy} {idle} 100 0 0 0\n")
            self.put("/proc/loadavg", f"{load} 0.30 0.20 1/100 999\n")
            d.collect(self.root, self.folder, path="", now=T0 + at, **PLANTED)
            drawn = [i[0] for r in self.load("views.json")["views"]["full"] for i in r["items"]]
            self.assertIn(f"load {load} 0.30 0.20", drawn)
        self.assertNotIn("band.json", os.listdir(self.folder))  # no kept rows to draw from
        self.assertTrue(d.own_entry("band.json", False))  # an earlier build's is still the tool's own at the uninstall


class Pane(Planted):
    def test_G10_13_the_small_file_carries_the_rows_alone_and_no_panel(self):
        d.collect(self.root, self.folder, path="", now=T0, **PLANTED)
        self.assertEqual(sorted(self.load("views.json")["views"]), ["full", "short"])  # G10.19: the band and the pane draw the first; G10.18
        self.assertNotIn("panels", self.load("views.json"))
        self.assertEqual(sorted(self.load("snapshot.json")["views"]), ["compact", "full", "line", "short"])


class Starts(Planted):
    def test_G10_15_a_good_run_clears_the_mark_of_failed_starts(self):
        os.makedirs(self.folder, mode=0o700)
        mark = os.path.join(self.folder, "starts.json")
        with open(mark, "w", encoding="utf-8") as f:
            json.dump({"failed": 3, "next_at": T0 + 300}, f)
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, force=True, **PLANTED), "written")
        self.assertFalse(os.path.exists(mark))
        self.assertEqual(d.STARTS_FILE, "starts.json")


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run




def _section(src, name):
    return src[src.index(f"// {name}:start"):src.index(f"// {name}:end")]


_TYPES = r"(?:\(Share \| null\)|Seg|Token|Item|Row|Share|Limits|Context|Cap|CapRows|Win|Windowed|string|number|boolean|null|undefined|any|unknown)(?:\[\])*"


def _pack_js(src):
    """The mod's fit, limits and pack sections as plain JavaScript (their type marks taken out), so node runs them as
    they are: no engine is in them."""
    fit = re.sub(r":\s*(\[string, number\]\[\]|Item\[\]|Item|string\[\]|string|number|boolean)(?=[\s,)=;{])", "",
                 _section(src, "fit"))
    lim = re.sub(r"^type [^\n]*$", "", _section(src, "limits"), flags=re.M)
    lim = re.sub(r":\s*(?:Record<string, string>|unknown|number|string|boolean|Item\[\])(?=[\s,)={;])", "", lim)
    pack = re.sub(r":\s*" + _TYPES + r"(?:\s*\|\s*" + _TYPES + r")*(?=\s*[,)=;{])", "", _section(src, "pack"))
    return fit + lim + pack


class FirstRows(unittest.TestCase):
    def test_G10_19_the_first_rows_are_the_ones_that_matter_and_every_value_follows(self):
        """Seen on 2026-12-24 in the first signed-in session on a machine really used: 19 rows of 217 stood under the
        prompt and ended in the heat of 38 sensors; no program, no session, no token and no cost was on the screen."""
        snap = test_show.Show().busy_machine()
        rows = d.band_rows(snap, test_show.T0 + 2)
        heads = [r["head"].strip() for r in rows if r["head"].strip()]
        cut = heads.index("All")
        self.assertEqual(heads[:7], ["CPU", "Memory", "GPUs", "Heat", "Cost", "Fuel", "Agents"])
        at = [r["head"].strip() for r in rows].index("All")
        first = [i for r in rows[:at] for i in r["items"]]
        for words in ("RTX 5090", "Core 37 97 C", "today at least $1,234", "93 Claude Code sessions", "+90 more sessions"):
            self.assertTrue(any(words in i for i in first), words)
        self.assertEqual(sorted(heads[:cut]), sorted({r["head"].strip() for r in d._rows(snap, "compact", test_show.T0 + 2)} - {""}))
        self.assertEqual(rows[at + 1:], d._rows(snap, "full", test_show.T0 + 2)[1:])  # nothing is left out


def _mod():
    with open(os.path.join(ROOT, "hooks", "register.tsx"), encoding="utf-8") as f:
        return f.read()


def _node(src, body, data):
    """Runs `body` after the mod's sections, with `a` the data; returns what it wrote as JSON."""
    folder = tempfile.mkdtemp()
    js, arg = os.path.join(folder, "pack.js"), os.path.join(folder, "data.json")
    with open(js, "w", encoding="utf-8") as f:
        f.write(_pack_js(src) + "\nconst a = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n" + body)
    with open(arg, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    run = subprocess.run([marks.node("the mod's script"), js, arg], capture_output=True, text=True, encoding="utf-8",
                         timeout=60, stdin=subprocess.DEVNULL)
    if run.returncode != 0:
        raise AssertionError(run.stderr[-2000:])
    return json.loads(run.stdout)


WEEK = ["week 47% used, resets in 2d 3h", 31]
LIM = {"items": [WEEK, ["context 42% used", 16]], "marks": [[47, "green"], [42, "green"]]}


def _full(**over):
    snap = json.loads(json.dumps(test_show.planted(**over)))
    return d.views(snap, test_show.T0 + 2)["full"]


def _flat(text):
    return " ".join(text.split())


class EveryValueSaid(unittest.TestCase):
    """G10.19 (row D96, a FALSE against the plan's own words): under the terminal, by default, the band shows every
    value this machine has, every panel's rows, not a line of a few of them; nobody but the person leaves one out."""

    def test_G10_19_the_bands_default_shows_every_panels_rows(self):
        """The rows the mod's band draws by default (the size it names, read from its own source) carry every head and
        every item of the full size, for a planted snapshot with every panel filled."""
        m = re.search(r"const nextBand[^\n]*?views\.(\w+)", _mod())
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
                     "with nothing dropped for width", "it never shows less than the band",
                     "the page adds detail, never replaces it"):
            self.assertIn(said, g.group(1))


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's band")
class EveryValue(unittest.TestCase):
    """G10.19: the mod's band run as it is in node: every value packed across the width, the cut said, our bands, the
    context beside the week, and a pane that never shows less than the band."""

    def test_G10_19_every_item_is_drawn_at_every_width_over_more_rows_and_none_is_dropped(self):
        """At 80 columns, and at every width from 30 to 200, the band's packed rows hold every head and every item of
        the full size, the week and the context, in order of their words, and no row is wider than the width; at 80
        the rows are more than one, and fewer than the full size's own one-item rows would be."""
        full = _full()
        widths = [30, 40, 60, 80, 100, 120, 160, 200]
        got = _node(_mod(), "const rows = withLimits(a.full, a.lim, false);\nconst out = {};\n"
                    "for (const w of a.widths) out[w] = packed(rows, w, '', null).map(r => r.map(x => x.text).join(''));\n"
                    "process.stdout.write(JSON.stringify(out));\n", {"full": full, "lim": LIM, "widths": widths})
        words = [r["head"].strip() for r in full if r["head"].strip()] + [i[0] for r in full for i in r["items"]]
        words += [i[0] for i in LIM["items"]]
        for w in widths:
            rows = got[str(w)]
            self.assertTrue(all(d.cells(r) <= w for r in rows), (w, [r for r in rows if d.cells(r) > w][:2]))
            flat = _flat(" ".join(rows))
            self.assertEqual([x for x in words if _flat(x) not in flat], [], w)
        self.assertGreater(len(got["80"]), 1)
        self.assertLess(len(got["200"]), len(got["80"]))

    def test_G10_19_the_cut_is_said_in_the_first_row_and_no_row_is_left_out(self):
        """Where the rows are more than the engine gives, the first row says how many are below and how to read them,
        and every row is still drawn for the engine's window to reach; where they fit, nothing is said."""
        got = _node(_mod(), "const rows = withLimits(a.full, a.lim, false);\n"
                    "process.stdout.write(JSON.stringify([10, 200, null].map(m => packed(rows, 80, '', m)"
                    ".map(r => r.map(x => x.text).join('')))));\n", {"full": _full(), "lim": LIM})
        cut, roomy, unlimited = got
        said = re.search(r"(\d+) more rows below: focus the band to read them \(ctrl\+x tab\)", " ".join(cut[:2]))
        self.assertIsNotNone(said, cut[:2])
        self.assertEqual(int(said.group(1)), len(cut) - 9)  # the engine's window shows 9 and its own "n more" row
        self.assertEqual(roomy, unlimited)
        self.assertNotIn("more rows below", " ".join(roomy))
        words = lambda rows: [w for w in " ".join(rows).replace(said.group(0), "").split() if w not in ("·", "│")]
        self.assertEqual(words(cut), words(unlimited))  # every word of every row, the cut's own words apart

    def test_G10_19_our_bands_are_the_plans_numbers_in_the_collector_and_the_mod(self):
        """The plan names our bands for a share; the collector's numbers, the mod's and the words the band says are the
        same, and each colours its edges alike: green under the first, yellow from it, red from the second."""
        with open(os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md"), encoding="utf-8") as f:
            g = next(ln for ln in f if ln.startswith("| G10.19 |"))
        plan = re.search(r"green under (\d+)%, yellow from (\d+)%, red from (\d+)%", g)
        self.assertIsNotNone(plan)
        yellow, red = int(plan.group(2)), int(plan.group(3))
        self.assertEqual(int(plan.group(1)), yellow)
        self.assertEqual(d.OUR_PCT_BANDS, (float(yellow), float(red)))
        src = _mod()
        self.assertEqual(re.search(r"^const PCT_BANDS = \[(\d+), (\d+)\]", src, re.M).groups(), (str(yellow), str(red)))
        self.assertIn(f"const LEGEND = 'bars: our bands, yellow from {yellow}%, red from {red}%'", src)
        edges = [0, yellow - 0.1, yellow, red - 0.1, red, 100, 140]
        want = ["green", "green", "yellow", "yellow", "red", "red", "red"]
        self.assertEqual([d.pct_colour(p) for p in edges], want)
        self.assertEqual(_node(src, "process.stdout.write(JSON.stringify(a.map(pctColour)));\n", edges), want)
        self.assertEqual(d.HEAT_COLOUR, {"ok": "green", "warm": "yellow", "hot": "red", "critical": "red"})

    def test_G10_19_a_share_has_its_bar_and_colour_and_an_unread_one_has_neither(self):
        """CPU, memory, swap and a GPU carry their share and colour to the band; a heat its colour and no bar; a CPU
        busy that could not be read, or is at the next read, neither. The bar is 10 cells of the share."""
        marks = {i[0]: m for r in _full() for i, m in zip(r["items"], r.get("marks", [None] * len(r["items"])))}
        self.assertEqual(marks["13% busy"], [13.0, "green"])
        self.assertEqual(marks["16.0 GiB of 64.0 GiB (25%)"], [25.0, "green"])
        self.assertEqual(marks["swap 0 B of 8.0 GiB"], [0.0, "green"])
        self.assertEqual(marks["Package id 0 77 C warm (its own limit)"], [None, "yellow"])
        gpu = next(k for k in marks if k.startswith("Planted GPU 90"))
        self.assertEqual(marks[gpu], [14.0, "green"])
        self.assertIsNone(marks["24 logical"])
        for answer, why in (("could not be read", "/proc/stat: permission denied"),
                            ("at the next read", "one reading so far, the next read has it")):
            full = _full(machine__cpu_busy=test_show.row(None, answer, why))
            cpu = next(r for r in full if r["head"].strip() == "CPU")
            self.assertNotIn("marks", cpu, answer)
        segs = _node(_mod(), "process.stdout.write(JSON.stringify(a.map(c => itemSegs(c[0], c[1]))));\n",
                     [[["13% busy", 8], [13.0, "green"]], [["77 C warm", 9], [None, "yellow"]], [["24 logical", 10], None],
                      [["full", 4], [100, "red"]]])
        self.assertEqual([[x["text"], x["colour"]] for x in segs[0]], [["█░░░░░░░░░ ", "green"], ["13% busy", "green"]])
        self.assertEqual([[x["text"], x["colour"]] for x in segs[1]], [["77 C warm", "yellow"]])
        self.assertEqual([[x["text"], x["colour"]] for x in segs[2]], [["24 logical", None]])
        self.assertEqual(segs[3][0]["text"], "█" * 10 + " ")

    def test_G10_19_the_context_stands_beside_the_week_and_is_said_in_words_where_unread(self):
        ctx = _node(_mod(), "process.stdout.write(JSON.stringify(a.map(contextItem)));\n",
                    [{"share": 42.4, "percent": 17, "window": 1000000}, {"share": 91, "percent": 36},
                     {"window": 200000}, None, {"percent": "x"}, {"share": None, "percent": None}])
        self.assertEqual(ctx[0], {"item": ["context 42% used", 16], "mark": [42, "green"]})
        self.assertEqual(ctx[1], {"item": ["context 91% used", 16], "mark": [91, "red"]})
        for c in ctx[2:]:
            self.assertEqual(c, {"item": ["context not read yet: Claude Code gave no figure", 48], "mark": None})
        first = _node(_mod(), "process.stdout.write(JSON.stringify(withLimits(a.full, a.lim, false)[0]));\n",
                      {"full": _full(), "lim": LIM})
        self.assertEqual([i[0] for i in first["items"]][:3], ["Machine Dashboard", WEEK[0], "context 42% used"])
        self.assertEqual(first["marks"][:3], [None, [47, "green"], [42, "green"]])
        src = _mod()
        self.assertIn("const ctx = contextItem(usage?.contextShare)", src)
        self.assertIn("return { rateLimits: u.rateLimits, contextShare: await compactShare($, u.context) }", src)

    def test_G10_19_the_models_share_alone_is_said_as_that_with_no_bar_and_no_colour(self):
        """D145: where the engine gives only the share of the model's whole window, our bands would stay green up to the
        compaction: the words say what it is a share of, and it has neither bar nor colour."""
        words = "context 36% of the model's window"
        ctx = _node(_mod(), "process.stdout.write(JSON.stringify(a.map(contextItem)));\n", [{"percent": 36, "window": 1000000}])
        self.assertEqual(ctx, [{"item": [words, len(words)], "mark": None}])

    def test_G10_19_the_pane_never_shows_less_than_the_band_and_says_why_a_row_could_not_be_read(self):
        src = _mod()
        self.assertRegex(src, r"const nextBand[^\n]*withLimits\(views\.full as Row\[\], lim, false\)")
        self.assertRegex(src, r"await draw\(\$, nextBand, placed, \(\) => \(\{ rows: views \? withLimits\(views\.full as "
                              r"Row\[\], lim, true\)")
        full = _full(machine__cpu_busy=test_show.row(None, "could not be read", "/proc/stat: permission denied"))
        for lim in (LIM, {"items": [["context 42% used", 16]], "marks": [[42, "green"]]}):
            band, pane = _node(src, "process.stdout.write(JSON.stringify([false, true].map(p => withLimits(a.full, a.lim, p)"
                               ".map(r => r.items.map(i => i[0])).flat())));\n", {"full": full, "lim": lim})
            said = {"limits: none given this session": "No limit window given. Claude Code gives them on a "
                                                       "subscription plan, after its first answer."}  # G7.8, D203:
            self.assertEqual([i for i in band if said.get(i, i) not in pane], [])  # the band's short form of the pane's words
        at = pane.index("CPU busy could not be read")  # D110: the words an item of their own, the reason the next
        self.assertEqual(pane[at + 1], "(/proc/stat: permission denied)")


_ROWS_80 = "const rows = withLimits(a.full, a.lim, false);\nconst content = pack(rows, 80, '', '');\n"
_DRAWN = ("const rows = withLimits(a.full, a.lim, false), paned = withLimits(a.full, a.lim, true);\n"
          "const cells = r => r.map(x => [x.text, x.cells, x.colour, x.bold, x.press ?? 0]);\n"
          "process.stdout.write(JSON.stringify(a.widths.map(w => ({ w, band: pack(rows, w, a.tail, '').map(cells), "
          "cut: windowed(pack(rows, w, '', ''), 12, 0, w).rows.map(cells), all: packed(rows, w, '', 20).map(cells), "
          "pane: packed(paned, w, '', null).map(cells) }))));\n")
_TEXT = "const text = r => r.map(x => x.text).join('');\n"


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's band")
class Height(unittest.TestCase):
    """G10.20 (the maintainer's rulings of 2026-12-05 and 2026-12-06 on D96's height): by default the band takes half
    the terminal's rows; past it every row is still drawn, in a window of the band's own that two Buttons of its first
    row move ("n: next rows", "p: previous rows"), pressed after ctrl+x tab. The person sets "band_rows": "half", a
    number of rows, or "all". The first row names only the keys that move the window, never a scroll."""

    NO_PROMISE = ("scroll", "focus")

    def test_G10_20_half_by_default_and_the_first_row_says_the_cut_and_the_keys(self):
        """On 80x24 the planted full machine's band is 12 rows: the first says which rows show, of how many, and the
        keys (ctrl+x tab, then n or p); the other 11 are the window's rows. On 200x50 nothing is cut and nothing said."""
        got = _node(_mod(), _ROWS_80 + _TEXT +
                    "const lim = capLimit(capOf(null).rows, 24, 24);\n"
                    "const w = windowed(content, lim, 0, 80);\n"
                    "const w2 = windowed(content, lim, 11, 80);\n"
                    "const narrow = windowed(content, lim, 0, 44);\n"
                    "const wide = pack(rows, 200, '', '');\n"
                    "const roomy = windowed(wide, capLimit('half', 50, 50), 0, 200);\n"
                    "process.stdout.write(JSON.stringify({ lim, content: content.map(text), cut: w.rows.map(text), cut2: w2.rows.map(text), "
                    "press: w.rows[0].map(x => x.press ?? null), narrow: text(narrow.rows[0]), wide: wide.map(text), roomy: roomy.rows.map(text) }));\n",
                    {"full": _full(), "lim": LIM})
        self.assertEqual(got["lim"], 12)
        content, cut = got["content"], got["cut"]
        self.assertGreater(len(content), 12)
        self.assertEqual(len(cut), 12)
        self.assertEqual(cut[0], f"rows 1-11 of {len(content)} · ctrl+x tab, then n: next rows p: previous rows")
        self.assertEqual(got["press"], [None, 1, None, -1])  # the two Buttons, and the words between them
        self.assertEqual(cut[1:], content[:11])
        self.assertEqual(got["cut2"][0], f"rows 12-22 of {len(content)} · ctrl+x tab, then n: next rows p: previous rows")
        self.assertEqual(got["cut2"][1:], content[11:22])
        self.assertEqual(got["narrow"], f"rows 1-11 of {len(content)}: n: next rows p: previous rows")
        for said in (cut[0], got["narrow"]):
            for word in self.NO_PROMISE:
                self.assertNotIn(word, said.lower())
        self.assertEqual(got["roomy"], got["wide"])  # 200x50: the rows whole, nothing said
        self.assertLessEqual(len(got["roomy"]), 25)

    def test_G10_12_while_the_page_runs_its_link_stands_under_the_first_row_at_every_height_that_has_room(self):
        """D137: the link was the last row, so under the default height a person never saw it without moving the
        window. It stands right under the first row's own rows (the age words stay above it), whole, in a row of its
        own, and no other row is lost; with no page, or too narrow a band, the rows are as they were."""
        link = "page: http://127.0.0.1:43043/" + "k" * 43 + "/"
        got = _node(_mod(), _TEXT + "const rows = withLimits(a.full, a.lim, false);\n"
                    "process.stdout.write(JSON.stringify([60, 80, 120, 160].map(w => { const c = pack(rows, w, a.tail, '', a.link);\n"
                    "  return { w, with: c.map(text), none: pack(rows, w, a.tail, '', '').map(text), plain: pack(rows, w, a.tail, '').map(text),\n"
                    "    all: packed(rows, w, a.tail, null, a.link).map(text), half: windowed(c, capLimit('half', 24, 24), 0, w).rows.map(text),\n"
                    "    least: windowed(c, 2, 0, w).rows.map(text) } })));\n",
                    {"full": _full(), "lim": LIM, "link": link, "tail": "last read 2 minutes ago"})
        for g in got:
            self.assertEqual(g["none"], g["plain"], g["w"])  # no page: nothing is moved
            if g["w"] < len(link):  # never cut: the row says where the link is (D143)
                self.assertNotIn("http", " ".join(g["with"]), g["w"])
                continue
            self.assertEqual(g["with"].count(link), 1, g["w"])  # a row of its own
            at = g["with"].index(link)
            above = _flat(" ".join(g["with"][:at]))
            self.assertTrue(above.startswith("Machine Dashboard"), above)
            self.assertIn("last read 2 minutes ago", above)  # the age's words stay above it
            self.assertNotIn("Machine up", above)  # and nothing of the next panel does
            words = lambda rows: re.sub(r"[│·\s]+", " ", " ".join(rows))
            self.assertEqual(words(g["with"][:at] + g["with"][at + 1:]), words(g["plain"]), g["w"])  # no other word lost
            self.assertEqual(g["all"], g["with"], g["w"])
            self.assertGreater(len(g["with"]), 12, g["w"])
            self.assertIn(link, g["half"], g["w"])  # half of a 24-line terminal, nothing pressed
            self.assertEqual(g["least"][1], g["with"][0], g["w"])  # the least height keeps the first row, not the link
        src = _mod()
        body = src[src.index("function rowsOf("):]
        self.assertEqual(body[:body.index("\n}\n")].count("v.link"), 2)  # both roads hand it to the packing

    def test_G10_12_a_link_too_wide_for_its_row_is_said_in_words_with_where_it_is_never_left_out_in_silence(self):
        """D143: beside the chat, the pane and the band are narrower than the link's 73 cells, and a link left out
        whole left no word of the page. At every width the link's own row is the link whole, or one whole line that
        says the page is on and, from 42 cells, where its link is; no part of a link, and no other row changed."""
        link = "page: http://127.0.0.1:43043/" + "k" * 43 + "/"
        got = _node(_mod(), _TEXT + "const rows = withLimits(a.full, a.lim, true);\n"
                    "process.stdout.write(JSON.stringify([...Array(120).keys()].map(i => i + 10).map(w => ({ w,\n"
                    "  with: packed(rows, w, '', null, a.link).map(text), none: packed(rows, w, '', null, '').map(text) }))));\n",
                    {"full": _full(), "lim": LIM, "link": link})
        self.assertEqual(len(link), 73)
        for g in got:
            extra = [r for r in g["with"] if r.startswith("page: ")]
            self.assertEqual(len(extra), 1, g["w"])
            self.assertLessEqual(len(extra[0]), g["w"])
            if g["w"] >= 73:
                self.assertEqual(extra[0], link)
            else:
                self.assertNotIn("http", extra[0])
                self.assertTrue(extra[0].startswith("page: on"), extra[0])
                if g["w"] >= 42:
                    self.assertIn("its link is", extra[0], g["w"])
            words = lambda rows: re.sub(r"[│·\s]+", " ", " ".join(rows))
            self.assertEqual(words([r for r in g["with"] if r != extra[0]]), words(g["none"]), g["w"])

    def test_G10_12_with_no_page_every_row_is_drawn_as_before_the_link_moved(self):
        """D137: with no link the drawing is the one of the code before the link moved (3602c71), cell for cell: the
        words, their cells, colours and keys, of the band, its cut and the pane, at three widths, against that code's
        own kept output."""
        with open(os.path.join(ROOT, "tests", "kept", "drawn-at-3602c71.json"), encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(kept["commit"], "3602c719783fd670384d4b3319dfe34eac8096ed")
        got = _node(_mod(), _DRAWN, kept["given"])
        self.assertEqual([g["w"] for g in got], [80, 120, 160])
        for g, was in zip(got, kept["drawn"]):
            for part in ("band", "cut", "all", "pane"):
                self.assertGreater(len(was[part]), 5)
                self.assertEqual(g[part], was[part], (g["w"], part))

    def test_G10_20_band_rows_takes_half_a_number_or_all_and_says_what_it_did_not_understand(self):
        texts = [None, "{}", '{"band_rows": "half"}', '{"band_rows": "all"}', '{"band_rows": 9}', '{"other": 1}',
                 '{"band_rows": 0}', '{"band_rows": 2.5}', '{"band_rows": "lots"}', '{"band_rows": null}',
                 '{"band_rows": 1001}', "[9]", "9", "not json", ""]
        got = _node(_mod(), "process.stdout.write(JSON.stringify({ caps: a.texts.map(capOf), "
                    "limits: [['half', 24, 24], ['half', 50, 50], ['half', 50, 10], [9, 24, 24], [500, 24, 24], [1, 24, 24], ['all', 24, 24]]"
                    ".map(x => capLimit(x[0], x[1], x[2])), bad: CAP_BAD, said: pack(withLimits(a.full, a.lim, false), 80, '', CAP_BAD)"
                    ".slice(0, 2).map(r => r.map(x => x.text).join('')).join(' ') }));\n",
                    {"texts": texts, "full": _full(), "lim": LIM})
        half, bad = {"rows": "half", "bad": False}, {"rows": "half", "bad": True}
        self.assertEqual(got["caps"], [half, half, half, {"rows": "all", "bad": False}, {"rows": 9, "bad": False}, half]
                         + [bad] * 9)
        self.assertEqual(got["limits"], [12, 25, 10, 9, 24, 2, None])  # all: no cap of ours, the engine's own window
        self.assertIn(_flat(got["bad"]), _flat(got["said"]))  # a setting not understood is said in the first row
        self.assertIn('"band_rows"', got["bad"])
        self.assertIn("half the terminal used", got["bad"])
        src = _mod()
        self.assertIn("text = await $.fs.read(path)", src)  # read whole, then understood
        self.assertIn("return capOfRefusal(no)", src)  # a config.json that cannot be read is said (G1.9)
        self.assertRegex(src, r"const nextBand[^\n]*, cap \}")
        self.assertNotIn("config.json", d.OWN_FILES)  # the person's: the uninstall keeps it and names it (G13.3)
        self.assertNotIn('"config.json"', d.__loader__.get_source("dashboard"))  # nothing of the collector names it, so writes it

    def test_G10_20_n_and_p_move_the_bands_own_window_and_stop_at_its_ends(self):
        got = _node(_mod(), "const w = { offset: 0, total: 34, body: 11 };\n"
                    "process.stdout.write(JSON.stringify([bandPage({ offset: 0, total: 5, body: 0 }, 1), bandPage(w, -1), bandPage(w, 1), "
                    "bandPage({ offset: 11, total: 34, body: 11 }, 1), bandPage({ offset: 22, total: 34, body: 11 }, 1), "
                    "bandPage({ offset: 23, total: 34, body: 11 }, 1), bandPage({ offset: 23, total: 34, body: 11 }, -1), "
                    "bandPage({ offset: 5, total: 34, body: 11 }, -1)]));\n", {})
        self.assertEqual(got, [None, None, {"offset": 11, "total": 34, "body": 11}, {"offset": 22, "total": 34, "body": 11},
                               {"offset": 23, "total": 34, "body": 11}, None, {"offset": 12, "total": 34, "body": 11},
                               {"offset": 0, "total": 34, "body": 11}])
        src = _mod()
        self.assertNotIn("on('ui.scroll'", src)  # the engine raises no scroll over a tree that fits it (2026-12-06)
        self.assertIn("hotkey={x.press > 0 ? 'n' : 'p'}", src)
        self.assertIn("const to = bandPage(bandWin, dir)", src)
        self.assertIn("$.ui.invalidate('ui.render')", src)
        self.assertIn("const out = rowsOf(v, width, maxRows, termRows, bandWin.offset, underTakes(underPlace,", src)
        self.assertIn("const all = rowsOf(v, width, null, null, 0).rows", src)  # the pane: never cut

    def test_G10_20_the_readme_names_the_setting_the_keys_and_the_limit_of_all(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            paras = [_flat(p) for p in f.read().split("\n\n") if '"band_rows"' in p]
        self.assertEqual(len(paras), 1, "the README names band_rows in one place")
        for said in ('"half"', "(the default)", '"all"', "number of rows", "config.json", "ctrl+x tab", "n", "p",
                     "above the top of the screen",
                     "~/.local/share/windstorm-machine-dashboard/",
                     "~/Library/Application Support/windstorm-machine-dashboard/", "It is not a Claude Code setting."):
            self.assertIn(said, paras[0])
        self.assertNotIn("scroll", paras[0].lower())


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's band")
class Reach(unittest.TestCase):
    """G10.21, row D97 (due 0.1.1; the maintainer's ruling of 2026-12-06): under a cut of the person's, every row past
    the cut is reached from the band itself, by a way its first row names."""

    def test_G10_21_every_row_past_a_cut_is_reached_from_the_band(self):
        """The 2026-12-06 drive, played by the engine's own rule from its types: on the main screen the band may take
        the terminal's height (maxRows 24 at 80x24), and the engine scrolls only a tree taller than that; a tree that
        fits moves only by the mod's own way, Buttons whose hotkeys the engine arms while the band holds the focus.
        With "half" on the planted full machine at 80x24, the rows reached from the top by that way are every row."""
        got = _node(_mod(), _ROWS_80 + _TEXT +
                    "const lim = capLimit('half', 24, 24);\n"
                    "const w = windowed(content, lim, 0, 80);\n"
                    "const own = typeof bandPage === 'function';\n"
                    "const reached = new Set();\n"
                    "let win = w.win; for (let k = 0; k < 200; k++) {\n"
                    "  for (let r = win.offset; r < win.offset + (win.body || content.length); r++) reached.add(r);\n"
                    "  if (!own) break; const to = bandPage(win, 1); if (!to) break; win = to }\n"
                    "process.stdout.write(JSON.stringify({ tree: w.rows.length, total: content.length, own, reached: [...reached].length, first: text(w.rows[0]) }));\n",
                    {"full": _full(), "lim": LIM})
        engine_scrolls = got["tree"] > 24
        self.assertTrue(engine_scrolls or got["own"], "a cut that fits the band, and no way of the mod's own to move it")
        self.assertEqual(got["reached"], got["total"], "rows past the cut that nothing reaches")
        if got["own"]:
            self.assertRegex(got["first"], r"\b[np]\b")  # the first row names the way


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's band")
class FirstRow(unittest.TestCase):
    """G10.22, row D98 (the maintainer's ruling of 2026-12-06): on the main screen the engine lets the band take the
    terminal's whole height, and with every row drawn the prompt below pushed the band's first rows above the top of
    the screen. By default the band draws at most half the terminal's rows, so its first row and the conversation stay
    on screen."""

    def test_G10_22_by_default_the_bands_first_row_is_on_screen_and_the_conversation_keeps_rows(self):
        got = _node(_mod(), _ROWS_80 + _TEXT +
                    "const out = [[24, 24], [30, 30], [40, 40], [50, 50]].map(([t, m]) => { const w = windowed(content, capLimit(capOf(null).rows, t, m), 0, 80); return [t, w.rows.length, text(w.rows[0])] });\n"
                    "process.stdout.write(JSON.stringify({ out, first: text(content[0]) }));\n",
                    {"full": _full(), "lim": LIM})
        for term, drawn_rows, first in got["out"]:
            self.assertLessEqual(drawn_rows, term // 2)  # the prompt's rows and the conversation's keep the other half
            self.assertTrue(first.startswith("rows 1-") or first == got["first"], first)  # row 1: the cut said, or the title


if __name__ == "__main__":
    import finish
    finish.main()
