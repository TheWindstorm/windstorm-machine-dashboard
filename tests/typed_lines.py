"""G14.15 on a real Windows: the README's typed lines, run as a person types them, in Windows PowerShell 5.1 and in
PowerShell 7, each from a home of its own whose path holds a space. Run by Windows' own Python in CI, never by the
suite (its name is not test_*).

Claude Code comes first, by its maker's own installer for Windows. Then, for each shell, a new home is made whose
name holds a space, every `claude plugin` line of the README's bash blocks is handed to that shell as its one command
(the shell reads the line as it reads a line a person typed), and the plugin is read back from `claude plugin list`
and from that home's own plugin folder. It prints one line for each line run, and ends 0 only when every line ended
0 in both shells, none asked for a login (this runner signs in nothing and reads no secret), and the plugin
is installed in each home. An installer that fails is said as the install failing, never as the README's lines.

What it shows: that the README's lines are lines both of Windows' shells take as typed, from a home holding a space.
What it does not show: the band or the pane on Windows (the tool reads nothing on Windows in 0.1.0), or the tree of
the head under test (the lines fetch the repository's published branch, as a person's would)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README = os.path.join(ROOT, "README.md")
NAME = "windstorm-machine-dashboard"
SHELLS = (("Windows PowerShell 5.1", "powershell.exe"), ("PowerShell 7", "pwsh.exe"))
INSTALLER = "irm https://claude.ai/install.ps1 | iex"


def typed_lines(text):
    """Every line a person types from the README: the `claude plugin` lines of its bash blocks, in order."""
    out, inside = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            inside = line.strip() == "```bash" if not inside else False
            continue
        if inside and line.startswith("claude plugin "):
            out.append(line.strip())
    return out


def shell_line(exe, line):
    """The shell, given the line as its one command, as a person's typed line reaches it."""
    return [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", line]


def shown(text, encoding=None):
    """Text as the step's own output can hold it: on Windows that output is cp1252, and a child's words (the
    installer's check mark, seen in CI) can hold signs it cannot; those become \\u escapes, so nothing stops and
    nothing is lost."""
    enc = encoding or getattr(sys.stdout, "encoding", None) or "utf-8"
    return str(text).encode(enc, "backslashreplace").decode(enc)


def say(text):
    """Every line this step prints, its own and its children's words alike, goes out through shown()."""
    print(shown(text), flush=True)


def has_module_path(env):
    """Whether a module path is in env, by any spelling: on Windows Python keeps every key of os.environ in upper
    case (PSMODULEPATH), so a look for one spelling alone finds nothing there (seen in CI: 'no', yet handed on)."""
    return any(k.upper() == "PSMODULEPATH" for k in env)


def child_env(env):
    """What is handed to a child: no module path by any spelling, and never two spellings of one key (Windows reads
    names without case, so of two the later stands alone).
    PowerShell 7 hands its own module path to what it starts, and Windows PowerShell 5.1 then loads PowerShell 7's
    Microsoft.PowerShell.Utility, which has no Get-FileHash for it (seen: the installer's Get-FileHash "not
    recognized", while the runner's own 5.1 finds it). A person who opens either shell has none handed on."""
    out = {}
    for k, v in env.items():
        for same in [o for o in out if o.upper() == k.upper()]:
            del out[same]
        if k.upper() != "PSMODULEPATH":
            out[k] = v
    return out


def installer_env(base=None):
    """The environment the installer runs in: this one, with no module path handed on (as in home_env)."""
    return child_env(dict(os.environ if base is None else base))


def home_env(home, bin_dir, base=None):
    env = child_env(dict(os.environ if base is None else base))
    path_key = next((k for k in env if k.upper() == "PATH"), "PATH")
    env.update(HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
               LOCALAPPDATA=os.path.join(home, "AppData", "Local"))
    env[path_key] = bin_dir + os.pathsep + env.get(path_key, "")
    return child_env(env)


LOGIN_WORDS = ("log in", "login", "sign in", "signin", "authenticat", "/login", "api key")


def asks_login(words):
    """The first line of a line's output that asks for a login, or "" where none does."""
    for w in words:
        if any(k in w.lower() for k in LOGIN_WORDS):
            return w.strip()
    return ""


def installed_here(home):
    cache = os.path.join(home, ".claude", "plugins", "cache")
    for w, _, fs in os.walk(cache):
        if "dashboard.py" in fs and os.path.basename(w) == "scripts":
            return True
    return False


PROBES = (("Get-Command Get-FileHash found", "if (Get-Command Get-FileHash -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }"),
          ("Microsoft.PowerShell.Utility importable",
           "try { Import-Module Microsoft.PowerShell.Utility -ErrorAction Stop; exit 0 } catch { exit 1 }"),
          ("the module path it sees holds a PowerShell 7 folder",
           "if ($env:PSModulePath -match '[\\\\/]PowerShell[\\\\/]7') { exit 0 } else { exit 1 }"))


def yes(b):
    return "yes" if b else "no"


def probe_lines():
    """Before the install, what the installer's environment holds, in yes or no only, never a value: whether the
    module path is in it, and whether each shell started with it finds the command the installer stopped on."""
    env = installer_env()
    out = [f"a module path (any spelling) in the installer's environment: {yes(has_module_path(env))}"]
    for label, sh in SHELLS:
        if not shutil.which(sh):
            out.append(f"{label}: not on this machine")
            continue
        out.append(f"{label}: started as {shutil.which(sh)}")  # a path, not a secret
        for name, cmd in PROBES:
            try:
                r = subprocess.run(shell_line(sh, cmd), capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", env=installer_env(), timeout=120,
                                   stdin=subprocess.DEVNULL)
                out.append(f"{label}, the installer's environment: {name}: {yes(r.returncode == 0)}")
            except (OSError, subprocess.TimeoutExpired) as e:
                out.append(f"{label}, the installer's environment: {name}: not read ({type(e).__name__})")
        try:
            r = subprocess.run(shell_line(sh, "$PSVersionTable.PSVersion.ToString()"), capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=installer_env(), timeout=120,
                               stdin=subprocess.DEVNULL)
            v = r.stdout.strip()
            out.append(f"{label}: version {v if re.fullmatch(r'[0-9.]+', v) else 'not read'}")
        except (OSError, subprocess.TimeoutExpired) as e:
            out.append(f"{label}: version not read ({type(e).__name__})")
    return out


def main():
    if os.name != "nt":
        say("typed_lines: not Windows; this runs on Windows only (G14.15)")
        return 2
    with open(README, encoding="utf-8") as f:
        lines = typed_lines(f.read())
    say(f"typed_lines: the README's typed lines: {len(lines)}")
    if not lines:
        say("FAULT: the README has no claude plugin line in a bash block")
        return 1
    faults = 0
    for line in probe_lines():
        say(f"   probe: {line}")
    say(f"Claude Code by its maker's installer: {INSTALLER}")
    try:
        r = subprocess.run(shell_line("powershell.exe", INSTALLER), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=installer_env(), timeout=600,
                           stdin=subprocess.DEVNULL)
        code, words = r.returncode, (r.stdout + r.stderr).strip().splitlines()
    except (OSError, subprocess.TimeoutExpired) as e:
        code, words = None, [f"{type(e).__name__}: {e}"]
    say(f"   the installer's exit: {code}")  # the code first, alone: no word of the child can hide it
    say(f"   its last line: {words[-1] if words else '(no words)'}")
    bin_dir = os.path.join(os.path.expanduser("~"), ".local", "bin")
    exe = shutil.which("claude", path=bin_dir) or shutil.which("claude")
    if code != 0 or not exe:
        say(f"THE INSTALL FAILED, not the README's lines: the installer's exit {code}; claude found: {bool(exe)}. "
            "Nothing of the README was run.")
        for w in words[-12:]:
            say(f"   | {w}")
        return 1
    bin_dir = os.path.dirname(exe)
    say(f"   claude at {exe}")
    for label, sh in SHELLS:
        if not shutil.which(sh):
            say(f"FAULT: {label} ({sh}) is not on this machine")
            faults += 1
            continue
        home = tempfile.mkdtemp(prefix="home two ")
        say(f"{label}: home {home!r} (a space in it: {' ' in home})")
        if " " not in home:
            faults += 1
        env = home_env(home, bin_dir)
        for line in lines:
            r = subprocess.run(shell_line(sh, line), capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=home, env=env, timeout=300, stdin=subprocess.DEVNULL)
            words = (r.stdout + r.stderr).strip().splitlines()
            say(f"   {line} : exit {r.returncode}")
            say(f"   its last line: {words[-1] if words else '(no words)'}")
            login = asks_login(words)
            if login:
                say(f"   FAULT: the line asked for a login on this runner, which signs in nothing: {login}")
            if r.returncode != 0 or login:
                faults += 1
                for w in words[-12:]:
                    say(f"   | {w}")
        r = subprocess.run(shell_line(sh, "claude plugin list"), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=home, env=env, timeout=120, stdin=subprocess.DEVNULL)
        listed = NAME in r.stdout
        here = installed_here(home)
        say(f"   claude plugin list: exit {r.returncode}; {NAME} listed: {listed}; its tool under this home: {here}")
        if not (listed and here):
            faults += 1
        shutil.rmtree(home, ignore_errors=True)
    say(f"typed_lines: {faults} fault(s)")
    return 0 if faults == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
