"""A test that passes here and fails on a stock runner leans on this machine (G14.3).

Every test file imports this module before anything else. At import, for the whole test process and every child it
starts:

1. A temporary home, before anything imports the tool. HOME is a fresh temporary folder (the tool's own folders,
   which it puts under "~", land there); XDG_CONFIG_HOME, XDG_DATA_HOME, XDG_CACHE_HOME and XDG_STATE_HOME are put
   under it; GIT_CONFIG_GLOBAL is an empty file there and GIT_CONFIG_NOSYSTEM=1 (git older than 2.32 does not know
   GIT_CONFIG_GLOBAL; the home is the base); this account's lines to its session (XDG_RUNTIME_DIR,
   DBUS_SESSION_BUS_ADDRESS, TMUX, TMUX_PANE) and to GitHub (GH_TOKEN, GITHUB_TOKEN, GH_CONFIG_DIR) are taken out. A
   child inherits all of it.
2. Loud stand-ins, first on PATH, for every name in FORBIDDEN: each exits 97 and writes one line into a file in the
   temporary folder, so a bash child that starts sudo is counted though this hook is not in it.
3. A Python audit hook in this process: starting a FORBIDDEN name found outside a temporary folder, or this
   module's own stand-in; starting a child whose environment names this account's real home as HOME, or no HOME,
   or a PATH that leaves out the stand-ins or puts anything but a temporary folder before them (a child of that
   child would find this machine's own claude, tmux, sudo or gh first); and opening, listing or changing anything in the real home outside the
   checkout, the temporary folder and Python's libraries. Each is stopped at that call (MachineReached) and counted.
   A test may bring its own stand-in, in a temporary folder of its own.

4. The count fails the test in its own result, also when the test swallowed the error; and check(), called by each
   test file's tearDownModule, fails the run on any count from 2 or 3.

What this cannot see: a read that only stats a path (os.stat, os.path.exists: Python raises no audit event for it),
and what a child does by itself; parts 1 and 2 are for that.

Left off FORBIDDEN, with why: LEFT_OFF below, one reason per name; a test holds every program the tool and its
hooks list to one of the two.

The guard has no switch (G14.3). DASHBOARD_GUARD_OFF=1 is honoured only in the gate test's planted run: a test
file run by itself from a temporary folder outside this checkout, the one the gate test writes. There it takes the
hook and the count out (the home and stand-ins stay, so nothing real runs). In the suite's own run it is never
honoured: it is taken out of the environment and fails the run with a line that says so.
"""
import atexit
import contextlib
import os
try:
    import pwd
except ImportError:  # Windows: no account table; the person's home is their profile folder (the maintainer's ruling of 2026-12-03)
    pwd = None
import shutil
import site
import sys
import tempfile
import unittest

FORBIDDEN = frozenset({
    # admin rights
    "sudo", "su", "pkexec", "doas",
    # services, timers, sessions, the init system (Linux and macOS)
    "systemctl", "journalctl", "loginctl", "systemd-run", "systemd-inhibit", "launchctl", "pmset", "diskutil",
    # packages
    "dpkg", "dpkg-query", "apt", "apt-get", "rpm", "dnf", "yum", "zypper", "snap", "brew",
    # scheduling
    "crontab", "at", "atq", "atrm", "batch",
    # users and groups
    "useradd", "userdel", "usermod", "groupadd", "groupdel", "passwd",
    # this account's logins and sessions
    "gh", "docker", "podman", "tmux", "claude",
    # this machine's hardware and its other programs' answers: a test hands the tool a stand-in instead
    "nvidia-smi", "sensors", "smartctl", "nvme", "ioreg", "system_profiler", "powermetrics", "macmon", "fastfetch",
    "lsof", "virsh", "tardigrade", "mount", "top", "ps"})
_FILES = "a file tool: acts only on the path a test hands it, and the default home is the temporary one"
_READS = "reads only"
_ON_PURPOSE = "the tests run it on purpose, inside the temporary home"
LEFT_OFF = {
    **{n: _FILES for n in ("install", "cp", "rm", "rmdir", "chmod", "chown", "tee", "tar", "mktemp", "find", "mkdir",
                           "realpath", "dirname")},
    **{n: "the hook tests use it on processes they started" for n in ("kill", "pgrep", "sleep", "setsid")},
    **{n: _READS for n in ("cat", "stat", "id", "test", "sha256sum", "systemd-detect-virt", "sysctl", "sw_vers",
                           "netstat", "date", "awk", "seq", "df", "tail", "tr", "vm_stat",
                           "iostat")},
    **{n: _ON_PURPOSE for n in ("bash", "env", "python3", "git", "node")},
}
def _at_import(name, p):
    """As the guard starts, a path it cannot follow (realpath raises: Windows' error 448 behind a link) stops the file
    before any test, in one named line: never a traceback, never green."""
    try:
        return os.path.realpath(p)
    except OSError as e:
        sys.exit(f"machine_guard: could not read where {name} leads ({type(e).__name__} "
                 f"{getattr(e, 'winerror', None) or e.errno}): nothing ran")


ROOT = _at_import("the checkout", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REAL_HOME = _at_import("this account's home", pwd.getpwuid(os.getuid()).pw_dir if pwd is not None
                             else os.environ.get("USERPROFILE") or os.path.expanduser("~"))
_ASKED_OFF = os.environ.pop("DASHBOARD_GUARD_OFF", None) == "1"


def _planted_run() -> bool:
    """The gate test's planted file, run by itself: the main script lies in a temporary folder, outside the checkout."""
    main = _at_import("the file run", sys.argv[0]) if sys.argv and sys.argv[0] else ""
    tmp = _at_import("the temporary folder", tempfile.gettempdir())
    return main.startswith(tmp + os.sep) and not main.startswith(ROOT + os.sep) and \
        os.path.basename(main) == "test_planted.py"


OFF = _ASKED_OFF and _planted_run()


class MachineReached(RuntimeError):
    pass


class NotFollowed(MachineReached):
    """The guard could not read where a path leads (realpath raised: Windows' error 448 behind a link a test made, say),
    so it cannot say whether the real home was reached: the operation is stopped all the same, and the test is counted
    not run here, never a pass and never a reach (_named_run)."""


class _Unfollowed(Exception):
    def __init__(self, path, err):
        super().__init__(path, err)
        self.path, self.err = path, err


def _follow(p):
    try:
        return os.path.realpath(p)
    except OSError as e:
        raise _Unfollowed(p, e) from None


if os.name == "nt":
    # Windows keeps TEMP inside the person's profile, so a folder made there sits inside the real home: the suite's own
    # folder goes under DASHBOARD_TEST_ROOT (a sitting's) or RUNNER_TEMP (a hosted runner's), outside the profile, and
    # TEMP, TMP and tempfile's own folder point inside it. Without such a folder the guard says so and the file runs
    # nothing.
    def _within(p, top):
        p, top = os.path.normcase(_at_import("the suite's own folder", p)), os.path.normcase(top)
        return p == top or p.startswith(top + os.sep)
    _BASE = os.environ.get("DASHBOARD_TEST_ROOT") or os.environ.get("RUNNER_TEMP") or ""  # as tests/run_all.py
    if not _BASE or _within(_BASE, REAL_HOME):
        sys.exit("machine_guard: on Windows the suite's own folder must be outside the real home, and TEMP is inside it "
                 "here; set DASHBOARD_TEST_ROOT to a folder outside the profile")
    _TMP = tempfile.mkdtemp(prefix="dashboard-guard-", dir=_BASE)
    _TEMP = os.path.join(_TMP, "temp")
    os.makedirs(_TEMP)
    for _k in ("TEMP", "TMP", "TMPDIR"):
        os.environ[_k] = _TEMP
    tempfile.tempdir = _TEMP
else:
    _TMP = tempfile.mkdtemp(prefix="dashboard-guard-")
atexit.register(shutil.rmtree, _TMP, True)
BIN = os.path.join(_TMP, "bin")
LOG = os.path.join(_TMP, "reached.log")
os.makedirs(BIN)
for _name in FORBIDDEN:
    with open(os.path.join(BIN, _name), "w", encoding="utf-8") as _f:
        _f.write("#!/bin/sh\n"
                 f"printf '%s: ran %s %s (a child)\\n' \"${{DASHBOARD_GUARD_TEST:-outside a test}}\" \"{_name}\" \"$*\""
                 f" >> '{LOG}'\n"
                 f"echo 'machine_guard: {_name} is never run in a test (G14.3)' >&2\n"
                 "exit 97\n")
    os.chmod(os.path.join(BIN, _name), 0o755)
os.environ["PATH"] = BIN + os.pathsep + os.environ.get("PATH", os.defpath)

HOME = os.path.join(_TMP, "home")
os.makedirs(HOME)
os.environ["HOME"] = HOME
if os.name == "nt":  # Windows finds the home and the program-data folders by these names, not by HOME (the maintainer's ruling of 2026-12-03)
    os.environ["USERPROFILE"] = HOME
    for _k, _sub in (("APPDATA", os.path.join("AppData", "Roaming")), ("LOCALAPPDATA", os.path.join("AppData", "Local"))):
        os.environ[_k] = os.path.join(HOME, _sub)
        os.makedirs(os.environ[_k])
for _k, _sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                 ("XDG_CACHE_HOME", ".cache"), ("XDG_STATE_HOME", ".local/state")):
    os.environ[_k] = os.path.join(HOME, _sub)
    os.makedirs(os.environ[_k])
os.environ["GIT_CONFIG_GLOBAL"] = os.path.join(HOME, ".gitconfig")
open(os.environ["GIT_CONFIG_GLOBAL"], "w", encoding="utf-8").close()
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
for _k in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GH_CONFIG_DIR", "XDG_RUNTIME_DIR",
           "DBUS_SESSION_BUS_ADDRESS", "TMUX", "TMUX_PANE"):
    os.environ.pop(_k, None)


def path(rest: str) -> str:
    """A PATH for a test's child that names its own folders: the stand-ins stay first."""
    return BIN + os.pathsep + rest


def _allowed_roots():
    roots = {ROOT, _at_import("the temporary folder", tempfile.gettempdir()), _at_import("Python's folder", sys.prefix),
             _at_import("Python's folder", sys.base_prefix), _at_import("Python's folder", sys.exec_prefix)}
    try:
        roots.add(os.path.realpath(site.getusersitepackages()))
    except Exception:
        pass
    for p in sys.path:  # Python's own libraries; never the home itself
        if p and os.path.isabs(p):
            roots.add(_at_import("a folder of Python's path", p))
    roots.discard(REAL_HOME)
    return tuple(sorted(roots))


ALLOWED = _allowed_roots()
reached = []
not_read = []  # paths the guard could not follow, by test: each such test is counted not run here
if _ASKED_OFF and not OFF:
    reached.append("outside a test: DASHBOARD_GUARD_OFF=1 was set in the suite's own run; the guard has no switch (G14.3),"
                   " so it stays on and this run fails")
_sink = None  # expect() collects here instead
_busy = False

_run = unittest.TestCase.run


def _named_run(self, result=None):
    """A child's stand-in line names the test that started it; and the count fails the test in its own result (part
    4), also when the test swallowed the error."""
    os.environ["DASHBOARD_GUARD_TEST"] = self.id()
    try:
        return _run(self, result)
    finally:
        os.environ.pop("DASHBOARD_GUARD_TEST", None)
        new = [x for x in seen() if x.startswith(self.id() + ": ")]
        if new and not OFF and result is not None:
            try:
                raise AssertionError("this test reached this machine instead of a stand-in (G14.3):\n"
                                     + "\n".join(new))
            except AssertionError:
                result.addFailure(self, sys.exc_info())
        elif not OFF and result is not None:
            unread = [x[len(self.id()) + 2:] for x in not_read if x.startswith(self.id() + ": ")]
            if unread:  # its result cannot be judged: counted not run here, what it had set aside named
                aside = sum(1 for b in (result.errors, result.failures) for x in b if x[0] is self)
                for b in (result.errors, result.failures):
                    b[:] = [x for x in b if x[0] is not self]
                result.addSkip(self, "not run here: " + "; ".join(unread)
                               + (f" (its own result set aside: {aside} error(s) or failure(s))" if aside else ""))


unittest.TestCase.run = _named_run


def _where():
    return os.environ.get("DASHBOARD_GUARD_TEST") or "outside a test"


def _in_home(p):
    if isinstance(p, bytes):
        p = os.fsdecode(p)
    if not isinstance(p, str) or not p:
        return None
    p = _follow(p if os.path.isabs(p) else os.path.join(os.getcwd(), p))
    if p != REAL_HOME and not p.startswith(REAL_HOME + os.sep):
        return None
    if "__pycache__" in p or any(p == r or p.startswith(r + os.sep) for r in ALLOWED):
        return None
    return p


def _in_machine(p):
    """The machine's own tables (/proc, /sys): a test hands the tool a planted root instead. This process's own
    entries (/proc/self, /proc/<own pid>) are the interpreter's, not the machine's."""
    if isinstance(p, bytes):
        p = os.fsdecode(p)
    if not isinstance(p, str) or not p.startswith(("/proc", "/sys")):
        return None
    if p.startswith(("/proc/self/", "/proc/thread-self/")) or p in ("/proc/self", "/proc/thread-self") or \
            p.startswith(f"/proc/{os.getpid()}/"):
        return None
    return p if p in ("/proc", "/sys") or p.startswith(("/proc/", "/sys/")) else None


def _name(first):
    if isinstance(first, (list, tuple)):
        first = first[0] if first else ""
    if isinstance(first, bytes):
        first = os.fsdecode(first)
    return os.path.basename(str(first or "").split()[0]) if str(first or "").split() else ""


def _child(exe, argv, env):
    """What is wrong with starting this child, or None."""
    name = _name(exe) or _name(argv if isinstance(argv, (list, tuple)) else str(argv or ""))
    env = os.environ if env is None else env
    def get(k):
        v = env.get(k) if k in env else (env.get(k.encode()) if isinstance(env, dict) else None)
        return os.fsdecode(v) if isinstance(v, bytes) else v
    p = get("PATH")
    if name in FORBIDDEN:
        first = exe or (argv[0] if isinstance(argv, (list, tuple)) and argv else str(argv or "").split()[0])
        first = os.fsdecode(first) if isinstance(first, bytes) else str(first)
        found = first if os.sep in first else shutil.which(first, path=p if p is not None else os.defpath)
        found = _follow(found) if found else None
        tmp = _follow(tempfile.gettempdir())
        if not found or not found.startswith(tmp + os.sep) or found.startswith(_follow(BIN) + os.sep):
            return f"ran {name}"
    home = get("HOME")
    if not home:
        return f"started {name or 'a child'} with no HOME"
    if _follow(home) == REAL_HOME:
        return f"started {name or 'a child'} with this account's real home as HOME"
    if p is not None and BIN not in p.split(os.pathsep):
        return f"started {name or 'a child'} with a PATH that leaves out the stand-ins ({p})"
    if p is not None:  # G14.3, a child's own path is watched too: nothing of this machine's own before the stand-ins
        tmp = _follow(tempfile.gettempdir())
        ahead = [x for x in p.split(os.pathsep)[:p.split(os.pathsep).index(BIN)]
                 if not (x and _follow(x).startswith(tmp + os.sep))]
        if ahead:
            return (f"started {name or 'a child'} with a PATH that puts {', '.join(x or '(the current folder)' for x in ahead)} "
                    "before the stand-ins, so a child of it finds this machine's own programs first")
    return None


def _hook(event, args):
    global _busy
    if _busy:
        return
    what = unread = None
    _busy = True
    try:
        if event == "subprocess.Popen":  # (executable, args, cwd, env)
            what = _child(args[0], args[1], args[3] if len(args) > 3 else None)
        elif event in ("os.posix_spawn", "os.exec"):  # (path, argv, env)
            what = _child(args[0], args[1], args[2] if len(args) > 2 else None)
        elif event == "os.system":
            what = _child(None, str(args[0]), None)
        elif event in ("open", "os.listdir", "os.scandir", "os.mkdir", "os.remove", "os.rmdir", "os.rename",
                       "os.replace", "os.chmod", "os.chown", "os.symlink", "os.link", "shutil.rmtree", "os.truncate",
                       "os.utime"):
            p = _in_home(args[0]) if args else None
            if p:
                what = f"{event} in this account's real home: {p}"
            else:
                p = _in_machine(args[0]) if args else None
                if p:
                    what = f"{event} of this machine's own tables: {p}"
    except _Unfollowed as e:
        code = getattr(e.err, "winerror", None) or e.err.errno
        unread = (f"the guard could not read where {e.path} leads ({type(e.err).__name__} {code}), so it cannot say "
                  f"whether {event} reached this account's real home")
    except Exception as e:  # the guard's own fault is counted too, never read as "nothing reached"
        what = f"the guard could not read {event}: {e!r}"
    finally:
        _busy = False
    if unread:
        seen = f"{_where()}: {unread}"
        (not_read if _sink is None else _sink).append(seen)
        raise NotFollowed(seen)
    if what:
        seen = f"{_where()}: {what}"
        (reached if _sink is None else _sink).append(seen)
        raise MachineReached(seen)


@contextlib.contextmanager
def expect():
    """For the guard's own test: what the guard stops inside is collected here, not counted against the run."""
    global _sink
    old, _sink = _sink, []
    try:
        yield _sink
    finally:
        _sink = old


def seen() -> list:
    """Everything counted so far: this process's hook, then the stand-ins' lines from every child."""
    try:
        with open(LOG, encoding="utf-8") as f:
            children = f.read().splitlines()
    except FileNotFoundError:
        children = []
    return reached + children


def check():
    """Called by each test file's tearDownModule: fails on any test that reached this machine."""
    outside = [x for x in not_read if x.startswith("outside a test: ")]  # no test to count it against: it fails
    if (seen() or outside) and not OFF:
        raise AssertionError("tests reached this machine instead of a stand-in (G14.3):\n" + "\n".join(seen() + outside))


if not OFF:
    sys.addaudithook(_hook)
