"""G15.1 (D75), the machine's own rows on Windows: the same rows as on Linux and a Mac, from Windows' own sources
through the tool's one Windows layer (d.WIN), by the standard library alone. A part a machine does not have says so in
its own words; a value that could not be read says so, never zero (the maintainer's ruling of 2026-12-03).

Windows' answers come through a stand-in for the layer, so the rows are held here on any machine; what a real
Windows answers is held in the Windows job and on the laptop before the release."""
import errno
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

T0 = 1_800_000_000.0
GiB = 1 << 30
REFUSED = PermissionError(errno.EACCES, "refused")
NOT_READY = OSError(errno.ENODEV, "the device is not ready")
NOT_READY.winerror = 21  # ERROR_NOT_READY: a drive with no disc in it (the attribute is Windows' own elsewhere)


class Machine:
    """A Windows machine as the layer answers it. Every answer may be an exception, raised where it is asked."""

    def __init__(self, **over):
        self.a = {
            "version": (10, 0, 26100),
            "reg": {("HARDWARE\\DESCRIPTION\\System\\BIOS", "SystemManufacturer"): "Maker Inc.",
                    ("HARDWARE\\DESCRIPTION\\System\\BIOS", "SystemProductName"): "Book 14",
                    ("HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0", "ProcessorNameString"): "  Some CPU @ 3.0GHz "},
            "uptime_ms": 90_061_000,
            "processors": 4,
            "memory": {"total": 16 * GiB, "available": 10 * GiB},
            "core_times": [(800, 1000, 200), (900, 1000, 100), (500, 1000, 500), (1000, 1000, 0)],
            "drives": [("C:\\", "fixed"), ("D:\\", "cdrom"), ("E:\\", "fixed"), ("Z:\\", "remote")],  # in letter order, as Windows
            "space": {"C:\\": (500 * GiB, 120 * GiB), "D:\\": NOT_READY,
                      "E:\\": REFUSED},
            "fs": {"C:\\": "NTFS", "E:\\": "exFAT", "Z:\\": "NTFS"},
            "power": (1, 8, 77),  # mains on; charging; 77 %
        }
        self.a.update(over)

    def _(self, key, *args):
        v = self.a[key]
        if isinstance(v, dict) and args:
            v = v.get(args[0] if len(args) == 1 else args, None)
        if isinstance(v, BaseException):
            raise v
        return v

    def version(self):
        return self._("version")

    def reg(self, key, name):
        return self._("reg", key, name)

    def uptime_ms(self):
        return self._("uptime_ms")

    def processors(self):
        return self._("processors")

    def memory(self):
        return self._("memory")

    def core_times(self):
        return self._("core_times")

    def drives(self):
        return self._("drives")

    def space(self, root):
        return self._("space", root)

    def fs_name(self, root):
        return self._("fs", root)

    def power(self):
        return self._("power")


class Rows(unittest.TestCase):
    def rows(self, machine):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", machine):
            return d.win_machine_rows(T0)

    def test_G15_1_identity_names_windows_by_its_build_a_server_by_its_own_name_and_the_maker_and_model(self):
        r = self.rows(Machine())["identity"]
        self.assertEqual(r.kind, d.VALUE)
        self.assertEqual(r.value, {"system": "Windows 11 (build 26100)", "kernel": "10.0.26100", "maker": "Maker Inc.",
                                   "model": "Book 14", "kind": None, "virtual": None})
        self.assertEqual(self.rows(Machine(version=(10, 0, 19045)))["identity"].value["system"],
                         "Windows 10 (build 19045)")
        nt = "SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion"
        server = Machine(reg={(nt, "InstallationType"): "Server", (nt, "ProductName"): "Windows Server 2025 Datacenter"})
        self.assertEqual(self.rows(server)["identity"].value["system"], "Windows Server 2025 Datacenter (build 26100)")
        client = Machine(reg={(nt, "InstallationType"): "Client", (nt, "ProductName"): "Windows 10 Pro"})
        self.assertEqual(self.rows(client)["identity"].value["system"], "Windows 11 (build 26100)")  # never its ProductName
        none = self.rows(Machine(reg={}))["identity"].value  # a key not there: not known, never a guess
        self.assertEqual((none["maker"], none["model"]), (None, None))
        self.assertEqual(self.rows(Machine(version=REFUSED))["identity"].kind, d.UNREADABLE)

    def test_G15_1_uptime_cpu_and_memory_from_windows_own_counts(self):
        r = self.rows(Machine())
        self.assertEqual((r["uptime"].kind, r["uptime"].value), (d.VALUE, 90061.0))
        self.assertEqual(r["cpu"].value, {"models": ["Some CPU @ 3.0GHz"], "logical": 4})
        self.assertEqual(r["memory"].value, {"total": 16 * GiB, "used": 6 * GiB})  # no swap figure: not read
        bad = self.rows(Machine(uptime_ms=REFUSED, processors=0, memory={"total": 0, "available": 0}))
        self.assertEqual(bad["uptime"].kind, d.UNREADABLE)
        self.assertEqual(bad["cpu"].kind, d.UNREADABLE)  # no processor counted: could not be read, never 0
        self.assertEqual(bad["memory"].kind, d.UNREADABLE)

    def test_G15_1_windows_keeps_no_load_average_and_no_pressure_and_says_so(self):
        r = self.rows(Machine())
        for k in ("load", "pressure"):
            self.assertEqual(r[k].kind, d.NOT_PRESENT, k)
            self.assertIn("Windows", r[k].why, k)

    def test_G15_1_the_busy_counters_are_per_core_idle_and_total_with_kernel_holding_idle(self):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", Machine()):
            c = d.win_cpu_counters()
        self.assertEqual(c.kind, d.VALUE)
        # each core: total = kernel + user (kernel time holds idle time), idle = idle
        self.assertEqual(c.value["cpu0"], (1200, 800))
        self.assertEqual(c.value["cpu"], (1200 + 1100 + 1500 + 1000, 800 + 900 + 500 + 1000))
        later = Machine(core_times=[(1600, 2000, 400), (1800, 2000, 200), (1000, 2000, 1000), (2000, 2000, 0)])
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", later):
            busy = d.cpu_busy(c, d.win_cpu_counters())
        self.assertEqual(busy.value["cores"], [33.3, 18.2, 66.7, 0.0])

    def test_G3_4_on_windows_busy_is_at_the_next_read_until_it_has_two_readings_far_enough_apart(self):
        """Row D94 on Windows: the collector's busy row is at the next read on a first run, two readings under 3 s
        apart, or kept readings too old; never could not be read, never a zero. Two readings 4 s apart give the value.
        The rates are not read on Windows by this build: not present, as before (throttling is read since the heat
        slice: test_win_heat.py)."""
        later = Machine(core_times=[(1600, 2000, 400), (1800, 2000, 200), (1000, 2000, 1000), (2000, 2000, 0)])

        def run(machine, saved, now):
            with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", machine):
                return d.collect_win_machine("/", saved, now)
        rows, keep, _ = run(Machine(), None, T0)
        self.assertEqual((rows["cpu_busy"].kind, rows["cpu_busy"].why, rows["cpu_busy"].value),
                         (d.NEXT_READ, "one reading so far, the next read has it", None))
        close, kept, _ = run(later, keep, T0 + 1)
        self.assertEqual((close["cpu_busy"].kind, close["cpu_busy"].why),
                         (d.NEXT_READ, "the two readings are 1.0 s apart, the next read has it"))
        self.assertIs(kept, keep)  # too close: the older readings stay for the next run
        self.assertEqual(run(later, keep, T0 + 4)[0]["cpu_busy"].kind, d.VALUE)
        self.assertEqual(run(later, keep, T0 + d.MAX_WINDOW + 10)[0]["cpu_busy"].kind, d.NEXT_READ)
        for k in ("disk_rates", "net_rates"):
            self.assertEqual(rows[k].kind, d.NOT_PRESENT, k)

    def test_G15_1_fixed_drives_are_measured_a_network_drive_is_listed_never_measured(self):
        fs = self.rows(Machine())["filesystems"]
        self.assertEqual(fs.kind, d.VALUE)
        self.assertEqual(fs.value, [
            {"mount": "C:\\", "type": "NTFS", "answer": d.VALUE, "size": 500 * GiB, "free": 120 * GiB},
            {"mount": "E:\\", "type": "exFAT", "answer": d.UNREADABLE},          # refused: said, never empty
            {"mount": None, "type": None, "answer": d.VALUE, "network": True, "measured": False}])
        # a network drive is never asked anything: a share whose server is gone can wait for ever (as G3.10)
        # D: is a drive with no disc in it (Windows' "not ready", 21): no file system there, so it is not listed

    def test_G15_1_a_battery_says_its_percent_and_state_and_a_desktop_has_no_power_row(self):
        p = self.rows(Machine())["power"]
        self.assertEqual(p.value, {"batteries": [{"name": "battery", "percent": 77, "status": "Charging",
                                                  "health": None, "cycles": None}], "mains": True})
        self.assertEqual(self.rows(Machine(power=(0, 0, 40)))["power"].value["batteries"][0]["status"], "Discharging")
        self.assertEqual(self.rows(Machine(power=(1, 128, 255)))["power"].kind, d.NOT_PRESENT)  # no system battery
        self.assertEqual(self.rows(Machine(power=(255, 255, 255)))["power"].kind, d.UNREADABLE)  # Windows says unknown

    def test_G15_1_a_read_that_raises_is_its_own_rows_answer_and_the_rest_land(self):
        r = self.rows(Machine(drives=REFUSED, memory=RuntimeError("x")))
        self.assertEqual(r["filesystems"].kind, d.UNREADABLE)
        self.assertEqual(r["memory"].kind, d.UNREADABLE)
        self.assertEqual(r["uptime"].kind, d.VALUE)

    def test_G15_1_the_parts_not_read_on_windows_yet_say_so_never_zero(self):
        r = self.rows(Machine())
        for k in ("drives", "links", "gpus"):
            self.assertEqual(r[k].kind, d.NOT_PRESENT, k)
            self.assertIn("Windows", r[k].why, k)


if __name__ == "__main__":
    import finish
    finish.main()
