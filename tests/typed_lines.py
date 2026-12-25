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
REPO = "TheWindstorm/windstorm-machine-dashboard"
REPO_URL = f"https://github.com/{REPO}.git"
FAMILY_REPO, FAMILY = "TheWindstorm/windstorm-pit-stop", "thewindstorm"  # the family's catalog, the README's from 0.2.0; its
# entry names a release of this repository by tag and commit, and is raised after that release's tag
WALK = "walk-0.1.0"  # the walk form's branch: the release with its catalog's ref and the README's first line on it
TAG = "v0.1.0"  # the release's catalog pins this ref: the README's lines can pass as typed only once it exists
WALK_ADD = f"claude plugin marketplace add {REPO}#{WALK}"
ADD_FORM_DOCS = "https://code.claude.com/docs/en/plugins/host-marketplace.md"  # "append #<ref>" for a branch


def form_of(env):
    """Which run this is, read from the run's own environment by name (never put into a shell line):
    "walk" on a pull request whose head is our own repository's walk branch, by its exact name; "main" on a push to
    main; "other" on anything else, a fork's branch of the same name included."""
    head, ref = env.get("GITHUB_HEAD_REF", ""), env.get("GITHUB_REF", "")
    if head == WALK and env.get("PR_HEAD_REPO", "") == REPO:
        return "walk"
    if not head and ref == "refs/heads/main":
        return "main"
    return "other"


def ref_named(env):
    return env.get("GITHUB_HEAD_REF") or env.get("GITHUB_REF") or "(no ref)"


def remote_ref(ref, run=subprocess.run):
    """("yes", sha), ("no", None) or ("unread", why) for one ref of our repository, read with git ls-remote. An
    answer that could not be read is never taken as an absence."""
    try:
        r = run(["git", "ls-remote", REPO_URL, ref], capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "unread", type(e).__name__
    if r.returncode != 0:
        return "unread", f"git ls-remote exit {r.returncode}"
    shas = [line.split()[0] for line in r.stdout.splitlines() if line.strip().endswith(ref)]
    if not shas:
        return "no", None
    if len(shas) != 1 or not re.fullmatch(r"[0-9a-f]{40}", shas[0]):
        return "unread", "not one commit id"
    return "yes", shas[0]


def file_sum(commit, path, run=subprocess.run):
    """The sha256 of one file of a commit of our repository, fetched by its id into this checkout; None if not read.
    A pull request's run checks out a merge commit, so the walk branch's own head is fetched, never the checkout."""
    import hashlib
    try:
        f = run(["git", "-C", ROOT, "fetch", "-q", "--depth=1", REPO_URL, commit], capture_output=True, timeout=300,
                stdin=subprocess.DEVNULL)
        if f.returncode != 0:
            return None
        r = run(["git", "-C", ROOT, "show", f"{commit}:{path}"], capture_output=True, timeout=60,
                stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return hashlib.sha256(r.stdout).hexdigest() if r.returncode == 0 else None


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


def installed_tools(home):
    cache = os.path.join(home, ".claude", "plugins", "cache")
    return [os.path.join(w, "dashboard.py") for w, _, fs in os.walk(cache)
            if "dashboard.py" in fs and os.path.basename(w) == "scripts"]


def installed_here(home):
    return bool(installed_tools(home))


def sum_of(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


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


def main(env=None):
    if os.name != "nt":
        say("typed_lines: not Windows; this runs on Windows only (G14.15)")
        return 2
    env_run = os.environ if env is None else env
    form = form_of(env_run)
    with open(README, encoding="utf-8") as f:
        lines = typed_lines(f.read())
    say(f"typed_lines: the README's typed lines: {len(lines)}; this run: {ref_named(env_run)} ({form})")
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
    to_type, want = lines, None
    if form == "other":
        say(f"the README's lines are proven on {WALK} and on main after {TAG}, not on {ref_named(env_run)}: "
            "the install alone is read here")
        return 0
    if form == "main":
        state, why = remote_ref(f"refs/tags/{TAG}")
        if state == "unread":
            say(f"FAULT: whether {TAG} is there could not be read ({why}); never taken as an absence")
            return 1
        if state == "no":
            say(f"the README's lines wait for {TAG} (main, before the tag): not a fault")
            return 0
        say(f"{TAG} is there ({why[:12]}): the README's lines as typed")
    if form == "walk":
        say(f"STEERED: walk form; the catalog added by branch, not as the README types it: {WALK_ADD} "
            f"(the form for a branch, as {ADD_FORM_DOCS} gives it)")
        state, walk_sha = remote_ref(f"refs/heads/{WALK}")
        want = file_sum(walk_sha, "scripts/dashboard.py") if state == "yes" else None
        head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=installer_env(), timeout=60,
                              stdin=subprocess.DEVNULL).stdout.strip()
        walk_named = walk_sha if state == "yes" else "(not read)"
        say(f"   the checkout: {head or '(not read)'}; {WALK}'s own head: {walk_named}")
        if not want:
            say(f"FAULT: {WALK}'s own head or its tool could not be read; nothing of the README was run")
            return 1
        to_type = [WALK_ADD, f"claude plugin install {NAME}@{NAME}"]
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
        for line in to_type:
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
        tools = installed_tools(home)
        here = bool(tools)
        say(f"   claude plugin list: exit {r.returncode}; {NAME} listed: {listed}; its tool under this home: {here}")
        if not (listed and here):
            faults += 1
        if want and here:
            same = len(tools) == 1 and sum_of(tools[0]) == want
            word = "SAME" if same else "DIFFERENT"
            say(f"   the installed tool against {WALK}'s own: {word} ({len(tools)} installed)")
            if not same:
                faults += 1
        shutil.rmtree(home, ignore_errors=True)
    say(f"typed_lines: {faults} fault(s)")
    return 0 if faults == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
