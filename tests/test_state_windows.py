"""G15.2 (D76): on Windows the state folder is under the person's local application data; whose it is reads as theirs,
not theirs, or could not be read, by the account that holds it; one collector at a time holds it without a POSIX lock
(the maintainer's ruling of 2026-12-04).

Windows' own answers come through a stand-in for the tool's one Windows layer (d.WIN: the token's user and the owner
it gives new objects, a path's owner, a process's account and image) and a stand-in for msvcrt's lock, so the rule is
held here on any machine. The three worlds are the ones seen on a Windows laptop, by their printed values (log sha256
d30766ca999b52de): an elevated administrator (new objects owned by the administrators), the same account under a
filtered token (new objects owned by the account, though the token reads as elevated), and a standard account. What
Windows itself does (the far byte read while held, a real owner read through a path outside cp1252) is held by
tests/windows_state_real.py in the Windows job."""
import contextlib
import errno
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run here says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ME = "S-1-5-21-1000-2000-3000-1001"       # the account
OTHER = "S-1-5-21-1000-2000-3000-1002"    # another account on the machine
ADMINS = "S-1-5-32-544"                   # the administrators

ELEVATED = (ME, ADMINS)   # seen: an elevated administrator's new objects are owned by the administrators
FILTERED = (ME, ME)       # seen: the same account under a filtered token: the account owns what it makes
STANDARD = (ME, ME)       # seen: a standard account


class StandIn:
    """The tool's Windows layer as a world: the token's (user, owner of new objects), each path's owner (the token's
    owner of new objects where none is set, as Windows does), each process's (account, image)."""

    def __init__(self, token=STANDARD, owners=None, procs=None):
        self.user, self.new_owner = token
        self.owners, self.procs, self.asked = dict(owners or {}), dict(procs or {}), []

    def token(self):
        return self.user, self.new_owner

    def owner(self, path):
        self.asked.append(path)
        got = self.owners.get(os.path.normcase(path), self.new_owner)
        if isinstance(got, BaseException):
            raise got
        return got

    def process(self, pid):
        got = self.procs.get(pid, ProcessLookupError(pid))
        if isinstance(got, BaseException):
            raise got
        return got


class Msvcrt:
    """msvcrt's lock as Windows has it: a lock of n bytes from the file's current position; LK_NBLCK refuses at once
    with EACCES where another handle holds any of those bytes. Each call is kept with the position it was made at."""
    LK_UNLCK, LK_LOCK, LK_NBLCK, LK_RLCK, LK_NBRLCK = 0, 1, 2, 3, 4

    def __init__(self, held=False, fails=None):
        self.held, self.fails, self.calls = held, fails, []

    def locking(self, fd, mode, n):
        self.calls.append((os.lseek(fd, 0, os.SEEK_CUR), mode, n))
        if self.fails is not None:
            raise OSError(self.fails, os.strerror(self.fails))
        if mode == self.LK_NBLCK and self.held:
            raise PermissionError(errno.EACCES, "held")


class Base(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.local = os.path.join(self.top, "AppData", "Local")
        os.makedirs(self.local)
        self.folder = os.path.join(self.local, d.NAME)

    def world(self, win, lock=None):
        """Windows, as the tool sees it, for the test's length."""
        for patch in (mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", win),
                      mock.patch.object(d, "_msvcrt", lambda: lock or Msvcrt()),
                      mock.patch.dict(os.environ, {"LOCALAPPDATA": self.local})):
            patch.start()
            self.addCleanup(patch.stop)
        return win


class Where(Base):
    def test_G15_2_the_state_folder_is_under_local_app_data(self):
        self.world(StandIn())
        self.assertEqual(d.state_folder(), self.folder)

    def test_G15_2_local_app_data_unset_or_empty_is_a_stop_with_words_never_the_home_folder(self):
        self.world(StandIn())
        for value in (None, ""):
            env = {k: v for k, v in os.environ.items() if k != "LOCALAPPDATA"}
            if value is not None:
                env["LOCALAPPDATA"] = value
            with mock.patch.dict(os.environ, env, clear=True):
                with self.assertRaises(d.NoPlace) as said:
                    d.state_folder()
            words = str(said.exception)
            self.assertIn("LOCALAPPDATA is not set", words, value)
            self.assertNotIn(os.path.expanduser("~"), words)  # never a quiet fallback to the home folder
            self.assertIn("nothing was read or made", words)

    def test_G15_2_local_app_data_that_is_no_folder_or_cannot_be_read_says_which(self):
        self.world(StandIn())
        afile = os.path.join(self.top, "a file")
        with open(afile, "w", encoding="utf-8") as f:
            f.write("x")
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": afile}):
            with self.assertRaises(d.NoPlace) as said:
                d.state_folder()
        self.assertIn("is not a folder", str(said.exception))
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": os.path.join(self.top, "gone")}):
            with self.assertRaises(d.NoPlace) as said:
                d.state_folder()
        self.assertIn("is not a folder", str(said.exception))  # not there: no folder to make the state folder in
        real = os.stat

        def refused(path, *a, **k):
            if os.fspath(path) == self.local:
                raise PermissionError(errno.EACCES, "refused")
            return real(path, *a, **k)
        with mock.patch("os.stat", refused):
            with self.assertRaises(d.NoPlace) as said:
                d.state_folder()
        self.assertIn("could not be read (PermissionError)", str(said.exception))
        self.assertNotIn("is not a folder", str(said.exception))  # an error is never an absence


class Whose(Base):
    def test_G15_2_the_three_worlds_seen_each_read_the_folder_they_make_as_theirs(self):
        for name, token in (("elevated", ELEVATED), ("filtered", FILTERED), ("standard", STANDARD)):
            shutil.rmtree(self.folder, ignore_errors=True)
            self.world(StandIn(token))
            d.own_folder(self.folder)  # made by this token: its owner is the one the token gives new objects
            self.assertTrue(os.path.isdir(self.folder), name)

    def test_G15_2_whose_it_is_reads_in_three_answers_by_the_accounts_sid(self):
        win = self.world(StandIn(STANDARD))
        os.makedirs(self.folder)
        key = os.path.normcase(self.folder)
        d.own_folder(self.folder)  # theirs
        self.assertIn(self.folder, win.asked)
        win.owners[key] = OTHER
        with self.assertRaises(d.NotOurs) as no:
            d.own_folder(self.folder)  # not theirs
        self.assertEqual(no.exception.why, "")
        win.owners[key] = PermissionError(errno.EACCES, "refused")
        with self.assertRaises(d.NotOurs):
            d.own_folder(self.folder)  # could not be read: refused, never taken as theirs

    def test_G15_2_the_administrators_are_mine_only_where_this_token_gives_them_new_objects(self):
        for token, mine in ((ELEVATED, True), (FILTERED, False), (STANDARD, False)):
            shutil.rmtree(self.folder, ignore_errors=True)
            os.makedirs(self.folder)
            self.world(StandIn(token, owners={os.path.normcase(self.folder): ADMINS}))
            if mine:
                d.own_folder(self.folder)
            else:
                with self.assertRaises(d.NotOurs, msg=token):
                    d.own_folder(self.folder)
        os.makedirs(self.folder, exist_ok=True)
        self.world(StandIn((ME, OTHER), owners={os.path.normcase(self.folder): OTHER}))
        with self.assertRaises(d.NotOurs):
            d.own_folder(self.folder)  # only the administrators: no other owner the token names is taken as mine

    def test_G15_2_no_mode_is_set_on_windows(self):
        self.world(StandIn())
        with mock.patch("os.chmod", side_effect=AssertionError("chmod on Windows")), \
                mock.patch("os.fchmod", side_effect=AssertionError("fchmod on Windows"), create=True):
            d.own_folder(self.folder)
            fd = os.open(os.path.join(self.folder, "x"), os.O_RDWR | os.O_CREAT, 0o600)
            try:
                d._narrow(fd)
            finally:
                os.close(fd)


class WayBack(Base):
    """A folder made by a run as administrator, met by a run that is not: not theirs, its cause named and one next
    step; nothing is deleted and no ownership is taken."""
    WORDS = ("was made by a run as administrator",
             "run the uninstall once as administrator, or start the dashboard as administrator")

    def setUp(self):
        super().setUp()
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.before = sorted(os.listdir(self.folder))

    def test_G15_2_collect_names_the_cause_and_the_way_back(self):
        self.world(StandIn(STANDARD, owners={os.path.normcase(self.folder): ADMINS}))
        word = d.collect(root=self.top, folder=self.folder, path="")
        self.assertEqual(word, "refused")
        said = d.collect_said(word, self.folder)
        for w in self.WORDS:
            self.assertIn(w, said)
        self.assertEqual(sorted(os.listdir(self.folder)), self.before)

    def test_G15_2_uninstall_names_the_cause_and_the_way_back_and_takes_nothing(self):
        self.world(StandIn(STANDARD, owners={os.path.normcase(self.folder): ADMINS}))
        code, lines = d.uninstall(folder=self.folder, script="dashboard.py")
        self.assertEqual(code, d.REFUSED_EXIT)
        for w in self.WORDS:
            self.assertIn(w, "\n".join(lines))
        self.assertEqual(sorted(os.listdir(self.folder)), self.before)

    def test_G15_2_show_and_page_name_the_cause_and_the_way_back_too(self):
        """Every command that meets the folder says it, not `collect` alone: `show` said "no snapshot yet" and `page` one
        sentence with no cause (seen 2026-12-22, read before the Windows sitting)."""
        self.world(StandIn(STANDARD, owners={os.path.normcase(self.folder): ADMINS}))
        code, lines = d.show(root=self.top, folder=self.folder, path="")
        out = io.StringIO()
        with mock.patch.object(d, "state_folder", lambda: self.folder), contextlib.redirect_stdout(out):
            page = d.run_command(["dashboard.py", "page"])
        for said, ended in (("\n".join(lines), code), (out.getvalue(), page)):
            self.assertEqual(ended, 1, said)
            for w in self.WORDS:
                self.assertIn(w, said)
            self.assertNotIn("no snapshot yet", said)
        self.assertEqual(sorted(os.listdir(self.folder)), self.before)

    def test_G15_2_another_accounts_folder_never_names_the_administrator_way(self):
        self.world(StandIn(STANDARD, owners={os.path.normcase(self.folder): OTHER}))
        said = d.collect_said(d.collect(root=self.top, folder=self.folder, path=""), self.folder)
        self.assertNotIn(self.WORDS[0], said)


class Lock(Base):
    def setUp(self):
        super().setUp()
        os.makedirs(self.folder)
        self.fd = os.open(os.path.join(self.folder, d.LOCK_NAME), os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, self.fd)

    def test_G15_2_the_lock_is_one_byte_far_past_the_pid_sought_before_each_lock_and_unlock(self):
        lock = Msvcrt()
        self.world(StandIn(), lock)
        os.write(self.fd, b"4242")  # the position is anywhere: each call seeks first
        self.assertTrue(d._lock_take(self.fd))
        os.lseek(self.fd, 2, os.SEEK_SET)
        d._lock_drop(self.fd)
        self.assertEqual(lock.calls, [(d.LOCK_AT, Msvcrt.LK_NBLCK, 1), (d.LOCK_AT, Msvcrt.LK_UNLCK, 1)])
        self.assertGreater(d.LOCK_AT, 64)  # past the pid text, which another handle reads while the lock is held

    def test_G15_2_held_is_busy_and_any_other_refusal_is_an_error_never_free(self):
        self.world(StandIn(), Msvcrt(held=True))
        self.assertFalse(d._lock_take(self.fd))
        self.world(StandIn(), Msvcrt(fails=errno.EBADF))
        with self.assertRaises(OSError):
            d._lock_take(self.fd)

    def test_G15_2_the_pid_is_read_from_the_start_wherever_the_file_stands(self):
        self.world(StandIn())
        os.write(self.fd, b"4242")
        os.lseek(self.fd, d.LOCK_AT, os.SEEK_SET)
        self.assertEqual(d._head(self.fd), "4242")

    def test_G15_2_collect_held_by_another_run_is_busy_and_names_its_pid_and_program(self):
        os.write(self.fd, b"4242")
        self.world(StandIn(procs={4242: (ME, "C:\\Program Files\\Python313\\python.exe")}), Msvcrt(held=True))
        word = d.collect(root=self.top, folder=self.folder, path="")
        self.assertEqual((word, word.why), ("busy", "held by process 4242 (python.exe)"))


class AccessRefusal(Base):
    """G15.9 (D86): Windows refuses a file by an access entry, not by a mode. The lock file's open refused so is a
    lock that could not be taken: unlocked, nothing read, never busy (no other run holds it) and never free; nothing
    is made but the collector's own log line (seen so on a laptop and on the hosted runner, 2026-12-04)."""

    def test_G15_9_a_lock_file_an_access_entry_refuses_reads_unlocked_nothing_read_nothing_made(self):
        os.makedirs(self.folder)
        lock_path = os.path.join(self.folder, d.LOCK_NAME)
        for name, text in (("snapshot.json", "{}"), (d.LOCK_NAME, "4242")):
            with open(os.path.join(self.folder, name), "w", encoding="ascii") as f:
                f.write(text)
        before = {n: os.path.getsize(os.path.join(self.folder, n)) for n in os.listdir(self.folder)}
        lock = Msvcrt()
        self.world(StandIn(STANDARD, procs={4242: (ME, "C:\\Tools\\python.exe")}), lock)
        real_open = os.open

        def refused(path, *a, **k):  # the access entry: a deny of read and write on the lock file alone
            if os.path.normcase(os.fspath(path)) == os.path.normcase(lock_path):
                raise PermissionError(errno.EACCES, "Access is denied", path)
            return real_open(path, *a, **k)
        with mock.patch("os.open", refused):
            word = d.collect(root=self.top, folder=self.folder, path="")
        self.assertEqual(word, "unlocked")
        said = d.collect_said(word, self.folder)
        self.assertIn("nothing was read", said)
        self.assertNotIn("busy", said)
        self.assertEqual(lock.calls, [])  # no lock asked of a file that could not be opened
        after = {n: os.path.getsize(os.path.join(self.folder, n)) for n in os.listdir(self.folder)}
        self.assertEqual(sorted(set(after) - set(before)), ["collector.log"])
        self.assertEqual({n: after[n] for n in before}, before)  # nothing emptied or removed
        with open(os.path.join(self.folder, "collector.log"), encoding="utf-8") as f:
            self.assertIn("the lock file could not be opened (PermissionError); nothing was read", f.read())


class Holder(Base):
    def test_G15_2_the_holder_reads_in_three_answers_and_is_never_free(self):
        win = self.world(StandIn(procs={1: (ME, "C:\\Tools\\python.exe"), 2: (OTHER, "C:\\x\\y.exe"),
                                        3: PermissionError(errno.EACCES, "refused"), 4: OSError(errno.EIO, "x")}))
        self.assertEqual(d._lock_holder(self.top, "1"), "held by process 1 (python.exe)")
        self.assertEqual(d._lock_holder(self.top, "2"), "held by process 2, not one of yours")
        self.assertEqual(d._lock_holder(self.top, "3"), "held by a process this account cannot name")
        self.assertEqual(d._lock_holder(self.top, "4"), "held; its holder could not be read")
        self.assertEqual(d._lock_holder(self.top, "5"), "held, with no holder named")  # gone
        self.assertNotIn("C:\\", d._lock_holder(self.top, "1"))  # the program's name, never its path
        self.assertEqual(win.asked, [])  # no path's owner is asked for a process


JUNCTION = 0xA0000003  # IO_REPARSE_TAG_MOUNT_POINT: a junction's tag, a name surrogate (bit 0x20000000)
PLACEHOLDER = 0x9000001A  # IO_REPARSE_TAG_CLOUD: a cloud file's placeholder (OneDrive's kind), no name surrogate


class Reparse(Base):
    """A reparse point that is a link or a junction (its tag a name surrogate) is refused at the folder, the lock file
    and every file the uninstall would take, counted and named; one that is no link (a cloud placeholder) is the plain
    file or folder it stands for (D156). os.lstat is the read, its st_file_attributes and st_reparse_tag the marks."""

    def marked(self, *paths, tag=JUNCTION):
        real = os.lstat
        keys = {os.path.normcase(p) for p in paths}

        class St:
            def __init__(self, st):
                self._st = st

            def __getattr__(self, name):
                if name == "st_file_attributes":
                    return d.FILE_ATTRIBUTE_REPARSE_POINT
                if name == "st_reparse_tag":
                    return tag
                return getattr(self._st, name)

        def lstat(path, *a, **k):
            st = real(path, *a, **k)
            return St(st) if os.path.normcase(os.fspath(path)) in keys else st
        patch = mock.patch("os.lstat", lstat)
        patch.start()
        self.addCleanup(patch.stop)

    def test_G15_2_no_folder_is_made_with_a_mode_on_windows(self):
        """Row D199: there Python writes a mode of 0o700 as a protected list that names the person only as the owner, so a
        folder made from an elevated window shuts the same person's other sessions out. Every making call of the tool
        takes its mode from one place, which gives none on Windows."""
        import ast
        with open(d.__file__, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        making = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                  and n.func.attr in ("mkdir", "makedirs", "mkdtemp", "mkstemp", "TemporaryDirectory", "NamedTemporaryFile")]
        self.assertEqual(sorted(n.func.attr for n in making), ["makedirs", "mkdir"])
        self.assertEqual([[ast.unparse(k.value) for k in n.keywords if k.arg is None] for n in making], [["_folder_mode()"]] * 2)
        self.assertEqual([len(n.args) + sum(k.arg == "mode" for k in n.keywords) for n in making], [1, 1])
        with mock.patch.object(d, "IS_WINDOWS", True):
            self.assertEqual(d._folder_mode(), {})
        with mock.patch.object(d, "IS_WINDOWS", False):
            self.assertEqual(d._folder_mode(), {"mode": 0o700})

    @marks.windows_only("a folder's access list is read by Windows' own call", "the access list of a folder made on Windows",
                        unix_twin="test_G2_8_the_state_folder_is_700_and_its_files_600")
    def test_G15_2_the_state_folder_and_what_is_in_it_inherit_who_may_read_them_on_windows(self):
        """Row D199, on Windows itself: neither the state folder, nor one made in it, nor a file put in its place whole
        carries a protected list; a folder made with a mode is the control, printed, for the Pythons that write one."""
        import ctypes
        import ctypes.wintypes as w
        adv, kern = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        adv.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD] + [ctypes.c_void_p] * 5
        kern.LocalFree.argtypes = [ctypes.c_void_p]

        def protected(path):
            sd = ctypes.c_void_p()
            self.assertEqual(adv.GetNamedSecurityInfoW(path, 1, 4, None, None, None, None, ctypes.byref(sd)), 0, path)
            try:
                revision = ctypes.c_ubyte.from_address(sd.value).value  # a descriptor opens with its revision, a byte of
                control = ctypes.c_uint16.from_address(sd.value + 2).value  # nothing, and its control word (winnt.h)
            finally:
                kern.LocalFree(sd)
            self.assertEqual((revision, control & 0x4), (1, 0x4), path)  # revision 1, and an access list is there at all
            return bool(control & 0x1000)  # SE_DACL_PROTECTED

        top = tempfile.mkdtemp()
        base, control = os.path.join(top, "base"), os.path.join(top, "control")
        os.mkdir(base)
        os.mkdir(control, 0o700)
        print(f"Python {sys.version.split()[0]}: a folder made with mode 0o700 is protected: {protected(control)}")
        folder = os.path.join(base, "a", "state")
        d.own_folder(folder)
        os.mkdir(os.path.join(folder, "in it"), **d._folder_mode())
        d.write_whole(os.path.join(folder, "whole.json"), "{}")
        for path in (folder, os.path.join(folder, "in it"), os.path.join(folder, "whole.json")):
            self.assertFalse(protected(path), path)

    def test_G15_2_a_reparse_point_at_the_folder_is_refused(self):
        self.world(StandIn())
        os.makedirs(self.folder)
        self.marked(self.folder)
        with self.assertRaises(d.NotOurs):
            d.own_folder(self.folder)

    def test_G15_2_a_reparse_point_at_the_lock_file_is_refused_and_nothing_is_read(self):
        self.world(StandIn())
        os.makedirs(self.folder)
        lock = os.path.join(self.folder, d.LOCK_NAME)
        open(lock, "w", encoding="ascii").close()
        self.marked(lock)
        self.assertEqual(d.collect(root=self.top, folder=self.folder, path=""), "unlocked")
        self.assertFalse(os.path.exists(os.path.join(self.folder, "snapshot.json")))

    def test_G15_2_the_log_is_never_written_through_a_link_or_a_reparse_point(self):
        self.world(StandIn())
        os.makedirs(self.folder)
        patch = mock.patch.object(d, "O_NOFOLLOW", 0)  # Windows has none
        patch.start()
        self.addCleanup(patch.stop)
        log = os.path.join(self.folder, "collector.log")
        with open(log, "w", encoding="utf-8") as f:
            f.write("old\n")
        self.marked(log)
        d.log(self.folder, "a line")
        with open(log, encoding="utf-8") as f:
            self.assertEqual(f.read(), "old\n")  # a reparse point there: nothing written
        if hasattr(os, "symlink") and os.name != "nt":  # and through a link the system makes here
            os.remove(log)
            target = os.path.join(self.top, "elsewhere.txt")
            with open(target, "w", encoding="utf-8") as f:
                f.write("keep these\n")
            marks.link(target, log)
            d.log(self.folder, "a line")
            with open(target, encoding="utf-8") as f:
                self.assertEqual(f.read(), "keep these\n")

    def test_G15_2_the_uninstall_takes_no_reparse_point_and_counts_and_names_each(self):
        self.world(StandIn())
        os.makedirs(os.path.join(self.folder, "usage-ids-1"))
        keep = [os.path.join(self.folder, "snapshot.json"), os.path.join(self.folder, "usage-ids-1", "0123456789abcdef")]
        for p in keep + [os.path.join(self.folder, "band.json")]:
            with open(p, "w", encoding="utf-8") as f:
                f.write("{}")
        self.marked(*keep)
        code, lines = d.uninstall(folder=self.folder, script="dashboard.py")
        said = "\n".join(lines)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "band.json")))  # a plain file of its own: taken
        for p in keep:
            self.assertTrue(os.path.exists(p), p)
        self.assertIn("2 reparse point(s)", said)
        self.assertIn("snapshot.json", said)
        self.assertIn("usage-ids-1/0123456789abcdef", said)
        self.assertNotEqual(code, 0)  # the folder stays for what was kept

    def test_G13_3_on_windows_the_uninstall_ends_with_the_two_lines_that_take_the_plugin_and_its_catalog_off(self):
        """D161: 0.1.0's uninstall ended "nothing to do now" on Windows while the plugin and its band were still there.
        Whatever it took or found, the plugin's line comes, then its own catalog's (0.1.0's), then the family's, each last on its
        line; elsewhere no catalog is named, as before."""
        self.world(StandIn())
        plugin, catalog = "claude plugin uninstall " + d.NAME, "claude plugin marketplace remove " + d.NAME
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["name"], d.NAME)  # the catalog's own name

        def said(windows=None):
            code, lines = d.uninstall(folder=self.folder, script="dashboard.py", windows=windows)
            self.assertEqual(code, 0, lines)
            self.assertNotIn("nothing to do now", "\n".join(lines))
            return lines
        for what, files, plugin_at in (("no folder", None, -3), ("its own files", ["band.json"], -4), ("only a file of the person's", ["notes.txt"], -3)):
            with self.subTest(what):
                for windows in (None, False):  # None: as Windows' world here says
                    if files is not None:
                        os.makedirs(self.folder, exist_ok=True)
                        for n in files:
                            with open(os.path.join(self.folder, n), "w", encoding="utf-8") as f:
                                f.write("{}")
                    lines = said(windows)
                    if windows is None:
                        self.assertTrue(lines[plugin_at].endswith(": " + plugin), lines)
                        self.assertTrue(lines[-2].endswith(": " + catalog), lines)
                        self.family_last(lines)
                        self.assertEqual("\n".join(lines).count(catalog), 1)
                    else:
                        self.assertNotIn("marketplace", "\n".join(lines))
        shutil.rmtree(self.folder, ignore_errors=True)
        with self.subTest("a file in its place"):  # a refusal that takes nothing names both lines too
            with open(self.folder, "w", encoding="utf-8") as f:
                f.write("mine")
            self.refused_with(plugin, catalog)
            os.unlink(self.folder)
        with self.subTest("another account's folder"):
            os.makedirs(self.folder)
            d.WIN.owners[os.path.normcase(self.folder)] = OTHER
            self.refused_with(plugin, catalog)

    def refused_with(self, plugin, catalog):
        code, lines = d.uninstall(folder=self.folder, script="dashboard.py")
        self.assertEqual(code, d.REFUSED_EXIT, lines)
        self.assertTrue(lines[-3].endswith(": " + plugin) and lines[-2].endswith(": " + catalog), lines)
        self.family_last(lines)

    def family_last(self, lines):
        """The family's catalog serves other plugins too: its line comes once, last, and never without that condition."""
        self.assertEqual("\n".join(lines).count("claude plugin marketplace remove thewindstorm"), 1)
        self.assertTrue(lines[-1].endswith(": claude plugin marketplace remove thewindstorm"), lines)
        self.assertIn("only if you use no other plugin from it", lines[-1])

    def test_G13_3_on_windows_a_state_folder_that_is_a_link_is_refused_with_both_lines(self):
        """D161, apart from the other refusals: a standard Windows account may make no link, and the rest runs there."""
        self.world(StandIn())
        aside = os.path.join(self.top, "aside")
        os.makedirs(aside)
        marks.link(aside, self.folder)
        self.refused_with("claude plugin uninstall " + d.NAME, "claude plugin marketplace remove " + d.NAME)


    def test_G15_2_a_reparse_point_that_is_no_link_is_the_plain_file_or_folder_it_stands_for(self):
        """D156: a cloud placeholder's tag is no name surrogate: the folder is the person's own as before, and a file of
        the tool's own there is taken by the uninstall as the plain file it is."""
        self.world(StandIn())
        os.makedirs(self.folder)
        band = os.path.join(self.folder, "band.json")
        with open(band, "w", encoding="utf-8") as f:
            f.write("{}")
        self.marked(self.folder, band, tag=PLACEHOLDER)
        d.own_folder(self.folder)  # never NotOurs: no link is there
        code, lines = d.uninstall(folder=self.folder, script="dashboard.py")
        said = "\n".join(lines)
        self.assertFalse(os.path.exists(band), said)
        self.assertNotIn("reparse point", said)

    def test_G15_2_a_lock_or_a_log_that_is_a_reparse_point_but_no_link_is_opened_as_the_plain_file(self):
        """D156: the lock file and the log with a placeholder's tag are opened as the plain files they are."""
        self.world(StandIn())
        os.makedirs(self.folder)
        patch = mock.patch.object(d, "O_NOFOLLOW", 0)  # Windows has none
        patch.start()
        self.addCleanup(patch.stop)
        lock = os.path.join(self.folder, d.LOCK_NAME)
        open(lock, "w", encoding="ascii").close()
        log = os.path.join(self.folder, "collector.log")
        with open(log, "w", encoding="utf-8") as f:
            f.write("old\n")
        self.marked(lock, log, tag=PLACEHOLDER)
        d.log(self.folder, "a line")
        with open(log, encoding="utf-8") as f:
            self.assertIn("a line", f.read())
        self.assertNotEqual(d.collect(root=self.top, folder=self.folder, path=""), "unlocked")


class LockGap(Base):
    """Windows removes no file that is still open, so the uninstall lets the lock go, closes it, then removes it. A run
    that takes the lock in that gap keeps it: the removal is refused, the folder stays, and the words name the holder
    and the one next step; the exit is not success."""

    def test_G15_2_the_lock_is_removed_after_it_is_let_go_and_a_run_that_takes_it_between_is_named(self):
        lock = Msvcrt()
        self.world(StandIn(procs={4242: (ME, "C:\\Tools\\python.exe")}), lock)
        os.makedirs(self.folder)
        path = os.path.join(self.folder, d.LOCK_NAME)
        open(path, "w", encoding="ascii").close()
        real = os.unlink
        order = []

        def unlink(p, *a, **k):
            if os.path.normcase(os.fspath(p)) == os.path.normcase(path):
                order.append(("unlink", [c[1] for c in lock.calls]))
                with open(path, "w", encoding="ascii") as f:
                    f.write("4242")  # another run took the lock in the gap and wrote its pid
                e = PermissionError(errno.EACCES, "in use by another process")
                e.winerror = 32  # ERROR_SHARING_VIOLATION: another handle has it open
                raise e
            return real(p, *a, **k)
        with mock.patch("os.unlink", unlink):
            code, lines = d.uninstall(folder=self.folder, script="dashboard.py")
        said = "\n".join(lines)
        self.assertEqual(order, [("unlink", [Msvcrt.LK_NBLCK, Msvcrt.LK_UNLCK])])  # let go first, then removed
        self.assertEqual(code, d.BUSY_EXIT)
        self.assertIn("the dashboard's lock is held by another run (held by process 4242 (python.exe))", said)
        self.assertIn("the folder stays", said)
        self.assertIn("run the uninstall again when it ends", said.lower())
        self.assertTrue(os.path.isdir(self.folder))

    def test_G15_2_a_holder_this_account_cannot_name_is_said_so(self):
        self.world(StandIn(procs={4242: PermissionError(errno.EACCES, "refused")}))
        self.assertEqual(d._lock_holder(self.top, "4242"), "held by a process this account cannot name")


class PageStop(Base):
    """D111 on Windows: a page's program ended from outside (Stop-Process, a closed window: TerminateProcess, which
    runs no handler of its own) keeps its key, so a link renewed within three beats is said only as what it is: renewed
    N s ago, so its program may still be running. Nothing is taken away; asked again after the window, the uninstall
    takes the files away. The real ending is held by tests/windows_state_real.py in the Windows job."""

    def test_G13_3_on_windows_a_page_renewed_within_the_window_is_said_may_still_be_running_and_after_it_goes(self):
        self.world(StandIn())
        os.makedirs(self.folder)
        now = 1_800_000_000.0
        with open(os.path.join(self.folder, "page.json"), "w", encoding="utf-8") as f:
            f.write('{"key": "k", "port": 1, "alive_at": %r}' % (now - 2))
        before = sorted(os.listdir(self.folder))
        code, lines = d.uninstall(folder=self.folder, now=now, script="dashboard.py")
        self.assertEqual(code, 1, lines)
        self.assertEqual(lines[:2], [
            "stopped: the page renewed its link 2 s ago, so its program may still be running. Nothing was taken away "
            "and nothing was ended.",
            "1. If the page's program is still running, end it: Ctrl-C where it runs."])
        self.assertTrue(lines[2].startswith(f"2. Ask for the uninstall again in {d.human_time(3 * d.PAGE_BEAT_S)}: "),
                        lines[2])
        self.assertNotIn("the page's program is running", "\n".join(lines))  # never said as fact
        self.assertEqual(sorted(set(os.listdir(self.folder)) - {d.LOCK_NAME}), before)
        code, lines = d.uninstall(folder=self.folder, now=now - 2 + 3 * d.PAGE_BEAT_S + 1, script="dashboard.py")
        self.assertEqual(code, 0, lines)
        self.assertFalse(os.path.exists(self.folder), lines)


class Text(Base):
    def test_G15_2_paths_reach_the_windows_layer_whole_as_text(self):
        self.local = os.path.join(self.top, "Zo\u00eb \u674e", "AppData", "Local")  # outside cp1252 too
        os.makedirs(self.local)
        win = self.world(StandIn())
        folder = d.state_folder()
        d.own_folder(folder)
        self.assertEqual(win.asked, [folder])
        self.assertIsInstance(win.asked[0], str)
        self.assertIn("Zo\u00eb \u674e", win.asked[0])


class Layer(unittest.TestCase):
    def test_G15_2_the_windows_layer_is_ctypes_and_msvcrt_of_the_standard_library_alone(self):
        with open(d.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("import ctypes", src)
        self.assertIn("import msvcrt", src)
        self.assertIn("GetNamedSecurityInfoW", src)  # the W calls: a path is text, never bytes of a code page
        self.assertNotIn("GetNamedSecurityInfoA", src)
        self.assertNotIn("QueryFullProcessImageNameA", src)


if __name__ == "__main__":
    import finish
    finish.main()
