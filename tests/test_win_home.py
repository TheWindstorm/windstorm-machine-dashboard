"""G15.1 (D75), slice two: the person's home on Windows, for the reads of Claude Code's own files (G6, G7, G8). It is
Windows' own answer, the profile folder of this process's own token (GetUserProfileDirectoryW), never an environment
variable, which anyone may set; and it is held to be the person's own as the state folder is (G15.2). In three
answers: the person's own; not theirs; could not be read. A USERPROFILE that names another folder is said in the
tool's log and never followed (the maintainer's ruling of 2026-12-04).

Windows' answers come through a stand-in for the layer; what a real Windows answers is held in the Windows job."""
import errno
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402
from test_state_windows import ME  # noqa: E402
from test_win_processes import World  # noqa: E402

OTHER = "S-1-5-21-1000-2000-3000-1002"


class Profile(World):
    """The layer, with this token's profile folder and each path's owner."""

    def __init__(self, profile, owners=None, **over):
        super().__init__(**over)
        self.__dict__["profile_is"] = profile
        self.__dict__["owners"] = owners or {}
        self.__dict__["owned"] = []

    def __getattribute__(self, name):
        if name in ("profile_is", "owners", "owned"):
            return object.__getattribute__(self, "__dict__")[name]
        return super().__getattribute__(name)

    def profile(self):
        if isinstance(self.profile_is, BaseException):
            raise self.profile_is
        return self.profile_is

    def owner(self, path):
        self.owned.append(path)
        got = self.owners.get(path, ME)
        if isinstance(got, BaseException):
            raise got
        return got


class Home(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.home = os.path.join(self.top, "Users", "me")
        self.elsewhere = os.path.join(self.top, "Users", "someone")
        self.folder = os.path.join(self.top, "state")
        for p in (self.home, self.elsewhere, self.folder):
            os.makedirs(p)

    def read(self, world, env=None):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world), \
                mock.patch.dict(os.environ, env if env is not None else {"USERPROFILE": self.home}):
            return d.win_home(self.folder)

    def logged(self):
        path = os.path.join(self.folder, "collector.log")
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_G15_1_the_home_is_windows_own_profile_folder_of_this_token_and_the_persons_own(self):
        world = Profile(self.home)
        a = self.read(world)
        self.assertEqual((a.kind, a.value), (d.VALUE, self.home))
        self.assertEqual(world.owned, [self.home])
        self.assertEqual(self.logged(), "")

    def test_G15_1_a_userprofile_naming_another_folder_is_said_in_the_log_and_never_followed(self):
        world = Profile(self.home)
        a = self.read(world, {"USERPROFILE": self.elsewhere})
        self.assertEqual((a.kind, a.value), (d.VALUE, self.home))
        self.assertNotIn(self.elsewhere, world.owned)
        said = self.logged()
        self.assertIn("USERPROFILE names another folder than Windows' own profile of this account", said)
        self.assertNotIn(self.elsewhere, said)  # the log names no path
        self.assertEqual(self.read(Profile(self.home), {}).value, self.home)  # none set: nothing said of it

    def test_G15_1_a_profile_folder_that_is_not_the_persons_own_is_not_read(self):
        a = self.read(Profile(self.home, owners={self.home: OTHER}))
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertIn("is not this account's own", a.why)
        self.assertNotIn(self.home, a.why)

    def test_G15_1_a_profile_folder_that_could_not_be_found_or_whose_owner_could_not_be_read_is_said(self):
        a = self.read(Profile(PermissionError(errno.EACCES, "Access is denied")))
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertIn("could not be found (PermissionError)", a.why)
        a = self.read(Profile(self.home, owners={self.home: PermissionError(errno.EACCES, "x")}))
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertIn("whose it is could not be read (PermissionError)", a.why)

    def test_G15_1_the_layer_asks_windows_for_the_profile_by_the_token_never_the_environment(self):
        with open(d.__file__, encoding="utf-8") as f:
            src = f.read()
        start = src.index("    def profile(self):")
        body = src[start:src.index("\n    def ", start + 1)]
        self.assertIn("GetUserProfileDirectoryW", body)
        self.assertNotIn("environ", body)
        start = src.index("\ndef win_home(")
        body = src[start:src.index("\ndef ", start + 1)]
        self.assertNotIn("expanduser", body)


if __name__ == "__main__":
    import finish
    finish.main()
