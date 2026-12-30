"""Windows' own Python (outside WSL), run by it, never by the suite (its name is not test_*). From 0.2.0 the tool reads
Windows (D75): the stop of 0.1.x (G13.4, D73: every command but --version said it does not read Windows and ended 8) is
lifted. Every command is started as a person would start it, in order, in one home of the check's own making whose
LOCALAPPDATA is a folder of that home: each must end with its own exit code, write nothing to stderr, never say the old
words or python3 (the Store's stand-in there; G15.6), and make nothing but the state folder, and only in its place;
the uninstall takes the folder away. With LOCALAPPDATA unset, collect must stop with the tool's words and exit 3, making nothing (G15.2). Every
command is typed in a folder that holds a program of each name the tool looks for (nvidia-smi, python), and none of them
may run (G15.10). nvidia-smi is looked for only where Windows lists an NVIDIA card, so collect, show, page and
uninstall are run twice more, STEERED: that list planted with one such card, and Windows' own setting against the
current folder off, then on. The page is ended once its link is written: what it draws is held by its own tests. It prints the Python's version and file in its
first line, then one line for each step, and ends 0 only when every step held.

A hosted Windows image is not a person's laptop: this shows the tool on Windows' own Python, never what a person's
Windows shows (the sighting on a real Windows is its own, before the release)."""
import http.client
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import standin  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "scripts", "dashboard.py")
NAME = "windstorm-machine-dashboard"
# the words of 0.1.x's stop, said nowhere from 0.2.0 (the maintainer's ruling of 2026-12-11)
OLD_WORDS = ("does not read a Windows machine yet", "not on Windows yet", "not yet on Windows",
             "On Windows only --version answers", "reading Windows comes in v0.2.0")
# (the command, its exit code, what the home holds after it: "none", "folder" or "gone")
STEPS = ((["--version"], 0, "none"), (["collect", "--if-made"], 5, "none"), (["collect"], 0, "folder"),
         (["collect", "--now"], 0, "folder"), (["show"], 0, "folder"), (["show", "--full"], 0, "folder"),
         (["show", "--line"], 0, "folder"), ([], 2, "folder"), (["no-such-command"], 2, "folder"),
         (["uninstall"], 0, "gone"))


def made(home):
    return sorted(os.path.relpath(os.path.join(w, n), home) for w, ds, fs in os.walk(home) for n in ds + fs)


def local_of(home):
    return os.path.join(home, "AppData", "Local")


# the four commands that look for a program, run with the planted card, each in a new state folder so that it reads the
# machine itself; None is the page, still up and answering when it was ended
GONE = (["uninstall"], 0, "gone")
PLANTED = ((["show"], 0, "folder"), GONE, (["page"], None, "folder"), GONE, (["collect"], 0, "folder"), GONE)
CARD = ("import os, sys; tool = sys.argv[1]; sys.path.insert(0, os.path.dirname(tool)); import dashboard as d; "
        "d.win_adapters = lambda: d.Answer(d.VALUE, [{'name': 'planted', 'vendor_id': 0x10DE, 'luid': '0x0_0x1', "
        "'dedicated': 1 << 30}]); [s.reconfigure(encoding='utf-8', errors='replace') for s in (sys.stdout, sys.stderr)]; "
        "sys.argv = [tool] + sys.argv[2:]; sys.exit(d.main(sys.argv))")
SETTING = "NoDefaultCurrentDirectoryInExePath"  # G15.10: Claude Code sets it for what it starts; a plain terminal has none
LOOKED_FOR = ("nvidia-smi", "python")


def typed_in():
    """The folder the commands are typed in: a program of each name the tool looks for lies there, and says so if run."""
    folder = tempfile.mkdtemp()
    log = os.path.join(folder, "ran.log")
    for name in LOOKED_FOR:
        standin.program(folder, name, "", log)
    return folder, log


def answers(link):
    for _ in range(50):  # the link's file is written whole, a moment before the page listens
        try:
            with open(link, encoding="utf-8") as f:
                at = json.load(f)
            c = http.client.HTTPConnection("127.0.0.1", at["port"], timeout=60)
            try:
                c.request("GET", f"/{at['key']}/snapshot.json")
                r = c.getresponse()
                return r.status == 200 and "panels" in json.loads(r.read().decode("utf-8"))
            finally:
                c.close()
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            time.sleep(0.2)
    return False


def page(home, where, setting):
    """The page's program, started in that folder, asked once for its data as the browser asks (that is when it reads the
    machine), and ended by its own PID. Its key is never printed."""
    link = os.path.join(local_of(home), NAME, "page.json")
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        p = subprocess.Popen([sys.executable, "-I", "-c", CARD, TOOL, "page"], cwd=where, env=env_of(home, setting),
                             stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        end = time.monotonic() + 30
        while p.poll() is None and time.monotonic() < end and not os.path.exists(link):
            time.sleep(0.2)
        up = p.poll() is None and answers(link)
        if p.poll() is None:
            p.kill()
        code = p.wait(timeout=10)
        out.seek(0), err.seek(0)
        said = out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace")
    if os.path.exists(link):
        os.remove(link)  # a page ended from outside keeps its link; here it would hold the uninstall
    return subprocess.CompletedProcess(p.args, None if up else code, *said)


def env_of(home, setting, local=True):
    env = dict(os.environ, HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
               LOCALAPPDATA=local_of(home))
    if not local:
        env.pop("LOCALAPPDATA")
    for k in [k for k in env if k.upper() == SETTING.upper()]:
        env.pop(k)
    if setting:
        env[SETTING] = "1"
    for k in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        env.pop(k, None)
    return env


def run(args, home, where, setting=False, local=True, planted=False):
    if args == ["page"]:
        return page(home, where, setting)
    return subprocess.run([sys.executable, "-I"] + (["-c", CARD] if planted else []) + [TOOL] + args, capture_output=True, text=True, encoding="utf-8",
                          cwd=where, env=env_of(home, setting, local), timeout=120, stdin=subprocess.DEVNULL)


def check(args, want, holds, out, home):
    """The faults of one step, in plain words; none is an empty list."""
    said = out.stdout.strip().splitlines()
    faults = []
    if out.returncode != want:
        faults.append(f"exit {out.returncode}, not {want}")
    if out.stderr:
        faults.append(f"stderr has {len(out.stderr.splitlines())} line(s): {out.stderr.strip().splitlines()[-1][:160]}")
    faults += [f"the old words {old!r}" for old in OLD_WORDS if old in out.stdout + out.stderr]
    if "python3" in out.stdout:  # G15.6: on Windows python3 is the Store's stand-in; what the tool hands on says python
        faults.append("a line says python3")
    if args == ["--version"] and not (said and said[0].startswith(f"{NAME} ")):
        faults.append(f"--version's first line {said[:1]}")
    folder = os.path.join("AppData", "Local", NAME)
    there = made(home)
    others = [p for p in there if p not in (os.path.join("AppData"), os.path.join("AppData", "Local"))
              and not (p == folder or p.startswith(folder + os.sep))]
    if others:
        faults.append(f"made outside its folder {others[:5]}")
    has = folder in there
    if holds == "folder" and not has:
        faults.append("no state folder after it")
    if holds in ("none", "gone") and has:
        faults.append(f"the state folder is there after it ({'nothing to be made' if holds == 'none' else 'not taken away'})")
    return faults


def ran_here(log):
    """The programs of the typed-in folder that ran, as faults, each once; the log is emptied."""
    names = sorted({c["name"] for c in standin.calls(log)})
    if os.path.exists(log):
        os.remove(log)
    return [f"{n} of the folder it was typed in was started" for n in names]


def main():
    print(f"Python {platform.python_version()} ({sys.executable}) on {platform.system()} {platform.release()}, "
          f"os.name {os.name}")
    if os.name != "nt":
        print("not Windows' own Python: this check is for Windows only")
        return 2
    failed, steps = 0, 0
    where, log = typed_in()
    try:
        for todo, planted, setting in ((STEPS, False, False), (PLANTED, True, False), (PLANTED, True, True)):
            home = tempfile.mkdtemp()
            print(f"typed in a folder that holds {' and '.join(LOOKED_FOR)}; {SETTING} {'1' if setting else 'not set'}"
                  + ("; STEERED: one NVIDIA card planted" if planted else "") + ":")
            try:
                os.makedirs(local_of(home))
                for args, want, holds in todo:
                    faults = check(args, want, holds, run(args, home, where, setting, planted=planted), home)
                    faults += ran_here(log)
                    print(f"{' '.join(args) or '(no command)'}: " + ("held" if not faults else "FAULT: " + "; ".join(faults)))
                    failed, steps = failed + bool(faults), steps + 1
            finally:
                shutil.rmtree(home, ignore_errors=True)
        home = tempfile.mkdtemp()
        try:
            out = run(["collect"], home, where, local=False)
            faults = check(["collect"], 3, "none", out, home) + ran_here(log)
            if "LOCALAPPDATA" not in out.stdout:
                faults.append("the words do not name LOCALAPPDATA")
            print("collect with LOCALAPPDATA unset: " + ("held" if not faults else "FAULT: " + "; ".join(faults)))
            failed, steps = failed + bool(faults), steps + 1
        finally:
            shutil.rmtree(home, ignore_errors=True)
    finally:
        shutil.rmtree(where, ignore_errors=True)
    print(f"windows_real: {steps} steps, {failed} with a fault")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
