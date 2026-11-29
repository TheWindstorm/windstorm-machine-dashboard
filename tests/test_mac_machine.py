"""G3.11 to G3.17 and G4.5: the Machine and Heat panels' reads on a Mac, each from a stand-in program of the test's own, planted at its
fixed path under a temporary root (G1.6). No test here starts a program of the machine it runs on."""
import ast
import os
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

SOURCE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "dashboard.py")
T0 = 1_800_000_000.0
# The paths and lists the tool asks on a Mac, written out here a second time: a change to one is a change here too.
PINNED_MAC = {
    "sysctl": ("/usr/sbin/sysctl", ("hw.model", "hw.memsize", "hw.logicalcpu", "machdep.cpu.brand_string",
                                    "kern.osrelease", "kern.boottime", "kern.hv_vmm_present", "vm.loadavg",
                                    "vm.swapusage", "kern.memorystatus_vm_pressure_level")),
    "perflevels": ("/usr/sbin/sysctl", ("hw.nperflevels", "hw.perflevel0.logicalcpu", "hw.perflevel1.logicalcpu")),
    "sw_vers": ("/usr/bin/sw_vers", ()),
    "vm_stat": ("/usr/bin/vm_stat", ()),
    "mount": ("/sbin/mount", ()),
    "netstat": ("/usr/sbin/netstat", ("-ib",)),
    "pmset": ("/usr/bin/pmset", ("-g", "batt")),
    "iostat": ("/usr/sbin/iostat", ("-n", "0", "-c", "2", "-w", "1")),
    "top": ("/usr/bin/top", ("-l", "2", "-n", "0", "-s", "1")),
    "therm": ("/usr/bin/pmset", ("-g", "therm")),
}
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
PERF = "hw.nperflevels: 2\nhw.perflevel0.logicalcpu: 8\nhw.perflevel1.logicalcpu: 2\n"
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
TOP = """Processes: 512 total, 3 running, 509 sleeping, 2000 threads
2026/11/29 03:00:00
Load Avg: 1.50, 2.25, 3.00
CPU usage: 9.50% user, 4.50% sys, 86.0% idle
Processes: 512 total, 3 running, 509 sleeping, 2000 threads
2026/11/29 03:00:01
Load Avg: 1.50, 2.25, 3.00
CPU usage: 25.25% user, 12.25% sys, 62.50% idle
PhysMem: 15G used (2G wired, 1G compressor), 900M unused.
"""


class PlantedMac(unittest.TestCase):
    """A root of the test's own with a stand-in at each fixed path: it logs its arguments and prints as told."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.calls = os.path.join(self.root, "calls.log")

    def program(self, path, out="", code=0, err="", wait=0.0):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        text = os.path.join(self.root, "out-" + path.strip("/").replace("/", "_") + str(len(os.listdir(self.root))))
        with open(text, "w") as f:
            f.write(out)
        with open(full, "w") as f:
            f.write(f'#!/bin/sh\necho "{path} $*" >> "{self.calls}"\n'
                    + (f"sleep {wait}\n" if wait else "")
                    + (f'echo "{err}" >&2\n' if err else "")
                    + f'cat "{text}"\nexit {code}\n')
        os.chmod(full, os.stat(full).st_mode | stat.S_IXUSR)

    def sysctl(self, main=SYSCTL, perf=PERF, perf_code=0):
        """One stand-in sysctl that answers each of the tool's two lists with its own text."""
        full = os.path.join(self.root, "usr/sbin/sysctl")
        os.makedirs(os.path.dirname(full), exist_ok=True)
        for name, text in (("main.txt", main), ("perf.txt", perf)):
            with open(os.path.join(self.root, name), "w") as f:
                f.write(text)
        with open(full, "w") as f:
            f.write(f'#!/bin/sh\necho "/usr/sbin/sysctl $*" >> "{self.calls}"\n'
                    f'if [ "$1" = hw.nperflevels ]; then cat "{self.root}/perf.txt"; exit {perf_code}; fi\n'
                    f'cat "{self.root}/main.txt"\n')
        os.chmod(full, os.stat(full).st_mode | stat.S_IXUSR)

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
        with open(self.calls) as f:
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
        self.program("/usr/bin/top", TOP)
        self.collect()
        asked = self.asked()
        want = {f"{p} {' '.join(a)}".rstrip() for k, (p, a) in PINNED_MAC.items() if k not in ("top", "therm")}
        self.assertEqual(set(asked), want, "each list once, by its fixed path; top only when it is the one chosen")
        self.assertEqual(len(asked), len(want))
        self.assertEqual(d.mac_ask(self.root, "no-such").kind, d.UNREADABLE)  # a list the tool does not hold starts nothing
        self.assertEqual(len(self.asked()), len(want))
        # never looked for on the PATH: with the fixed path gone, a stand-in first on the PATH is not started
        b = tempfile.mkdtemp()
        with open(os.path.join(b, "vm_stat"), "w") as f:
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
                                             "split": {"performance": 8, "efficiency": 2}})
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
        self.sysctl(perf="hw.nperflevels: 2\nhw.perflevel0.logicalcpu: 8\n")
        self.assertIsNone(self.collect()["cpu"].value["split"])  # a level missing: never guessed from the count
        self.sysctl(main=SYSCTL.replace("hw.logicalcpu: 10\n", ""))
        cpu = self.collect()["cpu"]
        self.assertEqual((cpu.kind, cpu.why), (d.UNREADABLE, "sysctl: no hw.logicalcpu"))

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
        self.assertEqual(rows["links"].value, [{"name": "en0", "state": "up", "speed_mbps": None, "wifi": None},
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

    def test_G3_17_mac_busy_total_from_iostat_or_top_and_no_per_core(self):
        self.laptop()
        rows = self.collect()
        self.assertEqual(rows["cpu_busy"].value, {"total": 30.0, "cores": []})
        self.assertEqual(d.MAC_BUSY, "iostat")
        self.program("/usr/bin/top", TOP)
        self.assertEqual(d.mac_busy(self.root, "top").value, {"total": 37.5, "cores": []})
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
THERM_SET = ("Thermal warning level set to 2.\nPerformance warning level set to 0.\nCPU Power notify\n"
             "\tCPU_Scheduler_Limit \t= 100\n\tCPU_Available_CPUs \t= 10\n\tCPU_Speed_Limit \t= 70\n")


class Heat(PlantedMac):
    def heat(self, path=""):
        return d.collect_heat(self.root, tempfile.mkdtemp(), T0, {}, platform="darwin", path=path)

    def test_G4_5_a_mac_without_macmon_shows_the_thermal_state_and_one_line(self):
        self.laptop()
        self.program("/usr/bin/pmset", PMSET_LAPTOP)
        therm = os.path.join(self.root, "therm.txt")
        with open(therm, "w") as f:
            f.write(THERM_SET)
        with open(os.path.join(self.root, "usr/bin/pmset"), "w") as f:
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
        self.assertEqual(d.MACMON_PLACES, ("/opt/homebrew/bin/macmon", "/usr/local/bin/macmon"))
        b = tempfile.mkdtemp()  # macmon first on the PATH only: never looked for there
        with open(os.path.join(b, "macmon"), "w") as f:
            f.write(f'#!/bin/sh\necho "macmon $*" >> "{self.calls}"\n')
        os.chmod(os.path.join(b, "macmon"), 0o755)
        self.assertEqual(self.heat(path=b)["macmon"].value, {"here": False})
        # macmon at one of its fixed places: looked at, never started; this version says it does not read it yet
        self.program("/usr/local/bin/macmon", "")
        h = self.heat(path=b)
        self.assertEqual(h["macmon"].value, {"here": True})
        self.assertEqual(h["temperatures"].why, "macmon is here; this version does not read it yet")
        self.assertFalse([c for c in self.asked() if c.startswith("macmon")], "macmon is never started")
        snap["panels"]["heat"] = {k: v.as_dict() for k, v in h.items()}
        self.assertNotIn(d.MACMON_SAID, "\n".join(d.draw(snap, size="full", width=120, now=T0 + 2)))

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


class View(PlantedMac):
    def test_G3_14_the_view_names_a_mac_volume_by_its_type_and_draws_the_mac_rows(self):
        self.laptop()
        rows = self.collect()
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"machine": {k: v.as_dict() for k, v in rows.items()}}}
        full = "\n".join(d.draw(snap, size="full", width=100, now=T0 + 2))
        for words in ("a volume of type exfat, not measured", "a network share of type smbfs, not measured",
                      "pressure warning", "8 performance, 2 efficiency", "MacBookPro18,3 · laptop", "en0 up",
                      "macOS 15.7.9 (24G830)", "30% busy", "battery 76%"):
            self.assertIn(words, full)
        self.assertNotIn("None", full)
        self.assertNotIn(SECRET, full)
        compact = "\n".join(d.draw(snap, size="compact", width=100, now=T0 + 2))
        self.assertNotIn("None", compact)


def Answer_with(value):
    return d.Answer(d.VALUE, value)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
