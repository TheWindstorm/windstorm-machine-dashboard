"""The invariants' own scans: each a floor, read from the source, for a part no other test holds. An invariant's row
names these together with the tests of the genes that hold its other parts; a row claims no more than its tests hold."""
import ast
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


def calls(src):
    """(enclosing function, called name) of every call in the tool's source."""
    out = []

    def walk(node, fn=None):
        for ch in ast.iter_child_nodes(node):
            f = ch.name if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else fn
            if isinstance(ch, ast.Call):
                out.append((fn, ast.unparse(ch.func)))
            walk(ch, f)
    walk(ast.parse(src))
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


class Invariants(unittest.TestCase):
    def setUp(self):
        self.py = text("scripts", "dashboard.py")
        self.mod = text("hooks", "register.tsx")
        self.page = text("page", "index.html")

    def test_INV1_no_code_ends_signals_or_renices_a_process_and_every_write_is_in_the_state_folders_writers(self):
        acts = [(fn, c) for fn, c in calls(self.py)
                if re.fullmatch(r"os\.(kill|killpg|nice|setpriority|setpgid|setsid)|signal\.(pthread_kill|raise_signal)"
                                r"|shutil\.(rmtree|move|copy\w*|chown)|os\.(rmdir|removedirs|chown|lchown|truncate|utime)", c)]
        self.assertEqual(acts, [])
        self.assertEqual({c for _, c in calls(self.py) if c.startswith("signal.")}, {"signal.signal"})  # a handler only
        writers = {fn for fn, c in calls(self.py)
                   if c in ("os.unlink", "os.remove", "os.replace", "os.rename", "os.makedirs", "os.mkdir", "os.chmod",
                            "os.write", "os.ftruncate")
                   or (c == "os.open" and fn != "read_text")}
        # every one of these writes only under the skill's own state folder; a new writer is read before it joins
        self.assertEqual(writers, {"write_whole", "clear_litter", "own_folder", "log", "collect", "read_usage"})
        code = re.sub(r"//[^\n]*", "", self.mod)  # the mod's code, its comments taken out
        for bad in (r"\bkill\b", r"\bsignal\s*\(", r"\brenice\b", r"\$\.process\.(?!run\b)\w+"):
            self.assertIsNone(re.search(bad, code, re.I), bad)
        for bad in ("method=\"post\"", "<form", "<button"):
            self.assertNotIn(bad, self.page.lower(), bad)  # no line or button of the page acts on the machine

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


if __name__ == "__main__":
    import finish
    finish.main()
