"""G6: panel 4, Agents, for Claude Code. Tardigrade's census where its own setup installed it (named fields only),
else the dashboard's own narrower read of the person's Claude Code processes and the files Claude Code keeps beside
them; the panel says which one answered."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
import test_usage as tu  # noqa: E402  G8.3: said_whole, a fixed sentence whole at a width

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ME, OTHER = 4242, 4343
HOME = "/home/me"
MARK = "PLANTED-SECRET-7f3a"
T0 = 1_800_000_000.0
UPTIME = 50_000.0

FAKE_COPY = r'''
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "asked.log"), "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin_closed": sys.stdin is None or sys.stdin.read() == ""}) + "\n")
if os.path.exists(os.path.join(here, "slow")):
    time.sleep(30)
if os.path.exists(os.path.join(here, "fail")):
    print("census failed", file=sys.stderr)
    sys.exit(3)
with open(os.path.join(here, "census.json")) as f:
    sys.stdout.write(f.read())
'''


def row(name, window, status="idle", **extra):
    r = {"pid": 900, "session_id": f"sid-{name}", "name": name, "cwd": f"/home/me/work/{name}", "host": "tmux",
         "config_dir": f"/home/me/.claude-{MARK}", "token_keys": [f"KEY_{MARK}"], "token_print": MARK,
         "entrypoint": "cli", "account": f"{MARK}@example.com", "carry_env": [f"CARRY_{MARK}"], "status": status,
         "updated_at": int(T0) - 60, "started_at": int(T0) - 3600, "tmux_socket": f"/tmp/{MARK}",
         "tmux_session": MARK, "attached": 1 if window else 0, "window": window, "restorable": True}
    r.update(extra)
    return r


def census(**over):
    c = {"at": int(T0), "uptime_s": 1000, "running": 2, "with_window": 1, "hidden": 1, "down": 1, "waiting": 1,
         "other_users": 3, "trust": 0, "lost": 0, "ended": 0, "helpers": 4, "left_alone": 0,
         "record_not_written": None, "open_folders": [f"/home/me/{MARK}"],
         "sessions": {"with_window": [row("alpha", True, "waiting")], "hidden": [row("beta", False, "busy")],
                      "down": [{"session_id": "sid-gamma", "name": "gamma", "cwd": "/home/me/work/gamma",
                                "account": MARK, "token_print": MARK}],
                      "coming_back": [], "waiting_stopped": []}}
    c.update(over)
    return c


class Planted(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = os.path.join(tempfile.mkdtemp(), "state")
        os.makedirs(self.state, mode=0o700)
        self.put("/etc/passwd", f"me:x:{ME}:{ME}::{HOME}:/bin/bash\nother:x:{OTHER}:{OTHER}::/home/you:/bin/sh\n")
        self.put("/proc/uptime", f"{UPTIME} 1.0\n")
        self.mount("rw,relatime")  # W1: other accounts open to this one, as on a stock machine

    def mount(self, opts):
        """W1: /proc/self/mountinfo with one proc line at /proc, of these super options."""
        self.put("/proc/self/mountinfo", "25 1 259:2 / / rw shared:1 - ext4 /dev/root rw\n"
                 f"22 25 0:21 / /proc rw,nosuid,nodev,noexec,relatime shared:12 - proc proc {opts}\n")

    def put(self, path, text, mode=None):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:  # as a kernel writes it, on Windows too
            f.write(text)
        if mode is not None:
            os.chmod(full, mode)
        return full

    def copy(self, version="0.1.10.3", answer=None, where=".local/share/windstorm-tardigrade"):
        folder = f"{HOME}/{where}"
        self.put(f"{folder}/tardigrade.py", f'#!/usr/bin/env python3\nVERSION = "{version}"\n' + FAKE_COPY)
        self.put(f"{folder}/census.json", json.dumps(census() if answer is None else answer))
        return os.path.join(self.root, folder.lstrip("/"))

    def asked(self, folder):
        try:
            with open(os.path.join(folder, "asked.log"), encoding="utf-8") as f:
                return [json.loads(x) for x in f.read().splitlines()]
        except OSError:
            return []

    def proc(self, pid, comm, uid):
        self.put(f"/proc/{pid}/status", f"Name:\t{comm}\nState:\tS\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n")
        self.put(f"/proc/{pid}/stat", f"{pid} ({comm}) S 1 0 0 0 0 0 0 0 0 0 0 0 0 0 20 0 1 0 100 1000 256\n")
        self.put(f"/proc/{pid}/cmdline", f"{comm}\0--resume\0{MARK}\0")
        self.put(f"/proc/{pid}/environ", f"ANTHROPIC_API_KEY={MARK}\0")

    def session_file(self, pid, **fields):
        f = {"pid": pid, "sessionId": f"sid-{pid}", "cwd": f"/home/me/work/p{pid}", "startedAt": int(T0 - 7200) * 1000,
             "updatedAt": int(T0 - 30) * 1000, "kind": "interactive", "entrypoint": "cli", "name": f"lane {pid}",
             "status": "idle", "token": MARK, "account": MARK}
        f.update(fields)
        self.put(f"{HOME}/.claude/sessions/{pid}.json", json.dumps(f))

    def read(self, now=T0):
        return d.read_agents(self.root, ME, self.state, now)

    def snapshot_text(self, a):
        return json.dumps(a.as_dict())


class Census(Planted):
    def test_G6_1_the_census_is_called_one_way_with_a_time_limit(self):
        folder = self.copy()
        a = self.read()
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertEqual(a.value["answered_by"], "Windstorm Tardigrade 0.1.10.3")
        asked = self.asked(folder)
        self.assertEqual([x["argv"] for x in asked], [["census", "--json"]])  # never --save, never another command
        self.assertTrue(asked[0]["stdin_closed"])
        self.read(now=T0 + 30)
        self.assertEqual(len(self.asked(folder)), 1)  # inside the minute the saved answer answers
        self.read(now=T0 + 61)
        self.assertEqual(len(self.asked(folder)), 2)
        self.assertEqual(d.HELPER_LISTS["tardigrade"], (("census", "--json"),))
        self.assertLessEqual(d.CENSUS_TIMEOUT_S, 10)

    def test_G6_1_a_slow_or_failed_census_is_could_not_be_read_and_the_last_good_answer_shows_its_age(self):
        folder = self.copy()
        good = self.read()
        self.assertEqual(good.value["census_at"], T0)
        open(os.path.join(folder, "fail"), "w", encoding="utf-8").close()
        a = self.read(now=T0 + 120)
        self.assertEqual(a.value["answered_by"], "Windstorm Tardigrade 0.1.10.3")
        self.assertEqual(a.value["census_at"], T0)  # the last good answer, with its time
        self.assertIn("exit 3", a.value["census_why"])
        self.assertEqual([s["name"] for s in a.value["sessions"]], ["alpha", "beta"])
        os.remove(os.path.join(folder, "fail"))
        open(os.path.join(folder, "slow"), "w", encoding="utf-8").close()
        d.CENSUS_TIMEOUT_S, kept = 1.0, d.CENSUS_TIMEOUT_S
        self.addCleanup(setattr, d, "CENSUS_TIMEOUT_S", kept)
        a = self.read(now=T0 + 240)
        self.assertIn("did not answer in 1 s", a.value["census_why"])
        self.assertEqual(a.value["census_at"], T0)

    def test_G6_1_only_the_copy_tardigrades_setup_installed_is_called(self):
        cache = self.copy(where=".claude/plugins/cache/windstorm/windstorm-tardigrade/0.1.10.3/scripts")
        self.proc(20, "claude", ME)
        self.session_file(20)
        a = self.read()
        self.assertEqual(self.asked(cache), [])  # a plugin cache folder is no contract
        self.assertEqual(a.value["answered_by"], "the dashboard's own read")
        self.assertEqual(a.value["census_why"], d.NO_TARDIGRADE)

    def test_G6_2_a_planted_census_leaves_no_account_or_token_field_in_the_snapshot(self):
        self.copy()
        a = self.read()
        text = self.snapshot_text(a)
        self.assertNotIn(MARK, text)
        for s in a.value["sessions"]:
            self.assertEqual(sorted(s), sorted(d.SESSION_FIELDS))
        self.assertEqual(a.value["sessions"][0], {"name": "alpha", "status": "waiting", "window": True,
                                                  "folder": "/home/me/work/alpha", "started_at": int(T0) - 3600,
                                                  "updated_at": int(T0) - 60, "session_id": "sid-alpha"})
        self.assertEqual(a.value["down"], [{"name": "gamma", "folder": "/home/me/work/gamma"}])
        self.assertEqual(a.value["counts"], {"running": 2, "with_window": 1, "hidden": 1, "down": 1, "waiting": 1,
                                             "other_accounts": 3})
        with open(os.path.join(self.state, "agents.json"), encoding="utf-8") as f:
            self.assertNotIn(MARK, f.read())  # nor in what is kept between runs

    def test_G6_3_an_unknown_census_shape_falls_to_the_own_read_and_says_so(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        bad = [census(sessions={"hidden": []}),  # a list it names is gone
               census(running="two"),  # a count that is not a number
               {"cannot_tell": "a read failed"},  # Tardigrade cannot tell
               [1, 2]]
        broken_row = census()
        del broken_row["sessions"]["hidden"][0]["status"]  # a field renamed or gone from one row
        bad.append(broken_row)
        for answer in bad:
            folder = self.copy(answer=answer)
            for n in os.listdir(self.state):
                os.remove(os.path.join(self.state, n))
            a = self.read()
            self.assertEqual(a.value["answered_by"], "the dashboard's own read", answer)
            self.assertIn("could not be read", a.value["census_why"])
            self.assertEqual([s["name"] for s in a.value["sessions"]], ["lane 20"])
            os.remove(os.path.join(folder, "asked.log"))
        for version in ("", "0.1.x", "9; import os"):
            self.copy(version=version)
            for n in os.listdir(self.state):
                os.remove(os.path.join(self.state, n))
            a = self.read()
            self.assertEqual(a.value["answered_by"], "the dashboard's own read", version)
            self.assertIn("version", a.value["census_why"])


class OwnRead(Planted):
    def test_G6_4_the_own_read_takes_named_fields_of_the_persons_own_sessions(self):
        self.proc(20, "claude", ME)
        self.session_file(20, status="busy")
        self.proc(21, "2.1.332", ME)  # the native install runs a binary named by its version
        self.session_file(21)
        self.proc(22, "claude", ME)  # no session file beside it: counted, not guessed
        self.proc(30, "claude", OTHER)  # another account's: a count by program name only
        self.put(f"/home/you/.claude/sessions/30.json", json.dumps({"name": MARK, "cwd": MARK}))
        self.proc(40, "bash", ME)
        a = self.read()
        self.assertEqual(a.kind, d.VALUE, a.why)
        v = a.value
        self.assertEqual(v["answered_by"], "the dashboard's own read")
        self.assertIn("not set up", v["census_why"])
        self.assertEqual([(s["name"], s["status"], s["window"]) for s in v["sessions"]],
                         [("lane 20", "busy", None), ("lane 21", "idle", None)])  # window: not read without Tardigrade
        self.assertEqual(v["sessions"][0]["folder"], "/home/me/work/p20")
        self.assertEqual(v["sessions"][0]["started_at"], int(T0 - 7200))
        self.assertEqual(v["counts"], {"running": 2, "with_window": None, "hidden": None, "down": None,
                                       "waiting": None, "other_accounts": 1, "no_session_file": 1, "session_file_unread": 0})
        # the word once counted was carried by no session file read (2026-11-28): waiting is not read without Tardigrade
        self.assertNotIn(MARK, self.snapshot_text(a))

    def test_G6_4_a_session_file_that_is_there_and_not_read_is_never_said_to_be_missing(self):
        """Row D151: refused, half written, or of another form, the file is there; only one that is not there is missing."""
        for pid in (20, 21, 22, 23, 24):
            self.proc(pid, "claude", ME)
        self.session_file(20)
        for pid, text in ((21, '{"sessionId": "s-2'), (22, "[]"), (23, '{"name": "no id"}')):
            self.put(f"{HOME}/.claude/sessions/{pid}.json", text)
        a = self.read()
        c = a.value["counts"]
        self.assertEqual((c["running"], c["no_session_file"], c["session_file_unread"]), (1, 1, 3))
        plain = lambda p: os.path.normcase(os.path.normpath(p))  # Windows writes one path with either slash
        refused, met = plain(os.path.join(self.root, f"{HOME.lstrip('/')}/.claude/sessions/20.json")), []
        real = open

        def opener(path, *x, **k):
            if isinstance(path, (str, os.PathLike)) and plain(os.fspath(path)) == refused:
                met.append(1)
                raise PermissionError(13, "planted")
            return real(path, *x, **k)
        with mock.patch("builtins.open", opener):
            c = self.read().value["counts"]
        self.assertTrue(met, "the planted refusal was never met")
        self.assertEqual((c["running"], c["no_session_file"], c["session_file_unread"]), (0, 1, 4))
        snap = {"tool": d.NAME, "version": d.VERSION, "format": d.FORMAT, "at": T0, "took_s": 0.05,
                "panels": {"agents": {"claude_code": a.as_dict()}}}
        for size in ("compact", "full"):
            said = "\n".join(d.draw(snap, size, 300, T0 + 2))
            self.assertIn("1 with no session file · 3 whose session file could not be read", said)

    def test_G6_4_the_own_read_never_opens_a_processs_arguments_or_environment(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        for n in ("cmdline", "environ"):
            os.chmod(os.path.join(self.root, f"proc/20/{n}"), 0)  # opened, it would raise
        del OPENED[:]
        WATCH[0] = True
        try:
            a = self.read()
        finally:
            WATCH[0] = False
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertFalse([p for p in OPENED if p.endswith(("/cmdline", "/environ"))], OPENED)
        self.assertFalse([p for p in OPENED if ".credentials" in p], OPENED)

    def test_G6_4_of_the_sessions_folder_only_the_persons_own_processes_files_are_opened(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        self.proc(30, "claude", OTHER)
        for name in ("30.json", "99.json", "notes.json", "20.json.bak", "x", f"20.{'0' * 64}.key"):
            # another's pid, a pid not running, others, and the own pid's .key file (Claude Code keeps a token there)
            self.put(f"{HOME}/.claude/sessions/{name}", json.dumps({"name": MARK}))
        del OPENED[:]
        WATCH[0] = True
        try:
            a = self.read()
        finally:
            WATCH[0] = False
        self.assertEqual([s["name"] for s in a.value["sessions"]], ["lane 20"])
        # the one path shown is the session's folder, as its record writes it: no separator of this system mixed in
        self.assertEqual(a.value["sessions"][0]["folder"], f"{HOME}/work/p20")
        self.assertNotIn("\\", json.dumps(a.as_dict()))
        # the separator is normalized here, in this test's own comparison of what was opened, and nowhere else
        under = [os.path.basename(p) for p in OPENED if "/.claude/sessions/" in p.replace(os.sep, "/")]
        self.assertEqual(under, ["20.json"])  # every other file there is passed over by name, never opened


class Views(Planted):
    def snap(self, value=None, answer=d.VALUE, why=""):
        a = {"answer": answer, "value": value, "why": why}
        return {"tool": d.NAME, "format": d.FORMAT, "at": T0, "panels": {"agents": {"claude_code": a}}}

    def test_G6_5_one_session_is_said_in_the_singular_in_every_view(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        snap = self.snap(self.read().value)
        for size in ("line", "compact", "full"):
            text = "\n".join(d.draw(snap, size, 200, T0 + 5))
            self.assertNotIn("1 Claude Code sessions", text, size)
            if size != "line":
                self.assertIn("1 Claude Code session", text, size)

    def test_G6_1_no_tardigrade_is_said_in_plain_words_in_the_full_size(self):
        for where in (None, ".claude/plugins/cache/windstorm/windstorm-tardigrade/0.1.10.3/scripts"):
            with self.subTest(where=where):
                if where:
                    self.copy(where=where)
                self.proc(20, "claude", ME)
                self.session_file(20)
                text = "\n".join(d.draw(self.snap(self.read().value), "full", 200, T0 + 5))
                self.assertIn("Windstorm Tardigrade is not set up on this machine; with it set up, the two rows above "
                              "are read", text)
                self.assertNotIn("cache folder", text)

    def test_G6_1_at_80_and_160_columns_no_tardigrade_is_said_whole_under_agents(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        snap = self.snap(self.read().value)
        for width in (80, 160):
            tu.said_whole(self, "\n".join(d.draw(snap, "full", width, T0 + 5)), d.NO_TARDIGRADE, "Agents", width)

    def test_G6_5_the_views_say_the_sessions_and_who_answered(self):
        self.copy()
        v = self.read().value
        snap = self.snap(v)
        compact = d.draw(snap, "compact", 100, T0 + 5)
        text = "\n".join(compact)
        self.assertIn("Agents", text)
        self.assertIn("2 Claude Code sessions", text)
        self.assertIn("1 waiting on you", text)
        self.assertIn("1 with no window", text)
        self.assertIn("1 down", text)
        self.assertIn("alpha", text)
        self.assertIn("waiting", text)
        self.assertIn("by Windstorm Tardigrade 0.1.10.3", text)
        full = "\n".join(d.draw(snap, "full", 120, T0 + 5))
        self.assertIn("/home/me/work/beta", full)
        self.assertIn("gamma", full)  # a session that is down, by name and folder
        self.assertIn("agents 2", d.draw(snap, "line", 200, T0 + 5)[0])
        self.assertNotIn(MARK, json.dumps(d.views(snap, T0 + 5)))

    def test_G6_2_the_session_id_is_kept_for_the_transcripts_and_drawn_nowhere(self):
        """The id names a session's transcript (G7.4); it reaches the snapshot and never a view: band, pane or page."""
        self.copy()
        v = self.read().value
        self.assertEqual(sorted(s["session_id"] for s in v["sessions"]), ["sid-alpha", "sid-beta"])
        self.assertEqual(sorted(set().union(*(s.keys() for s in v["sessions"]))), sorted(d.SESSION_FIELDS))
        snap = self.snap(v)
        drawn = json.dumps(d.views(snap, T0 + 5)) + "".join(
            "\n".join(d.draw(snap, size, w, T0 + 5)) for size in ("line", "compact", "full") for w in (80, 200))
        self.assertNotIn("sid-", drawn)
        with open(d.PAGE_FILE, encoding="utf-8") as f:
            self.assertNotIn("session_id", f.read())  # the page draws from the views and the panels' named words

    def test_G6_5_the_own_read_says_what_it_cannot_read(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        v = self.read().value
        full = "\n".join(d.draw(self.snap(v), "full", 160, T0 + 5))
        self.assertIn("by the dashboard's own read", full)
        self.assertIn("window or not: not read without Windstorm Tardigrade", full)
        self.assertIn("waiting on you: not read without Windstorm Tardigrade", full)
        self.assertNotIn("waiting on you\n", full)
        self.assertIn("lane 20", full)
        unread = "\n".join(d.draw(self.snap(answer=d.UNREADABLE, why="the process table could not be listed"),
                                  "full", 160, T0 + 5))
        self.assertIn("agents could not be read\n          (the process table could not be listed)", unread)  # D110


class HiddenWorlds(Planted):
    """W1: where /proc hides other accounts' processes, their agents are hidden, never a count and never none."""

    def as_me(self, fn):
        real = d._ids
        d._ids = lambda: (ME, {ME})
        try:
            return fn()
        finally:
            d._ids = real

    def test_G6_6_the_own_read_says_other_accounts_agents_are_hidden_not_zero(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        self.mount("rw,hidepid=invisible")
        a = self.as_me(self.read)
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertIsNone(a.value["counts"]["other_accounts"])
        self.assertEqual(a.value["others_view"]["view"], "hidden")
        self.assertEqual(a.value["counts"]["running"], 1)  # the person's own sessions stand

    def test_G6_6_a_census_count_of_other_accounts_is_not_taken_where_they_are_hidden(self):
        self.copy()
        self.mount("rw,hidepid=2")
        a = self.as_me(self.read)
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertIn("Tardigrade", a.value["answered_by"])
        self.assertIsNone(a.value["counts"]["other_accounts"])
        self.assertEqual(a.value["others_view"]["view"], "hidden")

    def test_G6_6_a_refused_status_is_counted_as_not_read_and_an_ended_one_is_not_counted(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        self.proc(30, "claude", OTHER)
        self.proc(31, "claude", OTHER)
        self.proc(32, "claude", OTHER)
        os.unlink(os.path.join(self.root, "proc/32/status"))  # it ended between the list and the read
        refuse = os.path.join(self.root, "proc/31/status")
        d.open = lambda path, mode="r", *a, **k: _raise(PermissionError(13, "refused")) if path == refuse \
            else open(path, "rb", *a, **k) if mode == "rb" else open(path, mode, *a, encoding=k.pop("encoding"), **k)
        try:
            a = self.as_me(self.read)
        finally:
            del d.open
        self.assertEqual(a.kind, d.VALUE, a.why)
        self.assertEqual(a.value["counts"]["other_accounts"], 1)
        self.assertEqual((a.value["others_view"]["view"], a.value["others_view"]["unread"]), ("open", 1))

    def test_G6_6_the_words_for_hidden_and_not_read_carry_no_zero_and_no_none(self):
        self.proc(20, "claude", ME)
        self.session_file(20)
        for opts, words in (("rw,hidepid=invisible", "other accounts' agents are hidden on this computer"),
                            ("rw,hidepid=9", "other accounts' agents could not be read")):
            with self.subTest(opts=opts):
                self.mount(opts)
                snap = Views.snap(self, self.as_me(self.read).value)
                for size in ("compact", "full"):
                    text = "\n".join(d.draw(snap, size, 200, T0 + 5))
                    self.assertIn(words, text, size)
                    line = [x for x in text.split("\n") if words in x][0]
                    self.assertNotRegex(line, r"\b0\b|\bnone\b|\bno other\b", line)


def _raise(e):
    raise e


OPENED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event == "open" and isinstance(args[0], str):
        OPENED.append(args[0])


sys.addaudithook(_hook)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
