"""A program of a test's own (G1.7, G3.9): one Python script, the same on every system, started the way the tool
starts a helper, by its name on the PATH it is handed. On Unix a sh launcher of that name runs it; on Windows a .cmd
of that name does (shutil.which takes a .cmd by PATHEXT). Each start writes one JSON line to the test's log: the
program's name, its arguments, and whether its input was closed (read alone: a closed input reads empty at once).
Then it runs the test's own Python body, which may use argv, sys and time; it answers by writing bytes, so what it
says is what the test planted, on every system (the maintainer's ruling of 2026-12-04: one stand-in, not two)."""
import json
import os
import stat
import sys


def program(folder, name, body, log):
    script = os.path.join(folder, name + "-standin.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write("import json, sys, time\n"
                "argv = sys.argv[1:]\n"
                "closed = sys.stdin is None or sys.stdin.read() == ''\n"
                f"with open({log!r}, 'a', encoding='utf-8') as f:\n"
                f"    f.write(json.dumps({{'name': {name!r}, 'argv': argv, 'stdin_closed': closed}}) + '\\n')\n"
                "def say(data):\n"
                "    sys.stdout.buffer.write(data if isinstance(data, bytes) else data.encode('utf-8'))\n"
                "    sys.stdout.flush()\n"
                + body + "\n")
    if os.name == "nt":
        with open(os.path.join(folder, name + ".cmd"), "w", encoding="utf-8", newline="\r\n") as f:
            f.write(f'@"{sys.executable}" -I "{script}" %*\n')
    else:
        p = os.path.join(folder, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n')
        os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)


def calls(log):
    """Every start the log holds, in order."""
    try:
        with open(log, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []
