"""Windows' own Python (outside WSL), run by it, never by the suite (its name is not test_*). From 0.2.0 the tool reads
Windows (D75): the stop of 0.1.x (G13.4, D73: every command but --version said it does not read Windows and ended 8) is
lifted. Every command is started as a person would start it, in order, in one home of the check's own making whose
LOCALAPPDATA is a folder of that home: each must end with its own exit code, write nothing to stderr, never say the old
words or python3 (the Store's stand-in there; G15.6), and make nothing but the state folder, and only in its place;
the uninstall takes the folder away. With LOCALAPPDATA unset, collect must stop with the tool's words and exit 3, making nothing (G15.2). The page is not
started here: it serves until it is ended, and its own tests hold it. It prints the Python's version and file in its
first line, then one line for each step, and ends 0 only when every step held.

A hosted Windows image is not a person's laptop: this shows the tool on Windows' own Python, never what a person's
Windows shows (the sighting on a real Windows is its own, before the release)."""
import os
import platform
import shutil
import subprocess
import sys
import tempfile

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


def run(args, home, local=True):
    env = dict(os.environ, HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
               LOCALAPPDATA=local_of(home))
    if not local:
        env.pop("LOCALAPPDATA")
    for k in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        env.pop(k, None)
    return subprocess.run([sys.executable, "-I", TOOL] + args, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=120, stdin=subprocess.DEVNULL)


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


def main():
    print(f"Python {platform.python_version()} ({sys.executable}) on {platform.system()} {platform.release()}, "
          f"os.name {os.name}")
    if os.name != "nt":
        print("not Windows' own Python: this check is for Windows only")
        return 2
    failed = 0
    home = tempfile.mkdtemp()
    try:
        os.makedirs(local_of(home))
        for args, want, holds in STEPS:
            faults = check(args, want, holds, run(args, home), home)
            print(f"{' '.join(args) or '(no command)'}: " + ("held" if not faults else "FAULT: " + "; ".join(faults)))
            failed += bool(faults)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    home = tempfile.mkdtemp()
    try:
        out = run(["collect"], home, local=False)
        faults = check(["collect"], 3, "none", out, home)
        if "LOCALAPPDATA" not in out.stdout:
            faults.append("the words do not name LOCALAPPDATA")
        print("collect with LOCALAPPDATA unset: " + ("held" if not faults else "FAULT: " + "; ".join(faults)))
        failed += bool(faults)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    print(f"windows_real: {len(STEPS) + 1} steps, {failed} with a fault")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
