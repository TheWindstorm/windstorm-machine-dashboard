"""G3.9: GPUs, from nvidia-smi (a stand-in of the test's own, never this machine's) and from the kernel's files."""
import json
import os
import sys
import subprocess
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import standin  # noqa: E402  G1.7: one program of a test's own, on every system

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

T0 = 1_800_000_000.0
QUERY = "0, Planted GPU 90, 14, 2986, 32607, 42, 65.58, 30, 1582, 3105\n1, Planted GPU 10, 0, 5, 8192, 35, [N/A], [N/A], 210, 1800\n"
LIMITS = """==============NVSMI LOG==============

Attached GPUs                                          : 2
GPU 00000000:02:00.0
    Temperature
        GPU Current Temp                               : 42 C
        GPU T.Limit Temp                               : 48 C
        GPU Shutdown T.Limit Temp                      : -5 C
        GPU Slowdown T.Limit Temp                      : -2 C
        GPU Max Operating T.Limit Temp                 : 0 C
        GPU Target Temperature                         : N/A

GPU 00000000:03:00.0
    Temperature
        GPU Current Temp                               : 35 C
        GPU Shutdown Temp                              : 96 C
        GPU Slowdown Temp                              : 93 C
        GPU Max Operating Temp                         : 87 C
"""


class Gpus(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = tempfile.mkdtemp()
        self.bin = tempfile.mkdtemp()
        self.calls = os.path.join(self.bin, "calls.log")

    def stand_in(self, body):
        """An nvidia-smi of the test's own, in the test's own folder: it logs its arguments and answers as told."""
        for name, text in (("query.txt", QUERY), ("limits.txt", LIMITS)):
            with open(os.path.join(self.bin, name), "w", encoding="utf-8", newline="") as f:
                f.write(text)
        standin.program(self.bin, "nvidia-smi", body, self.calls)

    def answers(self):
        """A body that says the limits to -q and the query to the rest."""
        limits, query = os.path.join(self.bin, "limits.txt"), os.path.join(self.bin, "query.txt")
        return f"with open({limits!r} if argv[:1] == ['-q'] else {query!r}, 'rb') as f:\n    say(f.read())"

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def ncalls(self, first):
        return sum(1 for c in standin.calls(self.calls) if " ".join(c["argv"]).startswith(first))

    def test_G3_9_nvidia_gpus_from_the_drivers_own_tool_with_their_own_limits(self):
        self.stand_in(self.answers())
        a = d.read_gpus(self.root, self.state, T0, path=self.bin)
        self.assertEqual(a.kind, d.VALUE)
        g0, g1 = a.value
        self.assertEqual((g0["source"], g0["name"], g0["busy"], g0["temp_c"], g0["power_w"]),
                         ("nvidia-smi", "Planted GPU 90", 14.0, 42.0, 65.58))
        self.assertEqual((g0["vram_used"], g0["vram_total"]), (2986 * 2**20, 32607 * 2**20))
        self.assertEqual((g0["tlimit_c"], g0["max_operating_tlimit_c"], g0["shutdown_tlimit_c"]), (48.0, 0.0, -5.0))
        self.assertNotIn("shutdown_c", g0)  # a newer driver's T.Limit figures are never turned into degrees
        self.assertEqual((g1["power_w"], g1["fan"], g1["shutdown_c"], g1["max_operating_c"]), (None, None, 96.0, 87.0))
        self.assertEqual(d.gpu_band(g0), ("ok", "its own"))
        self.assertEqual(d.gpu_band(g1), ("ok", "its own"))
        self.assertEqual(d.gpu_band(dict(g0, tlimit_c=6.0)), ("warm", "its own"))
        self.assertEqual(d.gpu_band(dict(g0, tlimit_c=-1.0)), ("hot", "its own"))
        self.assertEqual(d.gpu_band(dict(g0, tlimit_c=-5.0)), ("critical", "its own"))
        self.assertEqual(d.gpu_band(dict(g1, temp_c=90.0)), ("hot", "its own"))
        self.assertEqual(d.gpu_band({"temp_c": 90.0}), (None, None))  # no limit named: no band of ours on a GPU

    def test_G3_9_an_answer_whose_lines_end_crlf_is_read_as_the_same_answer(self):
        """Windows' nvidia-smi.exe may end its lines with CR LF: the same answer with those ends reads the same, both
        the query and the limits, never a value with a CR in it or a value lost."""
        self.stand_in(self.answers())
        plain = d.read_gpus(self.root, tempfile.mkdtemp(), T0, path=self.bin)
        for name, text in (("query.txt", QUERY), ("limits.txt", LIMITS)):
            with open(os.path.join(self.bin, name), "w", encoding="utf-8", newline="") as f:
                f.write(text.replace("\n", "\r\n"))
        crlf = d.read_gpus(self.root, tempfile.mkdtemp(), T0, path=self.bin)
        self.assertEqual(plain.kind, d.VALUE)
        self.assertEqual(dict(crlf.as_dict(), at=None), dict(plain.as_dict(), at=None))  # the time of each read aside
        self.assertNotIn("\\r", json.dumps(crlf.as_dict()))

    def test_G3_9_the_limits_are_asked_at_most_hourly(self):
        self.stand_in(self.answers())
        for t in (T0, T0 + 60, T0 + 3599):
            d.read_gpus(self.root, self.state, t, path=self.bin)
        self.assertEqual(self.ncalls("-q -d TEMPERATURE"), 1)
        d.read_gpus(self.root, self.state, T0 + 3600, path=self.bin)
        self.assertEqual(self.ncalls("-q -d TEMPERATURE"), 2)

    def test_G3_9_a_failing_tool_is_could_not_be_read_in_its_own_words(self):
        self.stand_in('say("Failed to initialize NVML: Driver/library version mismatch\\n"); sys.exit(9)')
        a = d.read_gpus(self.root, self.state, T0, path=self.bin)
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertEqual(a.why, "nvidia-smi exit 9: Failed to initialize NVML: Driver/library version mismatch")
        self.put("/sys/class/drm/card0/device/vendor", "0x10de\n")  # the kernel still sees the card
        b = d.read_gpus(self.root, self.state, T0, path=self.bin)
        self.assertEqual((b.kind, b.value[0]["vendor"], b.value[0]["busy"]), (d.VALUE, "NVIDIA", None))
        self.assertEqual(b.why, "nvidia-smi exit 9")  # beside a GPU that answered, the kind alone (G5.11)

    def test_G3_9_a_tool_that_does_not_answer_is_stopped_at_its_time_limit(self):
        """The stand-in is a launcher whose child sleeps 5 s (on Windows a .cmd, which starts Python as its child):
        at a limit of 0.5 s the tool says so and stops waiting well before the child would end (D88)."""
        self.stand_in("time.sleep(5)")
        t = time.monotonic()
        a = d.helper("nvidia-smi", d.NVIDIA_LIMITS_ASK, path=self.bin, timeout=0.5)
        waited = time.monotonic() - t
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "nvidia-smi did not answer in 0.5 s"))
        self.assertLess(waited, 2.0, f"waited {waited:.1f} s at a limit of 0.5 s")

    def test_G3_9_amd_and_intel_gpus_from_the_kernels_own_files(self):
        for k, v in (("vendor", "0x1002"), ("gpu_busy_percent", "37"), ("mem_info_vram_used", "1073741824"),
                     ("mem_info_vram_total", "8589934592")):
            self.put(f"/sys/class/drm/card1/device/{k}", v + "\n")
        self.put("/sys/class/drm/card1-DP-1/status", "connected\n")  # a connector, not a card
        self.put("/sys/class/drm/card1-DP-1/device/vendor", "0x1002\n")
        self.put("/sys/class/drm/card0/device/vendor", "0x1af4\n")  # a virtual display adapter: not a GPU we name
        a = d.read_gpus(self.root, self.state, T0, path=self.bin)  # no nvidia-smi in this folder
        self.assertEqual(a.value, [{"source": "kernel", "vendor": "AMD", "card": "card1", "busy": 37.0,
                                    "vram_used": 1073741824.0, "vram_total": 8589934592.0}])
        self.assertEqual(d.read_gpus(tempfile.mkdtemp(), self.state, T0, path=self.bin).kind, d.NOT_PRESENT)

    def views(self, a, now):
        """The line, compact and full sizes, and the page as its own script draws it (node, as the page test runs it)."""
        import json
        import subprocess
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": now, "panels": {"machine": {"gpus": a.as_dict()}}}
        out = {size: "\n".join(d.draw(snap, size, 200, now=now)) for size in ("line", "compact", "full")}
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "..", "page", "index.html"), encoding="utf-8") as f:
            html = f.read()
        folder = tempfile.mkdtemp()
        script, path = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(html.split("<script>", 1)[1].split("</script>", 1)[0])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d.served_snapshot(snap), f)
        r = subprocess.run([marks.node("the page's script"), os.path.join(here, "js", "page_harness.js"), script, json.dumps(["ok"]), path],
                           capture_output=True, text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr)
        out["page"] = "\n".join(json.loads(r.stdout)["texts"])
        return out

    @marks.needs_node("the page's script")
    def test_G5_11_a_gpu_that_could_not_be_read_is_said_beside_the_ones_that_were(self):
        for k, v in (("vendor", "0x1002"), ("gpu_busy_percent", "37"), ("mem_info_vram_used", "1073741824"),
                     ("mem_info_vram_total", "8589934592")):
            self.put(f"/sys/class/drm/card1/device/{k}", v + "\n")
        self.put("/sys/class/drm/card0/device/vendor", "0x10de\n")  # an NVIDIA card the kernel sees
        cases = {"fails": ('say("Failed to initialize NVML: Planted words\\n"); sys.exit(9)', "nvidia-smi exit 9"),
                 "absent": (None, "an NVIDIA GPU, and no nvidia-smi to read it")}
        for case, (body, kind) in cases.items():
            with self.subTest(case=case):
                if body is not None:
                    self.stand_in(body)
                    path = self.bin
                else:
                    path = tempfile.mkdtemp()  # no nvidia-smi in this folder
                a = d.read_gpus(self.root, self.state, T0, path=path)
                self.assertEqual(a.kind, d.VALUE)
                self.assertEqual(a.why, kind)  # the error's kind and the tool's fixed texts, never the tool's words
                v = self.views(a, T0)
                self.assertIn("part could not be read", v["compact"])
                self.assertIn(f"part could not be read\n          ({kind})", v["full"])  # D110: the reason under
                self.assertIn(kind, v["page"])
                for name, text in v.items():
                    self.assertNotIn("Planted words", text, name)

    def test_G3_9_the_busy_share_is_the_drivers_own_average_not_one_instant(self):
        """Seen on 2026-12-24: "0%" beside a card that drew 334 W. utilization.gpu is less than a second long, and one
        read in ten of a card at work gave 10% or less; the driver keeps the average of the last 14 seconds itself."""
        def said(*parts):
            return "Attached GPUs                    : 2\n" + "".join(
                f"GPU 00000000:0{i}:00.0\n    Utilization\n        GPU                      : 12 %\n    GPU Utilization Samples\n{p}"
                "    Memory Utilization Samples\n        Duration                 : 14.00 sec\n        Avg                      : 29 %\n"
                for i, p in enumerate(parts, 2))
        whole = "        Duration                 : 14.00 sec\n        Number of Samples        : 71\n        Max                      : 81 %\n        Min                      : 14 %\n        Avg                      : 59 %\n"
        none = "        Duration                 : N/A\n        Number of Samples        : N/A\n        Avg                      : N/A\n"
        self.assertEqual(d.nvidia_busy(said(whole, none)), [(59.0, 14.0), (None, None)])
        self.assertEqual(d.nvidia_busy("not of that shape"), [])
        self.assertEqual(d.nvidia_busy(said(whole, none).replace("\n", "\r\n")), [(59.0, 14.0), (None, None)])  # Windows' line ends
        busy = os.path.join(self.bin, "busy.txt")
        with open(busy, "w", encoding="utf-8") as f:
            f.write(said(whole, none))
        self.stand_in(f"if argv[-1:] == ['UTILIZATION']:\n    with open({busy!r}, 'rb') as f:\n        say(f.read())\n"
                      "    sys.exit(0)\n" + self.answers())
        a = d.read_gpus(self.root, self.state, T0, path=self.bin)
        by = {g["name"]: (g["busy"], g.get("busy_s")) for g in a.value}
        self.assertEqual(by, {"Planted GPU 90": (59.0, 14.0), "Planted GPU 10": (0.0, None)})  # no average: the instant
        v = self.views(a, T0)
        self.assertIn("Planted GPU 90 59%", v["compact"])
        self.assertIn("59% busy over 14 s", v["full"])
        if "page" in v:
            self.assertIn("59% busy over 14 s", v["page"])

    def test_G3_9_the_strongest_card_stands_first_and_one_with_no_figure_last(self):
        """Seen on 2026-12-24 beside an RTX 5090: a graphics part of the processor, of which the kernel gives nothing.
        The card with the most memory stands first, whatever order the machine names them in."""
        self.put("/sys/class/drm/card0/device/vendor", "0x8086\n")  # no figure at all
        for card, total in (("card1", 4), ("card2", 24)):
            self.put(f"/sys/class/drm/{card}/device/vendor", "0x1002\n")
            self.put(f"/sys/class/drm/{card}/device/mem_info_vram_total", f"{total * 2 ** 30}\n")
        a = d.read_gpus(self.root, self.state, T0, path=tempfile.mkdtemp())
        self.assertEqual([g["card"] for g in a.value], ["card2", "card1", "card0"])

    @marks.needs_node("the page's script")
    def test_G3_9_every_figure_the_gpu_row_read_is_drawn_and_a_gpu_with_none_says_so(self):
        gpus = [{"source": "nvidia-smi", "vendor": "NVIDIA", "name": "Planted GPU 90", "busy": 82.0,
                 "vram_used": 2.0 * 2**30, "vram_total": 32.0 * 2**30, "temp_c": 50.0, "power_w": 120.0, "fan": 41.0,
                 "clock_mhz": None, "clock_max_mhz": None},
                {"source": "kernel", "vendor": "Intel", "card": "card1", "busy": None, "vram_used": None, "vram_total": None,
                 "nothing": True}]
        v = self.views(d.Answer(d.VALUE, gpus), T0)
        self.assertIn("fan 41%", v["full"])
        for size in ("compact", "full"):
            self.assertIn("Intel (no figure from the kernel)", v[size], size)
        self.assertIn("fan 41%", v["page"])
        self.assertIn("no figure from the kernel", v["page"])
        # a figure file that is there and refuses its read is could not be read, never "no figure from the kernel"
        self.put("/sys/class/drm/card1/device/vendor", "0x8086\n")
        os.makedirs(os.path.join(self.root, "sys/class/drm/card1/device/gpu_busy_percent"))  # there; its read fails
        a = d.read_gpus(self.root, self.state, T0, path=tempfile.mkdtemp())
        self.assertEqual((a.kind, a.why), (d.VALUE, "card1 gpu_busy_percent could not be read"))
        v = self.views(a, T0)
        self.assertIn("part could not be read", v["compact"])
        self.assertIn("part could not be read\n          (card1 gpu_busy_percent could not be read)", v["full"])  # D110
        for name, text in v.items():
            self.assertNotIn("no figure from the kernel", text, name)



class Layer:
    """The Windows layer's job, as a stand-in: what the tool asked of it, and a hold that may be refused."""

    def __init__(self, refuse=None):
        self.refuse, self.asked = refuse, []

    def job(self, process):
        self.asked.append("job")
        if self.refuse:
            raise self.refuse
        return "the-job"

    def end_job(self, h):
        self.asked.append(("end_job", h))
        return True

    def close(self, h):
        self.asked.append(("close", h))


class HeldTree(unittest.TestCase):
    """D88: on Windows the helper's started tree is held by a job: ended at the limit, closed after the answer, and
    a hold that cannot be taken is said in the log and never stops the read. The road is held on every system by a
    stand-in for the layer; the real job is held on Windows by the time-limit test above and the test of the
    tool's own end below."""

    def setUp(self):
        self.bin, self.state = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.calls = os.path.join(self.bin, "calls.log")

    def ask(self, layer, body, timeout=3.0):
        standin.program(self.bin, "nvidia-smi", body, self.calls)
        with unittest.mock.patch.object(d, "IS_WINDOWS", True), unittest.mock.patch.object(d, "WIN", layer):
            return d.helper("nvidia-smi", d.NVIDIA_LIMITS_ASK, path=self.bin, timeout=timeout, log_to=self.state)

    def logged(self):
        path = os.path.join(self.state, "collector.log")
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_G3_9_at_the_limit_the_held_tree_is_ended_and_the_hold_let_go(self):
        layer = Layer()
        a = self.ask(layer, "time.sleep(5)", timeout=0.5)
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "nvidia-smi did not answer in 0.5 s"))
        self.assertEqual(layer.asked, ["job", ("end_job", "the-job"), ("close", "the-job")])

    def test_G3_9_after_an_answer_the_helpers_own_process_is_not_ended_and_the_hold_is_let_go(self):
        layer = Layer()
        a = self.ask(layer, 'say("GPU 0 answered\\n")')
        self.assertEqual((a.kind, a.value), (d.VALUE, "GPU 0 answered\n"))
        self.assertEqual(layer.asked, ["job", ("close", "the-job")])
        self.assertEqual(self.logged(), "")

    def test_G3_9_a_hold_that_cannot_be_taken_is_said_in_the_log_and_the_read_goes_on(self):
        refused = OSError(13, "Access is denied")
        refused.winerror = 5
        layer = Layer(refuse=refused)
        a = self.ask(layer, 'say("GPU 0 answered\\n")')
        self.assertEqual((a.kind, a.value), (d.VALUE, "GPU 0 answered\n"))
        self.assertEqual(layer.asked, ["job"])  # nothing to end or let go
        said = self.logged()
        self.assertIn("nvidia-smi: its started tree could not be held (PermissionError, Windows error 5)", said)  # errno 13 makes a PermissionError, as WinError(5) does
        self.assertIn("a child it starts is not ended at the time limit", said)

    @marks.windows_only("a child a helper leaves running is ended when the tool lets go of the job: the job is "
                        "Windows' own", "a job object, kill on close")
    def test_G3_9_a_child_the_helper_leaves_running_is_ended_when_the_hold_is_let_go_on_windows(self):
        """The helper answers and ends, leaving a child of its own that beats into a file, its output not held by the
        tool. helper() answers at once, and when it lets go of the job the child is ended with it (the maintainer's
        ruling of 2026-12-05: the tool leaves nothing of its own running)."""
        beat = os.path.join(self.bin, "left.txt")
        child = (f"import time\nn = 0\nwhile n < 600:\n    open({beat!r}, 'w', encoding='utf-8').write(str(n))\n"
                 "    n += 1\n    time.sleep(0.1)\n")
        standin.program(self.bin, "nvidia-smi",
                        "import subprocess\n"
                        f"subprocess.Popen([sys.executable, '-I', '-c', {child!r}], stdin=subprocess.DEVNULL, "
                        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                        f"while not __import__('os').path.exists({beat!r}):\n    time.sleep(0.05)\n"
                        "say('GPU 0 answered\\n')", self.calls)

        def beats():
            try:
                with open(beat, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return None
        t = time.monotonic()
        a = d.helper("nvidia-smi", d.NVIDIA_LIMITS_ASK, path=self.bin, timeout=20)
        self.assertEqual((a.kind, a.value), (d.VALUE, "GPU 0 answered\n"))
        self.assertLess(time.monotonic() - t, 10.0, "helper() waited on the child it left")
        time.sleep(1.0)
        after = beats()
        time.sleep(1.0)
        self.assertEqual(beats(), after, "the child the helper left still beats after helper() returned")

    @marks.windows_only("a tool that is ended ends the tree its helper started: the job is Windows' own",
                        "a job object, kill on close")
    def test_G3_9_the_tools_own_end_ends_the_helpers_tree_on_windows(self):
        """A tool that ends mid-wait (here: a Python that runs helper() and is ended) ends the tree it started: the
        launcher's child stops beating within a second (KILL_ON_JOB_CLOSE)."""
        beat = os.path.join(self.bin, "beat.txt")
        standin.program(self.bin, "nvidia-smi", f"n = 0\nwhile n < 600:\n    with open({beat!r}, 'w') as f:\n"
                        "        f.write(str(n))\n    n += 1\n    time.sleep(0.1)", self.calls)
        tool = os.path.join(self.bin, "tool.py")
        with open(tool, "w", encoding="utf-8") as f:
            f.write(f"import sys\nsys.path.insert(0, {os.path.dirname(os.path.abspath(__file__))!r})\n"
                    "import machine_guard\n"
                    f"sys.path.insert(0, {os.path.dirname(os.path.abspath(d.__file__))!r})\n"
                    "import dashboard as d\n"
                    f"d.helper('nvidia-smi', d.NVIDIA_LIMITS_ASK, path={self.bin!r}, timeout=60)\n")

        def beats():
            try:
                with open(beat, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return None
        said = os.path.join(self.bin, "tool-stderr.txt")
        err = open(said, "wb")  # closed in the cleanup below, after the tool has ended
        p = subprocess.Popen([sys.executable, "-I", tool], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=err)

        def end_tool():  # the test ends the tool it started, by its own handle, whatever happened
            if p.poll() is None:
                p.kill()
            try:
                p.wait(10)
            finally:
                err.close()
        self.addCleanup(end_tool)

        def why():
            """What the failure carries: the tool's state and exit code, its stderr's last lines, the stand-in's log."""
            code = p.poll()
            err.flush()
            with open(said, encoding="utf-8", errors="backslashreplace") as f:
                tail = f.read().splitlines()[-15:]
            started = "\n".join(json.dumps(c) for c in standin.calls(self.calls)) or "(no start)"
            return (f"\nthe tool: {'still running' if code is None else f'ended, exit {code}'}"
                    "\nits stderr, last lines:\n" + ("\n".join(tail) or "(nothing)") +
                    "\nthe stand-in's calls.log:\n" + started)
        t = time.monotonic()
        while beats() in (None, "", "0", "1") and time.monotonic() - t < 20:
            time.sleep(0.1)
        if beats() in (None, ""):
            self.fail("the launcher's child never beat" + why())
        p.kill()
        p.wait(10)
        time.sleep(1.0)
        after_end = beats()
        time.sleep(1.0)
        self.assertEqual(beats(), after_end, "the launcher's child still beats after the tool's end")


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
