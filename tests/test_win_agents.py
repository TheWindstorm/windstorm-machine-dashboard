"""G15.1 (D75), slice two: Claude Code sessions on Windows (G6), by the maintainer's ruling of 2026-12-04.

Windstorm Tardigrade does not run on Windows yet: its census is asked there only once a copy of the version that
brings Windows (TARDIGRADE_WINDOWS) is there, read by the same version line as on Unix; until then the panel says so.
The dashboard's own read answers: Claude Code's own record of a signed-in session, .claude/sessions/<pid>.json under
the person's home, names a session whatever its program's name (claude.exe, or node.exe for one started through
Node) when that process is alive, is this account's, and started before the record was last written (a number used
again by a later process is not that session); beside them, each claude.exe by its name. A session not yet signed in
has no record, and is seen only if it runs as claude.exe: the panel says so. The key file beside a record is never
opened. Whose a claude.exe is reads in three answers.

Windows' answers come through a stand-in for the layer."""
import builtins
import errno
import io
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
from test_state_windows import ME  # noqa: E402
from test_win_home import OTHER, Profile  # noqa: E402
from test_win_processes import T0, proc  # noqa: E402
import test_usage as tu  # noqa: E402  G8.3: said_whole, a fixed sentence whole at a width

MARK = "MARK-of-a-session-key-3b9d"
PROCS = [proc(701, "claude.exe", T0 - 600, 5, 1), proc(702, "node.exe", T0 - 600, 5, 1),    # signed in, both
         proc(703, "claude.exe", T0 - 60, 1, 1),                                              # not signed in yet
         proc(704, "claude.exe", T0 - 600, 1, 1), proc(705, "claude.exe", T0 - 600, 1, 1),   # another's; unread
         proc(707, "python.exe", T0 - 10, 1, 1),                                              # a number used again
         proc(708, "node.exe", T0 - 600, 1, 1)]                                               # any other node.exe
ACCOUNTS = {701: ME, 702: ME, 703: ME, 704: OTHER, 705: PermissionError(errno.EACCES, "Access is denied"),
            707: ME, 708: ME}


def record(sid, name, status="busy", kind="interactive"):
    return {"pid": 0, "sessionId": sid, "name": name, "status": status, "cwd": "C:\\work\\a", "kind": kind,
            "startedAt": (T0 - 590) * 1000, "updatedAt": (T0 - 30) * 1000}


class Agents(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.home = os.path.join(self.top, "Users", "me")
        self.sessions = os.path.join(self.home, ".claude", "sessions")
        os.makedirs(self.sessions)
        self.state = os.path.join(self.top, "state")
        os.makedirs(self.state)
        for pid, body, at in ((701, record("sid-a", "alpha"), T0 - 30), (702, record("sid-b", "beta"), T0 - 30),
                              (706, record("sid-gone", "gone"), T0 - 900),      # its process has ended
                              (707, record("sid-old", "old"), T0 - 900)):       # its number now names python.exe
            self.put(f"{pid}.json", json.dumps(body), at)
        self.put("701.key", MARK, T0 - 30)

    def put(self, name, text, at):
        path = os.path.join(self.sessions, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.utime(path, (at, at))

    def copy(self, version):
        path = os.path.join(self.home, *d.TARDIGRADE_COPY.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(f'VERSION = "{version}"\n')

    def read(self, world=None, asked=None):
        world = world or Profile(self.home, procs=PROCS, accounts=ACCOUNTS)

        def helper(name, *a, **k):
            (asked if asked is not None else []).append(name)
            return d.Answer(d.UNREADABLE, why="planted: no census here")
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world), \
                mock.patch.object(d, "helper", helper), mock.patch.dict(os.environ, {"USERPROFILE": self.home}):
            return d.read_agents("/", None, self.state, T0, "")

    def test_G15_1_a_signed_in_session_is_named_by_its_record_whatever_its_program_and_claude_exe_by_name(self):
        a = self.read()
        self.assertEqual(a.kind, d.VALUE, a.why)
        v = a.value
        self.assertEqual([(s["name"], s["session_id"], s["status"]) for s in v["sessions"]],
                         [("alpha", "sid-a", "busy"), ("beta", "sid-b", "busy")])  # claude.exe, and node.exe
        c = v["counts"]
        self.assertEqual((c["running"], c["no_session_file"], c["other_accounts"], c["account_unread"]), (2, 1, 1, 1))
        self.assertEqual(v["answered_by"], d.BY_OWN)

    def test_G15_1_a_record_that_is_there_and_not_read_is_never_said_to_be_missing(self):
        """Row D151 on Windows: a record half written, and one Windows will not say the time of."""
        self.put("701.json", '{"sessionId": "sid', T0 - 30)
        c = self.read().value["counts"]
        self.assertEqual((c["running"], c["no_session_file"], c["session_file_unread"]), (1, 1, 1))
        real = os.stat

        def stat(path, *a, **k):
            if os.path.basename(os.fspath(path)) == "701.json":
                raise PermissionError(13, "planted")
            return real(path, *a, **k)
        with mock.patch("os.stat", stat):
            c = self.read().value["counts"]
        self.assertEqual((c["running"], c["no_session_file"], c["session_file_unread"]), (1, 1, 1))

    def test_G15_1_a_record_whose_process_ended_or_whose_number_a_later_process_took_is_no_session(self):
        names = [s["session_id"] for s in self.read().value["sessions"]]
        self.assertNotIn("sid-gone", names)
        self.assertNotIn("sid-old", names)

    def test_G15_1_the_key_beside_a_record_is_never_opened(self):
        opened = []
        real_open, real_io_open, real_os_open = builtins.open, io.open, os.open

        def watch(real):
            def opener(path, *a, **k):
                opened.append(os.fspath(path) if not isinstance(path, int) else "")
                return real(path, *a, **k)
            return opener
        with mock.patch("builtins.open", watch(real_open)), mock.patch("io.open", watch(real_io_open)), \
                mock.patch("os.open", watch(real_os_open)):
            a = self.read()
        self.assertTrue(any(p.endswith("701.json") for p in opened))  # the watch sees the reads it should
        self.assertEqual([p for p in opened if p.endswith(".key")], [])
        self.assertNotIn(MARK, json.dumps(a.as_dict()))

    def test_G15_1_tardigrade_is_asked_on_windows_only_from_the_version_that_brings_windows(self):
        for version, asks in ((None, False), ("0.1.11", False), (".".join(map(str, d.TARDIGRADE_WINDOWS)), True)):
            if version:
                self.copy(version)
            asked = []
            v = self.read(asked=asked).value
            self.assertEqual("tardigrade" in asked, asks, version)
            if not asks:
                self.assertIn("Windstorm Tardigrade does not run on Windows yet", v["census_why"], version)

    def test_G15_1_the_panel_says_a_session_not_signed_in_is_seen_only_as_claude_exe(self):
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0,
                "panels": {"agents": {"claude_code": self.read().as_dict()}}}
        drawn = "\n".join(d.draw(snap, "full", 240, now=T0))
        self.assertIn("a session not yet signed in has no record of it, and is seen only if it runs as claude.exe",
                      drawn)
        self.assertIn("1 whose account could not be read", drawn)
        self.assertIn("Windstorm Tardigrade does not run on Windows yet", drawn)

    def test_G15_1_at_80_and_160_columns_the_note_on_sessions_not_signed_in_is_said_whole_under_agents(self):
        """The note is 97 characters: at the full size it goes on over the next line as the fixed sentences of D146 do,
        never handed to the page (the skill's owner's ruling of 2026-12-20, at the merge of 0.1.0 into 0.2.0)."""
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0,
                "panels": {"agents": {"claude_code": self.read().as_dict()}}}
        for width in (80, 160):
            tu.said_whole(self, "\n".join(d.draw(snap, "full", width, now=T0)), d.NOT_SIGNED_IN, "Agents", width)

    def test_G15_1_a_profile_folder_that_could_not_be_found_reads_no_session(self):
        a = self.read(Profile(PermissionError(errno.EACCES, "Access is denied"), procs=PROCS, accounts=ACCOUNTS))
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertIn("profile folder could not be found", a.why)


if __name__ == "__main__":
    import finish
    finish.main()
