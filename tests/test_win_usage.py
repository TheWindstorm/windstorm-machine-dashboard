"""G15.1 (D75), slice two: Claude Code's usage figures and account file on Windows (G7). The same files under the
person's home, read by the same readers as on Linux and a Mac; only the home is found Windows' way (win_home): the
profile folder of this process's own token, never USERPROFILE, with no owner test on the folder itself, as on Unix
(the maintainer's rulings of 2026-12-04). What Claude Code keeps on Windows is not claimed as seen until it is.

Windows' answers come through a stand-in for the layer."""
import json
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
from test_usage import MARK, T0, assistant, user  # noqa: E402
from test_win_home import SYSTEM, Profile  # noqa: E402

UID = 4242
ACCOUNT = {"firstStartTime": "2026-03-01T12:00:00.000Z", "userID": MARK,
           "oauthAccount": {"emailAddress": f"{MARK}@example.org", "planDisplayName": "Max"}}
RECORDS = [user(T0 - 50), assistant(T0 - 40, out=20), assistant(T0 - 30, out=5, mid="msg-b")]


def plant(home, account, records):
    os.makedirs(os.path.join(home, ".claude", "projects", "a-project"))
    with open(os.path.join(home, ".claude.json"), "w", encoding="utf-8") as f:
        json.dump(account, f)
    with open(os.path.join(home, ".claude", "projects", "a-project", "sid-1.jsonl"), "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    for path in (os.path.join(home, ".claude.json"), os.path.join(home, ".claude", "projects", "a-project", "sid-1.jsonl")):
        os.utime(path, (T0 - 100, T0 - 100))  # one time for every plant: the readers say the files' times


def unstamped(x):
    """An answer with the times of its readings taken out: two reads made a moment apart differ in them alone."""
    if isinstance(x, dict):
        return {k: unstamped(v) for k, v in x.items() if k != "at"}
    if isinstance(x, list):
        return [unstamped(v) for v in x]
    return x


class SameReaders(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        # Linux: the account database names the home under the root
        self.root = os.path.join(self.top, "linux")
        os.makedirs(os.path.join(self.root, "etc"))
        with open(os.path.join(self.root, "etc", "passwd"), "w", encoding="utf-8") as f:
            f.write(f"me:x:{UID}:{UID}::/home/me:/bin/bash\n")
        plant(os.path.join(self.root, "home", "me"), ACCOUNT, RECORDS)
        # Windows: the profile folder, and a USERPROFILE naming another folder with other files in it
        self.home = os.path.join(self.top, "Users", "me")
        self.elsewhere = os.path.join(self.top, "Users", "someone")
        plant(self.home, ACCOUNT, RECORDS)
        plant(self.elsewhere, dict(ACCOUNT, oauthAccount={"planDisplayName": "Elsewhere"}),
              RECORDS + [assistant(T0 - 20, out=9999, mid="msg-elsewhere")])
        self.states = []

    def state(self):
        s = tempfile.mkdtemp(dir=self.top)
        self.states.append(s)
        return s

    def linux(self, read):
        with mock.patch.object(d, "IS_WINDOWS", False):  # the same files read Linux's way, on any machine
            return read(self.root, UID, self.state(), T0)

    def windows(self, read, world=None, *args):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world or Profile(self.home)), \
                mock.patch.dict(os.environ, {"USERPROFILE": self.elsewhere}):
            return read("/", None, self.state(), T0, *args)

    def test_G15_1_usage_on_windows_is_read_from_the_profile_folder_by_the_same_reader(self):
        linux = self.linux(d.read_usage)
        win = self.windows(d.read_usage)
        self.assertEqual(linux.kind, d.VALUE, linux.why)
        self.assertEqual(unstamped(win.as_dict()), unstamped(linux.as_dict()))  # the profile's, never USERPROFILE's
        self.assertNotIn(MARK, json.dumps(win.as_dict()))

    def test_G15_1_the_account_file_on_windows_is_read_from_the_profile_folder_by_the_same_reader(self):
        linux = self.linux(d.read_account)
        win = self.windows(d.read_account)
        self.assertEqual(linux.kind, d.VALUE, linux.why)
        self.assertEqual(unstamped(win.as_dict()), unstamped(linux.as_dict()))
        self.assertEqual(win.value["plan"]["value"], "Max")  # never Elsewhere
        self.assertNotIn(MARK, json.dumps(win.as_dict()))

    def test_G15_1_a_profile_folder_the_system_owns_is_read_for_usage_and_the_account_as_on_unix(self):
        for read in (d.read_usage, d.read_account):  # the hosted runner's profile folder is SYSTEM's
            linux = self.linux(read)
            a = self.windows(read, Profile(self.home, owners={self.home: SYSTEM}))
            self.assertEqual(a.kind, d.VALUE, read.__name__)
            self.assertEqual(unstamped(a.as_dict()), unstamped(linux.as_dict()), read.__name__)


if __name__ == "__main__":
    import finish
    finish.main()
