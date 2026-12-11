"""G15.1 (D75), the Heat panel on Windows: the firmware's thermal zones, read from Windows' own performance counters by
their English paths, each by its zone's name and never as the CPU's temperature. A zone that reads nothing could not be
read, never a temperature; no zone is said in its own words; a logon Windows refuses the counters to (a standard
account's network logon, seen 2026-12-11 on a laptop) says why, never 0. Fans and drive temperatures say they are
not read on Windows.

Windows' answers come through a stand-in for the layer, so the rows are held here on any machine; what a real
Windows answers is held at the keyboard of a seat before the release."""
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
HP = "\\Thermal Zone Information(*)\\High Precision Temperature"  # Windows' own English paths
K = "\\Thermal Zone Information(*)\\Temperature"


class Counters:
    """Windows' counters as the layer answers them: {path: [(instance, value)]}, or an exception raised at the ask."""

    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def counters(self, paths, wait_s=0.0):
        self.asked.append(list(paths))
        if isinstance(self.answer, BaseException):
            raise self.answer
        return {p: v for p, v in self.answer.items() if p in paths}


def refused():
    e = PermissionError(errno.EACCES, "PdhAddEnglishCounterW: 0xc0000bc8")
    e.winerror = 0xC0000BC8  # PDH_CANNOT_READ_NAME_STRINGS
    return e


class Heat(unittest.TestCase):
    def heat(self, answer):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", Counters(answer)):
            return d.collect_heat("/", "/nowhere", T0, {"throttling": d.Answer(d.NOT_PRESENT, why="x")})

    def test_G15_1_each_thermal_zone_is_a_temperature_by_its_zones_name_in_tenths_where_windows_keeps_them(self):
        h = self.heat({HP: [("\\_TZ.TZ00", 3010.0), ("\\_TZ.TZ01", 3432.0)], K: [("\\_TZ.TZ00", 301.0), ("\\_TZ.TZ01", 343.0)]})
        t = h["temperatures"]
        self.assertEqual(t.kind, d.VALUE)
        self.assertEqual([(r["name"], r["c"], r["answer"]) for r in t.value],
                         [("thermal zone TZ00", 27.9, d.VALUE), ("thermal zone TZ01", 70.1, d.VALUE)])  # 301.0 K, 343.2 K
        self.assertNotIn("cpu", repr(t.value).lower())  # a zone is the firmware's figure, never called the CPU's

    def test_G15_1_where_windows_keeps_no_tenths_the_whole_kelvins_are_read(self):
        h = self.heat({K: [("\\_TZ.THM0", 330.0)]})
        self.assertEqual([(r["name"], r["c"]) for r in h["temperatures"].value], [("thermal zone THM0", 56.9)])

    def test_G15_1_a_zone_that_reads_nothing_could_not_be_read_never_a_temperature(self):
        h = self.heat({HP: [("\\_TZ.TZ00", 0.0), ("\\_TZ.TZ01", None)], K: [("\\_TZ.TZ00", 0.0), ("\\_TZ.TZ01", None)]})
        for r in h["temperatures"].value:
            self.assertEqual((r["answer"], r["c"]), (d.UNREADABLE, None), r)

    def test_G15_1_no_thermal_zone_is_not_present_in_its_own_words_never_zero(self):
        for answer in ({}, {HP: [], K: []}):
            t = self.heat(answer)["temperatures"]
            self.assertEqual(t.kind, d.NOT_PRESENT, answer)
            self.assertIn("no thermal zone", t.why)

    def test_G15_1_a_logon_windows_refuses_the_counters_to_could_not_be_read_and_says_why(self):
        t = self.heat(refused())["temperatures"]
        self.assertEqual(t.kind, d.UNREADABLE)
        self.assertIn("network logon", t.why)
        self.assertIn("at the keyboard", t.why)

    def test_G15_1_another_failure_of_the_counters_is_its_own_rows_answer(self):
        t = self.heat(OSError(errno.EIO, "PdhCollectQueryData: 0xc0000bbc"))["temperatures"]
        self.assertEqual(t.kind, d.UNREADABLE)
        self.assertNotIn("network logon", t.why)

    def test_G15_1_the_zones_are_asked_by_their_english_paths(self):
        w = Counters({})
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", w):
            d.collect_heat("/", "/nowhere", T0, {"throttling": d.Answer(d.NOT_PRESENT, why="x")})
        self.assertEqual(w.asked, [[HP, K]])
        for p in (HP, K):
            self.assertTrue(p.startswith("\\Thermal Zone Information(*)\\"), p)

    def test_G15_1_fans_drive_temperatures_and_zones_say_how_they_stand_on_windows(self):
        h = self.heat({K: [("\\_TZ.TZ00", 301.0)]})
        for k in ("fans", "drives", "zones"):
            self.assertEqual(h[k].kind, d.NOT_PRESENT, k)
            self.assertIn("Windows", h[k].why, k)
            self.assertNotIn("not read on Windows by this build yet", h[k].why, k)

    def test_G15_1_the_terminal_draws_the_zones_as_temperatures_with_our_bands(self):
        h = self.heat({HP: [("\\_TZ.TZ00", 3010.0), ("\\_TZ.TZ01", 3432.0)]})
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0,
                "panels": {"heat": {k: a.as_dict() for k, a in h.items()}}}
        for size in ("compact", "full"):
            drawn = "\n".join(d.draw(snap, size, 200, now=T0))
            self.assertIn("thermal zone TZ01 70 C warm (our bands)", drawn, size)  # whole degrees, as every temperature

    def test_G15_1_a_refused_logon_is_drawn_in_its_words_never_a_zero(self):
        h = self.heat(refused())
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0,
                "panels": {"heat": {k: a.as_dict() for k, a in h.items()}}}
        drawn = "\n".join(d.draw(snap, "full", 200, now=T0))
        self.assertIn("network logon", drawn)
        self.assertNotIn(" 0 C", drawn)


if __name__ == "__main__":
    import finish
    finish.main()
