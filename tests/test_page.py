"""G9: the page. G9.1 first: without the key, the server answers nothing."""
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
PLANTED = {"platform": "linux", "uid": 4242}
T0 = 1_800_000_000.0
CHILD_PAGE = ("import sys; sys.path.insert(0, sys.argv[1]); import dashboard as d; "
              "d.table_owner = lambda root, me: (lambda peer, local: d.PEER_OWN); "
              "d.win_owner = lambda: (lambda peer, local: d.PEER_OWN); sys.exit(d.main(['dashboard.py', 'page']))")
# (no test reads this machine's own table of connections: Linux's or Windows'; G9.5's tests hold the check itself)


def OWN(peer, local):
    """G9.1 to G9.4 are about the key: every connection here stands in as the person's own (G9.5's tests hold the
    check itself; no test reads this machine's own table of connections)."""
    return d.PEER_OWN


HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "page_harness.js")


def ask(port, request):
    """Send raw bytes; return every byte the server sent back before it closed (b"" is: it answered nothing)."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(request)
        s.shutdown(socket.SHUT_WR)
        out = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                return out
            out += chunk


def get(port, path, host=None):
    host = f"127.0.0.1:{port}" if host is None else host
    return ask(port, f"GET {path} HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())


def as_another_start(path, text):
    """page.json written as another start writes it: whole, by a temporary name of its own and a rename, so a beat
    never reads it half written (a plain write leaves it empty for a moment, and the beat takes the link back)."""
    tmp = f"{path}.another-start.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


class Key(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.folder, mode=0o700)
        self.snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": time.time(), "panels": {}}  # fresh, of this version: no run
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump(self.snap, f)
        os.chmod(os.path.join(self.folder, "snapshot.json"), 0o600)
        self.root = tempfile.mkdtemp()
        self.server = d.PageServer(self.folder, port=0, root=self.root, path="", interval=3600, owner_of=OWN)
        self.server.start()
        self.port, self.key = self.server.port, self.server.key

    def tearDown(self):
        self.server.stop()

    def test_G9_1_a_request_without_the_key_gets_nothing(self):
        for path in ("/", "/index.html", "/snapshot.json", "/x/", f"/{self.key[:-1]}/", f"/{self.key}x/",
                     f"/{self.key.upper()}/", f"/{self.key}/../snapshot.json", f"/{self.key}/%2e%2e/x",
                     f"/{self.key}/other.json", f"//{self.key}/", f"/{self.key}", f"/?k={self.key}"):
            self.assertEqual(get(self.port, path), b"", path)
        for raw in (b"", b"\r\n\r\n", b"GARBAGE\r\n\r\n", f"POST /{self.key}/ HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode(),
                    f"GET /{self.key}/ HTTP/1.0\r\n\r\n".encode()):  # no Host at all: not one that names the loopback
            self.assertEqual(ask(self.port, raw), b"", raw)

    def test_G9_1_with_the_key_the_page_and_the_snapshot_and_nothing_else(self):
        page = get(self.port, f"/{self.key}/")
        self.assertTrue(page.startswith(b"HTTP/1.0 200") or page.startswith(b"HTTP/1.1 200"), page[:40])
        self.assertIn(b"<!doctype html>", page.lower())
        snap = get(self.port, f"/{self.key}/snapshot.json")
        self.assertEqual(json.loads(snap.split(b"\r\n\r\n", 1)[1]), self.snap)
        for p in (page, snap):
            head = p.split(b"\r\n\r\n", 1)[0].lower()
            self.assertIn(b"cache-control: no-store", head)
            self.assertIn(b"referrer-policy: no-referrer", head)
            self.assertIn(b"x-content-type-options: nosniff", head)
            self.assertNotIn(b"server: ", head)  # no program or version named

    def test_G9_1_a_host_that_is_not_the_loopback_gets_nothing(self):
        for host in ("evil.example", f"evil.example:{self.port}", "localhost.evil.example", "0.0.0.0", "",
                     f"127.0.0.1.evil.example:{self.port}"):
            self.assertEqual(get(self.port, f"/{self.key}/", host=host), b"", host)
        for host in (f"127.0.0.1:{self.port}", f"localhost:{self.port}", f"[::1]:{self.port}", "127.0.0.1"):
            self.assertNotEqual(get(self.port, f"/{self.key}/", host=host), b"", host)

    @marks.unix_only("the state folder 700 and its files 600 are POSIX modes",
                     "POSIX modes",
                     windows_twin="test_G15_2_no_mode_is_set_on_windows")
    def test_G9_1_the_key_is_random_kept_600_and_never_logged(self):
        self.assertGreaterEqual(len(self.key), 43)  # 32 random bytes, URL-safe
        kept = os.path.join(self.folder, "page.json")
        self.assertEqual(stat.S_IMODE(os.stat(kept).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        with open(kept, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["key"], self.key)  # the current key, kept so the band can show the link
        other = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(other, mode=0o700)
        o = d.PageServer(other, port=0, owner_of=OWN).start()
        try:
            self.assertNotEqual(o.key, self.key)
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(other, "page.json")).st_mode), 0o600)  # 600 from its first write
        finally:
            o.stop()
        get(self.port, f"/{self.key}/")
        get(self.port, "/wrong/")
        for n in os.listdir(self.folder):
            if n != "page.json":
                with open(os.path.join(self.folder, n), encoding="utf-8") as f:
                    self.assertNotIn(self.key, f.read(), n)

    def test_G9_1_each_start_makes_a_new_key_and_the_old_one_gets_nothing(self):
        first, port = self.key, self.port
        self.assertRegex(get(port, f"/{first}/snapshot.json")[:12], rb"^HTTP/1\.[01] 200")
        self.server.stop()
        with open(os.path.join(self.folder, "page.json"), encoding="utf-8") as f:
            self.assertNotIn(first, f.read())  # a page that ended keeps no key
        self.server = d.PageServer(self.folder, port=port, root=self.root, path="", interval=3600, owner_of=OWN).start()
        self.assertEqual(self.server.port, port)  # the port may stay; the key may not
        self.assertNotEqual(self.server.key, first)
        self.assertGreaterEqual(len(self.server.key), 43)
        for path in (f"/{first}/", f"/{first}/snapshot.json"):
            self.assertEqual(get(port, path), b"", path)  # a tab left open from the first start gets nothing
        self.assertRegex(get(port, f"/{self.server.key}/")[:12], rb"^HTTP/1\.[01] 200")
        with open(os.path.join(self.folder, "page.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["key"], self.server.key)

    def test_G9_1_a_request_head_has_one_deadline_for_the_whole_head(self):
        import threading
        d.REQUEST_WAIT_S, kept = 1.0, d.REQUEST_WAIT_S
        self.addCleanup(setattr, d, "REQUEST_WAIT_S", kept)
        head = f"GET /{self.key}/ HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nX-Slow: {'a' * 60}".encode()
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        done = threading.Event()

        def trickle():  # one byte every 0.1 s: each read waits far less than the deadline
            for b in head:
                if done.is_set():
                    return
                try:
                    s.send(bytes([b]))
                except OSError:
                    return
                time.sleep(0.1)
        t = threading.Thread(target=trickle, daemon=True)
        t0 = time.monotonic()
        t.start()
        try:
            try:
                got = s.recv(65536)
            except socket.timeout:  # TimeoutError only from 3.10
                got = None  # still open after 10 s
            waited = time.monotonic() - t0
        finally:
            done.set()
            s.close()
            t.join(5)
        self.assertEqual(got, b"")
        self.assertLess(waited, 3.0, "a sender of single bytes held the connection past the deadline")

    @marks.unix_only("the state folder 700 and its files 600 are POSIX modes",
                     "POSIX modes",
                     windows_twin="test_G15_2_no_mode_is_set_on_windows")
    def test_G10_12_the_page_renews_its_stamp_while_it_runs_and_drops_it_when_it_ends(self):
        kept = os.path.join(self.folder, "page.json")
        d.PAGE_BEAT_S, beat = 0.2, d.PAGE_BEAT_S
        self.addCleanup(setattr, d, "PAGE_BEAT_S", beat)
        self.server.stop()
        self.server = d.PageServer(self.folder, port=0, root=self.root, path="", interval=3600, owner_of=OWN).start()
        with open(kept, encoding="utf-8") as f:
            first = json.load(f)
        self.assertEqual((first["key"], first["port"]), (self.server.key, self.server.port))
        self.assertLessEqual(abs(first["alive_at"] - time.time()), 2)
        deadline = time.monotonic() + 10  # the beat thread's own test: that it renews at all, however late it runs
        while time.monotonic() < deadline:
            with open(kept, encoding="utf-8") as f:
                if json.load(f)["alive_at"] > first["alive_at"]:
                    break
            time.sleep(0.05)
        with open(kept, encoding="utf-8") as f:
            self.assertGreater(json.load(f)["alive_at"], first["alive_at"])  # renewed while the program runs
        self.assertEqual(stat.S_IMODE(os.stat(kept).st_mode), 0o600)
        self.server.stop()  # its stop waits for the beat thread: nothing renews it after this
        time.sleep(0.6)  # longer than a beat
        with open(kept, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"port": first["port"]})

    def test_G2_14_the_page_is_told_a_snapshot_that_is_there_and_not_read_from_one_not_there(self):
        path = os.path.join(self.folder, "snapshot.json")

        def served():
            with mock.patch.object(d, "collect", lambda *a, **k: "busy"):  # another run is at work: the file as it is
                return json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        head = {"tool": d.NAME, "format": d.FORMAT}
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"tool"')
        self.assertEqual(served(), dict(head, **{"not read": True}))
        os.unlink(path)
        self.assertEqual(served(), dict(head, **{"no snapshot": True}))

    def test_G9_2_the_server_listens_on_the_loopback_address_only(self):
        self.assertEqual(self.server.address[0], "127.0.0.1")
        self.assertTrue(self.server.url.startswith(f"http://127.0.0.1:{self.port}/{self.key}/"))

    def test_G9_4_asking_for_the_snapshot_asks_the_collector_for_a_run(self):
        """The root handed to the page is a planted Linux machine, named as one (G15.1): on Windows the collector
        would read Windows itself, which no test may (seen 2026-12-11 on Windows' own Python, the guard caught it)."""
        real = d.collect
        d.collect = lambda *a, **k: real(*a, **dict(k, platform="linux", uid=getattr(os, "getuid", lambda: 1000)()))
        self.addCleanup(setattr, d, "collect", real)
        os.makedirs(os.path.join(self.root, "proc"))
        with open(os.path.join(self.root, "proc/uptime"), "w", encoding="utf-8") as f:
            f.write("7200.0 1.0\n")
        self.server.interval = 0.0  # every request finds the snapshot old
        snap = json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        self.assertEqual(snap["panels"]["machine"]["uptime"]["value"], 7200.0)  # read from the root it was handed
        self.server.interval = 3600.0
        with open(os.path.join(self.root, "proc/uptime"), "w", encoding="utf-8") as f:
            f.write("9999.0 1.0\n")
        snap = json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        self.assertEqual(snap["panels"]["machine"]["uptime"]["value"], 7200.0)  # fresh: no run
        self.server.interval = 0.0
        get(self.port, f"/{self.key}/")  # the page itself starts no run
        get(self.port, "/no-key/snapshot.json")  # nor does a request without the key
        get(self.port, f"/{self.key}/snapshot.json", host="evil.example")
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["panels"]["machine"]["uptime"]["value"], 7200.0)

    def start_page(self):
        """The page's command in a process of its own, its output a pipe, as nohup's file: not a terminal, so not
        line-buffered. Its first line, read by a thread (Windows' select takes sockets only), within 5 s."""
        import subprocess
        import threading
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "dashboard.py")
        p = subprocess.Popen([sys.executable, "-I", "-c", CHILD_PAGE, os.path.dirname(script)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)
        got = []
        reader = threading.Thread(target=lambda: got.append(p.stdout.readline()), daemon=True)
        reader.start()
        reader.join(5.0)
        return p, (got[0].decode() if got else None)

    def end_page(self, p):
        p.terminate()
        p.wait(timeout=10)
        p.stdout.close()
        p.stderr.close()

    def test_G9_2_page_prints_its_link_once_at_once_even_into_a_file(self):
        p, first = self.start_page()
        try:
            self.assertIsNotNone(first, "no link within 5 s")
            self.assertRegex(first, r"^The page: http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9_-]{43,}/ ")
        finally:
            self.end_page(p)

    def test_G9_2_a_page_ended_from_outside_leaves_a_key_that_the_next_start_refuses(self):
        """Ended from outside (TerminateProcess on Windows, where no signal is set, G15.4; SIGTERM on Unix), then
        started again: the old key gets nothing from the new server, whatever page.json kept; the new one is
        answered (the maintainer's word of 2026-12-11)."""
        p, first = self.start_page()
        try:
            self.assertIsNotNone(first, "no link within 5 s")
        finally:
            self.end_page(p)
        old_port, old_key = re.match(r"^The page: http://127\.0\.0\.1:([0-9]+)/([A-Za-z0-9_-]+)/ ", first).groups()
        p, second = self.start_page()
        try:
            self.assertIsNotNone(second, "no link within 5 s")
            port, key = re.match(r"^The page: http://127\.0\.0\.1:([0-9]+)/([A-Za-z0-9_-]+)/ ", second).groups()
            self.assertNotEqual(key, old_key)
            for path in (f"/{old_key}/", f"/{old_key}/snapshot.json"):
                self.assertEqual(get(int(port), path), b"", path)  # a tab left open from the first start
            self.assertRegex(get(int(port), f"/{key}/")[:12], rb"^HTTP/1\.[01] 200")
        finally:
            self.end_page(p)

    def test_G9_2_a_second_page_beside_a_live_one_has_a_port_of_its_own_and_both_links_answer(self):
        """Row D125: on Windows the second start took the first one's port as well, met the first one's program in
        place of its own, and said that nothing was listening. Two real starts, the first still running."""
        one, first = self.start_page()
        two = None
        try:
            self.assertIsNotNone(first, "no link within 5 s")
            two, second = self.start_page()
            self.assertIsNotNone(second, "no link within 5 s")
            links = [re.match(r"^The page: http://127\.0\.0\.1:([0-9]+)/([A-Za-z0-9_-]+)/ ", said) for said in (first, second)]
            self.assertTrue(all(links), "a start beside a live page gave no link")
            (p1, k1), (p2, k2) = [m.groups() for m in links]
            self.assertNotEqual(p1, p2)
            for port, key in ((p1, k1), (p2, k2)):
                self.assertRegex(get(int(port), f"/{key}/")[:12], rb"^HTTP/1\.[01] 200")
        finally:
            for p in (one, two):
                if p is not None:
                    self.end_page(p)

    def test_G9_2_a_second_program_that_asks_for_a_live_pages_port_the_old_way_is_refused(self):
        """Row D125: the link carries a key, so no other program may share the page's port. A second socket asks for
        it the way the page itself did before, with the option that shares a port on Windows; it is refused on every
        system, and the page still answers."""
        with socket.socket() as second:
            second.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with self.assertRaises(OSError):
                second.bind(("127.0.0.1", self.port))
                second.listen(1)
        self.assertRegex(get(self.port, f"/{self.key}/")[:12], rb"^HTTP/1\.[01] 200")

    def test_G9_2_on_windows_the_port_is_taken_for_this_program_alone_before_it_is_bound(self):
        """Row D125: the option Unix needs to start again on a port at once lets a second program take a live port on
        Windows; there the port is asked for alone, before the bind, and that option is never set."""
        real_set, real_bind = socket.socket.setsockopt, socket.socket.bind
        reuse, alone = socket.SO_REUSEADDR, -5  # Windows' own number for SO_EXCLUSIVEADDRUSE (its ~SO_REUSEADDR)
        for platform, want in (("win32", [alone, "bind"]), ("linux", [reuse, "bind"]), ("darwin", [reuse, "bind"])):
            done = []

            def setsockopt(sock, level, option, *rest):
                if level == socket.SOL_SOCKET and option in (socket.SO_REUSEADDR, alone):
                    done.append(option)
                    return None
                return real_set(sock, level, option, *rest)

            def bind(sock, address):
                done.append("bind")
                return real_bind(sock, address)
            with self.subTest(platform=platform), \
                    mock.patch.object(socket, "SO_EXCLUSIVEADDRUSE", alone, create=True), \
                    mock.patch.object(socket.socket, "setsockopt", setsockopt), \
                    mock.patch.object(socket.socket, "bind", bind):
                s = d.PageServer(self.folder, port=0, root=self.root, path="", interval=3600, owner_of=OWN,
                                 platform=platform)
                s.start()
                s.stop()
                self.assertEqual(done, want)

    @marks.unix_only("no signal is set on a path that runs on Windows (G15.4); there Ctrl-C ends the page, and a "
                     "process ended from outside keeps no handler", "a page ended by a signal")
    def test_G9_2_a_page_ended_by_a_signal_keeps_no_key_that_works(self):
        p, first = self.start_page()
        try:
            self.assertIsNotNone(first, "no link within 5 s")
        finally:
            self.end_page(p)
        with open(os.path.join(d.state_folder(), "page.json"), encoding="utf-8") as f:
            self.assertNotIn("key", json.load(f))  # ended by a signal, it keeps no key that works

    def test_G9_2_the_wait_for_the_pages_end_is_never_one_that_ctrl_c_cannot_break(self):
        """Row D141: on Windows a wait with no limit hears no Ctrl-C (Python's own lock wait there cannot be broken
        before 3.14), so the page's command waits in short turns for as long as the server runs."""
        turns = []

        class Runs:
            def is_alive(self):
                return len(turns) < 3

            def join(self, timeout=None):
                turns.append(timeout)
        server = d.PageServer(self.folder, say=lambda line: None)
        server.thread = Runs()
        server.wait()
        self.assertEqual(len(turns), 3)  # as long as it runs, and no longer
        for t in turns:
            self.assertIsNotNone(t)
            self.assertLessEqual(t, 1.0)

    @marks.windows_only("Ctrl-C in the window the page runs in ends it, as its first line says (row D141): a real "
                        "Ctrl-C of Windows' console, in a console of the test's own", "a console's Ctrl-C")
    def test_G9_2_ctrl_c_ends_the_page_on_windows_and_its_key_is_cleared(self):
        """A driver of the test's own in a new hidden console starts the page there, waits for its link, and has the
        console send Ctrl-C to what runs in it; the driver itself lets it pass. The page ends 0 within 10 s and
        page.json keeps no key."""
        import subprocess
        scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
        out = os.path.join(tempfile.mkdtemp(), "driver.json")
        driver = os.path.join(os.path.dirname(out), "driver.py")
        with open(driver, "w", encoding="utf-8") as f:
            f.write("import ctypes, json, signal, subprocess, sys, time\n"
                    "k = ctypes.windll.kernel32\n"
                    "k.SetConsoleCtrlHandler(None, False)  # a starter may have left Ctrl-C switched off for its children\n"
                    f"p = subprocess.Popen([sys.executable, '-I', '-c', {CHILD_PAGE!r}, {scripts!r}], "
                    "stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)\n"
                    "first = p.stdout.readline().decode()\n"
                    "signal.signal(signal.SIGINT, lambda *_: None)\n"
                    "time.sleep(1)\n"
                    "sent = k.GenerateConsoleCtrlEvent(0, 0)\n"
                    "end, code = time.monotonic() + 10, None\n"
                    "while code is None and time.monotonic() < end:\n"
                    "    time.sleep(0.1)\n"
                    "    code = p.poll()\n"
                    "if code is None:\n"
                    "    p.kill()\n"
                    "    p.wait(10)\n"
                    f"json.dump({{'link': first.startswith('The page: http'), 'sent': bool(sent), 'code': code}}, open({out!r}, 'w'))\n")
        hidden = subprocess.STARTUPINFO()
        hidden.dwFlags, hidden.wShowWindow = subprocess.STARTF_USESHOWWINDOW, 0
        ran = subprocess.run([sys.executable, "-I", driver], creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden,
                             timeout=60)
        self.assertEqual(ran.returncode, 0)
        with open(out, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"link": True, "sent": True, "code": 0})  # code null: Ctrl-C did not end it
        with open(os.path.join(d.state_folder(), "page.json"), encoding="utf-8") as f:
            self.assertNotIn("key", json.load(f))

    @unittest.skipUnless(shutil.which("node"), "no node program here to run the page's script")
    def test_G9_1_after_one_bad_answer_the_pages_script_sends_no_further_request(self):
        body = get(self.port, f"/{self.key}/").split(b"\r\n\r\n", 1)[1].decode()
        script = os.path.join(tempfile.mkdtemp(), "page.js")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body.split("<script>", 1)[1].split("</script>", 1)[0])

        def run(answers):
            out = subprocess.run([marks.node("the page's script"), HARNESS, script, json.dumps(answers)], capture_output=True, text=True,
                                 encoding="utf-8",
                                 timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout)
        good = run(["ok"])
        self.assertGreaterEqual(good["fetches"], 10)  # this server's answers: it keeps asking
        self.assertGreaterEqual(run(["ok", "nosnap"])["fetches"], 10)  # "no snapshot yet" is this server's own answer
        unread = run(["unread"])  # G2.14: and so is one that is there and could not be read: it asks again, in other words
        self.assertGreaterEqual(unread["fetches"], 10)
        self.assertEqual((run(["nosnap"])["age"], unread["age"]), ("no snapshot yet", "the snapshot could not be read"))
        for bad in ("status", "notjson", "other", "format2", "reject"):
            r = run(["ok", "ok", bad])
            self.assertEqual(r["badAt"], 3, bad)
            self.assertEqual(r["fetches"], 3, f"{bad}: the page asked again after an answer not this server's")
            self.assertIn("stopped", r["age"], bad)
            self.assertIn("new link", r["age"], bad)
        first = run(["reject"])
        self.assertEqual((first["fetches"], first["badAt"]), (1, 1))

    def test_G9_3_the_page_draws_text_only_and_loads_nothing_from_elsewhere(self):
        page = get(self.port, f"/{self.key}/").split(b"\r\n\r\n", 1)
        head, body = page[0].lower(), page[1].decode()
        self.assertIn(b"content-security-policy: default-src 'none'", head)
        self.assertIn(b"connect-src 'self'", head)
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "http://", "https://",
                    "src=\"/", "<link", "@import"):
            self.assertNotIn(bad, body, bad)
        self.assertIn("textContent", body)
        self.assertIn('fetch("snapshot.json"', body)  # relative: under the key's own path


class PageJsonInTurns(unittest.TestCase):
    """G9.8: a page never renews, and never clears, a page.json that carries another start's key."""

    def setUp(self):
        kept, d.PAGE_BEAT_S = d.PAGE_BEAT_S, 3600.0  # no beat inside these tests: each renew is the test's own call
        self.addCleanup(setattr, d, "PAGE_BEAT_S", kept)
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.folder, mode=0o700)
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump({"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": time.time(), "panels": {}}, f)
        self.said = []
        self.server = d.PageServer(self.folder, port=0, root=tempfile.mkdtemp(), path="", interval=3600, owner_of=OWN,
                                   say=self.said.append)
        self.server.start()
        self.page_json = os.path.join(self.folder, "page.json")

    def tearDown(self):
        self.server.stop()

    def read(self):
        with open(self.page_json, encoding="utf-8") as f:
            return json.load(f)

    def raw(self):
        with open(self.page_json, "rb") as f:
            return f.read()

    def test_G9_8_a_page_never_renews_or_clears_a_page_json_of_another_start(self):
        first = self.read()
        self.assertEqual(first["key"], self.server.key)
        time.sleep(0.01)
        self.assertTrue(self.server._renew())  # its own: renewed
        self.assertGreater(self.read()["alive_at"], first["alive_at"])
        other = {"key": "another-start-key", "port": 1, "alive_at": time.time()}
        as_another_start(self.page_json, json.dumps(other))
        before = len(self.said)
        for _ in range(3):
            self.assertFalse(self.server._renew())
        self.assertEqual(self.read(), other)
        self.assertEqual(self.said[before:], [d.SAID_PAGE_TAKEN])  # said once, however many refusals
        page = get(self.server.port, f"/{self.server.key}/")
        self.assertTrue(page.startswith(b"HTTP/1.1 200"), page[:40])  # the tab it opened is still answered
        self.server.stop()
        self.assertEqual(self.read(), other)  # its stop leaves the other start's key in place

    def test_G9_8_renew_keeps_looking_says_the_words_once_and_takes_the_link_back_once_free(self):
        # driven by the test's own calls of _renew: no beat fires inside it (setUp holds the beat at an hour)
        self.said.clear()
        as_another_start(self.page_json, json.dumps({"key": "a-later-start", "port": 2, "alive_at": time.time()}))
        for _ in range(3):
            self.assertFalse(self.server._renew())
        self.assertEqual((self.said.count(d.SAID_PAGE_TAKEN), self.read()["key"]), (1, "a-later-start"))
        # the later start ended and cleared its key, as its stop does
        as_another_start(self.page_json, json.dumps({"port": 2}))
        self.assertTrue(self.server._renew())
        self.assertEqual(self.read()["key"], self.server.key)  # taken back: the band shows a link that answers
        self.assertGreater(self.read()["alive_at"], time.time() - 1)
        # taken again by another start: said once more, for that taking
        as_another_start(self.page_json, json.dumps({"key": "a-third-start", "port": 3, "alive_at": time.time()}))
        self.assertFalse(self.server._renew())
        self.assertEqual((self.said.count(d.SAID_PAGE_TAKEN), self.read()["key"]), (2, "a-third-start"))

    @marks.unix_only("a refusal is planted by mode 000 or 500, which Windows does not refuse by",
                     "a refusal planted by a mode",
                     windows_twin="test_G9_8_a_page_json_an_access_entry_refuses_is_not_free_and_nothing_is_written")
    def test_G9_8_a_page_json_that_could_not_be_read_is_not_free_its_beat_and_stop_write_nothing(self):
        if os.geteuid() == 0:
            self.skipTest("an account that reads every file")
        other = json.dumps({"key": "another-start-key", "port": 1, "alive_at": time.time()})
        as_another_start(self.page_json, other)
        os.chmod(self.page_json, 0)
        self.addCleanup(os.chmod, self.page_json, 0o600)
        self.said.clear()
        self.assertFalse(self.server._renew())
        self.assertEqual(self.said, [])  # could not be read: neither taken nor free; nothing said, nothing written
        self.server.stop()
        os.chmod(self.page_json, 0o600)
        self.assertEqual(self.read()["key"], "another-start-key")  # its stop left the file

    def test_G9_8_a_page_json_an_access_entry_refuses_is_not_free_and_nothing_is_written(self):
        """G9.8 on every system: page.json's open raises PermissionError (EACCES, "Access is denied"), as Windows
        answers a read an access entry refuses. The error is INJECTED: this proves the page's answer to a refused
        page.json, not that a real access rule on Windows reaches this open (that sighting is owed before 0.2.0)."""
        import builtins
        import errno
        from unittest import mock
        other = json.dumps({"key": "another-start-key", "port": 1, "alive_at": time.time()})
        as_another_start(self.page_json, other)
        before = self.raw()
        refused = os.path.normcase(self.page_json)
        real_open = builtins.open

        def denied(file, *a, **k):  # the access entry: a deny of read and write on page.json alone
            if isinstance(file, (str, bytes, os.PathLike)) and os.path.normcase(os.fsdecode(file)) == refused:
                raise PermissionError(errno.EACCES, "Access is denied", os.fsdecode(file))
            return real_open(file, *a, **k)
        self.said.clear()
        with mock.patch("builtins.open", denied):
            self.assertFalse(self.server._renew())
            self.assertEqual(self.said, [])  # could not be read: neither taken nor free; nothing said, nothing written
            self.server.stop()
        self.assertEqual(self.raw(), before)  # its beat and its stop left the file as another start wrote it
        self.assertEqual(self.read()["key"], "another-start-key")

    def test_G9_8_every_form_of_page_json_through_renew_and_stop(self):
        """free: not there, an object with no key, or this start's own key; other: an object whose key is a text and
        not this start's; unread: everything else, a file past the read's bound among them. No form makes renew or
        stop raise."""
        self.server.stop()
        forms = [  # (what is planted, its answer); OWN_KEY is the start's own
            (None, "free"), ('{"port": 2}', "free"), ("OWN_KEY", "free"),
            ('{"key": "another-start-key", "port": 1}', "other"),
            (b"\xff\xfe", "unread"), ("", "unread"), ('{"key": "ab', "unread"), ("[1, 2]", "unread"),
            ('{"key": 5}', "unread"), ("null", "unread"),
            ("[" * 200000 + "]" * 200000, "unread"), ('{"":' * 200000 + "1" + "}" * 200000, "unread"),
            ('{"port": 2, "pad": "' + "x" * d.READ_CAP + '"}', "unread")]  # nested past the parser; past the bound
        for planted, answer in forms:
            with self.subTest(planted=planted[:40] if planted else planted):
                self.said.clear()
                self.server = d.PageServer(self.folder, port=0, root=tempfile.mkdtemp(), path="", interval=3600,
                                           owner_of=OWN, say=self.said.append).start()
                if planted is None:
                    os.remove(self.page_json)
                else:
                    data = planted if isinstance(planted, bytes) else (json.dumps(
                        {"key": self.server.key, "port": 9}) if planted == "OWN_KEY" else planted).encode()
                    tmp = self.page_json + ".planted.tmp"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, self.page_json)
                before = self.raw() if planted is not None else None
                renewed = self.server._renew()
                self.assertEqual(renewed, answer == "free")
                if answer == "free":
                    self.assertEqual(self.read()["key"], self.server.key)
                else:
                    self.assertEqual(self.raw(), before)  # nothing written over it
                self.assertEqual(self.said, [d.SAID_PAGE_TAKEN] if answer == "other" else [])
                self.server.stop()
                if answer == "free":
                    self.assertEqual(self.read(), {"port": self.server.port})
                else:
                    self.assertEqual(self.raw(), before)  # its stop left the file


class OlderPage(unittest.TestCase):
    """G2.12: an older page's program beside a newer version at work: a format it knows is served as it is; for one
    it does not, its own answer says what was read, and the page keeps asking."""
    tearDown = Key.tearDown

    def setUp(self):
        Key.setUp(self)

    def put(self, fmt):
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump({"tool": d.NAME, "version": "9.0.0", "format": fmt, "at": time.time(), "panels": {}}, f)

    def test_G2_12_an_older_page_serves_a_known_format_and_its_own_answer_for_an_unknown_one(self):
        self.put(d.FORMAT)
        served = json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        self.assertEqual((served["version"], served["format"]), ("9.0.0", d.FORMAT))
        self.put(99)
        served = json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        self.assertEqual(served, {"tool": d.NAME, "format": d.FORMAT, "newer": ["9.0.0", d.VERSION]})
        with open(d.PAGE_FILE, encoding="utf-8") as f:
            page = f.read()
        self.assertIn("is in use on this machine", page)
        self.assertIn("Array.isArray(snap.newer)", page)

    def test_G2_12_a_page_program_beside_a_newer_version_for_a_day_says_so_in_one_line(self):
        """Row D128: the rows are served as they are, with the two versions beside them once a day has passed."""
        def served():
            return json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        now = time.time()
        self.assertIsNone(self.server.beside(self.snap, now))  # its own version: no time is kept
        self.put(d.FORMAT)
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            newer = json.load(f)
        self.assertIsNone(self.server.beside(newer, now - 86400 - 60))
        self.assertIsNone(self.server.beside(newer, now - 120))
        self.assertIsNone(self.server.beside(self.snap, now - 60))  # its own rows again: not said, the time is kept
        self.assertIsNone(self.server.beside(dict(newer, version="9.9-evil<x>"), now))
        got = served()
        self.assertEqual((got["beside"], got["version"], got["panels"]), (["9.0.0", d.VERSION], "9.0.0", {}))
        self.assertNotIn("newer", got)  # the rows are drawn: this is not the answer for a format it does not know

    def test_G2_12_the_page_programs_own_beat_reads_the_version_with_no_tab_open(self):
        self.put(d.FORMAT)
        self.server.look(time.time())
        self.assertIsNotNone(self.server.newer_since)
        with open(d.__file__, encoding="utf-8") as f:
            beat = f.read().split("def beat():", 1)[1].split("threading.Thread(", 1)[0]
        self.assertIn("self.look(time.time())", beat)

    @unittest.skipUnless(shutil.which("node"), "no node program here to run the page's script")
    def test_G2_12_the_page_draws_the_rows_and_the_line_beside_a_newer_version(self):
        body = get(self.port, f"/{self.key}/").split(b"\r\n\r\n", 1)[1].decode()
        folder = tempfile.mkdtemp()
        script, snap = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body.split("<script>", 1)[1].split("</script>", 1)[0])
        for beside in (["9.0.0", d.VERSION], None):
            with open(snap, "w", encoding="utf-8") as f:
                json.dump(dict({"tool": d.NAME, "version": "9.0.0", "format": d.FORMAT, "at": time.time(),
                                "panels": {"agents": {}}, "page": {"agents": [{"head": "Agents", "items": ["a row"]}]}},
                               **({"beside": beside} if beside else {})), f)
            out = subprocess.run([marks.node("the page's script"), HARNESS, script, json.dumps(["ok"]), snap], capture_output=True,
                                 text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(out.returncode, 0, out.stderr)
            got = json.loads(out.stdout)
            self.assertIn("a row", "\n".join(got["texts"]))
            line = (f"This page's program is version {d.VERSION}; version 9.0.0 is in use on this machine. To see it here: end "
                    "this page's program (Ctrl-C where it runs), then ask for the page again in a session started since the update.")
            self.assertEqual(got["beside"], line if beside else "")


class OlderPageStart(unittest.TestCase):
    """G2.12: beside a newer version at work an older page's program starts nothing: nothing listens, page.json is
    untouched; it prints the block, exit 6."""

    def test_G2_12_an_older_page_beside_a_newer_at_work_starts_nothing_and_says_why(self):
        folder = os.path.join(tempfile.mkdtemp(), "state")
        os.mkdir(folder, 0o700)
        with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump({"tool": d.NAME, "version": "9.0.0", "format": 99, "at": time.time() - 3}, f)
        with open(os.path.join(folder, "page.json"), "w", encoding="utf-8") as f:
            f.write('{"key": "the-newer-pages", "port": 41234, "alive_at": 1}')
        before = sorted(os.listdir(folder)), os.stat(os.path.join(folder, "page.json")).st_mtime_ns
        real_folder, real_start = d.state_folder, d.PageServer.start

        def no_start(self):
            raise AssertionError("the page's program started")
        d.state_folder, d.PageServer.start = (lambda: folder), no_start
        self.addCleanup(setattr, d, "state_folder", real_folder)
        self.addCleanup(setattr, d.PageServer, "start", real_start)
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(d.main(["dashboard.py", "page"]), d.NEWER_EXIT)
        said = out.getvalue().rstrip("\n").split("\n")
        self.assertTrue(said[0].startswith("newer: version 9.0.0 of this dashboard wrote here"), said)
        self.assertTrue(said[-1].startswith("2. If a restart changes nothing"), said)
        self.assertEqual((sorted(os.listdir(folder)), os.stat(os.path.join(folder, "page.json")).st_mtime_ns), before)
        with open(d.PAGE_FILE, encoding="utf-8") as f:  # a running older page's next step is one a person can do
            self.assertIn("end this page's program (Ctrl-C where it runs), then ask for the page again in a session",
                          f.read())


class PageStartNotKnown(unittest.TestCase):
    def test_G2_15_a_page_beside_a_young_snapshot_it_cannot_read_starts_nothing_and_says_why(self):
        import contextlib
        import io
        folder = os.path.join(tempfile.mkdtemp(), "state")
        os.mkdir(folder, 0o700)
        with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
            f.write('{"tool"')

        def no_start(self):
            raise AssertionError("the page's program started")
        out = io.StringIO()
        with mock.patch.object(d, "state_folder", lambda: folder), mock.patch.object(d.PageServer, "start", no_start), \
                contextlib.redirect_stdout(out):
            self.assertEqual(d.main(["dashboard.py", "page"]), 1)
        self.assertTrue(out.getvalue().startswith("unread: the snapshot could not be read (JSONDecodeError), so it is not known "), out.getvalue())
        self.assertEqual(os.listdir(folder), ["snapshot.json"])


class LabelBesideValue(unittest.TestCase):
    """G9.3: a long label (a program's name) wraps or is cut in its own column and never runs into its value."""

    def test_G9_3_a_label_wraps_and_never_runs_into_its_value(self):
        import re
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "page", "index.html"),
                  encoding="utf-8") as f:
            style = f.read().split("<style>", 1)[1].split("</style>", 1)[0]
        rule = re.search(r"(?m)^\.k \{([^}]*)\}", style)
        self.assertIsNotNone(rule, "the label's own rule")
        body = rule.group(1)
        self.assertIn("min-width: 0", body)  # a grid cell may shrink below its longest word
        self.assertIn("overflow-wrap: anywhere", body)  # so the word breaks inside its own column


class PanelsFourAndFive(unittest.TestCase):
    """G9.7: the page's Agents and Fuel are the full size's own rows; their values never reach the page."""
    tearDown = Key.tearDown

    def setUp(self):
        Key.setUp(self)
        from test_cost import reply
        from test_usage import ME, Planted
        planted = Planted()
        planted.setUp()
        planted.transcript("-home-me-work", "sid-SECRET-77", [reply(T0, "a", inp=1_000_000, out=1_000_000)])
        fuel = d.read_usage(planted.root, ME, planted.state, T0 + 60).as_dict()
        self.assertEqual(fuel["answer"], d.VALUE, fuel["why"])
        sessions = [{"name": "alpha", "status": "waiting", "window": False, "folder": "/home/me/work/alpha",
                     "started_at": int(T0) - 3600, "updated_at": int(T0) - 60, "session_id": "sid-SECRET-77"}]
        agents = {"answer": d.VALUE, "at": T0, "why": "", "value": {
            "sessions": sessions, "down": [], "counts": {"running": 1, "hidden": 1, "waiting": 1},
            "answered_by": d.BY_OWN, "census_at": None, "census_why": ""}}
        self.full = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": time.time(),
                     "panels": {"agents": {"claude_code": agents}, "fuel": {"claude_code": fuel}}}
        self.full["page"] = d.page_rows(self.full, T0 + 62)
        with open(os.path.join(self.folder, "snapshot.json"), "w", encoding="utf-8") as f:
            json.dump(self.full, f)

    def test_G9_7_the_pages_agents_and_fuel_are_the_full_sizes_own_rows(self):
        rows = d._rows(self.full, "full", T0 + 62)
        start = next(i for i, r in enumerate(rows) if r["head"].strip() == "Agents")
        fuel_at = next(i for i, r in enumerate(rows) if r["head"].strip() == "Cost")  # the money first, then the tokens
        def text(rs):
            return [(r["head"].strip(), r["items"]) for r in rs if r["head"].strip() or r["items"]]
        page = self.full["page"]
        self.assertEqual([(r["head"], r["items"]) for r in page["agents"]], text(rows[start:fuel_at]))
        self.assertEqual([(r["head"], r["items"]) for r in page["fuel"]], text(rows[fuel_at:]))
        said = json.dumps(page)
        for word in ("1 Claude Code session", "waiting on you", "alpha", "Cost", "at API rates", "not a bill"):
            self.assertIn(word, said)
        self.assertNotIn("sid-", said)

    def test_G9_7_the_served_snapshot_carries_no_session_id_and_no_value_of_panels_4_and_5(self):
        body = get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1].decode()
        self.assertNotIn("SECRET", body)
        served = json.loads(body)
        self.assertEqual(sorted(served["panels"]), [])
        self.assertEqual(served["page"], self.full["page"])
        self.assertIn("SECRET", json.dumps(self.full))  # the snapshot itself keeps it, for the transcripts (G6.2)

    def test_G9_7_a_run_writes_the_pages_rows_and_the_mods_file_does_not_carry_them(self):
        root, folder = tempfile.mkdtemp(), os.path.join(tempfile.mkdtemp(), "state")
        for path, text in (("proc/stat", "cpu  100 0 100 700 100 0 0 0\ncpu0 100 0 100 700 100 0 0 0\n"),
                           ("proc/uptime", "50.0 10.0\n")):
            os.makedirs(os.path.join(root, os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(root, path), "w", encoding="utf-8") as f:
                f.write(text)
        self.assertEqual(d.collect(root, folder, path="", now=T0, **PLANTED), "written")
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual(snap["page"], d.page_rows(snap, T0))
        self.assertEqual(sorted(snap["page"]), ["agents", "fuel"])
        with open(os.path.join(folder, "views.json"), encoding="utf-8") as f:
            views = json.load(f)
        self.assertNotIn("page", views)
        lt = time.localtime(T0)  # row D130: the reading's moment in words that stay true, for the not-updating line
        self.assertEqual(views["at_said"], f"{d.MONTHS[lt.tm_mon - 1]} {lt.tm_mday}, {lt.tm_hour % 12 or 12}:{lt.tm_min:02d} "
                                           f"{'AM' if lt.tm_hour < 12 else 'PM'}")

    NOT_DRAWN = "could not be drawn from this reading"

    def test_G9_7_a_panel_whose_rows_could_not_be_drawn_says_so_under_its_name(self):
        """Row D131: one panel's failure is said in its place, and the other panel keeps its rows."""
        for broken, name, other in (("_agents", "agents", "fuel"), ("_cost", "fuel", "agents")):
            with self.subTest(broken):
                said = []
                with mock.patch.object(d, broken, side_effect=KeyError("planted")):
                    page = d.page_rows(self.full, T0 + 62, said.append)
                self.assertEqual(page[name], [{"head": "", "items": [self.NOT_DRAWN]}])
                self.assertEqual(page[other], self.full["page"][other])
                self.assertEqual(said, [f"the page's rows of {name} could not be drawn (KeyError)"])  # for the log: no value

    @unittest.skipUnless(shutil.which("node"), "no node program here to run the page's script")
    def test_G9_3_the_pages_old_reading_names_the_one_next_step(self):
        """Row D130: the line that turns red says what to do; a young reading's line does not."""
        body = get(self.port, f"/{self.key}/").split(b"\r\n\r\n", 1)[1].decode()
        folder = tempfile.mkdtemp()
        script, snap = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body.split("<script>", 1)[1].split("</script>", 1)[0])
        step = ': ask in a Claude Code session here "why is the machine dashboard not updating?"'
        for age, told in ((3700, True), (1, False)):
            with open(snap, "w", encoding="utf-8") as f:
                json.dump(dict(d.served_snapshot(self.full), at=time.time() - age), f)
            out = subprocess.run([marks.node("the page's script"), HARNESS, script, json.dumps(["ok"]), snap], capture_output=True,
                                 text=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(out.returncode, 0, out.stderr)
            said = json.loads(out.stdout)["age"]
            self.assertTrue(said.startswith("last read "), said)
            self.assertEqual(said.endswith(" ago" + step), told, said)

    @unittest.skipUnless(shutil.which("node"), "no node program here to run the page's script")
    def test_G9_7_a_panel_the_pages_script_cannot_draw_says_so_and_the_others_stay(self):
        """Row D131, the page's own drawing: a panel it has not (no Heat here) stays left out, without a word."""
        body = get(self.port, f"/{self.key}/").split(b"\r\n\r\n", 1)[1].decode()
        folder = tempfile.mkdtemp()
        script, snap = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body.split("<script>", 1)[1].split("</script>", 1)[0])
        with open(snap, "w", encoding="utf-8") as f:
            json.dump(dict(d.served_snapshot(self.full), panels={"burning": {"processes": {"answer": "value", "value": None}}}), f)
        out = subprocess.run([marks.node("the page's script"), HARNESS, script, json.dumps(["ok"]), snap], capture_output=True, text=True,
                             encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(out.returncode, 0, out.stderr)
        texts = json.loads(out.stdout)["texts"]
        self.assertEqual(list(dict.fromkeys(t for t in texts if t in ("Machine", "Heat", "Burning now", "Agents", "Fuel"))),
                         ["Burning now", "Agents", "Fuel"])
        self.assertEqual(texts.count(self.NOT_DRAWN), 1)
        self.assertLess(texts.index("Burning now"), texts.index(self.NOT_DRAWN))

    @unittest.skipUnless(shutil.which("node"), "no node program here to run the page's script")
    def test_G9_7_the_pages_script_draws_panels_4_and_5_as_text(self):
        body = get(self.port, f"/{self.key}/").split(b"\r\n\r\n", 1)[1].decode()
        folder = tempfile.mkdtemp()
        script, snap = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
        with open(script, "w", encoding="utf-8") as f:
            f.write(body.split("<script>", 1)[1].split("</script>", 1)[0])
        with open(snap, "w", encoding="utf-8") as f:
            json.dump(d.served_snapshot(self.full), f)
        out = subprocess.run([marks.node("the page's script"), HARNESS, script, json.dumps(["ok"]), snap], capture_output=True, text=True,
                             encoding="utf-8",
                             timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(out.returncode, 0, out.stderr)
        texts = json.loads(out.stdout)["texts"]
        self.assertIn("Agents", texts)
        self.assertIn("Fuel", texts)
        joined = "\n".join(texts)
        for r in self.full["page"]["agents"] + self.full["page"]["fuel"]:
            self.assertIn(" · ".join(r["items"]), joined)
        self.assertNotIn("sid-", joined)
        # G7.7: the page has no session, so its Fuel part says where the limits are, once, and draws no figure of them
        self.assertEqual(joined.count("shown inside Claude Code, as the session reports them"), 1)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
