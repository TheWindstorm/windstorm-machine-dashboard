"""G3.11 to G3.17 and G4.5: the Machine and Heat panels' reads on a Mac, each from a stand-in program of the test's own, planted at its
fixed path under a temporary root (G1.6). No test here starts a program of the machine it runs on."""
import ast
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
marks.whole_file(marks.unix_only("the Mac's readers ask sysctl and Apple's own programs, stood in here by POSIX shell "
                                  "scripts; Windows has readers of its own", "the Mac's readers",
                                  windows_twin="test_G15_1_uptime_cpu_and_memory_from_windows_own_counts"))

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "dashboard.py")
T0 = 1_800_000_000.0
# The paths and lists the tool asks on a Mac, written out here a second time: a change to one is a change here too.
PINNED_MAC = {
    "sysctl": ("/usr/sbin/sysctl", ("hw.model", "hw.memsize", "hw.logicalcpu", "machdep.cpu.brand_string",
                                    "kern.osrelease", "kern.boottime", "kern.hv_vmm_present", "vm.loadavg",
                                    "vm.swapusage", "kern.memorystatus_vm_pressure_level")),
    "perflevels": ("/usr/sbin/sysctl", ("hw.nperflevels", "hw.perflevel0.logicalcpu", "hw.perflevel1.logicalcpu",
                                        "hw.perflevel0.name", "hw.perflevel1.name")),
    "perflevel2": ("/usr/sbin/sysctl", ("hw.perflevel2.logicalcpu", "hw.perflevel2.name")),
    "sw_vers": ("/usr/bin/sw_vers", ()),
    "vm_stat": ("/usr/bin/vm_stat", ()),
    "mount": ("/sbin/mount", ()),
    "netstat": ("/usr/sbin/netstat", ("-ibn",)),
    "pmset": ("/usr/bin/pmset", ("-g", "batt")),
    "iostat": ("/usr/sbin/iostat", ("-n", "0", "-c", "2", "-w", "1")),
    "therm": ("/usr/bin/pmset", ("-g", "therm")),
    "ps": ("/bin/ps", ("-A", "-o", "pid=,ppid=,uid=,tty=,stat=,time=,etime=,rss=,ucomm=")),
    "lsof": ("/usr/sbin/lsof", ("-nP", "-a", "-u", "{uid}", "-iTCP", "-sTCP:LISTEN", "-F", "n")),
    "macmon": ("/opt/homebrew/bin/macmon", ("pipe", "-s", "1", "-i", "1000")),
}
PINNED_MACMON_PLACES = ("/opt/homebrew/bin/macmon", "/usr/local/bin/macmon", "/opt/local/bin/macmon")
SECRET = "PLANTED-NAME-Q7"  # stands for a host name, a serial, an address or a volume's name: never in any answer

SYSCTL = f"""hw.model: MacBookPro18,3
hw.memsize: 17179869184
hw.logicalcpu: 10
machdep.cpu.brand_string: Apple M1 Pro
kern.osrelease: 24.6.0
kern.boottime: {{ sec = {int(T0) - 3600}, usec = 250000 }} Sat Nov 28 01:00:00 2026
kern.hv_vmm_present: 0
vm.loadavg: {{ 1.50 2.25 3.00 }}
vm.swapusage: total = 2048.00M  used = 512.50M  free = 1535.50M  (encrypted)
kern.memorystatus_vm_pressure_level: 2
"""
PERF = ("hw.nperflevels: 2\nhw.perflevel0.logicalcpu: 8\nhw.perflevel1.logicalcpu: 2\n"
        "hw.perflevel0.name: Performance\nhw.perflevel1.name: Efficiency\n")
SW_VERS = "ProductName:\t\tmacOS\nProductVersion:\t\t15.7.9\nBuildVersion:\t\t24G830\n"
VM_STAT = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               100000.
Pages active:                             400000.
Pages inactive:                           150000.
Pages speculative:                         50000.
Pages throttled:                               0.
Pages wired down:                         200000.
Pages purgeable:                           10000.
"""
MOUNT = f"""/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)
devfs on /dev (devfs, local, nobrowse)
/dev/disk3s6 on /System/Volumes/VM (apfs, local, noexec, journaled, noatime, nobrowse)
/dev/disk3s5 on /System/Volumes/Data (apfs, local, journaled, nobrowse, protect, root data)
map auto_home on /System/Volumes/Data/home (autofs, automounted, nobrowse)
/dev/disk5s1 on /Volumes/{SECRET} Drive (exfat, local, nodev, nosuid, noowners, noatime)
//guest@{SECRET}.local/share on /Volumes/share (smbfs, nodev, nosuid, mounted by someone)
"""
NETSTAT = f"""Name       Mtu   Network       Address            Ipkts Ierrs     Ibytes    Opkts Oerrs     Obytes  Coll
lo0        16384 <Link#1>                         5000     0     700000     5000     0     700000     0
lo0        16384 127           localhost          5000     -     700000     5000     -     700000     -
gif0*      1280  <Link#2>                            0     0          0        0     0          0     0
en0        1500  <Link#11>     a1:b2:c3:d4:e5:f6  90000    0  123456789    40000     0   23456789     0
en0        1500  192.168.1     {SECRET}.local     90000    -  123456789    40000     -   23456789     -
en5*       1500  <Link#12>     0a:0b:0c:0d:0e:0f      0     0          0        0     0          0     0
awdl0      1500  <Link#13>     aa:bb:cc:dd:ee:ff     10     0       2000       10     0       2000     0
utun0      1380  <Link#14>                          10     0       2000       10     0       2000     0
"""
PMSET_LAPTOP = f"Now drawing from 'Battery Power'\n -InternalBattery-0 (id={SECRET})\t76%; discharging; 4:12 remaining present: true\n"
PMSET_DESKTOP = "Now drawing from 'AC Power'\n"
IOSTAT = """              cpu    load average
    us sy id   1m   5m   15m
     7  4 89  1.50 2.25 3.00
    20 10 70  1.50 2.25 3.00
"""
class PlantedMac(unittest.TestCase):
    """A root of the test's own with a stand-in at each fixed path: it logs its arguments and prints as told."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.calls = os.path.join(self.root, "calls.log")
        real, self.paths_asked = d._mac_program_path, []  # D168: the system's library is never opened by a planted Mac
        d._mac_program_path = lambda pid: self.paths_asked.append(pid)
        self.addCleanup(setattr, d, "_mac_program_path", real)

    def program(self, path, out="", code=0, err="", wait=0.0):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        text = os.path.join(self.root, "out-" + path.strip("/").replace("/", "_") + str(len(os.listdir(self.root))))
        with open(text, "w", encoding="utf-8") as f:
            f.write(out)
        if err:  # the error stream from a file, as echo would write it (its line end added): any character stands
            with open(text + ".err", "w", encoding="utf-8") as f:
                f.write(err + "\n")
        with open(full, "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\necho "{path} $*" >> "{self.calls}"\n'
                    + (f"sleep {wait}\n" if wait else "")
                    + (f'cat "{text}.err" >&2\n' if err else "")
                    + f'cat "{text}"\nexit {code}\n')
        os.chmod(full, 0o755)  # closed to others, as an installed program is (G4.8)

    def sysctl(self, main=SYSCTL, perf=PERF, perf_code=0, third="", third_code=0):
        """One stand-in sysctl that answers each of the tool's three lists with its own text."""
        full = os.path.join(self.root, "usr/sbin/sysctl")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        for name, text in (("main.txt", main), ("perf.txt", perf), ("third.txt", third)):
            with open(os.path.join(self.root, name), "w", encoding="utf-8") as f:
                f.write(text)
        with open(full, "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\necho "/usr/sbin/sysctl $*" >> "{self.calls}"\n'
                    f'if [ "$1" = hw.nperflevels ]; then cat "{self.root}/perf.txt"; exit {perf_code}; fi\n'
                    f'if [ "$1" = hw.perflevel2.logicalcpu ]; then cat "{self.root}/third.txt"; exit {third_code}; fi\n'
                    f'cat "{self.root}/main.txt"\n')
        os.chmod(full, 0o755)  # closed to others, as an installed program is (G4.8)

    def laptop(self):
        self.sysctl()
        self.program("/usr/bin/sw_vers", SW_VERS)
        self.program("/usr/bin/vm_stat", VM_STAT)
        self.program("/sbin/mount", MOUNT)
        self.program("/usr/sbin/netstat", NETSTAT)
        self.program("/usr/bin/pmset", PMSET_LAPTOP)
        self.program("/usr/sbin/iostat", IOSTAT)

    def asked(self):
        if not os.path.exists(self.calls):
            return []
        with open(self.calls, encoding="utf-8") as f:
            return [x.rstrip() for x in f.read().splitlines()]

    def collect(self):
        rows, keep, win = d.collect_machine(self.root, None, T0, platform="darwin")
        return rows

    def assertNoSecret(self, rows):
        self.assertNotIn(SECRET, repr({k: v.as_dict() for k, v in rows.items()}))


class Asks(PlantedMac):
    def test_G3_11_a_mac_program_is_asked_only_by_its_fixed_path_and_list(self):
        self.assertEqual({k: (p, tuple(a)) for k, (p, a) in d.MAC_ASKS.items()}, PINNED_MAC)
        self.laptop()
        self.program("/usr/bin/top", "Processes: 1 total\n")
        self.collect()
        asked = self.asked()
        want = {f"{p} {' '.join(a)}".rstrip() for k, (p, a) in PINNED_MAC.items() if k not in ("perflevel2", "therm", "ps", "lsof", "macmon")}
        self.assertEqual(set(asked), want, "each list once, by its fixed path")
        self.assertFalse([x for x in asked if x.startswith("/usr/bin/top")], "top is never started")
        self.assertEqual(len(asked), len(want))
        self.assertEqual(d.mac_ask(self.root, "no-such").kind, d.UNREADABLE)  # a list the tool does not hold starts nothing
        self.assertEqual(len(self.asked()), len(want))
        # never looked for on the PATH: with the fixed path gone, a stand-in first on the PATH is not started
        b = tempfile.mkdtemp()
        with open(os.path.join(b, "vm_stat"), "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\necho "PATH vm_stat" >> "{self.calls}"\n')
        os.chmod(os.path.join(b, "vm_stat"), 0o755)
        os.remove(os.path.join(self.root, "usr/bin/vm_stat"))
        old = os.environ["PATH"]
        os.environ["PATH"] = b + os.pathsep + old
        try:
            a = d.mac_ask(self.root, "vm_stat")
        finally:
            os.environ["PATH"] = old
        self.assertEqual((a.kind, a.why), (d.NOT_PRESENT, "no /usr/bin/vm_stat on this Mac"))
        self.assertNotIn("PATH vm_stat", self.asked())
        # the source starts these programs in mac_ask alone, from the table
        with open(SOURCE, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        users = sorted({fn.name for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)
                        for n in ast.walk(fn) if isinstance(n, ast.Name) and n.id == "MAC_ASKS"})
        self.assertEqual(users, ["mac_ask"])

    def test_G3_11_a_mac_program_that_fails_is_named_without_its_words(self):
        self.program("/usr/bin/vm_stat", f"half {SECRET}", code=1, err=f"vm_stat: {SECRET} said no")
        a = d.mac_ask(self.root, "vm_stat")
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "vm_stat exit 1"))
        self.program("/usr/bin/sw_vers", "x", wait=5)
        t = time.monotonic()
        a = d.mac_ask(self.root, "sw_vers")
        self.assertLess(time.monotonic() - t, d.HELPER_TIMEOUT_S + 1.5)
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, f"sw_vers did not answer in {d.HELPER_TIMEOUT_S:g} s"))
        self.program("/usr/bin/pmset", "y" * (d.READ_CAP + 10))
        a = d.mac_ask(self.root, "pmset")
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "pmset: more than 1 MiB of output, not read"))
        self.program("/usr/bin/vm_stat", VM_STAT, err=f"note {SECRET}")
        a = d.mac_ask(self.root, "vm_stat")
        self.assertEqual(a.kind, d.VALUE)
        self.assertNotIn(SECRET, a.value)  # standard error is never read


class Machine(PlantedMac):
    def test_G3_12_a_mac_says_what_it_is_and_asks_no_name_or_serial(self):
        self.laptop()
        rows = self.collect()
        self.assertEqual(rows["identity"].kind, d.VALUE)
        self.assertEqual(rows["identity"].value, {"system": "macOS 15.7.9 (24G830)", "kernel": "24.6.0",
                                                  "maker": None, "model": "MacBookPro18,3", "kind": "laptop",
                                                  "virtual": False})
        self.assertEqual(rows["uptime"].value, 3600 - 0.25)
        self.assertEqual(rows["cpu"].value, {"models": ["Apple M1 Pro"], "logical": 10,
                                             "split": [["Performance", 8], ["Efficiency", 2]]})
        self.assertEqual(rows["load"].value, [1.5, 2.25, 3.0])
        for name in ("kern.hostname", "kern.uuid", "hw.serial", "IOPlatformSerialNumber"):
            self.assertNotIn(name, " ".join(self.asked()))
        self.assertNoSecret(rows)
        for model, kind in (("Mac14,3", None), ("iMac21,1", "desktop"), ("Macmini9,1", "desktop"),
                            ("MacPro7,1", "desktop"), ("MacBookAir10,1", "laptop"), ("VirtualMac2,1", None)):
            self.sysctl(main=SYSCTL.replace("MacBookPro18,3", model).replace("hv_vmm_present: 0",
                        "hv_vmm_present: " + ("1" if model.startswith("Virtual") else "0")))
            v = self.collect()["identity"].value
            self.assertEqual((v["kind"], v["virtual"]), (kind, model.startswith("Virtual")), model)

    def test_G3_12_a_mac_core_split_only_where_the_system_lists_it(self):
        self.laptop()
        self.sysctl(perf="", perf_code=1)  # an Intel Mac, or a system that does not list the levels
        cpu = self.collect()["cpu"]
        self.assertEqual(cpu.value, {"models": ["Apple M1 Pro"], "logical": 10, "split": None})
        self.sysctl(perf=PERF.replace("hw.perflevel1.logicalcpu: 2\n", ""))
        self.assertIsNone(self.collect()["cpu"].value["split"])  # a level missing: never guessed from the count
        self.sysctl(main=SYSCTL.replace("hw.logicalcpu: 10\n", ""))
        cpu = self.collect()["cpu"]
        self.assertEqual((cpu.kind, cpu.why), (d.UNREADABLE, "sysctl: no hw.logicalcpu"))

    def test_G3_12_a_mac_core_kinds_are_said_in_the_systems_own_names_two_kinds_or_three(self):
        """D164, then D165: 0.1.0 said the two kinds it knew and no other; a kind is now said by the name the system gives."""
        self.laptop()

        def level(i, name, count):
            return f"hw.perflevel{i}.logicalcpu: {count}\n" + (f"hw.perflevel{i}.name: {name}\n" if name is not None else "")

        no_name = "of a kind the system does not name"
        for what, levels, codes, said in (
                ("M4", (("Performance", 4), ("Efficiency", 6)), (0, 0), "4 performance, 6 efficiency"),
                ("M5 Max", (("Super", 6), ("Performance", 12)), (0, 0), "6 super, 12 performance"),
                ("M6: three kinds", (("Super", 2), ("Performance", 4), ("Efficiency", 6)), (0, 0), "2 super, 4 performance, 6 efficiency"),
                ("the two the other way round", (("Efficiency", 6), ("Performance", 4)), (0, 0), "6 efficiency, 4 performance"),
                ("the first name missing", ((None, 4), ("Efficiency", 6)), (0, 0), f"4 {no_name}, 6 efficiency"),
                ("the third name empty", (("Super", 2), ("Performance", 4), ("", 6)), (0, 0), f"2 super, 4 performance, 6 {no_name}"),
                ("a list the system does not know: sysctl ends with 1", (("Performance", 4), ("Efficiency", 6)), (1, 0), None),
                ("the third list not known", (("Super", 2), ("Performance", 4), ("Efficiency", 6)), (0, 1), None),
                ("a count of 0", (("Performance", 0), ("Efficiency", 6)), (0, 0), None),
                ("four kinds", (("A", 1), ("B", 2), ("C", 3), ("D", 4)), (0, 0), None),
                ("one kind", (("Performance", 8),), (0, 0), None)):
            with self.subTest(what):
                total = sum(c for _, c in levels)
                self.sysctl(main=SYSCTL.replace("hw.logicalcpu: 10", f"hw.logicalcpu: {total}"),
                            perf=f"hw.nperflevels: {len(levels)}\n" + "".join(level(i, *x) for i, x in enumerate(levels[:2])),
                            perf_code=codes[0], third="".join(level(2, *x) for x in levels[2:3]), third_code=codes[1])
                before = len(self.asked())
                rows = self.collect()
                self.assertEqual(rows["cpu"].kind, d.VALUE)
                third = [x for x in self.asked()[before:] if "perflevel2" in x]
                self.assertEqual(len(third), 1 if len(levels) == 3 else 0)  # a Mac of two kinds is not asked for a third
                snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                        "panels": {"machine": {k: v.as_dict() for k, v in rows.items()}}}
                full = "\n".join(d.draw(snap, size="full", width=160, now=T0 + 2))
                self.assertIn(f"{total} logical" + (f" · {said}" if said else ""), full)
                if said is None:
                    self.assertIsNone(rows["cpu"].value["split"])
                    for word in ("performance", "efficiency", "super", no_name):
                        self.assertNotIn(word, full.lower())
        self.sysctl()  # counts that do not make up the whole: something is not told, so no kinds are said
        self.sysctl(main=SYSCTL.replace("hw.logicalcpu: 10", "hw.logicalcpu: 12"))
        self.assertIsNone(self.collect()["cpu"].value["split"])

    def test_G3_13_mac_memory_swap_and_pressure_level(self):
        self.laptop()
        rows = self.collect()
        total = 17179869184
        self.assertEqual(rows["memory"].value, {"total": total, "used": total - 300000 * 16384,
                                                "swap_total": 2048 * 2**20, "swap_used": int(512.5 * 2**20)})
        self.assertEqual(rows["pressure"].value, {"level": "warning"})
        for n, word in (("1", "normal"), ("4", "critical")):
            self.sysctl(main=SYSCTL.replace("pressure_level: 2", "pressure_level: " + n))
            self.assertEqual(self.collect()["pressure"].value, {"level": word})
        self.sysctl(main=SYSCTL.replace("pressure_level: 2", "pressure_level: 9"))
        p = self.collect()["pressure"]
        self.assertEqual((p.kind, p.why), (d.UNREADABLE, "sysctl: a pressure level of 9 is not one of the three"))
        # as a Mac writes it: apps (anonymous, less what can be thrown away), wired and compressed, the "Memory Used" of
        # Activity Monitor; on a Mac really used it was 12.6 GiB where the row said 14.3 (2026-12-24)
        self.program("/usr/bin/vm_stat", VM_STAT + "Anonymous pages:                          300000.\n"
                                                   "Pages occupied by compressor:              40000.\n")
        self.assertEqual(self.collect()["memory"].value["used"], (300000 - 10000 + 200000 + 40000) * 16384)
        self.program("/usr/bin/vm_stat", VM_STAT.replace("page size of 16384", "page size of many"))
        m = self.collect()["memory"]
        self.assertEqual((m.kind, m.why), (d.UNREADABLE, "vm_stat: no page size"))

    def test_G3_14_a_mac_measures_only_the_startup_disk_and_names_no_volume(self):
        self.laptop()
        os.makedirs(os.path.join(self.root, "Volumes", f"{SECRET} Drive"))
        rows = self.collect()
        fs = rows["filesystems"]
        self.assertEqual(fs.kind, d.VALUE)
        disk, *others = fs.value
        s = os.statvfs(self.root)
        self.assertEqual(disk, {"mount": "/", "type": "apfs", "answer": d.VALUE, "size": s.f_blocks * s.f_frsize,
                                "free": disk["free"]})
        self.assertEqual(others, [{"mount": None, "type": "exfat", "answer": d.VALUE, "measured": False},
                                  {"mount": None, "type": "smbfs", "answer": d.VALUE, "measured": False,
                                   "network": True}])
        self.assertNoSecret(rows)
        self.assertEqual(rows["drives"].kind, d.NOT_PRESENT)
        self.assertEqual(rows["disk_rates"].kind, d.NOT_PRESENT)

    def test_G3_15_mac_links_from_netstat_without_the_address(self):
        self.laptop()
        rows = self.collect()
        # "down" only where netstat marks it; an unmarked link gets no state word (whether it carries is not read)
        self.assertEqual(rows["links"].value, [{"name": "en0", "state": None, "speed_mbps": None, "wifi": None},
                                               {"name": "en5", "state": "down", "speed_mbps": None, "wifi": None}])
        self.assertNoSecret(rows)
        self.assertNotIn("a1:b2", repr(rows["links"].value))
        c = d.mac_net_counters(self.root)
        self.assertEqual(c.value, {"en0": (123456789, 23456789), "en5": (0, 0)})
        r = d.net_rates(Answer_with({"en0": (123456789 - 3000, 23456789 - 1500), "en5": (0, 0)}), c, 3.0,
                        rows["links"])
        self.assertEqual(r.value, {"en0": [1000, 500], "en5": [0, 0]})

    def test_G3_16_mac_power_from_pmset_and_a_desktop_has_no_row(self):
        self.laptop()
        rows = self.collect()
        self.assertEqual(rows["power"].value, {"batteries": [{"name": "battery", "percent": 76,
                                                              "status": "discharging", "health": None,
                                                              "cycles": None}], "mains": False})
        self.assertNoSecret(rows)
        self.program("/usr/bin/pmset", PMSET_DESKTOP)
        self.assertEqual(self.collect()["power"].kind, d.NOT_PRESENT)
        self.program("/usr/bin/pmset", "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged; "
                                       "0:00 remaining present: true\n")
        self.assertEqual(self.collect()["power"].value["mains"], True)

    def test_G3_16_a_named_battery_is_never_read_as_no_battery(self):
        self.laptop()
        self.program("/usr/bin/pmset", f"Now drawing from 'AC Power'\n -InternalBattery-0 (id={SECRET})\t88%; "
                                       "(a state in a form not known) present: true\n")
        rows = self.collect()
        self.assertEqual(rows["power"].value["batteries"], [{"name": "battery", "percent": 88, "status": None,
                                                             "health": None, "cycles": None}])
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {k: v.as_dict() for k, v in rows.items()}}}
        full = "\n".join(d.draw(snap, size="full", width=100, now=T0 + 2))
        self.assertIn("battery 88%", full)
        self.assertNotIn("None", full)
        self.program("/usr/bin/pmset", "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; AC attached; "
                                       "not charging present: true\n")
        self.assertEqual(self.collect()["power"].value["batteries"][0]["status"], "AC attached")
        self.program("/usr/bin/pmset", f"Now drawing from 'AC Power'\n -InternalBattery-0 (id={SECRET})\tpresent: true\n")
        p = self.collect()["power"]
        self.assertEqual((p.kind, p.why), (d.UNREADABLE, "pmset: an internal battery is named with no percent"))
        self.assertNotIn(SECRET, p.why)

    def test_G3_11_a_fixed_place_that_cannot_be_read_is_could_not_be_read_never_absent(self):
        self.laptop()
        locked = os.path.join(self.root, "usr/bin")
        os.chmod(locked, 0)
        try:
            rows = self.collect()
        finally:
            os.chmod(locked, 0o755)
        self.assertEqual((rows["power"].kind, rows["power"].why),
                         (d.UNREADABLE, "/usr/bin/pmset could not be read (PermissionError)"))
        os.remove(os.path.join(self.root, "usr/sbin/iostat"))
        os.makedirs(os.path.join(self.root, "usr/sbin/iostat"))
        b = self.collect()["cpu_busy"]
        self.assertEqual((b.kind, b.why), (d.UNREADABLE, "/usr/sbin/iostat is not a file"))
        os.rmdir(os.path.join(self.root, "usr/sbin/iostat"))
        b = self.collect()["cpu_busy"]
        self.assertEqual((b.kind, b.why), (d.NOT_PRESENT, "no /usr/sbin/iostat on this Mac"))

    def test_G3_17_mac_busy_total_from_iostat_and_no_per_core(self):
        self.laptop()
        rows = self.collect()
        self.assertEqual(rows["cpu_busy"].value, {"total": 30.0, "cores": []})
        self.assertEqual(d.MAC_BUSY, "iostat")
        self.assertFalse(hasattr(d, "MAC_TOP"))
        self.assertNotIn("top", d.MAC_ASKS)
        self.program("/usr/sbin/iostat", "nothing like it\n")
        b = self.collect()["cpu_busy"]
        self.assertEqual((b.kind, b.why), (d.UNREADABLE, "iostat: no idle column"))
        self.assertEqual(self.collect()["gpus"].kind, d.NOT_PRESENT)

    def test_G3_11_a_mac_with_nothing_at_the_fixed_paths_says_not_present_row_by_row(self):
        rows = self.collect()
        for k in ("identity", "cpu", "memory", "filesystems", "links", "power", "cpu_busy"):
            self.assertIn(rows[k].kind, (d.NOT_PRESENT, d.UNREADABLE), k)
        self.assertEqual(rows["power"].why, "no /usr/bin/pmset on this Mac")


THERM_NONE = ("Note: No thermal warning level has been recorded\nNote: No performance warning level has been recorded\n"
              "Note: No CPU power status has been recorded\n")
MACMON_LINE = ('{"temp": {"cpu_temp_avg": 47.31, "gpu_temp_avg": 41.0}, "memory": {"ram_total": 1, "owner": "%s"}, '
               '"all_power": 3.2, "processes": ["%s"]}\n' % (SECRET, SECRET))
THERM_SET = ("Thermal warning level set to 2.\nPerformance warning level set to 0.\nCPU Power notify\n"
             "\tCPU_Scheduler_Limit \t= 100\n\tCPU_Available_CPUs \t= 10\n\tCPU_Speed_Limit \t= 70\n")


class Heat(PlantedMac):
    def heat(self, path="", model="Apple M1 Pro", state=None, now=T0):
        rows = {"cpu": d.Answer(d.VALUE, {"models": [model], "logical": 10, "split": None})} if model else {}
        return d.collect_heat(self.root, state or tempfile.mkdtemp(), now, rows, platform="darwin", path=path)

    def test_G4_5_a_mac_without_macmon_shows_the_thermal_state_and_one_line(self):
        self.laptop()
        self.program("/usr/bin/pmset", PMSET_LAPTOP)
        therm = os.path.join(self.root, "therm.txt")
        with open(therm, "w", encoding="utf-8") as f:
            f.write(THERM_SET)
        with open(os.path.join(self.root, "usr/bin/pmset"), "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\necho "/usr/bin/pmset $*" >> "{self.calls}"\n'
                    f'if [ "$2" = therm ]; then cat "{therm}"; else printf "%s" "{PMSET_DESKTOP}"; fi\n')
        h = self.heat(path=tempfile.mkdtemp())
        self.assertEqual(h["thermal"].value, {"thermal_level": 2, "performance_level": 0, "speed_limit": 70})
        self.assertEqual(h["macmon"].value, {"here": False})
        for k in ("temperatures", "drives", "zones", "fans", "throttling"):
            self.assertEqual(h[k].kind, d.NOT_PRESENT, k)
        self.assertIn("/usr/bin/pmset -g therm", self.asked())
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {}, "heat": {k: v.as_dict() for k, v in h.items()}}}
        full = "\n".join(d.draw(snap, size="full", width=120, now=T0 + 2))
        self.assertIn("thermal warning level 2", full)
        self.assertIn("CPU speed limited to 70%", full)
        self.assertEqual(full.count("macmon"), 1, full)
        self.assertIn(d.MACMON_SAID, full)
        self.assertIn("its own page says it needs no admin rights", d.MACMON_SAID)
        for word in ("brew", "install macmon", "sudo", "curl"):
            self.assertNotIn(word, d.MACMON_SAID)  # it names a choice, never a command
        compact = "\n".join(d.draw(snap, size="compact", width=120, now=T0 + 2))
        self.assertIn("thermal warning level 2", compact)
        self.assertNotIn("macmon", compact)
        self.assertEqual(d.MACMON_PLACES, PINNED_MACMON_PLACES)
        b = tempfile.mkdtemp()  # macmon first on the PATH only: never looked for there
        with open(os.path.join(b, "macmon"), "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\necho "macmon $*" >> "{self.calls}"\n')
        os.chmod(os.path.join(b, "macmon"), 0o755)
        self.assertEqual(self.heat(path=b)["macmon"].value, {"here": False})
        self.assertFalse([c for c in self.asked() if c.startswith("macmon")], "never started from the PATH")

    def test_G4_5_a_macmon_place_that_cannot_be_read_draws_no_macmon_line(self):
        self.laptop()
        locked = os.path.join(self.root, "opt/homebrew/bin")
        os.makedirs(locked)
        os.chmod(locked, 0)
        try:
            h = self.heat()
        finally:
            os.chmod(locked, 0o755)
        self.assertEqual((h["macmon"].kind, h["macmon"].why),
                         (d.UNREADABLE, "/opt/homebrew/bin/macmon could not be read (PermissionError)"))
        self.assertEqual(h["temperatures"].kind, d.UNREADABLE)
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {}, "heat": {k: v.as_dict() for k, v in h.items()}}}
        full = "\n".join(d.draw(snap, size="full", width=120, now=T0 + 2))
        self.assertNotIn(d.MACMON_SAID, full)
        self.assertNotIn("no macmon", full)

    def test_G4_8_macmon_is_started_by_its_pinned_list_and_only_two_temperatures_are_kept(self):
        self.program("/usr/bin/pmset", THERM_NONE)
        self.program("/opt/local/bin/macmon", MACMON_LINE)
        state = tempfile.mkdtemp()
        h = self.heat(state=state)
        self.assertEqual(h["macmon"].value, {"here": True})
        self.assertEqual(h["temperatures"].value, [
            {"chip": "macmon", "label": "CPU average", "answer": d.VALUE, "c": 47.3},
            {"chip": "macmon", "label": "GPU average", "answer": d.VALUE, "c": 41.0}])
        self.assertEqual([c for c in self.asked() if "macmon" in c], ["/opt/local/bin/macmon pipe -s 1 -i 1000"])
        self.assertNotIn(SECRET, repr({k: v.as_dict() for k, v in h.items()}))
        with open(os.path.join(state, "macmon.json"), encoding="utf-8") as f:
            self.assertNotIn(SECRET, f.read())
        h = self.heat(state=state, now=T0 + 119)  # inside two minutes: the saved read, with its own time
        self.assertEqual((h["temperatures"].value[0]["c"], h["temperatures"].at), (47.3, T0))
        self.assertEqual(len([c for c in self.asked() if "macmon" in c]), 1)
        self.heat(state=state, now=T0 + 121)
        self.assertEqual(len([c for c in self.asked() if "macmon" in c]), 2)
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {}, "heat": {k: v.as_dict() for k, v in h.items()}}}
        full = "\n".join(d.draw(snap, size="full", width=120, now=T0 + 2))
        self.assertIn("CPU average 47 C ok (our bands)", full)
        self.assertNotIn(d.MACMON_SAID, full)
        self.assertIn("CPU average 47 C", "\n".join(d.draw(snap, size="compact", width=120, now=T0 + 2)))

    def test_G4_8_macmon_is_started_only_where_its_file_is_root_s_or_the_person_s_and_closed_to_others(self):
        self.program("/usr/bin/pmset", THERM_NONE)
        self.program("/opt/homebrew/bin/macmon", MACMON_LINE)
        full = os.path.join(self.root, "opt/homebrew/bin/macmon")
        os.chmod(full, 0o777)
        h = self.heat()
        self.assertEqual((h["temperatures"].kind, h["temperatures"].why), (d.UNREADABLE,
                         "macmon at /opt/homebrew/bin/macmon can be changed by other accounts, so it is not started"))
        os.chmod(full, 0o775)
        self.assertEqual(self.heat()["temperatures"].why,
                         "macmon at /opt/homebrew/bin/macmon can be changed by other accounts, so it is not started")
        os.chmod(full, 0o755)
        with mock.patch.object(d.os, "getuid", return_value=os.getuid() + 1):
            h = self.heat()
        self.assertEqual(h["temperatures"].why, "macmon at /opt/homebrew/bin/macmon belongs to another account, "
                                                "so it is not started")
        self.assertFalse([c for c in self.asked() if "macmon" in c], "not started")
        for words in ("chmod", "chown", "sudo", "change its"):
            self.assertNotIn(words, h["temperatures"].why)
        self.assertEqual(self.heat()["temperatures"].kind, d.VALUE)  # the person's own and closed: started

    def test_G4_8_a_form_macmon_does_not_give_by_its_page_is_could_not_be_read(self):
        self.program("/usr/bin/pmset", THERM_NONE)
        for out, why in (("not json\n", "macmon: not one JSON line"),
                         (MACMON_LINE + MACMON_LINE, "macmon: not one JSON line"),
                         ('{"memory": {}}\n', "macmon: no temperatures in the form this version reads"),
                         ('{"temp": [1, 2]}\n', "macmon: no temperatures in the form this version reads")):
            self.program("/opt/homebrew/bin/macmon", out)
            t = self.heat()["temperatures"]
            self.assertEqual((t.kind, t.why), (d.UNREADABLE, why), out)
        self.program("/opt/homebrew/bin/macmon", '{"temp": {"cpu_temp_avg": null, "gpu_temp_avg": true}}\n')
        t = self.heat()["temperatures"]
        self.assertEqual([x["answer"] for x in t.value], [d.UNREADABLE, d.UNREADABLE])
        self.program("/opt/homebrew/bin/macmon", MACMON_LINE, code=2)
        self.assertEqual(self.heat()["temperatures"].why, "macmon exit 2")

    def test_G4_8_an_intel_mac_draws_nothing_of_macmon(self):
        self.program("/usr/bin/pmset", THERM_NONE)
        self.program("/usr/local/bin/macmon", MACMON_LINE)
        for model in ("Intel(R) Core(TM) i7-8700B CPU @ 3.20GHz", None):
            h = self.heat(model=model)
            self.assertNotIn("macmon", h)
            self.assertEqual(h["temperatures"].kind, d.NOT_PRESENT)
            snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                    "panels": {"machine": {}, "heat": {k: v.as_dict() for k, v in h.items()}}}
            self.assertNotIn("macmon", "\n".join(d.draw(snap, size="full", width=120, now=T0 + 2)))
        self.assertFalse([c for c in self.asked() if "macmon" in c], "never started on an Intel Mac")

    def test_G4_5_the_thermal_state_in_its_forms_and_a_level_that_is_no_number(self):
        self.program("/usr/bin/pmset", THERM_NONE)
        self.assertEqual(d.mac_thermal(self.root).value,
                         {"thermal_level": None, "performance_level": None, "speed_limit": None})
        self.program("/usr/bin/pmset", "Thermal warning level set to many.\n")
        t = d.mac_thermal(self.root)
        self.assertEqual((t.kind, t.why), (d.UNREADABLE, "pmset: no thermal state in its words"))
        self.program("/usr/bin/pmset", "something else entirely\n")
        self.assertEqual(d.mac_thermal(self.root).kind, d.UNREADABLE)
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {}, "heat": {"thermal": d.Answer(d.VALUE, {"thermal_level": None,
                           "performance_level": None, "speed_limit": None}).as_dict()}}}
        self.assertIn("no thermal warning recorded", "\n".join(d.draw(snap, size="compact", width=120, now=T0 + 2)))


ME = os.getuid()
PS = f"""  101     1 {ME} ??       Ss     0:10.00    01-00:00:00   20480 Planted App
  102   101 {ME} ttys001  S+     0:01.50       02:00:00    1024 worker
  103   101 {ME} ttys002  S+     0:00.50          10:00    1024 worker
  104     1 {ME} ??       Z      0:00.00          00:05       0 <defunct>
  201     1     0 ??       Ss   1:02:03.04    05-00:00:00   4096 com.apple.WebKit
  202     1    88 ??       Ss     0:00.10    05-00:00:00   2048 com.apple.WebKit
  203     1    88 ??       Ss     0:00.10    05-00:00:00   2048 logd
"""  # ucomm: the system's own short name for each program, cut by it at 16 characters; no path (G5.8)
# G5.12: lsof's error stream on a Mac with drives the account cannot look at, in the exact form seen on a test
# account's Mac on 2026-12-04 (exit 1, nothing on standard output, 915 bytes there), its folder and account names
# replaced by neutral words: five warnings, each with its two continuation lines.
LSOF_STAT_WARNINGS = "".join(
    f"lsof: WARNING: can't stat() {kind} file system {path}\n"
    "      Output information may be incomplete.\n"
    f'      assuming "dev={dev}" from mount table\n'
    for kind, path, dev in (("exfat", "/private/var/drives/ColdStorage", "100001e"),
                            ("exfat", "/private/var/drives/Shared-Data", "1000026"),
                            ("exfat", "/private/var/drives/Seagate8TB", "1000025"),
                            ("devicefs", "/Users/<one>/Library/Developer/CoreDevice/DeviceFS", "30000004"),
                            ("devicefs", "/Users/<another>/Library/Developer/CoreDevice/DeviceFS", "30000005"))).rstrip("\n")
LSOF = f"p501\nn127.0.0.1:8080\np502\nn*:3000\nn[::1]:5432\np503\nn192.168.1.5:22{SECRET}\nn10.0.0.2:7000\n"
PLIST_SCHEDULED = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.planted.backup</string>
<key>ProgramArguments</key><array><string>/Users/{SECRET}/bin/backup.sh</string><string>--token={SECRET}</string></array>
<key>EnvironmentVariables</key><dict><key>TOKEN</key><string>{SECRET}</string></dict>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>3</integer><key>Minute</key><integer>15</integer></dict>
</dict></plist>
"""
PLIST_EVERY = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict><key>Label</key><string>com.planted.sync</string>
<key>Program</key><string>/opt/planted/sync</string><key>StartInterval</key><integer>3600</integer></dict></plist>
"""
PLIST_NO_SCHEDULE = """<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict><key>Label</key><string>com.planted.daemon</string>
<key>Program</key><string>/opt/planted/d</string><key>KeepAlive</key><true/></dict></plist>
"""


class Burning(PlantedMac):
    def put(self, path, text, mode="w"):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, mode, encoding="utf-8") as f:
            f.write(text)

    def test_G5_8_mac_processes_grouped_from_ps_by_the_systems_short_name(self):
        self.program("/bin/ps", PS)
        a, ticks = d.mac_processes(self.root, ME, T0)
        self.assertEqual(a.kind, d.VALUE)
        v = a.value
        self.assertEqual((v["total"], v["zombies"]), (7, 1))
        self.assertEqual(v["others"], {"accounts": 2, "by_program": {"com.apple.WebKit": 2, "logd": 1}})
        groups = {g["program"]: g for g in v["mine"]}
        self.assertEqual(sorted(groups), ["<defunct>", "Planted App", "worker"])
        w = groups["worker"]
        self.assertEqual((w["count"], w["with_terminal"], w["memory"], w["oldest_s"]), (2, 2, 2048 * 1024, 7200.0))
        self.assertEqual(w["cpu_since_start"], round(1.5 / 7200 * 100 + 0.5 / 600 * 100, 1))
        self.assertIsNone(w["cpu_now"])
        app = groups["Planted App"]
        self.assertEqual((app["with_terminal"], app["long_with_no_terminal"]), (0, 1))
        self.assertEqual((app["started_by"], app["left_by_starter"]), (None, None))  # not read on a Mac: never guessed
        self.program("/bin/ps", PS + f"  xx  yy {SECRET} broken line\n"
                     f"  105     1 {ME} ttys001  S+     0:00.10          10:00    1024 /Users/{SECRET}/bin/worker\n")
        a, _ = d.mac_processes(self.root, ME, T0)
        self.assertEqual(a.value["total"], 7)  # not the form (a slash is never in ucomm): passed over, words nowhere
        self.assertNotIn(SECRET, repr(a.value))
        self.assertNotIn("/", "".join(g["program"] for g in a.value["mine"]))
        self.program("/bin/ps", "", code=1)
        a, _ = d.mac_processes(self.root, ME, T0)
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "ps exit 1"))

    def test_G5_8_claude_codes_own_program_is_shown_by_its_name_on_a_mac_and_no_other_version_number_is(self):
        """D168: its installer names the program's file by its version, and the system's short name is the file's."""
        home = "/Users/" + SECRET
        own = f"{home}/.local/share/claude/versions/"
        rows = ((301, ME, "2.1.353"), (302, ME, "2.1.353"), (303, ME, "2.1.340"), (304, ME, "1.2.3"), (305, ME, "4.5.6"),
                (306, ME, "7.8.9"), (307, ME, "worker"), (308, 88, "2.1.353"))
        self.program("/bin/ps", "".join(f"  {p}     1 {u} ttys001  S+     0:01.00       01:00:00    1024 {n}\n" for p, u, n in rows))
        at = {301: own + "2.1.353", 302: own + "2.1.353", 303: own + "2.1.340", 304: "/opt/other/1.2.3",
              305: None, 306: own + "2.1.353", 307: own + "worker"}
        asked = []

        def path_of(pid):
            asked.append(pid)
            return at[pid]
        a, ticks = d.mac_processes(self.root, ME, T0, home=home, path_of=path_of)
        counts = {g["program"]: g["count"] for g in a.value["mine"]}
        # three of its own under one name; another program of that form, one not read, and one whose file is another version's: as they are
        self.assertEqual(counts, {"claude": 3, "1.2.3": 1, "4.5.6": 1, "7.8.9": 1, "worker": 1})
        self.assertEqual(a.value["others"]["by_program"], {"2.1.353": 1})  # another account's is not looked at
        self.assertEqual(asked, [301, 302, 303, 304, 305, 306])  # only the person's own, only names of that form
        self.assertNotIn(SECRET, repr(a.value) + repr(ticks))  # no path kept
        a, _ = d.mac_processes(self.root, ME, T0 + 10, before=ticks, seconds=10.0, home=home, path_of=path_of)
        self.assertEqual({g["program"]: g["cpu_now"] for g in a.value["mine"]}["claude"], 0.0)  # its two readings still meet
        a, _ = d.mac_processes(self.root, ME, T0, home=None, path_of=path_of)
        self.assertNotIn("claude", [g["program"] for g in a.value["mine"]])  # the home not found: nothing is claimed

    def test_G5_8_a_program_path_the_system_does_not_give_is_not_read_never_an_error(self):
        """The library's own call, with a stand-in for ctypes' loader: the path as given, none for a process gone, and a
        library that is not there or lacks the function."""
        import ctypes
        import importlib.util
        spec = importlib.util.spec_from_file_location("dashboard_own_call", SOURCE)
        fresh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fresh)
        opened = []

        class Function:
            def __call__(self, pid, buf, size):
                text = b"/Users/you/.local/share/claude/versions/2.1.353" if pid == 7 else b""
                buf.raw = text + b"\0" * (size - len(text))
                return len(text)

        class Library:
            proc_pidpath = Function()

        def load(name):
            opened.append(name)
            return Library()

        def gone(name):
            raise OSError("no such library")
        old = ctypes.CDLL
        try:
            ctypes.CDLL = load
            self.assertEqual(fresh._mac_program_path(7), "/Users/you/.local/share/claude/versions/2.1.353")
            self.assertIsNone(fresh._mac_program_path(8))
            self.assertEqual(set(opened), {"/usr/lib/libproc.dylib"})
            ctypes.CDLL = lambda name: object()
            self.assertIsNone(fresh._mac_program_path(7))
            ctypes.CDLL = gone
            self.assertIsNone(fresh._mac_program_path(7))
        finally:
            ctypes.CDLL = old

    def test_G5_8_a_whole_run_on_a_mac_fills_the_burning_panel_from_the_mac_reads(self):
        self.laptop()
        self.program("/bin/ps", PS)
        self.program("/usr/sbin/lsof", LSOF)
        self.program("/usr/bin/crontab", "no crontab for planted\n", code=1)  # there, and never started (G5.10)
        state = os.path.join(self.root, "state")
        self.assertEqual(d.collect(self.root, state, path="", now=T0, platform="darwin"), "written")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            b = json.load(f)["panels"]["burning"]
        self.assertEqual((b["processes"]["answer"], b["processes"]["value"]["total"]), (d.VALUE, 7))
        self.assertEqual([x["port"] for x in b["listening"]["value"]["mine"]], [3000, 5432, 7000, 8080])
        self.assertIsNone(b["jobs"]["value"]["crontab"])
        self.assertFalse([c for c in self.asked() if "crontab" in c], "the crontab is not read on a Mac")
        self.assertNotIn("/proc", " ".join(self.asked()))
        self.assertNotIn(SECRET, json.dumps(b)[:json.dumps(b).index('"others"')])

    def test_G5_8_mac_cpu_now_needs_two_readings_and_others_are_counts(self):
        self.program("/bin/ps", PS)
        _, before = d.mac_processes(self.root, ME, T0)
        later = PS.replace("0:01.50", "0:04.50")
        self.program("/bin/ps", later)
        a, _ = d.mac_processes(self.root, ME, T0 + 10, before=before, seconds=10.0)
        w = {g["program"]: g for g in a.value["mine"]}["worker"]
        self.assertEqual(w["cpu_now"], 30.0)  # 3 s of CPU in 10 s
        a, _ = d.mac_processes(self.root, ME, T0 + 2, before=before, seconds=2.0)
        self.assertIsNone({g["program"]: g for g in a.value["mine"]}["worker"]["cpu_now"])

    def test_G5_9_mac_listening_ports_and_scope_only_once_a_minute(self):
        self.program("/usr/sbin/lsof", LSOF)
        state = tempfile.mkdtemp()
        a = d.mac_listening(self.root, state, T0)
        self.assertEqual(a.value, {"mine": [
            {"port": 3000, "scope": "all interfaces", "program": None, "why": "program names are not read on a Mac"},
            {"port": 5432, "scope": "loopback", "program": None, "why": "program names are not read on a Mac"},
            {"port": 7000, "scope": "one address", "program": None, "why": "program names are not read on a Mac"},
            {"port": 8080, "scope": "loopback", "program": None, "why": "program names are not read on a Mac"}],
            "others": None})
        self.assertNotIn(SECRET, repr(a.value))
        self.assertNotIn("10.0.0.2", repr(a.value))
        n = len(self.asked())
        b = d.mac_listening(self.root, state, T0 + 30)
        self.assertEqual((b.value, b.at, len(self.asked())), (a.value, T0, n))  # inside the minute: the saved read
        d.mac_listening(self.root, state, T0 + 61)
        self.assertEqual(len(self.asked()), n + 1)
        self.assertEqual(d.MAC_UID_SLOT, "{uid}")  # the one slot: the account's own number, from the tool's process
        self.assertIn(f"/usr/sbin/lsof -nP -a -u {os.getuid()} -iTCP -sTCP:LISTEN -F n", self.asked())
        self.program("/usr/sbin/lsof", "", code=1)  # exit 1 with nothing on either stream: none listed
        c = d.mac_listening(self.root, tempfile.mkdtemp(), T0)
        self.assertEqual((c.kind, c.value), (d.VALUE, {"mine": [], "others": None}))
        self.program("/usr/sbin/lsof", "", code=1, err=f"lsof: WARNING: can't stat() {SECRET}")  # exit 1 that failed
        c = d.mac_listening(self.root, tempfile.mkdtemp(), T0)
        self.assertEqual((c.kind, c.why), (d.UNREADABLE, "lsof exit 1"))
        self.program("/usr/sbin/lsof", "p1\n", code=1)  # something on its standard output: no answer of none either
        c = d.mac_listening(self.root, tempfile.mkdtemp(), T0)
        self.assertEqual((c.kind, c.why), (d.UNREADABLE, "lsof exit 1"))
        self.assertNotIn(SECRET, repr(c.as_dict()))

    def test_G5_12_lsofs_own_warnings_of_file_systems_it_could_not_stat_alone_read_as_none_listed(self):
        self.program("/usr/sbin/lsof", "", code=1, err=LSOF_STAT_WARNINGS)
        state = tempfile.mkdtemp()
        c = d.mac_listening(self.root, state, T0)
        self.assertEqual((c.kind, c.value), (d.VALUE, {"mine": [], "others": None}))
        kept = repr(c.as_dict())
        for n in os.listdir(state):
            with open(os.path.join(state, n), encoding="utf-8") as f:
                kept += f.read()
        for word in ("ColdStorage", "drives", "<one>", "DeviceFS", "WARNING", "dev="):
            self.assertNotIn(word, kept)  # read and dropped: not a byte of the error stream is kept
        one_short = LSOF_STAT_WARNINGS.replace('      assuming "dev=100001e" from mount table\n', "", 1)
        for out, code, err, why in (
                ("", 1, LSOF_STAT_WARNINGS + "\nlsof: WARNING: compiled for macOS release 26; this is 27.", "lsof exit 1"),
                ("", 1, one_short, "lsof exit 1"),  # a warning with one continuation line: not lsof's form
                ("", 1, LSOF_STAT_WARNINGS + "\n      Output information may be incomplete.", "lsof exit 1"),
                ("", 1, f"lsof: WARNING: can't stat() exfat file system /x\n{SECRET}\n      assuming", "lsof exit 1"),
                ("", 2, LSOF_STAT_WARNINGS, "lsof exit 2"),  # any other exit: could not be read
                ("p1\n", 1, LSOF_STAT_WARNINGS, "lsof exit 1")):  # something on standard output: not none
            self.program("/usr/sbin/lsof", out, code=code, err=err)
            c = d.mac_listening(self.root, tempfile.mkdtemp(), T0)
            self.assertEqual((c.kind, c.why), (d.UNREADABLE, why), err[-60:])
            self.assertNotIn(SECRET, repr(c.as_dict()))
        self.program("/usr/sbin/lsof", LSOF, code=0, err=LSOF_STAT_WARNINGS)  # exit 0: its rows, warnings or not
        c = d.mac_listening(self.root, tempfile.mkdtemp(), T0)
        self.assertEqual([r["port"] for r in c.value["mine"]], [3000, 5432, 7000, 8080])

    def test_G5_10_mac_launchd_jobs_by_label_schedule_and_program_only(self):
        home = os.path.expanduser("~")
        self.put(f"{home}/Library/LaunchAgents/com.planted.backup.plist", PLIST_SCHEDULED)
        self.put(f"{home}/Library/LaunchAgents/broken.plist", f"<plist>{SECRET}")
        self.put("/Library/LaunchDaemons/com.planted.sync.plist", PLIST_EVERY)
        self.put("/Library/LaunchAgents/com.planted.daemon.plist", PLIST_NO_SCHEDULE)
        self.put("/Library/LaunchAgents/big.plist", "x" * (d.READ_CAP + 1))
        self.program("/usr/bin/crontab", "# a comment\n15 3 * * * /x/y\n\n*/5 * * * * z\n")
        a = d.mac_jobs(self.root, tempfile.mkdtemp(), T0)
        v = a.value
        self.assertEqual(v["mine"], [{"schedule": None, "program": None, "label": None, "from": "your launch agents",
                                      "why": "broken.plist could not be read (ExpatError)"},
                                     {"schedule": "calendar Hour 3 Minute 15", "program": "backup.sh",
                                      "label": "com.planted.backup", "from": "your launch agents"}])
        self.assertEqual(v["system"], [{"schedule": None, "program": None, "label": None,
                                        "from": "launch agents", "why": "big.plist could not be read (over 1 MiB)"},
                                       {"schedule": "every 1h 0m", "program": "sync", "label": "com.planted.sync",
                                        "from": "launch daemons"}])
        self.assertIsNone(v["crontab"])
        self.assertNotIn(SECRET, repr(v))
        self.assertNotIn("launchctl", " ".join(self.asked()))

    def test_G5_10_the_persons_crontab_is_not_read_on_a_mac(self):
        self.program("/usr/bin/crontab", f"0 3 * * * /x/{SECRET}\n")
        self.assertNotIn("crontab", d.MAC_ASKS)
        state = tempfile.mkdtemp()
        for t in (T0, T0 + 120, T0 + 3601):
            a = d.mac_jobs(self.root, state, t)
            self.assertIsNone(a.value["crontab"])
        self.assertEqual(self.asked(), [], "crontab is never started on a Mac")
        self.assertEqual(d.mac_ask(self.root, "crontab").why, "not one of the lists this tool asks; nothing was started")


PS_AGENTS = f"""  701     1 {ME} ttys003  S+     0:12.00       03:00:00  204800 claude
  702     1 {ME} ttys004  S+     0:02.00          30:00  102400 2.1.332
  703     1 {ME} ??       S      0:00.10          01:00   1024 claude
  704     1  {ME + 1} ttys009  S+     0:01.00          10:00   1024 claude
  705     1 {ME} ttys005  S+     0:00.10          10:00   1024 zsh
"""  # ucomm as G5.8 reads it


def plant_agents(self):
    """The person's account, two sessions' files and one of another account's, for the agents' own read on a Mac."""
    Burning.put(self, "/etc/passwd", f"nobody:*:-2:-2::/var/empty:/usr/bin/false\nyou:*:{ME}:20::/Users/you:/bin/zsh\n")
    self.program("/bin/ps", PS_AGENTS)
    for pid in (701, 702):
        Burning.put(self, f"/Users/you/.claude/sessions/{pid}.json", json.dumps(
            {"sessionId": f"s-{pid}", "name": f"session {pid}", "status": "idle", "cwd": f"/Users/you/w{pid}",
             "startedAt": (T0 - 600) * 1000, "kind": "interactive", "token": SECRET}))
    Burning.put(self, "/Users/you/.claude/sessions/704.json", json.dumps({"name": SECRET}))


class Agents(PlantedMac):
    """G6.4 on a Mac: the person's own Claude Code processes from the run's one start of ps (no /proc on a Mac)."""

    def setUp(self):
        super().setUp()
        plant_agents(self)

    def test_G6_4_on_a_mac_the_own_read_takes_claude_processes_from_the_one_ps_start(self):
        a = d.read_agents(self.root, ME, tempfile.mkdtemp(), T0, path="", ps=d.mac_ask(self.root, "ps"))
        self.assertEqual(a.kind, d.VALUE, a.why)
        v = a.value
        self.assertEqual([x["name"] for x in v["sessions"]], ["session 701", "session 702"])
        self.assertEqual(v["counts"]["running"], 2)
        self.assertEqual((v["counts"]["other_accounts"], v["counts"]["no_session_file"]), (1, 1))
        self.assertNotIn(SECRET, repr(v))
        slash = d.Answer(d.VALUE, PS_AGENTS + f"  706     1 {ME} ttys006  S+     0:00.10    10:00   1024 /Users/you/.local/bin/claude\n")
        c = d.read_agents(self.root, ME, tempfile.mkdtemp(), T0, path="", ps=slash)  # not ucomm's form: passed over
        self.assertEqual((c.value["counts"]["running"], c.value["counts"]["no_session_file"]), (2, 1))
        b = d.read_agents(self.root, ME, tempfile.mkdtemp(), T0, path="", ps=d.Answer(d.UNREADABLE, why="ps exit 1"))
        self.assertEqual((b.kind, b.why), (d.UNREADABLE, "the process list could not be read (ps exit 1)"))

    def test_G6_4_a_whole_run_on_a_mac_starts_ps_once_for_burning_and_agents(self):
        self.laptop()
        self.program("/bin/ps", PS_AGENTS)
        state = os.path.join(self.root, "state")
        d.collect(self.root, state, path="", now=T0, platform="darwin")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            panels = json.load(f)["panels"]
        self.assertEqual(panels["agents"]["claude_code"]["value"]["counts"]["running"], 2)
        self.assertEqual(panels["burning"]["processes"]["value"]["total"], 5)
        self.assertEqual(len([c for c in self.asked() if c.startswith("/bin/ps")]), 1)


    def test_G7_4_a_whole_run_on_a_mac_fills_fuel_from_the_same_transcripts(self):
        self.laptop()
        self.program("/bin/ps", PS_AGENTS)
        rec = {"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(T0 - 60)),
               "sessionId": "s-701", "cwd": f"/Users/you/{SECRET}",
               "message": {"model": "claude-opus-5-5", "role": "assistant", "id": "msg_1",
                           "content": [{"type": "text", "text": SECRET}],
                           "usage": {"input_tokens": 10, "output_tokens": 20, "cache_creation_input_tokens": 300,
                                     "cache_read_input_tokens": 4000}}}
        Burning.put(self, "/Users/you/.claude/projects/-Users-you-w701/s-701.jsonl", json.dumps(rec) + "\n")
        state = os.path.join(self.root, "state")
        d.collect(self.root, state, path="", now=T0, platform="darwin")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            raw = f.read()
        fuel = json.loads(raw)["panels"]["fuel"]["claude_code"]
        self.assertEqual(fuel["answer"], d.VALUE, fuel["why"])
        self.assertIn("s-701", fuel["value"]["sessions"])
        self.assertNotIn(SECRET, raw)

class View(PlantedMac):
    def test_G3_14_the_view_names_a_mac_volume_by_its_type_and_draws_the_mac_rows(self):
        self.laptop()
        rows = self.collect()
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {k: v.as_dict() for k, v in rows.items()}}}
        full = "\n".join(d.draw(snap, size="full", width=100, now=T0 + 2))
        for words in ("a volume of type exfat, not measured", "a network share of type smbfs, not measured",
                      "pressure warning", "8 performance, 2 efficiency", "MacBookPro18,3 · laptop", "Network   en0\n",
                      "macOS 15.7.9 (24G830)", "30% busy", "battery 76%"):
            self.assertIn(words, full)
        self.assertNotIn("None", full)
        self.assertNotIn(SECRET, full)
        self.assertNotIn("en0 up", full)
        compact = "\n".join(d.draw(snap, size="compact", width=100, now=T0 + 2))
        self.assertNotIn("None", compact)
        self.assertIn("Network   en0", compact)
        self.assertNotIn("en5", compact)

    @marks.needs_node("the page's script")
    def test_G3_17_a_mac_panel_says_which_readings_are_not_made_there(self):
        """Row D200: a reading this version does not make on a Mac was a row that is not there, with no word; the full size
        and the page say which, and no other system's drawing does."""
        import test_short_lines
        self.laptop()
        for model, heat in (("Apple M1 Pro", "drive temperatures, fans, throttling"),
                            ("Intel(R) Core(TM) i7-8700B CPU @ 3.20GHz", "temperatures, fans, throttling")):
            self.sysctl(main=SYSCTL.replace("Apple M1 Pro", model))
            state = os.path.join(self.root, "state " + model[:5])
            self.assertEqual(d.collect(self.root, state, path="", now=T0, platform="darwin"), "written")
            with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
                snap = json.load(f)
            wide = "\n".join(d.draw(snap, size="full", width=300, now=T0 + 2))
            machine = "a map of every core, how memory is split, the GPU, drive rates, watts, the size of any other volume"
            for words in (machine, heat):
                self.assertIn("not read on a Mac in this version: " + words + "\n", wide + "\n")
            narrow = " ".join("\n".join(d.draw(snap, size="full", width=80, now=T0 + 2)).split())
            self.assertIn(machine, narrow)
            self.assertNotIn("in this version", "\n".join(d.draw(snap, size="compact", width=300, now=T0 + 2)))
            page = test_short_lines.page_texts(snap)
            for words in (machine, heat):
                self.assertIn("on a Mac in this version: " + words, page)
        self.assertNotIn("in this version", "\n".join(d.draw(test_short_lines.every_panel(), "full", 300, T0 + 2)))

    def test_G5_10_the_view_draws_the_mac_burning_panel_and_says_the_crontab_is_not_read(self):
        self.laptop()
        self.program("/bin/ps", PS)
        self.program("/usr/sbin/lsof", LSOF)
        self.program("/usr/bin/crontab", "# a comment\n0 3 * * * /x/y\n", code=0)
        Burning.put(self, "/Library/LaunchDaemons/com.planted.backup.plist", PLIST_SCHEDULED)
        state = os.path.join(self.root, "state")
        d.collect(self.root, state, path="", now=T0, platform="darwin")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            snap = json.load(f)
        full = "\n".join(d.draw(snap, size="full", width=110, now=T0 + 2))
        for words in ("7 processes", "1 defunct", "8080 loopback program names are not read on a Mac",
                      "3000 all interfaces", "calendar Hour 3 Minute 15 backup.sh (launch daemons, the system's)",
                      "your crontab is not read on a Mac"):
            self.assertIn(words, full)
        self.assertNotIn("None", full)
        self.assertNotIn("/x/y", full)
        compact = "\n".join(d.draw(snap, size="compact", width=110, now=T0 + 2))
        self.assertNotIn("crontab", compact)
        self.assertNotIn("None", compact)

    def test_G8_2_every_size_the_band_and_the_page_draw_a_whole_mac_run_with_no_linux_word(self):
        plant_agents(self)
        self.laptop()
        self.program("/bin/ps", PS + PS_AGENTS)
        self.program("/usr/sbin/lsof", LSOF)
        self.program("/usr/bin/crontab", "0 3 * * * /x/y\n")
        self.program("/opt/homebrew/bin/macmon", MACMON_LINE)
        Burning.put(self, "/Library/LaunchDaemons/com.planted.backup.plist", PLIST_SCHEDULED)
        state = os.path.join(self.root, "state")
        self.assertEqual(d.collect(self.root, state, path="", now=T0, platform="darwin"), "written")
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            snap = json.load(f)
        drawn = []
        for size in ("line", "compact", "full"):
            for width in (40, 80, 120):
                lines = d.draw(snap, size=size, width=width, now=T0 + 2)
                self.assertTrue(all(len(x) <= width for x in lines), (size, width))
                drawn.append("\n".join(lines))
        drawn.append(json.dumps(d.views(snap, T0 + 2)))
        drawn.append(json.dumps(d.page_rows(snap, T0 + 2)))
        text = "\n".join(drawn)
        for word in ("None", "null C", "/proc", "/sys/", "systemd", "cgroup", "hwmon", "nvidia", SECRET, "/x/y"):
            self.assertNotIn(word, text, word)
        full = drawn[8]
        for words in ("CPU average 47 C", "session 701", "your crontab is not read on a Mac", "3000 all interfaces",
                      "macOS 15.7.9", "battery 76%"):
            self.assertIn(words, full)


class Leg(PlantedMac):
    """G14.7: the CI leg's own check, run here over the planted Mac before it ever meets a hosted one."""

    def leg(self, model, machine):
        import contextlib
        import io
        import mac_real
        self.laptop()
        self.sysctl(main=SYSCTL.replace("Apple M1 Pro", model))
        therm = os.path.join(self.root, "therm.txt")
        with open(therm, "w", encoding="utf-8") as f:
            f.write(THERM_NONE)
        batt = os.path.join(self.root, "batt.txt")
        with open(batt, "w", encoding="utf-8") as f:
            f.write(PMSET_LAPTOP)
        with open(os.path.join(self.root, "usr/bin/pmset"), "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\nif [ "$2" = therm ]; then cat "{therm}"; else cat "{batt}"; fi\n')
        plant_agents(self)
        self.program("/bin/ps", PS + PS_AGENTS)
        self.program("/usr/sbin/lsof", LSOF)
        self.program("/opt/homebrew/bin/macmon", MACMON_LINE)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = mac_real.main(self.root, machine=machine, plat="darwin", now=T0)
        return rc, out.getvalue()

    def test_G14_7_the_legs_check_runs_over_a_planted_mac_as_apple_silicon_and_as_intel(self):
        for model, machine in (("Apple M1 Pro", "arm64"), ("Intel(R) Core(TM) i7-8700B CPU @ 3.20GHz", "x86_64")):
            rc, out = self.leg(model, machine)
            self.assertEqual(rc, 0, out)
            self.assertTrue(out.rstrip().splitlines()[-1].startswith(f"mac_real: {len(d.MAC_ASKS)} lists asked"), out)
            self.assertNotIn(SECRET, out)
            self.assertIn("name control: at the machine's own root only", out)  # a child only a real Mac lists
        self.assertNotIn("/usr/bin/crontab", " ".join(self.asked()))

def Answer_with(value):
    return d.Answer(d.VALUE, value)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
