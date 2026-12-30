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
   checkout, the temporary folder and Python's libraries; and the machine's own tables: /proc and /sys on Unix; on
   every system a ctypes load of any library but kernel32 and advapi32 by their bare names (WINDOWS_OWN_LIBRARIES),
   by any other name, by a path or by no name; a function of those two that is not the tool's own token, owner and
   folder work (WINDOWS_OWN_WORK, at its lookup); and the registry. Each is stopped at that call (MachineReached)
   and counted. ctypes is imported here before the hook goes in, so its own start (on Unix it loads Python's own
   process by no name, on Windows it looks up kernel32's GetLastError) is done before anything is watched.
   A test may bring its own stand-in, in a temporary folder of its own.

4. The count fails the test in its own result, also when the test swallowed the error; and check(), called by each
   test file's tearDownModule, fails the run on any count from 2 or 3.

What this cannot see: a read that only stats a path (os.stat, os.path.exists: Python raises no audit event for it),
and what a child does by itself; parts 1 and 2 are for that. Windows' own system folders (the Windows folder,
ProgramData, other people's profiles) are not fenced as /proc and /sys are: the tool reads none of them today, and a
fence for them is left for later.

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
    "lsof", "virsh", "tardigrade", "mount", "top", "ps",
    # Windows' own: its scheduler, services, registry, processes, network and permissions, and its shells
    "schtasks", "sc", "reg", "tasklist", "taskkill", "netsh", "wmic", "powershell", "pwsh", "winget", "choco",
    "runas", "icacls", "takeown", "bcdedit", "shutdown"})
# Windows (G15.1, G15.2): an ALLOW list. A ctypes load of kernel32 or advapi32, by its bare name, is the only one
# allowed; any other load, by any name, by a path or by no name, is refused at the load. Of those two, the functions
# that are the tool's own work alone (this process's token, a file's owner, a handle's end) are allowed; every other
# one is refused at its lookup. The tool's layer looks each function up at its first use, so a test that only checks
# a folder never touches a read of the machine. WINDOWS_TABLES names, for the words, the libraries the tool's layer
# reads the machine by; each is refused as any library off the allow list is.
WINDOWS_TABLES = frozenset({"userenv", "ntdll", "iphlpapi", "ole32", "oleaut32", "pdh", "psapi", "powrprof",
                            "wtsapi32", "netapi32", "taskschd", "setupapi", "wbemuuid", "secur32", "dxgi"})
WINDOWS_OWN_LIBRARIES = frozenset({"kernel32", "advapi32"})
WINDOWS_OWN_WORK = frozenset({"GetCurrentProcess", "CloseHandle", "LocalFree", "OpenProcessToken",
                              "GetTokenInformation", "ConvertSidToStringSidW", "GetNamedSecurityInfoW",
                              # D88: the job that holds a started helper's tree, ends it at the limit and at the
                              # tool's own end; it reads nothing of the machine
                              "CreateJobObjectW", "SetInformationJobObject", "AssignProcessToJobObject",
                              "TerminateJobObject",
                              # tests/test_win_uninstall.py lets go of two rights in the token of a child of
                              # its own; it reads nothing of the machine
                              "AdjustTokenPrivileges"})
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
    "python": "D116: the tool starts it only on Windows, for the uninstall's line, with the band's read; the tests plant "
              "its answer, or a stand-in in a folder of their own",
}
ROOT = os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REAL_HOME = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir if pwd is not None
                             else os.environ.get("USERPROFILE") or os.path.expanduser("~"))
_ASKED_OFF = os.environ.pop("DASHBOARD_GUARD_OFF", None) == "1"


def _planted_run() -> bool:
    """The gate test's planted file, run by itself: the main script lies in a temporary folder, outside the checkout."""
    main = os.path.realpath(sys.argv[0]) if sys.argv and sys.argv[0] else ""
    tmp = os.path.realpath(tempfile.gettempdir())
    return main.startswith(tmp + os.sep) and not main.startswith(ROOT + os.sep) and \
        os.path.basename(main) == "test_planted.py"


OFF = _ASKED_OFF and _planted_run()


class MachineReached(RuntimeError):
    pass


if os.name == "nt":
    # Windows keeps TEMP inside the person's profile, so a folder made there sits inside the real home: the suite's own
    # folder goes under DASHBOARD_TEST_ROOT (a sitting's) or RUNNER_TEMP (a hosted runner's), outside the profile, and
    # TEMP, TMP and tempfile's own folder point inside it. Without such a folder the guard says so and the file runs
    # nothing.
    def _within(p, top):
        p, top = os.path.normcase(os.path.realpath(p)), os.path.normcase(top)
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
    roots = {ROOT, os.path.realpath(tempfile.gettempdir()), os.path.realpath(sys.prefix),
             os.path.realpath(sys.base_prefix), os.path.realpath(sys.exec_prefix)}
    try:
        roots.add(os.path.realpath(site.getusersitepackages()))
    except Exception:
        pass
    for p in sys.path:  # Python's own libraries; never the home itself
        if p and os.path.isabs(p):
            roots.add(os.path.realpath(p))
    roots.discard(REAL_HOME)
    return tuple(sorted(roots))


ALLOWED = _allowed_roots()
reached = []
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


unittest.TestCase.run = _named_run


def _where():
    return os.environ.get("DASHBOARD_GUARD_TEST") or "outside a test"


def _in_home(p, entry=False):
    """The real home's path a call reaches, or None. `entry`: the call acts on the entry itself and never follows it
    (os.remove, os.rmdir): it is judged by the folder it stands in, so a link or a junction taken away is never
    crossed (on Windows crossing one a standard account made is refused, WinError 448)."""
    if isinstance(p, bytes):
        p = os.fsdecode(p)
    if not isinstance(p, str) or not p:
        return None
    p = p if os.path.isabs(p) else os.path.join(os.getcwd(), p)
    if entry:
        head, tail = os.path.split(p.rstrip("/" + os.sep))
        # a last part that is no name (.., .) leads where the folder before it leads
        p = os.path.join(os.path.realpath(head), tail) if tail not in ("", os.curdir, os.pardir) else os.path.realpath(p)
    else:
        p = os.path.realpath(p)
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
    """A program's name as FORBIDDEN holds it: on Windows without .exe, .cmd, .bat or .com, in any case."""
    if isinstance(first, (list, tuple)):
        first = first[0] if first else ""
    if isinstance(first, bytes):
        first = os.fsdecode(first)
    name = os.path.basename(str(first or "").split()[0]) if str(first or "").split() else ""
    if os.name == "nt":
        name = name.lower()
        stem, ext = os.path.splitext(name)
        name = stem if ext in (".exe", ".cmd", ".bat", ".com") else name
    return name


def _library(name):
    """A library's name as WINDOWS_TABLES holds it: its file's name, in lower case, without .dll."""
    if isinstance(name, bytes):
        name = os.fsdecode(name)
    if not isinstance(name, str):
        return ""
    name = os.path.basename(name).lower()
    return name[:-4] if name.endswith(".dll") else name


def _own_root(windows, base):
    """G14.3: the folder a program of the suite's own may be found under. On Windows it is the suite's own root (base:
    DASHBOARD_TEST_ROOT or RUNNER_TEMP), which every guard in a tree of processes shares, as each makes its own temp
    folder under it: a child's guard lets through a stand-in its parent made. Elsewhere it is the temporary folder,
    which holds every guard's folders."""
    return os.path.realpath(base) if windows else os.path.realpath(tempfile.gettempdir())


def _in(path, top):
    p, top = os.path.normcase(path), os.path.normcase(top)
    return p.startswith(top + os.sep)


def _own_permission(exe, argv, own, tool=None):
    """The one start of icacls that is let through (the uninstall's tests on Windows itself, G13.3): Windows' own, by its full path
    given as the program, on one path inside the suite's own root, to deny a list's or an owner's read, to take that
    deny back, or to give the path to another owner. Any other word on the line, a wildcard, a second path, another
    program of that name or a path outside the root is refused as before."""
    import re
    import subprocess
    tool = tool or os.path.join(os.environ.get("SystemRoot") or os.sep, "System32", "icacls.exe")
    line = argv if isinstance(argv, str) else subprocess.list2cmdline([os.fsdecode(x) for x in argv or ()])
    m = re.fullmatch(r'("[^"]+"|[^"\s]+) ("[^"*?]+"|[^"*?\s]+) (?:/deny(?: \*S-[0-9-]+:\((?:RD|RC)\))+|/remove:d(?: \*S-[0-9-]+)+|'
                     r'/setowner \*S-[0-9-]+)', line)
    if not m or not exe:
        return False
    program, path = m[1].strip('"'), m[2].strip('"')  # a part with a space stands in quotes: two paths are never read as one
    return os.path.normcase(os.fsdecode(exe)) == os.path.normcase(tool) == os.path.normcase(program) and \
        os.path.isabs(path) and _in(os.path.realpath(path), own)


def _child(exe, argv, env, own=None):
    """What is wrong with starting this child, or None. own: the suite's own root (_own_root), by default this
    process's."""
    own = _own_root(os.name == "nt", globals().get("_BASE", "")) if own is None else own
    name = _name(exe) or _name(argv if isinstance(argv, (list, tuple)) else str(argv or ""))
    env = os.environ if env is None else env
    def get(k):
        v = env.get(k) if k in env else (env.get(k.encode()) if isinstance(env, dict) else None)
        return os.fsdecode(v) if isinstance(v, bytes) else v
    p = get("PATH")
    if name in FORBIDDEN and not (name == "icacls" and os.name == "nt" and _own_permission(exe, argv, own)):
        first = exe or (argv[0] if isinstance(argv, (list, tuple)) and argv else str(argv or "").split()[0])
        first = os.fsdecode(first) if isinstance(first, bytes) else str(first)
        found = first if os.sep in first else shutil.which(first, path=p if p is not None else os.defpath)
        found = os.path.realpath(found) if found else None
        if not found or not _in(found, own) or _in(found, os.path.realpath(BIN)):
            return f"ran {name}"
    home = get("HOME")
    if not home:
        return f"started {name or 'a child'} with no HOME"
    if os.path.realpath(home) == REAL_HOME:
        return f"started {name or 'a child'} with this account's real home as HOME"
    if p is not None and BIN not in p.split(os.pathsep):
        return f"started {name or 'a child'} with a PATH that leaves out the stand-ins ({p})"
    if p is not None:  # G14.3, a child's own path is watched too: nothing of this machine's own before the stand-ins
        ahead = [x for x in p.split(os.pathsep)[:p.split(os.pathsep).index(BIN)]
                 if not (x and _in(os.path.realpath(x), own))]
        if ahead:
            return (f"started {name or 'a child'} with a PATH that puts {', '.join(x or '(the current folder)' for x in ahead)} "
                    "before the stand-ins, so a child of it finds this machine's own programs first")
    return None


def _hook(event, args):
    global _busy
    if _busy:
        return
    what = None
    _busy = True
    try:
        if event == "subprocess.Popen":  # (executable, args, cwd, env)
            what = _child(args[0], args[1], args[3] if len(args) > 3 else None)
        elif event in ("os.posix_spawn", "os.exec"):  # (path, argv, env)
            what = _child(args[0], args[1], args[2] if len(args) > 2 else None)
        elif event == "os.system":
            what = _child(None, str(args[0]), None)
        elif event == "ctypes.dlopen":  # (name): an allow list, the two by their bare names alone
            name = args[0] if args else None
            name = os.fsdecode(name) if isinstance(name, bytes) else name
            lib = _library(name)
            if not isinstance(name, str):
                what = "loaded this process by no name, its own symbols"
            elif any(c in name for c in "/\\:"):
                what = f"loaded {lib} by a path"
            elif lib not in WINDOWS_OWN_LIBRARIES:
                what = f"loaded {lib}, " + ("a library that reads this machine" if lib in WINDOWS_TABLES
                                            else "a library on no allowed list")
        elif event == "ctypes.dlsym":  # (library, function name)
            lib = _library(getattr(args[0], "_name", "")) if args else ""
            fn = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            if lib in WINDOWS_TABLES or (lib in WINDOWS_OWN_LIBRARIES and fn not in WINDOWS_OWN_WORK):
                what = f"looked up {lib}'s {fn}, a read of this machine"
        elif event.startswith("winreg."):
            what = f"{event} of this machine's registry"
        elif event in ("open", "os.listdir", "os.scandir", "os.mkdir", "os.remove", "os.rmdir", "os.rename",
                       "os.replace", "os.chmod", "os.chown", "os.symlink", "os.link", "shutil.rmtree", "os.truncate",
                       "os.utime"):
            p = _in_home(args[0], entry=event in ("os.remove", "os.rmdir")) if args else None
            if p:
                what = f"{event} in this account's real home: {p}"
            else:
                p = _in_machine(args[0]) if args else None
                if p:
                    what = f"{event} of this machine's own tables: {p}"
    except Exception as e:  # the guard's own fault is counted too, never read as "nothing reached"
        what = f"the guard could not read {event}: {e!r}"
    finally:
        _busy = False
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
    if seen() and not OFF:
        raise AssertionError("tests reached this machine instead of a stand-in (G14.3):\n" + "\n".join(seen()))


if not OFF:
    try:  # ctypes' own start, before the hook: on Unix it loads Python's own process, on Windows it looks up GetLastError
        import ctypes  # noqa: F401
    except ImportError:  # a Python built without ctypes loads no library by it
        pass
    sys.addaudithook(_hook)
