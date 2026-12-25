"""G9.5 on Windows (D75): the page is for you. It answers only a connection whose program runs as the person's own
account: the connection found in Windows' own table of connections (its row naming the program's process), that
process's account read from its token, and compared with the page's own. A connection of another account's program
gets nothing; one whose program or account could not be read gets nothing either, with the key or without it.

Windows' answers come through a stand-in for the layer, so the check is held here on any machine; what a real
Windows answers is held on the laptop before the release."""
import errno
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ME, OTHER = "S-1-5-21-1-2-3-1001", "S-1-5-21-1-2-3-1002"
PAGE = ("127.0.0.1", 50123)    # the page's own end, as its accept names it
BROWSER = ("127.0.0.1", 61000)  # the browser's end
ESTABLISHED = 5


class World:
    """Windows' table of IPv4 connections, (local, local port, remote, remote port, state, process), and each
    process's account; any answer may be an exception, raised where it is asked."""

    def __init__(self, rows=None, accounts=None, me=ME):
        self.rows = [("127.0.0.1", 61000, "127.0.0.1", 50123, ESTABLISHED, 700),   # the browser's side
                     ("127.0.0.1", 50123, "127.0.0.1", 61000, ESTABLISHED, 900),   # the page's own side
                     ("127.0.0.1", 50123, "0.0.0.0", 0, 2, 900)] if rows is None else rows
        self.accounts = {700: ME, 900: ME} if accounts is None else accounts
        self.me = me
        self.asked = []

    def tcp_connections(self):
        self.asked.append("tcp_connections")
        if isinstance(self.rows, BaseException):
            raise self.rows
        return list(self.rows)

    def account(self, pid):
        self.asked.append(("account", pid))
        v = self.accounts.get(pid, ProcessLookupError(pid))
        if isinstance(v, BaseException):
            raise v
        return v

    def token(self):
        self.asked.append("token")
        if isinstance(self.me, BaseException):
            raise self.me
        return self.me, self.me


def judge(world):
    with mock.patch.object(d, "WIN", world):
        return d.win_owner()(BROWSER, PAGE)


class Owner(unittest.TestCase):
    def test_G9_5_on_windows_a_connection_from_the_persons_own_program_is_answered(self):
        w = World()
        self.assertEqual(judge(w), d.PEER_OWN)
        self.assertIn(("account", 700), w.asked)  # the browser's process, never the page's own
        self.assertNotIn(("account", 900), w.asked)

    def test_G9_5_on_windows_another_accounts_program_gets_nothing(self):
        self.assertEqual(judge(World(accounts={700: OTHER, 900: ME})), d.PEER_OTHER)

    def test_G9_5_on_windows_a_connection_whose_program_or_account_could_not_be_read_gets_nothing(self):
        refused = PermissionError(errno.EACCES, "OpenProcess: 5")
        for name, world in (
                ("no row", World(rows=[("127.0.0.1", 50123, "127.0.0.1", 61000, ESTABLISHED, 900)])),
                ("two rows", World(rows=[("127.0.0.1", 61000, "127.0.0.1", 50123, ESTABLISHED, 700)] * 2)),
                ("the table refused", World(rows=OSError(errno.EIO, "GetExtendedTcpTable: 87"))),
                ("process 0", World(rows=[("127.0.0.1", 61000, "127.0.0.1", 50123, ESTABLISHED, 0)])),
                ("its process may not be looked into", World(accounts={700: refused})),
                ("its process is gone", World(accounts={})),
                ("the page's own account not read", World(me=OSError(errno.EIO, "x")))):
            with self.subTest(name):
                self.assertEqual(judge(world), d.PEER_UNREAD)

    def test_G9_5_on_windows_the_default_check_is_windows_own_table_read_only_when_a_connection_comes(self):
        w = World()
        with mock.patch.object(d, "WIN", w):
            s = d.PageServer("/nowhere", port=0, platform="win32")
        self.assertEqual(s.owner_of.__qualname__, d.win_owner().__qualname__)
        self.assertEqual(w.asked, [])  # making the server reads nothing of the machine

    def test_G9_5_on_windows_the_words_for_a_connection_not_read_name_the_programs_account(self):
        """Seen 2026-12-11 on a laptop: another account's program (an elevated one) holding the key got nothing, counted
        as could not be read, because this account may not look into that program; the table itself was read."""
        said = []
        with mock.patch.object(d, "WIN", World()):
            s = d.PageServer("/nowhere", port=0, platform="win32", say=said.append)
        s._refuse(d.PEER_UNREAD)
        self.assertEqual(said, [d.SAID_UNREAD_WINDOWS])
        self.assertIn("whose program's account could not be read", d.SAID_UNREAD_WINDOWS)
        self.assertNotIn("table", d.SAID_UNREAD_WINDOWS)

    def test_G9_5_the_readme_says_what_the_page_is_on_windows(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md"),
                  encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("The page is for you on Windows too.** There it answers only a connection whose program runs as "
                      "the person's own\n  account", readme)


if __name__ == "__main__":
    import finish
    finish.main()
