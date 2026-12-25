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
LIMIT = "\\Processor Information(_Total)\\% Performance Limit"  # 100: the CPU's speed is not limited now
ALWAYS = "\\System\\System Up Time"  # every Windows keeps it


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


class Pdh:
    """Windows' counter library, planted: each function answers by Windows' own codes, so the layer's own code runs as
    it is. `refuses`: the code every add ends with (a network logon's), else 0; `only`: the paths alone that end so,
    every other is added. `empty`: the counters kept with nothing
    of them there; asked alone, they collect with "no data" (seen 2026-12-13 at a desktop sign-in on a laptop of ours)."""

    def __init__(self, empty=(), refuses=0, still=False, only=None):
        self.empty, self.refuses, self.still, self.queries, self.added = empty, refuses, still, {}, []

        def add(q, path, _, h):
            self.added.append(path)
            if self.refuses and (only is None or path in only):
                return self.refuses
            h._obj.value = len(self.added)
            self.queries.setdefault(q.value, []).append(path)
            return 0

        def opened(_, __, q):
            q._obj.value = 1000 + len(self.queries) + 1
            return 0

        def collect(q):
            there = [p for p in self.queries.get(q.value, ()) if p not in self.empty]
            return 0 if there and not self.still else 0x800007D5  # PDH_NO_DATA

        for name, f in (("PdhOpenQueryW", opened), ("PdhAddEnglishCounterW", add), ("PdhCollectQueryData", collect),
                        ("PdhGetFormattedCounterArrayW", lambda *a: 0x800007D5), ("PdhCloseQuery", lambda q: 0)):
            setattr(self, name, type("F", (), {"__call__": staticmethod(f)})())


def layer(pdh):
    """The tool's own Windows layer over the planted library."""
    import ctypes
    from ctypes import wintypes
    win = d._Win.__new__(d._Win)
    win.c = type("C", (), {"WinDLL": staticmethod(lambda name: pdh),
                           "__getattr__": lambda self, n: getattr(ctypes, n)})()
    win.w = wintypes
    return win


class NoData(unittest.TestCase):
    """D142: Windows' "no data" is not a refusal. At a desktop sign-in on a laptop whose Windows keeps the thermal zones'
    counters and lists no zone, the heat row blamed a network logon, while the same logon read the GPU's counters."""

    def heat(self, pdh):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", layer(pdh)):
            return d.collect_heat("/", "/nowhere", T0, {"throttling": d.Answer(d.NOT_PRESENT, why="x")})["temperatures"]

    def test_G15_1_counters_kept_with_nothing_there_are_no_thermal_zone_never_a_refused_logon(self):
        t = self.heat(Pdh(empty=(HP, K)))
        self.assertEqual(t.kind, d.NOT_PRESENT)
        self.assertIn("no thermal zone", t.why)
        self.assertNotIn("sign-in", t.why)

    def test_G15_1_a_refused_add_is_still_the_logons_own_words(self):
        t = self.heat(Pdh(refuses=0xC0000BC8))
        self.assertEqual((t.kind, t.why), (d.UNREADABLE, d.WIN_COUNTERS_REFUSED))

    def test_G15_1_no_data_from_every_counter_could_not_be_read_and_blames_nothing(self):
        t = self.heat(Pdh(still=True))
        self.assertEqual(t.kind, d.UNREADABLE)
        self.assertNotIn("sign-in", t.why)


class NotGiven(unittest.TestCase):
    """D179, D180: Windows 10 over ssh ends every add with 0x800007D0, "the computer could not be reached", the counter
    every Windows keeps with it (seen 2026-12-21); Windows 11 ends it with 0xC0000BC8. Each code has words of its own,
    which say what Windows did not give and name no cause the tool did not read."""

    def three(self, pdh):
        """The three readers that ask Windows' counters, over the planted library: heat, throttling, the GPUs."""
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", layer(pdh)):
            return {f.__name__: d.fenced(f) for f in (d.win_heat, d.win_throttling, d.win_gpu_read)}

    def test_G15_1_a_sign_in_windows_10_gives_no_counter_to_is_said_by_each_reader_in_its_own_words(self):
        pdh = Pdh(refuses=0x800007D0)
        said = "Windows did not give these counters to this sign-in (PDH 0x800007d0, seen when read over ssh on Windows 10)"
        for name, a in self.three(pdh).items():
            self.assertEqual((a.kind, a.why), (d.UNREADABLE, said), name)
        self.assertEqual(pdh.added.count(ALWAYS), 3)  # the witness: asked once by each reader, never taken as given
        self.assertNotIsInstance(d.CountersNotGiven(), PermissionError)  # no refusal was read: its own class

    def test_G15_1_one_counter_alone_with_that_code_blames_no_sign_in(self):
        for name, a in self.three(Pdh(refuses=0x800007D0, only=(HP, LIMIT, d.WIN_GPU_RUN))).items():
            self.assertEqual((a.kind, a.why), (d.UNREADABLE, "the read failed (OSError)"), name)

    def test_G15_1_neither_codes_words_name_a_cause_and_the_terminal_draws_each_short_form_whole(self):
        for code, words in ((0xC0000BC8, "PDH 0xc0000bc8"), (0x800007D0, "PDH 0x800007d0")):
            rows = self.three(Pdh(refuses=code))
            self.assertEqual(len({a.why for a in rows.values()}), 1, rows)
            why = rows["win_heat"].why
            self.assertNotIn("; ", why)  # a GPU row parts its reasons there: one reason stays one
            for text in (why, d._why(why)[1:-1]):  # the short form comes in its brackets
                self.assertTrue(text.startswith("Windows did not give "), text)
                self.assertIn(words, text)
                for cause in ("keyboard", "network logon", "refuses"):
                    self.assertNotIn(cause, text)
            short = d._why(why)
            self.assertNotIn("seen when", short)  # the short form, not the long one cut
            self.assertLessEqual(10 + len(short), 80)  # its indent and its brackets with it
            snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {"heat": {
                "temperatures": rows["win_heat"].as_dict(), "throttling": rows["win_throttling"].as_dict()}}}
            lines = [ln.strip() for ln in d.draw(snap, "full", 80, now=T0)]
            self.assertEqual(lines.count(short), 2, lines)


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
        self.assertEqual(t.why, "Windows did not give these counters to this sign-in (PDH 0xc0000bc8, seen when read over ssh)")

    def test_G15_1_another_failure_of_the_counters_is_its_own_rows_answer(self):
        t = self.heat(OSError(errno.EIO, "PdhCollectQueryData: 0xc0000bbc"))["temperatures"]
        self.assertEqual(t.kind, d.UNREADABLE)
        self.assertNotIn("sign-in", t.why)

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
        self.assertIn("Windows did not give counters to this sign-in (PDH 0xc0000bc8)", drawn)
        self.assertNotIn(" 0 C", drawn)


class Throttling(unittest.TestCase):
    """G15.1, G4.7 on Windows: Windows keeps no count of throttling events; its % Performance Limit says whether the
    CPU's speed is limited NOW (seen 100 on a laptop at the keyboard, 2026-12-11), and the words say it is now."""

    def row(self, answer):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", Counters(answer)):
            return d.win_throttling()

    def drawn(self, a, size="full"):
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {"heat": {"throttling": a.as_dict()}}}
        return "\n".join(d.draw(snap, size, 200, now=T0))

    def test_G15_1_below_one_hundred_the_cpus_speed_is_limited_now_and_said_so(self):
        a = self.row({LIMIT: [("_Total", 61.6)]})
        self.assertEqual((a.kind, a.value), (d.VALUE, {"limit_now": 62, "throttled": True}))
        for size in ("compact", "full"):
            self.assertIn("CPU speed limited to 62% now", self.drawn(a, size), size)

    def test_G15_1_at_one_hundred_it_is_not_limited_now_never_since_the_last_run(self):
        a = self.row({LIMIT: [("_Total", 100.0)]})
        self.assertEqual(a.value, {"limit_now": 100, "throttled": False})
        out = self.drawn(a)
        self.assertIn("CPU speed not limited now", out)
        self.assertNotIn("since the last run", out)

    def test_G15_1_a_logon_windows_refuses_the_counters_to_says_so_for_throttling(self):
        a = self.row(refused())
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertIn("Windows did not give counters to this sign-in (PDH 0xc0000bc8)", self.drawn(a))

    def test_G15_1_a_windows_with_no_such_counter_says_so_and_a_bad_reading_could_not_be_read(self):
        self.assertEqual(self.row({}).kind, d.NOT_PRESENT)
        self.assertEqual(self.row({LIMIT: [("_Total", None)]}).kind, d.UNREADABLE)

    def test_G15_1_the_collector_reads_throttling_on_windows(self):
        from test_win_machine import Machine

        class Both(Machine):
            def counters(self, paths, wait_s=0.0):
                return {p: [("_Total", 100.0)] for p in paths if p == LIMIT}
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", Both()):
            rows, _, _ = d.collect_win_machine("/", None, T0)
        self.assertEqual(rows["throttling"].kind, d.VALUE)
        self.assertEqual(rows["throttling"].value, {"limit_now": 100, "throttled": False})

    def test_G15_1_the_page_says_the_windows_reading_is_of_now(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            page = f.read()
        self.assertIn("CPU speed limited to ${v.limit_now}% now", page)
        self.assertIn("CPU speed not limited now", page)


if __name__ == "__main__":
    import finish
    finish.main()
