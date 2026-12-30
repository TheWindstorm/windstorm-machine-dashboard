"""G8: the terminal view, drawn from a planted snapshot only."""
import json
import os
import re
import sys
import tempfile
import unicodedata
import shutil
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
PLANTED = {"platform": "linux", "uid": 4242}

def planted_show(*a, **k):
    """show runs the collector: on a planted machine the collector is handed the planted platform and user number."""
    real = d.collect
    with unittest.mock.patch.object(d, "collect", lambda *x, **y: real(*x, **dict(PLANTED, **y))):
        return d.show(*a, **k)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = 1_800_000_000.0
GiB = 2 ** 30
TOUCHED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("open", "os.listdir", "os.scandir", "subprocess.Popen", "os.exec", "os.posix_spawn",
                              "socket.connect", "os.readlink"):
        TOUCHED.append((event, str(args[0]) if args else ""))


sys.addaudithook(_hook)


def row(value=None, answer="value", why=""):
    return {"answer": answer, "value": value, "why": why, "at": T0}


def planted(**over):
    """A snapshot as the collector writes one, with every panel filled."""
    machine = {
        "identity": row({"system": "Planted Linux 1.0", "kernel": "6.0.0-planted", "maker": "Maker", "model": "Box 9",
                         "kind": "desktop", "virtual": False}),
        "uptime": row(3 * 86400 + 4 * 3600 + 120.0),
        "cpu": row({"models": ["Planted CPU 9000"], "logical": 24}),
        "load": row([1.25, 0.9, 0.8]),
        "memory": row({"total": 64 * GiB, "used": 16 * GiB, "swap_total": 8 * GiB, "swap_used": 0}),
        "pressure": row({"cpu": 2.5, "memory": 0.0, "io": 0.1}),
        "filesystems": row([{"mount": "/", "type": "ext4", "answer": "value", "size": 1000 * GiB, "free": 400 * GiB},
                            {"mount": "/data", "type": "xfs", "answer": "value", "size": 4000 * GiB, "free": 3000 * GiB},
                            {"mount": "/mnt/nas", "type": "nfs4", "answer": "value", "network": True, "measured": False},
                            {"mount": "/mnt/locked", "type": "ext4", "answer": "could not be read"}]),
        "drives": row([{"name": "nvme0n1", "model": "Planted SSD", "virtual": False, "spins": False}]),
        "links": row([{"name": "eth0", "state": "up", "speed_mbps": 1000, "wifi": False},
                      {"name": "wlan0", "state": "down", "speed_mbps": None, "wifi": True}]),
        "power": row(None, "not present", "no battery and no mains entry"),
        "gpus": row([{"source": "nvidia-smi", "vendor": "NVIDIA", "name": "Planted GPU 90", "busy": 14.0,
                      "vram_used": 3 * GiB, "vram_total": 32 * GiB, "temp_c": 42.0, "tlimit_c": 48.0,
                      "max_operating_tlimit_c": 0.0, "shutdown_tlimit_c": -5.0}]),
        "cpu_busy": dict(row({"total": 12.5, "cores": [10.0] * 24}), window_s=5.0),
        "disk_rates": dict(row({"nvme0n1": [1024 * 1024, 2 * 1024 * 1024]}), window_s=5.0),
        "net_rates": dict(row({"eth0": [500 * 1024, 20 * 1024]}), window_s=5.0),
    }
    heat = {
        "temperatures": row([{"chip": "coretemp", "label": "Package id 0", "answer": "value", "c": 77.0, "max": 85.0,
                              "crit": 105.0},
                             {"chip": "acpitz", "label": "acpitz 1", "answer": "value", "c": 72.0},
                             {"chip": "coretemp", "label": "Core 0", "answer": "value", "c": 52.0, "max": 85.0}]),
        "drives": row([{"chip": "nvme", "label": "Composite", "answer": "value", "c": 43.9, "max": 85.9, "crit": 87.9}]),
        "zones": row([{"zone": "acpitz", "answer": "value", "c": 27.8, "trips": [{"type": "critical", "c": 110.0}]}]),
        "fans": row([{"chip": "nct", "label": "fan 1", "answer": "value", "rpm": 0.0, "share": None},
                     {"chip": "nct", "label": "fan 2", "answer": "value", "rpm": 1200.0, "share": 40.0}]),
        "throttling": row({"core_events": 0, "package_events": 0, "throttled": False}),
    }
    groups = [{"program": f"prog{i}", "count": i + 1, "cpu_now": float(50 - i), "cpu_since_start": 1.0,
               "memory": (i + 1) * 100 * 2 ** 20, "oldest_s": 2 * 86400.0, "with_terminal": 0,
               "started_by": {"app": i + 1}, "long_with_no_terminal": 1 if i == 0 else 0, "left_by_starter": 0}
              for i in range(12)]
    burning = {
        "processes": row({"total": 400, "zombies": 2, "mine": groups, "mine_more": 0,
                          "others": {"accounts": 3, "by_program": {"sshd": 2, "postgres": 5}}}),
        "listening": row({"mine": [{"port": 8080, "scope": "loopback", "program": "node"},
                                   {"port": 3000, "scope": "all interfaces", "program": "prog1"},
                                   {"port": 9000, "scope": "loopback", "program": None,
                                    "why": "program could not be named"}], "others": 2}),
        "jobs": row({"mine": [{"schedule": "*/5 * * * *", "program": "backup.sh", "from": "your crontab"}],
                     "system": [{"schedule": "daily", "program": "logrotate", "from": "cron"},
                                {"schedule": "weekly", "program": "fstrim", "from": "timer"}], "others": 1}),
    }
    snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
            "panels": {"machine": machine, "heat": heat, "burning": burning}}
    for k, v in over.items():
        panel, name = k.split("__")
        snap["panels"][panel][name] = v
    return snap


def cells(line):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in line)


def draw(snap, size="compact", width=100, now=T0 + 2):
    return d.draw(snap, size=size, width=width, now=now)


class Show(unittest.TestCase):
    def test_G8_1_the_drawing_reads_the_snapshot_and_nothing_else(self):
        snap = planted()
        del TOUCHED[:]
        WATCH[0] = True
        try:
            for size in ("line", "compact", "full"):
                draw(snap, size)
        finally:
            WATCH[0] = False
        self.assertEqual(TOUCHED, [])  # no file, folder, program or socket: the snapshot it was handed only

    def test_G8_1_no_snapshot_or_an_unknown_format_is_said_in_one_line(self):
        folder = os.path.join(tempfile.mkdtemp(), "state")
        real = d.collect
        try:
            d.collect = lambda *a, **k: "busy"  # another run holds the lock and has written nothing yet
            code, lines = d.show(tempfile.mkdtemp(), folder, now=T0)
            self.assertEqual((code, lines), (1, ["no snapshot yet (the collector said: busy)"]))
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
                f.write('{"tool"')  # G2.14: it is there and could not be read: never "no snapshot yet"
            code, lines = d.show(tempfile.mkdtemp(), folder, now=T0)
            self.assertEqual((code, lines), (1, ["the snapshot could not be read (JSONDecodeError; the collector said: busy)"]))
            with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
                json.dump(dict(planted(), format=99), f)
            code, lines = d.show(tempfile.mkdtemp(), folder, now=T0)
            self.assertEqual((code, lines), (1, [f"the snapshot is in format 99; this tool reads format {d.FORMAT}"]))
            with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
                json.dump(planted(), f)
            code, lines = d.show(tempfile.mkdtemp(), folder, now=T0 + 1, size="line", width=80)
            self.assertEqual((code, len(lines)), (0, 1))
        finally:
            d.collect = real

    def test_G8_1_the_first_look_takes_its_second_reading_itself(self):
        """Seen on 2026-12-24: the first command on a machine drew "CPU busy at the next read"; a share needs two
        readings, and a person looks once. The look reads again a second later, also while today's part of the
        transcripts waits, and stops after SHOW_WAITS_S whatever is still missing."""
        folder = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(folder)
        first = planted(machine__cpu_busy=dict(row(None, "at the next read", "one reading"), window_s=None))
        mac = planted(machine__net_rates=dict(row(None, "at the next read", "one reading"), window_s=None))
        for g in mac["panels"]["burning"]["processes"]["value"]["mine"]:
            g["cpu_now"] = None  # as a Mac's first look: CPU busy at once, each program's share not
        waits = planted()
        waits["panels"]["fuel"] = {"claude_code": row({"today_waits": 2, "days": {}, "sessions": {}})}
        real = d.collect, d.time.sleep, d.SHOW_WAITS_S
        for snaps, want in (([first, waits, planted()], 3), ([mac, planted()], 2), ([planted()], 1), ([first], None)):
            left, looks, slept = list(snaps), [], []

            def collect(root, folder, interval=0, now=None, path=None):
                looks.append(interval)
                with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
                    json.dump(left.pop(0) if len(left) > 1 or want else left[0], f)
                return "written"
            try:
                d.collect, d.time.sleep = collect, slept.append
                if want is None:
                    d.SHOW_WAITS_S = 0.05
                code, lines = d.show(tempfile.mkdtemp(), folder, width=80)
            finally:
                d.collect, d.time.sleep, d.SHOW_WAITS_S = real
            self.assertEqual(code, 0)
            if want:
                self.assertEqual((len(looks), slept), (want, [1.0] * (want - 1)))
                self.assertIn("13% busy", "\n".join(lines))
            else:
                self.assertIn("at the next read", "\n".join(lines))  # the time is over: drawn as it is

    def test_G8_1_show_runs_the_collector_on_the_root_it_is_handed(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "proc"))
        with open(os.path.join(root, "proc/uptime"), "w", encoding="utf-8") as f:
            f.write("7200.0 1.0\n")
        state = os.path.join(tempfile.mkdtemp(), "state")
        code, lines = planted_show(root, state, now=T0, path="")
        self.assertEqual(code, 0)
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            up = json.load(f)["panels"]["machine"]["uptime"]
        self.assertEqual(up["value"], 7200.0)  # the root's own uptime was read; drawn as the start it gives (G10.23)
        self.assertIn(f"up since {d.clock_words(up['at'] - 7200.0, T0)}", "\n".join(lines))

    def test_G8_2_three_sizes_from_one_snapshot(self):
        snap = planted()
        one, compact, full = (draw(snap, s, 120) for s in ("line", "compact", "full"))
        self.assertEqual(len(one), 1)
        self.assertIn("CPU 13%", one[0])  # 12.5 stored: a tie away from zero, as the page draws it (G9.9)
        self.assertTrue(4 < len(compact) < 30, len(compact))
        self.assertGreater(len(full), len(compact))
        c, f = "\n".join(compact), "\n".join(full)
        for i in range(3):
            self.assertIn(f"prog{i}", c)  # the busiest first
        self.assertRegex(c, r"\+[0-9]+ more programs of yours")  # the rest counted, and said what they are
        self.assertNotIn("prog11", c)
        for name in ("prog11", "/data", "Core 0", "fan 2", "logrotate", "8080", "9000", "nvme0n1"):
            self.assertIn(name, f)

    def test_G8_3_lines_dropped_next_to_each_other_become_one_line_saying_how_many_and_where(self):
        """Seen on Windows 11 (2026-12-11): the full size drew 122 lines "+1 more on the page" under Jobs, one for each
        scheduled task too long for its line. From 40 columns such a line goes on over a second one and nothing is
        dropped. Narrower, lines dropped whole next to each other are one line: the count of them and where they are;
        the first line's label stays; a line with words in it is never merged."""
        long = "UpdateOrchestratorMaintenanceWorkScheduler"  # a task's program, too long for a narrow line
        system = [{"schedule": "on a trigger", "program": f"{long}{i}.exe", "from": "scheduled tasks"} for i in range(20)]
        system.insert(5, {"schedule": "daily", "program": "a.exe", "from": "x"})
        snap = planted(burning__jobs=row({"mine": [], "system": system, "others": 0}))
        wide = "\n".join(draw(snap, "full", 80))
        self.assertNotIn("more on the page", wide)
        self.assertEqual([i for i in range(20) if f"{long}{i}.exe" not in wide], [])  # every task is named
        lines = draw(snap, "full", 39)
        dropped = [i for i, ln in enumerate(lines) if re.fullmatch(r".{10}\+\d+ more on the page", ln)]
        for i in dropped:  # never two such lines one after the other where the second has no label
            self.assertFalse(i + 1 in dropped and lines[i + 1].startswith(" " * 10), (i, lines))
        jobs = lines[[i for i, ln in enumerate(lines) if ln.startswith("Jobs ")][0]:]
        self.assertEqual(jobs[0], "Jobs      +5 more on the page", lines)
        self.assertIn("daily a.exe (x, the system's)", jobs[1], lines)
        self.assertEqual(jobs[2], "          +15 more on the page", lines)
        self.assertTrue(all(d.cells(ln) <= 39 for ln in lines))
        self.assertEqual(d.merge_dropped(["Disks     +2 more on the page", "Drives    +1 more on the page"], 80),
                         ["Disks     +2 more on the page", "Drives    +1 more on the page"])  # a label: its own line
        self.assertEqual(d.merge_dropped(["Jobs      +9 more on the page", "          +1 more on the page"], 24),
                         ["Jobs      +10 more"])  # the shorter form where the long one does not fit
        self.assertEqual(d.merge_dropped(["Jobs      +9 more", "          +1 more"], 80),
                         ["Jobs      +9 more", "          +1 more"])  # "+N more" (not on the page) is never merged

    def test_G8_3_no_line_is_wider_than_the_width_and_no_word_is_cut(self):
        snap = planted()
        snap["panels"]["machine"]["identity"]["value"]["model"] = "全角の名前 Box"  # wide characters count two
        whole = set()
        for size in ("line", "compact", "full"):
            for line in draw(snap, size, 10_000):
                whole.update(line.split())
        for size in ("line", "compact", "full"):
            for width in range(20, 161, 7):
                lines = draw(snap, size, width)
                self.assertTrue(lines)
                for line in lines:
                    self.assertLessEqual(cells(line), width, (size, width, line))
                    for word in line.split():
                        self.assertTrue(word in whole or word in ("more", "on", "the", "page") or
                                        (word.startswith("+") and word[1:].isdigit()), (size, width, word))
        narrow = "\n".join(draw(snap, "compact", 30))
        self.assertRegex(narrow, r"\+[0-9]+ more")
        self.assertEqual(d.fit("a head of many words", [], 11), "a head of")  # whole words only, never "a head of m"
        self.assertEqual(d.fit("", ["one item"], 4), "+1")  # an item wider than the line is dropped and counted

    def busy_machine(self):
        """The rows of a machine really used, as seen on 2026-12-24 (names and numbers planted): six file systems, two
        graphics cards, 38 sensors, 132 programs, 93 sessions, a cost."""
        gpu = {"name": "NVIDIA GeForce RTX 5090", "vendor": "NVIDIA", "busy": 7.0, "vram_used": 22 * GiB,
               "vram_total": 32 * GiB, "temp_c": 53.0, "limit_c": 90.0, "source": "nvidia-smi"}
        states = ("idle", "busy", "shell")
        sessions = [{"name": f"Session number {i}", "status": states[i % 3], "window": True, "folder": "/home/me/work",
                     "started_at": T0 - 9000, "session_id": f"sid-{i}"} for i in range(93)]
        days = {time.strftime("%Y-%m-%d", time.localtime(T0 + 2)):
                {"claude-opus-5-6": {"input": 10 ** 6, "output": 12 * 10 ** 6, "cache_write": 0, "cache_read": 50 * 10 ** 8}}}
        price = {"usd": 1234.4, "at_least": True, "why": ["not saved"], "priced": 1, "unpriced": {}}
        snap = planted(
            machine__identity=row({"system": "Ubuntu 24.04.5 LTS", "kernel": "6.8.0-111-generic", "kind": "desktop",
                                   "maker": "Micro-Star International Co., Ltd.", "model": "MS-7E54", "virtual": False}),
            machine__filesystems=row(
                [{"mount": "/", "type": "ext4", "answer": "value", "size": 3600 * GiB, "free": 220 * GiB, "used": 3280 * GiB}]
                + [{"mount": f"/mnt/data{i}", "type": "ext4", "answer": "value", "size": 7000 * GiB, "free": 2000 * GiB,
                    "used": 4700 * GiB} for i in (1, 2, 3)]
                + [{"mount": "/var/lib/box/" + "7216e5be77da99d96fe787ef7060a7b0" * 2, "type": "x", "answer": "could not be read"}]),
            machine__gpus=row([gpu, {"name": "", "vendor": "Intel", "source": "kernel", "nothing": True}]),
            heat__temperatures=row([{"label": f"Core {i}", "chip": "coretemp", "answer": "value", "c": 60.0 + i, "max": 80.0,
                                     "crit": 100.0} for i in range(38)]),
            burning__processes=row({"total": 4012, "zombies": 1, "others": {"accounts": 38, "by_program": {"sshd": 2512}},
                                    "mine": [{"program": f"a-program-of-some-length-{i}", "count": 93 - i, "cpu_now": 154.0 - i,
                                              "memory": 24 * GiB, "oldest_s": 90000, "left_by_starter": 1,
                                              "long_with_no_terminal": 2} for i in range(64)], "mine_more": 68}))
        snap["panels"]["agents"] = {"claude_code": row({"sessions": sessions, "down": [], "answered_by": "a census",
                                                        "counts": {"running": 93, "down": 19, "other_accounts": 11},
                                                        "census_at": None, "census_why": ""})}
        snap["panels"]["fuel"] = {"claude_code": row({
            "days": days, "all": {}, "first_at": T0 - 86400, "behind_bytes": 0,
            "sessions": {f"sid-{i}": {"context_tokens": 1000 * (i + 1)} for i in range(93)},
            "cost": row({"read_on": "2026-12-24", "days": {k: price for k in days}, "all": price, "no_price": [],
                         "web_searches": 0, "since": time.strftime("%Y-%m-%d", time.localtime(T0 - 86400))})})}
        return snap

    def test_G8_3_at_80_columns_a_busy_machine_keeps_its_card_its_heat_and_its_cost_and_drops_nothing(self):
        """Seen on 2026-12-24 on the first machine really used: at 80 columns the terminal view drew "GPUs +2 more on
        the page" and "Cost ... +2 more on the page"; the strongest card, the hottest sensor and the money were on no line."""
        snap = self.busy_machine()
        rows = d.views(json.loads(json.dumps(snap)), T0 + 2)["compact"]
        for width in (40, 60, 80, 100, 160):
            lines = draw(snap, "compact", width)
            said = "".join("".join(lines).split())
            for r in rows:
                for item, _ in r["items"]:
                    self.assertIn("".join(item.split()), said, (width, item))
            self.assertTrue(all(cells(ln) <= width for ln in lines), width)
            self.assertNotIn("on the page", "\n".join(lines))
        text = "\n".join(draw(snap, "compact", 80))
        self.assertIn("GPUs      NVIDIA GeForce RTX 5090 7% 22.0 GiB of 32.0 GiB 53 C\n", text)
        self.assertRegex(text, r"\nHeat      Core 37 97 C [a-z ]+")
        self.assertIn("\nCost      today at least $1,234 · at API rates", text)
        self.assertIn("+90 more sessions", text)
        self.assertIn("+129 more programs of yours", text)
        self.assertRegex(text, r"31 idle · 31 busy · 31 shell")
        self.assertIn("1 more could not be read", text)
        self.assertLess(len(text.split("\n")), 45)  # one screen

    def test_G8_3_a_low_screen_leaves_whole_rows_out_and_names_them_never_the_cost_the_heat_the_card(self):
        snap = self.busy_machine()
        for height in (24, 30, 40, 200):
            lines = d.fitted(lambda left: d._low(snap, 80, T0 + 2, d.INTERVAL, left), height - 1)
            text = "\n".join(lines)
            if height < 200:
                self.assertLess(len(lines), height, text)
                self.assertIn("not on this low screen (show --full has it)", text)
            else:
                self.assertEqual(lines, draw(snap, "compact", 80))
            for words in ("RTX 5090", "Core 37 97 C", "today at least $1,234", "Memory ", "CPU ", "93 Claude Code sessions"):
                self.assertIn(words, text, height)
            for label in ("Listening", "Jobs", "Drives", "Network"):
                self.assertIn(label, text, height)  # drawn, or named as left out

    def test_G5_7_the_full_size_gives_the_first_of_a_long_list_and_counts_the_rest(self):
        """Seen on 2026-12-24: 512 of 913 lines were jobs. The page has them all."""
        jobs = [{"schedule": "daily", "program": f"job{i}", "label": None, "from": "cron", "why": ""} for i in range(100)]
        ports = [{"port": 3000 + i, "scope": "loopback", "program": "p", "why": ""} for i in range(100)]
        snap = planted(burning__jobs=row({"mine": jobs, "system": [], "others": 0}),
                       burning__listening=row({"mine": ports, "others": 0}))
        text = "\n".join(draw(snap, "full", 100))
        self.assertEqual(text.count("daily job"), d.FULL_LIST)
        self.assertIn("+60 more jobs of yours on the page", text)
        self.assertIn("+60 more of yours on the page", text)

    def test_G3_5_a_file_systems_share_is_the_one_df_gives(self):
        """2026-12-24: 72% and 85% beside df's 71% and 84%: the part kept for the system had been counted as used."""
        f = {"size": 7000 * GiB, "free": 2000 * GiB, "used": 4700 * GiB}
        self.assertEqual(d.disk_pct(f), 71)  # 4700 of 6700 is 70.15: rounded up, as df does
        self.assertEqual(d.disk_pct({"size": 100, "free": 0, "used": 0}), 0)
        self.assertEqual(d.disk_pct({"size": 200, "free": 100}), 50)  # a Mac's row: what is not free

    def test_G8_4_could_not_be_read_is_drawn_in_words_and_not_present_is_not_laid_out(self):
        snap = planted(machine__memory=row(None, "could not be read", "/proc/meminfo: permission refused"),
                       machine__cpu_busy=dict(row(None, "could not be read", "/proc/stat: no cpu line"), window_s=None))
        compact, full = "\n".join(draw(snap, width=200)), "\n".join(draw(snap, "full", 160))
        self.assertRegex(compact, r"Memory +could not be read")
        self.assertIn("CPU busy could not be read", compact)
        self.assertIn("/proc/meminfo: permission refused", full)
        self.assertNotIn("CPU 0%", "\n".join(draw(snap, "line")))
        self.assertIn("CPU busy could not be read", "\n".join(draw(snap, "line", 200)))
        none = planted(burning__listening=row({"mine": [], "others": 2}),
                       burning__jobs=row({"mine": [], "system": [], "others": 0}))
        for size in ("compact", "full"):
            lines = draw(none, size, 160)
            at = [i for i, ln in enumerate(lines) if ln.startswith("Listening ")]
            self.assertTrue(at and "2 of other accounts" in " ".join(lines[at[0]:at[0] + 2]), (size, lines))
            self.assertTrue(any(ln.startswith("Jobs ") for ln in lines), (size, lines))
        for text in (compact, full):
            self.assertNotIn("Power", text)  # not present: not laid out
            self.assertNotIn("Battery", text)
            self.assertIn("/mnt/locked could not be read", text)
            self.assertIn("/mnt/nas network share, not measured", text)

    def test_G3_18_each_measured_file_system_in_the_band_carries_its_type_as_the_page_does(self):
        """Row D155: in every signed-in dress since 2026-12-06 the page showed each Linux file system's type (ext4,
        vfat) and the band and the pane did not; a Mac's band drew "/ 88% of 228 GiB" alone (seen 2026-12-06) while the
        page draws the type of every measured mount. The band's rows (the pane draws the same) now carry it."""
        mac = [{"mount": "/", "type": "apfs", "answer": "value", "size": 228 * GiB, "free": 27 * GiB},
               {"mount": None, "type": "exfat", "answer": "value", "measured": False}]
        for fs, want, other in ((None, {"/": "ext4", "/data": "xfs"}, ("/mnt/nas network share, not measured",
                                                                       "/mnt/locked could not be read")),
                                (mac, {"/": "apfs"}, ("a volume of type exfat, not measured",))):
            snap = planted(**({"machine__filesystems": row(fs)} if fs else {}))
            full = d.views(json.loads(json.dumps(snap)), T0 + 2)["full"]
            at = [k for k, r in enumerate(full) if r["head"].startswith("Disks")][0]
            end = next((k for k in range(at + 1, len(full)) if full[k]["head"].strip()), len(full))
            items = [i[0] for r in full[at:end] for i in r["items"]]  # the Disks row and the rows it goes on in
            for mount, kind in want.items():
                self.assertTrue([i for i in items if re.fullmatch(re.escape(mount) + r" [0-9.]+% of [0-9.]+ [KMGT]?i?B, "
                                                                 + kind, i)], (mount, kind, items))
            if fs:  # two of a type: one item with their number, in the first screen
                two = planted(machine__filesystems=row(fs + [dict(fs[-1])]))
                self.assertIn("2 volumes of type exfat, not measured", "\n".join(draw(two, "compact", 120)))
            for words in other:  # what is not measured keeps its own words, with no second type
                self.assertIn(words, items)
        with open(os.path.join(ROOT, "page", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("`${full}% of ${bytes(f.size)}`, f.type)", page)  # the page's own type, the same field

    def test_G8_4_at_80_columns_a_reason_too_long_for_its_line_never_hides_could_not_be_read(self):
        """Seen with a stand-in root (2026-12-11): nvidia-smi failing with its own long line, and the full size at 80
        and at 120 columns drew "GPUs +1 more on the page", the words "could not be read" on no line, while the
        compact size said them. In the full size at any width a reading that could not be read says so on a line of
        its own, its reason under it (or on the page where it does not fit), and a section's label heads one line."""
        smi = ("nvidia-smi exit 9: NVIDIA-SMI has failed because it couldn't communicate with the NVIDIA driver. "
               "Make sure that the latest NVIDIA driver is installed and running.")
        hot = "/sys/class/hwmon/hwmon3/temp1_input: permission refused; /sys/class/hwmon/hwmon5/temp2_input: empty"
        snap = planted(machine__gpus=row(None, "could not be read", smi),
                       heat__temperatures=row(None, "could not be read", hot),
                       heat__drives=row(None, "could not be read", hot))
        for width in (80, 120, 400):
            lines = draw(snap, "full", width)
            text = "\n".join(lines)
            for words in ("GPUs could not be read", "temperatures could not be read", "drives could not be read"):
                at = [i for i, ln in enumerate(lines) if ln.rstrip().endswith(words)]
                self.assertEqual(len(at), 1, (width, words, lines))  # a line of its own
                under = lines[at[0] + 1]
                self.assertTrue(under.startswith(" " * 10), (width, lines))
                self.assertTrue(under.strip().startswith("("), (width, under))
            self.assertEqual(sum(ln.startswith("Heat ") for ln in lines), 1, (width, lines))
            self.assertEqual(sum(ln.startswith("GPUs ") for ln in lines), 1, (width, lines))
            self.assertTrue(all(cells(ln) <= width for ln in lines), width)
            for why in (smi, hot):  # the reason is drawn whole under its words, over as many lines as it takes
                self.assertIn(f"({why})", " ".join(text.split()))
        self.assertIn("GPUs could not be read", "\n".join(draw(snap, "compact", 80)))
        win = d.WIN_COUNTERS_REFUSED  # Windows 11, an account refused the counters over ssh (seen 2026-12-11)
        refused = planted(heat__temperatures=row(None, "could not be read", win),
                          heat__throttling=row(None, "could not be read", win))
        for width in (80, 120):
            lines = draw(refused, "full", width)
            for words in ("temperatures could not be read", "throttling could not be read"):
                self.assertEqual(sum(ln.rstrip().endswith(words) for ln in lines), 1, (width, words, lines))
            self.assertEqual(sum(ln.startswith("Heat ") for ln in lines), 1, (width, lines))
            self.assertTrue(all(cells(ln) <= width for ln in lines), width)
        gpu = {"source": "windows", "vendor": "Intel", "name": "Intel(R) Graphics", "busy": None, "vram_used": None,
               "vram_total": 128 * GiB // 1024}  # seen on Windows 11 (2026-12-11): read, its busy share refused
        part = dict(row([gpu]), why=win)
        for width in (80, 120):
            lines = draw(planted(machine__gpus=part), "full", width)
            at = [i for i, ln in enumerate(lines) if ln.rstrip().endswith("part could not be read")]
            self.assertEqual(len(at), 1, (width, lines))  # the words on a line of their own, the reason under them
            self.assertIn(lines[at[0] + 1].strip(), ("+1 more on the page", f"({win})", f"({d.WIN_COUNTERS_REFUSED_SHORT})"),
                          (width, lines))  # D114: the short form where Windows refused the counters
        plist = "/Library/LaunchDaemons/com.vendor.updater.helper.plist"  # a Mac's job file refused (G5.10)
        jobs = planted(burning__jobs=row({"mine": [], "others": 0, "system": [
            {"schedule": None, "program": None, "label": None, "from": "launch daemons",
             "why": f"com.vendor.updater.helper.plist could not be read ({plist}: permission refused)"}]}))
        for width in (80, 400):
            lines = draw(jobs, "full", width)
            at = [i for i, ln in enumerate(lines)
                  if ln.rstrip().endswith("a job file of launch daemons could not be read (the system's)")]
            self.assertEqual(len(at), 1, (width, lines))
            self.assertTrue(all(cells(ln) <= width for ln in lines), width)
            self.assertIn(f"({plist}: permission refused)", " ".join(" ".join(lines[at[0] + 1:]).split()))

    def test_G15_1_a_refused_counters_reason_is_drawn_whole_at_80_columns_with_no_terminal(self):
        """D114: over ssh Windows does not give the counters and show has no terminal, so it draws at 80
        columns; the reason, 121 cells in its long form then, was dropped as "+1 more on the page" (seen 2026-12-11 in a
        wiped Windows 11 seat), so a person reading show --full there never saw why. The terminal draws its short form,
        whole, on the line under the words; the long form stays in the snapshot, for the page."""
        import shutil
        with unittest.mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k not in ("COLUMNS", "LINES")},
                                      clear=True), unittest.mock.patch("os.get_terminal_size", side_effect=OSError):
            self.assertEqual(shutil.get_terminal_size((80, 24)).columns, 80)  # no terminal: the width show takes
        self.assertIn("width = _sh.get_terminal_size((80, 24)).columns", d.__loader__.get_source("dashboard"))
        win, short = d.WIN_COUNTERS_REFUSED, d.WIN_COUNTERS_REFUSED_SHORT
        self.assertLess(cells(short), cells(win))
        self.assertTrue(10 + cells(f"({short})") <= 80)  # its indent and brackets with it
        for words in ("did not give", "this sign-in", "PDH 0xc0000bc8"):
            self.assertIn(words, short)  # what the long form says, in fewer words
            self.assertIn(words, win)
        gpu = {"source": "windows", "vendor": "Intel", "name": "Intel(R) UHD Graphics 620", "busy": None,
               "vram_used": None, "vram_total": 128 * GiB // 1024}
        snap = planted(heat__temperatures=row(None, "could not be read", win),
                       heat__throttling=row(None, "could not be read", win), machine__gpus=dict(row([gpu]), why=win))
        lines = draw(snap, "full", 80)
        at = [i for i, ln in enumerate(lines) if re.search(r"(temperatures|throttling|part) could not be read$", ln.rstrip())]
        self.assertEqual(len(at), 3, lines)
        for i in at:
            self.assertEqual(lines[i + 1].strip(), f"({short})", (lines[i], lines[i + 1]))  # the reason, whole
        self.assertTrue(all(cells(ln) <= 80 for ln in lines))
        self.assertEqual((snap["panels"]["heat"]["temperatures"]["why"], snap["panels"]["machine"]["gpus"]["why"]),
                         (win, win))  # the snapshot keeps the long form: the page draws it

    def test_G8_8_a_rate_left_out_is_drawn_as_its_name_alone_and_never_fails_the_drawing(self):
        """Seen on a fresh desktop while its links were set up: a link (or a drive) new since the last reading, or
        whose counters went backwards, has no rate, and the drawing failed on it, so the band and the pane lost their
        rows. The band, the pane, the terminal view and the page draw its name with no figures, and go on."""
        links = d.Answer(d.VALUE, [{"name": "eth0"}, {"name": "eth1"}, {"name": "usb0"}])
        net = d.net_rates(d.Answer(d.VALUE, {"eth0": [0, 0], "eth1": [7000, 7000]}),  # eth1: there before, gone back
                          d.Answer(d.VALUE, {"eth0": [4096, 2048], "eth1": [30, 30], "usb0": [9, 9]}), 4.0, links)
        drives = d.Answer(d.VALUE, [{"name": "nvme0n1"}, {"name": "sdb"}])
        disk = d.disk_rates(d.Answer(d.VALUE, {"nvme0n1": [0, 0], "sdb": [50, 50]}),
                            d.Answer(d.VALUE, {"nvme0n1": [4096, 8192], "sdb": [10, 10]}), 4.0, drives)
        # the readers' own answers, as written: a link new, a link and a drive whose counters went backwards
        self.assertEqual((net.value["usb0"], net.value["eth1"], disk.value["sdb"]), (None, None, None))
        snap = planted(machine__links=row([{"name": "eth0", "state": "up", "speed_mbps": 1000, "wifi": False},
                                           {"name": "eth1", "state": "up", "speed_mbps": 2500, "wifi": False},
                                           {"name": "usb0", "state": "up", "speed_mbps": None, "wifi": False}]),
                       machine__drives=row([{"name": "nvme0n1", "model": "Planted SSD", "virtual": False, "spins": False},
                                            {"name": "sdb", "model": "Planted Stick", "virtual": False, "spins": False}]),
                       machine__net_rates=dict(net.as_dict(), window_s=4.0),
                       machine__disk_rates=dict(disk.as_dict(), window_s=4.0))
        snap = json.loads(json.dumps(snap))  # as the snapshot file carries it
        views = d.views(snap, T0 + 2)
        for size in ("line", "compact", "full"):
            self.assertIsNotNone(views[size], size)  # the band's and the pane's rows
        for size in ("compact", "full"):
            text = "\n".join(draw(snap, size, 200))
            self.assertIn("eth0 up 1000 Mb/s in 1.0 KiB/s out 512 B/s", text)
            self.assertIn("nvme0n1 read 1.0 KiB/s write 2.0 KiB/s", text)
            self.assertRegex(text, r"usb0 up(?! in)")
            self.assertRegex(text, r"eth1 up 2500 Mb/s(?! in)")
            self.assertRegex(text, r"\bsdb\b(?! read)")
            self.assertNotIn("None", text)
        import subprocess
        marks.node("the page's script (the drawings above passed)")
        with open(os.path.join(ROOT, "page", "index.html"), encoding="utf-8") as f:
            page = f.read()
        tmp = tempfile.mkdtemp()
        script, planted_snap = os.path.join(tmp, "page.js"), os.path.join(tmp, "snapshot.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(page.split("<script>", 1)[1].split("</script>", 1)[0])
        with open(planted_snap, "w", encoding="utf-8") as f:
            json.dump(snap, f)
        out = subprocess.run([marks.node("the page's script"), os.path.join(ROOT, "tests", "js", "page_harness.js"), script, json.dumps(["ok"]),
                              planted_snap], capture_output=True, text=True, encoding="utf-8", timeout=30,
                              stdin=subprocess.DEVNULL)
        self.assertEqual(out.returncode, 0, out.stderr)
        texts = json.loads(out.stdout)["texts"]
        for word in ("sdb", "usb0", "eth1", "up · 2500 Mb/s", "read 1.0 KiB/s · write 2.0 KiB/s",
                     "Planted GPU 90"):  # the GPU row: drawn after
            self.assertIn(word, texts)

    def test_G8_5_the_age_is_always_drawn_and_an_old_snapshot_says_so(self):
        snap = planted()
        for size in ("line", "compact", "full"):
            self.assertIn("last read 2 s ago", "\n".join(draw(snap, size, 200)))
            old = "\n".join(draw(snap, size, 200, now=T0 + 3 * d.INTERVAL + 1))
            self.assertIn("last read 16 s ago", old)
        self.assertIn("last read 2 s ago", draw(snap, "line", 20)[0])  # the age is the last thing dropped
        self.assertEqual(draw(snap, "line", 18), ["last read 2 s ago"])
        self.assertIn("last read 3h 0m ago", draw(snap, "line", 60, now=T0 + 3 * 3600)[0])

    def test_G10_14_the_age_words_say_the_numbers_are_not_current_and_from_when(self):
        """The band, the pane, the terminal view and the page say "last read ... ago", with no trailing "old"."""
        snap = planted()
        text = "\n".join(draw(snap, "full", 200, now=T0 + 3 * 3600))
        self.assertIn("last read 3h 0m ago", text)
        self.assertNotIn("as of", text)
        self.assertNotIn(", old", text)
        with open(os.path.join(ROOT, "hooks", "register.tsx"), encoding="utf-8") as f:
            mod = f.read()
        self.assertIn("`last read ${settledAge(age)} ago`", mod)
        self.assertIn(": m ? `${m} min` : 'under a minute'", mod)  # "last read under a minute ago", "last read 3 min ago"
        self.assertNotIn("ago, old", mod)
        with open(os.path.join(ROOT, "page", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn("el.textContent = `last read ${ago(s)} ago`;", page)
        self.assertNotIn('", old"', page)

    def test_G10_26_the_terminal_view_and_the_page_say_rows_from_ahead_of_the_clock(self):
        """Row D153: rows whose time is more than the interval ahead of the clock are never drawn as current."""
        snap = planted()
        for size in ("line", "compact", "full"):
            text = "\n".join(draw(snap, size, 200, now=T0 - 86400))
            self.assertIn("read at a time ahead of the clock here", text, size)
            self.assertNotIn("last read", text, size)
            self.assertIn("last read 0 s ago", "\n".join(draw(snap, size, 200, now=T0 - 3)), size)  # within the interval
        import subprocess
        import time
        marks.node("the page's script (the terminal view above passed)")
        with open(os.path.join(ROOT, "page", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn(f"AHEAD_S = {d.INTERVAL:g};", page)  # the page's allowance is the collector's interval
        tmp = tempfile.mkdtemp()
        script = os.path.join(tmp, "page.js")
        with open(script, "w", encoding="utf-8") as f:
            f.write(page.split("<script>", 1)[1].split("</script>", 1)[0])
        ages = {}
        for name, ahead in (("ahead", 86400), ("now", -2)):
            planted_snap = os.path.join(tmp, name + ".json")
            with open(planted_snap, "w", encoding="utf-8") as f:
                json.dump(dict(snap, at=time.time() + ahead), f)
            out = subprocess.run([marks.node("the page's script"), os.path.join(ROOT, "tests", "js", "page_harness.js"),
                                  script, json.dumps(["ok"]), planted_snap], capture_output=True, text=True, encoding="utf-8", timeout=30,
                                 stdin=subprocess.DEVNULL)
            self.assertEqual(out.returncode, 0, out.stderr)
            ages[name] = json.loads(out.stdout)["age"]
        self.assertEqual(ages["ahead"], "read at a time ahead of the clock here")
        self.assertTrue(ages["now"].startswith("last read "), ages["now"])

    def test_G8_6_a_planted_escape_in_a_name_is_never_drawn(self):
        bad = "\x1b]0;title\x07ev\x1b[2Jil‮name\x9b"
        snap = planted()
        snap["panels"]["burning"]["processes"]["value"]["mine"][0]["program"] = bad
        snap["panels"]["machine"]["filesystems"]["value"][0]["mount"] = "/m" + bad
        snap["panels"]["heat"]["temperatures"]["value"][0]["label"] = bad
        snap["panels"]["machine"]["identity"]["value"]["system"] = bad
        snap["panels"]["machine"]["memory"] = row(None, "could not be read", bad)
        for size in ("line", "compact", "full"):
            text = "\n".join(draw(snap, size, 300))
            self.assertIn("evilname", text.replace("]0;title", "").replace("[2J", ""))
            for ch in text:
                self.assertFalse(ch != "\n" and unicodedata.category(ch).startswith("C"), (size, repr(ch)))

    def test_G8_3_an_empty_fact_leaves_no_gap_in_a_line(self):
        snap = planted()
        snap["panels"]["machine"]["identity"]["value"].update(kind="", virtual=True)  # a guest that names no kind
        for size in ("compact", "full"):
            text = "\n".join(draw(snap, size, 200))
            self.assertIn("Box 9 · (virtual)", text, size)
            for ln in text.split("\n"):
                self.assertNotIn("·  ", ln.strip(), size)
                self.assertNotIn(" · · ", ln, size)

    def test_G8_7_facts_not_verdicts(self):
        text = "\n".join(draw(planted(), "full", 200))
        self.assertIn("77 C warm (its own limit)", text)  # 8 degrees under its own 85
        self.assertIn("72 C warm (our bands)", text)  # no limit of its own: our fixed bands, said so
        self.assertIn("2 defunct", text)
        self.assertIn("1 running a day or more with no terminal", text)
        for word in ("safe", "clean", "protected", "no issues", "zombie", "rogue", "malware", "suspicious", "orphan",
                     "stuck", "leak", "healthy"):
            self.assertNotIn(word, text.lower())

    @marks.needs_node("the page's script")
    def test_G5_13_other_accounts_hidden_or_not_read_carry_no_zero_and_no_none(self):
        """W1: where /proc hides other accounts, or their processes could not be read, the words say so, in the
        terminal and on the page, with no 0 and no "none"; the person's own rows stand."""
        import re
        for view, words in (("hidden", "other accounts' processes are hidden on this computer"),
                            ("could not be read", "other accounts' processes could not be read")):
            others = {"accounts": None, "by_program": None, "view": view, "why": "/proc hidepid=invisible", "unread": 0}
            snap = planted(burning__processes=row({"total": 12, "zombies": 0, "mine": [], "mine_more": 0,
                                                   "others": others}))
            texts = {size: "\n".join(draw(snap, size, 200)) for size in ("compact", "full")}
            texts["page"] = "\n".join(page_texts(snap))
            for where, text in texts.items():
                with self.subTest(view=view, where=where):
                    self.assertIn(words, text)
                    for ln in text.split("\n"):
                        if words in ln:
                            self.assertIsNone(re.search(r"\b0\b|\bnone\b|of 0|None", ln), ln)
        others = {"accounts": 1, "by_program": {"sshd": 1}, "view": "open", "why": "", "unread": 2}
        text = "\n".join(draw(planted(burning__processes=row({"total": 12, "zombies": 0, "mine": [], "mine_more": 0,
                                                                "others": others})), "compact", 200))
        self.assertIn("2 processes could not be read", text)

    @marks.needs_node("the page's script")
    def test_G5_14_where_other_accounts_are_not_seen_the_total_says_you_can_see(self):
        """G5.14: where /proc hides other accounts, or they could not be read, the process total counts only what this
        account sees: every place it is printed says "N you can see", never a bare "N processes" or "N running" that
        reads as the machine's count. Where /proc shows every process, it stays as it was."""
        import re
        total = 4321
        for view, why in (("open", ""), ("hidden", "/proc hidepid=invisible"),
                          ("could not be read", "/proc's mount options: a hidepid this tool does not know")):
            seen = view == "open"
            others = {"accounts": 1 if seen else None, "by_program": {"sshd": 2} if seen else None, "view": view,
                      "why": why, "unread": 0}
            snap = planted(burning__processes=row({"total": total, "zombies": 0, "mine": [], "mine_more": 0,
                                                   "others": others}))
            texts = {size: "\n".join(draw(snap, size, 200)) for size in ("line", "compact", "full")}
            texts["page"] = "\n".join(page_texts(snap))
            printed = 0
            for where, text in texts.items():
                for ln in text.split("\n"):
                    for m in re.finditer(rf"\b{total}\b(.{{0,13}})", ln):
                        printed += 1
                        with self.subTest(view=view, where=where, line=ln):
                            if seen:
                                self.assertNotIn("you can see", m.group(1))
                                self.assertRegex(m.group(1), r"^ (processes|running)\b")
                            else:
                                self.assertTrue(m.group(1).startswith(" you can see"), ln)
            with self.subTest(view=view):
                self.assertGreaterEqual(printed, 3)  # compact, full and the page at least

    @marks.needs_node("the page's script")
    def test_G10_23_every_time_figure_the_band_draws_stays_true_after_it_is_drawn(self):
        """G10.23: a moment is shown as a clock time, never as an age measured at drawing, so what was drawn stays true
        while it stands: the machine's uptime, a program's oldest process, a session's time up and the crontab's read,
        in the band's own rows, every size under the terminal and on the page; drawn once, read later."""
        import re
        import time

        def clock(t, now):  # the words a person reads: hours and minutes, the day when it is not today
            lt, ln = time.localtime(t), time.localtime(now)
            hm = f"{lt.tm_hour % 12 or 12}:{lt.tm_min:02d} {'AM' if lt.tm_hour < 12 else 'PM'}"
            if (lt.tm_year, lt.tm_yday) == (ln.tm_year, ln.tm_yday):
                return hm
            return f"{('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')[lt.tm_wday]} {hm}"

        drawn_at = T0 + 2
        boot, cron, sess = T0 - (4 * 3600 + 2 * 60 + 7), T0 - 279.0, T0 - 250.0
        snap = planted(burning__jobs=row({"mine": [], "system": [], "others": 0, "crontab_at": cron}))
        groups = snap["panels"]["burning"]["processes"]["value"]["mine"]
        groups[0].update(count=1, oldest_s=190.5)
        groups[1].update(count=2, oldest_s=3 * 86400.0)
        machine = snap["panels"]["machine"]
        machine["uptime"]["value"] = T0 - boot
        snap["panels"]["agents"] = {"claude_code": row({"sessions": [{"name": "s1", "status": "idle", "started_at": sess}],
                                                        "counts": {"running": 1}, "answered_by": "the dashboard's own read"})}
        one, two = T0 - 190.5, T0 - 3 * 86400.0

        def texts_at(now):
            out = {"band": "\n".join(" · ".join(i[0] for i in r["items"]) for r in d.views(snap, now)["full"])}
            out.update({size: "\n".join(draw(snap, size, 200, now=now)) for size in ("line", "compact", "full")})
            said = getattr(d, "clock_said", lambda s_, n_: {})  # a build with no moment words: the page as it was
            served = dict(snap, clock=said(snap, now), page=d.page_rows(snap, now))
            out["page"] = "\n".join(page_texts(served))
            return out

        drawn = texts_at(drawn_at)
        for read_at in (drawn_at + 6, drawn_at + 59, drawn_at + 600):  # the clock moved between drawing and reading
            w = {k: clock(t, read_at) for k, t in (("boot", boot), ("cron", cron), ("sess", sess), ("one", one),
                                                     ("two", two))}
            want = {"band": [f"up since {w['boot']}", f"prog0 ×1", f"since {w['one']}", f"oldest since {w['two']}",
                             f"up since {w['sess']}", f"your crontab read at {w['cron']}"],
                    "line": [f"up since {w['boot']}"],
                    "page": [f"since {w['boot']}", w["one"], w["two"], f"up since {w['sess']}", f"read at {w['cron']}"]}
            want["compact"] = want["full"] = want["band"]
            for where, text in drawn.items():
                with self.subTest(where=where, read_at=read_at - drawn_at):
                    for words in want[where]:
                        self.assertIn(words, text)
                    self.assertNotRegex(text, r"\b(?:up|oldest|crontab read) \d+ ?[dhms]\b|before this snapshot")  # no age
        later = texts_at(drawn_at + 59)  # drawn again later, the moments' words are the same words
        for where in drawn:
            with self.subTest(where=where, drawn_again=59):
                for words in re.findall(r"(?:up since|oldest since|since|read at) [A-Z]?[a-z]{0,2} ?\d{1,2}:\d\d [AP]M",
                                        drawn[where]):
                    self.assertIn(words, later[where])

    def _clock_world(self, moment, drawn_at):
        """G10.23: a snapshot whose four moments are one moment, read 2 s before the draw: the band's own rows."""
        at = drawn_at - 2
        snap = planted(burning__jobs=row({"mine": [], "system": [], "others": 0, "crontab_at": moment}))
        snap["panels"]["machine"]["uptime"] = dict(row(at - moment), at=at)
        procs = snap["panels"]["burning"]["processes"]
        procs["at"] = at
        del procs["value"]["mine"][1:]
        procs["value"]["mine"][0].update(count=1, oldest_s=at - moment)
        snap["panels"]["agents"] = {"claude_code": row({"sessions": [{"name": "s1", "status": "idle", "started_at": moment}],
                                                        "counts": {"running": 1}, "answered_by": "the dashboard's own read"})}
        return snap

    @staticmethod
    def _band_moments(snap, now):
        """The four figures' clock words in the band's own rows drawn at now: {figure: words}."""
        import re
        text = "\n".join(" · ".join(i[0] for i in r["items"]) for r in d.views(snap, now)["full"])
        pat = r"((?:[A-Z][a-z]{2} )?\d{1,2}:\d\d [AP]M|[A-Z][a-z]{2} \d{1,2}(?:, \d{4})?)"
        out = {}
        for name, lead in (("machine", r"(?m)^up since "), ("program", r"prog0 ×1 · .*? · since "),
                           ("session", r"s1 · idle · up since "), ("crontab", r"your crontab read (?:at )?")):
            m = re.search(lead + pat, text)
            out[name] = m.group(1) if m else None
        return out

    @staticmethod
    def _names(words, moment, read_at):
        """Whether clock words read at read_at name moment's minute: a time alone is the latest such time, a weekday
        and a time the latest such day and time, a date that date (this year's, or the one it names)."""
        import datetime as dt
        import re
        r, m = dt.datetime.fromtimestamp(read_at), dt.datetime.fromtimestamp(moment).replace(second=0, microsecond=0)
        hm = re.fullmatch(r"(?:([A-Z][a-z]{2}) )?(\d{1,2}):(\d\d) ([AP]M)", words)
        if hm:
            day, h, mi, ap = hm.groups()
            h = int(h) % 12 + (12 if ap == "PM" else 0)
            c = r.replace(hour=h, minute=int(mi), second=0, microsecond=0)
            if day:
                c -= dt.timedelta(days=(c.weekday() - ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun").index(day)) % 7)
            while c > r:
                c -= dt.timedelta(days=7 if day else 1)
            return c == m
        md = re.fullmatch(r"([A-Z][a-z]{2}) (\d{1,2})(?:, (\d{4}))?", words)
        if md:
            mon = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec").index(md.group(1)) + 1
            c = dt.date(int(md.group(3) or r.year), mon, int(md.group(2)))
            if not md.group(3) and c > r.date():
                c = c.replace(year=c.year - 1)
            return c == m.date()
        return False

    def test_G10_23_a_time_drawn_before_midnight_stays_true_after_it(self):
        """G10.23, the window tried past its end: drawn at 11:59:30 PM for a moment at 3:17 PM that day, read at
        12:00:30 AM: the drawn "3:17 PM" still names the latest 3:17 PM, and drawn again then it is "<weekday> 3:17 PM"."""
        import time
        moment = time.mktime((2027, 1, 14, 15, 17, 0, 0, 0, -1))
        drawn_at = time.mktime((2027, 1, 14, 23, 59, 30, 0, 0, -1))
        read_at = drawn_at + 60
        snap = self._clock_world(moment, drawn_at)
        drawn, again = self._band_moments(snap, drawn_at), self._band_moments(snap, read_at)
        for figure in drawn:
            with self.subTest(figure=figure):
                self.assertEqual(drawn[figure], "3:17 PM")
                self.assertTrue(self._names(drawn[figure], moment, read_at), drawn[figure])  # read after midnight
                self.assertEqual(again[figure], "Thu 3:17 PM")  # drawn again: no longer today
                self.assertTrue(self._names(again[figure], moment, read_at), again[figure])

    def test_G10_23_a_weekday_drawn_at_the_six_day_edge_stays_true_after_it(self):
        """G10.23, the six-day edge: a moment 5 days 23 h 59 m before the draw is drawn with its weekday, and read
        2 minutes later those words still name it, unchanged."""
        import time
        drawn_at = time.mktime((2027, 1, 14, 15, 17, 0, 0, 0, -1))
        moment = drawn_at - (5 * 86400 + 23 * 3600 + 59 * 60)
        read_at = drawn_at + 120
        snap = self._clock_world(moment, drawn_at)
        drawn = self._band_moments(snap, drawn_at)
        for figure in drawn:
            with self.subTest(figure=figure):
                self.assertEqual(drawn[figure], "Fri 3:18 PM")
                self.assertTrue(self._names(drawn[figure], moment, read_at), drawn[figure])



class NoEmptyPanel(unittest.TestCase):
    @marks.needs_node("the page's script")
    def test_G9_9_a_stored_figure_is_drawn_in_the_same_digits_in_the_terminal_and_on_the_page(self):
        """G9.9: one stored value, one set of digits: a tie (a half) goes the same way in the terminal and on the page."""
        import re
        for cpu in (0.5, 1.5, 2.5, 3.5, 49.5):
            with self.subTest(cpu=cpu):
                snap = planted()
                snap["panels"] = {"burning": {"processes": snap["panels"]["burning"]["processes"]}}  # the harness has no meter
                g = snap["panels"]["burning"]["processes"]["value"]["mine"][0]
                g.update(program="tieprog", cpu_now=cpu, memory=2359296, long_with_no_terminal=0, left_by_starter=0)  # 2.25 MiB: a tie
                full = "\n".join(draw(snap, "full", 200))
                line = next(x for x in full.splitlines() if "tieprog" in x)
                tool_cpu = re.search(r"([0-9.]+)% CPU", line).group(1)
                tool_mem = re.search(r"([0-9.]+ [KMG]iB)", line).group(1)
                texts = page_texts(snap)
                i = texts.index("tieprog")
                self.assertEqual(texts[i + 2], tool_cpu + "%", (texts[i:i + 5], line))
                self.assertEqual(texts[i + 3], tool_mem, (texts[i:i + 5], line))

    @marks.needs_node("the page's script")
    def test_G1_3_a_panel_whose_rows_are_all_not_present_draws_no_line_in_any_size(self):
        """G1.3: no box is ever empty. For every panel, every row of it not present: the drawing in each size is the
        drawing of a snapshot with no panels at all, so nothing of that panel shows, not even its head."""
        rows = {"machine": planted()["panels"]["machine"], "heat": dict(planted()["panels"]["heat"], thermal=row(), macmon=row()),
                "burning": planted()["panels"]["burning"], "agents": {"claude_code": row()},
                "fuel": {"claude_code": row(), "account": row()}}
        empty = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {}}
        for size in ("compact", "full"):  # with no panel at all, only the title row
            self.assertEqual(len(draw(empty, size, 120)), 1, (size, draw(empty, size, 120)))
        for panel, names in rows.items():
            snap = dict(empty, panels={panel: {k: row(None, "not present", "nothing here") for k in names}})
            for size in ("line", "compact", "full"):
                with self.subTest(panel=panel, size=size):
                    self.assertEqual(draw(snap, size, 120), draw(empty, size, 120))
            with self.subTest(panel=panel, size="page"):  # the page's half: no card of that panel
                self.assertEqual(page_texts(snap), page_texts(empty))


def every_surface(snap, width=200):
    """The full and compact terminal views, the band's own full rows (what the mod draws) and the page, as texts."""
    out = {size: "\n".join(draw(snap, size, width)) for size in ("compact", "full")}
    out["band"] = "\n".join(i[0] for r in d.views(json.loads(json.dumps(snap)), T0 + 2)["full"] for i in r["items"])
    out["page"] = "\n".join(page_texts(snap))
    return out


class UnreadAndMac(unittest.TestCase):
    """Rows D185 to D187: what the README's reading found on 2026-12-22."""

    @marks.needs_node("the page's script")
    def test_G1_1_a_sensor_that_could_not_be_read_is_named_on_every_surface_beside_those_that_gave_a_value(self):
        unread = {"chip": "macmon", "label": "GPU average", "answer": "could not be read", "c": None}
        cpu = {"chip": "macmon", "label": "CPU average", "answer": "value", "c": 62.4}
        for temps in ([cpu, unread], [unread]):
            for where, text in every_surface(planted(heat__temperatures=row(temps),
                                                     heat__drives=row(None, "not present"))).items():
                with self.subTest(where=where, temps=len(temps)):
                    self.assertRegex(text, r"GPU average\s+could not be read")
                    self.assertNotIn("GPU average 0", text)
                    self.assertEqual("CPU average" in text, len(temps) == 2)
        drive = {"chip": "nvme", "label": "Composite", "answer": "could not be read", "c": None}
        many = [dict(unread, label=f"T{i}") for i in range(1, 7)]
        got = every_surface(planted(heat__temperatures=row([cpu] + many), heat__drives=row([drive])))
        for where, text in got.items():
            with self.subTest(where=where, many=True):
                if where == "compact":  # the short form names three and counts the rest: 6 sensors and 1 drive
                    self.assertEqual(sum(f"{n} could not be read" in text for n in ["T1", "T2", "T3"]), 3)
                    self.assertIn("4 more temperatures could not be read", text)
                else:
                    for n in [f"T{i}" for i in range(1, 7)] + ["Composite"]:
                        self.assertRegex(text, n + r"\s+could not be read")

    @marks.needs_node("the page's script")
    def test_G1_1_a_fan_and_a_zone_that_could_not_be_read_are_named_and_never_counted_as_standing_still(self):
        snap = planted(heat__fans=row([{"chip": "n", "label": "fan 1", "answer": "value", "rpm": 900.0, "share": None},
                                       {"chip": "n", "label": "fan 2", "answer": "could not be read", "rpm": None},
                                       {"chip": "n", "label": "fan 3", "answer": "not present", "rpm": None}]),
                       heat__zones=row([{"zone": "acpitz", "answer": "could not be read", "c": None, "trips": []}]))
        got = every_surface(snap)
        for where in ("full", "band", "page"):
            self.assertRegex(got[where], r"fan 2\s+could not be read", where)
        for where in ("full", "band", "page"):
            self.assertRegex(got[where], r"acpitz\s+could not be read", where)
        for where in ("compact", "full", "band"):
            self.assertIn("1 of 1 fan turning", got[where], where)
            self.assertIn("1 fan could not be read", got[where], where)

    @marks.needs_node("the page's script")
    def test_G4_2_the_page_shows_the_thermal_zones_and_on_windows_they_are_its_heat(self):
        zones = [{"zone": "acpitz", "answer": "value", "c": 27.8, "trips": [{"type": "critical", "c": 110.0}]},
                 {"zone": "bare", "answer": "value", "c": 31.0, "trips": []}]
        text = " ".join(page_texts(planted(heat__zones=row(zones))))
        self.assertIn("acpitz 28 C critical at 110 C", text)  # the terminal's own words
        self.assertIn("bare 31 C", text)

        class Windows:  # what Windows' own counters gave on a test laptop's form: one zone read, one that gave nothing
            def counters(self, _):
                return {d.WIN_ZONES_HP: [("\\_TZ.TZ00", 3011.0), ("\\_TZ.TZ01", 0.0)], d.WIN_ZONES_K: []}
        with unittest.mock.patch.object(d, "_win", Windows):
            heat = d.win_heat().as_dict()
        got = every_surface(planted(heat__temperatures=heat, heat__zones=row(None, "not present"),
                                    heat__drives=row(None, "not present"), heat__fans=row(None, "not present")))
        for where, text in got.items():
            with self.subTest(where=where):
                self.assertRegex(text, r"thermal zone TZ00\s+28 C ok")
                self.assertRegex(text, r"thermal zone TZ01\s+could not be read")

    @marks.needs_node("the page's script")
    def test_G3_8_the_page_says_a_battery_is_charging_from_the_field_the_readers_write(self):
        for status, says in (("Charging", True), ("Discharging", False), ("Not charging", False), ("Full", False), (None, False)):
            snap = planted(machine__power=row({"batteries": [{"name": "BAT0", "percent": 81, "status": status, "health": None,
                                                              "cycles": None}], "mains": True}))
            got = every_surface(snap)
            for where in ("full", "band", "page"):
                with self.subTest(status=status, where=where):
                    self.assertIn("81%", got[where])
                    self.assertEqual("charging" in got[where], says)
        text = "\n".join(page_texts(planted(machine__power=row({"batteries": [{"name": "BAT0", "percent": None,
                                                                              "status": "Charging"}], "mains": None}))))
        self.assertNotIn("null", text)

    @marks.needs_node("the page's script")
    def test_G3_11_on_a_mac_the_page_shows_the_pressure_word_the_other_volumes_and_the_thermal_state(self):
        mac = dict(machine__pressure=row({"level": "warning"}),
                   machine__filesystems=row([{"mount": "/", "type": "apfs", "answer": "value", "size": 228 * GiB, "free": 27 * GiB},
                                             {"mount": None, "type": "exfat", "answer": "value", "measured": False},
                                             {"mount": None, "type": "smbfs", "answer": "value", "network": True, "measured": False}]),
                   heat__throttling=row(None, "not present"))
        for thermal, words in ((row({}), ["no thermal warning recorded"]),
                               (row({"thermal_level": 0, "performance_level": 0}), ["thermal warning level 0"]),
                               (row({"thermal_level": 2, "performance_level": 1, "speed_limit": 70}),
                                ["thermal warning level 2", "performance warning level 1", "CPU speed limited to 70%"]),
                               (row(None, "could not be read", "pmset: exit 1"), ["could not be read"])):
            got = every_surface(planted(heat__thermal=thermal, **mac))
            for where in ("full", "band", "page"):
                with self.subTest(where=where, thermal=thermal["value"]):
                    for w in ["pressure warning", "a volume of type exfat, not measured",
                              "a network share of type smbfs, not measured"] + words:
                        self.assertIn(w, got[where])
                    self.assertNotIn("null", got[where])
                    self.assertNotIn("performance warning level 0", got[where])
        for here, times in ((row({"here": False}), 1), (row({"here": True}), 0), (row(None, "could not be read", "macmon: PermissionError"), 0)):
            got = every_surface(planted(heat__thermal=row({}), heat__macmon=here, **mac))
            for where in ("full", "page"):  # one line that names macmon as the person's own choice, only where the Mac has none
                with self.subTest(where=where, macmon=here["value"]):
                    self.assertEqual([got[where].count(w) for w in d.MACMON_ITEMS], [times] * 2, got[where])


def page_texts(snap):
    """The page's own script run on the served form of this snapshot (node, as the page test runs it): its texts."""
    import json
    import subprocess
    import tempfile
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "page", "index.html"), encoding="utf-8") as f:
        html = f.read()
    folder = tempfile.mkdtemp()
    script, path = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
    with open(script, "w", encoding="utf-8") as f:
        f.write(html.split("<script>", 1)[1].split("</script>", 1)[0])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d.served_snapshot(snap), f)
    r = subprocess.run([marks.node("the page's script"), os.path.join(here, "js", "page_harness.js"), script, json.dumps(["ok"]), path],
                       capture_output=True, text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["texts"]


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
