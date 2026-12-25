"""G13.3 and G15.2 on Windows itself: what the uninstall could wrongly take. tests/test_state_windows.py holds the same
rules on any machine with Windows' answers stood in; here nothing is stood in: real junctions, a real access list and
files really given to another owner, in a temporary folder of this test's own.

Each test first asks Windows whether the case is there at all, and is not run here, in words, where it is not: a run
that may not go through a junction (Windows 11 refuses that to a process of an ssh sign-in, error 448) would leave
everything behind one untouched whatever the uninstall did, and that is no proof."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run here says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

SYSTEM = "S-1-5-18"          # another account that every Windows has
OWNER_RIGHTS = "S-1-3-4"     # a deny for the account alone leaves the owner its own rights
HELD_BACK = "--held-back"    # how run_it_held_back starts this file as its child
ID, OTHER_ID = "0123456789abcdef", "fedcba9876543210"  # names the uninstall would take in a usage-ids folder


SAID = []  # told after the last test: a line of its own between a test's name and its "ok" would part the two


def tearDownModule():
    for line in SAID:
        print(line)
    machine_guard.check()


def icacls(path, *args):
    """Windows' own, by its full path: the one form the guard lets through, on a path of the suite's own (G14.3)."""
    tool = os.path.join(os.environ["SystemRoot"], "System32", "icacls.exe")
    return subprocess.run([tool, path, *args], executable=tool, capture_output=True, timeout=60,
                          stdin=subprocess.DEVNULL).returncode


def let_go():
    """This process puts down, in its own token, the rights to back up and to restore. Windows numbers them 17
    and 18 on every machine. The names of those that were switched on."""
    import ctypes as c
    from ctypes import wintypes as w

    class Rights(c.Structure):  # TOKEN_PRIVILEGES with room for two: each a number of two words, and its state
        _fields_ = [("count", w.DWORD), ("each", w.DWORD * 6)]
    adv, k = c.WinDLL("advapi32", use_last_error=True), c.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    adv.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)]
    adv.AdjustTokenPrivileges.argtypes = [w.HANDLE, w.BOOL, c.POINTER(Rights), w.DWORD, c.POINTER(Rights),
                                          c.POINTER(w.DWORD)]
    h, before, size = w.HANDLE(), Rights(), w.DWORD()
    if not adv.OpenProcessToken(k.GetCurrentProcess(), 0x28, c.byref(h)):  # to change it, and to be told what it was
        raise c.WinError(c.get_last_error())
    down = Rights(2, (17, 0, 0, 18, 0, 0))
    if not adv.AdjustTokenPrivileges(h, False, c.byref(down), c.sizeof(before), c.byref(before), c.byref(size)):
        raise c.WinError(c.get_last_error())
    k.CloseHandle(h)
    return [{17: "to back up", 18: "to restore"}[before.each[3 * i]] for i in range(before.count) if before.each[3 * i + 2] & 2]


def refused(kind, ask, *args):
    try:
        ask(*args)
    except kind:
        return True
    return False


def held_back(folder, listed, whose):
    """The child of run_it_held_back: what it let go of, whether the refusals hold it back, and the uninstall's own answer."""
    rights = let_go()
    first = {"held": rights, "list_refused": refused(PermissionError, os.listdir, listed),
             "owner_refused": bool(whose) and refused(OSError, d._win().owner, whose)}
    code, lines = d.uninstall(folder=folder, script="dashboard.py")
    machine_guard.check()  # what the tool may have swallowed is told here: the runner hears nothing of a child's reach
    print(json.dumps({**first, "code": code, "lines": lines}))


def held(top):
    """Every file under top and its bytes, never through a link or a junction."""
    out = {}
    for e in os.scandir(top):
        st = os.lstat(e.path)
        if d._reparse(st):
            out[e.name] = "a link or a junction"
        elif e.is_dir(follow_symlinks=False):
            out.update({os.path.join(e.name, k): v for k, v in held(e.path).items()} or {e.name: "an empty folder"})
        else:
            with open(e.path, "rb") as f:
                out[e.name] = f.read()
    return out


def administrator():
    """Whether this run is an administrator's, switched on: its token gives the administrators what it makes, by the
    tool's own read of it. shell32 was asked here before, which the suite's guard refuses to a test; only a standard
    account's run ever came to ask (seen 2026-12-25)."""
    return d._win().token()[1] == d.ADMINISTRATORS


class RealWindows(unittest.TestCase):
    """The five that touch Windows' own links, access lists and owners may be left out for three reasons only: 1314 (no right
    to make a link), 448 (no way through a junction over ssh), and no right to give a file away. Anything else is red."""

    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(self.clear)
        self.folder = os.path.join(self.top, "Local", d.NAME)
        os.makedirs(self.folder)
        self.elsewhere = os.path.join(self.top, "elsewhere")  # the person's own files, under names the uninstall takes
        os.mkdir(self.elsewhere)
        for n in (ID, OTHER_ID, "snapshot.json", "views.json", "notes.txt"):
            with open(os.path.join(self.elsewhere, n), "w", encoding="utf-8") as f:
                f.write(f"the person's {n}")
        self.theirs = held(self.elsewhere)

    def clear(self):
        shutil.rmtree(self.top, ignore_errors=True)
        self.assertFalse(os.path.lexists(self.top), "the test's own folder could not be taken away")

    def put(self, *names, words="{}"):
        path = os.path.join(self.folder, *names)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(words)
        return path

    def junction(self, target, path):
        """A real junction, which a standard account may make, and the proof that this run can go through it."""
        import _winapi
        _winapi.CreateJunction(target, path)
        self.addCleanup(lambda: os.path.lexists(path) and os.rmdir(path))  # the junction alone, never what is behind it
        self.assertTrue(d._reparse(os.lstat(path)), path)
        try:
            os.stat(path)  # asked first: the guard asks where the path leads before a list is read, and would stop there
            seen = os.listdir(path)
        except OSError as e:
            if getattr(e, "winerror", None) != 448:  # an untrusted mount point: the one refusal that is Windows' own rule
                raise
            raise unittest.SkipTest("this run may not go through a junction (WinError 448: Windows 11 refuses it to an ssh "
                                    "sign-in), so what is behind one would stay whatever the uninstall did; it is not run "
                                    "here") from None
        self.assertEqual(sorted(seen), sorted(self.theirs))

    def deny(self, path, rights):
        who = [f"*{d._win().token()[0]}", f"*{OWNER_RIGHTS}"]
        self.addCleanup(icacls, path, "/remove:d", *who)  # before the deny, so that half of one is taken back too
        self.assertEqual(icacls(path, "/deny", *(f"{w}:({rights})" for w in who)), 0, path)  # in one call: after the first
        # of two the owner may no longer read the list it is to change

    def run_it_held_back(self, listed, whose=None):
        """The uninstall in a process of its own that first lets go of the two rights which pass over access lists: an
        administrator's session over ssh holds them switched on, and Windows then refuses it nothing. The proof that the
        refusal holds that process back at all comes with its answer, and which of the rights it held is printed."""
        got = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), HELD_BACK, self.folder, listed,
                              whose or ""],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(got.returncode, 0, got.stderr)
        said = json.loads(got.stdout)
        SAID.append(f"{self._testMethodName}: rights held switched on and let go of for the uninstall: "
                    + (", ".join(said["held"]) or "none"))
        self.assertTrue(said["list_refused"], "Windows let this run read a folder its access list refuses: the case is not "
                        "there, and nothing was tried; never a pass and never a skip")
        return said["code"], "\n".join(said["lines"]), said["owner_refused"]

    def give_away(self, *paths):
        for p in paths:
            code = icacls(p, "/setowner", f"*{SYSTEM}")
            if d._win().owner(p) != SYSTEM:
                self.assertFalse(administrator(), f"icacls ended {code}: an administrator's run may give a file to another "
                                 "owner, so this one failed; it is never a skip")
                raise unittest.SkipTest("this Windows account may not give a file to another owner (only a run as "
                                        "administrator may), so another account's file cannot be made here; it is not "
                                        "run here")

    def run_it(self):
        code, lines = d.uninstall(folder=self.folder, script="dashboard.py")
        return code, "\n".join(lines)

    @marks.windows_only("a junction is made and followed by Windows alone", "a real junction among the tool's own files",
                        unix_twin="test_G13_3_anything_not_its_own_is_kept_and_named_and_a_link_is_never_followed")
    def test_G13_3_on_windows_itself_nothing_behind_a_junction_is_taken_and_each_is_kept_and_named(self):
        taken = self.put("band.json")
        self.put("my-notes.txt", words="the person's")
        self.put("usage-ids-9", ID)
        self.junction(self.elsewhere, os.path.join(self.folder, "usage-ids-2"))            # a folder's name of the tool's
        self.junction(self.elsewhere, os.path.join(self.folder, "views.json"))             # a file's name of the tool's
        self.junction(self.elsewhere, os.path.join(self.folder, "usage-ids-9", OTHER_ID))  # one level down
        code, said = self.run_it()
        self.assertEqual(held(self.elsewhere), self.theirs, said)
        self.assertEqual(held(self.folder), {"my-notes.txt": b"the person's", "usage-ids-2": "a link or a junction",
                                             "views.json": "a link or a junction",
                                             os.path.join("usage-ids-9", OTHER_ID): "a link or a junction"}, said)
        self.assertFalse(os.path.lexists(taken))  # the control: the uninstall did take what is its own
        self.assertEqual(code, 1, said)
        self.assertIn("Kept, as not the dashboard's own: my-notes.txt;", said)
        self.assertIn("3 reparse point(s) (a link or a junction), never taken nor followed: "
                      f"usage-ids-2, usage-ids-9/{OTHER_ID}, views.json;", said)

    @marks.windows_only("a file link is made by Windows' own call", "a real link to a file under the tool's own name",
                        unix_twin="test_G13_3_anything_not_its_own_is_kept_and_named_and_a_link_is_never_followed")
    def test_G13_3_on_windows_itself_a_link_to_a_file_is_kept_and_named_and_its_file_stays(self):
        self.put("band.json")
        link = os.path.join(self.folder, "views.json")
        marks.link(os.path.join(self.elsewhere, "views.json"), link)
        code, said = self.run_it()
        self.assertEqual(held(self.elsewhere), self.theirs, said)
        self.assertEqual(held(self.folder), {"views.json": "a link or a junction"}, said)
        self.assertEqual(code, 1, said)
        self.assertIn("1 reparse point(s) (a link or a junction), never taken nor followed: views.json;", said)

    @marks.windows_only("a junction is made and followed by Windows alone", "a state folder that is a real junction",
                        unix_twin="test_G13_3_a_state_folder_that_is_a_link_is_refused_and_nothing_is_taken_through_it")
    def test_G13_3_on_windows_itself_a_state_folder_that_is_a_junction_is_refused_and_nothing_is_taken_through_it(self):
        os.rmdir(self.folder)
        self.junction(self.elsewhere, self.folder)
        code, said = self.run_it()
        self.assertEqual(held(self.elsewhere), self.theirs, said)
        self.assertTrue(d._reparse(os.lstat(self.folder)), said)
        self.assertEqual(code, d.REFUSED_EXIT, said)
        self.assertTrue(said.startswith("refused: "), said)
        self.assertNotIn("took away", said)

    @marks.windows_only("a refusal is planted by an access list", "a folder and a file an access list keeps from this run",
                        unix_twin="test_G13_3_what_could_not_be_read_is_kept_named_and_the_exit_is_not_0")
    def test_G13_3_on_windows_itself_what_an_access_list_refuses_is_kept_and_named_and_the_exit_is_not_0(self):
        taken, inside, whose = self.put("band.json"), self.put("usage-ids-9", ID), self.put("views.json")
        self.deny(os.path.dirname(inside), "RD")  # its list cannot be read
        self.deny(whose, "RC")                    # whose it is cannot be read
        code, said, unread_owner = self.run_it_held_back(os.path.dirname(inside), whose)
        unread = ("usage-ids-9 (PermissionError)", "views.json (")
        if not unread_owner:  # seen on a laptop for an elevated owner: that refusal does not hold it back
            SAID.append("the refusal of whose the file is did not hold this run back; the folder's did")
            unread = unread[:1]
        self.assertEqual(code, 1, said)
        self.assertFalse(os.path.lexists(taken))
        self.assertTrue(os.path.isfile(inside), said)
        self.assertEqual(os.path.isfile(whose), len(unread) == 2, said)
        line = next(x for x in said.split("\n") if x.startswith("Kept, as it could not be read or taken away: "))
        for u in unread:
            self.assertIn(u, line)

    @marks.windows_only("a refusal is planted by an access list", "a state folder whose list an access list refuses",
                        unix_twin="test_G13_3_an_error_is_never_an_absence_in_its_own_first_check")
    def test_G13_3_on_windows_itself_a_state_folder_whose_list_is_refused_loses_nothing_and_is_never_said_to_be_gone(self):
        files = [self.put("band.json"), self.put("views.json"), self.put("usage-ids-9", ID)]
        self.deny(self.folder, "RD")
        code, said, _ = self.run_it_held_back(self.folder)
        self.assertNotEqual(code, 0, said)
        for p in files:
            self.assertTrue(os.path.isfile(p), said)
        self.assertNotIn("is not there", said)
        self.assertNotIn("and its state folder", said)
        self.assertIn("(PermissionError)", said)

    @marks.windows_only("a file is given to another owner by Windows' own call", "another account's file under the tool's names",
                        unix_twin="test_G13_3_another_accounts_file_under_its_names_is_kept")
    def test_G13_3_on_windows_itself_another_accounts_file_under_its_names_is_kept_and_named(self):
        taken = self.put("band.json")
        theirs = [self.put("views.json", words="another's"), self.put("usage-ids-2", ID, words="another's")]
        self.put("usage-ids-2", OTHER_ID)  # the account's own beside it: taken
        self.give_away(*theirs)
        code, said = self.run_it()
        self.assertEqual(held(self.folder), {"views.json": b"another's",
                                             os.path.join("usage-ids-2", ID): b"another's"}, said)
        self.assertFalse(os.path.lexists(taken))
        self.assertEqual(code, 0, said)
        self.assertIn(f"Kept, as not the dashboard's own: usage-ids-2/{ID}, views.json; the folder stays", said)

    @marks.windows_only("a folder is given to another owner by Windows' own call", "a state folder of another account",
                        unix_twin="test_G13_3_a_folder_not_the_persons_own_is_refused_and_nothing_is_taken")
    def test_G13_3_on_windows_itself_another_accounts_state_folder_is_refused_and_nothing_is_taken(self):
        for n in ("band.json", "views.json", "snapshot.json"):  # files of this account's own in it: still nothing goes
            self.put(n)
        before = held(self.folder)
        self.give_away(self.folder)
        code, said = self.run_it()
        self.assertEqual(held(self.folder), before, said)
        self.assertEqual(code, d.REFUSED_EXIT, said)
        self.assertTrue(said.startswith(f"refused: the state folder {self.folder} is not yours"), said)


if __name__ == "__main__":
    if sys.argv[1:2] == [HELD_BACK]:
        held_back(*sys.argv[2:])
        sys.exit(0)
    import finish
    finish.main()
