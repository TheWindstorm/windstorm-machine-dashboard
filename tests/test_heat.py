"""G4: the Heat panel's reads on Linux, each on a planted root, never on the machine the test runs on."""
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

# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
PLANTED = {"platform": "linux", "uid": 4242}
T0 = 1_800_000_000.0


class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = tempfile.mkdtemp()

    def put(self, path, text, mode=None):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
        if mode is not None:
            os.chmod(full, mode)

    def chip(self, n, name, files):
        self.put(f"/sys/class/hwmon/hwmon{n}/name", name + "\n")
        for k, v in files.items():
            self.put(f"/sys/class/hwmon/hwmon{n}/{k}", v + "\n")


class Temperatures(Planted):
    def test_G4_1_every_temperature_with_its_own_limits_and_drives_left_out(self):
        self.chip(10, "coretemp", {"temp1_input": "71000", "temp1_label": "Package id 0", "temp1_max": "100000",
                                   "temp1_crit": "110000", "temp2_input": "55500"})
        self.chip(2, "acpitz", {"temp1_input": "27800", "temp1_crit": "0"})
        self.chip(3, "nvme", {"temp1_input": "48000", "temp1_label": "Composite"})
        a = d.read_temperatures(self.root)
        self.assertEqual(a.kind, d.VALUE)
        self.assertEqual([(r["chip"], r["label"], r["c"]) for r in a.value],
                         [("acpitz", "acpitz 1", 27.8), ("coretemp", "Package id 0", 71.0), ("coretemp", "coretemp 2", 55.5)])
        pkg = a.value[1]
        self.assertEqual((pkg["max"], pkg["crit"]), (100.0, 110.0))
        self.assertIsNone(a.value[0]["crit"])  # a limit of 0 is no limit
        self.assertNotIn("max", a.value[2])

    def test_G4_1_a_sensor_that_refuses_is_could_not_be_read_never_zero(self):
        self.chip(0, "k10temp", {"temp1_input": "not a number"})
        self.assertEqual([(r["answer"], r["c"]) for r in d.read_temperatures(self.root).value], [(d.UNREADABLE, None)])
        self.assertEqual(d.read_temperatures(tempfile.mkdtemp()).kind, d.NOT_PRESENT)
        self.chip(0, "k10temp", {})
        os.remove(os.path.join(self.root, "sys/class/hwmon/hwmon0/temp1_input"))
        self.assertEqual(d.read_temperatures(self.root).kind, d.NOT_PRESENT)

    def test_G4_3_a_part_is_banded_against_its_own_limit_and_ours_only_where_it_has_none(self):
        self.assertEqual(d.heat_band(71.0, 100.0, 110.0), ("ok", "its own"))
        self.assertEqual(d.heat_band(92.0, 100.0, 110.0), ("warm", "its own"))
        self.assertEqual(d.heat_band(100.0, 100.0, 110.0), ("hot", "its own"))
        self.assertEqual(d.heat_band(111.0, 100.0, 110.0), ("critical", "its own"))
        self.assertEqual(d.heat_band(80.0, None, 84.0), ("warm", "its own"))  # a drive that names only its crit
        self.assertEqual(d.heat_band(71.0), ("warm", "ours"))
        self.assertEqual(d.heat_band(50.0), ("ok", "ours"))
        self.assertEqual(d.heat_band(None, 100.0), (None, None))


class Drives(Planted):
    @marks.unix_only("a refusal is planted by mode 000 or 500, which Windows does not refuse by; the row holds on "
                     "Linux, and Windows reads no drive temperature in 0.2.0",
                     "a refusal planted by a mode")
    def test_G4_4_a_device_command_has_one_reader_and_a_two_minute_cache(self):
        self.chip(1, "nvme", {"temp1_input": "48000", "temp1_label": "Composite", "temp1_crit": "84850"})
        self.chip(2, "coretemp", {"temp1_input": "50000"})
        a = d.read_drive_temperatures(self.root, self.state, T0)
        self.assertEqual([(r["chip"], r["label"], r["c"], r["crit"]) for r in a.value], [("nvme", "Composite", 48.0, 84.85)])
        self.assertEqual(a.at, T0)
        self.put("/sys/class/hwmon/hwmon1/temp1_input", "99000\n")
        b = d.read_drive_temperatures(self.root, self.state, T0 + 119)  # inside two minutes: the saved answer, its time
        self.assertEqual((b.value[0]["c"], b.at), (48.0, T0))
        os.chmod(os.path.join(self.root, "sys/class/hwmon/hwmon1/temp1_input"), 0o000)
        if os.getuid() != 0:  # the drive is not asked inside two minutes, so a refusal there is not seen
            self.assertEqual(d.read_drive_temperatures(self.root, self.state, T0 + 60).value[0]["c"], 48.0)
        os.chmod(os.path.join(self.root, "sys/class/hwmon/hwmon1/temp1_input"), 0o644)
        c = d.read_drive_temperatures(self.root, self.state, T0 + 120)
        self.assertEqual((c.value[0]["c"], c.at), (99.0, T0 + 120))
        with open(os.path.join(self.state, "drive-temperatures.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["at"], T0 + 120)
        self.assertEqual(d.read_drive_temperatures(self.root, self.state, T0 - 10).at, T0 - 10)  # clock set back


class Zones(Planted):
    def test_G4_2_thermal_zones_with_the_trip_points_they_name(self):
        z = "/sys/class/thermal/thermal_zone0"
        for k, v in (("type", "x86_pkg_temp"), ("temp", "45000"), ("trip_point_0_type", "passive"),
                     ("trip_point_0_temp", "95000"), ("trip_point_1_type", "active"), ("trip_point_1_temp", "60000"),
                     ("trip_point_2_type", "critical"), ("trip_point_2_temp", "0")):
            self.put(f"{z}/{k}", v + "\n")
        self.put("/sys/class/thermal/cooling_device0/type", "Processor\n")
        self.assertEqual(d.read_zones(self.root).value,
                         [{"zone": "x86_pkg_temp", "answer": d.VALUE, "c": 45.0, "trips": [{"type": "passive", "c": 95.0}]}])
        self.assertEqual(d.read_zones(tempfile.mkdtemp()).kind, d.NOT_PRESENT)


class Fans(Planted):
    def test_G4_6_fans_in_rpm_and_as_a_share_of_their_own_range(self):
        self.chip(4, "nct6798", {"fan1_input": "1200", "fan1_min": "300", "fan1_max": "2100", "fan1_label": "CPU fan",
                                 "fan2_input": "0"})
        self.assertEqual(d.read_fans(self.root).value,
                         [{"chip": "nct6798", "label": "CPU fan", "answer": d.VALUE, "rpm": 1200.0, "share": 50.0},
                          {"chip": "nct6798", "label": "nct6798 fan 2", "answer": d.VALUE, "rpm": 0.0, "share": None}])
        empty = tempfile.mkdtemp()
        os.makedirs(os.path.join(empty, "sys/class/thermal/cooling_device0"))
        os.makedirs(os.path.join(empty, "sys/class/hwmon/hwmon0"))
        self.assertEqual(d.read_fans(empty).kind, d.NOT_PRESENT)  # a cooling device is not a fan


class Throttling(Planted):
    def test_G4_7_throttling_since_the_last_run_from_the_cpus_own_counts(self):
        for cpu, (core, pkg) in enumerate(((3, 1), (2, 1))):
            self.put(f"/sys/devices/system/cpu/cpu{cpu}/thermal_throttle/core_throttle_count", f"{core}\n")
            self.put(f"/sys/devices/system/cpu/cpu{cpu}/thermal_throttle/package_throttle_count", f"{pkg}\n")
        first = d.throttle_counters(self.root)
        self.assertEqual(first.value, {"all": (5, 2)})
        self.assertEqual(d.throttling(None, first).kind, d.NEXT_READ)
        self.assertEqual(d.throttling(first, first).value, {"core_events": 0, "package_events": 0, "throttled": False})
        self.put("/sys/devices/system/cpu/cpu1/thermal_throttle/core_throttle_count", "9\n")
        self.assertEqual(d.throttling(first, d.throttle_counters(self.root)).value,
                         {"core_events": 7, "package_events": 0, "throttled": True})
        self.assertEqual(d.throttling(d.throttle_counters(self.root), first).kind, d.NEXT_READ)  # counts went back
        vm = tempfile.mkdtemp()
        os.makedirs(os.path.join(vm, "sys/devices/system/cpu/cpu0"))
        self.assertEqual(d.throttle_counters(vm).kind, d.NOT_PRESENT)

    def test_G4_7_the_collector_puts_heat_in_its_own_panel(self):
        self.chip(0, "coretemp", {"temp1_input": "40000"})
        self.put("/proc/uptime", "1.0 1.0\n")
        d.collect(self.root, self.state, path="", now=T0, **PLANTED)
        with open(os.path.join(self.state, "snapshot.json"), encoding="utf-8") as f:
            heat = json.load(f)["panels"]["heat"]
        self.assertEqual(sorted(heat), ["drives", "fans", "temperatures", "throttling", "zones"])
        self.assertEqual(heat["temperatures"]["value"][0]["c"], 40.0)
        self.assertEqual(heat["throttling"]["answer"], d.NOT_PRESENT)


class PartNames(Planted):
    """G4.9: a person can tell which part each temperature belongs to; no two rows of one view read the same."""

    @marks.needs_node("the page's script")
    def test_G4_9_each_temperature_names_its_part_and_no_two_rows_read_the_same(self):
        self.chip(1, "coretemp", {"temp1_input": "78000", "temp1_label": "Core 24", "temp2_input": "60000",
                                  "temp2_label": "Core 0"})
        self.chip(2, "acpitz", {"temp1_input": "28000"})
        self.chip(3, "acpitz", {"temp1_input": "29000"})  # a second chip of the same name, no label
        self.chip(4, "nct6687", {"temp1_input": "60000", "temp1_label": "Thermistor 15", "temp2_input": "49000",
                                 "temp2_label": "Thermistor 16"})
        self.chip(5, "drivetemp", {"temp1_input": "33000"})
        self.put("/sys/class/hwmon/hwmon5/device/block/sda/size", "1\n")
        self.chip(6, "drivetemp", {"temp1_input": "32000"})
        self.put("/sys/class/hwmon/hwmon6/device/block/sdb/size", "1\n")
        self.chip(7, "nvme", {"temp1_input": "48000", "temp1_label": "Composite", "temp2_input": "47000",
                              "temp2_label": "Sensor 1"})
        self.put("/sys/class/hwmon/hwmon7/device/nvme0n1/size", "1\n")
        self.chip(8, "nvme", {"temp1_input": "41000", "temp1_label": "Composite"})
        self.put("/sys/class/hwmon/hwmon8/device/nvme1n1/size", "1\n")
        self.chip(9, "drivetemp", {"temp1_input": "30000"})  # its drive's name cannot be read
        self.put("/sys/class/hwmon/hwmon9/device/model", "PLANTED-MODEL-XYZ\n")
        self.put("/sys/class/hwmon/hwmon9/device/serial", "PLANTED-SERIAL-123\n")
        temps = d.read_temperatures(self.root)
        drives = d.read_drive_temperatures(self.root, self.state, T0)
        names = [r.get("name") for r in temps.value + drives.value]
        self.assertEqual(sorted(names), sorted([
            "coretemp Core 24", "coretemp Core 0", "acpitz (hwmon2)", "acpitz (hwmon3)", "nct6687 Thermistor 15",
            "nct6687 Thermistor 16", "sda", "sdb", "nvme0n1 Composite", "nvme0n1 Sensor 1", "nvme1n1 Composite",
            "drivetemp"]), names)
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0,
                "panels": {"heat": {"temperatures": temps.as_dict(), "drives": drives.as_dict()}}}
        full = "\n".join(d.draw(snap, "full", 200, now=T0))
        rows = [x for x in full.splitlines() if " C " in x and "(" in x]
        labels = [x[10:].split(" C ")[0].rsplit(" ", 1)[0].strip() for x in rows]
        self.assertEqual(len(labels), len(set(labels)), labels)
        for n in names:
            self.assertIn(f"{n} ", full)
        import test_show
        page = test_show.page_texts(snap)
        for n in names:
            self.assertEqual(page.count(n), 1, (n, page))
        for text in (full, "\n".join(page)):
            self.assertNotIn("PLANTED-MODEL", text)
            self.assertNotIn("PLANTED-SERIAL", text)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
