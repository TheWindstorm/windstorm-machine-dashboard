"""G15.1 (D75), the GPUs on Windows. The adapters come from Windows' own list (DXGI, as Task Manager's), which any logon
reads: each by its name and maker, its dedicated memory, never the software renderer. How busy each is comes from
Windows' own engine counters, as Task Manager's: the running time each engine gained between two runs, the busiest
engine being the GPU's figure (seen 2026-12-11 on a laptop to match Windows' own utilization), so a run never waits.
NVIDIA's come from nvidia-smi as on Linux. A logon Windows refuses the counters to keeps its adapters listed and says
why their figures are missing.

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
MiB = 1 << 20
RUN = "\\GPU Engine(*)\\Running Time"            # Windows' own English paths
DED = "\\GPU Adapter Memory(*)\\Dedicated Usage"
INTEL, BASIC, NV = "0x00000000_0x00014680", "0x00000000_0x00014A1A", "0x00000000_0x0000C0DE"


def adapter(name, vendor, dedicated, luid, software=False):
    """One adapter as the layer gives it (DXGI's GetDesc1): its name, PCI vendor id, dedicated video memory, LUID
    (as Windows' counters spell it) and whether it is a software renderer."""
    return {"name": name, "vendor_id": vendor, "dedicated": dedicated, "luid": luid, "software": software}


LAPTOP = [adapter("Intel(R) Graphics", 0x8086, 128 * MiB, INTEL),
          adapter("Microsoft Basic Render Driver", 0x1414, 0, BASIC, software=True)]


def eng(pid, luid, n, kind):
    return f"pid_{pid}_luid_{luid}_phys_0_eng_{n}_engtype_{kind}"


def run_times(extra=0, copy=0, gone=False, new=False):
    """The engines' running time in 100 ns: two processes on Intel's 3D engine, one on its copy engine, one on the
    software renderer's."""
    out = [(eng(548, INTEL, 0, "3D"), 1_000_000 + extra // 2), (eng(14620, INTEL, 0, "3D"), 488_771_459 + extra // 2),
           (eng(548, INTEL, 2, "Copy"), 5_000 + copy), (eng(548, BASIC, 0, "3D"), 77)]
    if not gone:
        out.append((eng(900, INTEL, 0, "3D"), 2_000_000))
    if new:
        out.append((eng(901, INTEL, 0, "3D"), 900_000_000))  # all its time since it started: never this window's
    return out


def refused():
    e = PermissionError(errno.EACCES, "PdhAddEnglishCounterW: 0xc0000bc8")
    e.winerror = 0xC0000BC8
    return e


class World:
    def __init__(self, adapters=None, runs=None, ded=None):
        self.ad = LAPTOP if adapters is None else adapters
        self.runs = run_times() if runs is None else runs
        self.ded = [(f"luid_{INTEL}_phys_0", 0.0), (f"luid_{BASIC}_phys_0", 0.0)] if ded is None else ded
        self.asked = []

    def adapters(self):
        if isinstance(self.ad, BaseException):
            raise self.ad
        return [dict(x) for x in self.ad]

    def counters(self, paths, wait_s=0.0):
        self.asked.append((tuple(paths), wait_s))
        if isinstance(self.runs, BaseException):
            raise self.runs
        return {p: v for p, v in ((RUN, self.runs), (DED, self.ded)) if p in paths}

    def core_times(self):
        return [(800, 1000, 200)]


def run(world, saved, now, smi=None):
    smi = smi or d.Answer(d.NOT_PRESENT, why="no nvidia-smi on this machine")
    with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world), \
            mock.patch.object(d, "read_gpus", lambda *a, **k: smi):
        return d.collect_win_machine("/", saved, now)


class Adapters(unittest.TestCase):
    def test_G15_1_each_gpu_is_windows_own_adapter_by_name_and_maker_never_the_software_renderer(self):
        rows, _, _ = run(World(), None, T0)
        g = rows["gpus"]
        self.assertEqual(g.kind, d.VALUE)
        self.assertEqual(g.value, [{"source": "windows", "vendor": "Intel", "name": "Intel(R) Graphics", "busy": None,
                                    "busy_next": True, "vram_used": 0, "vram_total": 128 * MiB}])
        self.assertEqual(g.why, "")

    def test_G15_1_no_gpu_but_the_software_renderer_says_so_and_a_failed_list_could_not_be_read(self):
        none, _, _ = run(World(adapters=LAPTOP[1:]), None, T0)
        self.assertEqual((none["gpus"].kind, none["gpus"].why), (d.NOT_PRESENT, "Windows lists no GPU of this machine's own"))
        bad, _, _ = run(World(adapters=OSError(errno.EIO, "CreateDXGIFactory1: 0x887a0004")), None, T0)
        self.assertEqual(bad["gpus"].kind, d.UNREADABLE)

    def test_G15_1_nvidias_gpu_is_read_by_nvidia_smi_where_it_answers_and_by_windows_where_it_is_not_there(self):
        both = LAPTOP + [adapter("NVIDIA GeForce RTX 4060 Laptop GPU", 0x10DE, 8192 * MiB, NV)]
        smi = d.Answer(d.VALUE, [{"source": "nvidia-smi", "vendor": "NVIDIA", "name": "NVIDIA GeForce RTX 4060 Laptop GPU",
                                  "busy": 12.0, "vram_used": 900 * MiB, "vram_total": 8188 * MiB, "temp_c": 51.0}])
        rows, _, _ = run(World(adapters=both), None, T0, smi=smi)
        self.assertEqual([(x["source"], x["name"]) for x in rows["gpus"].value],
                         [("nvidia-smi", "NVIDIA GeForce RTX 4060 Laptop GPU"), ("windows", "Intel(R) Graphics")])
        alone, _, _ = run(World(adapters=both), None, T0)  # no nvidia-smi: Windows' own figures for it
        self.assertEqual([x["source"] for x in alone["gpus"].value], ["windows", "windows"])
        failed = d.Answer(d.UNREADABLE, why="nvidia-smi exit 9: NVIDIA-SMI has failed")
        said, _, _ = run(World(adapters=both), None, T0, smi=failed)
        self.assertEqual(len(said["gpus"].value), 2)
        self.assertIn("nvidia-smi exit 9", said["gpus"].why)  # its fault said beside the GPUs, never hidden


    def test_G15_1_nvidia_smi_is_started_only_where_windows_lists_nvidias_gpu(self):
        asked = []

        def smi(*a, **k):
            asked.append(a)
            return d.Answer(d.NOT_PRESENT, why="no nvidia-smi on this machine")
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", World()), \
                mock.patch.object(d, "read_gpus", smi):
            d.collect_win_machine("/", None, T0)
        self.assertEqual(asked, [])  # an Intel laptop: nothing is started
        both = LAPTOP + [adapter("NVIDIA RTX A2000", 0x10DE, 6144 * MiB, NV)]
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", World(adapters=both)), \
                mock.patch.object(d, "read_gpus", smi):
            d.collect_win_machine("/", None, T0)
        self.assertEqual(len(asked), 1)


    def test_G15_1_a_remote_desktops_second_listing_of_a_gpu_is_not_a_second_gpu(self):
        """Seen 2026-12-11 at a Remote Desktop logon: DXGI lists the laptop's one Intel GPU twice, the second under a
        LUID Windows' counters never name (the remote display's own). Where the counters are read, a listing they do
        not name is left out when its twin (same name, maker and memory) is named. The key is the LUID, Windows' own
        id of each adapter, never the name: two GPUs alike are two LUIDs, each named by the memory counter even when
        idle (no engine at work), so they stay two; where the counters are not read, every listing stays (none is
        hidden on a guess). That an idle adapter is named by the memory counter was seen ONCE, on one laptop with one
        Intel GPU; were it ever false, a real twin the counters skip would be dropped. Held here as seen, to be read
        again at a second sighting (a pool seat, a machine with two GPUs)."""
        rdp = LAPTOP[:1] + [adapter("Intel(R) Graphics", 0x8086, 128 * MiB, "0x00000001_0x3635253C")] + LAPTOP[1:]
        rows, _, _ = run(World(adapters=rdp), None, T0)
        self.assertEqual([x["name"] for x in rows["gpus"].value], ["Intel(R) Graphics"])
        twins = [adapter("NVIDIA RTX A4000", 0x10DE, 16 * 1024 * MiB, NV),
                 adapter("NVIDIA RTX A4000", 0x10DE, 16 * 1024 * MiB, "0x00000000_0x0000BEEF")]
        ded = [(f"luid_{NV}_phys_0", 0.0), ("luid_0x00000000_0x0000BEEF_phys_0", 0.0)]
        two, _, _ = run(World(adapters=twins, ded=ded), None, T0)
        self.assertEqual([x["name"] for x in two["gpus"].value], ["NVIDIA RTX A4000", "NVIDIA RTX A4000"])
        refused_rdp, _, _ = run(World(adapters=rdp, runs=refused()), None, T0)
        self.assertEqual(len(refused_rdp["gpus"].value), 2)


class Busy(unittest.TestCase):
    def test_G15_1_busy_is_the_busiest_engines_running_time_between_two_runs_as_windows_counts_it(self):
        w = World()
        rows, keep, _ = run(w, None, T0)
        self.assertIn("gpu", keep)
        # 4 s later: Intel's 3D engine gained 8,000,000 x 100 ns (0.8 s) over its processes, its copy engine 0.2 s
        later = World(runs=run_times(extra=8_000_000, copy=2_000_000, gone=True, new=True))
        rows2, _, _ = run(later, keep, T0 + 4)
        g = rows2["gpus"].value[0]
        self.assertEqual(g["busy"], 20.0)  # the busiest engine; a process gone or new is never this window's figure
        self.assertNotIn("busy_next", g)
        self.assertEqual([x for x in w.asked if RUN in x[0]], [((RUN, DED), 0.0)])  # one ask a run, no wait inside it

    def test_G3_4_on_windows_gpu_busy_waits_for_two_runs_three_seconds_apart(self):
        _, keep, _ = run(World(), None, T0)
        close, kept, _ = run(World(runs=run_times(extra=1000)), keep, T0 + 1)
        self.assertEqual((close["gpus"].value[0]["busy"], close["gpus"].value[0].get("busy_next")), (None, True))
        self.assertIs(kept, keep)
        hot, _, _ = run(World(runs=run_times(extra=10 ** 9)), keep, T0 + 4)
        self.assertEqual(hot["gpus"].value[0]["busy"], 100.0)  # never above all of the window

    def test_G15_1_a_logon_refused_the_counters_keeps_its_gpus_listed_and_says_why_their_figures_are_missing(self):
        rows, keep, _ = run(World(runs=refused()), None, T0)
        g = rows["gpus"]
        self.assertEqual(g.kind, d.VALUE)
        self.assertEqual(g.value, [{"source": "windows", "vendor": "Intel", "name": "Intel(R) Graphics", "busy": None,
                                    "vram_used": None, "vram_unread": True, "vram_total": 128 * MiB}])
        self.assertEqual(g.why, d.WIN_COUNTERS_REFUSED)
        self.assertNotIn("gpu", keep)


    def test_G15_1_memory_counters_kept_with_nothing_there_are_no_figure_never_zero(self):
        """D142: Windows keeps the counter and gives no adapter of it: how much is in use is not known, so no 0 B."""
        rows, _, _ = run(World(runs=[], ded=[]), None, T0)
        self.assertIsNone(rows["gpus"].value[0]["vram_used"])


class NotValid(unittest.TestCase):
    """D178: a sample Windows marks not valid (the layer gives it as None) is never left out without a word: the
    GPU's busy share and memory in use say part could not be read, with why, never a whole figure."""
    BAD_ENGINE = (eng(902, INTEL, 0, "3D"), None)        # one process's sample of Intel's 3D engine
    BAD_MEMORY = [(f"luid_{INTEL}_phys_0", None), (f"luid_{BASIC}_phys_0", 0.0)]

    def intel(self, rows):
        return next(g for g in rows["gpus"].value if g["name"] == "Intel(R) Graphics")

    def test_G15_1_a_gpu_sample_windows_marks_not_valid_is_part_could_not_be_read_never_a_whole_figure(self):
        rows, keep, _ = run(World(runs=run_times() + [self.BAD_ENGINE], ded=self.BAD_MEMORY), None, T0)
        g = self.intel(rows)
        self.assertEqual((g["busy"], g.get("busy_unread"), g.get("busy_next")), (None, True, None))
        self.assertEqual((g["vram_used"], g.get("vram_unread")), (None, True))
        self.assertIn(d.WIN_GPU_SAMPLE_BAD, rows["gpus"].why.split("; "))
        # the window that starts at a reading with a sample not valid is not whole either, though now's are all valid
        later, keep2, _ = run(World(runs=run_times(extra=8_000_000)), keep, T0 + 4)
        g = self.intel(later)
        self.assertEqual((g["busy"], g.get("busy_unread")), (None, True))
        self.assertEqual(g["vram_used"], 0)  # memory in use is of now: whole again
        self.assertIn(d.WIN_GPU_SAMPLE_BAD, later["gpus"].why.split("; "))
        # and the next window, both ends valid, is a figure again
        again, _, _ = run(World(runs=run_times(extra=16_000_000)), keep2, T0 + 8)
        g = self.intel(again)
        self.assertEqual((g["busy"], g.get("busy_unread")), (20.0, None))
        self.assertEqual(again["gpus"].why, "")

    def test_G15_1_a_sample_not_valid_of_one_kind_leaves_the_other_figure_whole(self):
        _, keep, _ = run(World(), None, T0)
        engine, _, _ = run(World(runs=run_times(extra=8_000_000) + [self.BAD_ENGINE]), keep, T0 + 4)
        g = self.intel(engine)
        self.assertEqual((g["busy"], g.get("busy_unread"), g["vram_used"], g.get("vram_unread")), (None, True, 0, None))
        memory, _, _ = run(World(runs=run_times(extra=8_000_000), ded=self.BAD_MEMORY), keep, T0 + 4)
        g = self.intel(memory)
        self.assertEqual((g["busy"], g.get("busy_unread"), g["vram_used"], g.get("vram_unread")), (20.0, None, None, True))
        self.assertIn(d.WIN_GPU_SAMPLE_BAD, memory["gpus"].why.split("; "))

    def test_G15_1_the_terminal_and_the_page_say_a_gpu_sample_not_valid_in_words_with_why(self):
        rows, _, _ = run(World(runs=run_times() + [self.BAD_ENGINE], ded=self.BAD_MEMORY), None, T0)
        alone = {"panels": {"machine": {"gpus": rows["gpus"].as_dict()}}}
        full = "\n".join(d.draw(alone, size="full", width=200, now=T0))
        self.assertIn("Intel(R) Graphics busy could not be read 128 MiB memory, in use could not be read", full)
        self.assertIn(f"part could not be read\n          ({d.WIN_GPU_SAMPLE_BAD})", full)
        compact = "\n".join(d.draw(alone, size="compact", width=160, now=T0))  # 80 folds the row to "+2 more"
        self.assertIn("part could not be read", compact)
        for text in (full, compact):
            self.assertNotRegex(text, r"Graphics \d")  # no busy share drawn as a whole figure
            self.assertNotIn(" 0 B", text)
            self.assertNotIn("busy at the next read", text)
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            self.assertIn('else if (g.busy_unread) parts.push("busy could not be read")', f.read())


class Drawn(unittest.TestCase):
    def snap(self, rows):
        return {"panels": {"machine": {k: a.as_dict() for k, a in rows.items()}}}

    def test_G15_1_the_terminal_and_the_page_say_a_gpus_busy_figure_is_at_the_next_read(self):
        rows, keep, _ = run(World(), None, T0)
        first = "\n".join(d.draw(self.snap(rows), size="full", width=120, now=T0))
        self.assertIn("Intel(R) Graphics busy at the next read 0 B of 128 MiB", first)
        rows2, _, _ = run(World(runs=run_times(extra=8_000_000)), keep, T0 + 4)
        self.assertIn("Intel(R) Graphics 20% 0 B of 128 MiB", "\n".join(d.draw(self.snap(rows2), size="full", width=120,
                                                                              now=T0 + 4)))
        refused_rows, _, _ = run(World(runs=refused()), None, T0)  # memory in use not read: said in words, why beside
        alone = {"panels": {"machine": {"gpus": refused_rows["gpus"].as_dict()}}}  # the GPU row alone: room for its why
        text = "\n".join(d.draw(alone, size="full", width=200, now=T0))  # where it fits; else "+1 more on the page"
        self.assertIn("Intel(R) Graphics 128 MiB memory, in use could not be read", text)
        self.assertIn(f"part could not be read\n          ({d.WIN_COUNTERS_REFUSED_SHORT})", text)  # D110; D114: its short form
        self.assertNotIn("?", text)
        self.assertNotIn(" 0 B", text)  # never a zero for what was not read
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            page = f.read()
        self.assertIn('parts.push("busy at the next read")', page)
        self.assertIn('bytes(g.vram_total) + " memory, in use " + (g.vram_unread ? "could not be read" : "not given")', page)

    def test_G3_9_everywhere_a_gpus_memory_in_use_not_read_is_said_in_words_never_a_mark_or_a_zero(self):
        """Linux's kernel too: memory in use that could not be read says so (its file named beside, G5.11); a card
        whose kernel gives no such figure says it is not given."""
        for flag, words in ((True, "in use could not be read"), (False, "in use not given")):
            g = {"source": "kernel", "vendor": "AMD", "card": "card0", "busy": 37.0, "vram_used": None,
                 "vram_total": 8 * 1024 * MiB}
            if flag:
                g["vram_unread"] = True
            snap = {"panels": {"machine": {"gpus": {"answer": d.VALUE, "value": [g], "why": "", "at": T0}}}}
            text = "\n".join(d.draw(snap, size="full", width=120, now=T0))
            self.assertIn(f"AMD 37% 8.0 GiB memory, {words}", text)
            self.assertNotIn("?", text)


if __name__ == "__main__":
    import finish
    finish.main()
