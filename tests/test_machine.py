"""G3: the Machine panel's reads on Linux, each on a planted root (G1.6), never on the machine the test runs on."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

LAPTOP_CPUINFO = (
    "processor\t: 0\nmodel name\t: Planted CPU 9000\nflags\t\t: fpu vme sse2\n\n"
    "processor\t: 1\nmodel name\t: Planted CPU 9000\nflags\t\t: fpu vme sse2\n\n")
VM_CPUINFO = "processor\t: 0\nmodel name\t: Planted Virtual CPU\nflags\t\t: fpu hypervisor sse2\n\n"
MARK = "PLANTED-SERIAL-7Q3"


class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def folder(self, path):
        os.makedirs(os.path.join(self.root, path.lstrip("/")), exist_ok=True)


class Identity(Planted):
    def test_G3_2_the_machine_says_what_it_is_and_never_its_serial(self):
        self.put("/etc/os-release", 'NAME="Planted"\nPRETTY_NAME="Planted Linux 1.0"\n')
        self.put("/proc/sys/kernel/osrelease", "6.0.0-planted\n")
        self.put("/proc/cpuinfo", LAPTOP_CPUINFO)
        self.put("/sys/class/dmi/id/sys_vendor", "Planted Maker\n")
        self.put("/sys/class/dmi/id/product_name", "Planted Book 14\n")
        self.put("/sys/class/dmi/id/chassis_type", "10\n")
        for k in ("product_serial", "board_serial", "product_uuid", "chassis_serial"):
            self.put(f"/sys/class/dmi/id/{k}", MARK + "\n")
        self.put("/proc/uptime", "3600.25 100.0\n")
        a = d.read_identity(self.root)
        self.assertEqual(a.kind, d.VALUE)
        self.assertEqual(a.value, {"system": "Planted Linux 1.0", "kernel": "6.0.0-planted", "maker": "Planted Maker",
                                   "model": "Planted Book 14", "kind": "laptop", "virtual": False})
        self.assertNotIn(MARK, json.dumps(a.as_dict()))
        self.assertEqual(d.read_uptime(self.root).value, 3600.25)

    def test_G3_2_a_virtual_machine_says_so_from_the_cpus_own_flag(self):
        self.put("/etc/os-release", 'PRETTY_NAME="Planted Linux 1.0"\n')
        self.put("/proc/cpuinfo", VM_CPUINFO)
        a = d.read_identity(self.root)
        self.assertTrue(a.value["virtual"])
        self.assertIsNone(a.value["kind"])  # no chassis file: the kind is not guessed
        self.assertIsNone(a.value["maker"])
        self.assertEqual(d.read_identity(tempfile.mkdtemp()).kind, d.NOT_PRESENT)
        self.put("/etc/os-release", "# nothing\n")
        self.assertEqual(d.read_identity(self.root).kind, d.UNREADABLE)


class Cpu(Planted):
    def test_G3_3_the_cpu_names_its_model_once_and_counts_logical_cpus(self):
        self.put("/proc/cpuinfo", LAPTOP_CPUINFO)
        self.assertEqual(d.read_cpu(self.root).value, {"models": ["Planted CPU 9000"], "logical": 2})
        self.put("/proc/cpuinfo", "model name\t: no processor lines\n")
        self.assertEqual(d.read_cpu(self.root).kind, d.UNREADABLE)

    def test_G3_1_no_core_split_is_guessed(self):
        self.put("/proc/cpuinfo", LAPTOP_CPUINFO)
        self.folder("/sys/devices/cpu_core")  # even where a hybrid CPU's folders are half there
        v = d.read_cpu(self.root).value
        self.assertEqual(set(v), {"models", "logical"})

    def test_G3_4_busy_needs_two_readings_and_never_shows_a_made_up_zero(self):
        self.put("/proc/stat", "cpu  100 0 100 700 100 0 0 0 0 0\ncpu0 50 0 50 350 50 0 0 0\ncpu1 50 0 50 350 50 0 0 0\n"
                               "intr 5\nctxt 9\n")
        first = d.cpu_counters(self.root)
        one = d.cpu_busy(None, first)
        self.assertEqual((one.kind, one.value), (d.NEXT_READ, None))  # D94: never a zero, never a fault
        self.put("/proc/stat", "cpu  200 0 200 800 100 0 0 0 0 0\ncpu0 150 0 50 350 50 0 0 0\ncpu1 50 0 150 450 50 0 0 0\n")
        second = d.cpu_counters(self.root)
        b = d.cpu_busy(first, second)
        self.assertEqual(b.kind, d.VALUE)
        self.assertEqual(b.value, {"total": 66.7, "cores": [100.0, 50.0]})
        back = d.cpu_busy(second, first)  # counters that went backwards: a restart between the readings
        self.assertEqual((back.kind, back.value), (d.NEXT_READ, None))
        self.assertEqual(d.cpu_busy(first, d.cpu_counters(tempfile.mkdtemp())).kind, d.NOT_PRESENT)
        self.put("/proc/stat", "cpu  1 x 1 1\n")
        self.assertEqual(d.cpu_counters(self.root).kind, d.UNREADABLE)

    def test_G3_4_load_is_three_numbers(self):
        self.put("/proc/loadavg", "0.50 1.25 2.00 1/200 4242\n")
        self.assertEqual(d.read_load(self.root).value, [0.5, 1.25, 2.0])


class Memory(Planted):
    def test_G3_5_memory_and_swap_in_bytes(self):
        self.put("/proc/meminfo", "MemTotal:       1000 kB\nMemFree:  100 kB\nMemAvailable:    400 kB\n"
                                  "SwapTotal:  200 kB\nSwapFree:  150 kB\nHugePages_Total:       0\n")
        self.assertEqual(d.read_memory(self.root).value,
                         {"total": 1024000, "used": 614400, "swap_total": 204800, "swap_used": 51200})
        self.put("/proc/meminfo", "MemTotal:       1000 kB\n")
        self.assertEqual(d.read_memory(self.root).kind, d.UNREADABLE)

    def test_G3_5_pressure_is_not_present_where_the_kernel_has_none(self):
        self.assertEqual(d.read_pressure(self.root).kind, d.NOT_PRESENT)
        self.put("/proc/pressure/cpu", "some avg10=1.50 avg60=0.10 avg300=0.00 total=1\n")
        self.put("/proc/pressure/memory", "some avg10=0.00 avg60=0.00 avg300=0.00 total=0\nfull avg10=0.00\n")
        self.assertEqual(d.read_pressure(self.root).value, {"cpu": 1.5, "memory": 0.0})


class Disks(Planted):
    @marks.unix_only("drives are measured by os.statvfs, which Windows' Python does not have; Windows' drives are "
                     "read their own way",
                     "os.statvfs and /proc/mounts",
                     windows_twin="test_G15_1_fixed_drives_are_measured_a_network_drive_is_listed_never_measured")
    def test_G3_6_each_real_file_system_once_with_its_own_name(self):
        self.folder("/")
        self.folder("/media/My Disk")
        self.put("/proc/mounts",
                 "/dev/sda1 / ext4 rw 0 0\nproc /proc proc rw 0 0\ntmpfs /run tmpfs rw 0 0\n"
                 "/dev/sda1 /var/snap/bind ext4 rw 0 0\n/dev/sdb1 /media/My\\040Disk vfat rw 0 0\n"
                 "overlay /var/lib/docker/x overlay rw 0 0\n/dev/sdc1 /gone ext4 rw 0 0\n")
        a = d.read_filesystems(self.root)
        self.assertEqual(a.kind, d.VALUE)
        mounts = [(r["mount"], r["answer"]) for r in a.value]
        self.assertEqual(mounts, [("/", d.VALUE), ("/media/My Disk", d.VALUE), ("/gone", d.UNREADABLE)])
        self.assertGreater(a.value[0]["size"], 0)
        self.assertNotIn("size", a.value[2])  # a mount the system will not measure is not shown as empty
        self.put("/proc/mounts", "proc /proc proc rw 0 0\n")
        self.assertEqual(d.read_filesystems(self.root).kind, d.NOT_PRESENT)

    @marks.unix_only("drives are measured by os.statvfs, which Windows' Python does not have; Windows' drives are "
                     "read their own way",
                     "os.statvfs and /proc/mounts",
                     windows_twin="test_G15_1_fixed_drives_are_measured_a_network_drive_is_listed_never_measured")
    def test_G3_10_a_network_share_is_listed_and_never_measured(self):
        self.folder("/")
        self.put("/proc/mounts", "/dev/sda1 / ext4 rw 0 0\nserver:/home /mnt/home nfs4 rw 0 0\n"
                                 "//nas/share /mnt/nas cifs rw 0 0\nme@host:/x /mnt/x fuse.sshfs rw 0 0\n"
                                 "systemd-1 /mnt/auto autofs rw 0 0\n")  # an automount point: never asked
        real = d.os.statvfs
        asked = []

        def statvfs(p):
            asked.append(p)
            return real(p)
        d.os.statvfs = statvfs
        try:
            v = d.read_filesystems(self.root).value
        finally:
            d.os.statvfs = real
        self.assertEqual(len(asked), 1)  # only the local one was measured
        self.assertEqual([(r["mount"], r.get("network", False), "size" in r) for r in v],
                         [("/", False, True), ("/mnt/home", True, False), ("/mnt/nas", True, False), ("/mnt/x", True, False)])

    def test_G3_6_drives_say_spinning_or_not_and_a_virtual_drive_says_virtual(self):
        self.put("/sys/block/sda/device/model", "Planted SSD 1TB\n")
        self.put("/sys/block/sda/queue/rotational", "0\n")
        self.put("/sys/block/sdb/device/vendor", "QEMU    \n")
        self.put("/sys/block/sdb/device/model", "QEMU HARDDISK\n")
        self.put("/sys/block/sdb/queue/rotational", "1\n")
        self.put("/sys/block/sdc/queue/rotational", "1\n")
        self.put("/sys/block/loop0/queue/rotational", "0\n")
        self.put("/sys/block/zram0/queue/rotational", "0\n")
        v = {x["name"]: x for x in d.read_drives(self.root).value}
        self.assertEqual(sorted(v), ["sda", "sdb", "sdc"])
        self.assertEqual((v["sda"]["spins"], v["sda"]["virtual"]), (False, False))
        self.assertEqual((v["sdb"]["spins"], v["sdb"]["virtual"]), (None, True))
        self.assertEqual(v["sdc"]["spins"], True)
        self.assertIsNone(v["sdc"]["model"])

    def test_G3_6_disk_rates_need_two_readings_and_skip_what_went_backwards(self):
        self.put("/sys/block/sda/queue/rotational", "0\n")
        drives = d.read_drives(self.root)
        self.put("/proc/diskstats", "   8       0 sda 10 0 100 0 20 0 200 0 0 0 0\n   7  0 loop0 1 0 8 0 0 0 0 0 0 0 0\n")
        first = d.disk_counters(self.root)
        self.assertEqual(d.disk_rates(None, first, 4, drives).kind, d.NEXT_READ)
        self.put("/proc/diskstats", "   8       0 sda 12 0 300 0 30 0 600 0 0 0 0\n")
        second = d.disk_counters(self.root)
        self.assertEqual(d.disk_rates(first, second, 4, drives).value, {"sda": [25600, 51200]})
        self.assertEqual(d.disk_rates(second, first, 4, drives).value, {"sda": None})


class Network(Planted):
    def test_G3_7_links_a_person_would_call_theirs_and_never_the_wifi_name(self):
        self.put("/sys/class/net/eth0/operstate", "up\n")
        self.put("/sys/class/net/eth0/speed", "1000\n")
        self.put("/sys/class/net/wlan0/operstate", "up\n")
        self.put("/sys/class/net/wlan0/speed", "-1\n")
        self.folder("/sys/class/net/wlan0/wireless")
        for n in ("lo", "docker0", "veth12ab", "br-1234", "virbr0"):
            self.put(f"/sys/class/net/{n}/operstate", "up\n")
        v = d.read_links(self.root).value
        self.assertEqual(v, [{"name": "eth0", "state": "up", "speed_mbps": 1000, "wifi": False},
                             {"name": "wlan0", "state": "up", "speed_mbps": None, "wifi": True}])

    def test_G3_7_link_rates(self):
        self.put("/sys/class/net/eth0/operstate", "up\n")
        links = d.read_links(self.root)
        dev = "Inter-|   Receive  |  Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes\n"
        self.put("/proc/net/dev", dev + "    lo: 5 1 0 0 0 0 0 0 5 1 0 0 0 0 0 0\n  eth0: 1000 1 0 0 0 0 0 0 500 1 0 0 0 0 0 0\n")
        first = d.net_counters(self.root)
        self.put("/proc/net/dev", dev + "  eth0: 5000 1 0 0 0 0 0 0 2500 1 0 0 0 0 0 0\n")
        self.assertEqual(d.net_rates(first, d.net_counters(self.root), 4, links).value, {"eth0": [1000, 500]})


class Power(Planted):
    def test_G3_8_a_desktop_with_no_battery_has_no_power_row(self):
        self.assertEqual(d.read_power(self.root).kind, d.NOT_PRESENT)
        self.folder("/sys/class/power_supply")
        self.assertEqual(d.read_power(self.root).kind, d.NOT_PRESENT)

    def test_G3_8_a_laptops_battery_and_not_a_mouses(self):
        b = "/sys/class/power_supply/BAT0"
        for k, v in (("type", "Battery"), ("capacity", "81"), ("status", "Charging"), ("energy_full", "45000000"),
                     ("energy_full_design", "50000000"), ("cycle_count", "312")):
            self.put(f"{b}/{k}", v + "\n")
        self.put("/sys/class/power_supply/AC/type", "Mains\n")
        self.put("/sys/class/power_supply/AC/online", "1\n")
        m = "/sys/class/power_supply/hidpp_battery_0"
        self.put(f"{m}/type", "Battery\n")
        self.put(f"{m}/scope", "Device\n")
        self.put(f"{m}/capacity", "5\n")
        self.assertEqual(d.read_power(self.root).value,
                         {"batteries": [{"name": "BAT0", "percent": 81, "status": "Charging", "health": 90.0,
                                         "cycles": 312}], "mains": True})

    def test_G3_8_a_charging_battery_is_drawn_charging(self):
        for status, drawn in (("Charging", True), ("charging", True), ("Discharging", False), ("Full", False),
                              ("discharging", False), ("charged", False), (None, False)):
            power = d.Answer(d.VALUE, {"batteries": [{"name": "BAT0", "percent": 81, "status": status, "health": None,
                                                      "cycles": None}], "mains": True}).as_dict()
            snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": 1.0, "took_s": 0.05,
                    "panels": {"machine": {"power": power}}}
            for size in ("compact", "full"):
                text = "\n".join(d.draw(snap, size=size, width=100, now=3.0))
                self.assertIn("BAT0 81%", text)
                self.assertEqual("BAT0 81% charging" in text, drawn, (status, size, text))


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
