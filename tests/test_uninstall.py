"""G13.3: the tool's own uninstall takes away the tool's own files from its state folder and the folder once empty;
anything else is kept and named; nothing outside the folder and nothing of Claude Code's is touched."""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

import fcntl  # noqa: E402

SCRIPT = "/the plugin/scripts/dashboard.py"  # a path with a space: the command says it quoted
AGAIN = "python3 '/the plugin/scripts/dashboard.py' uninstall"


def listing(top):
    out = {}
    for w, ds, fs in os.walk(top):
        for n in ds + fs:
            p = os.path.join(w, n)
            st = os.lstat(p)
            out[os.path.relpath(p, top)] = (st.st_size, st.st_mtime_ns, st.st_mode)
    return out


class Uninstall(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.parent = os.path.join(self.top, "share")
        os.mkdir(self.parent)
        self.folder = os.path.join(self.parent, d.NAME)
        os.mkdir(self.folder, 0o700)
        self.beside = os.path.join(self.parent, "another-programs-folder")  # a neighbour in the folder above
        os.mkdir(self.beside)
        with open(os.path.join(self.beside, "keep.txt"), "w") as f:
            f.write("not ours")

    def put(self, name, text="{}"):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def every_own_name(self):
        for n in sorted(d.OWN_FILES) + [d.LOCK_NAME, "usage-2.json", "usage-answer-2.json", "usage-7.json",
                                        "usage-answer-15.json", ".views.json.4242.tmp", ".usage-2.json.1.tmp"]:
            self.put(n)
        for ids in ("usage-ids-2", "usage-ids-9"):
            self.put(os.path.join(ids, "0123456789abcdef"), "a 1\n")
            self.put(os.path.join(ids, ".fedcba9876543210.77.tmp"), "")

    def run_it(self, **k):
        k.setdefault("now", time.time())
        return d.uninstall(self.folder, script=SCRIPT, **k)

    def test_G13_3_it_takes_away_the_tools_own_files_and_the_folder_once_empty_and_nothing_else(self):
        self.every_own_name()
        outside = listing(self.beside)
        code, lines = self.run_it()
        self.assertEqual(code, 0, lines)
        self.assertFalse(os.path.lexists(self.folder))
        self.assertEqual(sorted(os.listdir(self.parent)), ["another-programs-folder"])  # the folder above stays
        self.assertEqual(listing(self.beside), outside)
        self.assertTrue(lines[0].startswith(f"uninstall: took away the dashboard's own {len(d.OWN_FILES) + 10} files "
                                            f"and its state folder {self.folder}."), lines[0])

    def test_G13_3_anything_not_its_own_is_kept_and_named_and_a_link_is_never_followed(self):
        self.every_own_name()
        self.put("my-notes.txt", "the person's")
        self.put("usage-ids-2/not-a-hex-name", "the person's")
        target = os.path.join(self.beside, "keep.txt")
        os.unlink(os.path.join(self.folder, "views.json"))
        os.symlink(target, os.path.join(self.folder, "views.json"))  # one of its names, but a link: not its own
        os.mkdir(os.path.join(self.folder, "snapshot.json.d"))
        code, lines = self.run_it()
        self.assertEqual(code, 0, lines)
        self.assertEqual(sorted(listing(self.folder)), ["my-notes.txt", "snapshot.json.d", "usage-ids-2",
                                                        "usage-ids-2/not-a-hex-name", "views.json"])
        with open(target) as f:
            self.assertEqual(f.read(), "not ours")
        self.assertIn("Kept, as not the dashboard's own: my-notes.txt, snapshot.json.d, usage-ids-2/not-a-hex-name, "
                      "views.json; the folder stays for them.", lines)
        self.assertNotIn(d.LOCK_NAME, os.listdir(self.folder))  # its own lock goes too, last

    def test_G13_3_what_could_not_be_read_is_kept_named_and_the_exit_is_not_0(self):
        self.every_own_name()
        locked = os.path.join(self.folder, "usage-ids-9")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o700)
        if os.access(locked, os.R_OK):  # a user every folder answers (root): the case cannot be made here
            self.skipTest("this account reads a folder of mode 000")
        code, lines = self.run_it()
        self.assertEqual(code, 1, lines)
        self.assertIn("Kept, as it could not be read or taken away: usage-ids-9 (PermissionError).", lines)
        self.assertTrue(os.path.isdir(self.folder))

    def test_G13_3_a_folder_not_the_persons_own_is_refused_and_nothing_is_taken(self):
        self.every_own_name()
        before = listing(self.folder)
        real = d._owner
        d._owner = lambda p: os.getuid() + 1
        self.addCleanup(setattr, d, "_owner", real)
        code, lines = self.run_it()
        self.assertEqual((code, listing(self.folder)), (d.REFUSED_EXIT, before))
        self.assertTrue(lines[0].startswith(f"refused: the state folder {self.folder} is not yours"), lines)

    def test_G13_3_a_state_folder_that_is_a_link_is_refused_and_nothing_is_taken_through_it(self):
        self.every_own_name()
        real = os.path.join(self.top, "elsewhere")
        os.rename(self.folder, real)
        os.symlink(real, self.folder)
        before = listing(real)
        code, lines = self.run_it()
        self.assertEqual((code, listing(real), os.path.islink(self.folder)), (d.REFUSED_EXIT, before, True))
        self.assertTrue(lines[0].startswith(f"refused: the state folder {self.folder} is a link"), lines)

    def test_G13_3_with_no_state_folder_it_says_so_with_one_next_step_and_exit_0(self):
        os.rmdir(self.folder)
        code, lines = self.run_it()
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("uninstall: nothing of the dashboard is here"), lines)
        self.assertTrue(lines[1].startswith("Next: ") and lines[1].endswith(d.PLUGIN_LINE), lines)
        self.assertFalse(os.path.lexists(self.folder))  # nothing made

    def test_G13_3_beside_a_newer_version_at_work_it_takes_nothing_and_exits_6(self):
        self.every_own_name()
        self.put("snapshot.json", json.dumps({"tool": d.NAME, "version": "9.0", "format": 3, "at": time.time() - 2}))
        before = listing(self.folder)
        code, lines = self.run_it()
        self.assertEqual((code, listing(self.folder)), (d.NEWER_EXIT, before))
        self.assertTrue(lines[0].startswith("newer: version 9.0 of this dashboard wrote here"), lines)
        self.assertIn("so it took nothing away", lines[0])
        self.assertTrue(lines[-1].startswith("1. Ask for the uninstall again in a session started since the update"))

    def test_G13_3_a_running_page_stops_it_before_anything_and_ends_nothing(self):
        self.every_own_name()
        now = time.time()
        self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 2}))
        before = listing(self.folder)
        code, lines = self.run_it(now=now)
        self.assertEqual((code, listing(self.folder)), (1, before))
        self.assertTrue(lines[0].startswith("stopped: the page's program is running"), lines)
        self.assertIn("nothing was ended", lines[0])
        self.assertEqual(lines[-1], f"2. Then ask for the uninstall again: {AGAIN}")
        self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 60}))  # an old stamp: not running
        self.assertEqual(self.run_it(now=now)[0], 0)

    def test_G13_3_a_run_holding_the_lock_is_waited_for_then_it_says_busy_and_takes_nothing(self):
        self.every_own_name()
        fd = os.open(os.path.join(self.folder, d.LOCK_NAME), os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        before = listing(self.folder)
        started = time.monotonic()
        code, lines = self.run_it(wait_s=0.4)
        self.assertGreaterEqual(time.monotonic() - started, 0.4)
        self.assertEqual((code, listing(self.folder)), (d.BUSY_EXIT, before))
        self.assertTrue(lines[0].startswith("busy: a run of the collector held the lock"), lines)

    def test_G13_3_a_collector_that_starts_between_the_lock_and_the_folder_gets_one_more_pass(self):
        self.every_own_name()
        real, calls = os.rmdir, []

        def rmdir(path, *a, **k):  # a collector writes between the lock's removal and the folder's
            if path == self.folder:
                calls.append(path)
                if len(calls) <= self.arrivals:
                    self.put("snapshot.json")
                    self.put(d.LOCK_NAME, "")
            return real(path, *a, **k)
        d.os.rmdir = rmdir
        self.addCleanup(setattr, d.os, "rmdir", real)
        self.arrivals = 1
        code, lines = self.run_it()
        self.assertEqual((code, os.path.lexists(self.folder), len(calls)), (0, False, 2), lines)
        os.mkdir(self.folder, 0o700)  # one that comes back at every pass: bounded, named, exit not 0
        self.every_own_name()
        calls.clear()
        self.arrivals = 99
        code, lines = self.run_it()
        self.assertEqual((code, len(calls)), (1, d.UNINSTALL_PASSES))
        self.assertIn("Kept, as it could not be read or taken away: collector.lock (made again during the uninstall), "
                      "snapshot.json (made again during the uninstall).", lines)

    def test_G13_3_the_last_words_are_one_numbered_block_each_command_last_on_its_line(self):
        self.every_own_name()
        code, lines = self.run_it()
        self.assertTrue(lines[-2].startswith("1. Take off the plugin") and lines[-2].endswith(": " + d.PLUGIN_LINE))
        self.assertTrue(lines[-1].startswith("2. Then run this uninstall once more") and lines[-1].endswith(": " + AGAIN))
        self.assertEqual(d.PLUGIN_LINE, "claude plugin uninstall windstorm-machine-dashboard")  # the form seen to work
        self.assertIn("a session started or resumed before this can make the folder again", lines[-2])
        real = d.uninstall
        d.uninstall = lambda: (0, ["a", "b"])
        self.addCleanup(setattr, d, "uninstall", real)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(d.main(["dashboard.py", "uninstall"]), 0)
        self.assertEqual(out.getvalue(), "a\nb\n")

    def test_G13_3_every_name_the_tool_writes_in_its_folder_is_one_uninstall_knows(self):
        src = d.__loader__.get_source("dashboard")
        names = set(re.findall(r'os\.path\.join\((?:folder|state|self\.folder), "([^"]+)"\)', src))
        names |= {getattr(d, c) for c in re.findall(r"os\.path\.join\((?:folder|state), ([A-Z_]+)\)", src)}
        names |= {f"{n}.json" for n in re.findall(r'settle_rows\(folder, "([a-z]+)"', src)}
        self.assertGreater(len(names), 15)
        for n in sorted(names):
            self.assertTrue(d.own_entry(n, os.path.splitext(n)[1] == "" and n.startswith("usage-ids-")), n)
        self.assertEqual(re.findall(r'os\.path\.join\(folder, (f"[^"]*")\)', src),
                         ['f".{os.path.basename(path)}.{os.getpid()}.tmp"', 'f"{name}.json"'])  # the cut write's, and the pane's
        self.assertTrue(d.own_id("0123456789abcdef") and d.own_id(".0123456789abcdef.12.tmp"))
        for bad in ("0123456789ABCDEF", "0123456789abcde", ".0123456789abcdef", "0123456789abcdef.1.tmp", "x"):
            self.assertFalse(d.own_id(bad), bad)
        for bad in (".collector.lock.1.tmp", "usage-x.json", "usage-ids-2.json", ".mine.txt.1.tmp", "views.json.bak"):
            self.assertFalse(d.own_entry(bad, False), bad)


class SkillText(unittest.TestCase):
    def test_G13_3_the_skill_runs_uninstall_only_when_asked_and_deletes_nothing_by_hand(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", d.NAME,
                               "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        part = text[text.index("## Taking the machine dashboard off"):]
        self.assertIn("Only when the person asks, in their own words, to take the machine dashboard off", part)
        self.assertIn("`python3 -I <this skill's base directory>/../../scripts/dashboard.py uninstall`", part)
        self.assertIn("Never delete by hand anything the uninstall kept, nor its folder", part)
        self.assertIn("run nothing else and delete nothing by hand", part)
        self.assertIn("Taking the\n   plugin off is the person's own step", part)
        self.assertIn("asks to take the machine dashboard off", text.split("---")[1])  # the skill is found for it
        for bad in ("rm -", "rmdir", "shutil", "delete the folder"):
            self.assertNotIn(bad, part, bad)


if __name__ == "__main__":
    import finish
    finish.main()
