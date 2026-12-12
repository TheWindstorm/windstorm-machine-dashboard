"""G5.2: jobs on a schedule, each by its schedule and its program's name; the line is dropped at the read."""
import json
import os
import stat
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
marks.whole_file(marks.unix_only("jobs on a timer are read from crontab, through a POSIX shell stand-in, and "
                                  "systemd timers; on Windows they come from the Task Scheduler",
                                  "crontab and systemd timers",
                                  windows_twin="test_G15_1_this_accounts_tasks_by_name_schedule_and_program_the_systems_"
                                               "shown_anothers_counted"))

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

ME = os.getuid()
MARK = "PLANTED-JOB-LINE-7Q3"
T0 = 1_800_000_000.0

CRONTAB = f"""SHELL=/bin/sh
PATH=/usr/sbin:/usr/bin
17 *\t* * *\troot\tcd / && run-parts --report /etc/cron.hourly
25 6\t* * *\troot\ttest -x /usr/sbin/anacron || {{ cd / && run-parts --report /etc/cron.daily; }}
"""
CRON_D = f"""# a comment that names {MARK}
TOKEN={MARK}
30 7-23 * * *   root	[ -x /etc/init.d/anacron ] && if [ ! -d /run/systemd/system ]; then /usr/sbin/invoke-rc.d anacron start >/dev/null; fi
30 3 * * 0 root test -e /run/systemd/system || SERVICE_MODE=1 /usr/lib/e2fsprogs/e2scrub_all_cron --key {MARK}
5-55/10 * * * * root command -v debian-sa1 > /dev/null && debian-sa1 1 1
17 4 * * * root /usr/bin/flock -n /run/x.lock /usr/local/bin/nightly --token={MARK}
@reboot me nice -n 19 /home/me/bin/warm.sh {MARK}
*/5 * * * * postgres /usr/lib/postgresql/bin/vacuum {MARK}
0 1 * * * someone /bin/backup {MARK}
this line {MARK} is neither a job nor a setting
now and then mon tue root /bin/x {MARK}
"""
MY_TAB = f"""# m h dom mon dow command
API_KEY={MARK}
0 3 * * * cd /srv/app && git pull -q https://user:{MARK}@example.invalid/r.git && make
*/10 * * * * timeout 600 /usr/bin/python3 /home/me/poll.py --password {MARK}
@daily "/home/me/my tools/sync.sh" {MARK}
"""


class Jobs(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.state = tempfile.mkdtemp()
        self.bin = tempfile.mkdtemp()
        self.calls = os.path.join(self.bin, "calls.log")
        self.put("/etc/passwd", f"root:x:0:0::/root:/bin/sh\nme:x:{ME}:{ME}::/home/me:/bin/sh\n")

    def put(self, path, text):
        full = os.path.join(self.root, path.lstrip("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
        return full

    def crontab(self, body):
        """A crontab of the test's own, in the test's own folder: it logs each call and answers as told."""
        with open(os.path.join(self.bin, "tab.txt"), "w", encoding="utf-8") as f:
            f.write(MY_TAB)
        p = os.path.join(self.bin, "crontab")
        with open(p, "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\necho "$*" >> "{self.calls}"\n{body}\n')
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)

    def plant_all(self):
        self.put("/etc/crontab", CRONTAB)
        self.put("/etc/cron.d/planted", CRON_D)
        self.put("/etc/cron.d/.placeholder", "")
        self.put("/etc/cron.daily/logrotate", f"#!/bin/sh\n/usr/sbin/logrotate --secret {MARK}\n")
        self.put("/etc/cron.daily/.placeholder", "")
        self.put("/lib/systemd/system/fstrim.timer", "[Timer]\nOnCalendar=weekly\nPersistent=true\n")
        self.put("/lib/systemd/system/fstrim.service", f"[Service]\nExecStart=/sbin/fstrim --listed-in {MARK}\n")
        wants = self.put("/etc/systemd/system/timers.target.wants/.keep", "")
        marks.link("/lib/systemd/system/fstrim.timer", os.path.join(os.path.dirname(wants), "fstrim.timer"))
        u = "/home/me/.config/systemd/user"
        self.put(f"{u}/note.timer", "[Timer]\nOnCalendar=*-*-* 06:00:00 America/New_York\nUnit=note-run.service\n")
        self.put(f"{u}/note-run.service", f"[Service]\nExecStart=-/home/me/bin/note.sh --to {MARK}\n")
        self.put(f"{u}/poll.timer", "[Timer]\nOnBootSec=2min\nOnUnitActiveSec=5min\n")
        self.put(f"{u}/poll.service", f"[Service]\nEnvironment=KEY={MARK}\nExecStart=/usr/bin/python3 -I /x.py {MARK}\n")
        self.put(f"{u}/odd.timer", f"[Timer]\nOnCalendar=$(echo {MARK})\n")
        self.put(f"{u}/odd.service", "[Service]\nExecStart=/bin/true\n")
        os.makedirs(os.path.join(self.root, f"{u.lstrip('/')}/timers.target.wants"))
        for n in ("note.timer", "poll.timer", "odd.timer", "gone.timer"):
            marks.link(f"{u}/{n}", os.path.join(self.root, f"{u.lstrip('/')}/timers.target.wants/{n}"))
        self.crontab(f'cat "{self.bin}/tab.txt"')

    def test_G5_2_a_jobs_line_is_dropped_at_the_read(self):
        self.plant_all()
        a = d.read_jobs(self.root, ME, self.state, T0, path=self.bin)
        v = a.value
        self.assertEqual(sorted(((r["from"], r["schedule"], r["program"], r.get("why")) for r in v["mine"]), key=str), [
            ("cron", "@reboot", "warm.sh", None),
            ("timer", "*-*-* 06:00:00 America/New_York", "note.sh", None),
            ("timer", "2min after boot; every 5min", "python3", None),
            ("timer", None, "true", "its schedule could not be read"),
            ("timer", None, None, "its unit file is not found"),
            ("your crontab", "*/10 * * * *", "python3", None),
            ("your crontab", "0 3 * * *", "git", None),
            ("your crontab", "@daily", "sync.sh", None)])
        self.assertEqual(sorted((r["schedule"], r["program"]) for r in v["system"]), [
            ("17 * * * *", "run-parts"), ("17 4 * * *", "nightly"), ("25 6 * * *", "run-parts"),
            ("30 3 * * 0", "e2scrub_all_cron"), ("30 7-23 * * *", "invoke-rc.d"), ("5-55/10 * * * *", "debian-sa1"),
            ("daily", "logrotate"), ("weekly", "fstrim")])
        self.assertEqual((v["others"], v["lines_not_read"]), (2, 2))  # another account's jobs: a count only
        self.assertEqual(a.why, "")
        with open(os.path.join(self.state, "jobs.json"), encoding="utf-8") as f:
            kept = f.read()
        for text in (json.dumps(a.as_dict()), kept):
            self.assertNotIn(MARK, text)
            for word in ("--", "https", "/srv", "/home/me", "API_KEY", "TOKEN", "Environment"):
                self.assertNotIn(word, text)

    def test_G5_2_the_collector_puts_jobs_in_burning_now_and_no_line_anywhere(self):
        self.plant_all()
        self.put("/proc/uptime", "50.0 1.0\n")
        folder = os.path.join(self.state, "s")
        self.assertEqual(d.collect(self.root, folder, now=T0, path=self.bin), "written")
        with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
            jobs = json.load(f)["panels"]["burning"]["jobs"]
        self.assertEqual((jobs["answer"], len(jobs["value"]["mine"]), jobs["at"]), (d.VALUE, 8, T0))
        for n in os.listdir(folder):
            with open(os.path.join(folder, n), encoding="utf-8") as f:
                self.assertNotIn(MARK, f.read(), n)

    def test_G5_2_a_program_is_named_past_tests_wrappers_and_assignments(self):
        cases = {
            "test -x /usr/sbin/anacron || { cd / && run-parts --report /etc/cron.daily; }": ("run-parts", 4),
            "nice -n 19 /x/y.sh --a": ("y.sh", 1),
            "ionice -c3 nice -n 10 rsync -a x y": ("rsync", 1),
            "/usr/bin/flock -n /run/l.lock /usr/local/bin/job a": ("job", 1),
            "env A=1 B=2 /opt/run.sh": ("run.sh", 1),
            "cd /srv && ./go.sh > /dev/null 2>&1": ("go.sh", 2),
            "(cd /x; make)": ("make", 2),
            ". /etc/x.env && /usr/local/bin/probe": ("probe", 2),
            '"/path with/space.sh" a': ("space.sh", 1),
            "$(cat /secret) --x": (None, 1),
            "cd /x": (None, 1),
        }
        for line, want in cases.items():
            self.assertEqual(d._program_of(line), want, line)

    def test_G5_2_jobs_are_read_at_most_once_a_minute(self):
        self.plant_all()
        for t in (T0, T0 + 30, T0 + 59):
            a = d.read_jobs(self.root, ME, self.state, t, path=self.bin)
            self.assertEqual(a.at, T0)  # inside the minute: the saved read, with the time it was made
            if t == T0:
                self.put("/etc/cron.d/later", "0 4 * * * root /usr/bin/later\n")
        self.assertNotIn("later", [r["program"] for r in a.value["system"]])
        a = d.read_jobs(self.root, ME, self.state, T0 + 60, path=self.bin)
        self.assertIn("later", [r["program"] for r in a.value["system"]])

    def test_G5_2_your_crontab_is_asked_at_most_hourly_and_shown_with_the_time_it_was_read(self):
        self.plant_all()
        for t in (T0, T0 + 60, T0 + 120, T0 + 3540, T0 + 3599):  # the jobs are read again each minute; the table not
            a = d.read_jobs(self.root, ME, self.state, t, path=self.bin)
            self.assertEqual(a.value["crontab_at"], T0, t)
            self.assertEqual(len([r for r in a.value["mine"] if r["from"] == "your crontab"]), 3, t)
        with open(self.calls, encoding="utf-8") as f:
            self.assertEqual(f.read().split("\n"), ["-l", ""])  # one listing in the hour, with the fixed argument only
        snap = {"format": d.FORMAT, "at": T0 + 3599, "panels": {"burning": {"jobs": a.as_dict()}}}
        self.assertIn(f"your crontab read {d._read_at(d.clock_words(T0, T0 + 3599))}",  # G10.23: a clock time, not an age
                      "\n".join(d.draw(snap, "compact", 200, now=T0 + 3599)))
        b = d.read_jobs(self.root, ME, self.state, T0 + 3600, path=self.bin)
        self.assertEqual(b.value["crontab_at"], T0 + 3600)
        with open(self.calls, encoding="utf-8") as f:
            self.assertEqual(f.read().split("\n"), ["-l", "-l", ""])

    def test_G5_2_a_crontab_that_fails_is_said_by_its_kind_only(self):
        self.crontab(f'echo "0 1 * * * /bin/x --pw {MARK}: bad minute" >&2; exit 2')
        a = d.read_jobs(self.root, ME, path=self.bin)
        self.assertEqual(a.why, "your crontab could not be read (crontab exit 2)")
        self.assertNotIn(MARK, json.dumps(a.as_dict()))
        self.crontab('echo "no crontab for me" >&2; exit 1')  # none is no job, not a failure
        self.assertEqual((d.read_jobs(self.root, ME, path=self.bin).why), "")
        self.assertEqual(d.read_jobs(self.root, ME, path="").why, "no crontab program on this machine")

    def test_G5_2_a_timer_link_is_never_followed_to_the_machine(self):
        outside = os.path.join(tempfile.mkdtemp(), "real.timer")
        with open(outside, "w", encoding="utf-8") as f:
            f.write(f"[Timer]\nOnCalendar={MARK}\n")
        wants = os.path.join(self.root, "etc/systemd/system/timers.target.wants")
        os.makedirs(wants)
        marks.link(outside, os.path.join(wants, "real.timer"))  # its target is outside the planted root
        v = d.read_jobs(self.root, ME, path="").value
        self.assertEqual(v["system"], [{"schedule": None, "program": None, "from": "timer",
                                        "why": "its unit file is not found"}])
        self.assertNotIn(MARK, json.dumps(v))

    def test_G5_2_nothing_planted_is_no_job_at_all(self):
        v = d.read_jobs(tempfile.mkdtemp(), ME, path="").value
        self.assertEqual(v, {"mine": [], "system": [], "others": 0, "crontab_said": "no crontab program on this machine"})


class NeverReadWhereNotRead(unittest.TestCase):
    """G5.11 (row D62): no view says "read" of a read that did not answer, and no count stands alone where a part of it
    could not be read. Every size and the page, on planted roots with a crontab of the test's own."""
    HARNESS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "page_harness.js")
    setUp, put, crontab = Jobs.setUp, Jobs.put, Jobs.crontab

    def views(self, a, now):
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": now, "panels": {"burning": {"jobs": a.as_dict()}}}
        out = {size: "\n".join(d.draw(snap, size, 200, now=now)) for size in ("line", "compact", "full")}
        import shutil
        import subprocess
        if shutil.which("node"):  # the page's own script, run as the page test runs it
            with open(os.path.join(os.path.dirname(self.HARNESS), "..", "..", "page", "index.html"),
            encoding="utf-8") as f:
                html = f.read()
            folder = tempfile.mkdtemp()
            script, path = os.path.join(folder, "page.js"), os.path.join(folder, "snap.json")
            with open(script, "w", encoding="utf-8") as f:
                f.write(html.split("<script>", 1)[1].split("</script>", 1)[0])
            with open(path, "w", encoding="utf-8") as f:
                json.dump(d.served_snapshot(snap), f)
            r = subprocess.run(["node", self.HARNESS, script, json.dumps(["ok"]), path], capture_output=True,
                               text=True, encoding="utf-8",
                               timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 0, r.stderr)
            out["page"] = "\n".join(json.loads(r.stdout)["texts"])
        return out

    def test_G5_11_a_crontab_that_did_not_answer_is_never_said_read(self):
        cases = {"no crontab program": ("", None),
                 "refused": ('echo "crontab: your account is not allowed" >&2; exit 1', 1),
                 "failed": (f'echo "0 1 * * * /bin/x {MARK}: bad minute" >&2; exit 2', 2)}
        for name, (body, code) in cases.items():
            with self.subTest(name):
                self.setUp()
                if body:
                    self.crontab(body)
                a = d.read_jobs(self.root, ME, self.state, T0, path=self.bin if body else "")
                for t in (T0 + 12, T0 + 72):  # and a minute on, the failed ask kept for the hour like any other (D39)
                    if t > T0:
                        a = d.read_jobs(self.root, ME, self.state, t, path=self.bin if body else "")
                    seen = self.views(a, t)
                    for where, text in seen.items():
                        self.assertNotIn("crontab read", text, (where, t))
                        self.assertNotRegex(text, r"Crontab\s+read", (where, t))
                        self.assertNotIn(MARK, text, (where, t))
                        if code is not None:  # where the table did not answer, no count stands as whole
                            self.assertNotIn("none of yours or the system's", text, (where, t))
                        if code is None:
                            if where in ("full", "page"):
                                self.assertIn("no crontab program on this machine", text, (where, t))
                        elif where != "line":
                            self.assertIn("your crontab could not be read", text, (where, t))
                            if where in ("full", "page"):
                                self.assertIn(f"your crontab could not be read (crontab exit {code})", text, (where, t))
                            if where == "compact":
                                jobs = next(x for x in text.split("\n") if x.startswith("Jobs"))
                                self.assertIn("of yours", jobs)
                                self.assertIn("your crontab could not be read", jobs)  # beside the count, never apart
                if body:
                    with open(self.calls, encoding="utf-8") as f:
                        self.assertEqual(f.read().split("\n"), ["-l", ""], name)  # asked once in the hour (D39)

    def test_G5_11_a_system_file_and_lines_that_could_not_be_read_are_said(self):
        self.crontab('echo "no crontab for me" >&2; exit 1')  # none: read, and nothing in it
        self.put("/etc/crontab", "0 5 * * * root /usr/bin/ok\nthis is no cron line\n")
        os.makedirs(os.path.join(self.root, "etc/cron.d/broken"))  # a cron.d name that is no file: could not be read
        a = d.read_jobs(self.root, ME, self.state, T0, path=self.bin)
        seen = self.views(a, T0 + 12)
        for where in ("full", "page"):
            if where in seen:
                self.assertIn("/etc/cron.d/broken could not be read", seen[where], where)
                self.assertIn("1 cron line could not be read", seen[where], where)
        jobs = next(x for x in seen["compact"].split("\n") if x.startswith("Jobs"))
        self.assertIn("part could not be read", jobs)
        self.assertIn(f"your crontab read {d._read_at(d.clock_words(T0, T0 + 12))}", seen["compact"])  # "none" was read


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
