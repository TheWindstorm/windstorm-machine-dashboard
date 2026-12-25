"""D76 on a real Windows, a sighting before any rule is coded (the maintainer's ruling of 2026-12-04): what owner and
which access entries a folder made by this process gets under %LOCALAPPDATA%, beside the process's own token (its
user, the owner it gives new objects, and whether it is elevated). Run by Windows' own Python, never by the suite (its
name is not test_*). It reads and prints; the folders and files it makes are its own, under a name of its own, and
are removed by their exact paths before it ends. Then the tool's own functions are held to what Windows does (G15.2):
a folder under a name outside cp1252, the lock's pid text read while the lock is held, and an open file not removed.

Every SID is printed by a label where it is a well-known one or the token's own (the account, SYSTEM, the
administrators, the creator owner, the users), else as the SID itself: no account name is printed. It ends 0 only
where every read answered; a read that failed is printed with its error and ends 1. An error is never an absence."""
import os
import sys

WELL_KNOWN = {"S-1-5-18": "SYSTEM", "S-1-5-32-544": "the administrators", "S-1-3-0": "the creator owner",
              "S-1-5-32-545": "the users", "S-1-5-11": "authenticated users", "S-1-1-0": "everyone",
              "S-1-3-4": "the owner rights"}
ACE_KINDS = {0: "allow", 1: "deny"}
INHERITED_ACE = 0x10


class Fault(Exception):
    pass


def api():
    import ctypes
    from ctypes import wintypes
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                        ctypes.POINTER(wintypes.DWORD)]
    adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    adv.GetNamedSecurityInfoW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD,
                                          ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
                                          ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
                                          ctypes.POINTER(ctypes.c_void_p)]
    adv.GetNamedSecurityInfoW.restype = wintypes.DWORD
    adv.GetAce.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    k32.LocalFree.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return ctypes, wintypes, adv, k32


def sid_text(ctypes, wintypes, adv, k32, psid):
    out = wintypes.LPWSTR()
    if not adv.ConvertSidToStringSidW(psid, ctypes.byref(out)):
        raise Fault(f"ConvertSidToStringSidW: error {ctypes.get_last_error()}")
    try:
        return out.value
    finally:
        k32.LocalFree(ctypes.cast(out, ctypes.c_void_p))


def token():
    """The process token's user SID, the owner SID it gives new objects, and whether it is elevated."""
    ctypes, wintypes, adv, k32 = api()
    h = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(h)):  # TOKEN_QUERY
        raise Fault(f"OpenProcessToken: error {ctypes.get_last_error()}")
    try:
        def info(kind):
            need = wintypes.DWORD()
            adv.GetTokenInformation(h, kind, None, 0, ctypes.byref(need))
            buf = ctypes.create_string_buffer(max(need.value, 4))
            if not adv.GetTokenInformation(h, kind, buf, len(buf), ctypes.byref(need)):
                raise Fault(f"GetTokenInformation({kind}): error {ctypes.get_last_error()}")
            return buf
        user = sid_text(ctypes, wintypes, adv, k32, ctypes.c_void_p.from_buffer(info(1)).value)   # TokenUser
        owner = sid_text(ctypes, wintypes, adv, k32, ctypes.c_void_p.from_buffer(info(4)).value)  # TokenOwner
        elevated = bool(wintypes.DWORD.from_buffer(info(20)).value)                                # TokenElevation
        return user, owner, elevated
    finally:
        k32.CloseHandle(h)


def owner_and_entries(path):
    """The owner SID of path and its access entries: (kind, inherited, mask, SID) each."""
    ctypes, wintypes, adv, k32 = api()
    owner, dacl, sd = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    err = adv.GetNamedSecurityInfoW(path, 1, 0x1 | 0x4, ctypes.byref(owner), None, ctypes.byref(dacl), None,
                                    ctypes.byref(sd))  # SE_FILE_OBJECT; OWNER and DACL
    if err:
        raise Fault(f"GetNamedSecurityInfoW: error {err}")
    try:
        entries = []
        if dacl.value:
            count = ctypes.c_uint16.from_address(dacl.value + 4).value  # ACL: revision, sbz1, size, count, sbz2
            for i in range(count):
                ace = ctypes.c_void_p()
                if not adv.GetAce(dacl, i, ctypes.byref(ace)):
                    raise Fault(f"GetAce({i}): error {ctypes.get_last_error()}")
                kind = ctypes.c_uint8.from_address(ace.value).value
                flags = ctypes.c_uint8.from_address(ace.value + 1).value
                mask = ctypes.c_uint32.from_address(ace.value + 4).value
                sid = sid_text(ctypes, wintypes, adv, k32, ace.value + 8) if kind in ACE_KINDS else None
                entries.append((ACE_KINDS.get(kind, f"kind {kind}"), bool(flags & INHERITED_ACE), mask, sid))
        return sid_text(ctypes, wintypes, adv, k32, owner.value), (entries if dacl.value else None)
    finally:
        k32.LocalFree(sd)


def label(sid, user):
    if sid is None:
        return "(no SID in this kind of entry)"
    if sid == user:
        return "the account (the token's user)"
    return f"{WELL_KNOWN[sid]} ({sid})" if sid in WELL_KNOWN else sid


def show(name, path, user, faults):
    try:
        owner, entries = owner_and_entries(path)
    except (Fault, OSError) as e:
        faults.append(f"{name}: {e}")
        print(f"{name}: could not be read: {e}")
        return
    print(f"{name}: owner {label(owner, user)}")
    if entries is None:
        print("  no access list (everyone may do everything)")
    for kind, inherited, mask, sid in entries or ():
        print(f"  {kind} {label(sid, user)}, mask 0x{mask:08x}, {'inherited' if inherited else 'its own'}")


def main():
    if os.name != "nt":
        print("windows_state_real: this reads a real Windows only; nothing was read here.")
        return 0
    print(f"Python {sys.version.split()[0]} at {sys.executable}")
    faults = []
    try:
        user, owner, elevated = token()
    except (Fault, OSError) as e:
        print(f"the token could not be read: {e}")
        return 1
    print(f"token: user is the account; new objects owned by {label(owner, user)}; elevated: {elevated}")
    base = os.environ.get("LOCALAPPDATA")
    if not base or not os.path.isdir(base):
        print(f"LOCALAPPDATA: {'unset or empty' if not base else 'not a folder'}; nothing made")
        return 1
    show("LOCALAPPDATA", base, user, faults)
    folder = os.path.join(base, f"windstorm-machine-dashboard-sighting-{os.getpid()}")
    inner = os.path.join(folder, "collector.lock")
    os.mkdir(folder)
    try:
        with open(inner, "w", encoding="ascii") as f:
            f.write(str(os.getpid()))
        show("a folder made here", folder, user, faults)
        show("a file made in it", inner, user, faults)
    finally:
        for p, rm in ((inner, os.remove), (folder, os.rmdir)):
            try:
                rm(p)
            except FileNotFoundError:
                pass
    left = os.path.exists(folder)
    print(f"removed: {'no, still there: ' + folder if left else 'yes'}")
    # each check apart: one that stops is a fault with its words, and the next still runs
    for name, check in (("the tool's own lock and names", lambda: tool_checks(base)),
                        ("D86, a refusal by an access entry", lambda: refusal_checks(base, user, elevated)),
                        ("D75, the machine's own rows", machine_checks),
                        ("D75, what is running and a whole collect", lambda: running_checks(base)),
                        ("D111, a page ended from outside", lambda: page_end_checks(base)),
                        ("D76, D199, made from an elevated window, met by an ordinary one",
                         lambda: two_windows_checks(base, user, elevated))):
        try:
            faults += check()
        except Exception as e:  # noqa: BLE001  a check that stops is said, never an absence
            faults.append(f"{name}: stopped: {type(e).__name__}: {e}")
            print(f"{name}: stopped: {type(e).__name__}: {e}")
    print(f"windows_state_real: {len(faults)} fault(s)" + "".join(f"\n  {x}" for x in faults))
    return 1 if faults or left else 0


CHILD = ("import os, sys\nsys.path.insert(0, sys.argv[1])\nimport dashboard as d\n"
         "with open(sys.argv[2], 'rb') as f:\n    head = f.read(64).decode('ascii', 'replace')\n"
         "fd = d._open_lock(sys.argv[2])\ntook = d._lock_take(fd)\nif took:\n    d._lock_drop(fd)\nos.close(fd)\n"
         "print(head + ' ' + str(took))\n")


def tool_checks(base):
    """G15.2 by the tool's own functions on this Windows: a folder under a name outside cp1252 reads as the person's
    own through the W calls; the lock's pid text is read by another process while the lock is held, which that process
    cannot take; let go, it can; a file still open is not removed (Windows' sharing violation, 32)."""
    import subprocess
    scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
    sys.path.insert(0, scripts)
    import dashboard as d
    faults = []
    top = os.path.join(base, f"windstorm-machine-dashboard-sighting-{os.getpid()}")
    folder = os.path.join(top, "Zo\u00eb \u674e")
    lock = os.path.join(folder, d.LOCK_NAME)
    os.makedirs(folder)
    try:
        mine = d._mine(folder)
        print(f"the tool reads a folder under a name outside cp1252 as yours: {mine}")
        if mine is not True:
            faults.append("a folder this run made is not read as its own")
        fd = d._open_lock(lock)
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, str(os.getpid()).encode())
            if not d._lock_take(fd):
                faults.append("the lock could not be taken by the run that made it")
            child = subprocess.run([sys.executable, "-I", "-c", CHILD, scripts, lock], capture_output=True, text=True,
                                   encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
            said = child.stdout.strip()
            print(f"while held, another process read: {said!r} (exit {child.returncode})")
            if said != f"{os.getpid()} False":
                faults.append(f"while held: {said!r} {child.stderr.strip()[-200:]!r}")
            try:
                os.unlink(lock)
                faults.append("an open lock file was removed")
            except OSError as e:
                print(f"removing the lock file while it is open: {type(e).__name__}, winerror {getattr(e, 'winerror', None)}")
                if getattr(e, "winerror", None) != 32:
                    faults.append(f"removing an open file: {e!r}")
            d._lock_drop(fd)
        finally:
            os.close(fd)
        child = subprocess.run([sys.executable, "-I", "-c", CHILD, scripts, lock], capture_output=True, text=True,
                               encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
        said = child.stdout.strip()
        print(f"let go, another process read: {said!r} (exit {child.returncode})")
        if said != f"{os.getpid()} True":
            faults.append(f"let go: {said!r} {child.stderr.strip()[-200:]!r}")
    finally:
        for p, rm in ((lock, os.remove), (folder, os.rmdir), (top, os.rmdir)):
            try:
                rm(p)
            except FileNotFoundError:
                pass
    print(f"removed: {'no, still there: ' + top if os.path.exists(top) else 'yes'}")
    return faults



def listing(top):
    out = {}
    for w, ds, fs in os.walk(top):
        for name in fs:
            p = os.path.join(w, name)
            out[os.path.relpath(p, top)] = os.path.getsize(p)
    return out


def icacls(*args):
    import subprocess
    done = subprocess.run(["icacls"] + list(args), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    return done.returncode


def refusal_checks(base, user, elevated):
    """D86 (G15.9): a refusal by an access entry, planted with icacls: a deny entry for the account and for the owner's
    own rights (S-1-3-4), on the state folder (read control: whose it is cannot be read) in one folder, and on the lock
    file (read and write) in another; each folder its own, as a deny on read control also keeps icacls from taking
    the entries away again (seen: exit 5). Windows is asked first whether the deny bit this account; the tool's own
    collect and uninstall are read only where it did. Nothing but the collector's own log line may be made, and nothing
    is emptied or removed; each folder is removed after, whose removal needs no read of its entries.

    The folder's deny did not bite an elevated owner on a laptop, which still read its own folder's owner, though it
    bit the hosted runner's elevated owner (both seen 2026-12-04): where it does not bite an elevated owner it is said
    as seen, never a fault. A standard account's must bite, and the lock's must bite in both (the maintainer's ruling
    of 2026-12-04)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
    import dashboard as d
    faults = []
    who = (f"*{user}", "*S-1-3-4")

    def planted(on, rights, what):
        rc = [icacls(on, "/deny", f"{w}:{rights}") for w in who]
        print(f"deny {what}: icacls exit {rc}")
        if rc != [0, 0]:
            faults.append(f"deny {what}: the plant did not take (icacls exit {rc})")
        return rc == [0, 0]

    def one(tag, act):
        folder = os.path.join(base, f"windstorm-machine-dashboard-refusal-{tag}-{os.getpid()}")
        os.makedirs(folder)
        with open(os.path.join(folder, "snapshot.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        with open(os.path.join(folder, d.LOCK_NAME), "w", encoding="ascii") as f:
            f.write("1")
        before = listing(folder)
        try:
            act(folder)
            after = listing(folder)
            print(f"the folder after: {sorted(after)}")
            if {k: v for k, v in after.items() if k != "collector.log"} != before:
                faults.append(f"{tag}: made, emptied or removed: {sorted(after)} from {sorted(before)}")
        finally:
            for name in sorted(os.listdir(folder)):
                os.remove(os.path.join(folder, name))
            os.rmdir(folder)
        print(f"removed: {'no, still there: ' + folder if os.path.exists(folder) else 'yes'}")

    def on_folder(folder):
        if not planted(folder, "(RC)", "read control on the folder"):
            return
        try:  # whether the deny bit this account, asked of Windows itself before the tool is
            sid = d._win().owner(folder)
            if elevated:
                print(f"the deny did not bite, elevated owner: the folder's owner read as {sid}; collect and uninstall"
                      " not asked (they would read on)")
            else:
                print(f"the deny did not bite: the folder's owner read as {sid}")
                faults.append(f"the folder's deny did not bite a standard account: its owner read as {sid}")
            return
        except OSError as e:
            print(f"the deny bit: the folder's owner could not be read ({type(e).__name__}, winerror "
                  f"{getattr(e, 'winerror', None)})")
        word = d.collect(folder=folder, path="")
        said = d.collect_said(word, folder)
        print(f"collect: {said}")
        if word != "refused" or "could not be read" not in said:
            faults.append(f"the folder refused by an access entry: collect said {said!r}")
        code, lines = d.uninstall(folder=folder, script="dashboard.py")
        print(f"uninstall: exit {code}: {lines[0]}")
        if code != d.REFUSED_EXIT:
            faults.append(f"the folder refused by an access entry: uninstall exit {code}")

    def on_lock(folder):
        lock = os.path.join(folder, d.LOCK_NAME)
        if not planted(lock, "(R,W)", "read and write on the lock file"):
            return
        try:
            with open(lock, "rb") as f:
                f.read(1)
            print("the deny did not bite: the lock file opened and read; collect not asked (it would read on)")
            faults.append("the lock file's deny did not bite: it opened and read")
            return
        except OSError as e:
            print(f"the deny bit: the lock file could not be opened ({type(e).__name__}, winerror "
                  f"{getattr(e, 'winerror', None)})")
        word = d.collect(folder=folder, path="")
        said = d.collect_said(word, folder)
        print(f"collect: {said}")
        if word != "unlocked":
            faults.append(f"the lock refused by an access entry: collect said {said!r}")

    one("folder", on_folder)
    one("lock", on_lock)
    return faults


def machine_checks():
    """G15.1 (slice one) on this Windows: every machine row the tool reads here, by the tool's own readers, printed
    with its answer; busy from two readings a second apart. A row that could not be read is a fault, with its why."""
    import time
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
    import dashboard as d
    faults = []
    rows = d.win_machine_rows(time.time())
    first = d.win_cpu_counters()
    time.sleep(1.0)
    rows["cpu_busy"] = d.cpu_busy(first, d.win_cpu_counters())
    for k in ("identity", "uptime", "cpu", "memory", "load", "pressure", "filesystems", "power", "cpu_busy"):
        a = rows[k]
        print(f"machine row {k}: {a.kind}: {a.value if a.kind == d.VALUE else a.why}")
        if a.kind == d.UNREADABLE:
            faults.append(f"machine row {k} could not be read: {a.why}")
    return faults


def processes_said(v, kept):
    """The check's own line of what is running. The suite holds this and the two below to the tool's own answers
    (test_win_processes, test_win_listening, test_win_jobs), so a part renamed there is seen before this check runs."""
    return (f"processes: {v['total']} running; yours in {len(v['mine']) + v['mine_more']} programs, the first "
            f"{[g['program'] for g in v['mine'][:3]]}; {v['others']['accounts']} other accounts; "
            f"{v['others']['account_unread']} whose account could not be read; {kept} kept for CPU now")


def listening_said(v):
    return (f"listening: yours {[(r['port'], r['scope'], r['program']) for r in v['mine']]}; "
            f"{v['others']} of other accounts; {v['unread']} whose account could not be read")


def jobs_said(v):
    return (f"jobs: yours {[(j['schedule'], j['program'] or j.get('why')) for j in v['mine'][:5]]}; the system's "
            f"{len(v['system'])}, the first {[j['program'] or j.get('why') for j in v['system'][:3]]}; "
            f"{v['others']} of other accounts; {v['tasks_unread']} whose account could not be read")


def running_checks(base):
    """G15.1 (slice two) on this Windows: what is running, by the tool's own reader, printed by its counts and its
    first program names; then one whole collect into a folder of this check's own, which must say written and hold a
    snapshot whose processes row is read; the folder taken away after, file by file. A row that could not be read is
    a fault."""
    import json
    import time
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
    import dashboard as d
    faults = []
    a, ticks = d.win_processes(time.time())
    if a.kind != d.VALUE:
        faults.append(f"processes could not be read: {a.why}")
        print(f"processes: {a.kind}: {a.why}")
    else:
        v = a.value
        print(processes_said(v, len(ticks)))
        if not v["mine"]:
            faults.append("processes: none of this account's own (this check's own Python is one)")
    lis = d.win_listening()
    if lis.kind != d.VALUE:
        faults.append(f"listening could not be read: {lis.why}")
        print(f"listening: {lis.kind}: {lis.why}")
    else:
        print(listening_said(lis.value))
    jobs = d.win_jobs(None, time.time())
    if jobs.kind != d.VALUE:
        faults.append(f"scheduled tasks could not be read: {jobs.why}")
        print(f"jobs: {jobs.kind}: {jobs.why}")
    else:
        v = jobs.value
        print(jobs_said(v))
    home = d.win_home()
    if home.kind != d.VALUE:
        faults.append(f"the home could not be found: {home.why}")
        print(f"home: {home.kind}: {home.why}")
    else:  # no path printed: whether USERPROFILE names the same folder as Windows' answer
        told = os.environ.get("USERPROFILE") or ""
        print(f"home: Windows' profile folder of this token; USERPROFILE names the same: "
              f"{os.path.normcase(os.path.normpath(told)) == os.path.normcase(os.path.normpath(home.value))}")
        try:  # whose the profile folder is, a seen fact only (no owner test is made on the home), by a well-known
            # name only: never another account's SID
            user, made_as = d._win().token()
            sid = d._win().owner(home.value)
            names = {user: "this account", "S-1-5-18": "SYSTEM", "S-1-5-32-544": "the administrators",
                     "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464": "TrustedInstaller"}
            print(f"home: the profile folder's owner: {names.get(sid, 'another account')}; this run gives what it "
                  f"makes to {names.get(made_as, 'another account')}")
        except OSError as e:
            print(f"home: the profile folder's owner could not be read ({type(e).__name__})")
    folder = os.path.join(base, f"windstorm-machine-dashboard-collect-{os.getpid()}")
    try:
        word = d.collect(folder=folder, path="")
        print(f"collect: {d.collect_said(word, folder)}")
        if word != "written":
            faults.append(f"a whole collect on Windows said {word!r}")
        else:
            with open(os.path.join(folder, "snapshot.json"), encoding="utf-8") as f:
                snap = json.load(f)
            b = snap["panels"]["burning"]
            print("the snapshot: " + "; ".join(f"{k} {r['answer']}" for k, r in (
                ("processes", b["processes"]), ("listening", b["listening"]), ("jobs", b["jobs"]),
                ("agents", snap["panels"]["agents"]["claude_code"]), ("usage", snap["panels"]["fuel"]["claude_code"]),
                ("account", snap["panels"]["fuel"]["account"]))))
            ag = snap["panels"]["agents"]["claude_code"]
            # every part by its own name, never with a stand-in for one that is gone: a renamed part stops this check
            if ag["answer"] == d.VALUE:  # counts and who answered only: no session's name or folder printed
                print(f"agents: by {ag['value']['answered_by']}; {ag['value']['counts']}; {ag['value']['census_why']}")
            us, ac = snap["panels"]["fuel"]["claude_code"], snap["panels"]["fuel"]["account"]
            if us["answer"] == d.VALUE:  # counts only: no session id, project or figure of a day printed
                u = us["value"]
                print(f"usage: {len(u['sessions'])} session(s) and {u['sessions_more']} more; {len(u['days'])} day(s); "
                      f"{len(u['all'])} model(s); lines not read {u['not_read_lines']}; bytes behind "
                      f"{u['behind_bytes']}; cost {u['cost']['answer']}")
            if ac["answer"] == d.VALUE:  # each field's kind only, never the plan's name or the time
                print("account: " + "; ".join(f"{k} {ac['value'][k]['answer']}"
                                              for k in ("plan", "first_start")))
            if b["processes"]["answer"] != d.VALUE:
                faults.append(f"the snapshot's processes row: {b['processes']['answer']}")
            for name, row in (("agents", snap["panels"]["agents"]["claude_code"]),
                              ("usage", snap["panels"]["fuel"]["claude_code"]),
                              ("account", snap["panels"]["fuel"]["account"])):
                if row["answer"] == d.UNREADABLE:  # read: a value, or not present where Claude Code is not there
                    faults.append(f"the snapshot's {name} row could not be read")
    finally:
        if os.path.isdir(folder):
            for w, ds, fs in os.walk(folder, topdown=False):
                for name in fs:
                    os.remove(os.path.join(w, name))
                for name in ds:
                    os.rmdir(os.path.join(w, name))
            os.rmdir(folder)
    print(f"removed: {'no, still there: ' + folder if os.path.exists(folder) else 'yes'}")
    return faults


ORDINARY = ("import subprocess, sys\nwith open(sys.argv[1], 'wb') as f:\n"
            "    sys.exit(subprocess.run(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=f, stderr=f).returncode)\n")


def ordinary_run(argv, env, out):
    """One command of this same account under the token Windows itself makes for its ordinary programs (Safer's normal
    user, what runas /trustlevel:0x20000 starts with), at medium integrity: its exit code, or None past 60 s. What it
    printed is in `out`."""
    import subprocess
    ctypes, wintypes, adv, k32 = api()

    class StartupInfo(ctypes.Structure):
        _fields_ = ([("cb", wintypes.DWORD)] + [(n, wintypes.LPWSTR) for n in ("reserved", "desktop", "title")]
                    + [(n, wintypes.DWORD) for n in ("x", "y", "w", "h", "cols", "rows", "fill", "flags")]
                    + [("show", wintypes.WORD), ("cb2", wintypes.WORD), ("reserved2", ctypes.c_void_p)]
                    + [(n, wintypes.HANDLE) for n in ("stdin", "stdout", "stderr")])

    class ProcessInformation(ctypes.Structure):
        _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD),
                    ("tid", wintypes.DWORD)]

    class Label(ctypes.Structure):  # TOKEN_MANDATORY_LABEL
        _fields_ = [("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD)]

    def ok(done, name):
        if not done:
            raise Fault(f"{name}: error {ctypes.get_last_error()}")
    adv.SaferCreateLevel.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
                                     ctypes.c_void_p]
    adv.SaferComputeTokenFromLevel.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE),
                                               wintypes.DWORD, ctypes.c_void_p]
    adv.SaferCloseLevel.argtypes = [wintypes.HANDLE]
    adv.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    adv.SetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    adv.GetLengthSid.argtypes = [ctypes.c_void_p]
    adv.CreateProcessAsUserW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.c_void_p,
                                         ctypes.c_void_p, wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p,
                                         wintypes.LPCWSTR, ctypes.POINTER(StartupInfo), ctypes.POINTER(ProcessInformation)]
    k32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    level, tok, sid = wintypes.HANDLE(), wintypes.HANDLE(), ctypes.c_void_p()
    ok(adv.SaferCreateLevel(2, 0x20000, 1, ctypes.byref(level), None), "SaferCreateLevel")  # the user's, normal user, open
    try:
        ok(adv.SaferComputeTokenFromLevel(level, None, ctypes.byref(tok), 0, None), "SaferComputeTokenFromLevel")
    finally:
        adv.SaferCloseLevel(level)
    try:
        ok(adv.ConvertStringSidToSidW("S-1-16-8192", ctypes.byref(sid)), "ConvertStringSidToSidW")  # medium integrity
        try:
            medium = Label(sid.value, 0x20)  # SE_GROUP_INTEGRITY
            ok(adv.SetTokenInformation(tok, 25, ctypes.byref(medium), ctypes.sizeof(medium) + adv.GetLengthSid(sid)),
               "SetTokenInformation")
        finally:
            k32.LocalFree(sid)
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, "-I", "-c", ORDINARY, out] + argv))
        block = ctypes.create_unicode_buffer("".join(f"{k}={v}\0" for k, v in sorted(env.items(), key=lambda x: x[0].upper())))
        start, made = StartupInfo(), ProcessInformation()
        start.cb = ctypes.sizeof(start)
        ok(adv.CreateProcessAsUserW(tok, None, line, None, None, False, 0x08000400, block, None, ctypes.byref(start),
                                    ctypes.byref(made)), "CreateProcessAsUserW")  # no window, a Unicode environment
        try:
            if k32.WaitForSingleObject(made.process, 60000) != 0:
                k32.TerminateProcess(made.process, 1)
                return None
            code = wintypes.DWORD()
            ok(k32.GetExitCodeProcess(made.process, ctypes.byref(code)), "GetExitCodeProcess")
            return code.value
        finally:
            k32.CloseHandle(made.thread)
            k32.CloseHandle(made.process)
    finally:
        k32.CloseHandle(tok)


def two_windows_checks(base, user, elevated):
    """D76 and D199 (G15.2) on this Windows: the state folder's first run from this window, with LOCALAPPDATA in a folder
    of this check's own; then collect, show, page and uninstall by the same account under its ordinary token. Where
    this window is elevated the folder is the administrators': each names the cause and the way back, takes nothing
    and ends with no success, and the way back works. Where it is not, the case cannot be made here and is said."""
    import shutil
    import subprocess
    scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
    sys.path.insert(0, scripts)
    import dashboard as d
    faults = []
    local = os.path.join(base, f"windstorm-machine-dashboard-two-{os.getpid()}")
    folder, tool = os.path.join(local, d.NAME), os.path.join(scripts, "dashboard.py")
    env = dict(os.environ, LOCALAPPDATA=local, PYTHONIOENCODING="utf-8")
    os.mkdir(local)
    try:
        r = subprocess.run([sys.executable, "-I", tool, "collect"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=120)
        owner = owner_and_entries(folder)[0]
        print(f"D199: made from this window (elevated: {elevated}): collect exit {r.returncode}; the folder's owner: "
              f"{label(owner, user)}")
        if elevated and owner != d.ADMINISTRATORS:
            print("D199: this elevated window's folder is not the administrators': the case was not made here")
            elevated = False
        before = listing(folder)
        for args in (["collect"], ["show"], ["page"], ["uninstall"]) if elevated else (["collect"], ["show"]):
            out = os.path.join(local, args[0] + ".txt")
            code = ordinary_run([sys.executable, "-I", tool] + args, env, out)
            with open(out, encoding="utf-8", errors="replace") as f:
                said = f.read()
            print(f"D199: {args[0]} from an ordinary window: exit {code}: " + " | ".join(said.split("\n")[:3])[:600])
            flat = " ".join(said.split())
            if elevated and (code in (0, None) or "made by a run as administrator" not in flat
                             or "run the uninstall once as administrator" not in flat):
                faults.append(f"D199: {args[0]} from an ordinary window: exit {code}, the cause or the way back not said")
        if not elevated:
            print("D199: the administrators' folder was not met here: this window is not elevated")
            return faults
        if listing(folder) != before:
            faults.append("D199: an ordinary window made, emptied or removed something in the administrators' folder")
        r = subprocess.run([sys.executable, "-I", tool, "uninstall"], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=60)
        print(f"D199: the way back, the uninstall from the elevated window: exit {r.returncode}; the folder "
              f"{'still there' if os.path.exists(folder) else 'gone'}")
        if r.returncode != 0 or os.path.exists(folder):
            faults.append("D199: the way back did not take the folder away")
    finally:
        shutil.rmtree(local, ignore_errors=True)
        print(f"removed: {'no, still there: ' + local if os.path.exists(local) else 'yes'}")
    if os.path.exists(local):
        faults.append("D199: the check's own folder is still there")
    return faults


def page_end_checks(base):
    """D111 (G13.3) on this Windows: a real page's program, started with LOCALAPPDATA in a folder of this check's own
    (the account's real state folder is never touched) and ended from outside by its own PID (TerminateProcess, what
    Stop-Process does: no handler of the page runs), keeps its key; the uninstall asked at once says only that the
    link renewed N s ago so its program may still be running, takes nothing away and exits 1; asked again after three
    beats, it takes the files away and exits 0. The page's key is never printed."""
    import json
    import shutil
    import subprocess
    import time
    scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
    sys.path.insert(0, scripts)
    import dashboard as d
    faults = []
    local = os.path.join(base, f"windstorm-machine-dashboard-page-{os.getpid()}")
    folder = os.path.join(local, d.NAME)
    os.mkdir(local)
    try:
        env = dict(os.environ, LOCALAPPDATA=local)
        p = subprocess.Popen([sys.executable, "-I", os.path.join(scripts, "dashboard.py"), "page"], env=env,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page, end = None, time.monotonic() + 20
        try:
            while time.monotonic() < end and p.poll() is None:
                try:
                    with open(os.path.join(folder, "page.json"), encoding="utf-8") as f:
                        page = json.load(f)
                    if isinstance(page.get("key"), str) and isinstance(page.get("alive_at"), (int, float)):
                        break
                except (OSError, ValueError):
                    pass
                page = None
                time.sleep(0.2)
        finally:
            if p.poll() is None:
                p.kill()  # TerminateProcess by its own PID
            p.wait(timeout=10)
        if page is None:
            faults.append(f"D111: the page wrote no link in 20 s (it ended with {p.returncode})")
            print(faults[-1])
            return faults
        with open(os.path.join(folder, "page.json"), encoding="utf-8") as f:
            kept = json.load(f)
        print(f"D111: the page ended from outside with {p.returncode}; its key kept: {isinstance(kept.get('key'), str)}")
        if not isinstance(kept.get("key"), str):
            faults.append("D111: the page ended from outside took its key away; the case the words are for was not made")
        before = sorted(os.listdir(folder))
        now = time.time()
        code, lines = d.uninstall(folder=folder, now=now, script="dashboard.py")
        print(f"D111: uninstall asked at once: exit {code}; " + " | ".join(lines))
        want = (f"stopped: the page renewed its link {d.human_time(now - kept['alive_at'])} ago, so its program may "
                "still be running. Nothing was taken away and nothing was ended.")
        if code != 1 or not lines or lines[0] != want:
            faults.append(f"D111: asked at once: exit {code}, first line {lines[:1]}")
        if sorted(set(os.listdir(folder)) - {d.LOCK_NAME}) != before:
            faults.append("D111: asked at once, something was taken away")
        code, lines = d.uninstall(folder=folder, now=kept["alive_at"] + 3 * d.PAGE_BEAT_S + 1, script="dashboard.py")
        print(f"D111: asked after the window: exit {code}; the folder {'still there' if os.path.exists(folder) else 'gone'}")
        if code != 0 or os.path.exists(folder):
            faults.append(f"D111: asked after the window: exit {code}; " + " | ".join(lines))
    finally:
        shutil.rmtree(local, ignore_errors=True)
        print(f"removed: {'no, still there: ' + local if os.path.exists(local) else 'yes'}")
    return faults


if __name__ == "__main__":
    sys.exit(main())
