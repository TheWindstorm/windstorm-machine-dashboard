"""G2: the collector, its lock, its freshness check, its kept counters and the files it writes."""
import json
import os
import shutil
import stat
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

T0 = 1_800_000_000.0
# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
PLANTED = {"platform": "linux", "uid": 4242}

def planted_units(hz):
    """The planted Linux machine's clock tick and page size. The collector asks os.sysconf for them, which
    Windows' Python does not have (seen on GitHub's Windows runner: the processes read "could not be read");
    here they are the planted machine's own, on every system."""
    return unittest.mock.patch.object(os, "sysconf", {"SC_CLK_TCK": hz, "SC_PAGE_SIZE": 4096}.__getitem__,
                                      create=True)


def planted_show(*a, **k):
    """show runs the collector: on a planted machine the collector is handed the planted platform and user number."""
    real = d.collect
    with unittest.mock.patch.object(d, "collect", lambda *x, **y: real(*x, **dict(PLANTED, **y))):
        return d.show(*a, **k)


class Collector(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        self.put("/proc/stat", "cpu  100 0 100 700 100 0 0 0\ncpu0 100 0 100 700 100 0 0 0\n")
        self.put("/proc/uptime", "50.0 10.0\n")

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def snap(self):
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_G2_2_every_value_carries_its_age(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        s = self.snap()
        self.assertEqual((s["tool"], s["format"], s["at"]), ("windstorm-machine-dashboard", 1, T0))
        rows = s["panels"]["machine"]
        self.assertIn("uptime", rows)
        for name, row in rows.items():
            self.assertIn(row["answer"], d.KINDS, name)
            self.assertIsInstance(row["at"], (int, float), name)
        self.assertEqual(rows["uptime"]["value"], 50.0)
        self.assertEqual(rows["power"]["answer"], d.NOT_PRESENT)  # a planted root with nothing: not drawn, not empty

    def test_G2_3_the_collector_keeps_counters_across_runs_for_a_window_of_three_seconds(self):
        d.collect(self.root, self.folder, path="", now=T0, **PLANTED)
        self.assertEqual(self.snap()["panels"]["machine"]["cpu_busy"]["answer"], d.NEXT_READ)  # D94: one reading
        self.put("/proc/stat", "cpu  150 0 150 750 100 0 0 0\ncpu0 150 0 150 750 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 1, force=True, **PLANTED)  # too close: no rate, and the first readings stay
        busy = self.snap()["panels"]["machine"]["cpu_busy"]
        self.assertEqual(busy["answer"], d.NEXT_READ)
        self.assertIn("1.0 s apart", busy["why"])
        self.put("/proc/stat", "cpu  200 0 200 800 100 0 0 0\ncpu0 200 0 200 800 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 4, force=True, **PLANTED)
        busy = self.snap()["panels"]["machine"]["cpu_busy"]
        self.assertEqual((busy["answer"], busy["value"]["total"], busy["window_s"]), (d.VALUE, 66.7, 4.0))
        self.put("/proc/stat", "cpu  300 0 300 900 100 0 0 0\ncpu0 300 0 300 900 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 4 + d.MAX_WINDOW + 1, force=True, **PLANTED)  # the kept readings are too old
        self.assertEqual(self.snap()["panels"]["machine"]["cpu_busy"]["answer"], d.NEXT_READ)
        self.put("/proc/stat", "cpu  400 0 400 1000 100 0 0 0\ncpu0 400 0 400 1000 100 0 0 0\n")
        d.collect(self.root, self.folder, path="", now=T0 + 4 + d.MAX_WINDOW + 5, force=True, **PLANTED)  # a new window from that run
        self.assertEqual(self.snap()["panels"]["machine"]["cpu_busy"]["answer"], d.VALUE)

    def test_G2_13_a_file_held_past_the_limit_ends_the_run_with_words_and_the_old_rows_stand(self):
        for name, moved in (("snapshot.json", []), ("views.json", ["snapshot.json"])):
            with self.subTest(held=name):
                for left in os.listdir(self.folder) if os.path.isdir(self.folder) else []:
                    os.unlink(os.path.join(self.folder, left))
                self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
                real = d._replace

                def replace(a, b):
                    if os.path.basename(b) == name:
                        raise d.Held(13, "injected", b)  # what _replace raises past its limit on Windows
                    return real(a, b)

                def at(n):
                    with open(os.path.join(self.folder, n), encoding="utf-8") as f:
                        return json.load(f)["at"]
                with unittest.mock.patch.object(d, "_replace", replace):
                    word = d.collect(self.root, self.folder, path="", now=T0 + 10, **PLANTED)
                self.assertEqual((word, word.why), ("held", name))
                self.assertEqual([n for n in ("snapshot.json", "views.json") if at(n) == T0 + 10], moved)
                self.assertEqual([n for n in os.listdir(self.folder) if n.endswith(".tmp")], [])
                with open(os.path.join(self.folder, "collector.log"), encoding="utf-8") as f:
                    self.assertIn(f"{name} could not be replaced", f.read())
                said = d.collect_said(word, self.folder)
                self.assertTrue(said.startswith(f"held: {name} "), said)
                for part in ("the rows before it stand, with their own age", "next: nothing to do"):
                    self.assertIn(part, said)
                self.assertEqual(d.collect(self.root, self.folder, path="", now=T0 + 20, **PLANTED), "written")
                with open(os.path.join(self.folder, "collector.log"), encoding="utf-8") as f:
                    self.assertNotIn("ended before it finished", f.read())  # that run ended by itself, and said so

    def test_G2_7_a_fresh_snapshot_starts_no_run(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        self.put("/proc/uptime", "99.0 10.0\n")
        self.assertEqual(d.collect(self.root, self.folder, path="", interval=5, now=T0 + 4.9, **PLANTED), "fresh")
        self.assertEqual(self.snap()["panels"]["machine"]["uptime"]["value"], 50.0)
        self.assertEqual(d.collect(self.root, self.folder, path="", interval=5, now=T0 + 5, **PLANTED), "written")
        self.assertEqual(self.snap()["panels"]["machine"]["uptime"]["value"], 99.0)
        # a snapshot from the future (a clock set back) is not fresh
        self.assertEqual(d.collect(self.root, self.folder, path="", interval=5, now=T0 - 60, **PLANTED), "written")

    @marks.unix_only("the lock is held here with fcntl",
                     "fcntl's lock",
                     windows_twin="test_G15_2_collect_held_by_another_run_is_busy_and_names_its_pid_and_program")
    def test_G2_4_one_collector_at_a_time(self):
        os.makedirs(self.folder)
        lock = os.path.join(self.folder, "collector.lock")
        fd = os.open(lock, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "busy")
            self.assertFalse(os.path.exists(os.path.join(self.folder, "snapshot.json")))
        finally:
            os.close(fd)
        with open(lock, "w", encoding="utf-8") as f:
            f.write("424242")  # a run that ended before it finished left its number
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0), "written")
        with open(os.path.join(self.folder, "collector.log"), encoding="utf-8") as f:
            self.assertIn("process 424242) ended before it finished", f.read())
        with open(lock, encoding="utf-8") as f:
            self.assertEqual(f.read(), "")  # a run that finished leaves the lock file empty

    @marks.unix_only("the state folder 700 and its files 600 are POSIX modes",
                     "POSIX modes",
                     windows_twin="test_G15_2_no_mode_is_set_on_windows")
    def test_G2_8_the_state_folder_is_700_and_its_files_600(self):
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "collector.lock"), "w", encoding="utf-8") as f:
            f.write("424242")  # so this run writes a log line too
        d.collect(self.root, self.folder, path="", now=T0)
        self.assertEqual(sorted(os.listdir(self.folder)),
                         ["collector.lock", "collector.log", "counters.json", "drive-temperatures.json",
                          "jobs.json", "snapshot.json", "views.json"])
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        for name in sorted(os.listdir(self.folder)):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.folder, name)).st_mode), 0o600, name)
        os.chmod(self.folder, 0o755)  # widened by hand: the next run narrows it again
        d.collect(self.root, self.folder, path="", now=T0 + 10)
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)


class Fences(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(os.path.join(self.root, "proc"))
        with open(os.path.join(self.root, "proc/uptime"), "w", encoding="utf-8") as f:
            f.write("5.0 1.0\n")

    def outside(self, text):
        p = os.path.join(tempfile.mkdtemp(), "elsewhere.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)
        return p

    def test_G2_10_a_state_folder_that_is_not_the_persons_is_refused_and_nothing_is_written(self):
        real = d._mine  # whose the folder is, by the system's own way (_owner on Unix, Windows' owner there)
        try:
            d._mine = lambda path: False
            self.assertEqual(d.collect(self.root, self.folder, now=T0, path="", **PLANTED), "refused")
            self.assertEqual(os.listdir(self.folder), [])

            def cannot(path):
                raise PermissionError(13, "refused")
            d._mine = cannot
            self.assertEqual(d.collect(self.root, self.folder, now=T0, path="", **PLANTED), "refused")
            self.assertEqual(os.listdir(self.folder), [])
        finally:
            d._mine = real

    def test_G2_10_a_state_folder_an_access_entry_refuses_to_make_is_refused_with_its_class(self):
        """G2.10 on every system: making the state folder raises PermissionError (EACCES, "Access is denied"), as
        Windows answers a parent whose access entry refuses a new folder. The error is INJECTED: this proves the
        refusal and its class, not that a real access rule on Windows reaches this call (owed before 0.2.0)."""
        import errno
        parent = tempfile.mkdtemp()
        folder = os.path.join(parent, "state")
        real = os.makedirs
        target = os.path.normcase(os.path.abspath(folder))

        def denied(path, *a, **k):  # the access entry: no new folder in this parent
            if os.path.normcase(os.path.abspath(os.fsdecode(path))) == target:
                raise PermissionError(errno.EACCES, "Access is denied", os.fsdecode(path))
            return real(path, *a, **k)
        with unittest.mock.patch("os.makedirs", denied):
            word = d.collect(self.root, folder, now=T0, path="", **PLANTED)
        self.assertEqual((word, word.why, os.listdir(parent)), ("refused", "PermissionError", []))

    @marks.unix_only("a refusal is planted by mode 000 or 500, which Windows does not refuse by",
                     "a refusal planted by a mode",
                     windows_twin="test_G2_10_a_state_folder_an_access_entry_refuses_to_make_is_refused_with_its_class")
    def test_G2_10_a_state_folder_that_cannot_be_made_is_refused_with_its_class(self):
        spot = self.outside("a file where the folder should be")
        word = d.collect(self.root, spot, now=T0, path="")
        self.assertEqual((word, word.why), ("refused", "FileExistsError"))
        word = d.collect(self.root, os.path.join(spot, "state"), now=T0, path="")  # a parent that is a file
        self.assertEqual((word, word.why), ("refused", "NotADirectoryError"))
        with open(spot, encoding="utf-8") as f:
            self.assertEqual(f.read(), "a file where the folder should be")
        if os.getuid() != 0:  # root makes folders where a 500 parent refuses others
            parent = tempfile.mkdtemp()
            os.chmod(parent, 0o500)
            try:
                word = d.collect(self.root, os.path.join(parent, "state"), now=T0, path="")
                self.assertEqual((word, word.why, os.listdir(parent)), ("refused", "PermissionError", []))
            finally:
                os.chmod(parent, 0o700)
        import contextlib
        import io
        old = os.environ.get("XDG_DATA_HOME")
        out = io.StringIO()
        try:
            os.environ["XDG_DATA_HOME"] = spot
            with contextlib.redirect_stdout(out):
                code = d.main(["dashboard.py", "collect"])
        finally:
            os.environ.pop("XDG_DATA_HOME") if old is None else os.environ.__setitem__("XDG_DATA_HOME", old)
        self.assertEqual((code, out.getvalue()),
                         (3, f"refused: the state folder {spot}/{d.NAME} could not be made (NotADirectoryError); nothing "
                             f"was written; next: put a folder of your own at {spot}/{d.NAME}\n"))
        self.assertEqual(d.REFUSED_EXIT, 3)  # its own code, so the mod writes no mark into a folder it refused (G10.15)
        self.assertIn('else REFUSED_EXIT if word == "refused" else BUSY_EXIT', d.__loader__.get_source("dashboard"))  # both forms

    @marks.unix_only("the state folder is under ~/.local/share on Linux",
                     "the state folder's place on Linux",
                     windows_twin="test_G15_2_the_state_folder_is_under_local_app_data")
    def test_G10_15_every_word_collect_ends_on_names_what_happened_and_the_one_next_step(self):
        """The skill's text tells the agent to paste what collect printed, whole (G10.15): so each word says what
        happened and one next step, in the form "word: what happened; next: step"."""
        folder = "/home/me/.local/share/" + d.NAME
        made = d.Word("refused", "NotADirectoryError")
        words = ["fresh", "written", "busy", d.Word("busy", "held by process 7 (python3)"), "unlocked",
                 d.Word("refused", ""), made]
        for w in words:
            said = d.collect_said(w, folder)
            self.assertTrue(said.startswith(f"{w}: "), said)
            self.assertEqual(said.count("; next: "), 1, said)
            self.assertNotIn("\n", said)
            self.assertTrue(said.split("; next: ")[1].strip(), said)
        self.assertIn(f"read {folder}/collector.log", d.collect_said("unlocked", folder))
        self.assertIn("(NotADirectoryError)", d.collect_said(made, folder))
        src = d.__loader__.get_source("dashboard")
        main = src[src.index('    if argv[1:2] == ["collect"]:'):src.index('    if argv[1:2] == ["page"]:')]
        self.assertEqual(main.count("print("), 1)
        self.assertIn("print(collect_said(word, state_folder()))", main)

    @marks.unix_only("the lock is held here with fcntl and its holder named from /proc",
                     "fcntl's lock",
                     windows_twin="test_G15_2_the_holder_reads_in_three_answers_and_is_never_free")
    def test_G10_15_busy_names_the_locks_holder_with_three_answers(self):
        os.makedirs(self.folder)
        lock = os.path.join(self.folder, "collector.lock")
        with open(lock, "w", encoding="utf-8") as f:
            f.write("4242")
        fd = os.open(lock, os.O_RDWR)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # another run holds the lock
        try:
            os.makedirs(os.path.join(self.root, "proc/4242"))
            with open(os.path.join(self.root, "proc/4242/comm"), "w", encoding="utf-8") as f:
                f.write("python3\n")
            word = d.collect(self.root, self.folder, now=T0, path="")
            self.assertEqual((word, word.why), ("busy", "held by process 4242 (python3)"))
            said = d.collect_said(word, self.folder)
            self.assertIn("held by process 4242 (python3)", said)
            self.assertIn("next: ask again in a minute; if the same process still holds it then, that run is stuck; "
                          "whether to end it is the person's own decision, never an agent's (it may be the page's own "
                          "program, or a run they started by hand); this tool ends nothing", said)
            with open(lock, "w", encoding="utf-8") as f:
                f.write("")
            word = d.collect(self.root, self.folder, now=T0, path="")
            self.assertEqual(word.why, "held, with no holder named")
            with open(lock, "w", encoding="utf-8") as f:
                f.write("777")  # a number with no process of it
            self.assertEqual(d.collect(self.root, self.folder, now=T0, path="").why, "held, with no holder named")
            import shutil
            shutil.rmtree(os.path.join(self.root, "proc"))  # a machine with no /proc at all (a Mac): not "no holder"
            with open(lock, "w", encoding="utf-8") as f:
                f.write("4242")
            self.assertEqual(d.collect(self.root, self.folder, now=T0, path="").why,
                             "held; its holder could not be read")
            real = d._lock_holder_name
            d._lock_holder_name = lambda root, pid: (_ for _ in ()).throw(OSError("unreadable"))
            try:
                with open(lock, "w", encoding="utf-8") as f:
                    f.write("4242")
                self.assertEqual(d.collect(self.root, self.folder, now=T0, path="").why,
                                 "held; its holder could not be read")
            finally:
                d._lock_holder_name = real
        finally:
            os.close(fd)
        self.assertEqual(d.BUSY_EXIT, 4)
        self.assertIn('else BUSY_EXIT if word == "busy"', d.__loader__.get_source("dashboard"))

    def test_G2_10_a_lock_or_a_log_that_is_a_link_is_never_followed(self):
        os.makedirs(self.folder)
        target = self.outside("keep these bytes")
        marks.link(target, os.path.join(self.folder, "collector.lock"))
        self.assertEqual(d.collect(self.root, self.folder, now=T0, path="", **PLANTED), "unlocked")
        with open(target, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep these bytes")
        os.remove(os.path.join(self.folder, "collector.lock"))
        with open(os.path.join(self.folder, "collector.lock"), "w", encoding="utf-8") as f:
            f.write("424242")  # so the run writes a log line
        target2 = self.outside("and these")
        os.remove(os.path.join(self.folder, "collector.log")) if os.path.exists(os.path.join(self.folder, "collector.log")) else None
        marks.link(target2, os.path.join(self.folder, "collector.log"))
        self.assertEqual(d.collect(self.root, self.folder, now=T0, path="", **PLANTED), "written")
        with open(target2, encoding="utf-8") as f:
            self.assertEqual(f.read(), "and these")

    @marks.unix_only("the lock is held here with fcntl",
                     "fcntl's lock",
                     windows_twin="test_G15_2_held_is_busy_and_any_other_refusal_is_an_error_never_free")
    def test_G2_11_only_another_run_is_busy_and_any_other_lock_error_is_said(self):
        import errno
        import types
        real = d.fcntl

        def raising(err):
            def flock(fd, how):
                raise OSError(err, os.strerror(err))
            return types.SimpleNamespace(flock=flock, LOCK_EX=real.LOCK_EX, LOCK_NB=real.LOCK_NB)
        try:
            d.fcntl = raising(errno.EWOULDBLOCK)
            self.assertEqual(d.collect(self.root, self.folder, now=T0, path=""), "busy")
            d.fcntl = raising(errno.ENOLCK)  # a file system with no locks: never "busy" for ever
            self.assertEqual(d.collect(self.root, self.folder, now=T0, path=""), "unlocked")
            with open(os.path.join(self.folder, "collector.log"), encoding="utf-8") as f:
                self.assertIn("the lock could not be taken (OSError)", f.read())
            self.assertFalse(os.path.exists(os.path.join(self.folder, "snapshot.json")))
        finally:
            d.fcntl = real

    # The tool's own work on its own folder and files, not a read of the machine: a fault there is the run's.
    OWN = frozenset({"collect", "collect_machine", "fenced", "own_folder", "_folder_mode", "_owner", "_narrow", "clear_litter",
                     "read_json", "read_own", "who_wrote", "write_whole", "_replace", "newer_at_work", "version_key",
                     "_mine", "_reparse", "_open_lock", "_open_no_link", "_lock_take", "_lock_drop", "_head",
                     "_win", "_msvcrt"})  # G15.2: Windows' own folder and lock work

    def test_G2_9_a_read_that_raises_is_its_own_rows_answer_and_the_rest_land(self):
        """Every function of the tool but its own folder and file work raises in turn; each time the run is written,
        the raising read's row says so by the error's class, and the error's text is nowhere."""
        import inspect
        everyone = sorted(n for n, f in vars(d).items() if inspect.isfunction(f) and f.__module__ == d.__name__)
        self.assertGreater(len(everyone), 60)
        self.assertEqual(self.OWN - set(everyone), set())  # a name gone from the tool leaves this list too
        for name in everyone:
            if name in self.OWN:
                continue
            real = getattr(d, name)

            def broken(*a, **k):
                raise ValueError("/a/path/PLANTED-PATH-MARK should never be shown")
            folder = os.path.join(tempfile.mkdtemp(), "state")
            try:
                setattr(d, name, broken)
                self.assertEqual(d.collect(self.root, folder, now=T0, path="", **PLANTED), "written", name)
            finally:
                setattr(d, name, real)
            for n in os.listdir(folder):
                with open(os.path.join(folder, n), encoding="utf-8") as f:
                    self.assertNotIn("PLANTED-PATH-MARK", f.read(), name)
        real = d.read_load
        try:
            d.read_load = lambda root: 1 / 0
            d.collect(self.root, self.folder, now=T0, path="", **PLANTED)
        finally:
            d.read_load = real
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            rows = json.load(f)["panels"]["machine"]
        self.assertEqual((rows["load"]["answer"], rows["load"]["why"]), (d.UNREADABLE, "the read failed (ZeroDivisionError)"))
        self.assertEqual(rows["uptime"]["value"], 5.0)
        os.makedirs(os.path.join(self.root, "proc"), exist_ok=True)
        with open(os.path.join(self.root, "proc/diskstats"), "w", encoding="utf-8") as f:
            f.write("   8 0 sda 1 0 x 0 1 0 8 0 0 0 0\n")  # a field the reader converts is not a number
        self.assertEqual(d.disk_counters(self.root).value, {})
class TwoVersions(unittest.TestCase):
    """G2.12: two versions of the tool, one state folder: the newer at work keeps it; the older writes nothing."""
    setUp, put, snap = Collector.setUp, Collector.put, Collector.snap

    def as_version(self, v, now, **k):
        kept, d.VERSION = d.VERSION, v
        try:
            return d.collect(self.root, self.folder, path="", now=now, **dict(PLANTED, **k))
        finally:
            d.VERSION = kept

    def listing(self):
        out = {}
        for w, ds, fs in os.walk(self.folder):
            for n in ds + fs:
                st = os.lstat(os.path.join(w, n))
                out[os.path.relpath(os.path.join(w, n), self.folder)] = (st.st_size, st.st_mtime_ns, st.st_mode)
        return out

    def test_G2_12_a_version_is_dotted_numbers_of_any_length_and_a_prefix_is_older(self):
        order = ["0.0.9", "0.1", "0.1.0", "0.1.0.1", "0.1.1", "0.2", "1.0", "10.0"]
        keys = [d.version_key(v) for v in order]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), len(keys))
        for bad in ("0.1.0rc1", "0.1.0-dev", "v0.1.0", "", "1..2", ".1", "1.", None, 3, "0.1.0 ", "١.٢"):
            self.assertIsNone(d.version_key(bad), repr(bad))

    def test_G2_12_the_older_writes_nothing_while_the_newer_is_at_work_and_takes_over_after_stale_s(self):
        self.assertEqual(self.as_version("0.1.0.1", T0), "written")  # a four-part patch version is the newer
        self.assertEqual(self.snap()["version"], "0.1.0.1")
        os.unlink(os.path.join(self.folder, "collector.lock"))  # so even opening the lock would show: it makes it
        before = self.listing()
        for dt in (6, 30, d.STALE_S - 1):
            w = self.as_version("0.1.0", T0 + dt)
            self.assertEqual(w, "newer")
            self.assertEqual(w.why[0], "0.1.0.1")
            self.assertEqual(self.listing(), before, dt)  # no lock opened, no log, no litter cleared: nothing at all
            w = self.as_version("0.1.0", T0 + dt, force=True)  # also when asked with --now
            self.assertEqual((w, self.listing()), ("newer", before))
        self.assertEqual(self.as_version("0.1.0", T0 + d.STALE_S), "written")  # stale: taken over
        self.assertEqual(self.snap()["version"], "0.1.0")
        self.assertEqual(self.as_version("0.1.0.1", T0 + d.STALE_S + 6), "written")  # the newer never stands down
        self.assertEqual(self.as_version("0.1.0", T0 + d.STALE_S + 12), "newer")

    def test_G2_12_a_snapshot_that_is_not_a_newer_versions_at_work_holds_nothing(self):
        os.makedirs(self.folder, mode=0o700)
        path = os.path.join(self.folder, "snapshot.json")
        cases = [("a future-dated one", {"version": "9.0", "at": T0 + 3600}),
                 ("a version with a letter", {"version": "9.0.0rc1", "at": T0 - 10}),
                 ("another tool's", {"version": "9.0", "at": T0 - 10, "tool": "another-tool"}),
                 ("a time that is not a number", {"version": "9.0", "at": True}),
                 ("an older one", {"version": "0.0.1", "at": T0 - 10}),
                 ("the same version", {"version": "0.1.0", "at": T0 - 10})]
        for name, head in cases:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(dict({"tool": d.NAME, "format": 99}, **head), f)
            self.assertEqual(self.as_version("0.1.0", T0), "written", name)

    def test_G2_12_two_runs_together_end_the_same_way_through_the_check_under_the_lock(self):
        self.assertEqual(self.as_version("0.1.0", T0 - 600), "written")  # an old snapshot: the first check passes
        newer = {"tool": d.NAME, "version": "9.0.0", "format": 2, "at": T0 - 1}
        real = d._lock_take

        def take(fd):  # a newer run finished between this run's first check and its lock (fcntl's or Windows')
            with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
                json.dump(newer, f)
            return real(fd)
        d._lock_take = take
        self.addCleanup(setattr, d, "_lock_take", real)
        with open(os.path.join(self.folder, "collector.lock"), "rb") as f:
            lock_before = f.read()
        self.assertEqual(self.as_version("0.1.0", T0), "newer")
        self.assertEqual(self.snap(), newer)
        with open(os.path.join(self.folder, "collector.lock"), "rb") as f:
            self.assertEqual(f.read(), lock_before)  # no process number written

    def test_G2_12_the_newer_word_is_a_numbered_block_and_its_exit_is_6(self):
        said = d.collect_said(d.Word("newer", ("9.0.0", 42.0)), self.folder)
        lines = said.split("\n")
        self.assertEqual(lines[0], f"newer: version 9.0.0 of this dashboard wrote here 42 s ago; this copy is version "
                                   f"{d.VERSION}, so it read nothing and wrote nothing.")
        self.assertEqual(lines[1], "1. Restart this session to see the dashboard of version 9.0.0.")
        self.assertTrue(lines[2].startswith(f"2. If a restart changes nothing, version {d.VERSION} is the one installed"))
        real = d.collect
        d.collect = lambda *a, **k: d.Word("newer", ("9.0.0", 42.0))
        self.addCleanup(setattr, d, "collect", real)
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(d.main(["dashboard.py", "collect"]), d.NEWER_EXIT)
        self.assertEqual(d.NEWER_EXIT, 6)
        self.assertEqual(out.getvalue().rstrip("\n").split("\n")[-1], lines[-1])  # the block is the last thing printed

    def test_G2_12_an_older_show_draws_a_known_format_and_says_the_block_for_an_unknown_one(self):
        self.assertEqual(self.as_version("9.0.0", T0), "written")  # format 1, a newer version
        code, lines = planted_show(self.root, self.folder, size="compact", width=100, now=T0 + 10, path="")
        self.assertEqual(code, d.NEWER_EXIT)
        self.assertTrue(any("Machine" in ln for ln in lines), lines)  # drawn as it is
        self.assertTrue(lines[-1].startswith("2. If a restart changes nothing"), lines)  # and the exit's why, last
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            snap = json.load(f)
        snap["format"] = 99
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump(snap, f)
        code, lines = planted_show(self.root, self.folder, size="compact", width=100, now=T0 + 10, path="")
        self.assertEqual(code, d.NEWER_EXIT)
        self.assertTrue(lines[0].startswith("newer: version 9.0.0 of this dashboard wrote here"), lines)
        self.assertTrue(lines[-1].startswith("2. If a restart changes nothing"))

    def test_G2_12_the_newer_asking_one_second_after_the_olders_write_writes(self):
        self.assertEqual(self.as_version("0.1.0", T0), "written")
        self.assertEqual(self.as_version("0.1.0.1", T0 + 1), "written")  # an older version's snapshot is never fresh
        self.assertEqual(self.snap()["version"], "0.1.0.1")
        self.assertEqual(self.as_version("0.1.0.1", T0 + 2), "fresh")  # its own is

    def test_G2_12_two_timers_in_phase_end_with_the_newer_holding_from_its_first_look(self):
        seen = []
        for k in range(12):  # the older writes every 10 s, the newer asks 3 s after each
            seen.append((self.as_version("0.1.0", T0 + 10 * k), self.as_version("0.1.1", T0 + 10 * k + 3)))
        self.assertEqual(seen, [("written", "written")] + [("newer", "written")] * 11)
        self.assertEqual(self.snap()["version"], "0.1.1")

    def test_G2_12_a_snapshot_whose_version_is_no_version_is_never_fresh(self):
        os.makedirs(self.folder, mode=0o700)
        for name, head in (("none", {}), ("a word", {"version": "x"}), ("a number", {"version": 1}),
                           ("past the bound", {"version": "9" * 5000})):
            with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
                json.dump(dict({"tool": d.NAME, "format": d.FORMAT, "at": T0 - 1}, **head), f)
            self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written", name)
            self.assertEqual(self.snap()["version"], d.VERSION, name)

    def test_G2_12_a_version_past_32_characters_is_no_version_and_never_ends_a_run(self):
        self.assertEqual(d.VERSION_MOST, 32)
        self.assertIsNotNone(d.version_key("1." * 15 + "12"))  # 32 characters
        self.assertIsNone(d.version_key("1." * 16 + "1"))  # 33
        self.assertIsNone(d.version_key("9" * 5000))  # past Python's own digit limit: no error, no version
        os.makedirs(self.folder, mode=0o700)
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump({"tool": d.NAME, "format": 2, "version": "9" * 5000, "at": T0 - 1}, f)
        self.assertIsNone(d.newer_at_work(d.read_json(os.path.join(self.folder, "snapshot.json")), T0))
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")

    def test_G2_12_the_snapshot_carries_the_scripts_own_version(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        self.assertEqual(self.snap()["version"], d.VERSION)
        self.assertIsNotNone(d.version_key(d.VERSION))
        with open(os.path.join(self.folder, "views.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["version"], d.VERSION)  # the head an older mod reads, whatever the format



CHANGED = ("a change here changes what an already released version relies on: a version beside it reads these names, "
           "numbers and places as they are written today")


class NotKnown(unittest.TestCase):
    """G2.15: a snapshot that is there and could not be read is never taken for none: whether a newer version is at
    work is then told by the file's own time, which is read without opening it."""
    setUp, put, snap = Collector.setUp, Collector.put, Collector.snap

    def planted(self, age, text='{"tool"'):
        """A snapshot that does not read (or `text`), changed `age` seconds before T0 + 10."""
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        path = os.path.join(self.folder, "snapshot.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.utime(path, (T0 + 10 - age, T0 + 10 - age))
        return path

    def run_(self, force=False):
        return d.collect(self.root, self.folder, path="", now=T0 + 10, force=force, **PLANTED)

    def text(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_G2_15_a_young_snapshot_that_could_not_be_read_is_left_and_the_run_says_it_does_not_know(self):
        for age in (0, 119):
            for force in (False, True):
                with self.subTest(age=age, force=force):
                    path = self.planted(age)
                    before = sorted(n for n in os.listdir(self.folder) if n != "collector.log")
                    word = self.run_(force)
                    self.assertEqual((word, word.why), ("unread", "JSONDecodeError"))
                    self.assertEqual(self.text(path), '{"tool"')
                    self.assertEqual(sorted(n for n in os.listdir(self.folder) if n != "collector.log"), before)
                    self.assertIn("the snapshot could not be read (JSONDecodeError)", self.text(os.path.join(self.folder, "collector.log")))
                    said = d.collect_said(word, self.folder)
                    self.assertTrue(said.startswith("unread: the snapshot could not be read (JSONDecodeError)"), said)
                    self.assertIn("not known whether a newer version of this dashboard is at work here", said)
                    self.assertIn("nothing was written", said)
                    self.assertTrue(said.endswith("next: nothing to do, it is tried again at the next run; if this stays for "
                                                  f"more than 2 minutes, read {os.path.join(self.folder, 'collector.log')}"), said)
                    os.unlink(path)

    def test_G2_15_an_older_one_or_one_from_ahead_of_the_clock_never_stops_the_dashboard(self):
        for age in (120, 10**6, -1, -10**6):  # ahead of the clock: not at work, as a readable snapshot's own time is taken
            with self.subTest(age=age):
                self.planted(age)
                self.assertEqual(self.run_(), "written")
                self.assertEqual(self.snap()["version"], d.VERSION)
                os.unlink(os.path.join(self.folder, "snapshot.json"))

    def test_G2_15_where_its_time_is_not_read_either_nothing_is_written(self):
        path, real = self.planted(10**6), os.stat

        def stat_(p, *a, **k):
            if p == path:
                raise PermissionError(13, "injected", p)
            return real(p, *a, **k)
        with unittest.mock.patch("os.stat", stat_):
            word = self.run_()
        self.assertEqual((word, word.why), ("unread", "JSONDecodeError, and its time PermissionError"))
        self.assertEqual(self.text(path), '{"tool"')

    def test_G2_15_a_format_not_known_still_reads_as_newer_never_as_unread(self):
        self.planted(5, json.dumps({"tool": d.NAME, "version": "9.9.9", "format": 99, "at": T0 + 5}))
        self.assertEqual(self.run_(), "newer")


class FixedForever(unittest.TestCase):
    """G2.12: what 0.1.0 fixes forever, pinned wherever it is a value in today's code."""

    @marks.unix_only("the state folder is under ~/.local/share on Linux",
                     "the state folder's place on Linux",
                     windows_twin="test_G15_2_the_state_folder_is_under_local_app_data")
    def test_G2_12_what_0_1_0_fixes_forever_is_pinned(self):
        src = d.__loader__.get_source("dashboard")
        for name in ("collector.lock", "snapshot.json", "views.json", "page.json"):
            self.assertIn(f'os.path.join(folder, "{name}")', src, f"{name}: {CHANGED}")
        self.assertEqual((d.REFUSED_EXIT, d.BUSY_EXIT, d.OFF_EXIT, d.NEWER_EXIT, d.FLOOR_EXIT), (3, 4, 5, 6, 7), CHANGED)
        self.assertEqual(d.STALE_S, 120.0, CHANGED)
        # the uninstall beside a newer version's files: the head read before anything is taken, the newer exit
        self.assertIn("head, newer, unknown = who_wrote(snap_path, now)  # read before anything is taken", src, CHANGED)
        self.assertIn("if kept and later:", src, CHANGED)
        self.assertIn("return NEWER_EXIT, out", src, CHANGED)
        self.assertEqual(d.VERSION_MOST, 32, CHANGED)
        n = d.USAGE_INDEX_FORMAT
        self.assertEqual((d.USAGE_INDEX, d.USAGE_IDS, d.USAGE_ANSWER),
                         (f"usage-{n}.json", f"usage-ids-{n}", f"usage-answer-{n}.json"), CHANGED)
        # the pair: an earlier release counts the index of its number anew if the thresholds under it differ
        self.assertEqual((n, d._thresholds(d.read_prices())), (2, {"claude-haiku-5-5": 100000}),
                         CHANGED + "; other thresholds need a new index number, and the older numbers' files are kept")
        real_platform, real_env = sys.platform, dict(os.environ)
        try:
            os.environ["HOME"] = "/h"
            os.environ.pop("XDG_DATA_HOME", None)
            sys.platform = "linux"
            self.assertEqual(d.state_folder(), "/h/.local/share/windstorm-machine-dashboard", CHANGED)
            os.environ["XDG_DATA_HOME"] = "/x"
            self.assertEqual(d.state_folder(), "/x/windstorm-machine-dashboard", CHANGED)
            sys.platform = "darwin"
            self.assertEqual(d.state_folder(), "/h/Library/Application Support/windstorm-machine-dashboard", CHANGED)
        finally:
            sys.platform = real_platform
            os.environ.clear()
            os.environ.update(real_env)
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "register.tsx"),
                  encoding="utf-8") as f:
            mod = f.read()
        for line in ("const REFUSED_EXIT = 3", "const BUSY_EXIT = 4", "const OFF_EXIT = 5", "const NEWER_EXIT = 6",
                     "`${home}/Library/Application Support/${NAME}`", "home + '/.local/share'",
                     "v.length > 32", "`${folder}/views.json`", "`${folder}/page.json`"):
            self.assertIn(line, mod, f"the mod: {CHANGED}")

class IfMade(unittest.TestCase):
    """G13.2: collect --if-made never makes the state folder: not at its start, not midway."""
    setUp, put, snap = Collector.setUp, Collector.put, Collector.snap

    def above(self):
        parent = os.path.dirname(self.folder)
        return sorted(os.listdir(parent))

    def test_G13_2_with_no_state_folder_if_made_says_off_and_makes_nothing(self):
        before = self.above()
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, if_made=True, **PLANTED), "off")
        self.assertEqual((self.above(), os.path.exists(self.folder)), (before, False))
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")  # the first look makes it
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0 + 10, if_made=True, **PLANTED), "written")

    @marks.unix_only("seen on GitHub's Windows runner (Server 2025): removing the state folder while a run holds "
                     "its lock open is refused (WinError 32), so the folder cannot be taken away midway there",
                     "a folder taken away under a running collector",
                     windows_twin="test_G13_2_a_folder_that_reads_as_gone_midway_ends_on_off_and_nothing_makes_it")
    def test_G13_2_a_folder_taken_away_midway_ends_on_off_and_nothing_makes_it_again(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        real = d.collect_machine

        def taken(*a, **k):  # the uninstall removes the folder while this run reads
            out = real(*a, **k)
            shutil.rmtree(self.folder)
            return out
        d.collect_machine = taken
        self.addCleanup(setattr, d, "collect_machine", real)
        before = [n for n in self.above() if n != os.path.basename(self.folder)]
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0 + 10, if_made=True, **PLANTED), "off")
        self.assertEqual((self.above(), os.path.exists(self.folder)), (before, False))

    def test_G13_2_gone_right_after_the_read_nothing_makes_the_folder(self):
        # the name read answers "a folder is there" while the folder is gone (the uninstall took it in between)
        self.assertFalse(os.path.lexists(self.folder))
        real = d._gone
        d._gone = lambda folder: None
        self.addCleanup(setattr, d, "_gone", real)
        before = self.above() if os.path.isdir(os.path.dirname(self.folder)) else None
        with self.assertRaises(d.TakenOff):
            d.own_folder(self.folder, make=False)
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, if_made=True), "off")
        self.assertFalse(os.path.lexists(self.folder))  # never made: no making call is reached under --if-made
        if before is not None:
            self.assertEqual(self.above(), before)

    def test_G13_2_an_error_is_never_an_absence_a_name_there_that_is_no_folder_is_refused(self):
        parent = os.path.dirname(self.folder)
        os.makedirs(parent, exist_ok=True)
        with open(self.folder, "w", encoding="utf-8") as f:  # a regular file in the folder's place
            f.write("x")
        w = d.collect(self.root, self.folder, path="", now=T0, if_made=True, **PLANTED)
        self.assertEqual((w, w.why), ("refused", "NotADirectoryError"))
        os.unlink(self.folder)
        marks.link(os.path.join(parent, "nowhere"), self.folder)  # a link that leads nowhere
        w = d.collect(self.root, self.folder, path="", now=T0, if_made=True, **PLANTED)
        self.assertEqual((w, w.why, os.path.lexists(os.path.join(parent, "nowhere"))), ("refused", "NotADirectoryError", False))

    @marks.unix_only("a refusal is planted by mode 600, which Windows does not refuse by",
                     "a refusal planted by a mode",
                     windows_twin="test_G15_9_a_lock_file_an_access_entry_refuses_reads_unlocked_nothing_read_nothing_made")
    def test_G13_2_a_parent_that_cannot_be_searched_is_refused_never_off(self):
        parent = os.path.dirname(self.folder)
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        before = sorted(os.listdir(self.folder))
        os.chmod(parent, 0o600)  # a parent that cannot be searched: the folder and its files are still there
        self.addCleanup(os.chmod, parent, 0o700)
        if os.access(self.folder, os.F_OK):  # an account every folder answers (root): the case cannot be made here
            self.skipTest("this account searches a folder of mode 600")
        w = d.collect(self.root, self.folder, path="", now=T0 + 10, if_made=True, **PLANTED)
        self.assertEqual((w, w.why), ("refused", "PermissionError"))
        os.chmod(parent, 0o700)
        self.assertEqual(sorted(os.listdir(self.folder)), before)
        said = d.collect_said(w, self.folder)
        self.assertTrue(said.startswith("refused: "), said)
        self.assertNotIn("taken off", said)

    @marks.unix_only("seen on GitHub's Windows runner (Server 2025): removing the state folder while a run holds "
                     "its lock open is refused (WinError 32), so the folder cannot be taken away midway there",
                     "a folder taken away under a running collector",
                     windows_twin="test_G13_2_midway_a_name_that_reads_as_a_file_is_refused_not_off")
    def test_G13_2_midway_a_file_in_the_folders_place_is_refused_not_off(self):
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        real = d.collect_machine

        def swapped(*a, **k):  # the folder replaced by a file while this run reads
            out = real(*a, **k)
            shutil.rmtree(self.folder)
            with open(self.folder, "w", encoding="utf-8") as f:
                f.write("x")
            return out
        d.collect_machine = swapped
        self.addCleanup(setattr, d, "collect_machine", real)
        w = d.collect(self.root, self.folder, path="", now=T0 + 10, if_made=True, **PLANTED)
        self.assertEqual((w, w.why), ("refused", "NotADirectoryError"))

    def _midway(self, lstat_answer, write_error):
        """From the end of the machine's read on, the state folder's own name reads as lstat_answer (an error to raise,
        or a stat result) and every whole write raises write_error: the world of a folder taken away or replaced
        under a running collector, made by INJECTION (Windows refuses the real removal while a run holds the lock)."""
        import errno
        real_read, real_lstat, real_write, real_open = d.collect_machine, os.lstat, d.write_whole, d._open_no_link
        on = []
        folder = os.path.normcase(os.path.abspath(self.folder))

        def read(*a, **k):
            out = real_read(*a, **k)
            self.at_gone = self.files()  # the folder as it stood when it went: no later write may change it
            on.append(True)
            return out

        def lstat(path, *a, **k):
            if on and os.path.normcase(os.path.abspath(os.fsdecode(path))) == folder:
                if isinstance(lstat_answer, BaseException):
                    raise lstat_answer
                return lstat_answer
            return real_lstat(path, *a, **k)

        def write(path, *a, **k):
            if on:
                raise write_error(errno.ENOENT if write_error is FileNotFoundError else errno.ENOTDIR, "injected", path)
            return real_write(path, *a, **k)

        def log_open(path, *a, **k):  # the log's own open, which is no whole write: gone with the folder as well
            if on:
                raise write_error(errno.ENOENT if write_error is FileNotFoundError else errno.ENOTDIR, "injected", path)
            return real_open(path, *a, **k)
        patches = [unittest.mock.patch.object(d, "collect_machine", read), unittest.mock.patch("os.lstat", lstat),
                   unittest.mock.patch.object(d, "write_whole", write),
                   unittest.mock.patch.object(d, "_open_no_link", log_open)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def files(self):
        out = {}
        for n in sorted(os.listdir(self.folder)):
            with open(os.path.join(self.folder, n), "rb") as f:
                out[n] = f.read()
        return out

    def test_G13_2_a_folder_that_reads_as_gone_midway_ends_on_off_and_nothing_makes_it(self):
        """D55 on every system: after the machine's read the folder's name reads as gone (FileNotFoundError) and its
        writes fail so. The world is INJECTED, as Windows refuses a real removal while a run holds the lock: this
        proves the run's answer, not what a real removal on Windows does (that sighting is owed before 0.2.0)."""
        import errno
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        above = self.above()
        self._midway(FileNotFoundError(errno.ENOENT, "injected", self.folder), FileNotFoundError)
        w = d.collect(self.root, self.folder, path="", now=T0 + 10, if_made=True, **PLANTED)
        self.assertEqual(w, "off")
        self.assertEqual(self.above(), above)  # nothing made beside it
        self.assertEqual(self.files(), self.at_gone)  # no write after the folder went: nothing made it again

    def test_G13_2_midway_a_name_that_reads_as_a_file_is_refused_not_off(self):
        """D55 on every system: after the machine's read the folder's name reads as a regular file and its writes
        fail with NotADirectoryError. The world is INJECTED, as Windows refuses a real swap while a run holds the
        lock: this proves the run's answer, not what a real swap on Windows does (that sighting is owed before 0.2.0)."""
        self.assertEqual(d.collect(self.root, self.folder, path="", now=T0, **PLANTED), "written")
        a_file = os.stat_result((stat.S_IFREG | 0o600, 0, 0, 1, 0, 0, 1, 0, 0, 0))
        self._midway(a_file, NotADirectoryError)
        w = d.collect(self.root, self.folder, path="", now=T0 + 10, if_made=True, **PLANTED)
        self.assertEqual((w, w.why), ("refused", "NotADirectoryError"))
        self.assertEqual(self.files(), self.at_gone)  # no write after the name became a file

    def test_G13_2_the_off_word_and_its_exit_is_5(self):
        said = d.collect_said("off", self.folder)
        self.assertTrue(said.startswith(f"off: the state folder {self.folder} is not there (taken off here, or never "
                                        "set up here); "), said)  # what was read, not why
        self.assertIn("nothing was read or made", said)
        real = d.collect
        got = {}
        d.collect = lambda *a, **k: (got.update(k), "off")[1]
        self.addCleanup(setattr, d, "collect", real)
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(d.main(["dashboard.py", "collect", "--if-made"]), d.OFF_EXIT)
        self.assertEqual((d.OFF_EXIT, got.get("if_made")), (5, True))



def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run



class Cost(unittest.TestCase):
    """G2.6: one run on a planted machine of the stock guest's size (about 150 processes, most of other accounts; the
    stock guest of 2026-11-28 listed 142) takes under one second of CPU, timed in this process. A run is one thread, so
    its CPU is also the most it can hold one core; the bound is the claim's, far above the 0.03 s seen there."""
    HZ, UPTIME = 100, 100000.0

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        put = Collector.put.__get__(self)
        put("/proc/stat", "cpu  100 0 100 700 100 0 0 0\n" + "".join(f"cpu{i} 25 0 25 175 25 0 0 0\n" for i in range(4)))
        put("/proc/uptime", f"{self.UPTIME} 1.0\n")
        put("/proc/meminfo", "MemTotal: 8000000 kB\nMemFree: 4000000 kB\nMemAvailable: 6000000 kB\nSwapTotal: 0 kB\nSwapFree: 0 kB\n")
        put("/proc/loadavg", "0.10 0.20 0.30 1/150 999\n")
        me = PLANTED["uid"]
        for i in range(150):  # 24 of the person's own, the rest of 8 other accounts, as the stock guest listed
            pid, uid = 1000 + i, me if i < 24 else me + 1 + i % 8
            comm = ("claude", "python3", "tmux: server", "bash", "systemd", "sshd")[i % 6]
            put(f"/proc/{pid}/status", f"Name:\t{comm}\nUmask:\t0022\nState:\tS\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
            rest = ["S", 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 10 * i, i, 0, 0, 20, 0, 1, 0, int((self.UPTIME - 500) * self.HZ), 1000, 256]
            put(f"/proc/{pid}/stat", f"{pid} ({comm}) " + " ".join(str(x) for x in rest) + "\n")
            put(f"/proc/{pid}/cgroup", "0::/user.slice/user-1.slice/user@1.service/app.slice/x.scope\n")
            os.makedirs(os.path.join(self.root, f"proc/{pid}/fd"), exist_ok=True)

    def test_G2_6_one_run_costs_under_a_second_of_cpu(self):
        for k, (force, word) in enumerate(((False, "written"), (True, "written"))):  # the first run, and one with readings kept
            t = time.process_time()
            with planted_units(self.HZ):
                self.assertEqual(d.collect(self.root, self.folder, path="", now=T0 + 10 * k, force=force, **PLANTED),
                                 word)
            cpu = time.process_time() - t
            self.assertLess(cpu, 1.0, f"run {k + 1}: {cpu:.3f} s of CPU")
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            procs = json.load(f)["panels"]["burning"]["processes"]
        self.assertEqual(procs["answer"], d.VALUE)  # the planted machine was read whole, not skipped


class PlantedMachine(unittest.TestCase):
    """G15.1: collect takes a user number only with a named platform, and the real run names neither."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.folder = os.path.join(self.top, "state")

    def test_G15_1_a_user_number_with_no_platform_named_stops_at_once_and_names_the_fault(self):
        with self.assertRaises(ValueError) as e:
            d.collect(self.root, self.folder, path="", now=T0, uid=4242)
        self.assertIn("a user number is taken only with a named platform", str(e.exception))
        self.assertFalse(os.path.lexists(self.folder))  # stopped before anything was made

    def test_G15_1_a_platform_named_with_no_user_number_on_windows_stops_with_words_and_never_asks_getuid(self):
        def asked():
            raise AssertionError("os.getuid was asked")
        real = getattr(os, "getuid", None)
        os.getuid = asked
        try:
            with unittest.mock.patch.object(d, "IS_WINDOWS", True), self.assertRaises(ValueError) as e:
                d.collect(self.root, self.folder, path="", now=T0, platform="linux")
        finally:
            if real is None:
                del os.getuid
            else:
                os.getuid = real
        self.assertIn("a named platform on Windows needs its planted user number", str(e.exception))
        self.assertFalse(os.path.lexists(self.folder))

    def test_G15_1_no_caller_outside_the_tests_names_a_platform_or_a_user_number_for_collect(self):
        import re
        top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for folder, _, names in os.walk(top):
            if os.path.relpath(folder, top).split(os.sep)[0] in ("tests", ".git"):
                continue
            for name in names:
                if not name.endswith((".py", ".tsx", ".ts", ".js", ".md", ".html")):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    src = f.read()
                for m in re.finditer(r"(?<![\w.])(?<!def )collect\(", src):
                    depth, i = 1, m.end()
                    while depth and i < len(src):
                        depth += {"(": 1, ")": -1}.get(src[i], 0)
                        i += 1
                    call = src[m.end():i]
                    self.assertNotRegex(call, r"\b(platform|uid)\s*=", f"{name}: collect({call}")


if __name__ == "__main__":
    import finish
    finish.main()
