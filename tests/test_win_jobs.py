"""G15.1 (D75), slice two: jobs on a schedule on Windows. A scheduled task is named as a job is on Linux and a Mac
(G5.2, G5.10): by its schedule and the program in its action, never the action's arguments (the maintainer's ruling
of 2026-12-04). A task's definition is Windows' own XML of it; of it only the task's name, its triggers and the last
part of each program's path are kept, and every other element (the arguments, the folder it starts in, a component's
data, the description, the author) is dropped in the function that parsed it. A task that is turned off, or that has
no trigger, is no job on a schedule. A definition that does not parse is named by the error's class, never a byte."""
import errno
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402
from test_state_windows import ME, Msvcrt  # noqa: E402
from test_win_processes import World  # noqa: E402
import windows_state_real as real_check  # noqa: E402  the Windows job's own check, held here to the tool's answers

MARK = "MARK-of-an-argument-5c1e"
NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"


def task(triggers, actions, enabled=True, uri="\\Planted\\Backup", principal="<UserId>S-1-5-21-1-2-3-1001</UserId>"):
    """One definition as Windows writes it; every element a careless reader could keep carries the mark."""
    return (f'<?xml version="1.0" encoding="UTF-16"?>\n<Task version="1.4" xmlns="{NS}">'
            f"<RegistrationInfo><Author>{MARK}</Author><Description>{MARK}</Description><URI>{uri}</URI>"
            f"</RegistrationInfo><Triggers>{triggers}</Triggers>"
            f'<Principals><Principal id="Author">{principal}<RunLevel>LeastPrivilege</RunLevel></Principal>'
            f"</Principals><Settings><Enabled>{'true' if enabled else 'false'}</Enabled></Settings>"
            f'<Actions Context="Author">{actions}</Actions></Task>').encode("utf-16")


def exe(command, args=MARK):
    return (f"<Exec><Command>{command}</Command><Arguments>--token {args}</Arguments>"
            f"<WorkingDirectory>C:\\Users\\x\\{MARK}</WorkingDirectory></Exec>")


HOURLY = ("<TimeTrigger><Repetition><Interval>PT1H</Interval></Repetition>"
          "<StartBoundary>2026-01-01T03:15:00</StartBoundary><Enabled>true</Enabled></TimeTrigger>")
DAILY = ("<CalendarTrigger><StartBoundary>2026-01-01T03:15:00</StartBoundary>"
         "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>")
WEEKLY = ("<CalendarTrigger><StartBoundary>2026-01-01T09:00:00</StartBoundary><ScheduleByWeek><WeeksInterval>1"
          "</WeeksInterval><DaysOfWeek><Monday /></DaysOfWeek></ScheduleByWeek></CalendarTrigger>")
ONCE = "<TimeTrigger><StartBoundary>2026-01-01T03:15:00</StartBoundary></TimeTrigger>"
LOGON, BOOT = "<LogonTrigger><Enabled>true</Enabled></LogonTrigger>", "<BootTrigger />"
EVENT = f"<EventTrigger><Subscription>{MARK}</Subscription></EventTrigger>"
COM = f"<ComHandler><ClassId>{{0}}</ClassId><Data>{MARK}</Data></ComHandler>"


class Definition(unittest.TestCase):
    def test_G15_1_a_scheduled_task_is_named_by_the_program_in_its_action_never_its_arguments(self):
        job = d._task_job(task(DAILY, exe("C:\\Program Files\\Planted\\backup.exe")))
        self.assertEqual(job, {"schedule": "daily at 03:15", "program": "backup.exe", "label": "\\Planted\\Backup",
                               "as": "S-1-5-21-1-2-3-1001"})
        for command, program in (('"C:\\Program Files\\Planted\\sync.cmd"', "sync.cmd"),
                                 ("%windir%\\system32\\cleanmgr.exe", "cleanmgr.exe"), ("node", "node"),
                                 ("C:/Tools/tick.ps1", "tick.ps1")):
            self.assertEqual(d._task_job(task(HOURLY, exe(command)))["program"], program, command)
        self.assertNotIn(MARK, repr(d._task_job(task(EVENT + HOURLY, exe("a.exe") + COM))))

    def test_G15_1_a_tasks_schedule_is_said_by_each_trigger_in_words(self):
        said = {t: d._task_job(task(t, exe("a.exe")))["schedule"] for t in (HOURLY, DAILY, WEEKLY, ONCE, LOGON, BOOT,
                                                                              EVENT)}
        self.assertEqual(list(said.values()), ["every 1h 0m", "daily at 03:15", "weekly at 09:00", "once",
                                               "at sign-in", "at start-up", "on an event"])
        self.assertEqual(d._task_job(task(HOURLY + LOGON, exe("a.exe")))["schedule"], "every 1h 0m; at sign-in")
        self.assertEqual(d._task_job(task(
            "<TimeTrigger><Repetition><Interval>P1DT2H30M</Interval></Repetition></TimeTrigger>", exe("a.exe")))
            ["schedule"], "every 1d 2h")

    def test_G15_1_a_task_turned_off_or_with_no_trigger_is_no_job_on_a_schedule(self):
        self.assertIsNone(d._task_job(task(DAILY, exe("a.exe"), enabled=False)))
        self.assertIsNone(d._task_job(task("", exe("a.exe"))))

    def test_G15_1_a_component_action_is_no_program_and_a_tasks_steps_are_counted(self):
        self.assertEqual(d._task_job(task(DAILY, COM))["program"], None)
        self.assertEqual(d._task_job(task(DAILY, COM))["why"], "starts a Windows component, not a program")
        two = d._task_job(task(DAILY, exe("a.exe") + exe("b.exe") + COM))
        self.assertEqual((two["program"], two["steps"]), ("a.exe", 3))  # as a Linux line says its steps
        self.assertEqual(d._task_job(task(DAILY, exe("C:\\x\\")))["program"], None)  # a path with no program in it

    def test_G15_1_a_definition_that_does_not_parse_or_names_an_entity_is_refused_by_its_class(self):
        with self.assertRaises(Exception) as bad:
            d._task_job(f"<Task>{MARK}".encode("utf-16"))
        self.assertNotIn(MARK, str(bad.exception) + type(bad.exception).__name__)
        bomb = ('<?xml version="1.0"?><!DOCTYPE t [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
                f'<Task xmlns="{NS}"><Triggers>{DAILY}</Triggers><Actions>{exe("a.exe")}</Actions></Task>').encode()
        with self.assertRaises(ValueError):
            d._task_job(bomb)
        with self.assertRaises(ValueError):
            d._task_job(b"x" * (d.READ_CAP + 1))


def who(sid):
    return f"<UserId>{sid}</UserId>"


OTHER = "S-1-5-21-1000-2000-3000-1002"
TASKS = [task(DAILY, exe("C:\\Users\\me\\backup.exe"), uri="\\Backup", principal=who(ME)),
         task(HOURLY, exe("%windir%\\system32\\cleanmgr.exe"), uri="\\Microsoft\\Clean", principal=who("S-1-5-18")),
         task(LOGON, COM, uri="\\Microsoft\\Sync", principal="<GroupId>S-1-5-32-545</GroupId>"),  # the Users group
         task(DAILY, exe("their.exe"), uri="\\Theirs", principal=who(OTHER)),
         task(WEEKLY, exe("their2.exe"), uri="\\Theirs2", principal=who(OTHER)),
         task(DAILY, exe("off.exe"), enabled=False, principal=who(OTHER)),    # turned off: no job, not counted
         PermissionError(errno.EACCES, "Access is denied"),                   # a definition this account may not read
         f"<Task>{MARK}".encode("utf-16"),                                    # one that does not parse
         task(DAILY, exe("nobody.exe"), principal="")]                       # one that names no account


class Tasks(World):
    def __init__(self, tasks=None, **over):
        super().__init__(**over)
        self.__dict__["tasks"] = TASKS if tasks is None else tasks

    def __getattribute__(self, name):
        if name == "tasks":
            return object.__getattribute__(self, "__dict__")["tasks"]
        return super().__getattribute__(name)

    def task_definitions(self):
        if isinstance(self.tasks, BaseException):
            raise self.tasks
        return list(self.tasks)


class Whose(unittest.TestCase):
    def read(self, world, now=1_800_000_000.0):
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world):
            return d.win_jobs(None, now)

    def test_G15_1_this_accounts_tasks_by_name_schedule_and_program_the_systems_shown_anothers_counted(self):
        a = self.read(Tasks())
        self.assertEqual(a.kind, d.VALUE)
        v = a.value
        self.assertEqual(v["mine"], [{"schedule": "daily at 03:15", "program": "backup.exe", "label": "\\Backup",
                                      "from": "your scheduled tasks"}])
        self.assertEqual(v["system"], [
            {"schedule": "every 1h 0m", "program": "cleanmgr.exe", "label": "\\Microsoft\\Clean",
             "from": "scheduled tasks"},
            {"schedule": "at sign-in", "program": None, "label": "\\Microsoft\\Sync", "from": "scheduled tasks",
             "why": "starts a Windows component, not a program"}])
        self.assertEqual(v["others"], 2)  # another account's, counted and nothing else of them kept

    def test_G15_1_a_task_whose_account_could_not_be_read_is_counted_apart(self):
        v = self.read(Tasks()).value
        self.assertEqual(v["tasks_unread"], 3)  # refused, not parsed, no account named: never another's, never none
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": 1_800_000_000.0,
                "panels": {"burning": {"jobs": self.read(Tasks()).as_dict()}}}
        for size in ("compact", "full"):
            self.assertIn("3 scheduled tasks whose account could not be read",
                          "\n".join(d.draw(snap, size, 240, now=1_800_000_000.0)), size)
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "page", "index.html"),
                  encoding="utf-8") as f:
            page = f.read()
        self.assertIn("v.tasks_unread", page[page.index('answer(b, "jobs"'):][:1200])

    def test_G15_1_no_argument_and_no_account_leaves_the_read(self):
        world = Tasks()
        a = self.read(world)
        said = json.dumps(a.as_dict())
        for kept in (MARK, OTHER, ME, "S-1-5-18", "their.exe", "Theirs"):
            self.assertNotIn(kept, said, kept)
        self.assertEqual(set(world.asked), {"token", "task_definitions"})

    def test_G15_1_the_windows_jobs_own_check_reads_the_task_parts(self):
        v = self.read(Tasks()).value
        self.assertTrue(real_check.jobs_said(v).endswith(
            f"; {v['others']} of other accounts; {v['tasks_unread']} whose account could not be read"))

    def test_G15_1_a_list_of_tasks_that_cannot_be_read_is_said_never_no_tasks(self):
        a = self.read(Tasks(tasks=PermissionError(errno.EACCES, "x")))
        self.assertEqual(a.kind, d.UNREADABLE)
        self.assertEqual(self.read(Tasks(tasks=[])).value,
                         {"mine": [], "system": [], "others": 0, "tasks_unread": 0})  # no crontab on Windows: nothing said of one


class Layer(unittest.TestCase):
    def test_G15_1_the_task_scheduler_is_asked_through_its_read_calls_alone(self):
        """The layer reads the tasks from the Task Scheduler's own interface, the one a standard account is answered
        by (seen on a Windows 11 laptop, 2026-12-04: its definition folder cannot be listed by that account), and
        through a table of its read calls by name: no call that runs, stops, makes, changes or removes a task is in
        it, and none is named anywhere in the layer."""
        with open(d.__file__, encoding="utf-8") as f:
            src = f.read()
        start = src.index("\nclass _Win:")
        layer = src[start:re.compile(r"\n(?:def |class )").search(src, start + 1).start()]
        self.assertIn("def task_definitions", layer)
        self.assertEqual(set(d._TASK_CALLS), {"Release", "Connect", "GetFolder", "GetFolders", "GetTasks",
                                              "get_Count", "get_Item", "get_Xml"})
        for bad in ("RunEx", ".Run(", '"Run"', "Stop", "NewTask", "RegisterTask", "DeleteTask", "DeleteFolder",
                    "CreateFolder", "put_Enabled", "SetSecurityDescriptor", "schtasks"):
            self.assertNotIn(bad, layer, bad)
        calls = re.findall(r"(?<!def )_vcall\(\s*[^,]+,\s*([^,)]+)", layer)  # each call, never its def
        self.assertTrue(calls)
        self.assertTrue(all(re.fullmatch(r'"\w+"', x) and x.strip('"') in d._TASK_CALLS for x in calls), calls)


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top, True)
        self.local = os.path.join(self.top, "AppData", "Local")
        os.makedirs(self.local)
        self.folder = os.path.join(self.local, d.NAME)

    def test_G15_1_another_accounts_task_is_a_count_and_nothing_of_it_reaches_the_snapshot(self):
        """Another account's task is counted, and of its definition nothing but what the count needs is kept: its
        name, its program, its arguments, its description and its account are in no file the tool writes (the
        maintainer's ruling of 2026-12-04)."""
        theirs = task(DAILY, exe(f"C:\\Users\\them\\{MARK}.exe"), uri=f"\\{MARK}-their-task", principal=who(OTHER))
        world = Tasks(tasks=[theirs, TASKS[0]])

        def no_uid():
            raise AttributeError("module 'os' has no attribute 'getuid'")
        with mock.patch.object(d, "IS_WINDOWS", True), mock.patch.object(d, "WIN", world), \
                mock.patch.object(d, "_msvcrt", lambda: Msvcrt()), mock.patch("os.getuid", no_uid, create=True), \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": self.local}):
            self.assertEqual(d.collect(root=self.top, folder=self.folder, now=1_800_000_000.0, path=""), "written")
        with open(os.path.join(self.folder, "snapshot.json"), encoding="utf-8") as f:
            jobs = json.load(f)["panels"]["burning"]["jobs"]
        self.assertEqual((jobs["answer"], jobs["value"]["others"], len(jobs["value"]["mine"])), (d.VALUE, 1, 1))
        for name in sorted(os.listdir(self.folder)):
            path = os.path.join(self.folder, name)
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    body = f.read()
                for kept in (MARK, OTHER, "their-task"):
                    self.assertNotIn(kept.encode("utf-8"), body, (name, kept))


if __name__ == "__main__":
    import finish
    finish.main()
