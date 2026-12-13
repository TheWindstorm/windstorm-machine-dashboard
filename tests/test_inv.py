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
        for src in (self.py, self.mod):
            for bad in ("settings.json", "settings.local.json", ".credentials.json", "keybindings.json",
                        "hasTrustDialogAccepted", "hasCompletedOnboarding", "theme"):
                self.assertNotIn(bad, src, bad)


    def test_INV10_no_code_names_claude_codes_status_line_setting(self):
        for name, src in (("dashboard.py", self.py), ("register.tsx", self.mod), ("index.html", self.page)):
            self.assertIsNone(re.search(r"status_?line", src, re.I), name)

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
