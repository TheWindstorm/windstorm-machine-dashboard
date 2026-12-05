"""G5: what is running, grouped by program name, on a planted /proc; and what is never opened to say it."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run here says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
ME = 4242
OTHER = ME + 1
PLANTED = {"platform": "linux", "uid": ME}
MARK = "PLANTED-SECRET-4Z9"
HZ = 100
UPTIME = 100000.0

OPENED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("open", "os.listdir", "os.scandir"):
        OPENED.append(str(args[0]))


sys.addaudithook(_hook)


def planted_units():
    """The planted Linux machine's clock tick and page size. The collector asks os.sysconf for them, which
    Windows' Python does not have (seen on GitHub's Windows runner: the processes read "could not be read");
    here they are the planted machine's own, on every system."""
    return mock.patch.object(os, "sysconf", {"SC_CLK_TCK": HZ, "SC_PAGE_SIZE": 4096}.__getitem__, create=True)


class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.put("/proc/uptime", f"{UPTIME} 1.0\n")
        del OPENED[:]

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def proc(self, pid, comm, uid, state="S", ppid=50, tty=0, utime=0, stime=0, age=1000.0, rss_pages=256,
             cgroup="0::/user.slice/user-1.slice/user@1.service/app.slice/x.scope\n", exe=None):
        start = int((UPTIME - age) * HZ)
        self.put(f"/proc/{pid}/status", f"Name:\t{comm}\nUmask:\t0022\nState:\t{state}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
        rest = [state, ppid, 0, 0, tty, 0, 0, 0, 0, 0, 0, utime, stime, 0, 0, 20, 0, 1, 0, start, 1000, rss_pages]
        self.put(f"/proc/{pid}/stat", f"{pid} ({comm}) " + " ".join(str(x) for x in rest) + f" {MARK}\n")
        self.put(f"/proc/{pid}/cgroup", cgroup + f"# {MARK}\n")
        self.put(f"/proc/{pid}/cmdline", f"{comm}\0--token\0{MARK}\0")
        self.put(f"/proc/{pid}/environ", f"SECRET={MARK}\0")
        os.makedirs(os.path.join(self.root, f"proc/{pid}/fd"), exist_ok=True)
        if exe:
            marks.link(f"/opt/{exe}", os.path.join(self.root, f"proc/{pid}/exe"))
        return f"{pid}:{start}"

    def read(self, before=None, seconds=None):
        WATCH[0] = True
        try:
            return d.read_processes(self.root, ME, before, seconds, hz=HZ, page=4096)
        finally:
            WATCH[0] = False


class Programs(Planted):
    def test_G5_1_a_program_is_named_by_its_short_name(self):
        self.proc(10, "claude", ME, exe="2.1.332")  # a program file named by its version never names it
        self.proc(11, "gnome-shell-cal", ME, exe="gnome-shell-calendar-server")  # cut at 15 bytes: the file's name
        self.proc(12, "verylongprogram", ME, exe="2.1.332")  # cut, but the file's name is not its name lengthened
        a, _ = self.read()
        self.assertEqual(sorted(g["program"] for g in a.value["mine"]),
                         ["claude", "gnome-shell-calendar-server", "verylongprogram"])

    def test_G5_4_programs_grouped_with_their_cpu_memory_age_and_terminal(self):
        k1 = self.proc(100, "python3", ME, tty=34816, utime=600, stime=100, age=1000.0, rss_pages=1000)
        self.proc(101, "python3", ME, utime=0, stime=0, age=50.0, rss_pages=500)
        self.proc(102, "bash", ME, tty=34817, age=10.0)
        a, ticks = self.read()
        self.assertEqual(a.why, "CPU now needs two readings at least three seconds apart")
        py = [g for g in a.value["mine"] if g["program"] == "python3"][0]
        self.assertEqual((py["count"], py["memory"], py["oldest_s"], py["with_terminal"], py["cpu_now"]),
                         (2, 1500 * 4096, 1000.0, 1, None))
        self.assertEqual(py["cpu_since_start"], 0.7)  # 7 s of CPU in 1000 s
        self.assertEqual(ticks[k1], [700])
        b, _ = self.read(before={k1: [600]}, seconds=4.0)  # 1 s of CPU in 4 s: 25% of one core
        py = [g for g in b.value["mine"] if g["program"] == "python3"][0]
        self.assertEqual(py["cpu_now"], 25.0)
        self.assertEqual(b.value["mine"][0]["program"], "python3")  # the busiest first
        c, _ = self.read(before={k1: [600]}, seconds=1.0)  # readings too close: no CPU now at all
        self.assertIsNone([g for g in c.value["mine"] if g["program"] == "python3"][0]["cpu_now"])

    def test_G5_4_running_where_you_cannot_see_it_is_facts_with_their_numbers(self):
        self.proc(500, "worker", ME, ppid=1, age=2 * 86400.0, cgroup="0::/user.slice/user-1.slice/session-3.scope\n")
        self.proc(501, "nginx", ME, ppid=1, age=3 * 86400.0, cgroup="0::/system.slice/nginx.service\n")
        self.proc(502, "defunct", ME, state="Z")
        a, _ = self.read()
        g = {x["program"]: x for x in a.value["mine"]}
        self.assertEqual((g["worker"]["long_with_no_terminal"], g["worker"]["left_by_starter"]), (1, 1))
        self.assertEqual((g["nginx"]["long_with_no_terminal"], g["nginx"]["left_by_starter"]), (1, 0))  # a service's parent is the init system
        self.assertEqual(g["nginx"]["started_by"], {"service": 1})
        self.assertEqual(a.value["zombies"], 1)
        text = json.dumps(a.as_dict())
        for word in ("rogue", "orphan", "suspicious", "stuck", "leak", "malware"):
            self.assertNotIn(word, text.lower())

    def test_G5_5_who_started_it_from_its_control_group(self):
        cases = {
            "0::/system.slice/ssh.service": "service",
            "0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-gnome-firefox-1234.scope": "app",
            "0::/user.slice/user-1000.slice/user@1000.service/session.slice/org.gnome.Shell@x11.service": "login session",
            "0::/user.slice/user-1000.slice/user@1000.service/background.slice/tracker.service": "your services",
            "0::/user.slice/user-1000.slice/session-4.scope": "login session",
            "0::/system.slice/docker-0123abcd.scope": "container",
            "0::/machine.slice/machine-qemu\\x2d1\\x2dvm.scope": "virtual machine",
            "12:cpu:/old\n": "other",
            "0::/": "other",
        }
        for text, want in cases.items():
            self.assertEqual(d.started_by(text), want, text)


class NeverRead(Planted):
    def test_G5_6_another_accounts_processes_are_counted_by_name_and_nothing_else_is_read(self):
        self.proc(900, "sshd", OTHER, exe="sshd")
        self.proc(901, "sshd", OTHER)
        self.proc(902, "postgres", OTHER + 1)
        self.proc(100, "python3", ME)
        a, ticks = self.read()
        self.assertEqual(a.value["others"], {"accounts": 2, "by_program": {"sshd": 2, "postgres": 1}})
        self.assertEqual(a.value["total"], 4)
        self.assertEqual([g["program"] for g in a.value["mine"]], ["python3"])
        self.assertEqual([k.split(":")[0] for k in ticks], ["100"])
        for pid in ("900", "901", "902"):
            opened = [p for p in OPENED if f"/proc/{pid}/" in p.replace(os.sep, "/")]  # in this comparison alone
            self.assertEqual([os.path.basename(p) for p in opened], ["status"], pid)

    def test_G5_7_no_command_line_environment_or_open_file_is_ever_opened(self):
        self.proc(100, "python3", ME, exe="python3")
        self.proc(900, "sshd", OTHER)
        a, ticks = self.read()
        for p in OPENED:
            self.assertNotRegex(p, r"/(cmdline|environ|fd|fdinfo|maps|smaps|cwd|root|mem|io)(/|$)", p)
        self.assertNotIn(MARK, json.dumps(a.as_dict()) + json.dumps(ticks))


class Collector(Planted):
    def test_G5_4_the_collector_keeps_ticks_and_says_cpu_now_on_the_next_run(self):
        state = tempfile.mkdtemp()
        self.proc(os.getpid(), "python3", ME)  # a pid number only: the planted root is what is read
        with planted_units():
            self.assertEqual(d.collect(self.root, state, now=1_800_000_000.0, path="", **PLANTED), "written")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            burning = json.load(f)["panels"]["burning"]
        self.assertEqual(burning["processes"]["value"]["mine"][0]["program"], "python3")
        with open(os.path.join(state, "counters.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)["procs"]), 1)
        with planted_units():
            self.assertEqual(d.collect(self.root, state, now=1_800_000_004.0, path="", force=True, **PLANTED),
                             "written")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["panels"]["burning"]["processes"]["value"]["mine"][0]["cpu_now"], 0.0)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
