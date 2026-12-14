"""G15.1 (D75), slice two: listening servers on Windows, by the same rule as on Linux (G5.3): this account's own
servers by port, scope (loopback, all interfaces, one address) and program name; another account's counted, and
nothing else of them read. Whose a server is reads in three answers, as for a process: this account's, another
account's, or could not be read, counted apart. The table is Windows' own list of listening sockets with each one's
process number; the program's name comes from the same process list as Burning, never a path or a command line.

Windows' answers come through a stand-in for the layer; what a real Windows answers is held in the Windows job."""
import errno
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402
from test_state_windows import ME  # noqa: E402
from test_win_processes import MARK, T0, World, proc  # noqa: E402
import windows_state_real as real_check  # noqa: E402  the Windows job's own check, held here to the tool's answers

PROCS = [proc(4, "System", T0 - 9999, 1, 1), proc(100, "python.exe", T0 - 60, 1, 1),
         proc(101, "node.exe", T0 - 60, 1, 1), proc(300, "svchost.exe", T0 - 9999, 1, 1),
         proc(301, "sqlservr.exe", T0 - 9999, 1, 1)]
ACCOUNTS = {4: PermissionError(errno.EACCES, "Access is denied"), 100: ME, 101: ME, 102: ME,
            300: "S-1-5-18", 301: "S-1-5-20", 500: ProcessLookupError(500)}
LISTENERS = [("0.0.0.0", 8000, 100), ("::", 8000, 100),        # one server, both families: one row
             ("127.0.0.1", 5173, 101), ("::1", 5173, 101),
             ("192.0.2.20", 9000, 102),                         # its process is not in the list: not named
             ("0.0.0.0", 135, 300), ("0.0.0.0", 1433, 301), ("::", 1433, 301),
             ("0.0.0.0", 445, 4), ("0.0.0.0", 7000, 500)]       # the last one's process has ended: not counted


class Listening(World):
    def __init__(self, listeners=None, **over):
        super().__init__(procs=PROCS, accounts=ACCOUNTS, **over)
        self.listeners = LISTENERS if listeners is None else listeners

    def __getattribute__(self, name):
        if name == "listeners":
            return object.__getattribute__(self, "__dict__")["listeners"]
        return super().__getattribute__(name)

    def tcp_listeners(self):
        if isinstance(self.listeners, BaseException):
            raise self.listeners
        return list(self.listeners)


class Rows(unittest.TestCase):
    def read(self, world):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world):
            return d.win_listening()

    def test_G15_1_this_accounts_servers_by_port_scope_and_program_and_whose_in_three_answers(self):
        a = self.read(Listening())
        self.assertEqual(a.kind, d.VALUE)
        self.assertEqual(a.value["mine"], [
            {"port": 5173, "scope": "loopback", "program": "node.exe"},
            {"port": 8000, "scope": "all interfaces", "program": "python.exe"},
            {"port": 9000, "scope": "one address", "program": None, "why": "program could not be named"}])
        self.assertEqual(a.value["others"], 2)  # 135 and 1433 (both families of 1433 are one server)
        self.assertEqual(a.value["unread"], 1)  # 445, whose process's account could not be read

    def test_G15_1_the_windows_jobs_own_check_reads_the_listening_parts(self):
        self.assertTrue(real_check.listening_said(self.read(Listening()).value).endswith(
            "; 2 of other accounts; 1 whose account could not be read"))

    def test_G15_1_a_server_is_named_by_its_program_never_a_path_or_a_command_line(self):
        world = Listening()
        a = self.read(world)
        self.assertNotIn(MARK, json.dumps(a.as_dict()))
        self.assertNotIn("\\", json.dumps(a.as_dict()))
        self.assertEqual(set(world.asked), {"token", "tcp_listeners", "account", "process_list"})

    def test_G15_1_a_table_that_cannot_be_read_is_said_never_none_listening(self):
        a = self.read(Listening(listeners=PermissionError(errno.EACCES, "x")))
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertEqual(self.read(Listening(listeners=[])).value, {"mine": [], "others": 0, "unread": 0})

    def test_G15_1_the_band_and_the_page_say_the_servers_whose_account_could_not_be_read(self):
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": T0,
                "panels": {"burning": {"listening": self.read(Listening()).as_dict()}}}
        for size in ("compact", "full"):
            drawn = "\n".join(d.draw(snap, size, 240, now=T0))
            self.assertIn("1 whose account could not be read", drawn, size)
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            page = f.read()
        self.assertIn("v.unread", page[page.index('answer(b, "listening"'):][:400])


if __name__ == "__main__":
    import finish
    finish.main()
