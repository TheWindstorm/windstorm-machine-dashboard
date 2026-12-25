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
        self.mount("rw,relatime")  # W1: /proc as a stock machine mounts it, other accounts open to this one
        del OPENED[:]

    def mount(self, *opts):
        """W1: /proc/self/mountinfo with one proc line at /proc for each of `opts` (super options), in order."""
        lines = ["25 1 259:2 / / rw,relatime shared:1 - ext4 /dev/root rw"]
        lines += [f"{22 + i} 25 0:{21 + i} / /proc rw,nosuid,nodev,noexec,relatime shared:{12 + i} - proc proc {o}"
                  for i, o in enumerate(opts)]
        self.put("/proc/self/mountinfo", "\n".join(lines) + "\n")

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:  # as a kernel writes it, on Windows too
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

    def read(self, before=None, seconds=None, home=None):
        WATCH[0] = True
        try:
            return d.read_processes(self.root, ME, before, seconds, hz=HZ, page=4096, home=home)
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

    def test_G5_1_claude_codes_own_program_started_by_its_file_is_shown_by_its_name_and_no_other_is(self):
        """D197: started by its file's path, the system's short name on Linux is the file's, which is a version number."""
        home = "/home/" + MARK
        own = f"{home}/.local/share/claude/versions/"
        for pid, comm, uid, at in ((20, "claude", ME, own + "2.1.356"), (21, "2.1.356", ME, own + "2.1.356"),
                                   (22, "2.1.340", ME, own + "2.1.340 (deleted)"), (23, "1.2.3", ME, "/opt/other/1.2.3"),
                                   (24, "4.5.6", ME, None), (25, "7.8.9", ME, own + "2.1.356"),
                                   (26, "worker", ME, own + "worker"), (27, "2.1.356", OTHER, own + "2.1.356")):
            self.proc(pid, comm, uid)
            if at:
                marks.link(at, os.path.join(self.root, f"proc/{pid}/exe"))
        a, ticks = self.read(home=home)
        # under one name: started either way, and a version its updater has taken away since; as they are: another
        # program of that form, one whose link was not read, and one whose file is another version's
        self.assertEqual({g["program"]: g["count"] for g in a.value["mine"]},
                         {"claude": 3, "1.2.3": 1, "4.5.6": 1, "7.8.9": 1, "worker": 1})
        self.assertEqual(a.value["others"]["by_program"], {"2.1.356": 1})  # another account's is not looked at
        self.assertNotIn(MARK, repr(a.value) + repr(ticks))  # no path kept
        a, _ = self.read()
        self.assertEqual({g["program"]: g["count"] for g in a.value["mine"]}["claude"], 1)  # no home: nothing claimed

    @marks.unix_only("a program's path is looked at on Linux and on a Mac alone, and Windows may refuse to follow a made link",
                     "a process named by a version number; on Windows Claude Code's own program is claude.exe")
    def test_G5_1_claude_codes_own_program_is_known_where_its_folder_is_a_link_to_another(self):
        """D197: the system gives the file's real path; a ~/.local kept on another disk is a link."""
        base = os.path.realpath(tempfile.mkdtemp())
        home, disk = os.path.join(base, "home"), os.path.join(base, "disk")
        os.makedirs(home), os.makedirs(os.path.join(disk, "share", "claude", "versions"))
        marks.link(disk, os.path.join(home, ".local"))
        real = os.path.join(disk, "share", "claude", "versions", "2.1.356")
        self.assertEqual(d._shown_name("2.1.356", 5, home, lambda pid: real), "claude")
        self.assertEqual(d._shown_name("2.1.356", 5, home, lambda pid: real + "0"), "2.1.356")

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
        self.assertEqual({k: a.value["others"][k] for k in ("accounts", "by_program", "view", "unread")},
                         {"accounts": 2, "by_program": {"sshd": 2, "postgres": 1}, "view": "open", "unread": 0})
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


class _Refusing:
    """W1: open() for the reads, refusing the files whose path ends in a given /proc path with the error given."""

    def __init__(self, errors):
        self.errors = errors

    def __call__(self, path, mode="r", *a, **k):
        for end, err in self.errors.items():
            if str(path).replace(os.sep, "/").endswith(end):
                raise err
        if mode == "rb":
            return open(path, "rb", *a, **k)
        return open(path, mode, *a, encoding=k.pop("encoding"), **k)  # a text open with no encoding named fails here


class HiddenWorlds(Planted):
    """W1: /proc can hide other accounts' processes with no error; hidden is could not be read, never none."""

    def others(self, ids=(ME, {ME})):
        real = d._ids
        d._ids = lambda: ids
        try:
            a, _ = self.read()
        finally:
            d._ids = real
        self.assertEqual(a.kind, d.VALUE, a.why)
        return a.value

    def test_G5_13_each_hidepid_value_is_read_from_the_proc_line_of_mountinfo(self):
        self.proc(100, "python3", ME)
        self.proc(900, "sshd", OTHER)
        for opts, view in (("rw", "open"), ("rw,hidepid=0", "open"), ("rw,hidepid=off", "open"),
                           ("rw,hidepid=1", "hidden"), ("rw,hidepid=noaccess", "hidden"),
                           ("rw,hidepid=2", "hidden"), ("rw,hidepid=invisible,gid=4444", "hidden"),
                           ("rw,hidepid=4", "hidden"), ("rw,hidepid=ptraceable", "hidden"),
                           ("rw,hidepid=7", "could not be read"), ("rw,hidepid=", "could not be read")):
            with self.subTest(opts=opts):
                self.mount(opts)
                o = self.others()["others"]
                self.assertEqual(o["view"], view, o)
                if view == "open":
                    self.assertEqual((o["accounts"], o["by_program"]), (1, {"sshd": 1}))
                else:
                    self.assertEqual((o["accounts"], o["by_program"]), (None, None))  # never a 0, never none
                    self.assertTrue(o["why"], o)

    def test_G5_13_a_member_of_the_gid_group_and_root_see_every_process(self):
        self.proc(900, "sshd", OTHER)
        self.mount("rw,hidepid=invisible,gid=4444")
        self.assertEqual(self.others((ME, {ME, 4444}))["others"]["view"], "open")
        self.assertEqual(self.others((0, {0}))["others"]["view"], "open")
        self.assertEqual(self.others((ME, {ME}))["others"]["view"], "hidden")

    def test_G5_13_where_proc_is_mounted_twice_the_last_line_decides(self):
        self.proc(900, "sshd", OTHER)
        self.mount("rw,hidepid=invisible", "rw")
        self.assertEqual(self.others()["others"]["view"], "open")
        self.mount("rw", "rw,hidepid=invisible")
        self.assertEqual(self.others()["others"]["view"], "hidden")

    def test_G5_13_mount_options_not_read_are_could_not_be_read(self):
        self.proc(900, "sshd", OTHER)
        os.unlink(os.path.join(self.root, "proc/self/mountinfo"))
        o = self.others()["others"]
        self.assertEqual((o["view"], o["accounts"], o["by_program"]), ("could not be read", None, None))
        self.put("/proc/self/mountinfo", "25 1 259:2 / / rw,relatime shared:1 - ext4 /dev/root rw\n")  # no /proc line
        self.assertEqual(self.others()["others"]["view"], "could not be read")
        self.put("/proc/self/mountinfo", "22 25 0:21 / /proc rw shared:12 - tmpfs none rw\n")  # /proc, not of type proc
        self.assertEqual(self.others()["others"]["view"], "could not be read")
        self.mount("rw")
        d.open = _Refusing({"/proc/self/mountinfo": PermissionError(13, "refused")})
        try:
            self.assertEqual(self.others()["others"]["view"], "could not be read")
        finally:
            del d.open

    def test_G5_13_ended_and_refused_are_told_by_the_error_never_by_the_read_failing(self):
        self.proc(100, "python3", ME)
        self.proc(900, "sshd", OTHER)
        for pid in (901, 902, 903, 904):
            self.proc(pid, "sshd", OTHER)
        os.unlink(os.path.join(self.root, "proc/901/status"))  # ended: no such file
        d.open = _Refusing({"/proc/902/status": ProcessLookupError(3, "no such process"),  # ended: ESRCH
                            "/proc/903/status": PermissionError(13, "refused"),  # refused: could not be read
                            "/proc/904/status": OSError(5, "input/output error")})  # any other error: not read  # any other error: could not be read
        try:
            v = self.others()
        finally:
            del d.open
        o = v["others"]
        self.assertEqual((o["accounts"], o["by_program"], o["unread"]), (1, {"sshd": 1}, 2))
        self.assertEqual(v["total"], 4)  # 100, 900 and the two not read; the two that ended are not counted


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
