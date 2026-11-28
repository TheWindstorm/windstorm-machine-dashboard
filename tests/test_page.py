"""G9: the page. G9.1 first: without the key, the server answers nothing."""
import json
import os
import socket
import stat
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

T0 = 1_800_000_000.0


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


class Key(unittest.TestCase):
    def setUp(self):
        self.folder = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.folder, mode=0o700)
        self.snap = {"tool": d.NAME, "format": d.FORMAT, "at": time.time(), "panels": {}}  # fresh: no run
        with open(os.path.join(self.folder, "snapshot.json"), "w") as f:
            json.dump(self.snap, f)
        os.chmod(os.path.join(self.folder, "snapshot.json"), 0o600)
        self.root = tempfile.mkdtemp()
        self.server = d.PageServer(self.folder, port=0, root=self.root, path="", interval=3600)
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

    def test_G9_1_the_key_is_random_kept_600_and_never_logged(self):
        self.assertGreaterEqual(len(self.key), 43)  # 32 random bytes, URL-safe
        kept = os.path.join(self.folder, "page.json")
        self.assertEqual(stat.S_IMODE(os.stat(kept).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        again = d.PageServer(self.folder, port=0)
        self.assertEqual(again.key, self.key)  # the same key from run to run: a tab kept open keeps working
        other = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(other, mode=0o700)
        self.assertNotEqual(d.PageServer(other, port=0).key, self.key)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(other, "page.json")).st_mode), 0o600)  # 600 from its first write
        get(self.port, f"/{self.key}/")
        get(self.port, "/wrong/")
        for n in os.listdir(self.folder):
            if n != "page.json":
                with open(os.path.join(self.folder, n)) as f:
                    self.assertNotIn(self.key, f.read(), n)

    def test_G9_2_the_server_listens_on_the_loopback_address_only(self):
        self.assertEqual(self.server.address[0], "127.0.0.1")
        self.assertTrue(self.server.url.startswith(f"http://127.0.0.1:{self.port}/{self.key}/"))

    def test_G9_4_asking_for_the_snapshot_asks_the_collector_for_a_run(self):
        os.makedirs(os.path.join(self.root, "proc"))
        with open(os.path.join(self.root, "proc/uptime"), "w") as f:
            f.write("7200.0 1.0\n")
        self.server.interval = 0.0  # every request finds the snapshot old
        snap = json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        self.assertEqual(snap["panels"]["machine"]["uptime"]["value"], 7200.0)  # read from the root it was handed
        self.server.interval = 3600.0
        with open(os.path.join(self.root, "proc/uptime"), "w") as f:
            f.write("9999.0 1.0\n")
        snap = json.loads(get(self.port, f"/{self.key}/snapshot.json").split(b"\r\n\r\n", 1)[1])
        self.assertEqual(snap["panels"]["machine"]["uptime"]["value"], 7200.0)  # fresh: no run
        self.server.interval = 0.0
        get(self.port, f"/{self.key}/")  # the page itself starts no run
        get(self.port, "/no-key/snapshot.json")  # nor does a request without the key
        get(self.port, f"/{self.key}/snapshot.json", host="evil.example")
        with open(os.path.join(self.folder, "snapshot.json")) as f:
            self.assertEqual(json.load(f)["panels"]["machine"]["uptime"]["value"], 7200.0)

    def test_G9_2_page_prints_its_link_once_at_once_even_into_a_file(self):
        import select
        import subprocess
        script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "dashboard.py")
        p = subprocess.Popen([sys.executable, "-I", script, "page"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             stdin=subprocess.DEVNULL)  # a pipe, as nohup's file: not a terminal, so not line-buffered
        try:
            ready, _, _ = select.select([p.stdout], [], [], 5.0)
            self.assertTrue(ready, "no link within 5 s")
            first = p.stdout.readline().decode()
            self.assertRegex(first, r"^The page: http://127\.0\.0\.1:[0-9]+/[A-Za-z0-9_-]{43,}/ ")
        finally:
            p.terminate()
            p.wait(timeout=10)
            p.stdout.close()
            p.stderr.close()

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


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
