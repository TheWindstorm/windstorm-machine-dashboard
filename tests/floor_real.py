"""G13.1, the CI leg: the tool's commands under a REAL Python older than the floor (the workflow names 3.8.18). Run by
that Python only, never by the suite (its name is not test_*): each command ends with exit 7, says the words and makes
nothing in a made home. Kept to Python 3.8's own library and grammar."""
import os
import shutil
import subprocess
import sys
import tempfile

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "dashboard.py")
WORDS = ("Windstorm Machine Dashboard runs on Python 3.9 or newer, on Linux and macOS (not yet on Windows).",
         "The Python running it is %s (%s)." % (".".join(str(x) for x in sys.version_info[:3]), sys.executable),
         "Nothing was made or changed.",
         "Next: nothing to do now; the dashboard stays off here until python3 on this machine is 3.9 or newer. "
         "The system's own python3 is never to be replaced for it.")


def main():
    if sys.version_info[:2] >= (3, 9):
        print("NOT GREEN: floor_real.py is for a Python below 3.9; this is " + sys.version.split()[0])
        return 1
    bad = []
    commands = (["collect"], ["collect", "--now"], ["show"], ["show", "full"], ["page"], ["uninstall"], ["--version"], [])
    for args in commands:
        home = tempfile.mkdtemp()
        out = subprocess.run([sys.executable, "-I", TOOL] + args, env={"HOME": home, "PATH": "/usr/bin:/bin"},
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                             universal_newlines=True, encoding="utf-8", timeout=60)
        made = [os.path.join(w, n) for w, ds, fs in os.walk(home) for n in ds + fs]
        missing = [w for w in WORDS if w not in out.stdout]
        if out.returncode != 7 or missing or out.stderr or made:
            bad.append("%s: exit %s, missing %s, stderr %r, made %s" % (args, out.returncode, missing, out.stderr[:200], made))
        shutil.rmtree(home)
    for b in bad:
        print("NOT GREEN: " + b)
    if bad:
        return 1
    print("floor_real: Python %s; %d commands, each exit 7 with the words, nothing made"
          % (sys.version.split()[0], len(commands)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
