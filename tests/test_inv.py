"""The invariants' own scans: each a floor, read from the source, for a part no other test holds. An invariant's row
names these together with the tests of the genes that hold its other parts; a row claims no more than its tests hold."""
import ast
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def aliases(tree):
    """Every name the file binds by an import, to the dotted name it stands for: `import shutil as _sh` makes _sh
    shutil, `from os import kill` makes kill os.kill, wherever in the file the import is."""
    out = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                out[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names:
                out[a.asname or a.name] = f"{n.module}.{a.name}"
    return out


# INV1: every system library the tool calls into, by its full path, with each function taken from it and what that function reads.
# A line is added here only by the maintainer's word: the import list alone does not say read only, as ctypes can call anything.
SYSTEM_CALLS = {"/usr/lib/libproc.dylib": {"proc_pidpath"}}  # where one process's program lies (D168)
# The Windows layer's own, by library. Reads, and three kinds that act on nothing of the machine: a handle or memory of the tool's own
# let go; the job that holds a helper the tool itself started, and ends that helper at its time limit (D88); COM opened and closed.
WINDOWS_CALLS = {
    "advapi32": {"ConvertSidToStringSidW", "GetNamedSecurityInfoW", "GetTokenInformation", "OpenProcessToken"},
    "dxgi": {"CreateDXGIFactory1"},
    "iphlpapi": {"FreeMibTable", "GetExtendedTcpTable", "GetIfTable2"},
    "kernel32": {"AssignProcessToJobObject", "CloseHandle", "CreateFileW", "CreateJobObjectW", "DeviceIoControl",
                 "GetActiveProcessorCount", "GetCurrentProcess", "GetDiskFreeSpaceExW", "GetDriveTypeW", "GetLogicalDriveStringsW",
                 "GetSystemPowerStatus", "GetTickCount64", "GetVolumeInformationW", "GlobalMemoryStatusEx", "LocalFree",
                 "OpenProcess", "QueryFullProcessImageNameW", "SetInformationJobObject", "TerminateJobObject"},
    "ntdll": {"NtQuerySystemInformation", "RtlGetVersion"},
    "ole32": {"CLSIDFromString", "CoCreateInstance", "CoInitializeEx", "CoUninitialize"},
    "oleaut32": {"SysAllocString", "SysFreeString"},
    "pdh": {"PdhAddEnglishCounterW", "PdhCloseQuery", "PdhCollectQueryData", "PdhGetFormattedCounterArrayW", "PdhOpenQueryW"},
    "userenv": {"GetUserProfileDirectoryW"}}
CTYPES_WORDS = {"CDLL", "create_string_buffer", "c_int", "c_uint32", "c_char_p"}


def system_calls(src):
    """(library, function) of every function taken from a system library, and what is wrong: a library not named by a
    written text, a loader that is not CDLL, a library handed on or asked by a computed name, any other word of ctypes."""
    tree, used, wrong = ast.parse(src), set(), []
    names = aliases(tree)
    owner = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}

    def word(n):
        """The ctypes word this node stands for, "" for the module itself, None for anything else."""
        if isinstance(n, ast.Name):
            real = names.get(n.id, "")
            return "" if real == "ctypes" else real[7:] if real.startswith("ctypes.") else None
        return n.attr if isinstance(n, ast.Attribute) and word(n.value) == "" else None
    held = {}
    for n in ast.walk(tree):
        if isinstance(n, (ast.Name, ast.Attribute)):
            w = word(n)
            if w == "" and not isinstance(owner.get(n), ast.Attribute):
                wrong.append("ctypes itself handed on")
            elif w and w not in CTYPES_WORDS:
                wrong.append(f"ctypes.{w}")
            elif w == "CDLL":
                call, to = owner.get(n), owner.get(owner.get(n))
                if not (isinstance(call, ast.Call) and call.func is n and len(call.args) == 1 and not call.keywords
                        and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str)):
                    wrong.append("a library not named by a written text")
                elif not (isinstance(to, ast.Assign) and len(to.targets) == 1 and isinstance(to.targets[0], ast.Name)):
                    wrong.append("a library not held by one name")
                elif to.targets[0].id in held:
                    wrong.append("one name for two libraries")
                else:
                    held[to.targets[0].id] = (call.args[0].value, to)
            elif isinstance(n, ast.Name) and n.id == "__import__":
                wrong.append("__import__")
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and n.id in held and owner.get(n) is not held[n.id][1]:
            if isinstance(n.ctx, ast.Load) and isinstance(owner.get(n), ast.Attribute):
                used.add((held[n.id][0], owner[n].attr))
            else:
                wrong.append(f"the library {n.id} handed on, or its name used again")
    return used, wrong


def outside(src, name):
    """(the source with the class `name` blanked, line for line; that class's own source)."""
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == name)
    lines = src.split("\n")
    own = lines[node.lineno - 1:node.end_lineno]
    return "\n".join(lines[:node.lineno - 1] + ["pass"] + [""] * (len(own) - 1) + lines[node.end_lineno:]), "\n".join(own)


def windows_calls(src):
    """(library, function) of every function the Windows layer (class _Win) takes from a system library: the two it
    keeps (adv, k32), those a method opens by a written name, and those used at the opening; and what is wrong: a
    library not named by a written text, one kept or handed on under any other form, one asked by a computed name."""
    tree, used, wrong = ast.parse(src), set(), []
    owner = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    kept = {"adv": "advapi32", "k32": "kernel32"}

    def opened(n):
        """The library's name where this node is the opening of one, else None."""
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "WinDLL":
            a = n.args[0] if n.args else None
            return a.value if isinstance(a, ast.Constant) and isinstance(a.value, str) else ""
        return kept.get(n.attr) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self" else None
    methods = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    given = {}  # (method, parameter): the library another method of the layer hands it, followed there
    for fn in sorted(methods.values(), key=lambda f: f.lineno):
        held = {p: lib for (m, p), lib in given.items() if m == fn.name}
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    pairs = zip(t.elts, n.value.elts) if isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple) else [(t, n.value)]
                    held.update({x.id: opened(v) for x, v in pairs if isinstance(x, ast.Name) and opened(v)})
        for n in ast.walk(fn):
            lib = opened(n) if not isinstance(n, ast.Name) else held.get(n.id) if isinstance(n.ctx, ast.Load) else None
            if lib == "":
                wrong.append("a library not named by a written text")
            if not lib or isinstance(getattr(n, "ctx", None), ast.Store):
                continue
            up = owner.get(n)
            if isinstance(up, ast.Attribute):
                used.add((lib, up.attr))
            elif (isinstance(up, ast.Call) and n in up.args and isinstance(up.func, ast.Attribute) and up.func.attr in methods
                  and isinstance(up.func.value, ast.Name) and up.func.value.id == "self" and methods[up.func.attr].lineno > fn.lineno):
                given[(up.func.attr, methods[up.func.attr].args.args[1 + up.args.index(n)].arg)] = lib
            elif not isinstance(up, (ast.Assign, ast.Tuple)) or isinstance(n, ast.Name):
                wrong.append(f"{lib} handed on")
    if re.search(r"\b(windll|oledll|cdll|CDLL|OleDLL|PyDLL|pythonapi|LoadLibrary|GetProcAddress|__import__)\b", src):
        wrong.append("another loader")
    return used, wrong


def calls(src):
    """(enclosing function, called name) of every call in the tool's source, the name read through the file's own
    import aliases, so `_sh.rmtree` is shutil.rmtree and a from-imported kill is os.kill."""
    out = []
    tree = ast.parse(src)
    names = aliases(tree)

    def real(name):
        head, dot, rest = name.partition(".")
        return names[head] + dot + rest if head in names else name

    def walk(node, fn=None):
        for ch in ast.iter_child_nodes(node):
            f = ch.name if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else fn
            if isinstance(ch, ast.Call):
                out.append((fn, real(ast.unparse(ch.func))))
            walk(ch, f)
    walk(tree)
    return out


SETTINGS_ROAD = {"update_switch": {"_claude_json", "Answer", "VALUE", "isinstance", "sorted", "len", "str", "dict",
                                   "_company_folder", "list_dir", "any", "json.dumps"},
                 "_company_folder": set(), "list_dir": {"sorted", "os.listdir", "os.path.join"},
                 "_claude_json": {"read_text", "Answer", "json.loads", "isinstance"}}
SETTINGS_METHODS = {"get", "items", "split", "rsplit", "startswith", "endswith", "strip", "lstrip", "lower"}


def settings_named(src):
    """INV13: every function but update_switch (None: the top level) whose text names Claude Code's settings file."""
    out = []

    def walk(node, fn=None):
        for ch in ast.iter_child_nodes(node):
            f = ch.name if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else fn
            if isinstance(ch, ast.Constant) and "settings.json" in str(ch.value) and fn != "update_switch":
                out.append(fn)
            walk(ch, f)
    walk(ast.parse(src))
    return out


def settings_road_calls(src):
    """INV13: every call on the road that reads the settings which is not on its written-out list of readers."""
    return [name for fn, name in calls(src) if fn in SETTINGS_ROAD and name not in SETTINGS_ROAD[fn]
            and not ("." in name and not name.startswith("os.") and name.rsplit(".", 1)[-1] in SETTINGS_METHODS)]


def drawn_strings(src):
    """Every string constant of the tool's source but the docstrings: what it may print, draw or write."""
    tree = ast.parse(src)
    docs = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body and \
                isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
            docs.add(id(n.body[0].value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]



WRITES = ("os.unlink", "os.remove", "os.replace", "os.rename", "os.makedirs", "os.mkdir", "os.chmod", "os.write",
          "os.ftruncate", "os.open")


def writes_in(src, fn):
    """G13.5: every write call INV1 looks for, as written, of one function (fn), or of the file's top level outside
    every function and class (fn None), its name read through the file's own import aliases."""
    tree = ast.parse(src)
    names = aliases(tree)

    def real(name):
        head, dot, rest = name.partition(".")
        return names[head] + dot + rest if head in names else name
    if fn is None:
        body = [x for x in tree.body if not isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    else:
        body = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn][0].body
    return [ast.unparse(c) for x in body for c in ast.walk(x)
            if isinstance(c, ast.Call) and real(ast.unparse(c.func)) in WRITES]

class Invariants(unittest.TestCase):
    def setUp(self):
        self.py = text("scripts", "dashboard.py")
        self.mod = text("hooks", "register.tsx")
        self.page = text("page", "index.html")

    def test_INV1_no_code_ends_signals_or_renices_a_process_and_every_write_is_in_the_state_folders_writers(self):
        acts = [(fn, c) for fn, c in calls(self.py)
                if re.fullmatch(r"os\.(kill|killpg|nice|setpriority|setpgid|setsid)|signal\.(pthread_kill|raise_signal)"
                                r"|shutil\.(rmtree|move|copy\w*|chown)|os\.(rmdir|removedirs|chown|lchown|truncate|utime)", c)]
        # the one exception: the tool's own uninstall takes away the tool's own files and folders (G13.3)
        self.assertEqual([(fn, c) for fn, c in acts if (fn, c) != ("uninstall", "os.rmdir")], [])
        self.assertEqual({c for _, c in calls(self.py) if c.startswith("signal.")}, {"signal.signal"})  # a handler only
        writers = {fn for fn, c in calls(self.py)
                   if (c in WRITES and c != "os.open") or (c == "os.open" and fn != "read_text")}
        # every one of these writes only under the skill's own state folder; a new writer is read before it joins.
        # G13.5 (the maintainer's words of 2026-12-05): two open os.devnull and nothing else, so a run whose reader has
        # stopped sends what is left nowhere: to_nowhere, and the file's top (no function: None), where the first act
        # gives a stream closed before the run a writer on os.devnull and the floor's check sends its words nowhere
        self.assertEqual(writers, {"write_whole", "_replace", "clear_litter", "own_folder", "collect", "read_usage", "uninstall",
                                   "_open_no_link", "to_nowhere", None})  # G15.2: the lock file and the log, at the paths made in the folder
        self.assertEqual({fn for fn, c in calls(self.py) if c == "_open_no_link"}, {"_open_lock", "log"})
        self.assertEqual({fn for fn, c in calls(self.py) if c == "_replace"}, {"write_whole"})  # G2.13: its rename, no other
        self.assertEqual(writes_in(self.py, "_replace"), ["os.replace(tmp, path)"])
        self.assertEqual(writes_in(self.py, "to_nowhere"), ["os.open(os.devnull, os.O_WRONLY)"])
        self.assertEqual(writes_in(self.py, None), ["os.open(os.devnull, os.O_WRONLY)"] * 2)  # each: os.devnull only
        code = re.sub(r"//[^\n]*", "", self.mod)  # the mod's code, its comments taken out
        for bad in (r"\bkill\b", r"\bsignal\s*\(", r"\brenice\b", r"\$\.process\.(?!run\b)\w+"):
            self.assertIsNone(re.search(bad, code, re.I), bad)
        for bad in ("method=\"post\"", "<form", "<button"):
            self.assertNotIn(bad, self.page.lower(), bad)  # no line or button of the page acts on the machine

    def test_INV1_a_write_at_the_files_top_level_beside_the_floors_is_seen(self):
        """None in INV1's writers stands for the file's top level, where the first act and the floor's check each open
        os.devnull: any other write there (here a planted os.remove) is seen by the same check and refused, never let
        through by None."""
        planted = self.py + "\nos.remove('planted')\n"
        self.assertEqual(writes_in(planted, None), ["os.open(os.devnull, os.O_WRONLY)"] * 2 + ["os.remove('planted')"])

    def test_INV4_no_read_names_a_browsers_profile(self):
        for bad in ("mozilla", "firefox", "google-chrome", "chromium", "places.sqlite", "cookies", "local state",
                    "history", "safari", "bookmarks", "sessionstore", "brave", "microsoft-edge", "opera"):
            for s in drawn_strings(self.py):
                self.assertIsNone(re.search(r"\b" + re.escape(bad) + r"\b", s.lower()), (bad, s[:80]))

    def test_INV5_the_tool_opens_no_connection_but_its_own_pages_check_on_the_loopback_address(self):
        imported = set()
        for n in ast.walk(ast.parse(self.py)):
            if isinstance(n, ast.Import):
                imported |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module:
                imported.add(n.module.split(".")[0])
        self.assertEqual(imported & {"urllib", "http", "ftplib", "smtplib", "xmlrpc", "requests", "ssl", "ftplib",
                                     "telnetlib", "imaplib", "poplib", "asyncio"}, set())
        named = [c for _, c in calls(self.py)]
        for bad in ("socket.socket", "getaddrinfo", "gethostbyname"):
            self.assertNotIn(bad, named, bad)
        self.assertEqual([c for c in named if c.endswith(".connect") or c.endswith(".connect_ex")], [])
        made = [(fn, c) for fn, c in calls(self.py) if c.endswith("create_connection")]
        self.assertEqual(made, [("_own_check", "socket.create_connection")])
        self.assertIn('socket.create_connection(("127.0.0.1", self.port), timeout=2)', self.py)

    def test_INV5_the_manifest_declares_that_the_plugin_needs_no_host(self):
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertEqual(manifest.get("network"), {"hosts": []})  # the author's word that no part needs a host

    def test_INV6_no_drawn_line_says_safe_clean_protected_or_the_like(self):
        words = re.compile(r"\b(safe|clean|protected|no issues|zombie|rogue|malware|threat|infected)\b", re.I)
        for s in drawn_strings(self.py):
            self.assertIsNone(words.search(s), s[:80])
        for name, src in (("register.tsx", self.mod), ("index.html", self.page)):
            said = re.findall(r"'[^'\n]*'|\"[^\"\n]*\"|`[^`\n]*`", src)
            for s in said:
                self.assertIsNone(words.search(s), (name, s[:80]))

    def test_INV13_no_code_names_claude_codes_own_settings_or_login_files(self):
        """The one exception (row D188, the maintainer's word of 2026-12-22): update_switch reads the person's settings
        for whether this plugin's updates are on; nowhere else is the file named, and that road writes nothing."""
        self.assertEqual(settings_named(self.py), [])
        self.assertEqual(settings_road_calls(self.py), [])
        self.assertNotIn("settings.json", self.mod)
        second = self.py + '\n\ndef other():\n    return read_text("/", "settings.json")\n'
        self.assertEqual(settings_named(second), ["other"])  # the reading itself: a second function, the top level,
        self.assertEqual(settings_named(self.py + '\nNAMED = "x/settings.json"\n'), [None])
        head = "def update_switch(folder, env):\n"
        self.assertEqual(self.py.count(head), 1)
        for bad in ('open(folder, "w")', "write_whole(folder, '{}')", "os.remove(folder)"):  # and a write on the road
            self.assertEqual(settings_road_calls(self.py.replace(head, head + f"    {bad}\n")), [bad.split("(")[0]])
        for src in (self.py, self.mod):
            for bad in ("settings.local.json", ".credentials.json", "keybindings.json",
                        "hasTrustDialogAccepted", "hasCompletedOnboarding", "theme"):
                self.assertNotIn(bad, src, bad)


    def test_INV10_no_code_names_claude_codes_status_line_setting(self):
        # the one name allowed is the mod's own drawing place below the prompt (G10.18), named once; it reads no setting
        place = "{ component: 'StatusLine' }"
        self.assertEqual(self.mod.count(place), 1)
        for name, src in (("dashboard.py", self.py), ("register.tsx", self.mod.replace(place, "")), ("index.html", self.page)):
            self.assertIsNone(re.search(r"status_?line", src, re.I), name)

    def test_INV1_every_call_into_a_system_library_is_on_the_written_list(self):
        rest, windows = outside(self.py, "_Win")  # the Windows layer's own list is the next test's
        self.assertIn("class _Win", windows)
        used, wrong = system_calls(rest)
        self.assertEqual(wrong, [])
        self.assertEqual(used, {(lib, f) for lib, fs in SYSTEM_CALLS.items() for f in fs})  # none more, none left on the list unused
        lib = 'import ctypes\nlib = ctypes.CDLL("/usr/lib/libproc.dylib")\n'
        self.assertEqual(system_calls(lib + "lib.proc_pidpath(1)"), ({("/usr/lib/libproc.dylib", "proc_pidpath")}, []))
        self.assertEqual(system_calls(lib + "lib.proc_terminate(1)")[0], {("/usr/lib/libproc.dylib", "proc_terminate")})  # seen: not on the list
        self.assertEqual(system_calls('from ctypes import CDLL as L\nx = L("/usr/lib/other.dylib")\nx.kill(1)')[0], {("/usr/lib/other.dylib", "kill")})
        for bad in (lib + 'getattr(lib, "proc_" + "terminate")(1)', lib + 'lib["kill"](1)', lib + "other = lib\nother.kill(1)",
                    'import ctypes\np = "/usr/lib/x"\nlib = ctypes.CDLL(p)', 'import ctypes\nlib = ctypes.CDLL("/usr/lib/" + "x")',
                    "import ctypes\nlib = ctypes.CDLL(None)", 'import ctypes\nctypes.CDLL("/usr/lib/x").kill(1)',
                    'import ctypes\nlib = ctypes.cdll.LoadLibrary("/usr/lib/x")', 'from ctypes import cdll\ncdll.x.kill(1)',
                    'import ctypes\nlib = ctypes.PyDLL("/usr/lib/x")', "import ctypes as c\nc.pythonapi.x()", "import ctypes\nctypes.windll.kernel32.x()",
                    'import ctypes\ngetattr(ctypes, "CDLL")("/usr/lib/x")', 'import ctypes.util\nctypes.util.find_library("x")',
                    '__import__("ctypes").CDLL("/usr/lib/x")', lib + 'lib = ctypes.CDLL("/usr/lib/y")\nlib.kill(1)'):
            self.assertNotEqual(system_calls(bad)[1], [], bad)

    def test_INV1_every_call_of_the_windows_layer_into_a_system_library_is_on_the_written_list(self):
        used, wrong = windows_calls(outside(self.py, "_Win")[1])
        self.assertEqual(wrong, [])
        self.assertEqual({lib: {f for x, f in used if x == lib} for lib, _ in used}, WINDOWS_CALLS)
        head = "class _Win:\n    def x(self):\n        c = self.c\n        "
        self.assertEqual(windows_calls(head + "self.k32.TerminateProcess(1, 1)"), ({("kernel32", "TerminateProcess")}, []))
        self.assertEqual(windows_calls(head + 'c.WinDLL("ntdll").NtSuspendProcess(1)'), ({("ntdll", "NtSuspendProcess")}, []))
        self.assertEqual(windows_calls(head + 'a, u = self.adv, c.WinDLL("user32")\n        u.ExitWindowsEx(1); a.RegSetValueExW(1)'),
                         ({("user32", "ExitWindowsEx"), ("advapi32", "RegSetValueExW")}, []))
        handed = head + "k = self.k32\n        self.y(1, k)\n    def y(self, n, z):\n        z.TerminateProcess(n, 1)"
        self.assertEqual(windows_calls(handed), ({("kernel32", "TerminateProcess")}, []))
        for bad in ("p = 'user32'\n        c.WinDLL(p).x(1)", "k = self.k32\n        k['TerminateProcess'](1)",
                    "getattr(self.k32, 'Terminate' + 'Process')(1)", "k = self.k32\n        getattr(k, 'x')(1)",
                    "c.windll.user32.ExitWindowsEx(1)", "k = self.k32\n        return [k]",
                    "k = self.k32\n        elsewhere(k)"):
            self.assertNotEqual(windows_calls(head + bad)[1], [], bad)

    def test_INV11_every_import_is_on_the_written_out_list_of_the_standard_library(self):
        allowed = {"base64", "calendar", "ctypes", "datetime", "errno", "fcntl", "msvcrt", "hashlib", "hmac", "ipaddress", "json", "os", "plistlib",
                   "pwd", "re", "secrets", "shlex", "shutil", "signal", "socket", "socketserver", "stat", "subprocess",
                   "sys", "threading", "time", "unicodedata", "winreg", "xml"}  # each read in the standard library's own list
        imported = {v.split(".")[0] for v in aliases(ast.parse(self.py)).values()}
        self.assertEqual(imported - allowed, set())
        if hasattr(sys, "stdlib_module_names"):  # Python 3.10 and newer: the list is the library's own
            self.assertEqual(allowed - set(sys.stdlib_module_names), set())

if __name__ == "__main__":
    import finish
    finish.main()
