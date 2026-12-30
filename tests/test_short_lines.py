"""G10.18 (row D71) and G10.24 (row D90): one short line for each panel, made by the collector; the mod draws them below
the prompt at Claude Code's own place, under the line already there, and first in a pane too short for every row. The
collector's lines are read from a planted snapshot; the mod's choices run in node on its own lines."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402,F401  G14.12: a test that cannot run here says so
import test_band  # noqa: E402  its runner of the mod's own lines in node
import test_mod  # noqa: E402  the mod's source with its comments taken out
import test_show  # noqa: E402  its planted snapshot

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = test_show.T0
HEADS = ["Machine Dashboard", "Heat", "Burning", "Agents", "Fuel"]
row = test_show.row
NO, LOST = row(None, d.NOT_PRESENT), row(None, d.UNREADABLE, "PermissionError")


def every_panel():
    """The planted machine with the two Claude Code panels filled too: a waiting session, tokens and a cost of today."""
    snap = json.loads(json.dumps(test_show.planted()))
    today = time.strftime("%Y-%m-%d", time.localtime(T0))
    n = {"input": 1000, "output": 2000, "cache_read": 5_000_000, "cache_write": 0}
    cost = {"answer": d.VALUE, "value": {"read_on": "2027-01-02", "days": {today: {"usd": 3.5, "at_least": True, "why": []}},
                                         "all": {"usd": 3.5, "at_least": True, "why": []}, "since": today, "no_price": []}}
    snap["panels"]["agents"] = {"claude_code": row({"answered_by": "the dashboard's own read", "sessions": [],
                                                    "counts": {"running": 3, "waiting": 1, "hidden": 2}})}
    snap["panels"]["fuel"] = {"claude_code": row({"days": {today: {"claude-opus-5-5": n}}, "all": {"claude-opus-5-5": n},
                                                  "sessions": {}, "cost": cost})}
    return snap


def lines_of(snap, width=200):
    return d.draw(snap, "short", width, T0 + 2)


def page_texts(snap):
    """What the page's own script draws from a snapshot, run in node."""
    return page_run(snap)["texts"]


def page_opened(snap):
    """Whether the line over Windows' own jobs stands open, and what a click would do: at first, after a click on it,
    after the next reading is drawn, after a second click, and after the reading that follows (row D208)."""
    return page_run(snap, "open")["opened"]


def page_run(snap, *more):
    harness = os.path.join(ROOT, "tests", "js", "page_harness.js")
    with open(os.path.join(ROOT, "page", "index.html"), encoding="utf-8") as f:
        html = f.read()
    folder = tempfile.mkdtemp()
    script, path = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
    with open(script, "w", encoding="utf-8") as f:
        f.write(html.split("<script>", 1)[1].split("</script>", 1)[0])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d.served_snapshot(snap), f)
    r = subprocess.run([marks.node("the page's script"), harness, script, json.dumps(["ok"]), path, *more], capture_output=True,
                       text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class Lines(unittest.TestCase):
    def test_G10_24_each_panel_the_snapshot_holds_has_one_short_line_of_its_own(self):
        snap = every_panel()
        rows = d.views(snap, T0 + 2)["short"]
        self.assertEqual([r["head"].strip() for r in rows], HEADS)
        self.assertEqual([r["age"] for r in rows], [True, False, False, False, False])  # the age is in the first line
        said = {r["head"].strip(): [i[0] for i in r["items"]] for r in rows}
        for head, words in (("Machine Dashboard", ("CPU 13% busy", "memory 25%", "GPU 14% busy", "fullest disk / 60%",
                                                    "1 disk could not be read", "load 1.25")),
                            ("Heat", ("Package id 0 77 C warm", "not throttled since the last run",
                                      "1 of 2 fans turning")),
                            ("Burning", ("400 processes", "prog0 50% CPU", "3 servers of yours listening", "1 job of yours")),
                            ("Agents", ("3 Claude Code sessions", "1 waiting on you", "2 with no window")),
                            ("Fuel", ("today 5.0 M tokens in", "2.0 k out",
                                      "today at least $3.50 at API rates (list prices of 2027-01-02)"))):
            for w in words:
                self.assertIn(w, said[head], head)
        for width in (80, 120, 160):  # each is one line at every width
            drawn = lines_of(snap, width)
            self.assertEqual(len(drawn), 5, width)
            self.assertTrue(all(ln.startswith(h) for ln, h in zip(drawn, HEADS)), drawn)
            self.assertLessEqual(max(d.cells(ln) for ln in drawn), width)

    def test_G10_24_a_panel_with_nothing_to_say_has_no_line_and_the_age_stands_in_the_first_there_is(self):
        snap = every_panel()
        snap["panels"]["heat"] = {"temperatures": NO, "fans": NO}
        snap["panels"]["agents"] = {"claude_code": NO}
        self.assertEqual([r["head"].strip() for r in d.views(snap, T0 + 2)["short"]], ["Machine Dashboard", "Burning", "Fuel"])
        snap["panels"]["machine"] = {}
        rows = d.views(snap, T0 + 2)["short"]
        self.assertEqual([(r["head"].strip(), r["age"]) for r in rows], [("Burning", True), ("Fuel", False)])
        self.assertEqual(d.views({"at": T0, "panels": {}}, T0)["short"], [])

    def test_G10_24_what_could_not_be_read_is_said_in_its_line_never_a_0_or_nothing(self):
        snap = every_panel()
        snap["panels"]["machine"].update(cpu_busy=LOST, memory=LOST, gpus=LOST, filesystems=LOST, power=LOST)
        snap["panels"]["heat"] = {"temperatures": LOST}
        snap["panels"]["burning"] = {"processes": LOST, "listening": LOST, "jobs": LOST}
        snap["panels"]["agents"] = {"claude_code": LOST}
        snap["panels"]["fuel"] = {"claude_code": LOST}
        text = lines_of(snap, 400)
        self.assertEqual(len(text), 5)
        for line, words in zip(text, (("CPU busy", "memory", "GPUs", "file systems", "power"), ("temperatures",),
                                      ("processes", "listening servers", "jobs"), ("agents",), ("fuel",))):
            for w in words:
                self.assertIn(f"{w} could not be read", line)
            self.assertNotRegex(line, r"\b0\b")

    def test_G3_19_a_free_space_that_was_not_read_is_never_a_full_disk(self):
        snap = every_panel()
        disks = [{"mount": "/", "type": "ext4", "answer": "value", "size": 100, "free": 40},
                 {"mount": "/new", "type": "ext4", "answer": "value", "size": 100}]
        for free in ({}, {"free": None}):
            snap["panels"]["machine"]["filesystems"] = row([disks[0], {**disks[1], **free}])
            for size in ("full", "compact", "short"):
                text = " ".join(d.draw(snap, size, 400, T0 + 2))
                self.assertNotIn("100%", re.sub(r"100% of the input", "", text), size)
                self.assertIn("could not be read", text, size)
            self.assertIn("/new could not be read", " ".join(d.draw(snap, "full", 400, T0 + 2)))
            self.assertIn("disk / 60%", " ".join(lines_of(snap, 400)))
            self.assertIn("1 disk could not be read", " ".join(lines_of(snap, 400)))
        snap["panels"]["machine"]["filesystems"] = row([{**disks[1], "mount": "/"}])  # the first line names "/" alone
        lost = {"mount": "/", "type": "ext4", "answer": d.UNREADABLE, "why": "OSError"}
        for name, fs, words in (("no free space read", row([{**disks[1], "mount": "/"}]), True), ("not read at all", row([lost]), True),
                                ("read", row([disks[0]]), False), ("no / in the list", row([{**lost, "mount": "C:\\"}]), False)):
            with self.subTest(name):
                snap["panels"]["machine"]["filesystems"] = fs
                line = " ".join(d.draw(snap, "line", 400, T0 + 2))
                self.assertEqual("/ could not be read" in line, words, line)
                self.assertEqual("/ 60%" in line, name == "read", line)
        snap["panels"]["machine"]["filesystems"] = LOST
        self.assertIn("file systems could not be read", " ".join(d.draw(snap, "line", 400, T0 + 2)))

    def test_G1_11_the_one_line_size_names_every_reading_that_did_not_answer(self):
        snap = every_panel()
        for panel in snap["panels"].values():
            for k in panel:
                panel[k] = LOST
        line = " ".join(d.draw(snap, "line", 600, T0 + 2))
        for w in ("start time", "CPU busy", "load", "memory", "file systems", "temperatures", "agents", "fuel", "processes"):
            self.assertIn(f"{w} could not be read", line)
        self.assertNotRegex(line, r"\b0\b")
        for w in range(20, 200):  # a narrow line drops a whole sentence and counts it: never half of one
            line = " ".join(d.draw(snap, "line", w, T0 + 2))
            whole = line.count(" could not be read")
            self.assertEqual((line.count("could"), line.count("not"), line.count("be")), (whole,) * 3, line)
            left = 9 - whole
            self.assertTrue(not left or f"+{left}" in line or w < 40, (w, line))
        for panel in snap["panels"].values():
            for k in panel:
                panel[k] = NO
        self.assertNotIn("could not be read", " ".join(d.draw(snap, "line", 600, T0 + 2)))  # not there is no fault
        # a part of the transcripts not read, and nothing counted today: said, never left out as if there were none
        snap["panels"]["fuel"]["claude_code"] = row({"days": {}, "not_read_paths": 1, "not_read_why": ["PermissionError"]})
        self.assertIn("part of the tokens could not be read", " ".join(d.draw(snap, "line", 600, T0 + 2)))

    def test_G1_11_an_ordinary_windows_puts_no_lasting_warning_into_the_one_line_size(self):
        """Row D191: Windows tells a standard account the owner of its own processes alone, always. That is no doubt about
        a figure of this line (the busiest is this account's), so the compact and full sizes say it and this one does not."""
        snap = every_panel()
        snap["panels"]["burning"]["processes"]["value"]["others"] = {"accounts": 0, "by_program": {}, "account_unread": 250}
        for w in range(20, 260):
            line = " ".join(d.draw(snap, "line", w, T0 + 2))
            self.assertNotIn("account", line, w)
            self.assertNotIn("could not be read", line, w)
        for size in ("compact", "full"):
            self.assertIn("250 processes whose account could not be read", " ".join(d.draw(snap, size, 200, T0 + 2)), size)

    def test_G1_11_each_reading_of_the_one_line_size_lost_alone_whole_or_in_part_is_said(self):
        """Row D191: one loss at a time, all else read, so no other reading's words can stand in for it. A part lost
        inside a reading that answered counts too: "agents 0" with a session's own file unread is no whole count."""
        def lose(panel, key):
            return lambda p: p[panel].update({key: LOST})

        def put(panel, key, **more):
            return lambda p: p[panel][key]["value"].update(more)

        def agents(**counts):
            return lambda p: p["agents"]["claude_code"]["value"].update(counts=counts)

        def disks(**root):
            return lambda p: p["machine"].update(filesystems=row([{"mount": "/", "type": "ext4", **root}]))

        def sensors(p):
            p["heat"]["temperatures"]["value"].append({"chip": "nvme", "label": "Composite", "answer": d.UNREADABLE})

        said = (("start time", lose("machine", "uptime"), "start time could not be read", "up since"),
                ("CPU busy", lose("machine", "cpu_busy"), "CPU busy could not be read", "CPU [0-9]"),
                ("load", lose("machine", "load"), "load could not be read", "load [0-9]"),
                ("memory", lose("machine", "memory"), "memory could not be read", "memory [0-9]"),
                ("memory with no total", lambda p: p["machine"].update(memory=row({"used": 1})), "memory could not be read",
                 "memory [0-9]"),
                ("file systems", lose("machine", "filesystems"), "file systems could not be read", "/ [0-9]"),
                ("/ alone", disks(answer=d.UNREADABLE, why="OSError"), "/ could not be read", "/ [0-9]"),
                ("the free space of /", disks(answer=d.VALUE, size=100), "/ could not be read", "/ [0-9]"),
                ("temperatures", lose("heat", "temperatures"), "temperatures could not be read", "hottest"),
                ("one sensor", sensors, "hottest 77 C warm (a part could not be read)", None),
                ("the only sensor", lambda p: p["heat"].update(temperatures=row([{"chip": "nvme", "label": "Composite", "answer": d.UNREADABLE}])),
                 "part of the temperatures could not be read", "hottest"),
                ("agents", lose("agents", "claude_code"), "agents could not be read", "agents [0-9]"),
                ("one session's file", agents(running=0, session_file_unread=1),
                 "agents 0 (1 whose session file could not be read)", None),
                ("two sessions' files", agents(running=3, waiting=1, session_file_unread=2),
                 "agents 3 (1 waiting, 2 whose session file could not be read)", None),
                ("a session with no file", agents(running=0, no_session_file=1), "agents 0 (1 with no session file)", None),
                ("an agent's account", agents(running=0, account_unread=1), "agents 0 (1 whose account could not be read)", None),
                ("fuel", lose("fuel", "claude_code"), "fuel could not be read", "tokens today"),
                ("one transcript", put("fuel", "claude_code", not_read_paths=1, not_read_why=["PermissionError"]),
                 "out (a part could not be read)", None),
                ("one transcript, none counted", put("fuel", "claude_code", days={}, not_read_paths=1),
                 "part of the tokens could not be read", "tokens today"),
                ("processes", lose("burning", "processes"), "processes could not be read", "top "),
                ("one process", put("burning", "processes", others={"accounts": 1, "by_program": {}, "unread": 1}),
                 "1 process could not be read", None),
                ("one process, seen by the agents' read alone", put("agents", "claude_code", others_view={"unread": 1}),
                 "1 process could not be read", None))
        whole = " ".join(d.draw(every_panel(), "line", 900, T0 + 2))
        self.assertNotIn("could not be read", whole)
        for name, plant, words, gone in said:
            with self.subTest(name):
                snap = every_panel()
                plant(snap["panels"])
                line = " ".join(d.draw(snap, "line", 900, T0 + 2))
                self.assertIn(words, line)
                self.assertEqual(line.count("could not be read"), words.count("could not be read"), line)
                if gone:
                    self.assertRegex(whole, gone)  # the figure this loss takes away is one the whole line shows
                    self.assertNotRegex(line, gone)
                for w in range(20, 260):  # a count or a hottest that lost a part is dropped with its doubt, never left without
                    for figure in ("agents ", "hottest "):
                        got = " ".join(d.draw(snap, "line", w, T0 + 2))
                        part = [i for i in line.split(" · ") if i.startswith(figure)]
                        self.assertTrue(figure not in got or part[0] in got, (w, got))

    @marks.needs_node("the page's script")
    def test_G3_19_the_page_says_it_too(self):
        got = {}
        for name, free in (("read", {"free": 40}), ("not read", {}), ("none left", {"free": 0})):
            fs = [{"mount": "/new", "type": "ext4", "answer": "value", "size": 100, **free}]
            snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {"machine": {"filesystems": row(fs)}}}
            got[name] = " ".join(page_texts(snap))
        self.assertIn("60% of 100 B", got["read"])
        self.assertIn("100% of 100 B", got["none left"])  # a 0 that was read is a full disk
        self.assertIn("could not be read", got["not read"])
        self.assertNotIn("%", got["not read"])

    @marks.needs_node("the page's script")
    def test_G9_12_the_page_says_why_a_job_has_no_program_as_the_terminal_does(self):
        jobs = {"mine": [{"schedule": "at sign-in", "program": None, "why": "starts a Windows component, not a program", "from": "scheduled tasks"}],
                "system": [{"schedule": None, "program": None, "why": "x.plist could not be read (PermissionError)", "from": "launch daemons"},
                           {"schedule": "daily at 12:00", "program": "wermgr.exe", "from": "scheduled tasks"}], "others": 0}
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {"burning": {"jobs": row(jobs)}}}
        page, full = page_texts(snap), " ".join(d.draw(snap, "full", 400, T0 + 2))
        self.assertNotIn("?", page)
        for why in ("starts a Windows component, not a program", "x.plist could not be read (PermissionError)"):
            self.assertIn(why, " ".join(page))
        self.assertIn("starts a Windows component, not a program", full)
        self.assertIn("scheduled tasks, the system's", page)  # a job that names its program: as before

    def test_G10_24_the_lines_figures_are_the_other_sizes_own_and_the_rows_file_carries_them(self):
        snap = every_panel()
        views = d.views(snap, T0 + 2)
        full = " ".join(i[0] for r in views["full"] for i in r["items"])
        for r in views["short"]:
            for text, n in r["items"]:
                self.assertEqual(n, d.cells(text))
                for figure in re.findall(r"\d[\d.]*%|\d+ C\b|\$[\d.]+|\d[\d.]* [kM] out", text):
                    self.assertIn(figure, full, text)
            for m in r.get("marks") or []:
                self.assertTrue(m is None or m[0] is None, r)  # a colour, never a bar
        src = d.__loader__.get_source("dashboard")
        self.assertIn('"short": snap["views"]["short"]}', src)


    def test_G15_7_on_windows_the_rows_below_the_prompt_are_the_same_lines_by_the_same_road(self):
        """D81: what Windows' readers give, planted: the same five lines, with what only Windows says in them, and no
        branch of Windows' own where the mod draws. How Windows Terminal shows them is seen at a sitting, not here."""
        snap = every_panel()
        snap["panels"]["machine"].update(load=NO, pressure=NO)
        snap["panels"]["machine"]["filesystems"] = row([{"mount": "C:\\", "type": "NTFS", "answer": "value", "size": 100, "free": 25}])
        snap["panels"]["heat"] = {"temperatures": row(None, d.UNREADABLE, d.WIN_COUNTERS_REFUSED),
                                  "throttling": row({"limit_now": 62, "throttled": True})}
        burning = snap["panels"]["burning"]
        burning["processes"]["value"]["others"] = {"accounts": 0, "by_program": {}, "account_unread": 131}
        burning["listening"]["value"].update(mine=[], others=0, unread=16)
        burning["jobs"] = row({"mine": [], "system": [], "others": 0, "tasks_unread": 3})
        lines = lines_of(snap, 400)
        self.assertEqual([h for h, ln in zip(HEADS, lines) if ln.startswith(h)], HEADS)
        for ln, words in zip(lines, (("disk C:\\ 75%",), ("temperatures could not be read", "CPU speed limited to 62% now"),
                                     ("131 processes whose account could not be read", "0 servers of yours listening",
                                      "16 servers whose account could not be read", "part of the jobs could not be read"))):
            for w in words:
                self.assertIn(w, ln)
        code = test_mod.code_of(test_band._mod())
        for a, b in (("on('ui.render', { component: 'StatusLine' }", "on('ui.render', { component: 'Pane'"),
                     ("function shortLine(", "function underRoom("), ("function withShortLimits(", "function shortLine(")):
            self.assertNotRegex(code[code.index(a):code.index(b)], r"(?i)windows|platform")


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's short lines")
class Below(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = test_band._mod()
        cls.code = test_mod.code_of(cls.src)
        hook = cls.code[cls.code.index("on('ui.render', { component: 'StatusLine' }"):]
        cls.hook = hook[:hook.index("on('ui.render', { component: 'Pane'")]
        cls.rows = d.views(every_panel(), T0 + 2)["short"]

    def run_js(self, body, **data):
        return test_band._node(self.src, "const text = r => r.map(x => x.text).join('');\n" + body, data)

    def test_G10_18_every_panel_is_in_the_rows_claude_code_leaves_however_few(self):
        got = self.run_js("process.stdout.write(JSON.stringify([60, 80, 120, 160].flatMap(w => [1, 2, 3, 4, 5, 9].map(room =>"
                          " ({ w, room, rows: shortLines(a.rows, room, w, '').map(text) })))));", rows=self.rows)
        for g in got:
            self.assertEqual(len(g["rows"]), min(5, g["room"]), g)
            self.assertLessEqual(max(d.cells(r) for r in g["rows"]), g["w"], g)
            whole = " ".join(g["rows"])
            if g["w"] / -(-5 // min(5, g["room"])) >= 20:  # each panel's share holds its name
                for h in HEADS:
                    self.assertIn(h, whole, g)
            if g["room"] >= 5:
                self.assertTrue(all(r.startswith(h) for r, h in zip(g["rows"], HEADS)), g)
        self.assertEqual(self.run_js("process.stdout.write(JSON.stringify([shortLines(a.rows, 0, 80, ''), shortLines([], 5, 80, '')]));",
                                     rows=self.rows), [[], []])

    def test_G10_18_items_give_way_to_the_width_and_are_counted_and_the_age_stays(self):
        old = "last read 2 min ago"
        got = self.run_js("process.stdout.write(JSON.stringify([60, 80, 400].map(w => shortLines(a.rows, 5, w, a.old).map(text))));",
                          rows=self.rows, old=old)
        for lines in got:
            self.assertIn(old, lines[0])
            self.assertNotIn(old, " ".join(lines[1:]))
        self.assertRegex(got[1][0], r"· \+\d+ more · last read 2 min ago$")
        for r, line in zip(self.rows, got[2]):  # wide enough: every item, none counted
            for text, _ in r["items"]:
                self.assertIn(text, line)
            self.assertNotIn(" more", line.replace("a day or more", ""))

    def test_G10_18_the_rows_take_only_what_is_left_under_the_line_already_there(self):
        got = self.run_js("process.stdout.write(JSON.stringify(a.cases.map(([n, m]) => underRoom(n, m))));",
                          cases=[[0, 5], [1, 5], [3, 5], [6, 5], [1, 0], [0, 0], [0, 9]])
        self.assertEqual(got, [5, 4, 2, 0, 0, 0, 5])
        self.assertIn("const under = await next(e)", self.hook)
        self.assertIn("underRoom(treeRows(under, e.props.text, width), e.props.maxRows)", self.hook)
        self.assertIn("if (!rows.length) return under", self.hook)  # nothing of ours: the place as it was

    def test_G10_18_what_another_plugin_draws_there_is_kept_and_counted_whether_or_not_there_is_a_text(self):
        """Another mod may draw its own tree at the place: Claude Code then gives no text, and the tree is all there is."""
        engine = {"type": "engine", "ref": 3}

        def text(*words, **props):
            return {"type": "Text", "props": props, "children": list(words)}

        def box(*kids, **props):
            return {"type": "Box", "props": props, "children": list(kids)}
        column = {"flexDirection": "column"}
        cases = [[engine, None, 0], [engine, "", 0], [engine, "one", 1], [engine, "a\nb\nc", 3], [None, None, 0],
                 [text("mine"), None, 1], [text("a\nb"), None, 2], [text(""), None, 0], [box(), None, 0],
                 [box(text("a"), text("b"), **column), None, 2], [box(text("a"), text("b")), None, 1],
                 [box(engine, text("b"), **column), "x\ny", 3], [box("a", box(text("b"), text("c"), **column), **column), None, 3],
                 [text(text("a"), "b"), None, 1], [text("w" * 41), None, 3], [text("w" * 41, wrap="truncate-end"), None, 1],
                 [box(text("a"), borderStyle="round"), None, 3], [box(text("a"), paddingY=1, marginTop=1), None, 4],
                 [{"type": "Link", "props": {"url": "u"}, "children": ["a"]}, None, 1], [box(text("a"), height=4), None, 4],
                 [box(text("a"), display="none"), None, 0]]
        got = self.run_js("process.stdout.write(JSON.stringify(a.cases.map(([n, t]) => treeRows(n, t, 20))));", cases=cases)
        self.assertEqual(got, [c[2] for c in cases])
        self.assertNotIn("? await next(e) : null", self.hook)  # never kept only where a text is: a drawn line has none
        self.assertRegex(self.hook, r"\{under\}\s*\{drawn\(Box")  # first, and whole

    def test_G10_18_the_place_reads_and_writes_no_setting_and_starts_nothing(self):
        self.assertEqual(self.code.count("component: 'StatusLine'"), 1)
        for bad in ("$.fs", "$.process", "$.env", "update(", "$.model", "$.tool", "settings"):
            self.assertNotIn(bad, self.hook, bad)
        self.assertIn("const held = await read($, band)", self.hook)  # the rows the last look made, read only (INV9)

    def test_G10_18_the_limits_stand_in_the_fuel_and_money_line_and_none_given_adds_no_words(self):
        given = {"items": [["5-hour 23% used", 15], ["context 42% used", 16]], "marks": [[23, "green"], [42, "yellow"]]}
        none = {"items": [["context not read yet: Claude Code gave no figure", 49]], "marks": [None]}
        got = self.run_js("process.stdout.write(JSON.stringify([withShortLimits(a.rows, a.given), withShortLimits(a.rows, a.none),"
                          " withShortLimits(a.rows.slice(0, 3), a.given), withShortLimits([], a.given)]));",
                          rows=self.rows, given=given, none=none)
        fuel = got[0][4]
        self.assertEqual([i[0] for i in fuel["items"][:3]], ["5-hour 23% used", "context 42% used", "today 5.0 M tokens in"])
        self.assertEqual(fuel["marks"][:2], [[None, "green"], [None, "yellow"]])  # their colours, no bar
        self.assertEqual(len(fuel["marks"]), len(fuel["items"]))
        self.assertEqual(got[0][:4], self.rows[:4])
        self.assertEqual(got[1], self.rows)  # none given: no words of it here
        self.assertEqual([r["head"].strip() for r in got[2]], HEADS[:3] + ["Fuel"])  # no figure of tokens yet: the limits alone
        self.assertEqual(got[3], [])  # rows an older version wrote have no short lines: nothing is drawn

    def test_G10_18_the_rows_below_stand_in_the_bands_half_of_the_terminal(self):
        got = self.run_js("process.stdout.write(JSON.stringify([['half', 24, 24, 5], ['half', 45, 45, 5], ['half', 24, 24, 0], ['half', 12, 12, 4],"
                          " [9, 24, 24, 5], ['all', 24, 24, 5]].map(x => capLimit(...x))));")
        self.assertEqual(got, [7, 17, 12, 2, 9, None])  # a height the person set is the band's own
        self.assertIn("underPlace = underRoom(treeRows(under, e.props.text, width), e.props.maxRows)", self.hook)

    def test_G10_18_the_band_and_the_rows_below_are_never_more_than_half_and_the_rows_below_give_way(self):
        got = self.run_js("""const out = [];
for (let t = 4; t <= 60; t++) for (const cap of ['half', 2, 5, 9, 20, 'all']) {
  const band = m => { const l = capLimit(cap, t, t, m); return Math.min(30, l === null ? t : l) };
  let under = 0;
  for (let k = 0; k < 4; k++) under = Math.min(5, underHalf(cap, t, k ? band(under) : null)); // each place drawn after the other
  out.push({ t, cap, band: band(under), under });
}
process.stdout.write(JSON.stringify(out));""")
        self.assertEqual(len(got), 57 * 6)
        for g in got:
            half = g["t"] // 2
            if g["cap"] == "half" or g["band"] <= half:
                self.assertLessEqual(g["band"] + g["under"], max(2, half), g)
            else:
                self.assertEqual(g["under"], 0, g)  # the person's own height holds the half: none below
        by = {(g["t"], g["cap"]): g["under"] for g in got}
        self.assertEqual([by[(t, "half")] for t in (4, 8, 12, 13, 14, 24)], [0, 2, 4, 4, 5, 5])
        self.assertEqual([by[(24, c)] for c in (2, 5, 9, 20, "all")], [5, 5, 3, 0, 0])
        self.assertEqual(by[(60, 9)], 5)
        self.assertEqual(self.run_js("process.stdout.write(JSON.stringify([underHalf('half', null, null), underHalf(9, 24, null),"
                                     " underHalf('all', 24, null), underHalf('all', 24, 0)]));"), [5, 3, 0, 12])
        self.assertIn("underHalf((v.cap ?? HALF).rows, e.viewport?.rows ?? termNow, bandNow)", self.hook)
        self.assertIn("bandNow = e.props?.isCollapsed ? 0 : out.rows.length", self.code)

    def test_G10_18_a_place_that_is_never_drawn_takes_nothing_of_the_band_after_two_looks(self):
        got = self.run_js("process.stdout.write(JSON.stringify([[null, 0, 5], [null, 1, 3], [null, 1, 9], [null, 2, 5], [null, 9, 5],"
                          " [0, 0, 5], [0, 5, 5], [4, 0, 5], [4, 9, 5], [5, 2, 4], [5, 9, 0]].map(x => underTakes(...x))));")
        self.assertEqual(got, [5, 3, 5, 0, 0, 0, 0, 4, 4, 4, 0])
        self.assertIn("underTakes(underPlace, wholeLooks, v.short?.length ?? 0)", self.code)
        draw = self.code[self.code.index("async function draw("):self.code.index("function withMoment(")]
        self.assertIn("wholeLooks++", draw)  # a whole look counts, a failed one does not
        self.assertRegex(draw, r"if \(wholeLooks === UNDER_LOOKS && nextBand\?\.short\?\.length && underPlace === null\) \{\s*try \{ \$\.ui\.invalidate\('ui\.render'\)")

    def test_G10_18_the_first_lines_to_come_find_their_place_in_the_band_at_once(self):
        """Seen on a real Mac: the place below the prompt was drawn once with nothing to show, then the first reading came,
        and until the next look the band held its whole half with four lines under it: 26 of 45 rows, 16 of 24."""
        got = self.run_js("""const out = [];
for (let t = 4; t <= 60; t++) for (const theirs of [0, 1, 3, 5]) for (const lines of [1, 4, 5]) for (const looks of [0, 1, 2, 9]) {
  const place = underRoom(theirs, 5); // the place as it was drawn before any reading: known, with no line of ours
  const band = Math.min(30, capLimit('half', t, t, underTakes(place, looks, lines)));
  out.push({ t, theirs, lines, looks, band, under: Math.min(lines, place, underHalf('half', t, band)) });
}
process.stdout.write(JSON.stringify(out));""")
        self.assertEqual(len(got), 57 * 4 * 3 * 4)
        for g in got:
            self.assertLessEqual(g["band"] + g["under"], max(2, g["t"] // 2), g)
        self.assertIn({"t": 45, "theirs": 0, "lines": 4, "looks": 2, "band": 18, "under": 4}, got)
        # a place whose room changed with lines to draw there, or that is drawn for the first time, has the band drawn again
        self.assertRegex(self.hook, r"if \(underPlace !== was && v\?\.short\?\.length\) \{\s*try \{ \$\.ui\.invalidate\('ui\.render'\)")

    def test_G10_24_a_pane_too_short_for_every_row_shows_the_short_lines_first(self):
        hook = self.code[self.code.index("on('ui.render', { component: 'Pane'"):]
        self.assertIn("const isShort = v.rows !== null && all.length > (e.props.scroll?.bodyRows ?? Infinity)", hook)
        self.assertIn("const first = isShort ? shortLines(v.short ?? [], UNDER_MOST, width, shortTail(v, width)) : []", hook)
        self.assertIn("[...first, ...all]", hook)  # every row still there, under them


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
