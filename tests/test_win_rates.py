"""G15.1 (D75), the drives and the network on Windows, and their rates: bytes per second from two readings kept between
runs, as on Linux (G2.3, G3.4), never a sleep inside a run. Read by calls that need no performance counters (Windows'
interface table, and each physical drive's own counters asked with no access rights), so a standard account reads them
over ssh as at the keyboard (seen 2026-12-11 on a laptop). The links are the machine's own network hardware, never a
tunnel, a filter or a miniport; a drive is Windows' "disk N" with its maker's product name, never its serial number.

Windows' answers come through a stand-in for the layer, so the rows are held here on any machine; what a real
Windows answers is held on the laptop and at a seat before the release."""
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
MB = 1_000_000


def nic(alias, kind=6, hw=True, filt=False, oper=1, speed=0, rx=0, tx=0):
    """One row of Windows' interface table as the layer gives it (GetIfTable2): its alias, its type (6 Ethernet, 71
    Wi-Fi, 24 loopback, 53 a tunnel), whether it is hardware or a filter on hardware, its state (1 up, 2 down, 6 not
    present), its receive speed in bits per second, and the bytes it received and sent since Windows started."""
    return {"alias": alias, "type": kind, "hardware": hw, "filter": filt, "oper": oper, "rx_speed": speed,
            "in": rx, "out": tx}


def disk(n, product="HN8T05DEHKX073", vendor="SKhynix", bus=17, seek=False, read=1000, written=2000):
    """One physical drive as the layer gives it: Windows' number for it, its maker's names, its bus (17 NVMe, 14 a
    virtual one), whether it incurs a seek penalty (spins), and its bytes read and written since Windows started (None
    where the drive's counters could not be read)."""
    return {"number": n, "vendor": vendor, "product": product, "bus": bus, "seek_penalty": seek, "read": read,
            "written": written}


# The laptop's own table, 2026-12-11 (trimmed): Wi-Fi is the one up; its filters repeat its counters; tunnels, the
# loopback and the miniports are not hardware; a phantom adapter is "not present".
LAPTOP = [
    nic("Wi-Fi-WFP Native MAC Layer LightWeight Filter-0000", 71, hw=False, filt=True, speed=286_500_000, rx=10, tx=5),
    nic("Loopback Pseudo-Interface 1", 24, hw=False, speed=1_073_741_824),
    nic("Tailscale", 53, hw=False, speed=100_000 * MB, rx=7000, tx=7000),
    nic("Local Area Connection* 6", 6, hw=False),
    nic("Bluetooth Network Connection", 6, hw=False, oper=2, speed=3 * MB),
    nic("Wi-Fi", 71, speed=286_500_000, rx=3_550_906_915, tx=439_488_679),
    nic("Wi-Fi 2", 71, oper=2),
    nic("Wi-Fi 3", 71, oper=6),
    nic("Ethernet", 6, oper=2, speed=(1 << 64) - 1),  # unplugged: Windows' "unknown" speed is no speed
]


def refused():
    e = PermissionError(errno.EACCES, "PdhAddEnglishCounterW: 0xc0000bc8")
    e.winerror = 0xC0000BC8
    return e


class World:
    """A Windows machine as the layer answers it; the performance counters are REFUSED (a standard account over
    ssh), and the rates are read all the same."""

    def __init__(self, ifs=None, disks=None, cores=None):
        self.ifs = LAPTOP if ifs is None else ifs
        self.disks = [disk(0)] if disks is None else disks
        self.cores = cores or [(800, 1000, 200)]
        self.asked = []

    def interfaces(self):
        self.asked.append("interfaces")
        if isinstance(self.ifs, BaseException):
            raise self.ifs
        return [dict(x) for x in self.ifs]

    def physical_disks(self):
        self.asked.append("physical_disks")
        if isinstance(self.disks, BaseException):
            raise self.disks
        return [dict(x) for x in self.disks]

    def core_times(self):
        return self.cores

    def counters(self, paths, wait_s=0.0):
        raise refused()


def run(world, saved, now):
    with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world):
        return d.collect_win_machine("/", saved, now)


def later(world, rx=0, tx=0, read=0, written=0):
    """The same world, each counter of the Wi-Fi and of disk 0 moved on by the bytes given."""
    ifs = [dict(x, **({"in": x["in"] + rx, "out": x["out"] + tx} if x["alias"] == "Wi-Fi" else {})) for x in world.ifs]
    disks = [dict(x, read=x["read"] + read, written=x["written"] + written) if x["number"] == 0 and x["read"] is not None
             else dict(x) for x in world.disks]
    return World(ifs, disks)


class Links(unittest.TestCase):
    def test_G15_1_the_links_are_the_machines_own_network_hardware_by_windows_own_names(self):
        rows, _, _ = run(World(), None, T0)
        links = rows["links"]
        self.assertEqual(links.kind, d.VALUE)
        self.assertEqual(links.value, [
            {"name": "Wi-Fi", "state": "up", "speed_mbps": 286, "wifi": True},
            {"name": "Wi-Fi 2", "state": "down", "speed_mbps": None, "wifi": True},
            {"name": "Ethernet", "state": "down", "speed_mbps": None, "wifi": False}])
        # never a filter on the hardware (its counters repeat the adapter's), a tunnel, the loopback, a miniport, or
        # an adapter Windows says is not present

    def test_G15_1_a_machine_with_no_network_hardware_says_so_and_a_failed_read_is_never_an_absence(self):
        none = run(World(ifs=[nic("Tailscale", 53, hw=False)]), None, T0)[0]["links"]
        self.assertEqual((none.kind, none.why), (d.NOT_PRESENT, "Windows lists no network adapter of this machine's own"))
        bad, _, _ = run(World(ifs=OSError(errno.EIO, "GetIfTable2: 8")), None, T0)
        self.assertEqual(bad["links"].kind, d.UNREADABLE)
        self.assertEqual(bad["net_rates"].kind, d.UNREADABLE)  # never "not present", never zero
        self.assertEqual(bad["disk_rates"].kind, d.NEXT_READ)  # the drives' own reading lands


class Drives(unittest.TestCase):
    def test_G15_1_each_drive_is_windows_disk_number_with_its_product_name_and_whether_it_spins(self):
        disks = [disk(0), disk(1, product="WDC WD40EFRX-68N32N0", vendor="", bus=11, seek=True),
                 disk(2, product="Virtual Disk", vendor="Msft", bus=10, seek=None),
                 disk(3, product="QEMU HARDDISK", vendor="", bus=14, seek=True),
                 disk(4, product="", vendor="", seek=None)]
        rows, _, _ = run(World(disks=disks), None, T0)
        self.assertEqual(rows["drives"].kind, d.VALUE)
        self.assertEqual(rows["drives"].value, [
            {"name": "disk 0", "model": "HN8T05DEHKX073", "virtual": False, "spins": False},
            {"name": "disk 1", "model": "WDC WD40EFRX-68N32N0", "virtual": False, "spins": True},
            {"name": "disk 2", "model": "Virtual Disk", "virtual": True, "spins": None},   # Hyper-V's: by its maker
            {"name": "disk 3", "model": "QEMU HARDDISK", "virtual": True, "spins": None},  # by its bus: virtual
            {"name": "disk 4", "model": None, "virtual": False, "spins": None}])           # nothing said: not known
        self.assertNotIn("serial", repr(rows["drives"].value).lower())

    def test_G15_1_no_physical_drive_says_so_and_a_failed_read_is_its_own_rows_answer(self):
        none, _, _ = run(World(disks=[]), None, T0)
        self.assertEqual((none["drives"].kind, none["drives"].why), (d.NOT_PRESENT, "Windows lists no physical drive"))
        bad, _, _ = run(World(disks=OSError(errno.EIO, "x")), None, T0)
        self.assertEqual(bad["drives"].kind, d.UNREADABLE)
        self.assertEqual(bad["disk_rates"].kind, d.UNREADABLE)
        self.assertEqual(bad["links"].kind, d.VALUE)


class Rates(unittest.TestCase):
    def test_G15_1_the_rates_are_bytes_per_second_between_two_runs_never_a_wait_inside_one(self):
        w = World()
        rows, keep, _ = run(w, None, T0)
        for k in ("disk_rates", "net_rates"):
            self.assertEqual((rows[k].kind, rows[k].why), (d.NEXT_READ, d.FIRST_WHY), k)
        self.assertEqual(keep["net"]["Wi-Fi"], [3_550_906_915, 439_488_679])
        self.assertEqual(keep["disk"]["disk 0"], [1000, 2000])
        self.assertNotIn("Tailscale", keep["net"])  # only what the rows list is kept
        rows2, _, win = run(later(w, rx=4_000_000, tx=400_000, read=8192, written=4096), keep, T0 + 4)
        self.assertEqual(win, 4)
        self.assertEqual(rows2["net_rates"].value, {"Wi-Fi": [1_000_000, 100_000], "Wi-Fi 2": [0, 0],
                                                    "Ethernet": [0, 0]})
        self.assertEqual(rows2["disk_rates"].value, {"disk 0": [2048, 1024]})

    def test_G3_4_on_windows_two_runs_under_three_seconds_apart_wait_and_keep_the_older_readings(self):
        w = World()
        _, keep, _ = run(w, None, T0)
        close, kept, _ = run(later(w, rx=10), keep, T0 + 1)
        for k in ("disk_rates", "net_rates"):
            self.assertEqual((close[k].kind, close[k].why),
                             (d.NEXT_READ, "the two readings are 1.0 s apart, the next read has it"), k)
        self.assertIs(kept, keep)
        old, _, _ = run(later(w, rx=10), keep, T0 + d.MAX_WINDOW + 10)
        self.assertEqual(old["net_rates"].why, d.FIRST_WHY)  # readings too old are no reading

    def test_G15_1_counters_that_went_back_or_a_drive_that_could_not_be_counted_give_no_rate_never_zero(self):
        w = World(disks=[disk(0), disk(1, read=None, written=None)])
        rows, keep, _ = run(w, None, T0)
        self.assertEqual([x["name"] for x in rows["drives"].value], ["disk 0", "disk 1"])  # listed all the same
        self.assertNotIn("disk 1", keep["disk"])
        back = World([dict(x, **({"in": 5, "out": 5} if x["alias"] == "Wi-Fi" else {})) for x in w.ifs], w.disks)
        rows2, _, _ = run(back, keep, T0 + 4)  # a restart between the readings
        self.assertIsNone(rows2["net_rates"].value["Wi-Fi"])
        self.assertEqual(rows2["disk_rates"].value, {"disk 0": [0, 0], "disk 1": None})  # the name alone

    def test_G15_1_the_rates_need_no_performance_counters_so_a_standard_account_over_ssh_reads_them(self):
        w = World()
        _, keep, _ = run(w, None, T0)
        rows, _, _ = run(later(w, rx=4000), keep, T0 + 4)
        self.assertEqual(rows["net_rates"].kind, d.VALUE)
        self.assertEqual(rows["disk_rates"].kind, d.VALUE)
        self.assertEqual(rows["throttling"].kind, d.UNREADABLE)  # the counters ARE refused in this world
        self.assertEqual(w.asked, ["interfaces", "physical_disks"])  # each read once a run


class Drawn(unittest.TestCase):
    def test_G15_1_a_link_windows_names_wi_fi_is_not_called_wi_fi_twice(self):
        w = World()
        _, keep, _ = run(w, None, T0)
        rows, _, _ = run(later(w, rx=4_000_000), keep, T0 + 4)
        snap = {"panels": {"machine": {k: a.as_dict() for k, a in rows.items()}}}
        text = "\n".join(d.draw(snap, size="full", width=120, now=T0 + 4))
        self.assertIn("Wi-Fi up 286 Mb/s in ", text)
        self.assertNotIn("Wi-Fi Wi-Fi", text)
        self.assertIn("disk 0 read ", text)


if __name__ == "__main__":
    import finish
    finish.main()
