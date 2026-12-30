"""G5.3: listening servers, and the fenced read of the person's own socket entries that names them."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

# G15.1: a planted Linux machine is read its own way on any system, Windows too: the platform named and its user
# number planted (the maintainer's ruling of 2026-12-04). It proves the Linux reading, never Windows'.
ME = 4242
OTHER = ME + 1
PLANTED = {"platform": "linux", "uid": ME}
MARK = "PLANTED-OPEN-FILE-8K2"
T0 = 1_800_000_000.0
HEAD = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"

LISTED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event in ("os.listdir", "os.scandir", "open"):
        LISTED.append((event, str(args[0])))


sys.addaudithook(_hook)


def line(local, st, uid, inode, n=0):
    return f"   {n}: {local} 00000000:0000 {st} 00000000:00000000 00:00000000 00000000  {uid}        0 {inode} 1 0 100 0 0 10 0\n"


class Listening(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = tempfile.mkdtemp()
        del LISTED[:]

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def proc(self, pid, name, uid, links=(), mode=None):
        self.put(f"/proc/{pid}/status", f"Name:\t{name}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
        fd = os.path.join(self.root, f"proc/{pid}/fd")
        os.makedirs(fd, exist_ok=True)
        for i, target in enumerate(links):
            marks.link(target, os.path.join(fd, str(i + 3)))
        self.put(f"/proc/{pid}/fdinfo/3", f"pos: 0 {MARK}\n")
        if mode is not None:
            os.chmod(fd, mode)
        return fd

    def tables(self, tcp, tcp6=""):
        self.put("/proc/net/tcp", HEAD + tcp)
        self.put("/proc/net/tcp6", HEAD + tcp6)

    def read(self, **kw):
        WATCH[0] = True
        try:
            return d.read_listening(self.root, ME, self.state, kw.pop("now", T0), **kw)
        finally:
            WATCH[0] = False

    def fd_lists(self):
        return [p for e, p in LISTED if e in ("os.listdir", "os.scandir") and p.endswith("/fd")]

    def test_G5_3_ports_and_scopes_the_persons_own_named_and_another_accounts_counted(self):
        self.tables(line("0100007F:1F90", "0A", ME, 111) + line("00000000:0BB8", "0A", ME, 112) +
                    line("0501A8C0:1388", "0A", ME, 114) + line("00000000:0016", "0A", OTHER, 200) +
                    line("00000000:2328", "0A", ME, 118) +  # the person's, held by no process of theirs
                    line("0100007F:9999", "01", ME, 115),  # not listening
                    line("0" * 32 + ":0BB8", "0A", ME, 113) + line("0" * 32 + ":0016", "0A", OTHER, 201) +
                    line("00000000000000000000000001000000:1F91", "0A", ME, 116) +
                    line("0000000000000000FFFF00000100007F:1F92", "0A", ME, 117))
        self.proc(10, "node", ME, ["socket:[111]", f"/home/me/{MARK}/notes.txt", "socket:[112]", "pipe:[9]"])
        self.proc(11, "python3", ME, ["socket:[114]", "socket:[116]", "socket:[117]"])
        trap = self.proc(20, "sshd", OTHER, ["socket:[118]", "socket:[200]"], mode=0o000)
        try:
            a = self.read()
        finally:
            os.chmod(trap, 0o755)
        self.assertEqual(a.value["others"], 1)  # port 22 on both tables, one account: one server, a count only
        self.assertEqual(a.value["mine"], [
            {"port": 3000, "scope": "all interfaces", "program": "node"},
            {"port": 5000, "scope": "one address", "program": "python3"},
            {"port": 8080, "scope": "loopback", "program": "node"},
            {"port": 8081, "scope": "loopback", "program": "python3"},
            {"port": 8082, "scope": "loopback", "program": "python3"},
            {"port": 9000, "scope": "all interfaces", "program": None, "why": "program could not be named"}])
        self.assertEqual(sorted(self.fd_lists()), [os.path.join(self.root, "proc/10/fd"),
                                                   os.path.join(self.root, "proc/11/fd")])  # (a) the person's own only
        self.assertFalse(any(e == "open" and "/proc/20/" in p and not p.endswith("/status") for e, p in LISTED))
        self.assertFalse(any(e == "open" and "/fd" in p for e, p in LISTED))  # (c) a link is read, never opened
        self.assertFalse(any("fdinfo" in p or "/cwd" in p or "/maps" in p for e, p in LISTED))  # (e)
        texts = [json.dumps(a.as_dict())]
        for n in os.listdir(self.state):
            with open(os.path.join(self.state, n), encoding="utf-8") as f:
                texts.append(f.read())
        for t in texts:
            self.assertNotIn(MARK, t)  # (c, d) a link that is not a socket's is never kept; a socket by its number

    def test_G5_3_a_server_of_claude_codes_own_program_is_named_claude(self):
        """D197: named by its version, it is claude here as in the list of programs; another such program is not."""
        self.tables(line("0100007F:1F90", "0A", ME, 111) + line("0100007F:1F91", "0A", ME, 112))
        for pid, name, inode, at in ((10, "2.1.356", 111, f"/home/{MARK}/.local/share/claude/versions/2.1.356"),
                                     (11, "1.2.3", 112, "/opt/other/1.2.3")):
            self.proc(pid, name, ME, [f"socket:[{inode}]"])
            marks.link(at, os.path.join(self.root, f"proc/{pid}/exe"))
        a = self.read(home="/home/" + MARK)
        self.assertEqual({m["port"]: m["program"] for m in a.value["mine"]}, {8080: "claude", 8081: "1.2.3"})
        self.assertNotIn(MARK, json.dumps(a.as_dict()))

    def test_G5_3_with_no_listening_socket_of_the_persons_no_fd_folder_is_opened(self):
        self.tables(line("00000000:0016", "0A", OTHER, 200))
        trap = self.proc(10, "node", ME, ["socket:[300]"], mode=0o000)
        try:
            a = self.read()
        finally:
            os.chmod(trap, 0o755)
        self.assertEqual(a.value, {"mine": [], "others": 1})
        self.assertEqual(self.fd_lists(), [])  # (b)

    @marks.unix_only("a folder's 000 mode is a POSIX refusal; on Windows os.chmod sets the read-only flag alone, so "
                     "the folder stays readable",
                     "a 000 fd folder",
                     windows_twin="test_G15_1_this_accounts_servers_by_port_scope_and_program_and_whose_in_three_answers")
    def test_G5_3_a_refused_fd_folder_says_could_not_be_named_never_left_out(self):
        if os.getuid() == 0:
            self.skipTest("root opens a 000 folder: the refusal cannot be made as root")
        self.tables(line("0100007F:1F90", "0A", ME, 111))
        trap = self.proc(10, "node", ME, ["socket:[111]"], mode=0o000)
        try:
            a = self.read()
        finally:
            os.chmod(trap, 0o755)
        self.assertEqual(a.value["mine"], [{"port": 8080, "scope": "loopback", "program": None,
                                            "why": "program could not be named"}])  # (g)

    def test_G5_3_past_the_time_limit_the_rest_read_not_named_in_time(self):
        self.tables(line("0100007F:1F90", "0A", ME, 111))
        self.proc(10, "node", ME, ["socket:[111]"])
        a = self.read(limit=-1.0)
        self.assertEqual(a.value["mine"][0]["why"], "program not named in time")  # (f)

    def test_G5_3_names_are_looked_for_at_most_once_a_minute(self):
        self.tables(line("0100007F:1F90", "0A", ME, 111))
        self.proc(10, "node", ME, ["socket:[111]"])
        self.assertEqual(self.read().value["mine"][0]["program"], "node")
        del LISTED[:]
        self.tables(line("0100007F:1F90", "0A", ME, 111) + line("0100007F:1F91", "0A", ME, 112))
        b = self.read(now=T0 + 59)
        self.assertEqual(self.fd_lists(), [])  # inside the minute: no fd folder is listed
        self.assertEqual([(r["port"], r["program"], r.get("why")) for r in b.value["mine"]],
                         [(8080, "node", None), (8081, None, "program not named yet (named at most once a minute)")])
        self.read(now=T0 + 60)
        self.assertTrue(self.fd_lists())

    def test_G5_3_the_marker_of_an_open_file_reaches_no_snapshot_counter_log_or_error(self):
        """(h) A planted root whose own path carries the marker, a link to another file carrying it, a link named as
        the collector's lock, and a refused fd folder: the marker is in nothing the collector writes."""
        root = tempfile.mkdtemp(prefix=MARK)
        state = os.path.join(tempfile.mkdtemp(), "state")
        self.root = root
        self.put("/proc/uptime", "50.0 1.0\n")
        self.tables(line("0100007F:1F90", "0A", ME, 111) + line("0100007F:1F91", "0A", ME, 112))
        self.proc(10, "node", ME, ["socket:[111]", f"/srv/{MARK}/a.db", os.path.join(state, "collector.lock")])
        trap = self.proc(11, "python3", ME, ["socket:[112]"], mode=0o000)
        os.makedirs(state)
        with open(os.path.join(state, "collector.lock"), "w", encoding="utf-8") as f:
            f.write("424242")  # so this run writes a log line too
        try:
            WATCH[0] = True
            self.assertEqual(d.collect(root, state, now=T0, path="", **PLANTED), "written")
        finally:
            WATCH[0] = False
            os.chmod(trap, 0o755)
        with open(os.path.join(state, "snapshot.json"), encoding="utf-8") as f:
            listening = json.load(f)["panels"]["burning"]["listening"]
        self.assertEqual(listening["value"]["mine"][0], {"port": 8080, "scope": "loopback", "program": "node"})
        self.assertEqual(sorted(os.listdir(state)), ["collector.lock", "collector.log", "counters.json",
                                                     "drive-temperatures.json", "jobs.json", "listening-names.json",
                                                     "snapshot.json", "views.json"])
        for n in os.listdir(state):
            with open(os.path.join(state, n), encoding="utf-8") as f:
                self.assertNotIn(MARK, f.read(), n)
        opened_lock = [p for e, p in LISTED if e == "open" and p.startswith(os.path.join(root, "proc"))
                       and "collector.lock" in p]
        self.assertEqual(opened_lock, [])

    def test_G5_3_an_error_while_naming_is_said_by_its_class_only(self):
        real = d._name_sockets

        def broken(*a):
            raise OSError(13, f"refused: /proc/10/fd/3 -> /srv/{MARK}/a.db")
        self.tables(line("0100007F:1F90", "0A", ME, 111))
        try:
            d._name_sockets = broken
            a = d.fenced(d.read_listening, self.root, ME, self.state, T0)
        finally:
            d._name_sockets = real
        self.assertEqual((a.kind, a.why), (d.UNREADABLE, "the read failed (PermissionError)"))
        self.assertNotIn(MARK, json.dumps(a.as_dict()))

    def test_G5_3_no_table_is_not_present(self):
        self.assertEqual(d.read_listening(self.root, ME).kind, d.NOT_PRESENT)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
