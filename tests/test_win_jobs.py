"""G15.1 (D75), slice two: jobs on a schedule on Windows. A scheduled task is named as a job is on Linux and a Mac
(G5.2, G5.10): by its schedule and the program in its action, never the action's arguments (the maintainer's ruling
of 2026-12-04). A task's definition is Windows' own XML of it; of it only the task's name, its triggers and the last
part of each program's path are kept, and every other element (the arguments, the folder it starts in, a component's
data, the description, the author) is dropped in the function that parsed it. A task that is turned off, or that has
no trigger, is no job on a schedule. A definition that does not parse is named by the error's class, never a byte."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import dashboard as d  # noqa: E402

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


if __name__ == "__main__":
    import finish
    finish.main()
