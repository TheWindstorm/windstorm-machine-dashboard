"""G13.4 on a real Windows: run by Windows' own Python (outside WSL), never by the suite (its name is not test_*).
Every command of the tool is started as a person would start it, with a home of the check's own making. Every
command that reads this machine must say, in the tool's own words, that this version does not read a Windows machine, end
with exit 8, and make nothing in that home. --version must answer with the tool's name and version, a question for help
with the commands and those same words, and a word that is no command must be named, with exit 2 (G13.7); each makes
nothing. It prints the Python's version and file in its first line, then one line for each command, and ends 0 only when every command held.

A hosted Windows image is not a person's laptop: this shows the tool's own words on Windows' own Python, never what a
person's Windows shows (the sighting on a real Windows is its own, before the release)."""
import os
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "scripts", "dashboard.py")
COMMANDS = (["collect"], ["collect", "--now"], ["collect", "--if-made"], ["show"], ["show", "--full"], ["page"],
            ["uninstall"], [])
ANSWERED = {"no-such-command": (2, '"no-such-command" is not a command of this version; nothing was read or changed.'),  # G13.7
            "--help": (0, "windstorm-machine-dashboard ")}
FIRST = " does not read a Windows machine yet."
LINES = ("On Windows only --version answers; under WSL the dashboard runs as on Linux.",
         "Nothing was read, made or changed.")


def made(home):
    return sorted(os.path.relpath(os.path.join(w, n), home) for w, ds, fs in os.walk(home) for n in ds + fs)


def run(args, home):
    env = dict(os.environ, HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
               LOCALAPPDATA=os.path.join(home, "AppData", "Local"))
    for k in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        env.pop(k, None)
    return subprocess.run([sys.executable, "-I", TOOL] + args, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=60,
                          stdin=subprocess.DEVNULL)


def check(args, out, home):
    """The faults found for one command, in plain words; none is an empty list."""
    said = out.stdout.strip().splitlines()
    if args == ["--version"]:
        ok = out.returncode == 0 and len(said) >= 1 and said[0].startswith("windstorm-machine-dashboard ")
        return ([] if ok else [f"--version: exit {out.returncode}, first line {said[:1]}"]) + \
            ([f"--version made {made(home)}"] if made(home) else []) + \
            ([f"--version wrote to stderr ({len(out.stderr)} characters)"] if out.stderr else [])
    if args and args[0] in ANSWERED:
        code, first = ANSWERED[args[0]]
        ok = out.returncode == code and said and said[0].startswith(first) and "The commands:" in said and not out.stderr \
            and (code != 0 or all(line in said for line in LINES))  # help says too that they do not run there yet
        return ([] if ok else [f"exit {out.returncode}, not {code}; first line {said[:1]}; stderr {len(out.stderr)} characters"]) + \
            ([f"made {made(home)[:5]}"] if made(home) else [])
    faults = []
    if out.returncode != 8:
        faults.append(f"exit {out.returncode}, not 8")
    if out.stderr:
        faults.append(f"stderr has {len(out.stderr.splitlines())} line(s): {out.stderr.strip().splitlines()[-1][:160]}")
    if not said or not (said[0].startswith("Windstorm Machine Dashboard ") and said[0].endswith(FIRST)):
        faults.append(f"first line {said[:1]}")
    faults += [f"no line {line!r}" for line in LINES if line not in said]
    if not said or not said[-1].startswith("Next: "):
        faults.append("the last line is not the next step")
    if made(home):
        faults.append(f"made {made(home)[:5]}")
    return faults


def main():
    print(f"Python {platform.python_version()} ({sys.executable}) on {platform.system()} {platform.release()}, "
          f"os.name {os.name}")
    if os.name != "nt":
        print("not Windows' own Python: this check is for Windows only")
        return 2
    failed = 0
    every = COMMANDS + tuple([w] for w in ANSWERED) + (["--version"],)
    for args in every:
        home = tempfile.mkdtemp()
        try:
            out = run(args, home)
            faults = check(args, out, home)
        finally:
            shutil.rmtree(home, ignore_errors=True)
        name = " ".join(args) or "(no command)"
        print(f"{name}: " + ("held" if not faults else "FAULT: " + "; ".join(faults)))
        failed += bool(faults)
    print(f"windows_real: {len(every)} commands, {failed} with a fault")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
