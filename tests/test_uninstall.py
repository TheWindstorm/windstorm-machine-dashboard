"""G13.3: the tool's own uninstall takes away the tool's own files from its state folder and the folder once empty;
anything else is kept and named; nothing outside the folder and nothing of Claude Code's is touched."""
import contextlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
marks.whole_file(marks.unix_only("the uninstall's lock is held here with fcntl and other accounts' files "
                                    "are planted by user number", "fcntl's lock",
                                    windows_twin="test_G15_2_the_lock_is_removed_after_it_is_let_go_and_a_run_that_takes_it_between_is_named"))

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

import fcntl  # noqa: E402

SCRIPT = "/the plugin/scripts/dashboard.py"  # a path with a space: the command says it quoted
AGAIN = "python3 -I '/the plugin/scripts/dashboard.py' uninstall"  # -I, as the skill's line and the mod's


def listing(top):
    out = {}
    for w, ds, fs in os.walk(top):
        for n in ds + fs:
            p = os.path.join(w, n)
            st = os.lstat(p)
            out[os.path.relpath(p, top)] = (st.st_size, st.st_mtime_ns, st.st_mode)
    return out


def PAGE_STOP(n):
    """D111: the stop's words beside a page whose link was renewed n s ago; the wait is the code's own window."""
    return [f"stopped: the page renewed its link {n} s ago, so its program may still be running. Nothing was taken away "
            "and nothing was ended.",
            "1. If the page's program is still running, end it: Ctrl-C where it runs.",
            f"2. Ask for the uninstall again in {d.human_time(3 * d.PAGE_BEAT_S)}: {AGAIN}"]


class Uninstall(unittest.TestCase):
    def setUp(self):
        if os.name == "nt":  # which Python answers there is test_windows' subject (D116); here none does, so py is named
            real = d.python_answers
            d.python_answers = lambda ask=None: False
            self.addCleanup(setattr, d, "python_answers", real)
        named = mock.patch.object(d, "folder_named", lambda *_: "")  # the folder here stands for the ordinary one: G13.8's
        named.start()  # tests, below, are those of a folder that a window does not take by itself
        self.addCleanup(named.stop)
        self.top = tempfile.mkdtemp()
        self.parent = os.path.join(self.top, "share")
        os.mkdir(self.parent)
        self.folder = os.path.join(self.parent, d.NAME)
        os.mkdir(self.folder, 0o700)
        self.beside = os.path.join(self.parent, "another-programs-folder")  # a neighbour in the folder above
        os.mkdir(self.beside)
        with open(os.path.join(self.beside, "keep.txt"), "w", encoding="utf-8") as f:
            f.write("not ours")

    def put(self, name, text="{}"):
        path = os.path.join(self.folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def every_own_name(self):
        for n in sorted(d.OWN_FILES) + [d.LOCK_NAME, "usage-2.json", "usage-answer-2.json", "usage-7.json",
                                        "usage-answer-15.json", ".views.json.4242.tmp", ".usage-2.json.1.tmp"]:
            self.put(n)
        for ids in ("usage-ids-2", "usage-ids-9"):
            self.put(os.path.join(ids, "0123456789abcdef"), "a 1\n")
            self.put(os.path.join(ids, ".fedcba9876543210.77.tmp"), "")

    def no_folder_next(self):
        return (f"Next: nothing more to do once the plugin is taken off; if your plugin list still shows {d.NAME}, take "
                f"it off with: {d.PLUGIN_LINE}")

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

    def test_G10_20_the_persons_band_rows_setting_is_kept_at_uninstall_and_named_and_the_rest_goes(self):
        """G10.20, by the family's rule that a foreign file does not stop a leave: config.json, written by the person
        (the tool never writes it), stays with its folder and is named with why the folder stayed; everything of the
        dashboard's own goes; no command touches it; the exit is success."""
        self.every_own_name()
        setting = self.put("config.json", '{"band_rows": "all"}\n')
        code, lines = self.run_it()
        self.assertEqual(code, 0, lines)
        self.assertEqual(sorted(listing(self.folder)), ["config.json"])  # all of ours gone, the lock last
        with open(setting, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{"band_rows": "all"}\n')
        self.assertIn("Kept, as not the dashboard's own: config.json; the folder stays for them.", lines)
        self.assertTrue(lines[0].startswith(f"uninstall: took away the dashboard's own {len(d.OWN_FILES) + 10} files "
                                            f"from {self.folder}."), lines[0])
        self.assertFalse([ln for ln in lines if "config.json" in ln and ("rm " in ln or "del " in ln or "remove" in ln)])
        code, again = self.run_it()  # asked again: nothing of ours is left, the setting still stays, still success
        self.assertEqual(code, 0, again)
        self.assertEqual(sorted(listing(self.folder)), ["config.json"])
        self.assertIn("Kept, as not the dashboard's own: config.json; they are yours or another program's, so the folder "
                      "stays for them.", again)

    def test_G13_3_anything_not_its_own_is_kept_and_named_and_a_link_is_never_followed(self):
        self.every_own_name()
        self.put("my-notes.txt", "the person's")
        self.put("usage-ids-2/not-a-hex-name", "the person's")
        target = os.path.join(self.beside, "keep.txt")
        os.unlink(os.path.join(self.folder, "views.json"))
        marks.link(target, os.path.join(self.folder, "views.json"))  # one of its names, but a link: not its own
        os.mkdir(os.path.join(self.folder, "snapshot.json.d"))
        code, lines = self.run_it()
        self.assertEqual(code, 0, lines)
        self.assertEqual(sorted(listing(self.folder)), ["my-notes.txt", "snapshot.json.d", "usage-ids-2",
                                                        "usage-ids-2/not-a-hex-name", "views.json"])
        with open(target, encoding="utf-8") as f:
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
        marks.link(real, self.folder)
        before = listing(real)
        code, lines = self.run_it()
        self.assertEqual((code, listing(real), os.path.islink(self.folder)), (d.REFUSED_EXIT, before, True))
        self.assertTrue(lines[0].startswith(f"refused: the state folder {self.folder} is a link"), lines)
        self.assertEqual(lines[0], f"refused: the state folder {self.folder} is a link to another place; the dashboard's "
                                   "files, if any, are in the folder it leads to and were left as they are; this uninstall "
                                   "takes nothing through a link.")  # what is true, and no command for the files there
        self.assertEqual(lines[1:], [self.no_folder_next()])  # the one next step: the plugin's line, the person's own

    def test_G13_3_an_error_is_never_an_absence_in_its_own_first_check(self):
        self.every_own_name()
        before = listing(self.folder)
        os.chmod(self.parent, 0)  # the folder above cannot be searched: the state folder is still there behind it
        self.addCleanup(os.chmod, self.parent, 0o700)
        if os.access(self.parent, os.X_OK):
            self.skipTest("this account searches a folder of mode 000")
        code, lines = self.run_it()
        os.chmod(self.parent, 0o700)
        self.assertEqual((code, listing(self.folder)), (d.REFUSED_EXIT, before), lines)
        self.assertEqual(lines, [f"refused: the state folder {self.folder} could not be read (PermissionError), so this "
                                 "uninstall could not look and does not say whether the dashboard's files are there; "
                                 "nothing was taken away.",
                                 f"Next: ask for the uninstall again once that place can be read: {AGAIN}"])
        self.assertNotIn("not there", " ".join(lines))
        self.assertNotIn("nothing for the dashboard", " ".join(lines))
        # a regular file in the folder's place: what was read is said, and it is left as it is
        for n in os.listdir(self.folder):
            p = os.path.join(self.folder, n)
            (os.unlink if os.path.isfile(p) else __import__("shutil").rmtree)(p)
        os.rmdir(self.folder)
        with open(self.folder, "w", encoding="utf-8") as f:
            f.write("the person's")
        code, lines = self.run_it()
        self.assertEqual(code, d.REFUSED_EXIT, lines)
        self.assertEqual(lines, [f"refused: the state folder {self.folder}, or a folder above it, is there and is no folder "
                                 "(NotADirectoryError); nothing was taken away, and what is at that place is left as it "
                                 "is.", self.no_folder_next()])
        with open(self.folder, encoding="utf-8") as f:
            self.assertEqual(f.read(), "the person's")

    def test_G13_3_every_stop_ends_on_its_one_next_step_its_command_last_on_the_line(self):
        def fresh():
            if os.path.lexists(self.folder):
                if os.path.islink(self.folder) or os.path.isfile(self.folder):
                    os.unlink(self.folder)
                else:
                    for w, ds, fs in os.walk(self.folder):
                        for n in ds:
                            os.chmod(os.path.join(w, n), 0o700)
                    __import__("shutil").rmtree(self.folder)
            os.mkdir(self.folder, 0o700)
            self.every_own_name()
        now = time.time()
        worlds = {}
        os.rmdir(self.folder)
        worlds["absent"] = self.run_it()
        fresh(); os.chmod(self.parent, 0)
        if not os.access(self.parent, os.X_OK):
            worlds["could not be read"] = self.run_it()
        os.chmod(self.parent, 0o700)
        fresh(); __import__("shutil").rmtree(self.folder)
        with open(self.folder, "w", encoding="utf-8") as f:
            f.write("x")
        worlds["no folder"] = self.run_it()
        os.unlink(self.folder)
        real = os.path.join(self.top, "elsewhere"); os.mkdir(real); marks.link(real, self.folder)
        worlds["a link"] = self.run_it()
        os.unlink(self.folder)
        fresh(); owner = d._owner; d._owner = lambda p: os.getuid() + 1
        try:
            worlds["not yours"] = self.run_it()
        finally:
            d._owner = owner
        fresh(); self.put("snapshot.json", json.dumps({"tool": d.NAME, "version": "9.0", "format": 3, "at": now - 2}))
        worlds["newer at work"] = self.run_it(now=now)
        fresh(); self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 2}))
        worlds["a page running"] = self.run_it(now=now)
        fresh(); fd = os.open(os.path.join(self.folder, d.LOCK_NAME), os.O_RDWR); fcntl.flock(fd, fcntl.LOCK_EX)
        worlds["busy"] = self.run_it(wait_s=0.2)
        os.close(fd)
        fresh()
        worlds["took all"] = self.run_it()
        fresh(); self.put("my-notes.txt", "the person's"); self.run_it()
        worlds["nothing left of its own"] = self.run_it()
        fresh(); os.chmod(os.path.join(self.folder, "usage-ids-9"), 0)
        if not os.access(os.path.join(self.folder, "usage-ids-9"), os.R_OK):
            worlds["could not take"] = self.run_it()
        fresh(); self.put("snapshot.json", json.dumps({"tool": d.NAME, "version": "9.0", "at": now - 1000}))
        self.put("usage-index-9.json")
        worlds["beside a newer version's files"] = self.run_it(now=now)
        commands = (AGAIN, d.PLUGIN_LINE)
        for world, (code, lines) in worlds.items():
            last = lines[-1]
            self.assertRegex(last, r"^(Next: |[0-9]\. )", f"{world}: {lines}")
            for line in lines:  # a command, where one stands, is last on its line
                for c in commands:
                    if c in line:
                        self.assertTrue(line.endswith(": " + c), f"{world}: {line}")
            if code == d.REFUSED_EXIT:  # a refusal never asks for this uninstall once more, and never says "not there"
                self.assertFalse(any("once more" in x or "not there" in x for x in lines), f"{world}: {lines}")
        self.assertGreaterEqual(len(worlds), 11)

    def test_G13_3_a_run_that_took_nothing_does_not_ask_for_another(self):
        self.every_own_name()
        self.put("my-notes.txt", "the person's")
        marks.link(os.path.join(self.beside, "keep.txt"), os.path.join(self.folder, "a-link"))
        first = self.run_it()
        self.assertEqual(first[0], 0, first)
        self.assertTrue(first[1][-1].startswith("2. Then run this uninstall once more"), first)  # it took something
        code, lines = self.run_it()
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines[0], f"uninstall: nothing of the dashboard's own is left in {self.folder}; nothing was "
                                   "taken away.")
        self.assertIn("a-link, my-notes.txt", lines[1])
        self.assertTrue(lines[-1].startswith("Next: ") and lines[-1].endswith(d.PLUGIN_LINE), lines)
        self.assertNotIn("once more", " ".join(lines))
        self.assertEqual(self.run_it(), (code, lines))  # the third run the same: an agent that follows it ends

    def test_G13_3_another_accounts_file_under_its_names_is_kept(self):
        self.every_own_name()
        theirs = {os.path.join(self.folder, "views.json"), os.path.join(self.folder, "usage-ids-2", "0123456789abcdef")}
        real = os.lstat

        def lstat(path, *a, **k):  # the stand-in for that read: these two read as another account's
            st = real(path, *a, **k)
            if path in theirs:
                t = list(st)
                t[4] = os.getuid() + 1
                return os.stat_result(t)
            return st
        os.lstat = lstat
        self.addCleanup(setattr, os, "lstat", real)
        code, lines = self.run_it()
        os.lstat = real
        self.assertEqual(code, 0, lines)
        self.assertEqual(sorted(listing(self.folder)), ["usage-ids-2", "usage-ids-2/0123456789abcdef", "views.json"])
        self.assertIn("Kept, as not the dashboard's own: usage-ids-2/0123456789abcdef, views.json; the folder stays "
                      "for them.", lines)

    def test_G13_3_beside_a_newer_versions_files_with_nothing_fresh_it_names_that_version(self):
        self.every_own_name()
        now = time.time()
        self.put("snapshot.json", json.dumps({"tool": d.NAME, "version": "9.0", "at": now - 1000, "format": 99}))
        self.put("usage-index-9.json")  # a name this copy does not know
        code, lines = self.run_it(now=now)
        self.assertEqual(code, d.NEWER_EXIT, lines)
        self.assertEqual(sorted(listing(self.folder)), ["usage-index-9.json"])  # its own names taken, the rest kept
        self.assertIn("Kept, as not this copy's own: usage-index-9.json; the folder stays for them.", lines)
        self.assertIn(f"newer: version 9.0 of this dashboard wrote here {d.human_time(1000)} ago; this copy is version "
                      f"{d.VERSION}, and what is kept may be that version's own.", lines)
        self.assertEqual(lines[-1], "1. Ask for the uninstall again in a session started since the update: that session "
                                    "runs version 9.0.")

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

    def test_G2_15_beside_a_young_snapshot_it_cannot_read_it_takes_nothing_and_an_older_one_never_blocks_it(self):
        path = self.put("snapshot.json", '{"tool"')
        self.put("counters.json")
        before = listing(self.folder)
        code, lines = d.uninstall(self.folder, script=SCRIPT, now=os.stat(path).st_mtime + 119)
        self.assertEqual((code, lines), (1, [
            "stopped: the snapshot could not be read (JSONDecodeError) and may have been written less than 2 minutes ago, so "
            "it is not known whether a newer version of this dashboard is at work here. Nothing was taken away.",
            f"1. Ask for the uninstall again in 2 minutes: {AGAIN}"]))
        self.assertEqual(listing(self.folder), before)
        self.assertEqual(d.uninstall(self.folder, script=SCRIPT, now=os.stat(path).st_mtime + 120)[0], 0)
        self.assertFalse(os.path.exists(self.folder))

    def test_G2_15_a_page_json_it_cannot_read_stops_it_at_any_age_with_the_file_to_remove(self):
        for age in (0, 10**7):
            with self.subTest(age=age):
                path = self.put("page.json", '{"key"')
                self.put("counters.json")
                self.put(d.LOCK_NAME)  # the lock's own empty file, which any ask makes
                before = listing(self.folder)
                code, lines = d.uninstall(self.folder, script=SCRIPT, now=os.stat(path).st_mtime + age)
                self.assertEqual((code, lines), (1, [
                    "stopped: page.json could not be read (JSONDecodeError), so this uninstall cannot say whether the page's "
                    "program is running. Nothing was taken away and nothing was ended.",
                    "1. If the page's program is running, end it: Ctrl-C where it runs.",
                    f"2. Then remove this one file yourself: {path}",
                    f"3. Ask for the uninstall again: {AGAIN}"]))
                self.assertEqual(listing(self.folder), before)

    def test_G13_3_a_running_page_stops_it_before_anything_and_ends_nothing(self):
        self.every_own_name()
        now = time.time()
        self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 2}))
        before = listing(self.folder)
        code, lines = self.run_it(now=now)
        self.assertEqual((code, listing(self.folder)), (1, before))
        self.assertEqual(lines, PAGE_STOP(2))  # D111: what is known, never "running" as a fact
        self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 60}))  # an old stamp: not running
        self.assertEqual(self.run_it(now=now)[0], 0)

    def test_G13_3_a_page_ended_by_a_hang_up_is_said_may_still_be_running_and_the_next_ask_after_the_window_works(self):
        """Seen 2026-12-11: closing the terminal a page runs in (a hang-up) ended the page's program without clearing its
        key, and the uninstall asked at once said as fact "the page's program is running", sending the person to a
        Ctrl-C in a window that was gone. A REAL page's program, ended by SIGHUP: the uninstall says only what it knows
        (the link's renewal and its age), takes nothing away, exits 1; asked again after the window, it takes the
        files away and exits 0."""
        import select
        import signal
        import subprocess
        child = ("import signal, sys; signal.signal(signal.SIGHUP, signal.SIG_DFL); "  # a suite under nohup hands on "ignored"
                 "sys.path.insert(0, sys.argv[1]); import dashboard as d; "
                 "d.table_owner = lambda root, me: (lambda peer, local: d.PEER_OWN); "
                 "sys.exit(d.main(['dashboard.py', 'page']))")
        scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
        env = dict(os.environ, XDG_DATA_HOME=self.parent)
        p = subprocess.Popen([sys.executable, "-I", "-c", child, scripts], env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            ready, _, _ = select.select([p.stdout], [], [], 10.0)
            self.assertTrue(ready, "the page printed no link within 10 s")
            self.assertTrue(p.stdout.readline().decode().startswith("The page: http://127.0.0.1:"))
            p.send_signal(signal.SIGHUP)  # what closing its terminal sends
            p.wait(timeout=10)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
            p.stdout.close()
            p.stderr.close()
        with open(os.path.join(self.folder, "page.json"), encoding="utf-8") as f:
            page = json.load(f)
        self.assertIsInstance(page.get("key"), str)  # its key kept: the case the words are for
        before = listing(self.folder)
        now = time.time()
        code, lines = self.run_it(now=now)
        after = listing(self.folder)
        self.assertEqual((code, {k: after.get(k) for k in before}), (1, before))  # exit 1, nothing taken away (its lock
        self.assertEqual(set(after) - set(before), {d.LOCK_NAME})  # file made to take the lock is the only new name)
        self.assertEqual(lines, PAGE_STOP(int(d.human_time(now - page["alive_at"]).split()[0])))
        code, lines = self.run_it(now=page["alive_at"] + 3 * d.PAGE_BEAT_S + 1)  # after the window
        self.assertEqual(code, 0, lines)
        self.assertFalse(os.path.exists(self.folder), lines)

    def test_G13_3_the_wait_the_page_stop_names_is_the_codes_own_window(self):
        self.every_own_name()
        real = d.PAGE_BEAT_S
        self.addCleanup(setattr, d, "PAGE_BEAT_S", real)
        d.PAGE_BEAT_S = 4.0
        now = time.time()
        self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 2}))
        self.assertEqual(self.run_it(now=now)[1][-1], f"2. Ask for the uninstall again in 12 s: {AGAIN}")
        self.put("page.json", json.dumps({"key": "k", "port": 1, "alive_at": now - 13}))  # past 3 beats of 4 s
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
        self.assertGreater(len(names), 15)
        for n in sorted(names):
            self.assertTrue(d.own_entry(n, os.path.splitext(n)[1] == "" and n.startswith("usage-ids-")), n)
        self.assertEqual(re.findall(r'os\.path\.join\(folder, (f"[^"]*")\)', src),
                         ['f".{os.path.basename(path)}.{os.getpid()}.tmp"'])  # the cut write's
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


class LinesNameTheirPlace(unittest.TestCase):
    """G13.8 (row D218): each command line the uninstall prints reaches, typed in another window, the folder and the
    Claude Code settings of the run that printed it. XDG_DATA_HOME, LOCALAPPDATA and CLAUDE_CONFIG_DIR may be set in one
    window and not in another: where one names a place a plain window would not take, the line names it."""

    ENV = "LOCALAPPDATA" if os.name == "nt" else "XDG_DATA_HOME"

    def setUp(self):
        self.top = tempfile.mkdtemp(prefix="it's a ")  # a quote and spaces in the path: the line says them quoted
        self.addCleanup(shutil.rmtree, self.top, True)

    @unittest.skipIf(sys.platform == "darwin", "on a Mac the state folder follows no variable")
    def test_G13_8_every_line_the_uninstall_prints_reaches_the_folder_it_ran_on(self):
        home, second = os.path.join(self.top, "home"), os.path.join(self.top, "second")
        first, script = os.path.join(home, ".local", "share", d.NAME), os.path.abspath(d.__file__)
        bin_, asked = os.path.join(self.top, "bin"), os.path.join(self.top, "asked.txt")
        os.makedirs(bin_)
        with open(os.path.join(bin_, "claude"), "w", encoding="utf-8") as f:  # a stand-in: says which settings it was given
            f.write('#!/bin/sh\necho "${CLAUDE_CONFIG_DIR-unset} $*" >> "$ASKED"\n')
        os.chmod(os.path.join(bin_, "claude"), 0o700)
        marks.link(sys.executable, os.path.join(bin_, "python3"))
        plain = {"HOME": home, "PATH": bin_ + os.pathsep + os.environ["PATH"], "LANG": "C.UTF-8", "ASKED": asked, "TMPDIR": self.top}
        there = dict(plain, XDG_DATA_HOME=second, CLAUDE_CONFIG_DIR=os.path.join(self.top, "their settings"))
        typed = {"again": 0, "claude": 0}
        for world in ("took", "unread page.json"):
            for folder in (first, os.path.join(second, d.NAME)):
                shutil.rmtree(folder, ignore_errors=True)
                os.makedirs(folder, 0o700)
                with open(os.path.join(folder, "views.json"), "w", encoding="utf-8") as f:
                    f.write("{}")
            if world == "unread page.json":
                with open(os.path.join(second, d.NAME, "page.json"), "w", encoding="utf-8") as f:
                    f.write("not json")
            r = subprocess.run([sys.executable, "-I", script, "uninstall"], env=there, capture_output=True, text=True,
                               encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
            lines = [ln.rsplit(": ", 1)[1] for ln in r.stdout.splitlines() if " uninstall --folder " in ln or
                     re.search(r": (env .*)?claude plugin ", ln)]
            self.assertTrue(lines, r.stdout + r.stderr)
            for line in lines:
                before = listing(first)
                t = subprocess.run(["/bin/sh", "-c", line], env=plain, capture_output=True, text=True, encoding="utf-8",
                                   timeout=60, stdin=subprocess.DEVNULL)
                self.assertEqual(listing(first), before, f"{world}: typed {line!r}, it reached the other folder: {t.stdout}")
                if "claude plugin" in line:
                    typed["claude"] += 1
                    with open(asked, encoding="utf-8") as f:
                        self.assertTrue(f.read().splitlines()[-1].startswith(there["CLAUDE_CONFIG_DIR"] + " plugin "), line)
                else:
                    typed["again"] += 1
                    self.assertIn(os.path.join(second, d.NAME), t.stdout, line)
        self.assertGreaterEqual(min(typed.values()), 1, typed)

    def test_G13_8_a_place_a_plain_window_takes_by_itself_is_not_named(self):
        home = os.path.expanduser("~")
        for env in ({}, {"XDG_DATA_HOME": ""}, {"XDG_DATA_HOME": os.path.join(home, ".local", "share")},
                    {"CLAUDE_CONFIG_DIR": os.path.join(home, ".claude")}, {"LOCALAPPDATA": os.path.join(home, "AppData", "Local")}):
            for var in ("XDG_DATA_HOME", "CLAUDE_CONFIG_DIR", "LOCALAPPDATA"):
                for windows in (False, True):
                    self.assertEqual(d.at_place("a line", var, windows, env), "a line", (env, var))

    def test_G13_8_each_shells_form_names_the_folder_and_windows_window_has_its_own_back(self):
        folder, none = os.path.join(self.top, "a $b", d.NAME), lambda: d.Answer(d.NOT_PRESENT)
        real = lambda: d.Answer(d.VALUE, "C:\\P\\python.exe\n")  # noqa: E731
        self.assertEqual(d.again_line("/x/y.py", windows=False, folder=folder), f"python3 -I /x/y.py uninstall --folder {shlex.quote(folder)}")
        self.assertEqual(d.again_line("C:\\y.py", windows=True, ask=none, folder=folder),
                         "in PowerShell: $env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -3 -I 'C:\\y.py' uninstall --folder '"
                         + folder.replace("'", "''") + "'")
        self.assertNotIn("LOCALAPPDATA", d.again_line("C:\\y.py", windows=True, ask=none, folder=folder))  # py looks there too
        self.assertEqual(d.again_line("C:\\y.py", windows=True, ask=real, folder=folder),  # a $ or an & in it: one shell's form
                         "in PowerShell: python -I 'C:\\y.py' uninstall --folder '" + folder.replace("'", "''") + "'")
        self.assertEqual(d.again_line("C:\\a b\\y.py", windows=True, ask=real), 'python -I "C:\\a b\\y.py" uninstall')
        # Claude Code takes its folder by the variable alone: in PowerShell for that line, the window's own put back
        self.assertEqual(d.at_place("claude plugin list", "CLAUDE_CONFIG_DIR", True, {"CLAUDE_CONFIG_DIR": "D:\\it's $a"}),
                         "in PowerShell: $was=$env:CLAUDE_CONFIG_DIR; $env:CLAUDE_CONFIG_DIR='D:\\it''s $a'; claude plugin list; "
                         "$env:CLAUDE_CONFIG_DIR=$was")

    def test_G13_8_the_folder_goes_unnamed_only_where_this_window_and_a_plain_one_take_it(self):
        ordinary = os.path.join(os.path.expanduser("~"), *d.PLACES[self.ENV], d.NAME)
        for here, folder, named in ((ordinary, ordinary, ""), (os.path.join(self.top, d.NAME), ordinary, ordinary),
                                    (os.path.join(self.top, d.NAME),) * 2 + (os.path.join(self.top, d.NAME),)):
            with mock.patch.object(d, "state_folder", lambda h=here: h):
                self.assertEqual(d.folder_named(folder, os.name == "nt"), named)

    def test_G13_8_one_place_in_the_code_makes_each_line(self):
        with open(d.__file__, encoding="utf-8") as f:
            code = f.read()
        for words, times in (("claude plugin uninstall ", 1), ("claude plugin marketplace remove ", 1),
                             ("claude plugin marketplace list", 1), ("{PLUGIN_LINE}", 0), ("{CATALOG_LINE}", 0), ("{LIST_LINE}", 0)):
            self.assertEqual(code.count(words), times, words)

    def test_G13_8_words_that_name_something_to_type_name_the_place_they_are_for(self):
        """Row D219: the page's words of the terminal view, the list of catalogs, and whose switch for updates it is."""
        home, there = os.path.expanduser("~"), os.path.join(self.top, "second")
        for said in (d.SAID_OTHER, d.SAID_UNREAD, d.SAID_UNREAD_WINDOWS, d.SAID_NOT_STARTED):
            for platform, var in (("linux", "XDG_DATA_HOME"), ("win32", "LOCALAPPDATA")):
                self.assertEqual(d.view_said(said, {var: there}, platform),
                                 f"{said} Where {var} is not {there}, as it is here, that view shows another folder.")
                for ordinary in ({}, {var: os.path.join(home, *d.PLACES[var])}):
                    self.assertEqual(d.view_said(said, ordinary, platform), said)
            self.assertEqual(d.view_said(said, {"XDG_DATA_HOME": there}, "darwin"), said)  # a Mac's folder follows no variable
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": there}):
            listed = d.at_place("claude plugin marketplace list", "CLAUDE_CONFIG_DIR")
            self.assertIn(os.path.basename(there), listed)
            here = os.path.join(self.top, d.NAME)
            os.mkdir(here, 0o700)
            for folder in (os.path.join(self.top, "not there"), here):
                _, lines = d.uninstall(folder, windows=True)
                self.assertIn(f"({listed})", "\n".join(lines))
        whose = "the Claude Code started with CLAUDE_CONFIG_DIR as it is set here"
        for answer in (d.Answer(d.UNREADABLE, why="planted"), d.Answer(d.VALUE, {"on": False, "catalog": "c", "by": None})):
            with mock.patch.object(d, "update_switch", lambda *_, a=answer: a):
                line = d.update_said({"CLAUDE_CONFIG_DIR": there})
                self.assertIn(whose, line)
                self.assertLess(line.index(whose), line.index("/plugin"))
                self.assertNotIn(there, line)  # a line people paste: the variable's name, never the folder
                self.assertNotIn(whose, d.update_said({"CLAUDE_CONFIG_DIR": os.path.join(home, ".claude")}))


if __name__ == "__main__":
    import finish
    finish.main()
