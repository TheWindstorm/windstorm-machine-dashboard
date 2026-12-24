"""G10: the mod under the terminal. Claude Code is not started here (the guard holds `claude`), so these tests read the
mod's own source: what it may call on the engine, the one program it starts, what it reads and writes, and that its
copy of fit() draws what the terminal command draws (run in node on the mod's own lines). What the engine does with
the mod is seen at the mod's trial on a stock guest (G10.9), never claimed from here."""
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_guard  # noqa: E402,F401  first, so no test here reaches this machine

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import version_lines  # noqa: E402
import dashboard as d  # noqa: E402

MOD = os.path.join(ROOT, "hooks", "register.tsx")
SKILL = os.path.join(ROOT, "skills", "windstorm-machine-dashboard", "SKILL.md")


def stuck_said(code):
    return re.search(r"const STUCK_SAID = '([^']*)'", code).group(1)

# Every use of the engine the mod may make, and why. Anything else on `$` is refused by the test below.
ALLOWED = {
    "plugin.root": "the plugin's own folder: where the collector's fixed path starts",
    "env.get": "HOME and XDG_DATA_HOME: where the state folder is; on a Mac, PATH: which python3 the start names (G10.17)",
    "session.usage": "the session's own limit windows, in the plain form that makes no request (G7.7)",
    "session.info": "the platform: the state folder's place on a Mac, whether the Mac's fence applies (G10.17), and whether this is Windows (G13.4)",
    "fs.stat": "on a Mac only: where each PATH entry's python3 and the developer tools' two places land (G10.17)",
    "fs.read": "the rows (views.json), page.json, the mark of failed starts and the person's band_rows (config.json, G10.20), in the state folder, nothing else",
    "fs.write": "the mark of failed starts in the state folder, nothing else (G10.15)",
    "fs.exists": "whether the collector's own file is still there, after a start that failed (G13.2); never for config.json, which is read and its refusal judged (G1.9)",
    "ui.panes": "whether the pane is placed: its rows are made only then (G10.14)",
    "process.run": "the collector, by one fixed line (G10.2)",
    "clock.every": "the mod's own timer",
    "clock.after": "one more look, a second after a start that found another run at work (G10.14)",
    "ui.open": "the pane, only when the person asks by the command (D)",
    "ui.close": "the pane, when the person types the command again (D)",
    "command.register": "the one command, /machine-dashboard, that opens and closes the pane (D)",
    "ui.resolve": "the elements to draw with",
    "ui.invalidate": "the band drawn again after its n or p Button moved its own window (G10.20)",
}


def code_of(text):
    """The source with its comments taken out; strings kept as they are (quotes, backticks without nesting)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            i = text.find("\n", i) if text.find("\n", i) >= 0 else n
        elif text.startswith("/*", i):
            i = text.find("*/", i) + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def source():
    with open(MOD, encoding="utf-8") as f:
        return f.read()


class Mod(unittest.TestCase):
    def setUp(self):
        self.code = code_of(source())

    def test_G10_5_every_use_of_the_engine_is_on_the_list(self):
        used = set(re.findall(r"\$\.([a-zA-Z]+)\.([a-zA-Z]+)", self.code))
        self.assertTrue(used, "the reader found no use of the engine at all")
        self.assertEqual(sorted(f"{a}.{b}" for a, b in used if f"{a}.{b}" not in ALLOWED), [])
        bare = re.findall(r"\$\.([a-zA-Z]+)\b(?!\.)", self.code)
        self.assertEqual(bare, [], "a noun of the engine passed whole, out of the list's sight")
        self.assertNotIn("hookEnv", self.code)
        imported = re.findall(r"import\s+(?:type\s+)?\{([^}]*)\}\s+from\s+'([^']+)'", self.code)
        self.assertEqual(sorted({m for _, m in imported}), ["../types", "claude-code"])

    def test_G10_5_every_write_of_the_mod_is_under_the_state_folder(self):
        """The mod writes one file, the mark of failed starts in the state folder; no other write, no store across
        sessions, no settings (row D15)."""
        for bad in ("$.fs.mkdir", "$.fs.remove", "$.fs.rename", "$.store", "$.settings", "hookEnv", "$.process.spawn"):
            self.assertNotIn(bad, self.code, bad)
        self.assertEqual(sorted(set(re.findall(r"\$\.fs\.([a-zA-Z]+)", self.code))), ["exists", "read", "stat", "write"])
        self.assertEqual(self.code.count("$.fs.stat("), 1)  # inside look() alone: a read, never a write (G10.17)
        self.assertEqual(re.findall(r"await look\(\$, (pythonIn\(entry\)|[A-Z_]+)\)", self.code), ["pythonIn(entry)", "TOOLS_LINK", "TOOLS_PYTHON",
                                                                                         "XCODE_PYTHON"])  # D84
        self.assertEqual(re.findall(r"\$\.fs\.exists\((\w+\(\$\))\)", self.code), ["collectorFile($)"])  # it reads, never makes
        self.assertEqual(self.code.count("$.fs.exists("), 1)  # never for config.json, which is read alone (G1.9)
        self.assertIn("text = await $.fs.read(path)", self.code)  # G10.20: a read alone
        self.assertEqual(re.findall(r"\$\.fs\.write\((`[^`]*`)", self.code), [f"`${{folder}}/{d.STARTS_FILE}`"])
        self.assertEqual(self.code.count("$.fs.write("), 1)
        self.assertIn("if (step.write) await $.fs.write(", self.code)  # only what the decision says to write
        self.assertRegex(self.code, r"if \(typeof exe === 'string'\) \{\s*start\(\$, folder, rowsAt, ours, !seenHere, exe\)\s*if \(drewHere\) return\s*\}")
        # `ours`: rows of this tool were read in that folder at that look; the mod makes no folder (G10.15)
        self.assertIn("const folder = folderKept ?? (folderKept = await stateFolder($))", self.code)  # once a session
        self.assertEqual(self.code.count("await stateFolder($)"), 1)

    def test_G10_2_the_mod_starts_only_the_collector_by_one_fixed_line(self):
        self.assertEqual(self.code.count("$.process."), 1)
        # G13.2: two fixed forms, the first look's and every later look's, each one fixed list
        line = re.search(r"function collectorLine\(\$: EngineInterface, first: boolean, exe: string\): readonly string\[\] \{\s*"
                         r"return first \? (\[[^\]]*\]) : (\[[^\]]*\])\s*\}", self.code)
        self.assertIsNotNone(line, "the collector's line is not written out as fixed lists")
        self.assertEqual(line.groups(), ("[exe, '-I', collectorFile($), 'collect']",
                                         "[exe, '-I', collectorFile($), 'collect', '--if-made']"))
        # its first element: python3 by name on Linux, as before; on a Mac the file the fence judged (G10.17)
        self.assertIn("if (pyMac === undefined) pyMac = (await $.session.info()).platform === 'macos'", self.code)
        self.assertIn("if (!pyMac) return (pyKept = 'python3')", self.code)  # Linux: python3 by name, as it was
        self.assertEqual(re.findall(r"pyKept = ([^)\n]+)\)", self.code), ["'python3'", "macStart(pyFound, tools"])
        self.assertRegex(self.code, r"function collectorFile\(\$: EngineInterface\): string \{\s*"
                                    r"return `\$\{\$\.plugin\.root\}/scripts/dashboard\.py`\s*\}")
        self.assertIn('if argv[1:2] == ["collect"]:', d.__loader__.get_source("dashboard"))  # the command it names exists
        self.assertIn('if_made="--if-made" in argv[2:]', d.__loader__.get_source("dashboard"))
        call = re.search(r"(\S+)\s+\$\.process\.run\(collectorLine\(\$, first, exe\), \{ cwd: \$\.plugin\.root, timeoutMs: \d+ \}\)"
                         r"\s*\.then\(", self.code)
        self.assertIsNotNone(call, "the call is not the fixed line")
        self.assertEqual(call.group(1), "void", "the mod waits for the collector")
        chain = self.code[call.end():self.code.index(".finally(", call.end())]
        self.assertIn(".catch(() => undefined)", chain, "a failure of the start, or of its mark, is not caught")
        self.assertIn("const exe = !after && want && !started && due(own, mark, now) ? await pythonHere($, now) : undefined", self.code)
        self.assertRegex(self.code, r"if \(typeof exe === 'string'\) \{\s*start\(\$, folder, rowsAt, ours, !seenHere, exe\)\s*if \(drewHere\) return\s*\}")
        self.assertEqual(self.code.count("start($, folder"), 1)  # the one guarded call
        self.assertIn("const INTERVAL_S = 5", self.code)
        self.assertEqual(d.INTERVAL, 5.0)

    def test_G10_3_the_mod_calls_no_model(self):
        for bad in ("$.model", "$.agent", "$.tool", "prompt.", "model.call", "context:"):
            self.assertNotIn(bad, self.code, bad)
        # this one command only: registered once, its answer marked for display only, nothing else of $.command
        self.assertEqual(re.findall(r"\$\.command\.([a-zA-Z]+)", self.code), ["register"])
        self.assertIn("isTextDisplayOnly: true", self.code)

    def test_G10_16_a_failing_command_handler_still_answers_one_fixed_display_only_line(self):
        self.assertIn("on('command.run', { command: COMMAND }, async $ => ({ text: await paneCommand($), isTextDisplayOnly: "
                      "true }))\n    .catch(() => ({ text: PANE_FAILED, isTextDisplayOnly: true }))", self.code)
        self.assertIn("const PANE_FAILED = 'Machine Dashboard pane: it could not be opened or closed just now; type "
                      "/machine-dashboard again.'", self.code)
        self.assertEqual(self.code.count(".catch(() => ({"), 1)

    def test_G10_16_the_mod_registers_one_command_whose_handler_starts_nothing_and_writes_nothing(self):
        self.assertEqual(self.code.count("$.command.register("), 1)
        self.assertEqual(self.code.count("on('command.run'"), 1)
        self.assertIn("on('command.run', { command: COMMAND }, async $ => ({ text: await paneCommand($), "
                      "isTextDisplayOnly: true }))", self.code)
        self.assertIn("const COMMAND = 'machine-dashboard'", self.code)
        body = self.code[self.code.index("async function paneCommand("):self.code.index("export const register")]
        self.assertEqual(sorted(set(re.findall(r"\$\.([a-zA-Z]+\.[a-zA-Z]+)", body))), ["ui.close", "ui.open", "ui.panes"])
        for bad in ("start(", "$.process", "$.fs", "update("):
            self.assertNotIn(bad, body, bad)
        # an opened pane gets one look, of the kind that starts nothing (tests/test_looks.py runs it)
        self.assertEqual(re.findall(r".*\btick\(.*", body), ["    if (opened.isPlaced) void tick($, true).catch(missed) "])
        self.assertEqual(self.code.count("$.ui.open("), 1)  # the pane is never opened at a session's start
        self.assertEqual(self.code.count("$.ui.open("), body.count("$.ui.open("))
        for said in ("Machine Dashboard pane open; /${COMMAND} closes it.",
                     "Machine Dashboard pane could not be placed${opened.reason ? `: ${opened.reason}` : ''}.",
                     "Machine Dashboard pane: whether it is open could not be read.",
                     "Machine Dashboard pane: whether it opened could not be read."):
            self.assertIn(said, body)
        self.assertNotIn("ctrl", body.lower())  # the person's keys may differ: the line names only the command
        # "closed" only after the panes are read again and this one is not placed, as "open" only on isPlaced
        self.assertIn("return (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)\n"
                      "        ? 'Machine Dashboard pane: it could not be closed.'\n"
                      "        : `Machine Dashboard pane closed; /${COMMAND} opens it again.`\n"
                      "    } catch {\n"
                      "      return 'Machine Dashboard pane: whether it closed could not be read.'", body)  # three answers
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            readme = " ".join(f.read().split())
        # the form the engine lists it in, seen on a stock guest (bare, the plugin's name not before it)
        self.assertIn("the pane opens only when you type `/machine-dashboard`, and the same command closes it", readme)

    def test_G10_4_the_mod_calls_no_network(self):
        for bad in ("$.http", "fetch(", "WebSocket", "XMLHttpRequest", "socketPath", "https://", "import("):
            self.assertNotIn(bad, self.code, bad)
        said = re.findall(r"[`'\"][^`'\"]*http://[^`'\"]*[`'\"]", self.code)
        self.assertEqual(said, ["`page: http://127.0.0.1:${page.port}/${page.key}/`"])  # drawn as text, never asked

    def test_G10_6_the_mod_reads_only_its_four_files_of_the_state_folder(self):
        self.assertEqual(sorted(set(re.findall(r"readJson\(\$, (`[^`]*`)\)", self.code))),
                         ["`${folder}/page.json`", "`${folder}/starts.json`", "`${folder}/views.json`"])
        self.assertIn("const path = `${folder}/config.json`", self.code)  # G10.20: the person's band_rows, the fourth
        self.assertNotIn("snapshot.json", self.code)  # G10.13: a session reads the small rows file, never the snapshot
        self.assertEqual(self.code.count("$.fs.read("), 2)  # inside readJson, and readCap's (G10.20)
        for bad in ("/proc", "/sys", "nvidia", "crontab", "sysctl", "ioreg", "/dev/"):
            self.assertNotIn(bad, self.code, bad)
        self.assertIn("`${home}/Library/Application Support/${NAME}`", self.code)
        self.assertIn("home + '/.local/share'", self.code)
        self.assertEqual(self.code.count("$.env.get("), 3)
        self.assertEqual(self.code.count("await $.env.get("), 3)  # it answers a promise: a folder made of one is wrong
        self.assertIn("pathEntries((await $.env.get('PATH')) ?? null)", self.code)  # G10.17, on a Mac only
        self.assertIn("$.env.get('XDG_DATA_HOME')", self.code)
        self.assertIn('NAME = "windstorm-machine-dashboard"', d.__loader__.get_source("dashboard"))
        self.assertIn("const NAME = 'windstorm-machine-dashboard'", self.code)

    def test_G10_10_an_unchanged_snapshot_writes_nothing(self):
        body = self.code[self.code.index("async function tick("):]
        for atom, held, text in (("band", "heldBand", "textBand"), ("pane", "heldPane", "textPane")):
            self.assertEqual(self.code.count(f"await update($, {atom}"), 1, atom)
            self.assertLess(body.index(f"if ({text} !== {held})"), body.index(f"await update($, {atom}"))
            self.assertLess(body.index(f"{held} = {text}"), body.index(f"await update($, {atom}"))
        self.assertEqual(self.code.count("await update($"), 2)
        self.assertIn("const EVERY_MS = 30000", self.code)
        self.assertEqual(re.findall(r"\$\.clock\.every\(([^,]*),", self.code), ["EVERY_MS"])  # one timer, its pace fixed here: no setting

    def test_G10_14_the_band_is_looked_at_every_30_s_and_the_pane_only_while_placed(self):
        self.assertIn("const EVERY_MS = 30000", self.code)  # one timer: every tick is a look
        self.assertNotIn("BAND_EVERY", self.code)
        body = self.code[self.code.index("async function tick("):]
        self.assertIn("const placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)", body)
        self.assertLess(body.index("if (placed) {"), body.index("await update($, pane"))
        self.assertLess(body.index("await update($, band"), body.index("if (placed) {"))
        self.assertIn("withLimits(views.full as Row[], lim, false)", body)  # G10.19: the band draws the full size
        self.assertIn("withLimits(views.full as Row[], lim, true)", body)  # and the pane the same rows
        self.assertNotIn("views.line", body)
        self.assertNotIn("views.compact", body)
        self.assertIn("`last read ${settledAge(age)} ago`", body)  # the age in settled minutes, and only when old
        self.assertIn("ours && age > OLD_AFTER_S ?", body)
        self.assertIn("const OLD_AFTER_S = 3 * (EVERY_MS / 1000) - INTERVAL_S", self.code)  # at the third look: by 90 s
        self.assertNotIn("humanTime", self.code)

    def test_G10_15_a_failed_start_makes_the_next_wait_longer_and_three_say_so(self):
        """The words and the numbers; what the decision does is run in node (class Decide)."""
        self.assertIn("const RETRY_FIRST_S = 5", self.code)
        self.assertIn("const RETRY_MOST_S = 300", self.code)
        self.assertIn("const STUCK_AFTER = 3", self.code)
        self.assertEqual(stuck_said(self.code), 'not updating: ask here "why is the machine dashboard not updating?"')
        self.assertIn(f"const REFUSED_EXIT = {d.REFUSED_EXIT}", self.code)
        self.assertIn(f"const BUSY_EXIT = {d.BUSY_EXIT}", self.code)
        self.assertIn(".then(r => r.exitCode, () => -1)", self.code)  # an exit not 0, or a start that rejected
        tick = self.code[self.code.index("async function tick("):]
        self.assertIn("if (!after) own = looked(own, rowsAt, mark, now)", tick)  # the end of a look counts no failure
        self.assertIn("old: stuckNow ? STUCK_SAID", tick)
        self.assertIn("said: stuckNow ? STUCK_SAID", tick)
        self.assertIn("print(collect_said(word, state_folder()))", d.__loader__.get_source("dashboard"))  # it says why
        self.assertEqual(d.STARTS_FILE, "starts.json")

    def test_G10_15_the_question_the_band_names_is_the_one_the_skills_text_answers(self):
        question = re.search(r'"([^"]+)"', stuck_said(self.code)).group(1)
        with open(SKILL, encoding="utf-8") as f:
            skill = f.read()
        front = skill.split("---")[1]
        self.assertIn("why the machine dashboard is not updating", front)  # the description names it: the skill loads
        self.assertIn(f"## {question[0].upper()}{question[1:]}", skill)
        self.assertIn(stuck_said(self.code), skill)  # the band's words, quoted where the agent reads them
        self.assertIn("`python3 -I <this skill's base directory>/../../scripts/dashboard.py collect`", skill)
        here = os.path.dirname(SKILL)
        self.assertTrue(os.path.isfile(os.path.normpath(os.path.join(here, "..", "..", "scripts", "dashboard.py"))))
        self.assertIn('if argv[1:2] == ["collect"]:', d.__loader__.get_source("dashboard"))
        self.assertIn("print(collect_said(word, state_folder()))", d.__loader__.get_source("dashboard"))
        for words in ("Paste what it printed, whole", "python3 is not on this session's PATH",
                      "a fault of the dashboard to report",
                      "If its first word is busy, end no process on the strength of it",  # an agent never ends one
                      "End one only when the person asks for that in their own words."):
            self.assertIn(words, skill)
        # no install line: no command of the text installs anything (the words may name Apple's installer, G10.17)
        self.assertEqual([c for c in re.findall(r"`([^`]*)`", skill.lower()) if re.search(r"\binstall\b", c)], [])
        # and in the prose: the bare word once only, in the stop sentence for python3's own words (a new install
        # sentence in plain words turns this red)
        self.assertEqual(len(re.findall(r"\binstall\b", skill.lower())), 1)
        self.assertIn("words about a licence or an install", skill)

    def test_G10_15_the_question_is_shown_whole_or_not_at_all(self):
        said, question = stuck_said(self.code), re.search(r'"[^"]+"', stuck_said(self.code)).group(0)
        items = ["up 2h 3m", "CPU 12%", "load 0.42", "memory 40%", "agents 3"]
        for w in range(1, 161):
            for line in (d.fit("", items, w, said), d.fit("", ["Machine Dashboard"], w, said)):
                self.assertTrue(question in line or '"' not in line, (w, line))
        self.assertIn(question, d.fit("", ["Machine Dashboard"], 80, said))  # at 80 columns, alone, it is shown

    def test_G10_12_the_band_shows_the_link_only_while_the_page_program_renews_it(self):
        self.assertIn(f"const PAGE_BEAT_S = {d.PAGE_BEAT_S:g}", self.code)
        self.assertIn("now - page.alive_at <= 3 * PAGE_BEAT_S", self.code)
        self.assertIn("link: alive ?", self.code)


def _plain_js(ts):
    """The mod's fit block as plain JavaScript: its few type marks taken out."""
    ts = re.sub(r":\s*(\[string, number\]\[\]|Item\[\]|Item|string\[\]|string|number|boolean)(?=[\s,)=;{])", "", ts)
    return ts


class Unlisted(Exception):
    """Something the mod loads that cost_files cannot name: said as a fault, never left out."""


def cost_files(root):
    """D133: every file whose code a cost figure is of, from the plugin itself: its hooks file's modules, what they
    import, the scripts they start from the plugin's folder, and what those scripts name beside themselves. The page
    is not on it: the page's own program reads it, and no figure of row D33 holds that program."""
    def text(rel):
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            return f.read()
    def there(rel):
        return os.path.isfile(os.path.join(root, rel))
    hooks = json.loads(text(".claude-plugin/plugin.json")).get("hooks", "./hooks/hooks.json")
    hooks = posixpath.normpath(hooks)
    registered = json.loads(text(hooks))
    if list(registered) != ["modules"]:
        raise Unlisted("%s registers more than modules: %s" % (hooks, ", ".join(sorted(registered))))
    todo = [posixpath.normpath(posixpath.join(posixpath.dirname(hooks), m)) for m in registered["modules"]]
    found = set()
    while todo:
        rel = todo.pop()
        if rel in found:
            continue
        found.add(rel)
        source, folder = text(rel), posixpath.dirname(rel)
        if rel.endswith(".py"):
            beside = sorted(os.listdir(os.path.join(root, folder)))
            todo += [posixpath.join(folder, n) for n in beside if n != posixpath.basename(rel) and (
                '"%s"' % n in source or n.endswith(".py") and re.search(r"(?m)^\s*(?:import|from) %s\b" % re.escape(n[:-3]), source))]
        elif rel.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs")):
            for name in re.findall(r"""(?m)^\s*(?:import|export|\})[^'"\n]*?['"]([^'"\n]+)['"]\s*;?\s*(?://.*)?$|\b(?:import|require)\(\s*['"`]([^'"`]+)""", source):
                name = name[0] or name[1]
                if name == "claude-code":
                    continue  # the engine's own
                if not name.startswith("."):
                    raise Unlisted("%s imports %s: not a file of this plugin" % (rel, name))
                base = posixpath.normpath(posixpath.join(folder, name))
                hit = [base + e for e in ("", ".ts", ".tsx", ".d.ts", ".js", "/index.ts", "/index.tsx", "/index.d.ts", "/index.js") if there(base + e)]
                if not hit:
                    raise Unlisted("%s imports %s: no such file" % (rel, name))
                todo.append(hit[0])
            todo += re.findall(r"\$\.plugin\.root\}/([\w./-]+)", source)
    return sorted(found)


def cost_sum(root):
    """One sha256 over the list: each file's name and its text, with line ends as git keeps them, and without the
    version's value, which costs nothing: that value alone, found by the reader the version tests use (G14.9)."""
    total = hashlib.sha256()
    for rel in cost_files(root):
        with open(os.path.join(root, rel), "rb") as f:
            text = f.read().replace(b"\r\n", b"\n").decode("utf-8")
        if rel in version_lines.LINES:
            at = version_lines.found(rel, text)
            if not at or not re.fullmatch(version_lines.SHAPE, at.group(1)):
                raise Unlisted("%s holds no version where the version tests read it" % rel)
            text = text[:at.start(1)] + text[at.end(1):]
        one = hashlib.sha256(text.encode("utf-8")).hexdigest()
        total.update(("%s  %s\n" % (one, rel)).encode("utf-8"))
    return total.hexdigest()


def cost_faults(root):
    """D133: what is wrong between the README's cost words, the code row D33 says was measured, and this code."""
    with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
        readme = f.read()
    flat = " ".join(readme[readme.index("## What it costs"):readme.index("## How it is built")].split())
    with open(os.path.join(root, "PROMISES.json"), encoding="utf-8") as f:
        measured = next(r for r in json.load(f)["rows"] if r["id"] == "D33").get("measured_on", {})
    try:
        same = measured.get("sum") == cost_sum(root)
    except Unlisted as e:
        return [str(e)]
    faults = []
    commit = measured.get("commit", "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        faults.append("row D33 does not keep the commit measured")
    elif "at commit " + commit[:7] not in flat:
        faults.append("the README's cost part does not name the commit measured")
    if "on the code this README comes with" in flat and not same:
        faults.append("the README says its cost is of the code it comes with, and that code is not the code measured")
    if not same and "the code has changed since" not in flat and "on the code this README comes with" not in flat:
        faults.append("the code has changed since the cost was measured, and the README does not say so")
    return faults


SMALL = "too small to tell in our sets"


def table_faults(part):
    """G10.11: what is wrong with the README's cost table and its words. Each line gives the sessions open, an idle
    session, what the dashboard adds, and its two parts: the band, and the collector's share; then, over the same clean
    sets, the host's load1 and the guest's steal, least to most (one value where they are the same). A figure below the
    spread of its own sets is not given: the words SMALL stand there."""
    flat, faults, rows = " ".join(part.split()), [], {}
    for n, rest in re.findall(r"(?m)^\|\s*(\d+)\s*\|(.+)\|\s*$", part):
        values = [c.strip() for c in rest.split("|")]
        if len(values) != 6 or not re.fullmatch(r"\d+\.\d(?: to \d+\.\d)?", values[4]) or not re.fullmatch(r"\d+\.\d\d%(?: to \d+\.\d\d%)?", values[5]):
            faults.append("a line of the table does not end with the host's load and the guest's steal: " + n)
            continue
        values = values[:4]
        if values[0] == SMALL or not all(v == SMALL or re.fullmatch(r"\d+\.\d\d%", v) for v in values):
            faults.append("a line of the table is not four figures in % with two decimals: " + n)
            continue
        rows[int(n)] = [None if v == SMALL else round(float(v[:-1]) * 100) for v in values]
    if sorted(rows) != [2, 5, 40]:
        faults.append("the table is not for 2, 5 and 40 sessions: %s" % sorted(rows))
    for n, (_, both, band, share) in sorted(rows.items()):
        if None not in (both, band, share) and abs(band + share - both) > 1:  # each figure is rounded by itself
            faults.append("%d sessions: the two parts are not their sum" % n)
    if "what an idle session costs" in flat and not (rows and all(both is not None and both <= idle * 1.1 for idle, both, _, _ in rows.values())):
        faults.append("the README says the cost is about an idle session's, and the sum is more")
    for words in ("The band runs inside every Claude Code session you have open", "paid once per open session", "each rounded by itself", "Linux only"):
        if words not in flat:
            faults.append("the README does not say: " + words)
    return faults


class Cost(unittest.TestCase):
    def test_G10_11_the_readme_says_the_cost_is_per_session(self):
        """D33: the README says the cost is paid once per open session, in plain words, and every figure it gives is
        one the measured row holds (its proven line), so the README says only what was seen."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        part = readme[readme.index("## What it costs"):readme.index("## How it is built")]
        self.assertEqual(table_faults(part), [])
        flat = " ".join(part.split())
        for words in ("Memory, each session", "The pane, while it is shown",
                      "against the same number of sessions with no mod, measured before and after"):
            self.assertIn(words, flat)
        with open(os.path.join(root, "PROMISES.json"), encoding="utf-8") as f:
            row = next(r for r in json.load(f)["rows"] if r["id"] == "D33")
        self.assertEqual(row["test"], "test_G10_11_the_readme_says_the_cost_is_per_session")
        for figure in re.findall(r"\d+(?:\.\d+)*", part):
            if figure in ("24.04", "2.1.332", "4", "8", "120", "5", "1"):
                continue  # the machine, the version, the width and the windows: said in the row's method too
            self.assertRegex(row["proven"], rf"(?<![\d.]){re.escape(figure)}(?![\d])", figure)  # whole, not inside 0.167

    def test_G10_11_a_cost_table_whose_parts_are_not_its_sum_is_seen(self):
        """The control of the table's check, on made-up tables: a wrong sum, a size left out, a figure not filled in,
        and the words "about what an idle session costs" beside a sum that is more, each come out as a fault."""
        words = "The band runs inside every Claude Code session you have open, so its own part is paid once per open session. Parts each rounded by itself. Linux only.\n\n"
        idle = "In plain words: about what an idle\nsession costs again.\n"
        def table(*rows):
            return "".join("| %d | %.2f%% | %.2f%% | %.2f%% | %.2f%% | 14.6 to 27.1 | 1.00%% |\n" % r for r in rows)
        good = table((2, .21, .43, .24, .20), (5, .22, .30, .20, .10), (40, .25, .17, .15, .02))
        low = table((2, .21, .20, .10, .10), (5, .22, .15, .10, .05), (40, .25, .17, .15, .02))
        for name, part, count in (("right", words + good, 0), ("the words, and a sum inside them", words + idle + low, 0),
                                  ("a wrong sum", words + good.replace("0.43%", "0.24%"), 1),
                                  ("a part too small to tell", words + good.replace("0.15%", SMALL), 0), ("an idle session not told", words + good.replace("0.25%", SMALL), 2),
                                  ("the words, and a sum too small to tell", words + idle + low.replace("0.17%", SMALL), 1), ("the rounding not said", words.replace("each rounded by itself", "") + good, 1),
                                  ("a size left out", words + table((2, .21, .43, .24, .20), (40, .25, .17, .15, .02)), 1),
                                  ("the words, and a sum over them", words + idle + good, 1), ("the words and no table", words + idle, 2),
                                  ("Linux not named", words.replace("Linux only.", "") + good, 1),
                                  ("a figure not filled in", words + good.replace("0.17%", "[x]%"), 2), ("nothing read", "", 5),
                                  ("the load and the steal left out", words + good.replace(" 14.6 to 27.1 | 1.00% |", ""), 4),
                                  ("a steal not in %", words + good.replace("| 1.00% |", "| 1.00 |", 1), 2)):
            self.assertEqual(len(table_faults(part)), count, (name, table_faults(part)))

    def test_G10_11_the_readme_names_the_code_its_cost_figures_were_measured_on(self):
        """D133: row D33 keeps the commit measured and one sum over every file the mod loads and the collector it
        starts; the README names that commit, and calls it the code it comes with only while that sum is this tree's."""
        self.assertEqual(cost_faults(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), [])

    def test_G10_11_a_change_to_any_file_the_mod_loads_is_seen_by_the_cost_sum(self):
        """D133's control, on a copy: the list is made from the manifest, the imports and the script the mod starts, so
        a change to an imported file, a file added to the list, and a load it cannot read each come out as a fault."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        files = cost_files(root)
        self.assertEqual(files, ["hooks/register.tsx", "scripts/dashboard.py", "scripts/prices.json", "types/index.d.ts"])
        extra = "import { x } from './extra'\n"
        mod, tool = "const VERSION = '%s'" % d.VERSION, 'VERSION = "%s"' % d.VERSION
        def bumped(rel):
            def new(text):
                at = version_lines.found(rel, text)
                return text[:at.start(1)] + "9.9.9" + text[at.end(1):]
            return new
        plants = {  # what is planted: the files written into the copy, after their own text where the name is there already
            "nothing": {},
            "line ends alone": None,
            "the version's value alone, in both files": {rel: bumped(rel) for rel in version_lines.LINES},
            "a character beside the version": {"hooks/register.tsx": lambda t: t.replace(mod, mod + ";", 1)},
            "a second constant on the version's line": {"scripts/dashboard.py": lambda t: t.replace(tool, tool + "; X = 1", 1)},
            "the number changed in the tool's other words": {"scripts/dashboard.py": lambda t: t.replace("on a Mac in 0.", "on a Mac in 9.", 1)},
            "no version line in the mod": {"hooks/register.tsx": lambda t: t.replace("const VERSION =", "const VERSION2 =", 1)},
            "a version that is none in the tool": {"scripts/dashboard.py": lambda t: t.replace(tool, 'VERSION = "x"', 1)},
            "a file the mod does not load": {"page/index.html": "<!-- -->", "CHANGELOG.md": "x"},
            "an imported file": {"types/index.d.ts": "// x\n"},
            "the collector's script": {"scripts/dashboard.py": "# x\n"},
            "a file the collector reads beside it": {"scripts/prices.json": " "},
            "an import added": {"hooks/register.tsx": extra, "hooks/extra.ts": "export const x = 1\n"},
            "a second module registered": {"hooks/hooks.json": '{"modules": ["./register.tsx", "./two.ts"]}', "hooks/two.ts": "//"},
            "a registration of another kind": {"hooks/hooks.json": '{"modules": ["./register.tsx"], "hooks": {}}'},
            "an import from a package": {"hooks/register.tsx": "import y from 'other'\n"},
            "an import whose file is not there": {"hooks/register.tsx": "import { z } from './gone'\n"}}
        seen = {}
        for name, plant in plants.items():
            with tempfile.TemporaryDirectory() as copy:
                for rel in files + ["hooks/hooks.json", ".claude-plugin/plugin.json", "page/index.html", "CHANGELOG.md"]:
                    os.makedirs(os.path.dirname(os.path.join(copy, rel)), exist_ok=True)
                    with open(os.path.join(root, rel), "rb") as f, open(os.path.join(copy, rel), "wb") as g:
                        text = f.read().replace(b"\r\n", b"\n")
                        g.write(text.replace(b"\n", b"\r\n") if plant is None else text)
                words = "## What it costs\nMeasured at commit 0123456, on the code this README comes with.\n## How it is built\n"
                row = {"id": "D33", "measured_on": {"commit": "0123456" + "0" * 33, "sum": cost_sum(root)}}
                for rel, text in dict(plant or {}, **{"README.md": words, "PROMISES.json": json.dumps({"rows": [row]})}).items():
                    if callable(text):
                        with open(os.path.join(copy, rel), encoding="utf-8") as f:
                            was = f.read()
                        self.assertNotEqual(text(was), was, (name, rel))  # a plant that plants nothing proves nothing
                        with open(os.path.join(copy, rel), "w", encoding="utf-8") as f:
                            f.write(text(was))
                        continue
                    with open(os.path.join(copy, rel), "w" if rel == "hooks/hooks.json" else "a", encoding="utf-8") as f:
                        f.write(text)
                seen[name] = cost_faults(copy)
        changed = ["the README says its cost is of the code it comes with, and that code is not the code measured"]
        self.assertEqual(seen, {
            "nothing": [], "line ends alone": [], "a file the mod does not load": [],
            "the version's value alone, in both files": [], "a character beside the version": changed,
            "a second constant on the version's line": changed, "the number changed in the tool's other words": changed,
            "no version line in the mod": ["hooks/register.tsx holds no version where the version tests read it"],
            "a version that is none in the tool": ["scripts/dashboard.py holds no version where the version tests read it"],
            "an imported file": changed, "the collector's script": changed, "a file the collector reads beside it": changed,
            "an import added": changed, "a second module registered": changed,
            "a registration of another kind": ["hooks/hooks.json registers more than modules: hooks, modules"],
            "an import from a package": ["hooks/register.tsx imports other: not a file of this plugin"],
            "an import whose file is not there": ["hooks/register.tsx imports ./gone: no such file"]})


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's fit")
class Whole(unittest.TestCase):
    def test_G10_15_the_not_updating_words_are_whole_or_a_shorter_whole_form_at_every_width(self):
        """C: what the band asks a person to type arrives whole, the items giving way; never cut, at any width; and the
        band is fitted to the cells the engine gives it (its column less the five of its [-] mark), less one."""
        text = source()
        block = text[text.index("// fit:start"):text.index("// fit:end")]
        listed = re.search(r"^const STUCK_FORMS = \[(.*)\]$", text, re.M).group(1)
        self.assertTrue(listed.startswith("STUCK_SAID, "), listed)
        forms = [stuck_said(text)] + re.findall(r"'([^']*)'", listed)
        self.assertEqual(len(forms), 3)
        js = os.path.join(tempfile.mkdtemp(), "whole.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(_plain_js(block) + "\nconst a = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                    "process.stdout.write(JSON.stringify(a.cases.map(c => fitWhole(c[0], c[1], c[2], a.forms, 0))));\n"
                    "process.stderr.write(JSON.stringify([...Array(151).keys()].map(i => fitNamed(['Machine Dashboard', 17], i + 10, a.forms))));\n")
        items = [["up 2h 3m", 8], ["CPU 12%", 7], ["load 0.42", 9], ["memory 40%", 10], ["/ 71%", 5], ["agents 10", 9]]
        cases = [[h, its, w] for h in ("", "Machine   ") for its in (items, [["Machine Dashboard", 17]], [])
                 for w in range(10, 161)]
        arg = os.path.join(os.path.dirname(js), "cases.json")
        with open(arg, "w", encoding="utf-8") as f:
            json.dump({"cases": cases, "forms": forms}, f)
        run = subprocess.run(["node", js, arg], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        self.assertEqual(run.returncode, 0, run.stderr)
        for (h, its, w), line in zip(cases, json.loads(run.stdout)):
            self.assertLessEqual(len(line), w, (w, line))
            whole = [t for t in forms if t in line]
            if w >= len(h) + len(forms[-1]):
                self.assertTrue(whole, (w, line))  # room for the shortest form: a form is there, whole
            question = re.search(r'"[^"]+"', forms[0]).group(0)
            self.assertTrue('"' not in line or question in line, (w, line))  # the question whole or not at all
            if w >= len(h) + len(forms[0]):
                self.assertIn(forms[0], line, (w, line))  # the items gave way to the whole words
        for w, line in zip(range(10, 161), json.loads(run.stderr)):  # the name gave way: no count stands for it
            self.assertNotRegex(line, r"(^|· )\+\d", (w, line))
            self.assertTrue(line.startswith("Machine Dashboard · ") or w < 17 + 3 + len(forms[0]), (w, line))
        self.assertIn("if (v.rows === null) return [fitNamed(['Machine Dashboard', 17], width, forms(v.said))]", text)
        self.assertIn("e.props.bodyColumns - FIT_MARGIN", text)
        self.assertIn("(e.viewport?.columns ?? 80) - 5 - FIT_MARGIN", text)
        self.assertIn("(e.props.bodyColumns ?? PANE_WIDTH) - FIT_MARGIN", text)
        self.assertIn("const FIT_MARGIN = 1", text)
        self.assertNotIn("Math.max(10, e.viewport?.columns ?? 80)", text)


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's fit")
class Fit(unittest.TestCase):
    def test_G10_6_the_mods_fit_draws_what_the_terminal_command_draws(self):
        text = source()
        block = text[text.index("// fit:start"):text.index("// fit:end")]
        js = os.path.join(tempfile.mkdtemp(), "fit.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(_plain_js(block) + "\nconst cases = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                    "process.stdout.write(JSON.stringify(cases.map(c => fit(c[0], c[1], c[2], c[3], c[4]))));\n")
        heads = ["", "Machine   ", "          ", "Listening "]
        lists = [["Machine Dashboard"], ["up 2h 3m", "CPU 12%", "load 0.42", "memory 40%", "/ 71%", "hottest 54 C warm"],
                 ["日本語のプロセス 3", "école 1", "plain words here", "x"], ["one-very-long-item-that-will-not-fit-anywhere-narrow"],
                 [], ["", "a", ""]]
        tails = ["", "last read 3 s ago", "last read 2m 5s ago", "last read under a minute ago"]
        cases, want = [], []
        for h in heads:
            for items in lists:
                for t in tails:
                    for more in (0, 1, 87):
                        for w in range(1, 121):
                            cases.append([h, [[i, d.cells(i)] for i in items], w, t, more])
                            want.append(d.fit(h, items, w, t, more))
        data = os.path.join(os.path.dirname(js), "cases.json")
        with open(data, "w", encoding="utf-8") as f:
            json.dump(cases, f, ensure_ascii=False)
        out = subprocess.run(["node", js, data], capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                             encoding="utf-8")
        self.assertEqual(out.returncode, 0, out.stderr)
        got = json.loads(out.stdout)
        self.assertEqual(len(got), len(want))
        bad = [(c[0], [i[0] for i in c[1]], c[2], c[3], g, w) for c, g, w in zip(cases, got, want) if g != w]
        self.assertEqual(bad[:5], [], f"{len(bad)} of {len(want)} lines differ")

    def test_G10_6_the_snapshot_carries_the_rows_the_terminal_command_draws(self):
        snap = {"tool": d.NAME, "format": d.FORMAT, "at": 1_800_000_000.0, "panels": {
            "machine": {"uptime": {"answer": d.VALUE, "value": 7200.0, "at": 1_800_000_000.0},
                        "load": {"answer": d.VALUE, "value": [0.5, 0.4, 0.3]}},
            "burning": {"processes": {"answer": d.VALUE, "at": 1_800_000_000.0, "value": {"mine": [{"program": "日本語のプロセス", "count": 1,
                                                                             "cpu_now": 3.0, "memory": 1, "oldest_s": 5}]}}}}}
        now = snap["at"] + 2
        v = d.views(snap, now)
        self.assertEqual(sorted(v), ["compact", "full", "line"])
        for size in v:
            for w in (20, 40, 80, 120):
                again = []
                for r in v[size]:
                    row = (r["head"], [i[0] for i in r["items"]], w, d._age(snap, now, d.INTERVAL) if r["age"] else "")
                    again += d._laid(*row) if size != "line" and w >= d.WRAP_FROM else [d.fit(*row)]
                self.assertEqual([ln for ln in again if ln.strip()], d.draw(snap, size, w, now), (size, w))
            for r in v[size]:
                for text, n in r["items"]:
                    self.assertEqual(n, d.cells(text))


DECIDE_RUN = r"""
const out = {};
const BUSY = BUSY_EXIT, FAIL = 2;
// three sessions answered busy inside one healthy run: nothing counted, nothing written, nothing said
{ let writes = 0, M = { ...NO_MARK }; const res = [];
  for (let k = 0; k < 3; k++) {
    let o = { ...CLEAR };
    o = looked(o, 90, M, 100);
    const go = due(o, M, 100);
    const st = ended(o, BUSY, M, 100.5, 90, true); o = st.own; if (st.write) writes++;
    o = looked(o, 99.8, M, 110);
    res.push([go, o.failed, o.pending, stuck(o, M, 110)]);
  }
  out.healthyBusy = { res, writes }; }
// one collector hangs holding the lock: the session's own count, doubling, the question after three
{ let o = { ...CLEAR }, starts = [], stuckAt = null, writes = 0;
  for (let now = 100; now <= 400; now += 10) {
    o = looked(o, 90, NO_MARK, now);
    if (stuck(o, NO_MARK, now) && stuckAt === null) stuckAt = now;
    if (due(o, NO_MARK, now)) { starts.push(now); const st = ended(o, BUSY, NO_MARK, now + 0.5, 90, true); o = st.own; if (st.write) writes++; }
  }
  out.hang = { starts, stuckAt, writes, failed: o.failed }; }
// ten sessions whose starts fail inside one tick period count one, with one mark written
{ let M = { ...NO_MARK }, writes = 0; const failed = [];
  for (let k = 0; k < 10; k++) {
    const st = ended({ ...CLEAR }, FAIL, M, 100 + 0.05 * k, 90, true);
    if (st.write) { writes++; M = st.write; }
    failed.push(st.own.failed);
  }
  out.tenOneTick = { failed, writes, mark: M }; }
// a count is cleared by rows newer than its start, never by the rows' age
{ const o = { failed: 2, nextAt: 130, seenAt: 90, pending: false, pendingSeen: -1 };
  out.cleared = [looked(o, 90, NO_MARK, 5000).failed, looked(o, 95, NO_MARK, 5000).failed]; }
// a clock moved back: rows of this tool other than those counted clear the count, though their time is smaller;
// a look with no rows clears nothing
{ const o = { failed: 3, nextAt: 1030, seenAt: 1000, pending: false, pendingSeen: -1 };
  const p = { ...CLEAR, pending: true, pendingSeen: 1000 };
  out.back = [looked(o, 900, NO_MARK, 905).failed, stuck(looked(o, 900, NO_MARK, 905), NO_MARK, 905),
              looked(o, -1, NO_MARK, 905).failed, looked(p, 900, NO_MARK, 905).failed, looked(p, -1, NO_MARK, 905).failed]; }
// a mark that names a time further ahead than the longest wait is not believed
{ const far = { failed: 5, nextAt: 100 + RETRY_MOST_S + 1 };
  out.far = [due({ ...CLEAR }, far, 100), stuck({ ...CLEAR }, far, 100)]; }
// a refusal, and a folder with no rows of this tool: counted by the session, nothing written
{ const r = ended({ ...CLEAR }, REFUSED_EXIT, NO_MARK, 100, 90, true);
  const n = ended({ ...CLEAR }, FAIL, NO_MARK, 100, -1, false);
  const ok = ended({ ...CLEAR }, 0, NO_MARK, 100, 90, true);
  out.noWrite = [r.write, r.own.failed, n.write, n.own.failed, due(n.own, NO_MARK, 105), due(n.own, NO_MARK, 110), ok.write, ok.own.failed]; }
{ // G2.12: exit 6 beside rows of a known format, and beside none: no mark, no failure, its own wait to the cap
  let own = { ...CLEAR }; const seen = [];
  for (let t = 100, i = 0; i < 9; i++) { const st = ended(own, NEWER_EXIT, NO_MARK, t, 90, true); own = st.own;
    seen.push([st.write, own.failed, own.newer, own.nextAt - t, stuck(own, NO_MARK, t)]); t = own.nextAt; }
  const back = ended(own, 0, NO_MARK, 5000, 4990, true).own;
  const none = ended({ ...CLEAR }, NEWER_EXIT, NO_MARK, 100, -1, false);
  out.newer = { seen, back: [back.newer, back.nextAt, back.failed], none: [none.write, none.own.failed, none.own.newer] }; }
{ // G13.2: exit 5, taken off: no mark, no failure, its own wait to the cap; a count from before says no question
  let own = { ...CLEAR, failed: 3, nextAt: 0 }; const seen = [stuck(own, NO_MARK, 100)];
  for (let t = 100, i = 0; i < 8; i++) { const st = ended(own, OFF_EXIT, { failed: 4, nextAt: t - 1 }, t, -1, false); own = st.own;
    seen.push([st.write, own.off, own.nextAt - t, stuck(own, { failed: 4, nextAt: t + 5 }, t)]); t = own.nextAt; }
  const back = ended(own, 0, NO_MARK, 5000, 4990, true).own;
  out.off = { seen, back: [back.off, back.newer, back.failed] }; }
{ // G13.2: the collector's own file gone: every failed start is taken off, never the question; with it there,
  // the same failures say the question after three
  const run = there => { let own = { ...CLEAR }; const said = [];
    for (let t = 100, i = 0; i < 10; i++) { const st = ended(own, exitOf(2, there), NO_MARK, t, -1, false); own = st.own;
      said.push(stuck(own, NO_MARK, t)); t = Math.max(t + 10, own.nextAt); }
    return [said.indexOf(true), own.off, own.failed]; };
  out.gone = { absent: run(false), there: run(true), unasked: run(null), ok: exitOf(0, false) }; }
{ // G2.12: the mod's order of versions, over the pairs the test sends in PAIRS
  out.order = PAIRS.map(([a, b]) => { const x = versionParts(a), y = versionParts(b);
    return x === null || y === null ? null : Math.sign(compareVersions(x, y)); });
  // fresh rows: wanted when an older version wrote them, or one whose version is no version; not for this one or newer
  out.wanted = [wanted(1, '0.0'), wanted(1, VERSION), wanted(1, VERSION + '.1'), wanted(1, '9.0'), wanted(1, null),
                wanted(1, 'x'), wanted(1, '9'.repeat(5000)), wanted(6, VERSION), wanted(6, '9.0')]; }
{ // G13.2: refused first looks keep the first form and ask the question at the third; set up seen, by any proof
  let own = { ...CLEAR }, seen = false; const forms = [];
  for (let t = 100, i = 0; i < 4; i++) { forms.push(!seen); const st = ended(own, REFUSED_EXIT, NO_MARK, t, -1, false);
    own = st.own; seen = sawSetUp(seen, false, REFUSED_EXIT); forms.push(stuck(own, NO_MARK, t)); t = own.nextAt; }
  out.unseen = forms;
  out.seenBy = [sawSetUp(false, true, null), sawSetUp(false, false, 0), sawSetUp(false, false, BUSY_EXIT),
                sawSetUp(false, false, NEWER_EXIT), sawSetUp(false, false, OFF_EXIT), sawSetUp(false, false, -1),
                sawSetUp(false, false, 1), sawSetUp(false, false, REFUSED_EXIT), sawSetUp(false, false, null),
                sawSetUp(true, false, REFUSED_EXIT)]; }
process.stdout.write(JSON.stringify(out));
"""
VERSION_PAIRS = [["0.1.0", "0.1.0.1"], ["0.1.0.1", "0.1.1"], ["0.1", "0.1.0"], ["1.0", "0.9.9"], ["10.0", "9.0"],
                 ["01.2", "1.2"], ["0.0", "0.0.0"], ["12345678901234567890", "12345678901234567891"],
                 ["99999999999999999999.1", "99999999999999999999.0"], ["1." * 15 + "12", "1." * 15 + "11"],
                 ["1." * 16 + "1", "1"], ["9" * 5000, "1"], ["0.1.0rc1", "0.1.0"], ["", "1"], ["1..2", "1.2"],
                 ["0.2.0", "0.2.0"]]


MACFENCE_RUN = r"""
const L = (kind, realPath) => ({ kind, realPath, error: null })
const E = message => ({ kind: null, realPath: null, error: message })
const ENOENT = E("stat '/x/python3' failed: ENOENT"), EACCES = E("stat '/x/python3' failed: EACCES")
const out = {}
out.entries = pathEntries("bin:/usr/local/bin/::/opt/homebrew/bin:./x:/usr/bin").map(pythonIn)
out.empty = [pathEntries(null), pathEntries("")]
out.words = [lookWord(L("file", "/a"), "file"), lookWord(ENOENT, "file"), lookWord(EACCES, "file"),
             lookWord(L("other", null), "file"), lookWord(L("dir", "/d"), "file"), lookWord(L("dir", "/d"), "dir")]
out.homebrew = macStart(firstPython(["/opt/homebrew/bin", "/usr/bin"], [L("file", "/opt/homebrew/Cellar/python@3.15/bin/python3.15")]), null)
const apple = firstPython(["/usr/local/sbin", "/usr/bin"], [ENOENT, L("file", "/usr/bin/python3")])
out.apple = apple
const XCODE = "/Applications/Xcode.app/Contents/Developer/usr/bin/python3"
out.appleLinkYes = macStart(apple, toolsWord(L("dir", "/Applications/Xcode.app/Contents/Developer"), ENOENT, ENOENT))
out.appleCltYes = macStart(apple, toolsWord(ENOENT, L("file", "/Library/Developer/CommandLineTools/usr/bin/python3"), ENOENT))
out.appleNo = macStart(apple, toolsWord(ENOENT, ENOENT, ENOENT))
out.appleUnread = macStart(apple, toolsWord(EACCES, ENOENT, ENOENT))
out.appleUnknown = macStart(apple, toolsWord(L("other", null), ENOENT, ENOENT))
out.wrapperLandsOnApple = macStart(firstPython(["/h/bin"], [L("file", "/usr/bin/python3")]), toolsWord(ENOENT, ENOENT, ENOENT))
// D84: Xcode's own python3, the third tools read: yes, no and could not be read, each with the other two absent
out.xcodeWords = [toolsWord(ENOENT, ENOENT, L("file", XCODE)), toolsWord(ENOENT, ENOENT, ENOENT),
                  toolsWord(ENOENT, ENOENT, EACCES), toolsWord(ENOENT, ENOENT, L("other", null)),
                  toolsWord(ENOENT, ENOENT, L("dir", XCODE))]
out.xcodeOnly = macStart(apple, toolsWord(ENOENT, ENOENT, L("file", XCODE)))
out.xcodeUnreadCltYes = macStart(apple, toolsWord(ENOENT, L("file", "/Library/Developer/CommandLineTools/usr/bin/python3"), EACCES))
out.unreadPassedOver = firstPython(["/a", "/b"], [EACCES, L("file", "/b/python3")])
out.none = [macStart(firstPython(["/a"], [ENOENT]), null), macStart(firstPython([], []), null)]
out.again = [readAgain(0, 299), readAgain(0, 300), readAgain(100, 50)]
// the module's own start decision, against a planted engine whose answers change between starts (stats counted)
const files = {}, CLT = "/Library/Developer/CommandLineTools/usr/bin/python3"
let stats = 0
const planted = {
  session: { info: async () => ({ platform: "macos" }) },
  env: { get: async k => (k === "PATH" ? "/usr/bin" : null) },
  fs: { stat: async path => { stats++; const f = files[path]; if (!f) throw new Error(`stat '${path}' failed: ENOENT`); return f } },
}
files["/usr/bin/python3"] = { kind: "file", realPath: "/usr/bin/python3" }
files[CLT] = { kind: "file", realPath: CLT }
;(async () => {
  const seq = []
  const at = async t => { const b = stats; const r = await pythonHere(planted, t); seq.push([t, r, stats - b]) }
  await at(0)          // the walk (1 read) and the tools read (2): Apple's, with its tools
  delete files[CLT]    // the tools taken away, as in a repair
  await at(20)         // the tools read again before this start: no, so held
  await at(60)         // held: no read before 5 minutes have passed
  files[CLT] = { kind: "file", realPath: CLT }
  await at(200)        // put back, still inside the 5 minutes: held, no read
  await at(320)        // read again: the walk and the tools read
  await at(330)        // the next start of Apple's: the tools read again (3), the walk kept
  out.sequence = seq
  // D84: a Mac with Xcode alone (no link, no command line tools): Apple's python3 is started, read by the module itself
  delete files[CLT]
  files[XCODE] = { kind: "file", realPath: "/Applications/Xcode.app/Contents/Developer/Library/Frameworks/Python3.framework/Versions/3.9/bin/python3" }
  const before = stats
  out.xcodeOnlyModule = [await pythonHere(planted, 700), stats - before]
  delete files[XCODE]
  out.noneOfThreeModule = [await pythonHere(planted, 720), stats - before]
  console.log(JSON.stringify(out))
})()
"""


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's limits")
class Limits(unittest.TestCase):
    """G7.7: the mod's limit windows, run as it is in node, on a stand-in of what $.session.usage() gives. A stand-in is
    an idea of the engine, never the engine: the real windows are seen at the signed-in sitting (row D66)."""

    @classmethod
    def setUpClass(cls):
        text = source()
        block = text[text.index("// limits:start"):text.index("// limits:end")]
        block = re.sub(r"^type [^\n]*$", "", block, flags=re.M)
        block = re.sub(r":\s*(?:Record<string, string>|unknown|number|string|Item\[\])(?=[\s,)={;])", "", block)
        js = os.path.join(tempfile.mkdtemp(), "limits.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(block + "\nconst a = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                    "const off = c => c[2] == null ? undefined : Array.isArray(c[2]) ? (s => s < c[2][0] ? c[2][1] : c[2][2]) : (s => c[2]);\n"
                    # D158: the default road (no offset handed in) against this machine's own Date for the same moment
                    "const T = 1764600000 - 60, N = 1764600000, dt = new Date(T * 1000), dn = new Date(N * 1000);\n"
                    "const hm = `${dt.getHours() % 12 || 12}:${String(dt.getMinutes()).padStart(2, '0')} ${dt.getHours() < 12 ? 'AM' : 'PM'}`;\n"
                    "const same = dt.getFullYear() === dn.getFullYear() && dt.getMonth() === dn.getMonth() && dt.getDate() === dn.getDate();\n"
                    "const byDate = '5-hour 10% used, reset ' + (same ? 'at ' + hm : ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][dt.getDay()] + ' ' + hm);\n"
                    "process.stdout.write(JSON.stringify([a.map(c => limitItems(c[0], c[1], off(c))), NO_WINDOWS, byDate]));\n")
        arg = os.path.join(os.path.dirname(js), "cases.json")
        now = 1764600000.0  # 2025-12-01T14:40:00Z
        dt = __import__("datetime")
        iso = lambda s: dt.datetime.fromtimestamp(now + s, dt.timezone.utc).isoformat()
        at = lambda text: dt.datetime.fromisoformat(text).timestamp()  # a moment written in UTC
        five = lambda when: [{"kind": "five_hour", "percentUsed": 10, "resetsAt": when}]
        # every case hands in its clock's offset (minutes east of UTC): no TZ is read or set, on any leg (D158)
        cls.cases = {
            "both": ([{"kind": "five_hour", "percentUsed": 23.5, "resetsAt": iso(2 * 3600 + 5 * 60)},
                      {"kind": "seven_day", "percentUsed": 7, "resetsAt": iso(3 * 86400 + 3600)}], now, 0),
            "other": ([{"kind": "spend_limit", "percentUsed": 112, "resetsAt": iso(40 * 60)},
                       {"kind": "five_hour", "percentUsed": 0, "resetsAt": iso(-1)},
                       {"kind": "seven_day", "percentUsed": 1}], now, 0),
            "junk": ([{"kind": "five_hour"}, {"percentUsed": 3}, None, {"kind": "five_hour", "percentUsed": "9"},
                      {"kind": "x" * 60, "percentUsed": 1}], now, 0),
            "none": ([], now, 0), "not a list": ("", now, 0),
        }
        # D158: before its reset, the words 6671738 printed (run there, node 22.24.0), held as they are
        for s in (1, 59, 60, 61, 3600, 5 * 3600):
            cls.cases[f"in {s} s"] = (five(iso(s)), now, 0)
        # D158: at and after the reset, its clock time, at the edges of the day, the week, the year and a DST change
        dst = [at("2025-11-02T06:00:00+00:00"), -240, -300]  # the offset changes between the reset and now
        for name, reset, then, off in (
                ("same day", "2025-12-01T13:40:00", "2025-12-01T14:40:00", 0),
                ("past by 1 s", "2025-12-01T14:39:59", "2025-12-01T14:40:00", 0),
                ("at the reset", "2025-12-01T14:40:00", "2025-12-01T14:40:00", 0),
                ("after midnight", "2025-12-01T00:05:00", "2025-12-01T14:40:00", 0),
                ("yesterday across midnight", "2025-12-01T23:50:00", "2025-12-02T00:10:00", 0),
                ("six days less a minute", "2025-12-02T12:01:00", "2025-12-08T12:00:00", 0),
                ("six days exactly", "2025-12-02T12:00:00", "2025-12-08T12:00:00", 0),
                ("seven days", "2025-12-01T12:00:00", "2025-12-08T12:00:00", 0),
                ("yesterday in the last year", "2025-12-31T23:00:00", "2026-01-01T10:00:00", 0),
                ("before the year boundary", "2025-12-20T09:00:00", "2026-01-01T10:00:00", 0),
                ("east of UTC", "2025-12-01T13:40:00", "2025-12-01T14:40:00", 330),
                ("across a DST change, days", "2025-11-01T13:00:00", "2025-11-03T14:00:00", dst),
                ("across a DST change, same day", "2025-11-02T05:30:00", "2025-11-02T12:00:00", dst)):
            cls.cases[name] = (five(reset + "+00:00"), at(then + "+00:00"), off)
        cls.cases["default road"] = (five(iso(-60)), now, None)
        with open(arg, "w", encoding="utf-8") as f:
            json.dump(list(cls.cases.values()), f)
        run = subprocess.run(["node", js, arg], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        assert run.returncode == 0, run.stderr
        got, cls.none, cls.by_date = json.loads(run.stdout)
        cls.out = dict(zip(cls.cases, got))

    def test_G7_7_each_window_the_session_reports_is_named_with_its_part_used_and_its_reset(self):
        self.assertEqual([i[0] for i in self.out["both"]],
                         ["5-hour 23.5% used, resets in 2h 5m", "week 7% used, resets in 3d 1h"])

    def test_G7_7_a_reset_past_or_absent_is_said_as_it_stands_and_a_count_past_100_is_kept(self):
        self.assertEqual([i[0] for i in self.out["other"]],
                         ["spend_limit 112% used, resets in 40 min", "5-hour 0% used, reset at 2:39 PM", "week 1% used"])

    def test_G7_7_a_reset_passed_is_said_as_its_clock_time_never_resets_now(self):
        """D158: a window whose reset has passed was said to reset now, hours later too: FALSE. Its reset is said as the
        clock time it was, and "resets now" is never said."""
        self.assertEqual([self.out[n][0][0] for n in ("same day", "past by 1 s", "at the reset")],
                         ["5-hour 10% used, reset at 1:40 PM", "5-hour 10% used, reset at 2:39 PM",
                          "5-hour 10% used, reset at 2:40 PM"])
        self.assertFalse([t for items in self.out.values() for t, _ in items if "resets now" in t])

    def test_G7_7_before_its_reset_a_window_counts_down_as_before(self):
        """D158: the side before the reset is held: the words 6671738 printed, run there, not typed from memory."""
        self.assertEqual({s: self.out[f"in {s} s"][0][0] for s in (1, 59, 60, 61, 3600, 5 * 3600)},
                         {1: "5-hour 10% used, resets in 1 min", 59: "5-hour 10% used, resets in 1 min",
                          60: "5-hour 10% used, resets in 1 min", 61: "5-hour 10% used, resets in 2 min",
                          3600: "5-hour 10% used, resets in 1h", 18000: "5-hour 10% used, resets in 5h"})

    def test_G7_7_a_passed_reset_takes_the_clock_words_at_the_edges_of_the_day_week_and_year(self):
        """D158: the collector's clock words (G10.23), ported: today a time; within six days a weekday and a time; before
        that a month and day, with the year when it is another; the clock's offset handed in, so no TZ is read."""
        self.assertEqual({n: self.out[n][0][0][len("5-hour 10% used, "):] for n in (
            "after midnight", "yesterday across midnight", "six days less a minute", "six days exactly", "seven days",
            "yesterday in the last year", "before the year boundary", "east of UTC", "across a DST change, days",
            "across a DST change, same day")},
            {"after midnight": "reset at 12:05 AM", "yesterday across midnight": "reset Mon 11:50 PM",
             "six days less a minute": "reset Tue 12:01 PM", "six days exactly": "reset Dec 2", "seven days": "reset Dec 1",
             "yesterday in the last year": "reset Wed 11:00 PM", "before the year boundary": "reset Dec 20, 2025",
             "east of UTC": "reset at 7:10 PM", "across a DST change, days": "reset Sat 9:00 AM",
             "across a DST change, same day": "reset at 1:30 AM"})

    def test_G7_7_a_passed_reset_takes_this_machines_own_clock_by_default(self):
        """D158: with no offset handed in, the words are this machine's own Date for that moment, on any leg's zone."""
        self.assertEqual(self.out["default road"][0][0], self.by_date)

    def test_G7_7_a_window_without_a_number_is_not_drawn_and_never_a_0(self):
        self.assertEqual([i[0] for i in self.out["junk"]], ["a limit window 1% used"])

    def test_G7_7_none_given_is_no_item_and_the_pane_says_so_in_plain_words(self):
        self.assertEqual((self.out["none"], self.out["not a list"]), ([], []))
        self.assertEqual([i[0] for i in self.none], ["Claude Code gave no limit window in this session"])

    def test_G7_7_an_items_columns_are_its_text_and_the_mod_calls_usage_without_a_breakdown(self):
        for name, items in self.out.items():
            for text, cols in items:
                self.assertEqual(cols, len(text), name)
        self.assertIn("const u = await $.session.usage()\n", source())  # its plain form: no breakdown, so no request
        self.assertIn("return { rateLimits: u.rateLimits, contextShare: u.context }", source())
        self.assertNotRegex(source(), r"session\.usage\(\{")

    def test_G7_7_the_usage_is_asked_at_most_once_in_60_s_and_a_countdown_still_moves(self):
        text = source()
        block = text[text.index("// usage:start"):text.index("// usage:end")]
        block = re.sub(r":\s*(?:Promise<unknown> \| null|Promise<unknown>|EngineInterface|number)(?=[\s,)={;])", "", block)
        js = os.path.join(tempfile.mkdtemp(), "usage.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(block + """
let asked = 0, mode = 'ok'
const $ = { session: { usage: async () => { asked++; if (mode === 'fail') throw new Error('no'); return { rateLimits: [asked], context: { percent: asked } } } } }
;(async () => {
  const out = []
  for (const t of [0, 10, 59.9]) out.push([await sessionWindows($, t), asked])
  out.push([await sessionWindows($, 60), asked])
  mode = 'fail'
  out.push([await sessionWindows($, 121), asked]); out.push([await sessionWindows($, 130), asked])
  mode = 'ok'
  out.push([await sessionWindows($, 182), asked]); out.push([await sessionWindows($, 5), asked])
  out.push([await Promise.all([sessionWindows($, 300), sessionWindows($, 300)]), asked])
  process.stdout.write(JSON.stringify([out, USAGE_EVERY_S]))
})()
""")
        run = subprocess.run(["node", js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        self.assertEqual(run.returncode, 0, run.stderr)
        out, every = json.loads(run.stdout)
        self.assertEqual(every, 60)
        def R(n):
            return {"rateLimits": [n], "contextShare": {"percent": n}}
        F = {"rateLimits": [], "contextShare": None}
        self.assertEqual(out, [[R(1), 1], [R(1), 1], [R(1), 1], [R(2), 2],      # 0 s, 10, 59.9: one call; 60: the next
                              [F, 3], [F, 3],                                   # a failed call: no window, kept 60 s
                              [R(4), 4], [R(5), 5], [[R(6), R(6)], 6]])         # 182: asked; a clock moved back: asked; two looks at once: one ask
        self.assertIn("const usage: any = await sessionWindows($, now)", text)
        self.assertIn("limitItems(usage?.rateLimits, now)", text)  # the countdown is made anew in every look

    def test_G7_7_the_pane_has_a_row_of_its_own_and_the_band_takes_the_windows_after_its_first_item(self):
        text = source()
        self.assertIn("const items = none ? [...NO_WINDOWS, ...lim.items] : lim.items", text)
        self.assertIn("return [...rows.slice(0, 1), { head: 'Limits    ', items, age: false, marks }, ...rows.slice(1)]", text)
        self.assertIn("items: [...first.items.slice(0, 1), ...items, ...first.items.slice(1)]", text)  # G7.8: with the words for none
        self.assertIn("if (!first) return rows", text)

    def test_G7_8_none_given_is_said_in_the_band_in_short_words_where_the_windows_would_stand(self):
        """Row D154: in every signed-in dress since 2026-12-06 the pane said Claude Code gave no limit window and the
        band drew nothing for it. "None given" is a measured answer, so the band says it too, in short words, where the
        windows would stand (after its first item); the pane keeps its own words, and a window is never shown as 0."""
        text = source()
        block = text[text.index("// limits:start"):text.index("// limits:end")]
        block += text[text.index("// withlimits:start"):text.index("// withlimits:end")]
        block = re.sub(r"^type [^\n]*$", "", block, flags=re.M)
        block = re.sub(r":\s*(?:Record<string, string>|unknown|number|string|boolean|Item\[\]|Row\[\]|Limits)(?=[\s,)={;])",
                       "", block)
        js = os.path.join(tempfile.mkdtemp(), "withlimits.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(block + """
const rows = [{ head: 'Machine   ', items: [['up 2h', 5], ['CPU 3%', 6]], age: true }, { head: 'Disks     ', items: [['/ 9%', 4]], age: true }]
const ctx = ['context 4%', 10], win = ['5-hour 1% used', 14]
const cases = { none: { items: [ctx], marks: [null] }, one: { items: [win, ctx], marks: [null, null] } }
const out = {}
for (const [k, lim] of Object.entries(cases)) out[k] = [withLimits(rows, lim, false), withLimits(rows, lim, true)]
process.stdout.write(JSON.stringify(out))
""")
        run = subprocess.run(["node", js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        band, pane = out["none"]
        self.assertEqual(band[0]["items"], [["up 2h", 5], ["limits: none given this session", 31], ["context 4%", 10],
                                            ["CPU 3%", 6]])
        self.assertEqual(len(band[0]["marks"]), len(band[0]["items"]))  # a colour for each item, none for the words
        self.assertEqual(band[1:], [{"head": "Disks     ", "items": [["/ 9%", 4]], "age": True}])  # only the first row
        self.assertEqual([i[0] for i in pane[1]["items"]], ["Claude Code gave no limit window in this session", "context 4%"])
        band, pane = out["one"]  # a window given: no words for none, in the band or the pane
        self.assertEqual([i[0] for i in band[0]["items"]], ["up 2h", "5-hour 1% used", "context 4%", "CPU 3%"])
        self.assertNotIn("none given", json.dumps(out["one"]))


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's Mac fence")
class MacFence(unittest.TestCase):
    """G10.17: on a Mac, which python3 the start names, by file reads alone; the engine's answers planted."""

    @classmethod
    def setUpClass(cls):
        text = source()
        block = text[text.index("// macfence:start"):text.index("// macfence:end")]
        block = re.sub(r"^type .*$", "", block, flags=re.M)
        block = re.sub(r":\s*(Found \| null \| undefined|string \| null \| undefined|boolean \| undefined|EngineInterface|"
                       r"Promise<string \| null>|Promise<Look>|Found \| null|string \| null|Look\[\]|Look|string\[\]|string|"
                       r"number|boolean)(?=[\s,)=;{]|$)", "", block, flags=re.M)
        js = os.path.join(tempfile.mkdtemp(), "fence.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(block + MACFENCE_RUN)
        run = subprocess.run(["node", js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_G10_17_only_absolute_path_entries_are_walked_in_order(self):
        self.assertEqual(self.out["entries"], ["/usr/local/bin/python3", "/opt/homebrew/bin/python3", "/usr/bin/python3"])
        self.assertEqual(self.out["empty"], [[], []])

    def test_G10_17_each_read_has_three_answers_by_the_engines_own_words(self):
        self.assertEqual(self.out["words"], ["there", "absent", "unread", "unread", "absent", "there"])

    def test_G10_17_another_python3_first_is_started_by_its_full_path(self):
        self.assertEqual(self.out["homebrew"], "/opt/homebrew/bin/python3")
        self.assertEqual(self.out["unreadPassedOver"], {"file": "/b/python3", "lands": "/b/python3"})

    def test_G10_17_apples_python3_is_started_only_where_the_tools_read_says_yes(self):
        self.assertEqual(self.out["apple"], {"file": "/usr/bin/python3", "lands": "/usr/bin/python3"})
        self.assertEqual((self.out["appleLinkYes"], self.out["appleCltYes"]), ("/usr/bin/python3", "/usr/bin/python3"))
        self.assertEqual((self.out["appleNo"], self.out["appleUnread"], self.out["appleUnknown"]), (None, None, None))
        self.assertIsNone(self.out["wrapperLandsOnApple"])  # where it lands decides: Apple's rule

    def test_G10_17_no_python3_starts_nothing_and_the_read_comes_again_at_most_every_5_minutes(self):
        self.assertEqual(self.out["none"], [None, None])
        self.assertEqual(self.out["again"], [False, True, True])

    def test_G10_17_the_tools_read_comes_before_every_start_of_apples_python3(self):
        self.assertEqual(self.out["sequence"], [[0, "/usr/bin/python3", 4], [20, None, 3], [60, None, 0],
                                                [200, None, 0], [320, "/usr/bin/python3", 4],
                                                [330, "/usr/bin/python3", 3]])

    def test_G10_17_xcodes_own_python3_is_a_third_tools_read(self):
        # D84: Xcode's own python3 read as the third tools place (a Mac where Xcode is the selected developer folder
        # and no link file is there, seen 2026-12-04); each answer in turn, the other two absent
        self.assertEqual(self.out["xcodeWords"], ["yes", "no", "unread", "unread", "no"])
        self.assertEqual(self.out["xcodeOnly"], "/usr/bin/python3")  # Xcode alone: Apple's python3 is started
        self.assertEqual(self.out["xcodeUnreadCltYes"], "/usr/bin/python3")  # one place there is enough
        self.assertEqual(self.out["xcodeOnlyModule"], ["/usr/bin/python3", 3])  # the module's own reads: three
        self.assertEqual(self.out["noneOfThreeModule"], [None, 6])  # none of the three: held, nothing started

    def test_G10_17_held_is_no_failure_and_the_band_names_the_question(self):
        code = source()
        tick = code[code.index("async function tick("):code.index("// D: the pane opens")]
        self.assertIn("const heldNow = want && pyKept === null", tick)
        self.assertIn("said: stuckNow ? STUCK_SAID : heldNow ? MAC_HELD_SAID", tick)
        self.assertIn("old: stuckNow ? STUCK_SAID : heldNow ? MAC_HELD_SAID", tick)
        self.assertEqual(code.count("start($, folder"), 1)  # held: start is not called, so no mark and no count
        reads = code[code.index("async function pythonHere("):]
        reads = reads[:reads.index("\n}\n") + 3]
        self.assertNotIn("$.process", reads)  # the fence starts nothing
        self.assertEqual(sorted(set(re.findall(r"\$\.[a-z]+\.[a-zA-Z]+", reads))), ["$.env.get", "$.session.info"])
        self.assertIn("$.fs.stat(path, { resolve: true })", code)
        question = re.search(r'"([^"]+)"', re.search(r"const MAC_HELD_SAID = '([^']+)'", code).group(1)).group(1)
        with open(SKILL, encoding="utf-8") as f:
            skill = f.read()
        self.assertIn(f"## {question[0].upper()}{question[1:]}", skill)
        self.assertIn('when the band says "waiting for Python"', skill.split("---")[1])
        self.assertIn(re.search(r"const MAC_HELD_SAID = '([^']+)'", code).group(1), skill)  # the band's words, quoted

    def test_G10_17_the_skills_mac_line_starts_no_program(self):
        with open(SKILL, encoding="utf-8") as f:
            skill = f.read()
        whole = re.search(r"^`(case .*)`$", skill, re.M).group(1)
        # a Mac line by itself: on a system whose kind is not darwin it prints ok; where the shell's own variable is
        # unset it reads as a Mac (the dialog the fence exists for is the worse harm)
        head, tail = 'case "${OSTYPE:-darwin}" in darwin*) ', ";; *) echo ok;; esac"
        self.assertTrue(whole.startswith(head) and whole.endswith(tail), whole)
        line = whole[len(head):-len(tail)]
        # read, not run (running it would test this machine's own files): every simple command in it is one the shell
        # runs itself (`command`, `echo` and the test `[`), with the keywords between; no program is named to start
        words = [w.split()[0] for w in re.split(r"\$\(|\)|;|&&|\|\||\bthen\b|\belse\b|\belif\b|\bif\b|\bfi\b", line)
                 if w.strip() and not w.strip().startswith("p=")]
        self.assertEqual(sorted(set(words)), ["[", "command", "echo"], line)
        self.assertIn("p=$(command -v python3)", line)  # the shell's own lookup, as a session's PATH finds python3
        self.assertIn('[ "$p" -ef /usr/bin/python3 ]', line)  # where it lands decides, as in the mod
        for place in ("/var/db/xcode_select_link", "/Library/Developer/CommandLineTools/usr/bin/python3",
                      "/Applications/Xcode.app/Contents/Developer/usr/bin/python3"):  # D84: the third place
            self.assertIn(f"[ ! -e {place} ]", line)
        self.assertEqual(re.findall(r"echo (\S+?);?(?= |$)", line), ["none", "no-tools", "ok"])
        s = skill[skill.index("## Why is the machine dashboard waiting for Python?"):skill.index("## Taking")]
        flat = " ".join(s.split())
        for words in ("installing them is the person's own step, and any licence or agreement its installer shows is "
                      "theirs to accept", "another Python 3.9 or newer first on the PATH", "Run nothing for either",
                      "If it printed `none` or `no-tools`", "If it printed `ok`: nothing needs to be added",
                      "a new Claude Code session started from a shell where this line says `ok`",
                      "a fault of the dashboard to report, with the word the line printed",
                      "a Python put into a folder already on this session's PATH, within five minutes",
                      "a changed PATH only in a new session"):
            self.assertIn(words, flat)
        step4 = [flat.index(w) for w in (
            "Right after the person put something in place, that is the ordinary case: the band comes back by itself "
            "within five minutes", "Only if the band still says it is waiting five minutes later does this shell find "
            "a python3 that the dashboard's own read did not", "a new Claude Code session started from a shell",
            "a fault of the dashboard to report")]
        self.assertEqual(step4, sorted(step4), "the ordinary case first, then the new session, then the fault")
        self.assertNotIn("shows a licence", flat)  # not seen: no screen was looked at
        self.assertIn("Wherever python3 itself answers with words about a licence or an install, stop",
                      " ".join(skill.split()))


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's decision")
class Decide(unittest.TestCase):
    """G10.15: the mod's decision about starts, run as it is in node (its few type marks taken out)."""

    @classmethod
    def setUpClass(cls):
        text = source()
        block = text[text.index("// decide:start"):text.index("// decide:end")]
        block = re.sub(r":\s*(Own|Mark|Step|boolean \| null|number \| null|string\[\] \| null|string\[\]|unknown|number|boolean)(?=[\s,)=;{])", "", block)
        consts = "\n".join(re.findall(r"^const (?:RETRY_FIRST_S|RETRY_MOST_S|STUCK_AFTER|BUSY_EXIT|REFUSED_EXIT|NEWER_EXIT|OFF_EXIT|INTERVAL_S) = \d+|^const AHEAD_S = INTERVAL_S|^const VERSION = '[^']*'",
                                       text, re.M))
        js = os.path.join(tempfile.mkdtemp(), "decide.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(consts + "\nconst PAIRS = " + json.dumps(VERSION_PAIRS) + ";\n" + block + DECIDE_RUN)
        run = subprocess.run(["node", js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def test_G10_15_a_busy_answer_beside_a_healthy_run_counts_writes_and_says_nothing(self):
        self.assertEqual(self.out["healthyBusy"], {"res": [[True, 0, False, False]] * 3, "writes": 0})

    def test_G10_15_a_hung_lock_slows_each_session_by_its_own_count_and_says_so_after_three(self):
        h = self.out["hang"]
        self.assertEqual(h["starts"], [100, 120, 150, 200, 290])  # 3 in the first minute, then fewer
        self.assertEqual((h["stuckAt"], h["writes"]), (160, 0))  # busy never touches the shared mark

    def test_G10_15_the_count_rises_once_per_round(self):
        o = self.out["tenOneTick"]
        self.assertEqual((o["failed"], o["writes"], o["mark"]), ([1] * 10, 1, {"failed": 1, "nextAt": 110}))

    def test_G10_15_a_count_is_cleared_by_newer_rows_not_by_age(self):
        self.assertEqual(self.out["cleared"], [2, 0])

    def test_G10_15_rows_other_than_those_counted_clear_it_after_a_clock_moved_back(self):
        self.assertEqual(self.out["back"], [0, False, 3, 0, 1])

    def test_G10_15_a_mark_too_far_ahead_is_not_believed(self):
        self.assertEqual(self.out["far"], [True, False])

    def test_G2_12_a_newer_version_at_work_is_no_failure_no_mark_and_its_wait_reaches_the_cap(self):
        n = self.out["newer"]
        waits = [x[3] for x in n["seen"]]
        self.assertEqual(waits, [10, 20, 40, 80, 160, 300, 300, 300, 300])  # its own count, to the five-minute cap
        for write, failed, _, _, stuck in n["seen"]:
            self.assertEqual((write, failed, stuck), (None, 0, False))  # never the not-updating words
        self.assertEqual(n["back"], [0, 0, 0])  # a run written again: the wait is gone
        self.assertEqual(n["none"], [None, 0, 1])

    def test_G10_15_no_mark_after_a_refusal_or_beside_no_rows_of_this_tool(self):
        self.assertEqual(self.out["noWrite"], [None, 1, None, 1, False, True, None, 0])

    def test_G2_12_the_mods_order_of_versions_is_the_collectors(self):
        def py(a, b):
            x, y = d.version_key(a), d.version_key(b)
            return None if x is None or y is None else (x > y) - (x < y)
        self.assertEqual(self.out["order"], [py(a, b) for a, b in VERSION_PAIRS])
        self.assertIn(None, self.out["order"])  # the pairs hold some that are no version on either side
        self.assertEqual(len(self.out["order"]), len(VERSION_PAIRS))

    def test_G2_12_fresh_rows_of_an_older_version_make_a_start_due(self):
        old, new = d.version_key("0.0"), d.version_key(d.VERSION + ".1")  # whatever the version: one older, one newer
        self.assertTrue(old < d.version_key(d.VERSION) < new, d.VERSION)
        self.assertEqual(self.out["wanted"], [True, False, False, False, True, True, True, True, True])
        code = code_of(source())
        self.assertIn("const want = wanted(age, ours ? rows.version : null)", code)
        self.assertIn("const mark = want ? await readMark($, folder) : NO_MARK", code)

    def test_G13_2_taken_off_is_no_failure_no_mark_and_its_wait_reaches_the_cap(self):
        o = self.out["off"]
        self.assertTrue(o["seen"][0])  # three failures before: the question, until the session is taken off
        self.assertEqual([x[2] for x in o["seen"][1:]], [10, 20, 40, 80, 160, 300, 300, 300])
        for write, off, _, stuck in o["seen"][1:]:
            self.assertEqual((write, stuck), (None, False))  # no mark, and never the not-updating words
        self.assertEqual(o["back"], [0, 0, 3])  # a look that succeeds ends the taken-off state

    def test_G13_2_with_the_collectors_file_gone_the_question_is_never_shown(self):
        g = self.out["gone"]
        self.assertEqual(g["absent"], [-1, 10, 0])  # ten failed starts, file gone: taken off each time, no question
        self.assertEqual(g["there"], [2, 0, 10])  # the same with the file there: the question at the third
        self.assertEqual(g["unasked"], g["there"])  # an engine that could not say is no proof it is gone
        self.assertEqual(g["ok"], 0)

    def test_G13_2_refused_first_looks_keep_the_first_form_and_the_question_at_the_third(self):
        # [first form?, stuck after it] for four refused starts: the first form every time, the question at the third
        self.assertEqual(self.out["unseen"], [True, False, True, False, True, True, True, True])

    def test_G13_2_the_later_form_only_once_this_session_has_seen_the_dashboard_set_up(self):
        # rows of this tool, 0, busy, newer prove it; taken off, a failed start, another exit, a refusal, nothing do not
        self.assertEqual(self.out["seenBy"], [True, True, True, True, False, False, False, False, False, True])
        code = code_of(source())
        tick = code[code.index("async function tick("):code.index("const stuckNow", code.index("async function tick("))]
        self.assertIn("let seenHere = false", code)  # a module variable: a load, or a reload, starts it over
        self.assertEqual(code.count("seenHere = "), 3)  # its start, and one place each that sets it
        self.assertLess(tick.index("seenHere = sawSetUp(seenHere, ours, null)"),
                        tick.index("start($, folder, rowsAt, ours, !seenHere, exe)"))
        chain = code[code.index("function start("):code.index("let folderKept")]
        self.assertIn("seenHere = sawSetUp(seenHere, false, code)", chain)
        self.assertEqual(code.count("start($, folder"), 1)
        self.assertRegex(code, r"\.then\(async ran => exitOf\(ran, ran === 0 \? null : await \$\.fs\.exists\(collectorFile\(\$\)\)"
                               r"\.catch\(\(\) => null\)\)\)")
        self.assertIn(f"const OFF_EXIT = {d.OFF_EXIT}", code)

    def test_G13_2_taken_off_with_no_rows_of_this_tool_the_band_passes(self):
        code = code_of(source())
        self.assertIn("const offNow = own.off > 0 && !ours", code)
        self.assertIn("const nextBand: Shown | null = offNow ? null : {", code)
        band = code[code.index("on('ui.render', { component: 'AbovePrompt' }"):]
        self.assertIn("if (v === null) return next(e)", band[:band.index("$.ui.resolve(e)")])  # nothing of its own drawn


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's words")
class NewerLine(unittest.TestCase):
    """G2.12: beside rows of a known format the mod draws them, whoever wrote them; the newer line only where the
    format is unknown, saying what was read, in whole forms."""

    def test_G2_12_the_newer_line_says_what_was_read_in_whole_forms(self):
        text = source()
        start = text.index("function newerForms(")
        block = text[start:text.index("\nfunction lines(", start)]
        block = re.sub(r":\s*(string\[\]\s*\|\s*null|string\[\]|string)(?=[\s,)=;{])", "", block)
        consts = "\n".join(re.findall(r"^const (?:VERSION|STUCK_SAID|STUCK_FORMS|AHEAD_SAID|AHEAD_FORMS|MAC_HELD_SAID|MAC_HELD_FORMS|WINDOWS_SAID|WINDOWS_FORMS) = .*$", text, re.M))
        js = os.path.join(tempfile.mkdtemp(), "newer.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(consts + "\n" + block + """
const out = {};
out.good = newerForms('0.1.0.1'); out.bad = newerForms('9.9.9-evil<x>'); out.none = newerForms('');
newerNow = out.good; out.picked = forms(out.good[0]); out.other = forms('no snapshot yet');
newerNow = null; out.after = forms(out.good[0]);
process.stdout.write(JSON.stringify(out));
""")
        run = subprocess.run(["node", js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        self.assertEqual(run.returncode, 0, run.stderr)
        o = json.loads(run.stdout)
        self.assertEqual(o["good"], [f"this session's dashboard is version {d.VERSION}; version 0.1.0.1 is in use on this "
                                     "machine; restart this session to see it",
                                     "version 0.1.0.1 is in use here; restart this session to see it",
                                     "restart this session to see version 0.1.0.1", "restart this session"])
        self.assertEqual(o["bad"][2], "restart this session to see a newer version")  # a word not a version: not shown
        self.assertEqual(o["none"], o["bad"])
        self.assertEqual(o["picked"], o["good"])
        self.assertEqual((o["other"], o["after"]), (["no snapshot yet"], [o["good"][0]]))
        for f in o["good"]:
            self.assertNotIn("another session", f)  # never where the newer one runs

    def test_G2_12_rows_of_a_known_format_are_drawn_whoever_wrote_them_and_the_line_only_for_an_unknown_one(self):
        text = source()
        ours = re.search(r"^  const ours = (.*)$", text, re.M).group(1)
        self.assertNotIn("version", ours)  # a known format is drawn whatever its version
        self.assertRegex(text, r"(?m)^  newerNow = !ours && own\.newer > 0 \? ")
        said = re.search(r"^    said: (.*),$", text, re.M).group(1)
        self.assertLess(said.index("STUCK_SAID"), said.index("newerNow"))
        self.assertLess(said.index("newerNow"), said.index("!ours ? 'no snapshot yet'"))

    def test_G2_12_one_version_in_the_tool_the_mod_and_the_manifest(self):
        mod = version_lines.found("hooks/register.tsx", source()).group(1)
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            manifest = json.load(f)["version"]
        self.assertEqual((mod, manifest), (d.VERSION, d.VERSION))

class SkillText(unittest.TestCase):
    """G10.1, G10.7, G10.8: what the skill's text and the README say of where the dashboard shows."""

    def setUp(self):
        with open(SKILL, encoding="utf-8") as f:
            self.skill = f.read()
        self.flat = " ".join(self.skill.split())
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            self.readme = f.read()

    def sentences(self, word):
        body = self.flat.split("---", 2)[-1]
        return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9`])", body) if word in s.lower()]

    def test_G10_1_the_skill_names_the_other_views_until_the_band_has_drawn(self):
        self.assertIn("where to see the machine dashboard", self.flat.split("---")[1].lower())  # the ask it answers
        self.assertIn("`python3 -I <this skill's base directory>/../../scripts/dashboard.py show`", self.flat)
        self.assertIn("`python3 -I <this skill's base directory>/../../scripts/dashboard.py page`", self.flat)
        self.assertIn("in a terminal of their own", self.flat)  # the page runs until Ctrl-C: never the agent's shell
        self.assertIn("Do not start the page yourself", self.flat)
        self.assertIn("until the mod has drawn", self.flat.lower())

    def test_G10_7_the_skill_says_trust_once_and_never_writes_it(self):
        said = self.sentences("trust")
        self.assertEqual(len(said), 1, said)
        self.assertIn("never answer", said[0])
        self.assertIn("never change it", said[0])
        mod = source()
        self.assertNotIn(".claude.json", mod)
        self.assertNotIn("trust", mod.lower())
        with open(os.path.join(ROOT, "scripts", "dashboard.py"), encoding="utf-8") as f:
            py = f.read()
        uses = [m.start() for m in re.finditer(re.escape('".claude.json"'), py)]
        start, end = py.index("def read_account("), py.index("def read_usage(")
        self.assertTrue(uses and all(start < u < end for u in uses), "the account file is named only by its reader")
        reader = py[start:end]
        self.assertNotRegex(reader, r"open\(|write_whole\(rel|os\.replace|os\.rename")  # read through read_text only

    # the one point that may name such a run: a limit, that 0.1.0 reads the machine in it with nobody there to see it (row D92)
    A_LIMIT = ("- **a `claude -p` run reads the machine too, in 0.1.0.** with nobody there to see it, the dashboard still reads "
               "this computer on its timer while such a run lasts, and keeps its files in its folder. 0.2.0 does not.")

    def test_G10_8_no_text_claims_print_mode(self):
        for name, text in (("SKILL.md", self.skill), ("README.md", self.readme)):
            low = " ".join(text.lower().split()).replace(self.A_LIMIT, "", 1)
            for claim in ("print mode", "--print", "claude -p", "headless"):
                self.assertNotIn(claim, low, f"{name} speaks of {claim}")


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run



WINDOWS_RUN = """
const out = {}
async function main() {
  for (const platform of ['windows', 'wsl', 'linux', 'macos', 'unknown', undefined]) {
    winKept = undefined
    let asked = 0
    const $ = { session: { info: async () => { asked += 1; return platform === undefined ? {} : { platform } } } }
    const first = await onWindows($)
    const again = await onWindows($)
    out[String(platform)] = [first, again, asked]
  }
  out.shown = WINDOWS_SHOWN
  process.stdout.write(JSON.stringify(out))
}
main()
"""


AGED_RUN = r"""
const NAME = 'windstorm-machine-dashboard', PANE = NAME, PAGE_BEAT_S = 5
const band = { v: null, name: 'band' }, pane = { v: null, name: 'pane' }
let own = { off: 0, newer: 0 }, started = false, seenHere = false, pyKept = 'python3', newerNow = null
let heldBand = '', heldPane = '', folderKept = null
const onWindows = async () => false, stateFolder = async () => '/planted'
const wanted = () => false, readMark = async () => ({}), NO_MARK = {}, looked = o => o, sawSetUp = () => true
const due = () => false, pythonHere = async () => null, start = () => {}, stuck = () => stuckNow, newerForms = () => ['']
const sessionWindows = async () => null, limitItems = () => [], contextItem = () => ({ item: ['', 0], mark: null })
const limitMarks = () => [], forms = s => [s, 'as it was'], readCap = async () => ({ rows: 'half' }), withLimits = r => r
const WINDOWS_SHOWN = null, NO_FOLDER_SHOWN = null
let clock = 1000000, rowsAt = clock, value = 12, stuckNow = false, fails = '', placed = true, writes = 0, again = 0
Date.now = () => clock * 1000
const readJson = async (_, p) => p.endsWith('views.json')
  ? { tool: NAME, format: 1, version: '0.1.0', at: rowsAt, views: { full: [{ head: 'Machine', items: [[`CPU ${value}%`, 7]], age: true }] } } : null
const $ = { ui: { panes: async () => { if (fails === 'panes') throw new Error('gone'); if (fails === 'hang') await new Promise(() => {}); return [{ id: PANE, isPlaced: placed }] },
                  invalidate: () => { again++; render() } } }
const update = async (_, a, f) => { if (fails === 'update') throw new Error('gone'); a.v = f(a.v); writes++; render() }
let screen = {}
"""

AGED_DRIVE = r"""
function render() { // what the two ui.render hooks draw of the state they read: the values and the age's words
  const now = clock, v = band.v, w = pane.v
  screen = { band: v && BAND_DRAWS, pane: w && PANE_DRAWS }
}
const said = v => v && [v.rows[0].items[0][0], v.old]
const rest = () => new Promise(r => setImmediate(r))
async function look() { const beat = (async () => { TIMER })(); await (fails === 'hang' ? rest() : beat) } // a hung look is left
async function looks(seconds, fresh) { // a look every 30 s; fresh: the collector writes new rows before each
  for (let t = 0; t < seconds; t += 30) { clock += 30; if (fresh) rowsAt = clock - 2; await look() }
}
const see = () => [said(screen.band), said(screen.pane)]
;(async () => {
  const out = {}
  await tick($); out.first = see()                                  // not caught: a stand-in that lacks a name is an error
  await looks(3600, true); out.healthy = [see(), writes, again]   // an hour of looks, the same words: one write each
  value = 13; rowsAt = clock; await look(); out.changed = [see(), writes]
  fails = 'update'; value = 21; await look(); fails = ''; out['write failed'] = see()
  await look(); out['write after it'] = see()                        // the same values again: nothing else has changed
  value = 13; rowsAt = clock; await look()
  for (const how of ['panes', 'update', 'hang']) {                   // a call of every look fails, or never answers
    fails = how; value += 1; const o = [], w = writes, i = again
    for (const s of [30, 60, 210, 3300, 82800]) { await looks(s, true); o.push(see()) }  // what stands, drawn again by nobody here
    out[how] = [o, writes - w, again - i]
    fails = ''; await look(); out[how + ' back'] = see()
  }
  clock += 7200; render(); out.stopped = see()                       // no look comes at all: any drawing says the age
  rowsAt = clock; await look(); out['stopped back'] = see()
  clock += 10; rowsAt = clock - 360; await look(); out['rows old'] = see()
  out.forms = typeof ageForms === 'function' ? [ageForms(band.v.old), ageForms('')] : null      // the looks work, the rows do not come
  rowsAt = clock; await look()
  placed = false; await looks(7200, true); placed = true; render(); out.reopened = see()     // before any look at it
  await look(); out['reopened back'] = see()
  if (typeof loadedAt !== 'undefined') { bandAt = paneAt = 0; heldBand = heldPane = ''; loadedAt = wholeAt = clock }  // a load
  fails = 'panes'; await looks(30, true); out['loaded 30 s'] = see(); await looks(60, true); out.loaded = see(); fails = ''
  await look(); stuckNow = true; await look(); out.stuck = see(); clock += 7200; render(); out['stuck late'] = see()
  process.stdout.write(JSON.stringify(out))
})()
"""


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's look")
class Aged(unittest.TestCase):
    """G10.14 (row D127): the mod's own look, run whole in node on a stand-in engine, with the ways its two drawings and
    its timer are wired read from the source. What the engine itself does with a drawing is not read here."""
    STALE = ": these values are stale"

    @classmethod
    def setUpClass(cls):
        cls.code = text = source()
        age = text[text.index("function settledAge("):]
        age = age[:age.index("\n}\n") + 3]
        look = text[text.index("async function tick("):text.index("// usage:start")]
        js = re.sub(r"(?<=[\w)$]):\s*(?:Promise<void>|void|string\[\]|EngineInterface|Shown \| null|Shown|string|number|boolean|any|\(\) => Shown)"
                    r"(?=\s*(?:[,)={]|$))", "", age + look, flags=re.M)
        js = js.replace(" as Row[]", "")
        consts = "\n".join(re.findall(r"^const (?:EVERY_MS|INTERVAL_S|OLD_AFTER_S|STUCK_SAID|AHEAD_S|AHEAD_SAID|MAC_HELD_SAID) = .*$", text, re.M))
        cls.timer = re.search(r"EVERY_MS, async \(\) => \{ (.+) \}\)$", text, re.M).group(1)  # what one beat does
        band, pane = ("aged(v, bandAt, now)", "aged(w, paneAt, now)") if "function aged(" in text else ("v", "w")
        path = os.path.join(tempfile.mkdtemp(), "aged.js")
        with open(path, "w", encoding="utf-8") as f:
            f.write(AGED_RUN + consts + "\n" + js + AGED_DRIVE.replace("BAND_DRAWS", band).replace("PANE_DRAWS", pane)
                    .replace("TIMER", cls.timer))
        run = subprocess.run(["node", path], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)

    def both(self, value, old):
        return [[f"CPU {value}%", old]] * 2

    def test_G10_14_where_the_looks_fail_or_do_not_come_the_values_drawn_say_their_own_age(self):
        for how, value in (("panes", 13), ("update", 14), ("hang", 15)):
            with self.subTest(how):
                seen, writes, _ = self.out[how]
                self.assertEqual(seen, [self.both(value, ""),  # 30 s: inside what the plan promises
                                        self.both(value, "last read 1 min ago"),
                                        self.both(value, "last read 5 min ago" + self.STALE),
                                        self.both(value, "last read 1h 0m ago" + self.STALE),
                                        self.both(value, "last read 1d 0h ago" + self.STALE)])
                self.assertEqual(writes, 0)
                self.assertEqual(self.out[how + " back"], self.both(value + 1, ""))  # one whole look: the new values
        self.assertEqual(self.out["stopped"], self.both(16, "last read 2h 0m ago" + self.STALE))
        self.assertEqual(self.out["stopped back"], self.both(16, ""))
        self.assertEqual(self.out["reopened"], [["CPU 16%", ""], ["CPU 16%", "last read 2h 0m ago" + self.STALE]])
        self.assertEqual(self.out["reopened back"], self.both(16, ""))
        self.assertEqual([self.out["loaded 30 s"], self.out["loaded"]],
                         [self.both(16, ""), self.both(16, "last read 1 min ago")])  # a load, and then no look ends whole
        self.assertEqual(re.findall(r"void tick\(\$\)(.*)$", self.code, re.M), [re.search(r"await tick\(\$\)(.*)$", self.timer).group(1)])
        for at in ("band", "pane"):  # each drawing takes the state it read through the same words
            self.assertEqual(self.code.count(f"aged(held, {at}At, Date.now() / 1000)"), 1, at)

    def test_G10_14_after_a_write_that_failed_the_next_look_that_works_draws_the_newest_values(self):
        """Row D132: a text is held as drawn only once its write has ended."""
        self.assertEqual(self.out["write failed"], self.both(13, ""))
        self.assertEqual(self.out["write after it"], self.both(21, ""))

    def test_G10_14_a_band_whose_looks_work_is_drawn_no_more_often_and_its_other_words_stay(self):
        self.assertEqual(self.out["first"], self.both(12, ""))
        self.assertEqual(self.out["healthy"], [self.both(12, ""), 2, 0])  # the band and the pane once each, in an hour
        self.assertEqual(self.out["changed"], [self.both(13, ""), 4])
        stuck = re.search(r"^const STUCK_SAID = '([^']*)'", self.code, re.M).group(1)
        self.assertEqual(self.out["stuck"], self.both(16, stuck))
        self.assertEqual(self.out["stuck late"], self.both(16, stuck))
        for how in ("panes", "update", "hang"):  # while it fails: drawn again only as the words change, never at each look
            self.assertLessEqual(self.out[how][2], 24 * 60 + 2, how)  # of 8640 looks that failed

    def test_G10_14_from_5_minutes_the_words_say_the_values_are_stale_and_a_narrow_width_keeps_the_age(self):
        self.assertIn("const STALE_AFTER_S = 300", self.code)
        self.assertEqual(self.out["rows old"], self.both(16, "last read 6 min ago" + self.STALE))
        self.assertEqual(self.out["forms"], [["last read 6 min ago" + self.STALE, "last read 6 min ago"], ["", "as it was"]])
        self.assertIn("tailFor(ageForms(v.old), width)", self.code)  # the longest whole form that fits


class WindowsMod(unittest.TestCase):
    """G13.4: on Windows outside WSL the mod reads nothing, writes nothing and starts nothing; the band and the pane
    draw the one line, and the skill's text answers its question. The engine's answers are planted."""

    @classmethod
    def setUpClass(cls):
        text = source()
        block = text[text.index("// windows:start"):text.index("// windows:end")]
        block = block.replace("let winKept: boolean | undefined", "let winKept")
        block = block.replace("($: EngineInterface): Promise<boolean>", "($)")
        block = block.replace("const WINDOWS_SHOWN: Shown =", "const WINDOWS_SHOWN =")
        said = re.search(r"^const WINDOWS_SAID = .*$", text, re.M).group(0)
        js = os.path.join(tempfile.mkdtemp(), "windows.js")
        with open(js, "w", encoding="utf-8") as f:
            f.write(said + "\n" + block + WINDOWS_RUN)
        run = subprocess.run(["node", js], capture_output=True, text=True, encoding="utf-8", timeout=60,
                             stdin=subprocess.DEVNULL)
        assert run.returncode == 0, run.stderr
        cls.out = json.loads(run.stdout)
        cls.code = code_of(text)

    def test_G13_4_only_windows_is_windows_wsl_is_linux_and_the_platform_is_read_once(self):
        self.assertEqual(self.out["windows"], [True, True, 1])
        for other in ("wsl", "linux", "macos", "unknown", "undefined"):
            self.assertEqual(self.out[other], [False, False, 1], other)

    def test_G13_4_on_windows_the_look_reads_writes_and_starts_nothing_and_draws_the_one_line(self):
        tick = self.code[self.code.index("async function tick("):]
        tick = tick[:tick.index("\n}\n")]
        guard = tick[:tick.index("\n  }\n") + 4]
        self.assertTrue(guard.split("{", 1)[1].lstrip().startswith("if (await onWindows($)) {"))  # the look's first act
        self.assertIn("return draw($, WINDOWS_SHOWN,", guard)
        for call in ("$.fs.", "$.process.", "$.env.", "stateFolder(", "readJson(", "start(", "pythonHere(", "usage("):
            self.assertNotIn(call, guard, call)
        self.assertEqual(self.out["shown"], {"rows": None, "said": re.search(r"const WINDOWS_SAID = '([^']+)'",
                                                                               self.code).group(1), "old": "", "link": ""})

    def test_G13_4_the_question_the_band_names_is_the_one_the_skills_text_answers(self):
        said = re.search(r"const WINDOWS_SAID = '([^']+)'", self.code).group(1)
        question = re.search(r'"([^"]+)"', said).group(1)
        with open(SKILL, encoding="utf-8") as f:
            skill = f.read()
        self.assertIn(f"## {question[0].upper()}{question[1:]}", skill)
        self.assertIn('when the band says "not on Windows yet"', skill.split("---")[1])
        self.assertIn(said, skill)  # the band's words, quoted
        part = skill[skill.index(f"## {question[0].upper()}{question[1:]}"):]
        part = part[:part.index("\n## ", 1)]
        self.assertIn("run nothing", part)
        self.assertNotRegex(part, r"(?m)^\s*(python3|pip|winget|choco|curl)\b")  # no command to run

    def test_G13_4_on_windows_the_skills_text_runs_no_python3_line_and_never_hands_on_the_stores_words(self):
        """On Windows the first python3 is the Store's alias: its words send a person to the Store. So the skill's
        text fences Windows off before its first python3 line, names the Windows answer, and says never to hand those
        words on (the maintainer's ruling of 2026-12-03)."""
        with open(SKILL, encoding="utf-8") as f:
            body = f.read().split("---", 2)[2]
        fence = "On Windows itself (not WSL), run no python3 line of this text"
        self.assertIn(fence, body)
        at = body.index(fence)
        self.assertNotIn("python3", body[:at])  # before the first python3 line, the Mac's own included
        para = body[at:body.index("\n\n", at)]
        self.assertIn("answer as under \"What does the machine dashboard do on Windows?\"", para)
        self.assertIn("never hand on the Store's words", para)
        self.assertIn("## What does the machine dashboard do on Windows?", body)

    def test_G13_4_every_python_line_handed_on_says_itself_that_it_is_for_linux_and_a_mac_only(self):
        """D122: on a Windows where Python's install manager has no Python yet, a python3 line can install one by
        itself, unasked, even a line whose file is not there (seen on Windows 11, 2026-12-12: row D122). This
        version reads nothing on Windows, so every python line of the README, the changelog and the skill's text says
        in its own sentence that it is for Linux and a Mac only: an agent or a person may lift that one line without
        the Windows words above it. The one line for Windows (D123) begins, in its own code span, with the setting
        that keeps the manager from putting a Python in, in its shell's form: a setting elsewhere in the sentence does
        not count, since the span alone may be copied. The Windows words of both say what such a line does there."""
        only = re.compile(r"\bon Linux and on a Mac only\b", re.I)
        sets = ("$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; ", 'set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" & ')

        def bare(text):  # the python lines whose own sentence does not say it
            found = []
            for block in re.split(r"\n\s*\n|\n(?=\s*(?:\d+\.|-) )", text):
                for said in re.split(r"(?<=[.:])\s+(?=[A-Z])", " ".join(block.split())):
                    found += [m.group() for m in re.finditer(r"(?<![\w./-])(?:python3?|py)(?:\.exe)? -[^`]*", said)
                              if not only.search(said) and not said[:m.start()].endswith(tuple("`" + x for x in sets))]
            return found
        texts = {}
        for name in ("README.md", "CHANGELOG.md", os.path.relpath(SKILL, ROOT)):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                texts[name] = f.read()
            self.assertEqual(bare(texts[name]), [], name)
        skill = texts[os.path.relpath(SKILL, ROOT)]
        self.assertEqual(len(re.findall(r"`python3 -I [^`]*`", skill)), 4)  # show, page, collect, uninstall: all read
        self.assertEqual(texts["README.md"].count("`python3 --version`"), 1)
        # the reading itself: a line whose own sentence does not say it is found, whatever the sentence before says
        self.assertEqual(bare("Run this, on Linux and on a Mac only. Then run `python3 -I x.py show` too."),
                         ["python3 -I x.py show"])
        self.assertEqual(bare("- On Linux and on a Mac only: a.\n- Run `py -3 --version`."), ["py -3 --version"])
        self.assertEqual(bare("1. On Linux and on a Mac only, run this:\n   `python3 -I x.py show`\n   It reads."), [])
        line = "python -I x.py --version"
        for first in sets:  # the setting in the span, before the command: the one form that passes on Windows
            self.assertEqual(bare(f"Type `{first}{line}` there."), [])
            self.assertEqual(bare(f"Type `{first.rstrip(' ;&')}` first, then `{line}`."), [line])  # in the sentence only
            self.assertEqual(bare(f"Type `{line}; {first}`."), [f"{line}; {first}"])  # in the span, after the command
        both = " or ".join(f"`{x.rstrip(' ;&')}`" for x in sets)
        self.assertEqual(bare(f"Type {both} first, then `{line}`."), [line])  # both forms, and still not in the span
        self.assertEqual(bare(f"Type `{sets[0]}{line}` or `{line}`."), [line])  # one span has it, the other not
        does = "a python3 line can put one in by itself, even a line whose file is not there"
        windows = skill[skill.index("## On Windows, first"):skill.index("## On a Mac")]
        self.assertIn(does, " ".join(windows.split()))
        part = texts["README.md"][texts["README.md"].index("- **On Windows"):]
        self.assertIn(does, " ".join(part[:part.index("\n- **", 1)].split()))

    def test_G13_4_the_words_are_whole_or_a_shorter_whole_form(self):
        forms = re.search(r"const WINDOWS_FORMS = \[WINDOWS_SAID, (.*)\]$", self.code, re.M).group(1)
        rest = re.findall(r"'([^']+)'", forms)
        said = re.search(r"const WINDOWS_SAID = '([^']+)'", self.code).group(1)
        self.assertEqual(rest, ['not on Windows yet: ask "what does the machine dashboard do on Windows?"',
                                "not on Windows yet"])
        self.assertTrue(len(said) > len(rest[0]) > len(rest[1]))
        self.assertIn("if (said === WINDOWS_SAID) return WINDOWS_FORMS", self.code)


if __name__ == "__main__":
    import finish
    finish.main()
