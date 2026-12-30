"""The strand checks: the plan, PROMISES.json and the tests agree.

Standard library only. Run: python tests/test_strand.py -v

- Every test the plan names exists, and every codon test has a codon in the plan.
- No codon is used for two claims.
- PROMISES.json: a version is refused while a row due in it has no test, and the version after it is refused
  until the row says where it was proven on a real machine.

Until the plan exists (it comes in its own pull request) the plan is read as empty, so these checks pass only
while no row and no codon test exists either.
"""
import ast
import atexit
import collections
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402  G14.3: first, so no test here reaches this machine
import marks  # noqa: E402  G14.12: a test that cannot run on Windows says so
from marks import MARKS, _call_name, read_marks  # noqa: E402  one reader of the marks, shared with windows_alone.py
import version_lines  # noqa: E402  G14.9: the one reader of the version

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLAN = os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md")
TESTS = os.path.join(ROOT, "tests")


def fread(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def plan_text():
    return fread(PLAN) if os.path.exists(PLAN) else ""


def version_in(root):
    """G14.9: the version a tree states, read in each of its three places. Returns (version, problems): an absent or
    unreadable place, a text that is no version, places that differ, and 0.0.0 in a tree that offers an install are
    problems; a tree with a problem has no version and the gate refuses it. Decided from the tree alone."""
    problems, stated = [], {}
    def tool():
        return version_lines.found("scripts/dashboard.py", fread(os.path.join(root, "scripts", "dashboard.py"))).group(1)
    def mod():
        return version_lines.found("hooks/register.tsx", fread(os.path.join(root, "hooks", "register.tsx"))).group(1)
    for place, read in (("plugin.json", lambda: jload(os.path.join(root, ".claude-plugin", "plugin.json"))["version"]),
                        ("dashboard.py", tool), ("register.tsx", mod)):
        try:
            text = read()
            if not isinstance(text, str) or not re.fullmatch(version_lines.SHAPE, text):
                problems.append(f"the version in {place} is not a version")
            stated[place] = text
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as e:
            problems.append(f"the version in {place} could not be read ({type(e).__name__})")
    if not problems and len(set(stated.values())) > 1:
        problems.append("the places that state the version differ: " + ", ".join(f"{k} {w}" for k, w in stated.items()))
    if not problems and stated["plugin.json"] == "0.0.0":
        try:
            readme = fread(os.path.join(root, "README.md"))
        except OSError as e:
            problems.append(f"README.md could not be read ({type(e).__name__}), so whether the tree offers an install is not known")
        else:
            if re.search(r"^#+\s*install", readme, re.M | re.I):
                problems.append("the version is 0.0.0 in a tree whose README has an install section")
    if problems:
        return None, problems
    return tuple(int(x) for x in stated["plugin.json"].split(".")), []


NOT_RELEASED = "Not released (0.0.0): not for installing"
RELEASE_NAMED = re.compile(r"wait for the release tagged v[0-9]+\.[0-9]+\.[0-9]+")


def skill_description(text):
    """The description of a SKILL.md's frontmatter: plain, or single-quoted with '' for a quote mark."""
    head = text.split("---")[1] if text.startswith("---") else ""
    m = re.search(r"^description: '((?:[^']|'')*)'[ \t]*$", head, re.M)
    if m:
        return m.group(1).replace("''", "'")
    m = re.search(r"^description: (.*)$", head, re.M)
    return m.group(1) if m else None


def unreleased_words(root):
    """G14.10: while a tree's version is 0.0.0, the manifest's description, the skill's description and the README's
    status line (a paragraph of its own before the first section) each begin with the words that it is not released
    and name the release to wait for; at any other version none of the three carries those words. Returns problems."""
    try:
        manifest = jload(os.path.join(root, ".claude-plugin", "plugin.json"))
        version, described = manifest["version"], manifest["description"]
        skill = skill_description(fread(os.path.join(root, "skills", "windstorm-machine-dashboard", "SKILL.md")))
        readme = fread(os.path.join(root, "README.md"))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return [f"the three texts could not be read ({type(e).__name__})"]
    paragraphs = readme.split("\n## ")[0].split("\n\n")
    status = [p for p in paragraphs if p.startswith("**" + NOT_RELEASED)]
    texts = {"plugin.json": described if isinstance(described, str) else "", "SKILL.md": skill or "",
             "README.md": status[0] if status else ""}
    problems = []
    if version == "0.0.0":
        for place, text in texts.items():
            if not text.lstrip("*").startswith(NOT_RELEASED):
                problems.append(f"{place} does not begin by saying it is not released")
            elif not RELEASE_NAMED.search(" ".join(text.split())):
                problems.append(f"{place} says it is not released but names no release to wait for")
    else:
        for place, text in (("plugin.json", texts["plugin.json"]), ("SKILL.md", texts["SKILL.md"]), ("README.md", readme)):
            if NOT_RELEASED in " ".join(text.split()):
                problems.append(f"{place} still says it is not released, at {version}")
    return problems


def gate_of(root, rows, passed) -> list:
    """The gate's one decision for a tree: its version, then its rows. Empty is a pass."""
    ver, problems = version_in(root)
    return problems if problems else gate_findings(rows, ver, passed)


def release_places(root) -> list:
    """G14.9: the places that name the release, each against the version the tree states: the CHANGELOG's heading
    (with its day), the README's status line, the repository's own catalog and the typed lines' tag. Empty is a pass."""
    number_read, problems = version_in(root)
    if problems:
        return problems
    out, ver = [], ".".join(map(str, number_read))
    heads = re.findall(r"^## ([0-9]+\.[0-9]+\.[0-9]+)(?: \(([^)\n]*)\))?$", fread(os.path.join(root, "CHANGELOG.md")), re.M)
    mine = [day for number, day in heads if number == ver]
    if len(mine) != 1 or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", mine[0]):
        out.append(f"CHANGELOG.md has no one heading '## {ver} (its day)'")
    elif any(v(number) > number_read and day != "not yet released" for number, day in heads):
        out.append(f"CHANGELOG.md dates a version above {ver}")
    if re.findall(r"^\*\*Status: ([0-9]+\.[0-9]+\.[0-9]+)[.,]", fread(os.path.join(root, "README.md")), re.M) != [ver]:
        out.append(f"README.md's status line does not say {ver}")
    refs = [p["source"]["ref"] for p in jload(os.path.join(root, ".claude-plugin", "marketplace.json"))["plugins"]]
    if refs not in ([f"v{ver}"], [f"walk-{ver}"]):
        out.append(f"the repository's own catalog (.claude-plugin/marketplace.json) does not pin v{ver}")
    tag = re.search(r'^TAG = "([^"]*)"', fread(os.path.join(root, "tests", "typed_lines.py")), re.M)
    if not tag or tag.group(1) != f"v{ver}":
        out.append(f"tests/typed_lines.py's TAG is not v{ver}")
    return out


def tree_at(versions, readme, drop=(), raw=None):
    """A made tree: the three places with these versions (plugin.json, dashboard.py, register.tsx), a README unless None."""
    import tempfile
    root = tempfile.mkdtemp()
    for d in (".claude-plugin", "scripts", "hooks"):
        os.mkdir(os.path.join(root, d))
    files = {("manifest", ".claude-plugin/plugin.json"): raw if raw is not None else json.dumps({"version": versions[0]}),
             ("tool", "scripts/dashboard.py"): f'VERSION = "{versions[1]}"\n',
             ("mod", "hooks/register.tsx"): f"const VERSION = '{versions[2]}'\n"}
    for (key, path), text in files.items():
        if key not in drop:
            with open(os.path.join(root, *path.split("/")), "w", encoding="utf-8") as f:
                f.write(text)
    if readme is not None:
        with open(os.path.join(root, "README.md"), "w", encoding="utf-8") as f:
            f.write(readme)
    return root


def all_test_names():
    names = set()
    for name in sorted(os.listdir(TESTS)):
        if name.startswith("test_") and name.endswith(".py"):
            names |= set(re.findall(r"def (test_[A-Za-z0-9_]+)\(", fread(os.path.join(TESTS, name))))
    return names


def collect(path: str) -> list:
    """The tests the unittest runner collects from one file: what `python <file>` would run."""
    loader = unittest.TestLoader()
    suite = loader.discover(os.path.dirname(path), pattern=os.path.basename(path), top_level_dir=os.path.dirname(path))
    out, todo = [], [suite]
    while todo:
        s = todo.pop()
        for x in s:
            (todo.append(x) if isinstance(x, unittest.TestSuite) else out.append(x))
    return out


def tests_that_ran(tests_dir: str = TESTS) -> set:
    """G14.1: names of the tests the runner collects AND runs to a pass. A name found only as text is not a test.

    This file's own tests are counted when collected: they are running now, and a failure among them fails the run.
    Every other test file is run here, in this process, with its output kept quiet.
    """
    ran = set()
    for name in sorted(os.listdir(tests_dir)):
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        tests = collect(os.path.join(tests_dir, name))
        if os.path.abspath(os.path.join(tests_dir, name)) == os.path.abspath(__file__):
            ran |= {t._testMethodName for t in tests}
            continue

        class Passed(unittest.TestResult):
            def __init__(self):
                super().__init__()
                self.passed = []

            def addSuccess(self, test):
                super().addSuccess(test)
                self.passed.append(test)

        res = Passed()
        with open(os.devnull, "w", encoding="utf-8") as dn, contextlib.redirect_stdout(dn), \
                contextlib.redirect_stderr(dn):
            unittest.TestSuite(tests).run(res)
        ran |= {t._testMethodName for t in res.passed}
        for test, why in res.skipped:  # an honest skip is "not run here", never a pass
            NOT_RUN_HERE.append(f"{name}: {test._testMethodName} ({why})")
    return ran


NOT_RUN_HERE: list = []


def defined_twice(path: str) -> list:
    """G14.1: test names a file defines more than once. A later twin hides the real body, and its name still passes."""
    seen = collections.Counter(n.name for n in ast.walk(ast.parse(fread(path)))
                               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test"))
    return sorted(k for k, c in seen.items() if c > 1)


def _names_nothing(node) -> bool:
    """An expression that names nothing of the machine (no name, attribute or call in it): a constant in disguise."""
    return not any(isinstance(n, (ast.Name, ast.Attribute, ast.Call)) for n in ast.walk(node))


def _skips(stmts) -> bool:
    for st in stmts:
        if isinstance(st, ast.Return):
            return True
        if isinstance(st, ast.Expr) and isinstance(st.value, ast.Call) and _call_name(st.value) == "skipTest":
            return True
        if isinstance(st, ast.Raise) and st.exc is not None and _call_name(st.exc) == "SkipTest":
            return True
    return False


def disguised_skips(path: str) -> list:
    """G14.5: tests that skip or end whatever the machine: an unconditional skip mark, a skipIf or skipUnless whose
    condition names nothing of the machine, a return or a skipTest as the first thing the test does (after its
    docstring), or under an if whose condition names nothing of the machine. Only a skip on a condition of the
    machine (the wrong system, a program not found) is "not run here"; these are refused, whatever their reason."""
    out = []
    for fn in ast.walk(ast.parse(fread(path))):
        if not (isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith("test")):
            continue
        for dec in fn.decorator_list:
            name = _call_name(dec)
            if name == "skip" or (name in ("skipIf", "skipUnless") and isinstance(dec, ast.Call) and dec.args
                                  and _names_nothing(dec.args[0])):
                out.append(f"{fn.name}: a skip mark that holds whatever the machine")
        body = fn.body[1:] if (fn.body and isinstance(fn.body[0], ast.Expr)
                               and isinstance(fn.body[0].value, ast.Constant)
                               and isinstance(fn.body[0].value.value, str)) else fn.body
        first = body[0] if body else None
        if first is not None and _skips([first]):
            out.append(f"{fn.name}: it returns or skips before its first line")
        for st in body:
            if isinstance(st, ast.If) and _names_nothing(st.test) and (_skips(st.body) or _skips(st.orelse)):
                out.append(f"{fn.name}: a return or skip under an if that names nothing of the machine")
    return sorted(set(out))


_RAN = None


def ran_here() -> set:
    global _RAN
    if _RAN is None:
        _RAN = tests_that_ran()
    return _RAN


def v(s):
    return tuple(int(x) for x in s.split("."))


OPENINGS = ("By the maintainer's word, ", "By the owner's word, ")


def filed_text(r) -> str:
    return (r.get("filed") or "").strip()


def filed_problem(r) -> str:
    """G14.2: a filed row's text opens with whose word it was and the date, or it is refused."""
    t = filed_text(r)
    if not t:
        return ""
    m = re.match(r"^(By the maintainer's word, |By the owner's word, )(\d{4}-\d{2}-\d{2}): waits for a real report\.", t)
    if not m:
        return f"{r['id']}: 'filed' must begin with one of {OPENINGS}, a date, and 'waits for a real report.'"
    if r.get("owner") == "person" and m.group(1) != "By the owner's word, ":
        return f"{r['id']}: a row the person saw is filed only by the owner's word"
    return ""


def is_proven(r) -> bool:
    """G14.2: proven only with a 'proven' line AND nothing in 'proof_owed'. Words in the line decide nothing."""
    return bool((r.get("proven") or "").strip()) and not (r.get("proof_owed") or "").strip()


def tests_of(r):
    """A row's 'test': one test's name, or a list of names; None when it is neither (a finding of its own)."""
    t = r.get("test")
    if t in ("", None, []):
        return []
    if isinstance(t, str):
        return [t]
    if isinstance(t, list) and all(isinstance(x, str) and x.startswith("test") for x in t):
        return t
    return None


def opens_left_open(src):
    """The lines where open() is called and its file used at once, never bound to a name or a with, so never closed
    by the code; open(p, "w").close(), which makes an empty file and closes it, is not one."""
    return sorted({n.lineno for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Attribute) and n.attr != "close"
                   and isinstance(n.value, ast.Call) and isinstance(n.value.func, ast.Name) and n.value.func.id == "open"})


def text_calls_without_encoding(text):
    """G14.12: the lines of the calls that open a file for text with no encoding: open() and os.fdopen() with no
    binary mode written out, a Path's read_text() and write_text(). os.open (bytes) and the tool's own
    read_text(root, path) are not such calls."""
    out = []
    for call in ast.walk(ast.parse(text)):
        if not isinstance(call, ast.Call):
            continue
        f, kw = call.func, {k.arg for k in call.keywords if k.arg}
        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
        if "encoding" in kw:
            continue
        if (name == "open" and isinstance(f, ast.Name)) or (name == "fdopen" and isinstance(f, ast.Attribute)):
            mode = call.args[1] if len(call.args) > 1 else next((k.value for k in call.keywords if k.arg == "mode"),
                                                                None)
            if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value:
                continue
            out.append(call.lineno)
        elif isinstance(f, ast.Attribute) and ((name == "read_text" and not call.args)
                                               or (name == "write_text" and len(call.args) == 1)):
            out.append(call.lineno)
    return sorted(out)


PLATFORMS = ("win32", "darwin", "linux")


def problem_of_test_on(r):
    """G14.16: a row's test_on, where it has one, is a map of win32, darwin or linux to one test's name, and the
    row keeps its 'test' (test_on never empties a row). The problem in one line, or "" where there is none."""
    if "test_on" not in r:
        return ""
    t = r["test_on"]
    if not isinstance(t, dict) or not t:
        return f"{r['id']}: its 'test_on' is not a map of a platform to a test"
    bad = sorted(k for k in t if k not in PLATFORMS)
    if bad:
        return f"{r['id']}: its 'test_on' has a key that is not win32, darwin or linux: {', '.join(map(str, bad))}"
    odd = [x for x in t.values() if not (isinstance(x, str) and x.startswith("test"))]
    if odd:
        return f"{r['id']}: its 'test_on' names something that is not a test: {odd[0]}"
    if not tests_of(r):
        return f"{r['id']}: test_on never empties a row: its 'test' is empty"
    return ""


def asked_of(r, platform):
    """The tests the gate asks of a row on this platform: its test_on's name where test_on names the platform
    (G14.16), else its 'test'."""
    on = r.get("test_on")
    if isinstance(on, dict) and platform in on:
        return [on[platform]]
    return tests_of(r)


def said_of_test_on(rows, passed, platform) -> list:
    """G14.16: the log's one line for each row whose test_on names this platform."""
    return [f"{r['id']} on {platform}: asked {r['test_on'][platform]} (test_on), "
            + ("passed" if r["test_on"][platform] in passed else "did not pass")
            for r in rows if not problem_of_test_on(r) and isinstance(r.get("test_on"), dict) and platform in r["test_on"]]


def gate_findings(rows, version_now, passed, not_run=frozenset(), platform=sys.platform) -> list:
    """The ONE function that decides. Every finding is one line; an empty list is a pass. `not_run`: tests a mark
    keeps from running on this machine (G14.12, held by mark_findings): not run here, never a pass, never proven.
    `platform`: where test_on names it, the row's test there is that one (G14.16)."""
    out = []
    for r in rows:
        p = filed_problem(r) or problem_of_test_on(r)
        if p:
            out.append(p)
            continue
        named = asked_of(r, platform)
        if named is None:
            out.append(f"{r['id']}: its 'test' is neither a test's name nor a list of names")
            continue
        filed, built = bool(filed_text(r)), bool(named)
        for t in named:  # a row with several tests is built only when every one of them ran and passed
            if t not in passed and t not in not_run:
                out.append(f"{r['id']}: its test {t} was not collected or did not pass")
        if filed and not built:
            continue  # G14.2: an unbuilt filed row is due in no version
        if named and all(t in not_run for t in named if t not in passed) and any(t in not_run for t in named):
            pass  # G14.12: its tests that did not run here are marked: not run here, and never proven by it
        elif v(r["ship_in"]) <= version_now and not built:
            out.append(f"{r['id']} is due in {r['ship_in']} and has no test that ran and passed")
        owed = (r.get("proof_owed") or "").strip()
        if v(r["ship_in"]) < version_now and not filed and not is_proven(r):
            out.append(f"{r['id']} shipped in {r['ship_in']} and is not proven on a real machine"
                       + (f"; still owed: {owed}" if owed else ""))
        due = r.get("proof_due")  # G14.2: the version whose tag waits for this row's proof; absent, as before
        if due is None:
            continue
        if not isinstance(due, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", due):
            out.append(f"{r['id']}: its 'proof_due' is not a version")
        elif v(due) <= version_now and not filed and not is_proven(r):
            out.append(f"{r['id']}: the tag of {due} and every later one waits for its proof, and it is not proven"
                       + (f"; still owed: {owed}" if owed else ""))
    return out


WINDOWS_DUE = "0.2.0"


def mark_findings(rows, version_now, marks, test_names, passed, on_windows) -> list:
    """G14.12 (the maintainer's ruling of 2026-12-03): every mark held. No test of a row whose promise names Windows
    carries one, by itself or by its file; a not-yet mark names a row there, open, due 0.2.0 and not built here, and
    none is left from 0.2.0; a Unix mark's Windows twin is a test, and from 0.2.0 it passes on Windows."""
    out, by_id = [], {r["id"]: r for r in rows}
    windows = {t: r["id"] for r in rows if re.search(r"\bWindows\b", r.get("promise", "")) for t in (tests_of(r) or [])}
    for t, m in sorted(marks.items()):
        if m["kind"] == "win":  # Windows' own subject: it may prove a Windows row; it counts only by its pass there
            if m.get("twin") and m["twin"] not in test_names:
                out.append(f"{t}: its Unix twin {m['twin']} is not a test")
            elif m.get("twin") and not on_windows and m["twin"] not in passed:
                out.append(f"{t}: its Unix twin {m['twin']} did not pass here")
            continue
        if t in windows:
            out.append(f"{t} proves {windows[t]}, a Windows row: no mark" + (" (its whole file is marked)" if m.get("whole") else ""))
            continue
        if m["kind"] == "yet":
            if version_now >= v(WINDOWS_DUE):
                out.append(f"{WINDOWS_DUE} reads Windows: no test is marked not on Windows yet ({t})")
                continue
            r = by_id.get(m["row"])
            if r is None:
                out.append(f"{t}: its mark names no row {m['row']}")
            elif r["ship_in"] != WINDOWS_DUE:
                out.append(f"{t}: its mark names {m['row']}, but {m['row']} is due in {r['ship_in']}, not {WINDOWS_DUE}")
            elif is_proven(r) or filed_text(r):
                out.append(f"{t}: its mark names {m['row']}, but {m['row']} is " + ("proven" if is_proven(r) else "filed"))
            elif tests_of(r) and all(x in passed for x in tests_of(r)):
                out.append(f"{t}: its mark names {m['row']}, but {m['row']} is built here")
        elif m.get("twin"):
            if m["twin"] not in test_names:
                out.append(f"{t}: its Windows twin {m['twin']} is not a test")
            elif version_now >= v(WINDOWS_DUE) and on_windows and m["twin"] not in passed:
                out.append(f"{t}: its Windows twin {m['twin']} did not pass here")
    return out


def not_run_of(marks, on_windows) -> set:
    """The tests the marks keep from running on this system: on Windows the two marks that keep a test from Windows;
    elsewhere windows_only (the maintainer's ruling of 2026-12-05). Not run here, never a pass, never proven."""
    return {t for t, m in marks.items() if (m["kind"] == "win") != bool(on_windows)}


def not_run_here() -> set:
    """The tests a mark keeps from running here (held by mark_findings)."""
    return not_run_of(read_marks()[0], os.name == "nt")


def gate_rows_said(found) -> str:
    """The gate's findings in one line the run's log carries whole: every row named, sorted by its number, and any
    finding that names no row after them (a diff of the findings is cut after the first)."""
    rows = {x.split(":")[0] for x in found if re.match(r"D[0-9]+:", x)}
    other = [x for x in found if not re.match(r"D[0-9]+:", x)]
    said = "the gate's rows: " + (", ".join(sorted(rows, key=lambda r: int(r[1:]))) or "none")
    return said + ("; and: " + "; ".join(other) if other else "")


class Promises(unittest.TestCase):
    """A lesson is a gate, not a note."""

    def setUp(self):
        self.doc = jload(os.path.join(ROOT, "PROMISES.json"))
        self.rows = self.doc["rows"]
        self.tests = ran_here()
        self.plan = plan_text()

    def test_PROMISES_every_row_is_whole_and_its_codon_is_in_the_plan(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(len(ids), len(set(ids)), "two rows share an id")
        for r in self.rows:
            for k in ("id", "seen", "promise", "codon", "owner", "first_ship_in", "ship_in"):
                self.assertTrue(r.get(k), f"{r.get('id')}: '{k}' is empty")
            self.assertIn(r["owner"], ("person", "maintainer"), r["id"])
            self.assertRegex(self.plan, r"(?m)^\| " + re.escape(r["codon"]) + r" \|",
                             f"{r['id']}: codon {r['codon']} is not in the plan")

    def test_PROMISES_a_lesson_not_taken_is_written_down_with_its_reason(self):
        for d in self.doc.get("declined", []):
            self.assertTrue(d.get("heard") and d.get("why"), "a declined lesson needs what was heard and why it was not taken")

    def test_G14_9_the_gate_reads_its_version_from_the_tree_or_it_fails(self):
        """Each case is a tree made here; the gate's own decision is asked, as the real one is."""
        row = lambda **k: dict({"id": "X1", "seen": "s", "promise": "p", "codon": "G1.1", "owner": "maintainer",
                                "first_ship_in": "0.1.0", "ship_in": "0.1.0", "test": "", "proven": "", "filed": ""}, **k)
        built = row(test="test_here")
        tree = lambda v=("0.1.0",) * 3, readme="# x\n", drop=(), raw=None: gate_of(
            tree_at(v, readme, drop, raw), [built], {"test_here"})
        cases = [
            ("all 0.0.0, no install section: nothing is offered, nothing is asked", tree(("0.0.0",) * 3), False),
            ("all 0.1.0, built", tree(), False),
            ("the manifest taken away", tree(drop=("manifest",)), True),
            ("the manifest unreadable", tree(raw="{ not json"), True),
            ("the manifest with no version", tree(raw="{}"), True),
            ("the manifest with a version that is no version", tree(raw='{"version": "soon"}'), True),
            ("the tool's line taken away", tree(drop=("tool",)), True),
            ("the mod's line taken away", tree(drop=("mod",)), True),
            ("the manifest behind", tree(("0.0.0", "0.1.0", "0.1.0")), True),
            ("the tool behind", tree(("0.1.0", "0.0.0", "0.1.0")), True),
            ("the mod behind", tree(("0.1.0", "0.1.0", "0.0.0")), True),
            ("all 0.0.0 with an install section", tree(("0.0.0",) * 3, "# x\n\n## Install\n"), True),
            ("all 0.0.0 and no readme", tree(("0.0.0",) * 3, None), True),
            ("a row due in 0.1.0, not built", gate_of(tree_at(("0.1.0",) * 3, "# x\n"), [row()], set()), True),
            ("a row shipped in 0.1.0, tree 0.2.0, no proven line, no filed word", gate_of(tree_at(("0.2.0",) * 3, "# x\n"), [built], {"test_here"}), True),
            ("the same, the tree 0.1.0: not yet owed", gate_of(tree_at(("0.1.0",) * 3, "# x\n"), [built], {"test_here"}), False),
        ]
        for name, got, refused in cases:
            self.assertEqual(bool(got), refused, f"{name}: {got}")

    def test_G14_10_an_unreleased_tree_says_so_in_its_manifest_skill_and_readme_and_a_released_one_does_not(self):
        """This tree first, then trees made here, both ways: at 0.0.0 all three texts say it, at 0.1.0 none does."""
        self.assertEqual(unreleased_words(ROOT), [])
        said = NOT_RELEASED + "; wait for the release tagged v0.1.0."
        plain = "A band above the prompt."
        def tree(version, manifest, skill, readme):
            with tempfile.TemporaryDirectory() as root:
                for d in (".claude-plugin", os.path.join("skills", "windstorm-machine-dashboard")):
                    os.makedirs(os.path.join(root, d))
                with open(os.path.join(root, ".claude-plugin", "plugin.json"), "w", encoding="utf-8") as f:
                    json.dump({"version": version, "description": manifest}, f)
                with open(os.path.join(root, "skills", "windstorm-machine-dashboard", "SKILL.md"), "w",
                encoding="utf-8") as f:
                    f.write("---\nname: windstorm-machine-dashboard\ndescription: '" + skill.replace("'", "''") + "'\n---\n\n# x\n")
                with open(os.path.join(root, "README.md"), "w", encoding="utf-8") as f:
                    f.write("# x\n\n**See it.**\n\n" + readme + "\n\n## What it will be\n\nText.\n")
                return unreleased_words(root)
        marked = "**" + said + "** Do not install it\nfrom main."
        cases = [
            ("0.0.0, all three say it", tree("0.0.0", said + " " + plain, said + " Help's here.", marked), False),
            ("0.0.0, the manifest silent", tree("0.0.0", plain, said, marked), True),
            ("0.0.0, the skill silent", tree("0.0.0", said, plain, marked), True),
            ("0.0.0, the README silent", tree("0.0.0", said, said, "**Status: soon.**"), True),
            ("0.0.0, the words later in the manifest, not first", tree("0.0.0", plain + " " + said, said, marked), True),
            ("0.0.0, no release named", tree("0.0.0", NOT_RELEASED + ".", said, marked), True),
            ("0.1.0, none says it", tree("0.1.0", plain, plain, "**Status: 0.1.0.**"), False),
            ("0.1.0, the manifest still says it", tree("0.1.0", said, plain, "**Status: 0.1.0.**"), True),
            ("0.1.0, the skill still says it", tree("0.1.0", plain, said, "**Status: 0.1.0.**"), True),
            ("0.1.0, the README still says it", tree("0.1.0", plain, plain, marked), True),
        ]
        for name, got, refused in cases:
            self.assertEqual(bool(got), refused, f"{name}: {got}")

    def test_PROMISES_the_gate_passes_this_version(self):
        ver, problems = version_in(ROOT)
        found = problems or gate_findings(self.rows, ver, self.tests, not_run=not_run_here())
        for line in said_of_test_on(self.rows, self.tests, sys.platform):
            print(line, file=sys.stderr)  # G14.16: the log says which test was asked where test_on names this platform
        self.assertEqual(found, [], gate_rows_said(found))  # the log names every row, whatever the diff shows
        for r in self.rows:
            on = r.get("test_on") if isinstance(r.get("test_on"), dict) else {}
            for t in (tests_of(r) or []) + [x for x in on.values() if isinstance(x, str)]:
                self.assertIn(f"`{t}`", self.plan, f"{r['id']}: its test {t} is not named in the plan")

    def test_PROMISES_a_failing_gate_names_every_row_in_its_own_words(self):
        """The run's own log names every row the gate holds, not only the first one a diff shows before it is cut:
        sorted by number, with any finding that names no row said whole after them."""
        found = ["D51: a", "D9: b", "D193: c", "D19: d", "D19: e", "the version could not be read"]
        self.assertEqual(gate_rows_said(found), "the gate's rows: D9, D19, D51, D193; and: the version could not be read")
        self.assertEqual(gate_rows_said([]), "the gate's rows: none")

    def test_PROMISES_a_date_moves_only_with_a_reason_and_a_persons_row_only_by_their_word(self):
        for r in self.rows:
            if r["ship_in"] != r["first_ship_in"]:
                self.assertTrue(r.get("moved_why"), f"{r['id']}: its date moved with no reason written")
                if r["owner"] == "person":
                    self.assertTrue(r.get("moved_by_person"), f"{r['id']}: only the person who saw it can move its date")

    def test_G14_16_test_on_names_a_rows_test_where_one_platform_proves_it_another_way(self):
        """G14.16, each case planted: on the platform test_on names, the gate asks that test instead of 'test', says
        so in one line, and counts only its pass; 'test' stays and is asked everywhere else; a key or a name that is
        not one is a finding; test_on never empties a row."""
        base = {"id": "X1", "seen": "s", "promise": "p", "codon": "G1.1", "owner": "maintainer",
                "first_ship_in": "0.1.0", "ship_in": "0.1.0", "test": "test_unix", "proven": "", "filed": "",
                "test_on": {"win32": "test_win"}}
        row = lambda **k: dict(base, **k)
        ver = v("0.1.0")
        self.assertEqual(gate_findings([row()], ver, {"test_win"}, platform="win32"), [])
        self.assertEqual(gate_findings([row()], ver, {"test_unix"}, platform="win32"),
                         ["X1: its test test_win was not collected or did not pass"])  # on win32 only test_win counts
        self.assertEqual(gate_findings([row()], ver, {"test_unix"}, platform="linux"), [])
        self.assertEqual(gate_findings([row()], ver, {"test_win"}, platform="darwin"),
                         ["X1: its test test_unix was not collected or did not pass"])  # 'test' everywhere else
        self.assertEqual(said_of_test_on([row()], {"test_win"}, "win32"), ["X1 on win32: asked test_win (test_on), passed"])
        self.assertEqual(said_of_test_on([row()], set(), "win32"), ["X1 on win32: asked test_win (test_on), did not pass"])
        self.assertEqual(said_of_test_on([row()], {"test_unix"}, "linux"), [])
        self.assertEqual(gate_findings([row(test_on={"windows": "test_win"})], ver, {"test_unix"}, platform="linux"),
                         ["X1: its 'test_on' has a key that is not win32, darwin or linux: windows"])
        self.assertEqual(gate_findings([row(test_on={"win32": "check_win"})], ver, {"test_unix"}, platform="linux"),
                         ["X1: its 'test_on' names something that is not a test: check_win"])
        self.assertEqual(gate_findings([row(test_on=["test_win"])], ver, {"test_unix"}, platform="linux"),
                         ["X1: its 'test_on' is not a map of a platform to a test"])
        self.assertEqual(gate_findings([row(test="")], ver, {"test_win"}, platform="win32"),
                         ["X1: test_on never empties a row: its 'test' is empty"])
        self.assertEqual(gate_findings([dict(base, test_on=None)], ver, {"test_unix"}, platform="win32"),
                         ["X1: its 'test_on' is not a map of a platform to a test"])  # present means a map
        plain = {k: x for k, x in base.items() if k != "test_on"}
        self.assertEqual(gate_findings([plain], ver, {"test_unix"}, platform="win32"), [])  # absent: as before

    def test_G14_2_the_gate_reads_filed_and_proof_owed_as_the_plan_says(self):
        """G14.2, each case planted: the gate is seen to refuse, and to pass where it must."""
        base = {"id": "X1", "seen": "s", "promise": "p", "codon": "G1.1", "owner": "maintainer",
                "first_ship_in": "0.1.0", "ship_in": "0.1.0", "test": "", "proven": "", "filed": ""}
        ok = "By the maintainer's word, 2026-12-01: waits for a real report. A what-if from reading."
        row = lambda **k: dict(base, **k)
        cases = [
            ("filed without its opening", row(filed="waits for a real report."), (0, 1, 0), True),
            ("filed without a date", row(filed="By the maintainer's word: waits for a real report."), (0, 1, 0), True),
            ("a person's row filed by the maintainer", row(owner="person", filed=ok), (0, 1, 0), True),
            ("unbuilt, due now", row(), (0, 1, 0), True),
            ("unbuilt, due now, filed", row(filed=ok), (0, 1, 0), False),
            ("built, its test did not run", row(test="test_missing", filed=ok), (0, 1, 0), True),
            ("built, shipped earlier, no proven line", row(test="test_here"), (0, 2, 0), True),
            ("the same, filed", row(test="test_here", filed=ok), (0, 2, 0), False),
            ("proven but still owes a part", row(test="test_here", proven="seen on a VM", proof_owed="the Mac half"), (0, 2, 0), True),
            ("words in the proven line decide nothing", row(test="test_here", proven="seen; not proven yet: the Mac"), (0, 2, 0), False),
            ("a field of spaces owes nothing", row(test="test_here", proven="seen", proof_owed="   "), (0, 2, 0), False),
            ("two tests, both ran", row(test=["test_here", "test_also"]), (0, 1, 0), False),
            ("two tests, one did not run", row(test=["test_here", "test_missing"]), (0, 1, 0), True),
            ("two tests, one did not run, filed", row(test=["test_here", "test_missing"], filed=ok), (0, 1, 0), True),
            ("a test field that is not a name", row(test=["test_here", 3]), (0, 1, 0), True),
            ("a test field that is a mapping, not a list", row(test={"test_here": "ran"}), (0, 1, 0), True),
            # proof_due: the version whose tag waits for the proof, and every later one
            ("proof due in this version, no proven line", row(test="test_here", proof_due="0.1.0", proof_owed="the walk"), (0, 1, 0), True),
            ("proof due in an earlier version, no proven line", row(test="test_here", ship_in="0.1.1", first_ship_in="0.1.1", proof_due="0.1.0"), (0, 1, 1), True),
            ("proof due, proven", row(test="test_here", proof_due="0.1.0", proven="seen on the walk"), (0, 1, 0), False),
            ("proof due, proven but still owes", row(test="test_here", proof_due="0.1.0", proven="seen", proof_owed="a part"), (0, 1, 0), True),
            ("proof due, filed", row(test="test_here", proof_due="0.1.0", filed=ok), (0, 1, 0), False),
            ("proof due in a later version", row(test="test_here", proof_due="0.2.0", proof_owed="the walk"), (0, 1, 0), False),
            ("the same row without the field, as today", row(test="test_here", proof_owed="the walk"), (0, 1, 0), False),
            ("proof due before this version is built", row(test="test_here", proof_due="0.1.0", proof_owed="the walk"), (0, 0, 9), False),
            ("a proof_due that is no version", row(test="test_here", proof_due="soon"), (0, 1, 0), True),
            ("a proof_due that is a number", row(test="test_here", proof_due=1), (0, 1, 0), True),
        ]
        for name, r, ver, refused in cases:
            got = gate_findings([r], ver, {"test_here", "test_also"})
            self.assertEqual(bool(got), refused, f"{name}: {got}")


class OneVersion(unittest.TestCase):
    """G14.9, the places a release is named in: each says the version the tree states, so that a release can never
    offer the release before it."""

    def test_G14_9_every_place_that_names_the_release_says_the_trees_version(self):
        self.assertEqual(release_places(ROOT), [])
        # the same question to made trees: right in all places it passes, wrong in any one it names that place
        def made(log="## 0.2.0 (2026-01-02)\n", status="0.2.0", ref="v0.2.0", tag="v0.2.0", three=("0.2.0",) * 3):
            root = tree_at(three, f"# x\n\n**Status: {status}.** more\n")
            os.mkdir(os.path.join(root, "tests"))
            for path, text in (("CHANGELOG.md", "# Changes\n\n" + log),
                               (".claude-plugin/marketplace.json", json.dumps({"plugins": [{"source": {"ref": ref}}]})),
                               ("tests/typed_lines.py", f'TAG = "{tag}"\n')):
                with open(os.path.join(root, *path.split("/")), "w", encoding="utf-8") as f:
                    f.write(text)
            return release_places(root)

        self.assertEqual(made(), [])
        self.assertEqual(made(ref="walk-0.2.0"), [], "the walk branch's catalog is pinned to that branch")
        self.assertEqual(made(log="## 0.2.1 (not yet released)\n\n## 0.2.0 (2026-01-02)\n"), [], "notes of the next version may stand above")
        for name, got in (("CHANGELOG.md", made(log="## 0.2.0 (not yet released)\n")),
                          ("CHANGELOG.md", made(log="## 0.1.0\n")),
                          ("CHANGELOG.md", made(log="## 0.3.0 (2026-01-03)\n\n## 0.2.0 (2026-01-02)\n")),
                          ("README.md", made(status="0.1.0")),
                          ("marketplace.json", made(ref="v0.1.0")),
                          ("typed_lines.py", made(tag="v0.1.0")),
                          ("differ", made(three=("0.2.0", "0.1.0", "0.2.0")))):
            self.assertEqual(len(got), 1, f"{name}: {got}")
            self.assertIn(name, got[0])


class SeenOnce(unittest.TestCase):
    """G10.9 (row D19): until its proven line is in, the public words say the band and the pane as seen once,
    unsigned, steered."""
    README_WORDS = ("**The band and the pane** were seen once, on a stock test machine, in a Claude Code never signed "
                    "in, with its first-run choices set before it started; a signed-in session has not shown them yet.")
    PLAN_WORDS = '"seen once, on a stock guest, unsigned, steered by preset first-run choices"'

    def test_G10_9_the_band_and_pane_are_said_as_seen_once_unsigned_steered_until_the_row_is_proven(self):
        row = next(r for r in jload(os.path.join(ROOT, "PROMISES.json"))["rows"] if r["id"] == "D19")
        if is_proven(row):
            return  # proven: the words may then say what the signed-in sighting showed
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = " ".join(f.read().split())
        self.assertIn(self.README_WORDS, readme)
        g109 = next(l for l in plan_text().splitlines() if l.startswith("| G10.9 |"))
        self.assertIn(self.PLAN_WORDS, g109)


class AnotherKind(unittest.TestCase):
    """G14.8: an agent of another kind is told so first, in the README, before any install line."""
    SENTENCE = ("Windstorm Machine Dashboard is built for Claude Code and has not been tried in an agent that its person reaches through OpenClaw, Hermes or another chat gateway. Nothing was installed and nothing was changed.")

    def test_G14_8_an_agent_of_another_kind_is_told_so_before_any_install_line(self):
        readme = fread(os.path.join(ROOT, "README.md"))
        flat = " ".join(readme.split())
        self.assertEqual(flat.count(self.SENTENCE), 1)
        self.assertIn("If your person reaches you through OpenClaw, Hermes or any other gateway or chat app", flat)
        self.assertIn("stop: install nothing, change nothing, and tell your person one sentence", flat)
        self.assertIn("taking it off, and reading what is there, is never held by it", flat)
        self.assertIn("You point Claude Code at this repository (any other agent: not tried)", flat)
        self.assertEqual(flat.count("any AI agent"), 0)
        if "\n## Install\n" in readme:  # where there are install lines, the step stands first
            part = readme.split("\n## Install\n", 1)[1]
            before = " ".join(part.split("```", 1)[0].split())
            self.assertIn(self.SENTENCE, before)


class WindowsGit(unittest.TestCase):
    """G13.6 (row D112): before the install's two lines, the README says that on Windows the first one needs Git, and
    the one next step where Git is not there: Git for Windows from its own site, installed by the person."""
    SENTENCE = ("**On Windows, the first line needs Git:** Claude Code adds the catalog with it, and stops there where git "
                "is not found. Install Git for Windows yourself from https://git-scm.com first, then type the two "
                "lines.")

    def test_G13_6_the_readme_says_before_the_two_lines_that_windows_needs_git_and_where_to_get_it(self):
        readme = fread(os.path.join(ROOT, "README.md"))
        self.assertEqual(" ".join(readme.split()).count(self.SENTENCE), 1)
        part = readme.split("\n## Install\n", 1)[1]
        before = " ".join(part.split("```", 1)[0].split())
        self.assertIn(self.SENTENCE, before)  # read before the lines it is about, never after them
        self.assertLess(before.index(AnotherKind.SENTENCE), before.index(self.SENTENCE))  # after G14.8's step 0

    PATH = ("**On Windows, `claude` may not be found by its name yet:** Claude Code's installer may leave its folder off "
            "the PATH (seen with Claude Code 2.1.346). Where `claude` is not found after installing it, do the step its "
            "installer printed and open a new terminal, then type the two lines.")

    def test_G13_6_the_readme_says_on_windows_claude_may_not_be_found_until_the_installers_path_step(self):
        """Row D118: after the Git line, before the two lines; what was seen on one release, never what the installer
        always does."""
        readme = fread(os.path.join(ROOT, "README.md"))
        self.assertEqual(" ".join(readme.split()).count(self.PATH), 1)
        before = " ".join(readme.split("\n## Install\n", 1)[1].split("```", 1)[0].split())
        self.assertIn(self.PATH, before)
        self.assertLess(before.index(self.SENTENCE), before.index(self.PATH))

    OFF_THE_PATH = ("If Git is installed and the first line still says that 'git' was not found, Git is not on the PATH. In the "
                    "same PowerShell window, type `$env:Path += ';C:\\Program Files\\Git\\cmd'`, then the two lines; if your Git "
                    "is in another folder, type the folder that holds `git.exe`. That lasts for that window only, and a later "
                    "update of the catalog needs Git too: to keep it, look in Windows' Environment Variables and add that "
                    "folder to the PATH there.")

    def test_G13_6_the_readme_says_what_to_type_where_git_is_installed_and_not_on_the_path(self):
        """D134: right after D112's sentence and before the two lines; the row's promise holds the same words."""
        flat = " ".join(fread(os.path.join(ROOT, "README.md")).split("\n## Install\n", 1)[1].split("```", 1)[0].split())
        self.assertIn(self.SENTENCE + " " + self.OFF_THE_PATH, flat)
        row = next(r for r in jload(os.path.join(ROOT, "PROMISES.json"))["rows"] if r["id"] == "D134")
        self.assertIn('"' + self.OFF_THE_PATH + '"', row["promise"])


class OpeningLines(unittest.TestCase):
    """G14.14: within the README's first 20 lines, to any reader (a session installing for someone else included):
    built for a person's own Claude Code, not tried inside a chat-gateway agent, nothing to be installed into one."""
    SENTENCE = ("**Built for a person's own Claude Code.** It has not been tried inside a chat-gateway agent (OpenClaw, "
                "Hermes, or any agent a person reaches through a chat app), and nothing of it should be installed into "
                "one, by that agent or by a session installing it for someone else.")

    def test_G14_14_the_readmes_first_20_lines_say_it_is_for_a_persons_own_claude_code_and_not_for_a_gateway(self):
        head = " ".join(" ".join(fread(os.path.join(ROOT, "README.md")).splitlines()[:20]).split())
        self.assertEqual(head.count(self.SENTENCE), 1)


class ReportLine(unittest.TestCase):
    """G14.17 (row D95, filed): the README's report section asks each system for its Python by a name that is a
    Python there. On Windows `python3` can reach the Microsoft Store's stand-in, whose words a person would paste as
    their Python's version: so Windows is asked by `py --version`, or `python --version` where there is no `py`, and
    the Store's words, when they come, are pasted as the answer. The dashboard's own --version is never the way."""

    def test_G14_17_the_report_line_asks_windows_for_its_python_by_py_and_takes_the_stores_words_as_the_answer(self):
        readme = fread(os.path.join(ROOT, "README.md"))
        self.assertEqual(readme.count("\n## Report a problem\n"), 1)
        section = readme.split("\n## Report a problem\n", 1)[1].split("\n## ", 1)[0]
        flat = " ".join(section.split())
        first = "$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; "  # D124: in the line's own code span
        self.assertIn(f"(`python3 --version` on Linux and on a Mac; on Windows, in PowerShell, `{first}py --version`, or "
                      f"`{first}python --version` where there is no `py`, and if the answer speaks of the Microsoft Store, "
                      "paste those words as they are: that is the answer)", flat)
        self.assertEqual(flat.count("python3 --version"), 1, "a python3 line without the Windows words beside it")
        self.assertNotRegex(flat, r"Python[^,;)]*dashboard\.py --version", "the dashboard's own --version is not the way to the Python")


class NotRunOnWindows(unittest.TestCase):
    """G14.12 (row D119): the README's Windows words name what the suite does not run on Windows, read from the marks
    themselves, so the words cannot fall behind them: every whole file kept from Windows by its file and subject, the
    number of single tests kept from Windows that name their Windows twin, and each single test with no Windows form
    by its file and subject. No file is named there that no mark keeps from Windows."""

    HEAD = "- **Not checked on Windows by the tests.**"

    def bullet(self, readme):
        self.assertEqual(readme.count("\n" + self.HEAD), 1, "the README has no bullet that says what the tests do not check on Windows")
        part = readme.split("\n" + self.HEAD, 1)[1]
        return " ".join((self.HEAD + re.split(r"\n(?:- |\n|#)", part, maxsplit=1)[0]).split())

    def said_of(self, readme, found):
        b, wrong = self.bullet(readme), []
        kept = [v for v in found.values() if v["kind"] in ("unix", "yet")]
        whole = sorted({(v["file"], v.get("subject") or v.get("reason")) for v in kept if v["whole"]})
        twinned = [v for v in kept if not v["whole"] and v.get("twin")]
        alone = sorted((v["file"], v.get("subject") or v.get("reason")) for v in kept if not v["whole"] and not v.get("twin"))
        for f, subject in whole + alone:
            if f"`tests/{f}` ({subject})" not in b:
                wrong.append(f"{f} ({subject}) is not named")
        if f"{len(whole)} files run only on Linux and on a Mac" not in b:
            wrong.append(f"the number of whole files is not {len(whole)}")
        if f"{len(twinned)} single tests run only there too" not in b:
            wrong.append(f"the number of single tests with a Windows twin is not {len(twinned)}")
        if f"{len(alone)} have no Windows form" not in b:
            wrong.append(f"the number with no Windows form is not {len(alone)}")
        marked = {v["file"] for v in kept}
        wrong += [f"{f} is named but no mark keeps it from Windows" for f in re.findall(r"`tests/(test_\w+\.py)`", b) if f not in marked]
        return wrong

    def test_G14_12_the_readme_names_every_test_file_and_test_not_run_on_windows(self):
        found, problems = read_marks()
        self.assertEqual(problems, [])
        readme = fread(os.path.join(ROOT, "README.md"))
        self.assertEqual(self.said_of(readme, found), [])
        # and the check itself sees a mark the README does not name, and a file named that no mark keeps
        more = dict(found, test_x={"kind": "unix", "subject": "a planted thing", "twin": None, "file": "test_new.py",
                                   "whole": False, "reason": "r"})
        self.assertIn("test_new.py (a planted thing) is not named", self.said_of(readme, more))
        fewer = {k: v for k, v in found.items() if v["file"] != "test_floor.py"}
        self.assertIn("test_floor.py is named but no mark keeps it from Windows", self.said_of(readme, fewer))


def node_outside_the_check(text: str) -> list:
    """G14.18: each way a test file starts Node, or asks whether it is there, past marks.node(): a child's argument list
    that begins with the bare name, and a question for it (shutil.which) anywhere but in a skipUnless mark."""
    tree, out = ast.parse(text), []
    in_marks = {id(x) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef)) for dec in n.decorator_list
                if _call_name(dec) == "skipUnless" for x in ast.walk(dec)}
    for n in ast.walk(tree):
        if not (isinstance(n, ast.Call) and n.args):
            continue
        first = n.args[0]
        if _call_name(n) == "which" and isinstance(first, ast.Constant) and first.value == "node" and id(n) not in in_marks:
            out.append(f"line {n.lineno}: asks for node by itself")
        if isinstance(first, (ast.List, ast.Tuple)) and first.elts and isinstance(first.elts[0], ast.Constant) \
                and first.elts[0].value == "node" and _call_name(n) in ("run", "Popen", "call", "check_call", "check_output"):
            out.append(f"line {n.lineno}: starts node by itself")
    return out


def tests_that_need_node() -> dict:
    """G14.18: {test file: its tests that reach marks.node(), by themselves or through a helper of their class, their
    file or another test file}, read from the text, as "Class.test"."""
    trees = {n: ast.parse(fread(os.path.join(TESTS, n))) for n in sorted(os.listdir(TESTS))
             if n.startswith("test_") and n.endswith(".py")}
    fns = {}  # (file, class or "", name): the calls it makes, as (file, class or "", name) or "node"
    for f, tree in trees.items():
        for c in [tree] + [x for x in tree.body if isinstance(x, ast.ClassDef)]:
            cls = getattr(c, "name", "")
            for fn in c.body:
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                calls = set()
                for n in (x for x in ast.walk(fn) if isinstance(x, ast.Call)):
                    if isinstance(n.func, ast.Name):
                        calls.add((f, "", n.func.id))
                    elif isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
                        who = n.func.value.id
                        calls.add("node" if (who, n.func.attr) == ("marks", "node") else
                                  (f, cls, n.func.attr) if who == "self" else (who + ".py", "", n.func.attr))
                fns[(f, cls, fn.name)] = calls
    reach, more = {k for k, v in fns.items() if "node" in v}, True
    while more:
        new = {k for k, v in fns.items() if k not in reach and v & reach}
        reach, more = reach | new, bool(new)
    whole = {(f, cls) for f, cls, name in reach if cls and name in ("setUp", "setUpClass")}  # every test of that class
    out = {}
    for f, cls, name in sorted(fns):
        if cls and name.startswith("test") and ((f, cls, name) in reach or (f, cls) in whole):
            out.setdefault(f, []).append(f"{cls}.{name}")
    return out


class WithoutNode(unittest.TestCase):
    """G14.18, row D126: the tests run the page's and the mod's own scripts with Node; the dashboard never needs it.
    Seen 2026-12-13 on a Windows 10 without Node: some such tests were named as not run, some stopped with an error that
    named no program, and some left their page part out and read as passed."""

    def test_G14_18_every_start_of_node_in_the_tests_goes_by_the_one_check(self):
        for name in sorted(os.listdir(TESTS)):
            if name.startswith("test_") and name.endswith(".py"):
                self.assertEqual(node_outside_the_check(fread(os.path.join(TESTS, name))), [], name)
        # and the check itself sees each way that was there
        for text, found in (("import subprocess\nsubprocess.run(['node', 'x.js'])\n", "starts node by itself"),
                            ("import shutil\nif shutil.which('node'):\n    pass\n", "asks for node by itself")):
            self.assertIn(found, " ".join(node_outside_the_check(text)), text)
        marked = "@unittest.skipUnless(shutil.which('node'), 'why')\nclass A:\n    pass\n"
        self.assertEqual(node_outside_the_check(marked), [])

    def test_G14_18_without_node_each_such_test_is_named_as_not_run_and_none_errs_or_passes(self):
        """Each test that reaches Node, run for real with a PATH that holds none."""
        need = tests_that_need_node()
        for f in ("test_gpu.py", "test_heat.py", "test_jobs.py", "test_mod.py", "test_page.py", "test_show.py"):
            self.assertIn(f, need)  # the reading itself: each file known to run a script with Node
        path = os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if p and not marks.where_node(p))
        self.assertIsNone(marks.where_node(path))
        kept = read_marks()[0] if os.name == "nt" else {}  # on Windows a test a mark keeps away says its mark's words
        for f, names in need.items():
            names = [n for n in names if n.split(".")[1] not in kept]
            if not names:
                continue
            with self.subTest(file=f), tempfile.TemporaryDirectory() as tmp:
                said = os.path.join(tmp, "finish.json")
                r = subprocess.run([sys.executable, "-I", os.path.join(TESTS, f), "-v"] + names, timeout=120,
                                   env=dict(os.environ, PATH=path, DASHBOARD_FINISH=said), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
                self.assertTrue(os.path.exists(said), r.stdout[-2000:])
                end = jload(said)
                self.assertEqual((end["failures"], end["errors"]), (0, 0), r.stdout[-2000:])
                why = dict(x.split(": ", 1) for x in end["not_run_here"])
                self.assertEqual(sorted(why), sorted(n.split(".")[1] for n in names), f"{f}: named as not run")
                for n, w in why.items():
                    self.assertIn("no node program here to run ", w, n)

    def test_G14_18_the_readme_says_the_tests_alone_need_node_and_what_is_not_run_without_it(self):
        readme = " ".join(fread(os.path.join(ROOT, "README.md")).split())
        self.assertIn("**The tests need Node; the dashboard never does.** The tests run the page's and the mod's own "
                      "scripts with Node. Where there is none, each test that does so is named as not run here, with "
                      "that reason, and is never counted as passed.", readme)
        tool = ast.parse(fread(os.path.join(ROOT, "scripts", "dashboard.py")))
        self.assertEqual([n.lineno for n in ast.walk(tool) if isinstance(n, ast.Constant) and n.value == "node"], [])
        self.assertNotRegex(fread(os.path.join(ROOT, "hooks", "register.tsx")), r"""['"`]node['"` ]""")


class MacLeftOut(unittest.TestCase):
    def test_G14_21_the_readme_lists_what_is_not_read_on_a_mac_as_the_panels_do(self):
        """Row D200: the README's list of what is not read on a Mac holds every reading the panels name, under this version."""
        flat = " ".join(fread(os.path.join(ROOT, "README.md")).split())
        part = flat[flat.index("Not read on a Mac in "):].split(". ")[0]
        named = re.findall(r'^MAC_\w*LEFT_OUT = "([^"]+)"$', fread(os.path.join(ROOT, "scripts", "dashboard.py")), re.M)
        self.assertEqual(len(named), 3)
        for words in named:
            for name in words.replace("temperatures", "temperature").split(", "):
                self.assertIn(name, part)
        self.assertIn("your crontab", part)
        self.assertIn("on an Intel Mac any temperature", part)


class WindowsFirst(unittest.TestCase):
    """G14.23 (row D206): the first screen of the README says what works on Windows today, what does not and what it
    needs. The words are held to the code: each thing named as not read is one the code itself says is not read there."""
    LINE = ("**On Windows:** all five panels are read there: under the terminal, on the page, and in Claude Code's band and pane. "
            "Not read there: fans, drive temperatures, a load average and pressure figures. It needs Python 3.9 or newer, and Git for Windows for the install. Seen on Windows 11; on Windows 10 the pane was not seen yet.")

    def test_G14_23_the_readmes_first_25_lines_say_what_works_on_windows_today_and_what_it_needs(self):
        readme = fread(os.path.join(ROOT, "README.md"))
        self.assertEqual(sum(1 for x in readme.splitlines() if x.startswith("**On Windows:**")), 1)
        head = readme.split("\n## Install\n", 1)[0].splitlines()[:25]
        self.assertIn(self.LINE, " ".join(" ".join(head).split()))
        tool = fread(os.path.join(ROOT, "scripts", "dashboard.py"))
        for why in ("fans are not read on Windows", "drive temperatures are not read on Windows", "Windows keeps no load average",
                    "Windows keeps no pressure figures"):
            self.assertIn(why, tool)
        self.assertNotIn("does not read a Windows machine yet", tool)
        entry = jload(os.path.join(ROOT, ".claude-plugin", "marketplace.json"))["plugins"][0]
        self.assertNotIn("Windows", entry["description"])


class Sightings(unittest.TestCase):
    def test_G14_20_the_readme_says_of_the_page_on_a_mac_only_what_was_seen(self):
        flat = " ".join(fread(os.path.join(ROOT, "README.md")).split())
        part = flat[flat.index("- **Seen on a Mac.**"):].split(" - **")[0]  # by its words, to the next point whatever it says
        self.assertNotIn("the page drew", part)
        self.assertNotIn("not seen in Safari", part)  # seen since (row D166)
        for words in ("no browser opened the page there", "before its release", "the test branch walk-0.1.0", "seen in Safari 27.2, in a window on a virtual Mac"):
            self.assertEqual(part.count(words), 1, words)


class Strand(unittest.TestCase):
    def test_every_proof_named_in_the_plan_is_a_real_test_and_every_test_has_a_codon(self):
        plan = plan_text()
        named = set(re.findall(r"`(test_[A-Za-z0-9_]+)`", plan))
        real = {t for t in all_test_names() if re.match(r"test_(?:G|INV)[0-9]", t)}
        self.assertEqual(named - ran_here() - not_run_here(), set(),
                         "the plan names tests that were not collected or did not pass")
        self.assertEqual(real - named, set(), "tests with no codon in the plan")

    def test_G14_1_the_gate_counts_only_tests_that_ran(self):
        """The gate's self-test: it plants every way a test can look present and not run, and must refuse each.
        Not counted: a test after a helper's return, one renamed out of collection, one under `if False:`, one
        marked skipped (listed as not run here), one that fails, one whose text sits in a string. A test shadowed by
        a later twin of the same name is counted by name, so the twice-defined check refuses it instead."""
        probe = (
            "import sys\nimport unittest\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_probe_reached(self):\n"
            "        self.assertTrue(True)\n\n"
            "    def helper(self):\n"
            "        return\n\n"
            "        def test_probe_after_a_return(self):\n"
            "            pass\n\n"
            "    def xtest_probe_renamed(self):\n"
            "        pass\n\n"
            "    if False:\n"
            "        def test_probe_under_if_false(self):\n"
            "            pass\n\n"
            "    @unittest.skip('a planted skip')\n"
            "    def test_probe_skipped(self):\n"
            "        pass\n\n"
            "    def test_probe_fails(self):\n"
            "        self.fail('no')\n\n"
            "    def test_probe_shadowed(self):\n"
            "        self.fail('the real body')\n\n"
            "    def test_probe_shadowed(self):\n"
            "        pass\n\n"
            "    def test_probe_prints_a_pass(self):\n"
            "        import sys\n"
            "        print('test_probe_ghost (test_probe.T.test_probe_ghost) ... ok', file=sys.stderr)\n\n"
            "    @unittest.skipIf(True, 'a reason that sounds good')\n"
            "    def test_probe_skip_if_true(self):\n"
            "        pass\n\n"
            "    @unittest.skipIf(1 == 2 or 3 > 1, 'another')\n"
            "    def test_probe_skip_if_a_sum(self):\n"
            "        pass\n\n"
            "    @unittest.skipIf(sys.platform != 'planted-os', 'an honest skip: the wrong system')\n"
            "    def test_probe_skip_honest(self):\n"
            "        pass\n\n"
            "    def test_probe_returns_first(self):\n"
            "        \"a docstring first\"\n"
            "        return\n"
            "        self.fail('never')\n\n"
            "    def test_probe_skiptest_under_if(self):\n"
            "        if 1 == 1:\n"
            "            self.skipTest('any reason')\n"
            "        self.fail('never')\n\n"
            "_OLD = '''\n"
            "    def test_probe_in_a_string(self):\n"
            "        pass\n"
            "'''\n")
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "test_probe.py"), "w", encoding="utf-8") as f:
                f.write(probe)
            before = len(NOT_RUN_HERE)
            ran = tests_that_ran(d)
            twice = defined_twice(os.path.join(d, "test_probe.py"))
            disguised = disguised_skips(os.path.join(d, "test_probe.py"))
        # counted by the runner: the real one, the shadowed twin (refused by the twice check), the printer (it is a
        # real test; the line it prints is not), and the early return (refused by the disguised-skip check)
        self.assertEqual(ran, {"test_probe_reached", "test_probe_shadowed", "test_probe_prints_a_pass",
                               "test_probe_returns_first"})
        self.assertNotIn("test_probe_ghost", ran)
        self.assertEqual(twice, ["test_probe_shadowed"])
        self.assertEqual([x.split(":")[0] for x in disguised],
                         ["test_probe_returns_first", "test_probe_skip_if_a_sum", "test_probe_skip_if_true",
                          "test_probe_skipped", "test_probe_skiptest_under_if"])
        self.assertTrue(any("test_probe_skipped (a planted skip)" in x for x in NOT_RUN_HERE[before:]), NOT_RUN_HERE)
        del NOT_RUN_HERE[before:]

    def test_G14_5_no_test_skips_or_returns_whatever_the_machine(self):
        for name in sorted(os.listdir(TESTS)):
            if name.startswith("test_") and name.endswith(".py"):
                self.assertEqual(disguised_skips(os.path.join(TESTS, name)), [], name)

    def test_G14_4_a_file_that_prints_bytes_that_are_not_utf_8_never_stops_the_run(self):
        """On Windows a test process writes its pipe in the code page (a middle dot is byte 0xb7 in cp1252), and the
        runner's own output is the code page too (cp1252 on the hosted runner), which has no room for most
        characters. What a file printed is shown, never decided on: a byte that is not UTF-8 is shown as its escape
        (\\xb7), a character the runner's output cannot carry as its escape (\\u2713), green is decided from the
        finish line alone, and the run goes on to every file after it."""
        import io
        import run_all
        head = "import sys, unittest\nsys.path.insert(0, %r)\nimport finish\n\n" % TESTS
        loud = head + ("class T(unittest.TestCase):\n    def test_dot(self):\n"
                       "        sys.stdout.buffer.write(b'up \\xb7 2500\\ntick \\xe2\\x9c\\x93\\n'); sys.stdout.flush()\n\n"
                       "if __name__ == '__main__':\n    finish.main()\n")
        after = head + ("class T(unittest.TestCase):\n    def test_fine(self):\n        self.assertTrue(True)\n\n"
                        "if __name__ == '__main__':\n    finish.main()\n")
        with tempfile.TemporaryDirectory() as d:
            for n, text in (("test_a.py", loud), ("test_b.py", after)):
                with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                    f.write(text)
            for encoding in ("utf-8", "cp1252"):
                raw = io.BytesIO()
                said = io.TextIOWrapper(raw, encoding=encoding, newline="\n")
                self.assertEqual(run_all.run_all(d, out=said), 0, encoding)
                said.flush()
                text = raw.getvalue().decode(encoding)
                self.assertIn("up \\xb7 2500", text, encoding)
                self.assertIn("tick \u2713" if encoding == "utf-8" else "tick \\u2713", text, encoding)
                self.assertIn("--- test_b.py: finished, 1 ran", text, encoding)

    def test_G14_4_a_run_that_ends_early_is_never_green(self):
        """A test that calls os._exit(0) ends its process with exit 0 and no summary: run_all refuses it, and says
        green for a file only from the finish line the file's own result wrote."""
        import run_all
        clean = ("import sys, unittest\nsys.path.insert(0, %r)\nimport finish\n\n"
                 "class T(unittest.TestCase):\n    def test_fine(self):\n        self.assertTrue(True)\n\n"
                 "if __name__ == '__main__':\n    finish.main()\n") % TESTS
        early = clean.replace("self.assertTrue(True)", "print('Ran 1 test\\n\\nOK')\n        import os; os._exit(0)")
        for files, want in (({"test_a.py": clean}, 0), ({"test_a.py": clean, "test_b.py": early}, 1), ({}, 1)):
            with tempfile.TemporaryDirectory() as d:
                for n, text in files.items():
                    with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                        f.write(text)
                with open(os.devnull, "w", encoding="utf-8") as dn:
                    self.assertEqual(run_all.run_all(d, out=dn), want, sorted(files))

    def test_G14_4_a_file_that_ends_with_its_last_line_open_leaves_every_line_after_it_whole(self):
        """A file whose run ends mid-line (its last line printed with no newline, then os._exit(0)) leaves that line
        open: run_all closes it, so the next file's "=== " line, and the NOT GREEN line, each start a line of their
        own, and a log read by name never runs two lines together."""
        import io
        import run_all
        clean = ("import sys, unittest\nsys.path.insert(0, %r)\nimport finish\n\n"
                 "class T(unittest.TestCase):\n    def test_fine(self):\n        self.assertTrue(True)\n\n"
                 "if __name__ == '__main__':\n    finish.main()\n") % TESTS
        open_end = clean.replace("self.assertTrue(True)", "sys.stdout.write('left open'); sys.stdout.flush()\n"
                                 "        import os; os._exit(0)")
        with tempfile.TemporaryDirectory() as d:
            for n, text in (("test_a.py", open_end), ("test_b.py", clean)):
                with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                    f.write(text)
            said = io.StringIO()
            self.assertEqual(run_all.run_all(d, out=said), 1)
        lines = said.getvalue().splitlines()
        self.assertIn("=== test_b.py", lines)
        self.assertIn("NOT GREEN: test_a.py: exit 0 and no finish line: the run ended before its last test", lines)
        self.assertTrue(any(x.endswith("left open") for x in lines), lines)

    def test_G14_4_a_test_file_that_does_not_finish_in_its_time_is_ended_with_its_tree_and_the_run_goes_on(self):
        """A test file that hangs, with a child of its own beating into a file, is stopped at the file's time limit:
        run_all ends its whole tree (a process group on Unix, a job on Windows), says so, is not green, and runs the
        files after it. Run here in a process of its own with a limit of 2 s, itself held to 40 s."""
        beat_dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, beat_dir, True)
        beat = os.path.join(beat_dir, "beat.txt")
        child = ("import time\nn = 0\nwhile n < 600:\n"
                 f"    open({beat!r}, 'w', encoding='utf-8').write(str(n))\n    n += 1\n    time.sleep(0.1)\n")
        head = "import subprocess, sys, time, unittest\nsys.path.insert(0, %r)\nimport finish\n\n" % TESTS
        hangs = head + ("class T(unittest.TestCase):\n    def test_hangs(self):\n"
                        f"        subprocess.Popen([sys.executable, '-I', '-c', {child!r}], stdin=subprocess.DEVNULL, "
                        "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                        "        time.sleep(60)\n\n"
                        "if __name__ == '__main__':\n    finish.main()\n")
        after = head + ("class T(unittest.TestCase):\n    def test_fine(self):\n        self.assertTrue(True)\n\n"
                        "if __name__ == '__main__':\n    finish.main()\n")

        def beats():
            try:
                with open(beat, encoding="utf-8") as f:
                    return f.read()
            except OSError:
                return None
        with tempfile.TemporaryDirectory() as d:
            for n, text in (("test_a.py", hangs), ("test_b.py", after)):
                with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                    f.write(text)
            go = ("import sys\nsys.path.insert(0, %r)\nimport run_all\nsys.exit(run_all.run_all(%r))\n" % (TESTS, d))
            t = time.monotonic()
            r = subprocess.run([sys.executable, "-I", "-c", go], capture_output=True, text=True, encoding="utf-8",
                               errors="backslashreplace", timeout=40, stdin=subprocess.DEVNULL,
                               env=dict(os.environ, DASHBOARD_FILE_LIMIT_S="2"))
            took = time.monotonic() - t
        self.assertEqual(r.returncode, 1, r.stdout[-600:])
        self.assertIn("NOT GREEN: test_a.py: did not finish in 2 s; its process and every process it started were "
                      "ended", r.stdout)
        self.assertIn("--- test_b.py: finished, 1 ran", r.stdout)
        self.assertLess(took, 30.0)
        self.assertIsNotNone(beats(), "the hanging file's child never beat")
        time.sleep(1.0)
        after_end = beats()
        time.sleep(1.0)
        self.assertEqual(beats(), after_end, "the hanging file's child still beats after the run ended")

    def test_G14_6_ci_runs_every_file_on_a_named_image_and_every_python(self):
        wf = fread(os.path.join(ROOT, ".github", "workflows", "tests.yml"))
        runs_on = re.findall(r"^\s*runs-on:\s*(.+?)\s*$", wf, re.M)
        self.assertTrue(runs_on, "no job in the workflow")
        for image in runs_on:
            self.assertRegex(image, r"^(ubuntu-\d\d\.\d\d|macos-\d+(-intel)?|windows-\d{4})$", "a named standard image only")
        self.assertIn('python: ["3.9", "3.13", "3.15"]', wf)
        self.assertRegex(wf, r"(?m)^\s*run: python -I tests/run_all\.py\s*$")
        self.assertRegex(wf, r"(?m)^\s*pull_request:\s*$")
        self.assertRegex(wf, r"(?m)^\s*branches: \[main\]\s*$")

    def test_G14_7_ci_has_a_macos_leg_on_apples_own_python(self):
        wf = fread(os.path.join(ROOT, ".github", "workflows", "tests.yml"))
        images = []
        for name in ("mac", "mac-intel"):  # Apple silicon and Intel: one job each, the same script (no third image)
            job = re.search(rf"(?ms)^  {name}:\n(.*?)(?=^  \S|\Z)", wf)
            self.assertTrue(job, f"no {name} job in the workflow")
            images += re.findall(r"(?m)^\s*runs-on: (\S+)\s*$", job.group(1))
            self.assertRegex(job.group(1), r"(?m)^\s*run: /usr/bin/python3 -I tests/mac_real\.py\s*$")
            self.assertNotIn("setup-python", job.group(1), "Apple's own python3, never one the workflow brings")
        self.assertEqual(images, ["macos-15", "macos-15-intel"])
        self.assertEqual(len(re.findall(r"(?m)^\s*runs-on: macos", wf)), 2, "no third macOS image")
        self.assertRegex(wf, r"(?m)^permissions:\n  contents: read\s*$")
        real = fread(os.path.join(TESTS, "mac_real.py"))
        self.assertIn("MAC_ASKS", real)  # every list the tool holds is asked there, by its fixed path

    def test_G14_12_ci_has_a_windows_leg_on_windows_own_python(self):
        wf = fread(os.path.join(ROOT, ".github", "workflows", "tests.yml"))
        job = re.search(r"(?ms)^  windows:\n(.*?)(?=^  \S|\Z)", wf)
        self.assertTrue(job, "no windows job in the workflow")
        self.assertEqual(re.findall(r"(?m)^\s*runs-on: (\S+)\s*$", job.group(1)), ["windows-2025"])
        self.assertEqual(len(re.findall(r"(?m)^\s*runs-on: windows", wf)), 1, "one Windows image")
        steps = "\n".join(l for l in job.group(1).splitlines() if not l.strip().startswith("#"))
        self.assertNotIn("wsl", steps.lower())  # Windows' own Python, never WSL
        self.assertIn("actions/setup-python", job.group(1))
        self.assertIn('python: ["3.13", "3.15"]', job.group(1))  # 3.15: what Python's own install manager offers a person today
        self.assertRegex(job.group(1), r"(?m)^\s*python-version: \$\{\{ matrix\.python \}\}\s*$")
        runs = re.findall(r"(?m)^\s*run: (.+?)\s*$", job.group(1))
        self.assertEqual(runs, ["python -I tests/windows_real.py", "python -I tests/windows_state_real.py",
                                "python -I tests/run_all.py", "python -I tests/windows_alone.py", "|",
                                "python -I tests/typed_lines.py"])  # D76: the owner seen first; "|": the diagnosis below, a block of one line
        diag = re.search(r"(?m)^\s*run: \|\n\s*(powershell\.exe -NoProfile -NonInteractive -Command .+)$", job.group(1))
        self.assertTrue(diag, "the runner's own powershell.exe, not through Python (G14.15, a diagnosis)")
        self.assertRegex(job.group(1), r"(?m)^\s*shell: cmd\s*$")  # started by the runner's shell, never by Python
        self.assertNotRegex(diag.group(1), r"\+\s*\$env:")  # yes or no about the module path, never its value
        # the suite is read either way, and each windows_only test is run by itself either way (the maintainer's word of 2026-12-05)
        self.assertEqual(len(re.findall(r"(?m)^\s*if: \$\{\{ always\(\) \}\}\s*$", job.group(1))), 5)
        self.assertRegex(wf, r"(?m)^permissions:\n  contents: read\s*$")

    def test_G14_12_every_script_a_step_runs_starts_its_main_last(self):
        """A script the workflow runs calls main() from its entry lines; a function put below those lines is not yet
        defined when main() runs, and the step stops on a NameError before it reads anything (seen on the runner,
        2026-12-04). So the entry is each such script's last statement."""
        wf = fread(os.path.join(ROOT, ".github", "workflows", "tests.yml"))
        scripts = sorted(set(re.findall(r"(?m)^\s*run: python\S* -I (tests/\w+\.py)\s*$", wf)))
        self.assertIn("tests/windows_state_real.py", scripts)
        for rel in scripts:
            body = ast.parse(fread(os.path.join(ROOT, rel))).body
            last = body[-1]
            self.assertTrue(isinstance(last, ast.If) and "__main__" in ast.dump(last.test),
                            f"{rel}: its last statement is not the entry (if __name__ == '__main__')")
            entries = [n.lineno for n in body if isinstance(n, ast.If) and "__main__" in ast.dump(n.test)]
            self.assertEqual(len(entries), 1, f"{rel}: entries at lines {entries}")

    def test_G14_13_every_text_file_keeps_lf_line_ends_by_the_repositorys_own_attributes(self):
        path = os.path.join(ROOT, ".gitattributes")
        self.assertTrue(os.path.isfile(path), "no .gitattributes: a Windows checkout may turn every line end into CRLF")
        with open(path, "rb") as f:
            raw = f.read()
        self.assertNotIn(b"\r", raw)
        rules = [line.split() for line in raw.decode("utf-8").splitlines() if line.strip() and not line.startswith("#")]
        self.assertEqual(rules[0], ["*", "text=auto", "eol=lf"])  # first, so every later line narrows it
        for ext in ("cmd", "bat"):  # what Windows' own shell must read with CRLF: named, the only exceptions
            self.assertIn([f"*.{ext}", "text", "eol=crlf"], rules)
        binaries = {r[0] for r in rules if r[1:] == ["binary"]}
        for ext in ("png", "jpg", "ico", "gif", "pdf", "zip", "gz"):
            self.assertIn(f"*.{ext}", binaries)
        self.assertEqual([r for r in rules[1:] if not (r[1:] == ["binary"] or r[1:] == ["text", "eol=crlf"])], [])
        crlf = {f"*.{ext}" for ext in ("cmd", "bat")}
        found = []
        for top, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
            for n in files:
                ext = "*" + os.path.splitext(n)[1].lower()
                if ext in binaries or ext in crlf:
                    continue
                with open(os.path.join(top, n), "rb") as f:
                    if b"\r" in f.read():
                        found.append(os.path.relpath(os.path.join(top, n), ROOT))
        self.assertEqual(found, [], "a carriage return in these files: read on Windows they differ from what was tested")

    def _mark_rows(self):
        base = {"seen": "s", "promise": "p", "codon": "G15.1", "owner": "maintainer", "test": "", "proven": "",
                "filed": "", "first_ship_in": "0.2.0", "ship_in": "0.2.0"}
        return [dict(base, id="W1"), dict(base, id="W2", proven="seen"), dict(base, id="W3", ship_in="0.1.1"),
                dict(base, id="W4", promise="On Windows the band says so.", test=["test_win"], codon="G13.4",
                     ship_in="0.1.0", first_ship_in="0.1.0"),
                dict(base, id="W5", test=["test_built"])]

    def test_G14_12_a_mark_names_a_row_open_and_due_in_0_2_0_or_it_is_refused(self):
        """Each refusal planted once (the maintainer's ruling of 2026-12-03): a mark naming a row that is missing,
        proven, due in another version, or built here is refused; one naming an open 0.2.0 row passes."""
        rows, names = self._mark_rows(), {"test_a", "test_win", "test_built"}
        yet = lambda row: {"test_a": {"kind": "yet", "row": row, "reason": "r", "file": "test_x.py", "whole": False}}
        self.assertEqual(mark_findings(rows, v("0.1.1"), yet("W1"), names, set(), False), [])
        for row, words in (("W9", "no row W9"), ("W2", "W2 is proven"), ("W3", "W3 is due in 0.1.1, not 0.2.0")):
            got = mark_findings(rows, v("0.1.1"), yet(row), names, set(), False)
            self.assertEqual(len(got), 1, (row, got))
            self.assertIn(words, got[0])
        got = mark_findings(rows, v("0.1.1"), yet("W5"), names, {"test_built"}, False)
        self.assertIn("W5 is built here", got[0])

    def test_G14_12_no_test_of_a_windows_row_carries_a_mark_by_itself_or_by_its_file(self):
        rows, names = self._mark_rows(), {"test_a", "test_win", "test_built"}
        for whole in (False, True):
            for m in ({"kind": "yet", "row": "W1"}, {"kind": "unix", "subject": "/var", "twin": None}):
                marks = {"test_win": dict(m, reason="r", file="test_x.py", whole=whole)}
                got = mark_findings(rows, v("0.1.1"), marks, names, set(), False)
                self.assertEqual(len(got), 1, got)
                self.assertIn("test_win proves W4, a Windows row: no mark", got[0])

    def test_G14_12_at_0_2_0_no_not_yet_mark_is_left_and_a_unix_twin_must_pass_on_windows(self):
        rows, names = self._mark_rows(), {"test_a", "test_twin"}
        yet = {"test_a": {"kind": "yet", "row": "W1", "reason": "r", "file": "test_x.py", "whole": False}}
        got = mark_findings(rows, v("0.2.0"), yet, names, set(), True)
        self.assertTrue(any("0.2.0 reads Windows: no test is marked not on Windows yet" in g for g in got), got)
        unix = lambda twin: {"test_a": {"kind": "unix", "subject": "/proc", "twin": twin, "reason": "r",
                                        "file": "test_x.py", "whole": False}}
        self.assertEqual(mark_findings(rows, v("0.1.1"), unix(None), names, set(), False), [])
        self.assertEqual(mark_findings(rows, v("0.1.1"), unix("test_twin"), names, set(), False), [])
        self.assertIn("its Windows twin test_nope is not a test",
                      mark_findings(rows, v("0.1.1"), unix("test_nope"), names, set(), False)[0])
        self.assertIn("its Windows twin test_twin did not pass here",
                      mark_findings(rows, v("0.2.0"), unix("test_twin"), names, set(), True)[0])
        self.assertEqual(mark_findings(rows, v("0.2.0"), unix("test_twin"), names, {"test_twin"}, True), [])

    def test_G14_12_on_windows_a_marked_test_is_not_run_here_and_never_proven(self):
        rows = [{"id": "X1", "seen": "s", "promise": "p", "codon": "G1.1", "owner": "maintainer",
                 "first_ship_in": "0.1.0", "ship_in": "0.1.0", "test": ["test_a"], "proven": "", "filed": ""}]
        self.assertEqual(gate_findings(rows, v("0.1.0"), set()), ["X1: its test test_a was not collected or did not pass"])
        self.assertEqual(gate_findings(rows, v("0.1.0"), set(), not_run={"test_a"}), [])
        self.assertFalse(is_proven(rows[0]))

    def test_G14_12_a_windows_only_test_is_not_run_here_elsewhere_and_counts_on_windows_only_by_its_pass(self):
        """The maintainer's ruling of 2026-12-05 (a): a windows_only test counts toward a row or a codon only by its
        own pass on Windows; skipped anywhere else, it is not run here, never a pass and never proven."""
        win = {"test_w": {"kind": "win", "subject": "a job object", "twin": None, "reason": "r", "file": "test_x.py",
                          "whole": False}}
        unix = {"test_u": {"kind": "unix", "subject": "/proc", "twin": None, "reason": "r", "file": "test_x.py",
                           "whole": False}}
        both = dict(win, **unix)
        self.assertEqual(not_run_of(both, on_windows=False), {"test_w"})
        self.assertEqual(not_run_of(both, on_windows=True), {"test_u"})
        rows = [{"id": "X1", "seen": "s", "promise": "On Windows a tree is held.", "codon": "G3.9",
                 "owner": "maintainer", "first_ship_in": "0.2.0", "ship_in": "0.2.0", "test": ["test_a", "test_w"],
                 "proven": "", "filed": ""}]
        self.assertEqual(gate_findings(rows, v("0.2.0"), {"test_a"}, not_run=not_run_of(win, False)), [])
        self.assertEqual(gate_findings(rows, v("0.2.0"), {"test_a"}, not_run=not_run_of(win, True)),
                         ["X1: its test test_w was not collected or did not pass"])
        self.assertEqual(gate_findings(rows, v("0.2.0"), {"test_a", "test_w"}, not_run=not_run_of(win, True)), [])
        self.assertFalse(is_proven(rows[0]))

    def test_G14_12_a_windows_only_mark_may_stand_on_a_windows_rows_test_and_its_unix_twin_is_a_test(self):
        rows, names = self._mark_rows(), {"test_a", "test_win", "test_built", "test_twin"}
        win = lambda twin: {"test_win": {"kind": "win", "subject": "a job object", "twin": twin, "reason": "r",
                                         "file": "test_x.py", "whole": False}}
        self.assertEqual(mark_findings(rows, v("0.2.0"), win(None), names, set(), False), [])
        self.assertEqual(mark_findings(rows, v("0.2.0"), win("test_twin"), names, set(), True), [])  # on Windows
        self.assertIn("its Unix twin test_nope is not a test",
                      mark_findings(rows, v("0.2.0"), win("test_nope"), names, set(), False)[0])
        self.assertIn("its Unix twin test_twin did not pass here",
                      mark_findings(rows, v("0.2.0"), win("test_twin"), names, set(), False)[0])
        self.assertEqual(mark_findings(rows, v("0.2.0"), win("test_twin"), names, {"test_twin"}, False), [])
        with tempfile.TemporaryDirectory() as d:  # a whole file is never windows_only: whole_file acts on Windows
            with open(os.path.join(d, "test_x.py"), "w", encoding="utf-8") as f:
                f.write("import marks\nmarks.whole_file(marks.windows_only('r', 'a job object'))\n")
            self.assertEqual(read_marks(d)[1], ["test_x.py: whole_file takes a mark that keeps a test from Windows"])

    def test_G14_12_windows_alone_runs_each_windows_only_test_by_itself_and_passes_only_its_own_pass(self):
        """The maintainer's word of 2026-12-05: a windows_only test's pass counts only from
        a run where it ran by itself, by its node id. windows_alone.py runs every test the marks hold as Windows' own,
        each in a process of its own (-v, its node id), and names each with its outcome, one line each: PASSED only
        from a finish line that says one test ran, none skipped, the run succeeded. A failure, a skip, and a run that
        ends early are each NOT PASSED; a test with no mark is not run; any not PASSED, or none found, ends 1. Written
        into a cp1252 stream, as on Windows."""
        import io
        import windows_alone
        with tempfile.TemporaryDirectory() as d:
            seen = os.path.join(d, "seen.txt")
            with open(os.path.join(d, "marks.py"), "w", encoding="utf-8") as f:  # the mark, acting on every system
                f.write("def windows_only(reason, subject, unix_twin=None):\n    return lambda fn: fn\n")
            head = ("import os, sys, unittest\nsys.path.insert(0, %r)\nimport finish\nsys.path.insert(0, %r)\n"
                    "import marks\n\n\ndef saw(name):\n    with open(%r, 'a', encoding='utf-8') as f:\n"
                    "        f.write('%%s %%s\\n' %% (os.getpid(), name))\n\n\n" % (TESTS, d, seen))
            tail = "\n\nif __name__ == '__main__':\n    finish.main()\n"
            a = head + ("class A(unittest.TestCase):\n"
                        "    @marks.windows_only('r', 's')\n    def test_pass(self):\n        saw('test_pass')\n\n"
                        "    @marks.windows_only('r', 's')\n    def test_red(self):\n        saw('test_red')\n"
                        "        self.fail('planted')\n\n"
                        "    @marks.windows_only('r', 's')\n    def test_skipped(self):\n        saw('test_skipped')\n"
                        "        self.skipTest('planted, not run here')\n\n"
                        "    def test_unmarked(self):\n        saw('test_unmarked')\n" + tail)
            b = head + ("class B(unittest.TestCase):\n"
                        "    @marks.windows_only('r', 's')\n    def test_early(self):\n        saw('test_early')\n"
                        "        os._exit(0)\n" + tail)
            for n, text in (("test_a.py", a), ("test_b.py", b)):
                with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                    f.write(text)
            raw = io.BytesIO()
            out = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
            self.assertEqual(windows_alone.alone(d, out=out), 1)
            out.flush()
            said = raw.getvalue().decode("cp1252").splitlines()
            with open(seen, encoding="utf-8") as f:
                ran = [line.split() for line in f.read().splitlines()]
            lines = [x for x in said if x.startswith("alone: ")]
            self.assertEqual(lines, [
                "alone: test_a.py A.test_pass: PASSED",
                "alone: test_a.py A.test_red: NOT PASSED (exit 1; failures 1, errors 0)",
                "alone: test_a.py A.test_skipped: NOT PASSED (not run here: test_skipped: planted, not run here)",
                "alone: test_b.py B.test_early: NOT PASSED (exit 0 and no finish line: the run ended before its last "
                "test)"])
            self.assertEqual(said[-1], "NOT GREEN: 3 of 4 windows_only tests not PASSED")
            self.assertEqual(sorted(n for _, n in ran), ["test_early", "test_pass", "test_red", "test_skipped"])
            self.assertEqual(len({p for p, _ in ran}), 4, "a test ran beside another in one process")
            for n in ("test_a.py", "test_b.py"):
                os.remove(os.path.join(d, n))
            with open(os.path.join(d, "test_a.py"), "w", encoding="utf-8") as f:
                f.write(head + "class A(unittest.TestCase):\n    @marks.windows_only('r', 's')\n"
                        "    def test_pass(self):\n        pass\n" + tail)
            out = io.StringIO()
            self.assertEqual(windows_alone.alone(d, out=out), 0)
            self.assertEqual(out.getvalue().splitlines()[-2:], ["alone: test_a.py A.test_pass: PASSED",
                                                                "all 1 windows_only tests PASSED, each run by itself"])
            os.remove(os.path.join(d, "test_a.py"))
            out = io.StringIO()
            self.assertEqual(windows_alone.alone(d, out=out), 1)
            self.assertEqual(out.getvalue().splitlines()[-1],
                             "no windows_only test found: nothing ran, so this is not green")

    def test_G14_12_windows_alone_names_every_windows_only_test_of_the_suite_and_passes_none_off_windows(self):
        """The suite's own windows_only tests, read by the gate's reader, each named by windows_alone.py with its
        outcome; off Windows the mark keeps each from running, so each is NOT PASSED in its mark's words, never a
        pass, and the run ends 1. On Windows each must pass by itself."""
        import io
        import windows_alone
        found, problems = read_marks(TESTS)
        self.assertEqual(problems, [])
        own = sorted((m["file"], m["cls"], t) for t, m in found.items() if m["kind"] == "win")
        self.assertTrue(own, "no windows_only test in the suite")
        out = io.StringIO()
        code = windows_alone.alone(TESTS, out=out)
        lines = [x for x in out.getvalue().splitlines() if x.startswith("alone: ")]
        self.assertEqual([x.split(": ")[1] for x in lines], [f"{f} {c}.{t}" for f, c, t in own])
        if os.name == "nt":
            red = [x for x in lines if x.split(": ", 2)[2] != "PASSED"]
            self.assertEqual((code, len(red)), (0, 0), "each that did not pass, uncut:\n" + "\n".join(red))
        else:
            self.assertEqual(code, 1)
            for (f, c, t), line in zip(own, lines):
                self.assertEqual(line, f"alone: {f} {c}.{t}: NOT PASSED (not run here: {t}: "
                                       f"{marks.windows_only(found[t]['reason'], found[t]['subject'], found[t]['twin']).words()})")

    def test_G14_1_the_six_ways_are_refused_for_a_windows_only_test_too(self):
        """The family's six ways (and the honest one) planted with a windows_only mark: on Windows, and elsewhere, each
        is refused by a gate: the plan check (named, not passed, not marked), the twice check or the skip check."""
        probe = (
            "import unittest\nimport marks\n\n"
            "class T(unittest.TestCase):\n"
            "    @marks.windows_only('the reason', 'a job object')\n"
            "    def test_wprobe_honest(self):\n"
            "        pass\n\n"
            "    def helper(self):\n"
            "        return\n\n"
            "        @marks.windows_only('r', 's')\n"
            "        def test_wprobe_after_a_return(self):\n"
            "            pass\n\n"
            "    @marks.windows_only('r', 's')\n"
            "    def xtest_wprobe_renamed(self):\n"
            "        pass\n\n"
            "    if False:\n"
            "        @marks.windows_only('r', 's')\n"
            "        def test_wprobe_under_if_false(self):\n"
            "            pass\n\n"
            "    @unittest.skip('a planted skip')\n"
            "    @marks.windows_only('r', 's')\n"
            "    def test_wprobe_skipped(self):\n"
            "        pass\n\n"
            "    @marks.windows_only('r', 's')\n"
            "    def test_wprobe_shadowed(self):\n"
            "        self.fail('the real body')\n\n"
            "    def test_wprobe_shadowed(self):\n"
            "        pass\n\n"
            "_OLD = \'\'\'\n"
            "    @marks.windows_only('r', 's')\n"
            "    def test_wprobe_in_a_string(self):\n"
            "        pass\n"
            "\'\'\'\n")
        six = ["test_wprobe_after_a_return", "test_wprobe_renamed", "test_wprobe_under_if_false",
               "test_wprobe_skipped", "test_wprobe_shadowed", "test_wprobe_in_a_string"]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "test_wprobe.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(probe)
            before = len(NOT_RUN_HERE)
            ran = tests_that_ran(d)
            del NOT_RUN_HERE[before:]
            found, problems = read_marks(d)
            twice, disguised = defined_twice(path), [x.split(":")[0] for x in disguised_skips(path)]
        self.assertEqual(problems, [])
        self.assertEqual(sorted(found), ["test_wprobe_honest", "test_wprobe_shadowed", "test_wprobe_skipped"])
        self.assertEqual(ran, {"test_wprobe_honest", "test_wprobe_shadowed"} if os.name == "nt" else {"test_wprobe_shadowed"})
        for on_windows in (False, True):
            plan = (set(six) | {"test_wprobe_honest"}) - ran - not_run_of(found, on_windows)
            refused = {t: [g for g, hit in (("the plan check", t in plan), ("the twice check", t in twice),
                                             ("the skip check", t in disguised)) if hit] for t in six}
            self.assertEqual([t for t, by in refused.items() if not by], [], (on_windows, refused))
            honest_counted = "test_wprobe_honest" not in plan
            self.assertEqual(honest_counted, (not on_windows) or "test_wprobe_honest" in ran, on_windows)

    def test_G14_12_a_link_this_account_may_not_make_is_not_run_here_in_words_never_a_pass(self):
        """A standard Windows account without Developer Mode is refused a link (WinError 1314, the privilege not
        held). A test that needs one is then not run here, in words that name the refusal; any other failure to make
        a link is the test's own and stays an error. On a machine that allows it the link is made."""
        with tempfile.TemporaryDirectory() as top:
            target, path = os.path.join(top, "target"), os.path.join(top, "link")
            refused = OSError(1, "A required privilege is not held by the client")
            refused.winerror = 1314
            with mock.patch("os.symlink", side_effect=refused):
                with self.assertRaises(unittest.SkipTest) as said:
                    marks.link(target, path)
            self.assertIn("may not make a link (WinError 1314", str(said.exception))
            other = OSError(17, "File exists")
            with mock.patch("os.symlink", side_effect=other):
                with self.assertRaises(OSError) as raised:
                    marks.link(target, path)
            self.assertIs(raised.exception, other)
            made = []
            with mock.patch("os.symlink", side_effect=lambda t, p, *a, **k: made.append((t, p))):
                marks.link(target, path)
            self.assertEqual(made, [(target, path)])

    def test_G14_12_every_link_a_test_makes_goes_through_the_marks_link(self):
        """So a refused link is never a pass and never a bare error: no test file calls os.symlink itself."""
        bare = []
        for name in sorted(os.listdir(TESTS)):
            if name.endswith(".py") and name != "marks.py":
                for n in ast.walk(ast.parse(fread(os.path.join(TESTS, name)))):
                    if isinstance(n, ast.Attribute) and n.attr == "symlink" and getattr(n.value, "id", "") == "os":
                        bare.append(f"{name}:{n.lineno}")
        self.assertEqual(bare, [])

    def test_G14_12_every_mark_in_the_suite_holds(self):
        marks, problems = read_marks(TESTS)
        self.assertEqual(problems, [])
        rows = jload(os.path.join(ROOT, "PROMISES.json"))["rows"]
        self.assertEqual(mark_findings(rows, version_in(ROOT)[0], marks, all_test_names(), ran_here(), os.name == "nt"),
                         [])

    def test_G14_12_every_file_that_wrote_a_finish_line_has_its_tests_not_run_here_listed_green_or_not(self):
        """A reader adds the counts: a test not run here is listed with its reason for every file that wrote its
        finish line, a file that is not green included. Written into a cp1252 stream, as on Windows."""
        import io
        import run_all
        head = "import sys, unittest\nsys.path.insert(0, %r)\nimport finish\n\nclass T(unittest.TestCase):\n" % TESTS
        tail = "\nif __name__ == '__main__':\n    finish.main()\n"
        files = {"test_f.py": head + ("    @unittest.skip('planted, not run here')\n"
                                      "    def test_s(self):\n        pass\n\n"
                                      "    def test_red(self):\n        self.fail('planted')\n" + tail),
                 "test_g.py": head + ("    @unittest.skip('planted too')\n    def test_t(self):\n        pass\n\n"
                                      "    def test_ok(self):\n        pass\n" + tail)}
        with tempfile.TemporaryDirectory() as d:
            for n, text in files.items():
                with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                    f.write(text)
            raw = io.BytesIO()
            out = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
            self.assertEqual(run_all.run_all(d, out=out), 1)
            out.flush()
            said = raw.getvalue().decode("cp1252")
        self.assertIn("not run here: test_f.py: test_s: planted, not run here", said)
        self.assertIn("not run here: test_g.py: test_t: planted too", said)
        self.assertIn("NOT GREEN: test_f.py: exit 1; ran 2, failures 1", said)

    def test_G14_12_a_whole_file_mark_acts_only_on_windows_and_is_never_green_there(self):
        """Off Windows the marked file runs as before, every test; on Windows (its name told so) it runs none, says
        why with its count, ends 0, and run_all lists it as not run here, never green."""
        import io
        import run_all
        text = ("import sys, unittest\nsys.path.insert(0, %r)\nimport marks\n"
                "marks.whole_file(marks.not_on_windows_yet('D75', 'reads /proc'))\nimport finish\n\n"
                "class T(unittest.TestCase):\n    def test_one(self):\n        self.assertTrue(True)\n\n"
                "    def test_two(self):\n        self.assertTrue(True)\n\n"
                "if __name__ == '__main__':\n    finish.main()\n") % TESTS
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "test_w.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            said = io.StringIO()
            self.assertEqual(run_all.run_all(d, out=said), 0)
            if os.name != "nt":
                self.assertIn("--- test_w.py: finished, 2 ran", said.getvalue())
            else:  # on Windows itself the mark acts in this run too: its words, never green
                self.assertIn("not run here: test_w.py, 2 tests: not on Windows yet (D75, due 0.2.0): reads /proc",
                              said.getvalue())
                self.assertNotIn("--- test_w.py: finished", said.getvalue())
            fin = os.path.join(d, "fin.json")
            run = subprocess.run([sys.executable, "-I", "-c", "import os, runpy, sys; os.name = 'nt'; "
                                  "sys.argv = [sys.argv[1]]; runpy.run_path(sys.argv[0], run_name='__main__')", path],
                                 env=dict(os.environ, DASHBOARD_FINISH=fin), capture_output=True, text=True,
                                 encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
            self.assertEqual(run.returncode, 0, run.stderr)
            with open(fin, encoding="utf-8") as f:
                line = json.loads(f.read())
            self.assertEqual((line["ran"], line["ok"], line["tests"]), (0, False, 2))
            self.assertEqual(line["not_run_here"], "not on Windows yet (D75, due 0.2.0): reads /proc")
            with mock.patch.object(run_all, "finish_of", lambda *a: line):
                said = io.StringIO()
                self.assertEqual(run_all.run_all(d, out=said), 0)
            words = said.getvalue()
            self.assertIn("not run here: test_w.py, 2 tests: not on Windows yet (D75, due 0.2.0): reads /proc", words)
            self.assertNotIn("--- test_w.py: finished", words)
            self.assertEqual(words.strip().splitlines()[-1],
                             "all 0 test files that ran finished green; 2 tests not run here, in 1 whole file")

    def test_G14_12_every_test_call_that_decodes_a_programs_output_names_its_encoding(self):
        """On Windows a call with text=True and no encoding decodes in the code page (cp1252 on the hosted runner and
        on a laptop), so a character of ours such as the middle dot comes back as two: every such call names its
        encoding."""
        found = []
        for n in sorted(os.listdir(TESTS)):
            if not n.endswith(".py"):
                continue
            for call in ast.walk(ast.parse(fread(os.path.join(TESTS, n)))):
                if isinstance(call, ast.Call):
                    kw = {k.arg for k in call.keywords if k.arg}
                    if kw & {"text", "universal_newlines"} and "encoding" not in kw:
                        found.append(f"{n}:{call.lineno}")
        self.assertEqual(found, [])

    def test_G14_12_every_test_call_that_opens_a_file_for_text_names_its_encoding(self):
        """On Windows a file opened for text with no encoding is read and written in the code page (cp1252 on the
        hosted runner), so a middle dot written by a test is byte 0xb7, which a reader of UTF-8 cannot read: every
        open() and os.fdopen() not opened in binary, and every Path's read_text and write_text, names its encoding.
        os.open is bytes and is not one. The tool's own files are held the same."""
        found = []
        for folder in (TESTS, os.path.join(ROOT, "scripts")):
            for n in sorted(os.listdir(folder)):
                if n.endswith(".py"):
                    found += [f"{n}:{line}" for line in text_calls_without_encoding(fread(os.path.join(folder, n)))]
        self.assertEqual(found, [])

    def test_G14_12_every_file_a_test_opens_is_closed_by_it(self):
        """A file read as open(p).read() is closed only when the interpreter gets to it: each such file is a
        ResourceWarning in the log of every run (seen on the hosted runner, on Linux and on Windows). A file is opened
        in a with, or read by a helper that closes it. The tool's own files are held the same."""
        found = []
        for folder in (TESTS, os.path.join(ROOT, "scripts")):
            for n in sorted(os.listdir(folder)):
                if n.endswith(".py"):
                    found += [f"{n}:{line}" for line in opens_left_open(fread(os.path.join(folder, n)))]
        self.assertEqual(found, [])
        self.assertEqual(opens_left_open("open(p).read()\nopen(p, encoding='utf-8').readlines()\n"
                                         "with open(p) as f:\n    f.read()\nfread(p)\nos.open(p, 0)\n"
                                         "open(p, 'w').close()\n"), [1, 2])

    def test_G14_12_the_check_of_text_calls_tells_each_form(self):
        said = text_calls_without_encoding(
            "open(p)\nopen(p, 'w')\nopen(p, mode='a')\nopen(p, m)\nos.fdopen(fd, 'w')\nq.read_text()\nq.write_text(t)\n"
            "open(p, 'rb')\nopen(p, 'wb')\nopen(p, encoding='utf-8')\nos.open(p, os.O_RDONLY)\n"
            "os.fdopen(fd, 'w', encoding='utf-8')\nq.read_text('utf-8')\nq.write_text(t, 'utf-8')\n"
            "d.read_text(root, path)\nq.write_text(t, encoding='utf-8')\n")
        self.assertEqual(said, [1, 2, 3, 4, 5, 6, 7])

    def test_G14_12_on_windows_the_suites_folders_are_outside_the_profile_or_nothing_runs(self):
        import io
        from unittest import mock
        import run_all
        self.assertEqual(run_all.ROOT_NAMES, ("DASHBOARD_TEST_ROOT", "RUNNER_TEMP"))  # a sitting's first, a runner's next
        clean = {k: v for k, v in os.environ.items() if k not in run_all.ROOT_NAMES}
        with mock.patch.object(run_all.os, "name", "posix"), mock.patch.dict(os.environ, clean, clear=True):
            self.assertIsNone(run_all.suite_root())  # elsewhere: the system's own temporary folder
        with mock.patch.object(run_all.os, "name", "nt"):
            with mock.patch.dict(os.environ, dict(clean, RUNNER_TEMP="R", DASHBOARD_TEST_ROOT="S"), clear=True):
                self.assertEqual(run_all.suite_root(), "S")
            with mock.patch.dict(os.environ, dict(clean, RUNNER_TEMP="R"), clear=True):
                self.assertEqual(run_all.suite_root(), "R")
            with tempfile.TemporaryDirectory() as profile:
                inside = os.path.join(profile, "AppData", "Local", "Temp")
                for root in (inside, profile):  # a folder inside the profile, or the profile itself: refused
                    with mock.patch.dict(os.environ, dict(clean, USERPROFILE=profile, DASHBOARD_TEST_ROOT=root,
                                                          RUNNER_TEMP="R"), clear=True):
                        self.assertEqual(run_all.suite_root(), "", root)
                        with tempfile.TemporaryDirectory() as d:
                            with open(os.path.join(d, "test_x.py"), "w", encoding="utf-8") as f:
                                f.write("raise SystemExit('this file must never run')\n")
                            said = io.StringIO()
                            self.assertEqual(run_all.run_all(d, out=said), 1)
                            self.assertIn("the one set is inside it", said.getvalue())
                            self.assertNotIn("=== test_x.py", said.getvalue())
                self.assertFalse(os.path.exists(inside))  # refused before anything was made there
            with mock.patch.dict(os.environ, clean, clear=True), tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, "test_x.py"), "w", encoding="utf-8") as f:
                    f.write("raise SystemExit('this file must never run')\n")
                said = io.StringIO()
                self.assertEqual(run_all.run_all(d, out=said), 1)
                self.assertIn("set DASHBOARD_TEST_ROOT", said.getvalue())
                self.assertNotIn("=== test_x.py", said.getvalue())  # nothing ran
        guard = fread(os.path.join(TESTS, "machine_guard.py"))
        self.assertIn('os.environ.get("DASHBOARD_TEST_ROOT") or os.environ.get("RUNNER_TEMP")', guard)
        for k in ("TEMP", "TMP", "TMPDIR"):
            self.assertIn(f'"{k}"', guard)
        self.assertIn("tempfile.tempdir = _TEMP", guard)

    def test_G14_15_the_typed_lines_are_the_readmes_and_reach_both_windows_shells_from_a_spaced_home(self):
        sys.path.insert(0, TESTS)
        import typed_lines as t
        lines = t.typed_lines(fread(os.path.join(ROOT, "README.md")))
        # From 0.2.0 the README adds the family's catalog, which holds this plugin beside the others; the repository's own
        # catalog stays for a walk's branch, by the documented #ref form (WALK_ADD), and its pin still says which tree this is.
        refs = [p["source"]["ref"] for p in json.loads(fread(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))["plugins"]]
        self.assertIn(refs, [[t.TAG], [t.WALK]])
        self.assertEqual(lines, [f"claude plugin marketplace add {t.FAMILY_REPO}", f"claude plugin install {t.NAME}@{t.FAMILY}"])
        self.assertEqual(t.WALK_ADD, f"claude plugin marketplace add {t.REPO}#{t.WALK}")
        self.assertEqual(t.typed_lines("x\n```bash\nclaude plugin a\n```\nclaude plugin b\n```text\nclaude plugin c\n```\n"),
                         ["claude plugin a"])  # bash blocks only, never a line outside one
        self.assertEqual([sh for _, sh in t.SHELLS], ["powershell.exe", "pwsh.exe"])  # 5.1 and 7, never cmd
        self.assertEqual(t.shell_line("pwsh.exe", lines[0])[-2:], ["-Command", lines[0]])  # the line whole, as typed
        src = fread(os.path.join(TESTS, "typed_lines.py"))
        self.assertIn('prefix="home two "', src)  # every home of the check holds a space
        self.assertNotRegex(src, r"cmd(\.exe)?\s*/[ck]")  # no line, no path, through cmd /c or /k
        self.assertEqual(t.asks_login(["Added marketplace", "Please run /login to sign in"]), "Please run /login to sign in")
        self.assertEqual(t.asks_login(["Successfully installed plugin"]), "")
        self.assertEqual(src.count("subprocess.run("), src.count("env=installer_env()") + src.count("env=env"))  # no
        # shell of the check is started with the environment it was handed
        self.assertIn("THE INSTALL FAILED, not the README's lines", src)  # an install that fails is never the lines'
        # PowerShell 7 hands its module path to what it starts, by whatever spelling (Windows' Python keeps keys in upper
        # case); none reaches a child, and never two spellings of one key. Plain dicts: os.environ is never set here, and
        # every check is a yes or no, so a failure never prints an environment.
        for base in ({"PSModulePath": "C:\\ps7\\Modules", "PATH": "p"}, {"PSMODULEPATH": "C:\\ps7\\Modules", "PATH": "p"},
                     {"PSModulePath": "C:\\ps7\\Modules", "PSMODULEPATH": "C:\\ps7\\Modules", "Path": "q", "PATH": "p"}):
            self.assertTrue(t.has_module_path(base), "the look misses a spelling")
            for name, env in (("the installer", t.installer_env(base)), ("a shell", t.home_env("h", "b", base))):
                self.assertFalse(t.has_module_path(env), f"a module path handed on to {name}")
                upper = [k.upper() for k in env]
                self.assertTrue(len(upper) == len(set(upper)), f"two spellings of one key handed on to {name}")
            path = [v for k, v in t.home_env("h", "b", base).items() if k.upper() == "PATH"]
            self.assertTrue(path == ["b" + os.pathsep + "p"], "the bin folder first on the one path")
        # The probes say yes, no, a version, a program's path or why not, never a value. Both shells and their answers are
        # planted: no test starts a shell of this machine (G14.3); the real start is typed_lines.py's own, on Windows.
        for code, word in ((0, "yes"), (1, "no")):
            def child(args, code=code, **kept):
                return subprocess.CompletedProcess(args, code, stdout="5.1.26100.1\n", stderr="a value never said")
            with mock.patch.object(t.shutil, "which", lambda sh: "C:\\shells\\" + sh), \
                    mock.patch.object(t.subprocess, "run", child):
                said = t.probe_lines()
            self.assertEqual(sum(line.endswith(f": {word}") for line in said), len(t.SHELLS) * len(t.PROBES) +
                             (word == "no"), said)  # and the module path's own line, no here
            for line in said:
                self.assertRegex(line, r"(: (yes|no)|: not on this machine|: version ([0-9.]+|not read)|: not read \(\w+\)|: started as \S.*)$")
        with mock.patch.object(t.shutil, "which", lambda sh: None):
            self.assertEqual([x for x in t.probe_lines() if x.endswith(": not on this machine")],
                             [f"{label}: not on this machine" for label, _ in t.SHELLS])
        # A child's words, both ways (seen in CI: the installer's check mark stopped the step on cp1252 output): every
        # line goes out through shown(), and every child's bytes are read by a named encoding that never stops on a stray byte.
        self.assertEqual(src.count("print("), 1, "a line printed past shown()")
        self.assertTrue("print(shown(text)" in src, "say() prints past shown()")
        self.assertEqual(src.count("subprocess.run("), src.count('encoding="utf-8", errors="replace",'),
                         "a child's words read with no named encoding, or one that stops on a stray byte")
        said = t.shown("\u2705 installed", "cp1252")
        self.assertTrue(said.encode("cp1252") == said.encode("ascii") and "\\u2705" in said, "a sign cp1252 cannot hold")
        r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.stdout.buffer.write(b'ok \\xff\\xfe\\n')"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60, stdin=subprocess.DEVNULL)  # as every child of typed_lines is read
        self.assertTrue(r.returncode == 0 and r.stdout.startswith("ok ") and "\ufffd" in r.stdout, "a stray byte")
        self.assertTrue(re.search(r"say\(f\"   the installer's exit: \{code\}\"\)", src),
                        "the installer's exit code not said alone, before its words")
        # Which run it is, by name from the run's own environment: the walk form only on our own repository's walk
        # branch by its exact name, main only on a push to main, and anything else (a fork's same-named branch too) other.
        own, fork = "TheWindstorm/windstorm-machine-dashboard", "someone/windstorm-machine-dashboard"
        for env, form in (({"GITHUB_HEAD_REF": "walk-0.1.0", "PR_HEAD_REPO": own}, "walk"),
                          ({"GITHUB_HEAD_REF": "walk-0.1.0", "PR_HEAD_REPO": fork}, "other"),
                          ({"GITHUB_HEAD_REF": "walk-0.1.0"}, "other"),
                          ({"GITHUB_HEAD_REF": "walk-0.1.0x", "PR_HEAD_REPO": own}, "other"),
                          ({"GITHUB_REF": "refs/heads/main"}, "main"),
                          ({"GITHUB_HEAD_REF": "main", "GITHUB_REF": "refs/pull/7/merge", "PR_HEAD_REPO": own}, "other"),
                          ({"GITHUB_HEAD_REF": "band-every-row", "PR_HEAD_REPO": own}, "other"), ({}, "other")):
            self.assertEqual(t.form_of(env), form, env)
        wf = fread(os.path.join(ROOT, ".github", "workflows", "tests.yml"))
        self.assertIn("PR_HEAD_REPO: ${{ github.event.pull_request.head.repo.full_name }}", wf)
        self.assertFalse(re.search(r"(?m)^\s*run:.*\$\{\{", wf), "a value of the run put into a shell line")
        self.assertFalse(re.search(r"GITHUB_HEAD_REF|GITHUB_REF|PR_HEAD_REPO", "".join(re.findall(r'"[^"]*"', "".join(
            l for l in src.splitlines() if "shell_line(" in l)))), "the run's ref put into a shell line")
        # Whether the tag is there has three answers; one that could not be read is a fault, never an absence.
        sha = "a" * 40
        class R:
            def __init__(self, code, out):
                self.returncode, self.stdout = code, out
        def runner(code, out="", boom=None):
            def run(*a, **k):
                if boom:
                    raise boom
                return R(code, out)
            return run
        self.assertEqual(t.remote_ref("refs/tags/v0.1.0", runner(0, sha + "\trefs/tags/v0.1.0\n")), ("yes", sha))
        self.assertEqual(t.remote_ref("refs/tags/v0.1.0", runner(0, "")), ("no", None))
        self.assertEqual(t.remote_ref("refs/tags/v0.1.0", runner(128))[0], "unread")
        self.assertEqual(t.remote_ref("refs/tags/v0.1.0", runner(0, "", OSError()))[0], "unread")
        self.assertEqual(t.remote_ref("refs/tags/v0.1.0", runner(0, "x\trefs/tags/v0.1.0\n"))[0], "unread")
        self.assertEqual(t.file_sum(sha, "scripts/dashboard.py", runner(1)), None)  # not fetched: no sum, never a guess
        self.assertNotIn("secrets.", wf)  # no secret read
        if os.name != "nt":
            self.assertEqual(t.main(), 2)  # elsewhere it says so and runs nothing

    def test_G14_12_the_windows_check_names_every_fault_of_each_step(self):
        import subprocess as sp
        sys.path.insert(0, TESTS)
        import windows_real as w
        ok = lambda code, text="": sp.CompletedProcess([], code, text, "")
        folder = os.path.join("AppData", "Local", "windstorm-machine-dashboard")
        with tempfile.TemporaryDirectory() as home:
            os.makedirs(os.path.join(home, "AppData", "Local"))
            self.assertEqual(w.check(["--version"], 0, "none", ok(0, "windstorm-machine-dashboard 0.2.0\n"), home), [])
            self.assertEqual(w.check(["collect", "--if-made"], 5, "none", ok(5, "taken off here\n"), home), [])
            self.assertTrue(w.check(["collect"], 0, "folder", ok(0, "written\n"), home))  # no folder after it
            os.makedirs(os.path.join(home, folder))
            self.assertEqual(w.check(["collect"], 0, "folder", ok(0, "written\n"), home), [])
            old = w.check(["show"], 0, "folder", ok(8, "Windstorm Machine Dashboard 0.1.0 does not read a Windows "
                                                     "machine yet.\n"), home)
            self.assertEqual(len(old), 2, old)  # its exit, and the old words
            self.assertTrue(any("exit 8, not 0" in f for f in old) and any("old words" in f for f in old))
            bad = w.check(["show"], 0, "folder", sp.CompletedProcess([], 1, "", "Traceback\nNoPlace: x\n"), home)
            self.assertEqual(len(bad), 2, bad)  # exit, stderr
            self.assertIn("not taken away", " ".join(w.check(["uninstall"], 0, "gone", ok(0), home)))
            self.assertEqual(w.check(["uninstall"], 0, "folder", ok(0, "2. Then run: python3 -I x uninstall\n"), home),
                             ["a line says python3"])
            os.makedirs(os.path.join(home, "data"))
            self.assertIn("made outside its folder", " ".join(w.check(["show"], 0, "folder", ok(0, "x\n"), home)))
            self.assertIn("--version's first line", " ".join(w.check(["--version"], 0, "folder", ok(0, "x\n"), home)))
        self.assertEqual([s[1] for s in w.STEPS if s[0] == ["collect", "--if-made"]], [5])  # taken off: nothing made
        self.assertEqual(w.STEPS[-1], (["uninstall"], 0, "gone"))
        if os.name != "nt":  # off Windows it checks nothing and says so
            with open(os.devnull, "w", encoding="utf-8") as dn:
                old, sys.stdout = sys.stdout, dn
                try:
                    self.assertEqual(w.main(), 2)
                finally:
                    sys.stdout = old

    def test_G14_3_the_guard_catches_a_test_that_reaches_this_machine(self):
        """A planted test that starts a program of this machine's (nvidia-smi), lists the real home, or reads the
        machine's own tables fails its run; the same file without that line is green. The tables: /proc and /sys on
        Unix; on Windows a library that reads the machine, a function of kernel32 or advapi32 that is not the tool's
        own token, owner and folder work, and the registry. A library is refused at its load, so that one is caught
        on every system: any but kernel32 and advapi32 by their bare names, by any name or by a path; off Windows by
        no name too (Windows' Python takes no such load)."""
        import run_all
        head = ("import os, subprocess, sys, unittest\nsys.path.insert(0, %r)\nimport machine_guard\nimport ctypes\n"
                "import finish\n\nclass T(unittest.TestCase):\n    def test_x(self):\n") % TESTS
        tail = ("\n\ndef tearDownModule():\n    machine_guard.check()\n\n"
                "if __name__ == '__main__':\n    finish.main()\n")

        def tried(line):
            return f"        try:\n            {line}\n        except Exception:\n            pass"
        bodies = [("        self.assertTrue(True)", 0),  # ctypes imported after the guard: its own start is no reach
                  ("        subprocess.run(['nvidia-smi'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)", 1),
                  (tried("os.listdir(machine_guard.REAL_HOME)"), 1),
                  (tried("ctypes.CDLL('iphlpapi')"), 1),  # refused at its load, before the system is asked
                  (tried("ctypes.CDLL('user32')"), 1),  # a library on no list: any load but the allowed two is a reach
                  (tried("ctypes.CDLL(os.path.join(os.sep, 'elsewhere', 'kernel32.dll'))"), 1)]  # a path, any name
        if os.name == "nt":
            bodies += [(tried("subprocess.run(['schtasks.exe', '/query'], capture_output=True)"), 1),
                       (tried("ctypes.WinDLL('kernel32').OpenProcess"), 1),
                       (tried("ctypes.WinDLL('advapi32').GetNamedSecurityInfoW"), 0),  # the folder's owner: own work
                       (tried("import winreg; winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE')"), 1),
                       # a load by no name: on GitHub's Windows runner none was counted, as Windows' ctypes takes
                       # a name alone and refuses None before it loads anything; nothing is there to catch
                       ("        self.assertRaises(TypeError, ctypes.CDLL, None)", 0)]
        else:
            # no name at all: this process's own symbols, a reach too; and the machine's own tables: the hook
            # refuses the open before it happens, so nothing real is read
            bodies += [(tried("ctypes.CDLL(None)"), 1),
                       (tried("open('/proc/net/tcp').close()"), 1),
                       ("        open('/proc/self/status').close()", 0)]  # the interpreter's own entries stay allowed
        for body, want in bodies:
            with tempfile.TemporaryDirectory() as d:
                with open(os.path.join(d, "test_reach.py"), "w", encoding="utf-8") as f:
                    f.write(head + body + tail)
                with open(os.devnull, "w", encoding="utf-8") as dn:
                    self.assertEqual(run_all.run_all(d, out=dn), want, body)

    def test_G14_3_a_link_taken_away_is_judged_where_it_stands_never_where_it_leads(self):
        """Taking a link or a junction away acts on its own entry and never follows it: the guard judges os.remove and
        os.rmdir by the folder the entry stands in. Following it asked Windows to cross a junction a standard account
        made, which Windows refuses (WinError 448), and named a reach where there was none (D156 on Windows 11,
        2026-12-18). A path through the link is still judged where it leads."""
        top = tempfile.mkdtemp()
        led_to, link = os.path.join(top, "home"), os.path.join(top, "link")
        os.mkdir(led_to)
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(led_to, link)
        else:
            marks.link(led_to, link)
            os.mkdir(os.path.join(led_to, "sub"))
            marks.link(os.path.join(led_to, "sub"), os.path.join(top, "inner"))

        def reaches(path, **k):
            """The home, or Windows' refusal to cross the junction (WinError 448), which the hook counts as a reach
            too: the guard could not read where the call goes, never read as nothing reached."""
            try:
                return machine_guard._in_home(path, **k) is not None
            except OSError as e:
                return os.name == "nt" and getattr(e, "winerror", None) == 448
        with mock.patch.object(machine_guard, "REAL_HOME", os.path.realpath(led_to)), \
                mock.patch.object(machine_guard, "ALLOWED", ()):
            self.assertIsNone(machine_guard._in_home(link, entry=True))  # the link itself, where it stands
            self.assertTrue(reaches(os.path.join(link, "x"), entry=True))  # through it: the home
            if os.name != "nt":  # Windows drops a ".." by the text alone; Unix goes where the link leads, then up
                self.assertTrue(reaches(os.path.join(top, "inner", "..", "x"), entry=True))
                self.assertTrue(reaches(os.path.join(link, "."), entry=True))
            self.assertIsNone(machine_guard._in_home(link + os.sep, entry=True))  # the entry, its name ended by a separator
            self.assertTrue(reaches(link))  # an open or a listing follows it: the home

    def test_G14_3_every_library_the_windows_layer_loads_is_on_a_guard_list_and_its_folder_work_reads_nothing(self):
        """Each library the tool's Windows layer loads is named by the guard: one it refuses as a read of the
        machine (WINDOWS_TABLES; any library off the allow list is refused) or one of the two it allows for the
        tool's own work (WINDOWS_OWN_LIBRARIES); the layer's start and its token and owner calls, all the folder
        work asks of it, look up only WINDOWS_OWN_WORK; and the folder work asks the layer for those two alone."""
        import machine_guard
        src = fread(os.path.join(ROOT, "scripts", "dashboard.py"))
        tree = ast.parse(src)
        loaded = {n.args[0].value.lower() for n in ast.walk(tree) if isinstance(n, ast.Call)
                  and getattr(n.func, "attr", "") == "WinDLL" and n.args and isinstance(n.args[0], ast.Constant)}
        self.assertTrue(loaded)
        self.assertEqual(loaded - machine_guard.WINDOWS_TABLES - machine_guard.WINDOWS_OWN_LIBRARIES, set())
        layer = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_Win")
        own = ("__init__", "_error", "_sid", "_token_sid", "_open_token", "token", "owner")
        looked = set()
        for fn in layer.body:
            if isinstance(fn, ast.FunctionDef) and fn.name in own:
                for n in ast.walk(fn):
                    if isinstance(n, ast.Attribute) and (
                            (isinstance(n.value, ast.Name) and n.value.id in ("k", "a")) or
                            (isinstance(n.value, ast.Attribute) and n.value.attr in ("k32", "adv"))):
                        looked.add(n.attr)
        self.assertTrue(looked)
        self.assertEqual(looked - machine_guard.WINDOWS_OWN_WORK, set())
        for name in ("_mine", "_why_not_mine", "own_folder", "uninstall"):
            fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
            asked = {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Call)
                     and getattr(n.value.func, "id", "") == "_win"}
            self.assertEqual(asked - {"token", "owner"}, set(), name)

    def test_G14_3_a_call_let_through_for_a_test_alone_is_named_by_no_file_of_the_program(self):
        """The guard has one list for the tool and the tests. tests/test_win_uninstall.py lets go of two rights in a child
        process of its own; the program never changes a right, and would not be stopped by the guard if it did."""
        import machine_guard
        name = "AdjustTokenPrivileges"
        self.assertIn(name, machine_guard.WINDOWS_OWN_WORK)
        read = []
        for folder in ("scripts", "hooks", "page"):
            for top, folders, files in os.walk(os.path.join(ROOT, folder)):
                folders[:] = [x for x in folders if x != "__pycache__"]
                for n in files:
                    self.assertNotIn(name, fread(os.path.join(top, n)), n)
                    read.append(n)
        self.assertLessEqual({"dashboard.py", "hooks.json", "register.tsx", "index.html"}, set(read))

    def test_G14_3_a_childs_guard_lets_through_a_stand_in_its_parent_made_under_the_suites_root(self):
        """On Windows every guard in a tree of processes makes its own temp folder under the suite's one root, so a
        process a test starts (a child that imports the guard) looks for the parent's stand-ins under that root, not
        under its own temp folder (seen on GitHub's Windows runner: a child's guard read the parent's stand-in as this
        machine's nvidia-smi). Planted on Windows rules on every system: a stand-in the parent made is let through;
        a program outside the root, or in the guard's own BIN, is still refused, and so is a folder outside the root
        put before the stand-ins on PATH."""
        g = machine_guard
        root = os.path.join(os.path.abspath(os.sep), "planted-suite-root")  # a path only: nothing is made there
        parent = os.path.join(root, "dashboard-guard-parent", "temp", "tmp1")
        child = os.path.join(root, "dashboard-guard-child", "temp")
        own = g._own_root(True, root)
        env = {"HOME": os.path.join(child, "home"), "PATH": g.BIN}
        standin = os.path.join(parent, "nvidia-smi")
        self.assertIsNone(g._child(standin, [standin, "-q"], env, own=own))  # the parent's stand-in, under the root
        outside = os.path.join(os.path.abspath(os.sep), "elsewhere", "nvidia-smi")
        self.assertEqual(g._child(outside, [outside], env, own=own), "ran nvidia-smi")  # outside the root
        in_bin = os.path.join(g.BIN, "nvidia-smi")
        self.assertEqual(g._child(in_bin, [in_bin], env, own=g._own_root(True, os.path.dirname(g._TMP))),
                         "ran nvidia-smi")  # the guard's own BIN, under its root: still refused
        old = os.path.join(child, "tmp")  # the child's own temp folder: the rule before, which refused the stand-in
        self.assertEqual(g._child(standin, [standin], env, own=old), "ran nvidia-smi")
        ahead = dict(env, PATH=os.pathsep.join([parent, g.BIN]))
        self.assertIsNone(g._child(standin, [standin], ahead, own=own))  # a folder of the suite's before the stand-ins
        far = dict(env, PATH=os.pathsep.join([os.path.dirname(outside), g.BIN]))
        self.assertIn("before the stand-ins", g._child(standin, [standin], far, own=own))

    def test_G14_3_only_windows_own_icacls_on_one_path_of_the_suites_own_is_let_through_and_nothing_else_of_it(self):
        """tests/test_win_uninstall.py plants a refusal and another owner with it on Windows itself. The rule is read here
        on every system, with a planted root and program path; nothing is started."""
        g = machine_guard
        root = os.path.join(os.path.abspath(os.sep), "planted-suite-root")
        tool = os.path.join(os.path.abspath(os.sep), "planted-windows", "System32", "icacls.exe")
        mine, far = os.path.join(root, "a run", "file"), os.path.join(os.path.abspath(os.sep), "elsewhere", "file")
        me, other = "*S-1-5-21-1-2-3-1001", "*S-1-5-18"

        def let(*args, exe=tool, first=tool):
            return g._own_permission(exe, [first, *args], root, tool=tool)
        for good in ((mine, "/deny", me + ":(RD)", other + ":(RD)"), (mine, "/deny", me + ":(RC)"),
                     (mine, "/remove:d", me, other), (mine, "/setowner", other)):
            self.assertTrue(let(*good), good)
        for bad in ((far, "/deny", me + ":(RD)"), (far, "/setowner", other), (mine, "/setowner", other, "/T"),
                    (mine, "/grant", me + ":(F)"), (mine, "/deny", me + ":(F)"), (mine, "/reset"), (mine,), (),
                    (os.path.join(root, "*"), "/setowner", other), (os.path.join(root, "..", "elsewhere"), "/setowner", other),
                    (mine, far, "/setowner", other), (os.path.join(root, "file"), far, "/setowner", other), (root, "/setowner", other), ("file", "/setowner", other)):
            self.assertFalse(let(*bad), bad)
        self.assertFalse(let(mine, "/setowner", other, exe=None))   # by its bare place on the line: another could be meant
        self.assertFalse(let(mine, "/setowner", other, exe=os.path.join(root, "icacls.exe")))
        self.assertIn("icacls", g.FORBIDDEN)

    def test_G14_3_every_program_the_tool_starts_is_on_a_guard_list(self):
        """Every program the tool can start is named in the source, and the guard holds each one to FORBIDDEN (a
        loud stand-in in tests) or LEFT_OFF (with a reason). A process started from anywhere but helper() with an
        argument list that is not written out in the source is refused."""
        names, loose = set(), []
        scripts = os.path.join(ROOT, "scripts")
        for fname in sorted(os.listdir(scripts)):
            if not fname.endswith(".py"):
                continue
            tree = ast.parse(fread(os.path.join(scripts, fname)))
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for node in ast.walk(fn):
                    if not isinstance(node, ast.Call):
                        continue
                    called = _call_name(node)
                    if called == "helper" and node.args and isinstance(node.args[0], ast.Constant):
                        names.add(node.args[0].value)
                    elif called in ("run", "Popen", "call", "check_call", "check_output", "system", "execv",
                                    "execvp", "spawnv") and isinstance(node.func, ast.Attribute) and \
                            getattr(node.func.value, "id", "") in ("subprocess", "os"):
                        first = node.args[0] if node.args else None
                        if isinstance(first, (ast.List, ast.Tuple)) and first.elts and isinstance(first.elts[0], ast.Constant):
                            names.add(first.elts[0].value)
                        elif fn.name not in ("helper", "mac_ask"):
                            loose.append(f"{fname}:{node.lineno} in {fn.name}")
        tree = ast.parse(fread(os.path.join(scripts, "dashboard.py")))
        asks = [n.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "MAC_ASKS"]
        self.assertEqual(len(asks), 1)
        names |= {os.path.basename(p) for p, _ in ast.literal_eval(asks[0]).values()}  # G3.11: a Mac's, by fixed path
        self.assertIn("nvidia-smi", names)
        self.assertIn("vm_stat", names)
        self.assertEqual(sorted(names - set(machine_guard.FORBIDDEN) - set(machine_guard.LEFT_OFF)), [],
                         "a program the tool starts that the guard does not hold")
        self.assertEqual(loose, [], "a process started outside helper() from a list not written in the source")

    def test_no_test_file_defines_one_name_twice(self):
        for name in sorted(os.listdir(TESTS)):
            if name.startswith("test_") and name.endswith(".py"):
                self.assertEqual(defined_twice(os.path.join(TESTS, name)), [], f"{name} defines a test name twice")

    def test_no_codon_is_used_twice_in_the_plan(self):
        seen = collections.Counter(re.findall(r"^\| ((?:G|INV)[0-9.]+) \|", plan_text(), re.M))
        self.assertEqual([c for c, n in seen.items() if n > 1], [], "a codon is used for two claims")


@atexit.register
def _say_what_did_not_run():
    for line in NOT_RUN_HERE:
        print(f"not run here: {line}", file=sys.stderr)


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
