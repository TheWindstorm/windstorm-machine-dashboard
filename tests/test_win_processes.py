"""G15.1 (D75), slice two: what is running on Windows, from the tool's one Windows layer (d.WIN), grouped by program
name as on Linux and a Mac. A process is read by its program name (Windows' own image name, never a path), its start,
its CPU time and its working set, and nothing more: never its command line, its environment or its memory (the
maintainer's ruling of 2026-12-04). Whose a process is reads in three answers: this account's, another account's, or
could not be read. collect then runs whole on Windows; the reads not built for Windows yet say so.

Windows' answers come through a stand-in for the layer; what a real Windows answers is held in the Windows job."""
import errno
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402
from test_state_windows import ME, Msvcrt  # noqa: E402
from test_win_machine import Machine  # noqa: E402
import windows_state_real as real_check  # noqa: E402  the Windows job's own check, held here to the tool's answers

T0 = 1_800_000_000.0
MiB = 1 << 20
MARK = "MARK-of-a-command-line-7f3a"
EPOCH = 11644473600  # seconds from 1601 (Windows' FILETIME) to 1970


def ft(unix):
    return int((unix + EPOCH) * 10_000_000)


def proc(pid, name, started, cpu_s, ws):
    """One entry as the layer gives it; the extra fields a careless reader could reach carry the mark."""
    return {"pid": pid, "name": name, "created": ft(started), "cpu": int(cpu_s * 10_000_000), "memory": ws,
            "command_line": f"{name} --token {MARK}", "image_path": f"C:\\Users\\x\\{MARK}\\{name}"}


PROCS = [proc(0, "", T0 - 9999, 5000, 0),                       # the idle count, not a process
         proc(4, "System", T0 - 9999, 50, 1 * MiB),              # its account could not be read
         proc(100, "python.exe", T0 - 3600, 36, 50 * MiB),
         proc(101, "python.exe", T0 - 100, 1, 10 * MiB),
         proc(200, "Code.exe", T0 - 90000, 900, 300 * MiB),
         proc(300, "svchost.exe", T0 - 9999, 3, 5 * MiB),
         proc(301, "svchost.exe", T0 - 9999, 3, 5 * MiB),
         proc(400, "gone.exe", T0 - 10, 0, 1 * MiB)]             # ended between the list and its account's read
ACCOUNTS = {4: PermissionError(errno.EACCES, "Access is denied"), 100: ME, 101: ME, 200: ME,
            300: "S-1-5-18", 301: "S-1-5-19", 400: ProcessLookupError(400)}


class World(Machine):
    """The layer as a Windows machine answers it: the machine's counts (slice one), the token, a path's owner, and
    the process list with each process's account. Every name asked of it is kept."""

    def __init__(self, procs=None, accounts=None, **over):
        super().__init__(**over)
        self.procs = PROCS if procs is None else procs
        self.accounts = dict(ACCOUNTS if accounts is None else accounts)
        self.asked = []

    def __getattribute__(self, name):
        if not name.startswith("_") and name not in ("a", "procs", "accounts", "asked"):
            object.__getattribute__(self, "asked").append(name)
        return object.__getattribute__(self, name)

    def token(self):
        return ME, ME

    def counters(self, paths, wait_s=0.0):
        return {}  # a machine whose Windows keeps no thermal zone (the Heat panel's own tests are test_win_heat.py)

    def owner(self, path):
        return ME

    def process_list(self):
        if isinstance(self.procs, BaseException):
            raise self.procs
        return [dict(p) for p in self.procs]

    def tcp_listeners(self):
        return []

    def task_definitions(self):
        return []

    def profile(self):
        if self.__dict__.get("home") is None:
            raise FileNotFoundError("no profile folder was planted")
        return self.__dict__["home"]

    def account(self, pid):
        got = self.accounts.get(pid, ProcessLookupError(pid))
        if isinstance(got, BaseException):
            raise got
        return got


class Processes(unittest.TestCase):
    def read(self, world, before=None, seconds=None, now=T0):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world):
            return d.win_processes(now, before, seconds)

    def test_G15_1_processes_group_by_program_name_and_whose_reads_in_three_answers(self):
        a, ticks = self.read(World())
        self.assertEqual(a.kind, d.VALUE)
        v = a.value
        self.assertEqual(v["total"], 6)  # the idle count is no process; one that ended is not counted
        self.assertIsNone(v["zombies"])  # Windows keeps no defunct processes: not a count of nought
        self.assertEqual([(g["program"], g["count"], g["memory"], g["oldest_s"], g["cpu_since_start"])
                          for g in v["mine"]],
                         [("python.exe", 2, 60 * MiB, 3600.0, 2.0), ("Code.exe", 1, 300 * MiB, 90000.0, 1.0)])
        for g in v["mine"]:  # not read on Windows: no terminal, no starter: said by None, never by 0
            for k in ("with_terminal", "long_with_no_terminal", "started_by", "left_by_starter"):
                self.assertIsNone(g[k], (g["program"], k))
            self.assertIsNone(g["cpu_now"])
        self.assertEqual(v["others"], {"accounts": 2, "by_program": {"svchost.exe": 2, "System": 1}, "account_unread": 1})
        self.assertEqual(sorted(ticks), [f"100:{ft(T0 - 3600)}", f"101:{ft(T0 - 100)}", f"200:{ft(T0 - 90000)}"])
        self.assertIn("two readings", a.why)

    def test_G15_1_the_windows_jobs_own_check_reads_the_process_parts(self):
        a, ticks = self.read(World())
        self.assertEqual(real_check.processes_said(a.value, len(ticks)),
                         "processes: 6 running; yours in 2 programs, the first ['python.exe', 'Code.exe']; 2 other "
                         "accounts; 1 whose account could not be read; 3 kept for CPU now")

    def test_G15_1_cpu_now_from_two_readings_of_the_same_process(self):
        _, before = self.read(World())
        later = [dict(p) for p in PROCS]
        later[2] = proc(100, "python.exe", T0 - 3600, 39, 50 * MiB)  # 3 s more over 4 s
        a, _ = self.read(World(procs=later), before=before, seconds=4.0, now=T0 + 4)
        self.assertEqual({g["program"]: g["cpu_now"] for g in a.value["mine"]}, {"python.exe": 75.0, "Code.exe": 0.0})
        self.assertEqual(a.why, "")

    def test_G15_1_a_process_is_read_by_its_name_and_times_never_its_command_line(self):
        world = World()
        a, ticks = self.read(world)
        self.assertNotIn(MARK, json.dumps(a.as_dict()) + json.dumps(ticks))
        self.assertNotIn("\\", json.dumps(a.value["mine"]))  # no path of a process
        self.assertEqual(set(world.asked), {"token", "process_list", "account"})

    def test_G15_1_the_windows_layer_names_no_call_that_reads_a_processs_command_line_or_memory(self):
        with open(d.__file__, encoding="utf-8") as f:
            src = f.read()
        start = src.index("\nclass _Win:")
        layer = src[start:re.compile(r"\n(?:def |class )").search(src, start + 1).start()]
        self.assertIn("def process_list", layer)
        for bad in ("ReadProcessMemory", "NtQueryInformationProcess", "PROCESS_VM_READ", "CommandLine", "commandline",
                    "Win32_Process", "wmic", "Peb", "GetProcessMemoryInfo", "EnumProcessModules"):
            self.assertNotIn(bad.lower(), layer.lower(), bad)
        masks = re.findall(r"OpenProcess\(\s*([^,]+),", layer)
        self.assertTrue(masks)
        self.assertEqual(set(masks), {"0x1000"})  # PROCESS_QUERY_LIMITED_INFORMATION alone

    def test_G15_1_a_list_that_fails_is_could_not_be_read_and_none_listed_is_too(self):
        self.assertEqual(self.read(World(procs=PermissionError(errno.EACCES, "x")))[0].kind, d.UNREADABLE)
        a, ticks = self.read(World(procs=[PROCS[0]]))
        self.assertEqual((a.kind, ticks), (d.UNREADABLE, {}))


class Burning(unittest.TestCase):
    def test_G15_1_the_band_and_the_page_say_how_many_processes_had_an_account_that_could_not_be_read(self):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", World()):
            a, _ = d.win_processes(T0, None, None)
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {"burning": {"processes": a.as_dict()}}}
        for size in ("compact", "full"):
            drawn = "\n".join(d.draw(snap, size, 200, now=T0))
            self.assertIn("1 process whose account could not be read", drawn, size)
            self.assertIn("2 processes of 2 other accounts", drawn, size)  # the two read; the unread said apart
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            page = f.read()
        self.assertIn("whose account could not be read", page)


class Collect(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.local = os.path.join(self.top, "AppData", "Local")
        os.makedirs(self.local)
        self.folder = os.path.join(self.local, d.NAME)

    def whole_run(self):
        """One whole run of the collector in Windows' planted world: the snapshot it wrote."""
        def no_uid():
            raise AttributeError("module 'os' has no attribute 'getuid'")  # as on Windows (seen on a laptop)
        world = World()
        world.__dict__["home"] = self.top  # the profile folder: no Claude Code file in it
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world), \
                mock.patch.object(d, "_msvcrt", lambda: Msvcrt()), mock.patch("os.getuid", no_uid, create=True), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": self.local}):
            word = d.collect(root=self.top, folder=self.folder, now=T0, path="")
        self.assertEqual(word, "written")
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_G15_1_collect_runs_whole_on_windows_and_the_reads_not_built_yet_say_so(self):
        snap = self.whole_run()
        burning = snap["panels"]["burning"]
        self.assertEqual(burning["processes"]["answer"], d.VALUE)
        self.assertEqual(burning["processes"]["value"]["mine"][0]["program"], "python.exe")
        self.assertEqual(burning["listening"]["answer"], d.VALUE)  # read on Windows since slice two's listening
        self.assertEqual(burning["jobs"]["answer"], d.VALUE)  # and the scheduled tasks since slice two's jobs
        for row in (snap["panels"]["fuel"]["claude_code"], snap["panels"]["fuel"]["account"]):
            # read on Windows since slice two's usage and account: the planted profile holds no Claude Code file
            self.assertEqual(row["answer"], d.NOT_PRESENT, row)
            self.assertNotIn("not read on Windows by this build yet", row["why"])
        row = snap["panels"]["agents"]["claude_code"]  # read on Windows since slice two's agents: none running
        self.assertEqual((row["answer"], row["value"]["counts"]["running"]), (d.VALUE, 0), row)
        self.assertNotIn("not read on Windows by this build yet", json.dumps(snap["panels"]["agents"]))
        for k in ("temperatures", "drives", "zones", "fans"):  # no Linux read of heat runs on Windows
            row = snap["panels"]["heat"][k]
            self.assertEqual(row["answer"], d.NOT_PRESENT, k)
            self.assertNotIn("not read on Windows by this build yet", row["why"], k)  # read since the heat slice
        self.assertIn("no thermal zone", snap["panels"]["heat"]["temperatures"]["why"])
        self.assertNotIn(MARK, json.dumps(snap))


if __name__ == "__main__":
    import finish
    finish.main()
