"""G9.5: on Linux the page answers only a connection whose other end belongs to the person's own account, read from
the system's table of connections; another account's connection gets nothing, with the key or without it.

The table lines below are copied from a stock Ubuntu 24.04.5 guest, kernel 6.8.0-147-generic, 2026-11-28: a server
of account 1001 on 127.0.0.1 port 0x8ADB, its clients on ports 0xCB1E (a dual-stack IPv6 socket that connected to
the IPv4 loopback) and 0xCB20 (an IPv4 socket, then closed while the server's end stayed open)."""
import json
import os
import socket
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

HEAD = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode"
LISTEN = "   1: 0100007F:8ADB 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1001        0 9075 1 0000000000000000 100 0 0 10 0"
SERVER_END_6 = "   4: 0100007F:8ADB 0100007F:CB1E 01 00000000:00000000 00:00000000 00000000  1001        0 9079 1 0000000000000000 20 0 0 10 -1"
CLIENT_6 = "   1: 0000000000000000FFFF00000100007F:CB1E 0000000000000000FFFF00000100007F:8ADB 01 00000000:00000000 00:00000000 00000000  1001        0 9078 2 0000000000000000 20 0 0 10 -1"
SERVER_END_4 = "   4: 0100007F:8ADB 0100007F:CB20 01 00000000:00000000 00:00000000 00000000  1001        0 9081 1 0000000000000000 20 0 0 10 -1"
CLIENT_4 = "   8: 0100007F:CB20 0100007F:8ADB 01 00000000:00000000 00:00000000 00000000  1001        0 9080 2 0000000000000000 20 0 0 10 -1"
CLIENT_4_CLOSED = "   8: 0100007F:CB20 0100007F:8ADB 05 00000000:00000000 03:00001752 00000000     0        0 0 3 0000000000000000"
CLIENT_4_TIME_WAIT = "   7: 0100007F:CB20 0100007F:8ADB 06 00000000:00000000 03:00001751 00000000     0        0 0 3 0000000000000000"
SERVER = ("127.0.0.1", 0x8ADB)
PEER_6, PEER_4 = ("127.0.0.1", 0xCB1E), ("127.0.0.1", 0xCB20)  # as the server's accept names them


def table(*lines):
    return "\n".join((HEAD,) + lines) + "\n"


def other(line, uid):
    """The same line with another account number in the uid column (the eighth field)."""
    f = line.split()
    return line.replace(f"  {f[7]}  ", f"  {uid}  ", 1)


class Account(unittest.TestCase):
    def test_G9_5_three_answers_the_persons_own_another_accounts_could_not_be_read(self):
        own = d.peer_account(PEER_4, SERVER, 1001, table(LISTEN, SERVER_END_4, CLIENT_4), table())
        self.assertEqual(own, d.PEER_OWN)
        theirs = d.peer_account(PEER_4, SERVER, 1001, table(LISTEN, SERVER_END_4, other(CLIENT_4, 1002)), table())
        self.assertEqual(theirs, d.PEER_OTHER)
        for tcp, tcp6, why in ((None, table(), "the table could not be read"),
                               (table(LISTEN, SERVER_END_4), table(), "no row for the other end"),
                               (table(LISTEN, CLIENT_4, CLIENT_4), table(), "more than one row"),
                               (table(LISTEN, CLIENT_4, "   9: 0100007F:CB20 garbage"), table(), "a row that does not parse"),
                               (table(LISTEN, CLIENT_4.replace(" 1001 ", " 10x1 ")), table(), "an account that is not a number"),
                               ("", table(), "an empty table")):
            self.assertEqual(d.peer_account(PEER_4, SERVER, 1001, tcp, tcp6), d.PEER_UNREAD, why)

    def test_G9_5_a_dual_stack_client_is_found_in_the_ipv6_table(self):
        tcp, tcp6 = table(LISTEN, SERVER_END_6), table(CLIENT_6)
        self.assertEqual(d.peer_account(PEER_6, SERVER, 1001, tcp, tcp6), d.PEER_OWN)
        self.assertEqual(d.peer_account(PEER_6, SERVER, 1001, tcp, table(other(CLIENT_6, 1002))), d.PEER_OTHER)
        self.assertEqual(d.peer_account(PEER_6, SERVER, 1001, tcp, None), d.PEER_UNREAD)  # no IPv6 table: not found
        both = table(LISTEN, SERVER_END_6, "   9: 0100007F:CB1E 0100007F:8ADB 01 00000000:00000000 00:00000000 "
                     "00000000  1001        0 9099 2 0000000000000000 20 0 0 10 -1")
        self.assertEqual(d.peer_account(PEER_6, SERVER, 1001, both, tcp6), d.PEER_UNREAD)  # one row in each: two rows

    def test_G9_5_a_closed_end_carries_account_0_and_is_never_the_person(self):
        for closed in (CLIENT_4_CLOSED, CLIENT_4_TIME_WAIT):
            self.assertEqual(d.peer_account(PEER_4, SERVER, 1001, table(LISTEN, SERVER_END_4, closed), table()),
                             d.PEER_UNREAD)
            self.assertEqual(d.peer_account(PEER_4, SERVER, 0, table(LISTEN, SERVER_END_4, closed), table()),
                             d.PEER_UNREAD)  # the tool run as account 0: a row counts only in the open state
        root_open = other(CLIENT_4, 0)
        self.assertEqual(d.peer_account(PEER_4, SERVER, 0, table(LISTEN, root_open), table()), d.PEER_OWN)
        self.assertEqual(d.peer_account(PEER_4, SERVER, 1001, table(LISTEN, root_open), table()), d.PEER_OTHER)

    def test_G9_5_the_tables_are_read_from_the_root_they_are_handed(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "proc/net"))
        with open(os.path.join(root, "proc/net/tcp"), "w", encoding="utf-8") as f:
            f.write(table(LISTEN, SERVER_END_6))
        with open(os.path.join(root, "proc/net/tcp6"), "w", encoding="utf-8") as f:
            f.write(table(CLIENT_6))
        self.assertEqual(d.table_owner(root, 1001)(PEER_6, SERVER), d.PEER_OWN)
        self.assertEqual(d.table_owner(root, 1002)(PEER_6, SERVER), d.PEER_OTHER)
        os.remove(os.path.join(root, "proc/net/tcp6"))
        self.assertEqual(d.table_owner(root, 1001)(PEER_6, SERVER), d.PEER_UNREAD)
        self.assertEqual(d.table_owner(root, 1001)(PEER_4, SERVER), d.PEER_UNREAD)


def get(port, path):
    """Every byte the server sent before it closed. A refused connection is closed unread, so the kernel may reset it
    while the request is still going out: that too is nothing answered."""
    out = b""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        try:
            s.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n".encode())
            s.shutdown(socket.SHUT_WR)
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    return out
                out += chunk
        except (ConnectionResetError, BrokenPipeError, OSError) as e:
            if out:
                raise AssertionError(f"reset after {len(out)} bytes") from e
            return out


class Server(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.folder, mode=0o700)
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump({"tool": d.NAME, "format": d.FORMAT, "at": time.time(), "panels": {}}, f)
        self.said, self.answer = [], {"kind": d.PEER_OWN}
        self.asked = []

        def owner(peer, local):
            self.asked.append((peer, local))
            return self.answer["kind"]
        self.owner = owner

    def server(self, **kw):
        s = d.PageServer(self.folder, port=0, root=tempfile.mkdtemp(), path="", interval=3600, owner_of=self.owner,
                         say=self.said.append, platform="linux", **kw)
        self.addCleanup(s.stop)
        return s

    @marks.unix_only("whose connection it is is read from /proc/net, Linux's own table; Windows reads its own",
                     "the table of connections in /proc/net",
                     windows_twin="test_G9_5_on_windows_another_accounts_program_gets_nothing")
    def test_G9_5_another_accounts_connection_gets_nothing_with_the_key_or_without_it(self):
        s = self.server().start()
        self.assertEqual(self.asked[0][1][1], s.port)  # the start's own check, before any link
        self.assertTrue(get(s.port, f"/{s.key}/").startswith(b"HTTP/1."))
        for kind in (d.PEER_OTHER, d.PEER_UNREAD):
            self.answer["kind"] = kind
            for path in (f"/{s.key}/", f"/{s.key}/snapshot.json", "/"):
                self.assertEqual(get(s.port, path), b"", (kind, path))
        self.answer["kind"] = d.PEER_OWN
        self.assertTrue(get(s.port, f"/{s.key}/snapshot.json").startswith(b"HTTP/1."))
        for peer, local in self.asked:
            self.assertEqual(local, ("127.0.0.1", s.port))

    def test_G9_5_a_refusal_is_said_on_the_pages_terminal_once_per_kind_with_a_count(self):
        s = self.server().start()
        del self.said[:]
        self.answer["kind"] = d.PEER_OTHER
        for _ in range(3):
            get(s.port, f"/{s.key}/")
        self.answer["kind"] = d.PEER_UNREAD
        for _ in range(2):
            get(s.port, "/")
        time.sleep(0.2)
        s.stop()
        self.assertEqual(self.said[:2], [d.SAID_OTHER, d.SAID_UNREAD])
        self.assertEqual(self.said[2:], [d.SAID_COUNTS.format(other=3, unread=2)])
        text = "\n".join(self.said)
        self.assertNotIn(s.key, text)
        self.assertNotIn("127.0.0.1", text)
        for m in (d.SAID_OTHER, d.SAID_UNREAD):
            self.assertNotRegex(m, r"[0-9]")  # no account number, no address, no port: fixed words
        self.assertIn("proxy", d.SAID_OTHER)
        self.assertIn("terminal view", d.SAID_OTHER)

    def test_G9_5_a_start_whose_own_check_fails_stops_and_says_the_next_step(self):
        for kind in (d.PEER_UNREAD, d.PEER_OTHER):
            self.answer["kind"] = kind
            s = self.server()
            with self.assertRaises(d.PageNotForYou):
                s.start()
            self.assertIsNone(s.server)
            port = s.port
            with self.assertRaises(OSError):
                socket.create_connection(("127.0.0.1", port), timeout=2).close()  # nothing stays listening
            self.assertFalse(os.path.exists(os.path.join(self.folder, "page.json")) and
                             "key" in json.load(open(os.path.join(self.folder, "page.json"), encoding="utf-8")))
        self.assertIn("terminal view", d.SAID_NOT_STARTED)

    def test_G9_5_the_start_check_judges_only_its_own_connection_and_one_ahead_of_it_gets_nothing(self):
        """A program of any account that still calls a kept port can land in the new listener's queue ahead of the
        check's own connection: that one is not the check's answer, gets no byte and is closed."""
        for ahead_kind in (d.PEER_OTHER, d.PEER_OWN):
            ahead, got = [], {}
            asked = []

            def owner(peer, local, ahead_kind=ahead_kind):
                asked.append(peer)
                return ahead_kind if ahead and peer == ahead[0].getsockname()[:2] else d.PEER_OWN

            class Early(d.PageServer):
                def _own_check(self):
                    ahead.append(socket.create_connection(("127.0.0.1", self.port), timeout=5))
                    return super()._own_check()
            s = Early(self.folder, port=0, root=tempfile.mkdtemp(), path="", interval=3600, owner_of=owner,
                      say=self.said.append, platform="linux")
            self.addCleanup(s.stop)
            s.start()  # neither kind ahead stops the start: the check's own connection is the person's
            self.assertIsNotNone(s.server, ahead_kind)
            ahead[0].settimeout(5)
            try:
                got["bytes"] = ahead[0].recv(100)
            except (ConnectionResetError, OSError):
                got["bytes"] = b""
            ahead[0].close()
            self.assertEqual(got["bytes"], b"", ahead_kind)  # no byte, and closed
            self.assertEqual(len(asked), 1, (ahead_kind, "the check asked once, for its own connection only"))
            self.assertEqual(self.said, [], ahead_kind)  # the server never met the check's own connection
            s.stop()
            del self.said[:]

    def test_G9_5_no_printed_text_says_that_the_short_show_shows_the_same_as_the_page(self):
        """Plain show is the short form; show --full is the one that holds the page's panels (row D184)."""
        texts = {k: v for k, v in vars(d).items() if k.startswith("SAID_") and isinstance(v, str)}
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "README.md"), encoding="utf-8") as f:
            texts["README.md"] = f.read()
        naming = 0
        for name, text in texts.items():
            flat = " ".join(text.split())
            self.assertNotIn("shows the same.", flat, name)
            self.assertNotIn("shows the same: dashboard.py show", flat, name)
            if name.startswith("SAID_") and "terminal view" in flat:
                naming += 1
                self.assertIn("dashboard.py show --full", flat, name)
        self.assertEqual(naming, 5)  # the five (Windows' own is one) that send a person from the page to the terminal

    def test_G9_5_the_stop_sentence_says_only_what_happened(self):
        self.assertIn("could not read its own connection as yours", d.SAID_NOT_STARTED)
        self.assertNotIn("does not show", d.SAID_NOT_STARTED)
        self.assertNotRegex(d.SAID_NOT_STARTED, r"[0-9]")

    def test_G9_5_a_table_past_the_files_read_cap_is_still_read_up_to_its_own_cap(self):
        root = tempfile.mkdtemp()
        os.makedirs(os.path.join(root, "proc/net"))
        filler = ["   %d: 0100007F:%04X 0100007F:8ADB 01 00000000:00000000 00:00000000 00000000  1002        0 %d 1 "
                  "0000000000000000 20 0 0 10 -1" % (i, 0x1000 + i % 0xE000, 20000 + i) for i in range(8000)]
        with open(os.path.join(root, "proc/net/tcp"), "w", encoding="utf-8") as f:
            f.write(table(LISTEN, *filler, CLIENT_4))
        with open(os.path.join(root, "proc/net/tcp6"), "w", encoding="utf-8") as f:
            f.write(table())
        self.assertGreater(os.path.getsize(os.path.join(root, "proc/net/tcp")), d.READ_CAP)  # past seven thousand rows
        self.assertEqual(d.table_owner(root, 1001)(PEER_4, SERVER), d.PEER_OWN)
        d.TABLE_READ_CAP, kept = d.READ_CAP, d.TABLE_READ_CAP
        self.addCleanup(setattr, d, "TABLE_READ_CAP", kept)
        self.assertEqual(d.table_owner(root, 1001)(PEER_4, SERVER), d.PEER_UNREAD)  # past its own cap: still a cap
        self.assertGreaterEqual(kept, 16 << 20)

    def test_G9_6_past_its_cap_of_connections_at_once_a_connection_gets_nothing_at_once(self):
        import threading
        hold = threading.Event()
        self.addCleanup(hold.set)
        started = []

        def owner(peer, local):
            if started:  # after the start's own check: every connection waits here until the test lets it go
                hold.wait(10)
            return d.PEER_OWN
        s = d.PageServer(self.folder, port=0, root=tempfile.mkdtemp(), path="", interval=3600, owner_of=owner,
                         say=self.said.append, platform="linux")
        self.addCleanup(s.stop)
        s.start()
        started.append(1)
        held = [socket.create_connection(("127.0.0.1", s.port), timeout=5) for _ in range(d.PAGE_AT_ONCE)]
        self.addCleanup(lambda: [c.close() for c in held])
        deadline = time.monotonic() + 5
        while s.busy < d.PAGE_AT_ONCE and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(s.busy, d.PAGE_AT_ONCE)
        t = time.monotonic()
        self.assertEqual(get(s.port, f"/{s.key}/"), b"")  # past the cap: closed, no byte, without waiting
        self.assertLess(time.monotonic() - t, 1.0)
        hold.set()
        deadline = time.monotonic() + 5
        while s.busy and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(get(s.port, f"/{s.key}/").startswith(b"HTTP/1."))  # the cap frees as they end
        self.assertEqual(d.PAGE_AT_ONCE, 32)

    def test_G9_5_on_a_mac_the_page_says_its_limit_when_it_starts(self):
        s = d.PageServer(self.folder, port=0, root=tempfile.mkdtemp(), path="", interval=3600, say=self.said.append,
                         platform="darwin")
        self.addCleanup(s.stop)
        s.start()
        self.assertEqual(self.said, [d.SAID_MAC])
        self.assertIn("not promised to be for you only", d.SAID_MAC)
        self.assertIn("terminal view", d.SAID_MAC)

    @marks.unix_only("whose connection it is is read from /proc/net, Linux's own table; Windows reads its own",
                     "the table of connections in /proc/net",
                     windows_twin="test_G9_5_on_windows_the_default_check_is_windows_own_table_read_only_when_a_connection_comes")
    def test_G9_5_on_linux_the_default_check_is_the_table_of_connections(self):
        s = d.PageServer(self.folder, port=0, platform="linux")
        self.assertEqual(s.owner_of.__qualname__, d.table_owner(d.TABLE_ROOT, os.getuid()).__qualname__)
        self.assertEqual(d.TABLE_ROOT, "/")


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
