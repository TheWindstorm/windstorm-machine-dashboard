"""G10: the mod under the terminal. Claude Code is not started here (the guard holds `claude`), so these tests read the
mod's own source: what it may call on the engine, the one program it starts, what it reads and writes, and that its
copy of fit() draws what the terminal command draws (run in node on the mod's own lines). What the engine does with
the mod is seen at the mod's trial on a stock guest (G10.9), never claimed from here."""
import json
import os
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
import dashboard as d  # noqa: E402

MOD = os.path.join(ROOT, "hooks", "register.tsx")
SKILL = os.path.join(ROOT, "skills", "windstorm-machine-dashboard", "SKILL.md")


def stuck_said(code):
    return re.search(r"const STUCK_SAID = '([^']*)'", code).group(1)

# Every use of the engine the mod may make, and why. Anything else on `$` is refused by the test below.
ALLOWED = {
    "plugin.root": "the plugin's own folder: where the collector's fixed path starts",
    "env.get": "HOME and XDG_DATA_HOME: where the state folder is",
    "session.info": "the platform: the state folder's place on a Mac",
    "fs.read": "the rows (views.json), page.json and the mark of failed starts, in the state folder, nothing else",
    "fs.write": "the mark of failed starts in the state folder, nothing else (G10.15)",
    "ui.panes": "whether the pane is placed: its rows are made only then (G10.14)",
    "process.run": "the collector, by one fixed line (G10.2)",
    "clock.every": "the mod's own timer",
    "ui.open": "the pane",
    "ui.resolve": "the elements to draw with",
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
        self.assertEqual(sorted(set(re.findall(r"\$\.fs\.([a-zA-Z]+)", self.code))), ["read", "write"])
        self.assertEqual(re.findall(r"\$\.fs\.write\((`[^`]*`)", self.code), [f"`${{folder}}/{d.STARTS_FILE}`"])
        self.assertEqual(self.code.count("$.fs.write("), 1)
        body = self.code[self.code.index("async function markFailed("):]
        self.assertTrue(body.startswith("async function markFailed($: EngineInterface, folder: string, refused: boolean)"))
        self.assertEqual(re.findall(r"markFailed\(\$, (\w+),", self.code), ["folder"])
        self.assertIn("const folder = await stateFolder($)", self.code)

    def test_G10_2_the_mod_starts_only_the_collector_by_one_fixed_line(self):
        self.assertEqual(self.code.count("$.process."), 1)
        line = re.search(r"function collectorLine\(\$: EngineInterface\): readonly string\[\] \{\s*return (\[[^\]]*\])\s*\}",
                         self.code)
        self.assertIsNotNone(line, "the collector's line is not written out as one fixed list")
        self.assertEqual(line.group(1), "['python3', '-I', `${$.plugin.root}/scripts/dashboard.py`, 'collect']")
        self.assertIn('if argv[1:2] == ["collect"]:', d.__loader__.get_source("dashboard"))  # the command it names exists
        call = re.search(r"(\S+)\s+\$\.process\.run\(collectorLine\(\$\), \{ cwd: \$\.plugin\.root, timeoutMs: \d+ \}\)"
                         r"\s*\.then\(", self.code)
        self.assertIsNotNone(call, "the call is not the fixed line")
        self.assertEqual(call.group(1), "void", "the mod waits for the collector")
        chain = self.code[call.end():self.code.index(".finally(", call.end())]
        self.assertIn(".catch(() => undefined)", chain, "a failure of the start, or of its mark, is not caught")
        self.assertIn("if (age > INTERVAL_S && !started) await maybeStart($, folder, now)", self.code)
        self.assertEqual(self.code.count("maybeStart("), 2)  # the guarded call and the function
        self.assertIn("const INTERVAL_S = 5", self.code)
        self.assertEqual(d.INTERVAL, 5.0)

    def test_G10_3_the_mod_calls_no_model(self):
        for bad in ("$.model", "$.agent", "$.tool", "$.command", "prompt.", "model.call"):
            self.assertNotIn(bad, self.code, bad)

    def test_G10_4_the_mod_calls_no_network(self):
        for bad in ("$.http", "fetch(", "WebSocket", "XMLHttpRequest", "socketPath", "https://", "import("):
            self.assertNotIn(bad, self.code, bad)
        said = re.findall(r"[`'\"][^`'\"]*http://[^`'\"]*[`'\"]", self.code)
        self.assertEqual(said, ["`page: http://127.0.0.1:${page.port}/${page.key}/`"])  # drawn as text, never asked

    def test_G10_6_the_mod_reads_only_its_three_files_of_the_state_folder(self):
        self.assertEqual(sorted(set(re.findall(r"readJson\(\$, (`[^`]*`)\)", self.code))),
                         ["`${folder}/page.json`", "`${folder}/starts.json`", "`${folder}/views.json`"])
        self.assertNotIn("snapshot.json", self.code)  # G10.13: a session reads the small rows file, never the snapshot
        self.assertEqual(self.code.count("$.fs.read("), 1)  # inside readJson alone
        for bad in ("/proc", "/sys", "nvidia", "crontab", "sysctl", "ioreg", "/dev/"):
            self.assertNotIn(bad, self.code, bad)
        self.assertIn("`${home}/Library/Application Support/${NAME}`", self.code)
        self.assertIn("home + '/.local/share'", self.code)
        self.assertEqual(self.code.count("$.env.get("), 2)
        self.assertEqual(self.code.count("await $.env.get("), 2)  # it answers a promise: a folder made of one is wrong
        self.assertIn("$.env.get('XDG_DATA_HOME')", self.code)
        self.assertIn('NAME = "windstorm-machine-dashboard"', d.__loader__.get_source("dashboard"))
        self.assertIn("const NAME = 'windstorm-machine-dashboard'", self.code)

    def test_G10_10_an_unchanged_snapshot_writes_nothing(self):
        body = self.code[self.code.index("async function tick("):]
        for atom, held in (("band", "heldBand"), ("pane", "heldPane")):
            self.assertEqual(self.code.count(f"await update($, {atom}"), 1, atom)
            self.assertLess(body.index(f"if (text !== {held})"), body.index(f"await update($, {atom}"))
            self.assertLess(body.index(f"{held} = text"), body.index(f"await update($, {atom}"))
        self.assertEqual(self.code.count("await update($"), 2)
        self.assertIn("const EVERY_MS = 5000", self.code)
        self.assertIn("Math.max(SLOWEST_FIRST_MS, EVERY_MS)", self.code)
        self.assertIn("const SLOWEST_FIRST_MS = 2000", self.code)

    def test_G10_14_the_band_is_looked_at_every_10_s_and_the_pane_only_while_placed(self):
        self.assertIn("const BAND_EVERY = 2", self.code)  # every second tick of 5 s
        body = self.code[self.code.index("async function tick("):]
        self.assertIn("const bandDue = ticks++ % BAND_EVERY === 0", body)
        self.assertIn("const placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)", body)
        self.assertLess(body.index("if (!bandDue && !placed) return"), body.index("`${folder}/page.json`"))
        self.assertLess(body.index("if (bandDue) {"), body.index("await update($, band"))
        self.assertLess(body.index("if (placed) {"), body.index("await update($, pane"))
        self.assertLess(body.index("await update($, band"), body.index("if (placed) {"))
        self.assertIn("views.line as Row[]", body)
        self.assertIn("views.compact as Row[]", body)
        self.assertIn("`as of ${settledAge(age)} ago, old`", body)  # the age in settled minutes, and only when old
        self.assertIn("age > 3 * INTERVAL_S", body)
        self.assertNotIn("humanTime", self.code)

    def test_G10_15_a_failed_start_makes_the_next_wait_longer_and_three_say_so(self):
        self.assertIn("const RETRY_FIRST_S = 5", self.code)
        self.assertIn("const RETRY_MOST_S = 300", self.code)
        self.assertIn("const STUCK_AFTER = 3", self.code)
        self.assertEqual(stuck_said(self.code), 'not updating: ask here "why is the machine dashboard not updating?"')
        self.assertIn("const wait = Math.min(RETRY_MOST_S, RETRY_FIRST_S * 2 ** failed)", self.code)
        start = self.code[self.code.index("async function maybeStart("):]
        self.assertLess(start.index("if (now < Math.max(believed(count(mark?.next_at), now), believed(ownNextAt, now))) return"),
                        start.index("started = true"))
        self.assertIn("return at <= now + RETRY_MOST_S ? at : 0", self.code)  # a time too far ahead is not believed
        self.assertIn(f"const REFUSED_EXIT = {d.REFUSED_EXIT}", self.code)
        self.assertIn("markFailed($, folder, code === REFUSED_EXIT)", start)
        mark = self.code[self.code.index("async function markFailed("):]
        self.assertLess(mark.index("ownNextAt = Date.now() / 1000 + wait"), mark.index("if (refused) return"))  # held first
        self.assertLess(mark.index("if (refused) return"), mark.index("await $.fs.write("))  # a refused folder: no write
        self.assertIn(".then(r => r.exitCode, () => -1)", start)  # an exit not 0, or a start that rejected
        self.assertIn(".then(code => (code === 0 ? undefined :", start)
        tick = self.code[self.code.index("async function tick("):]
        self.assertIn("if (age <= INTERVAL_S) failedSeen = ownFailed = ownNextAt = 0", tick)
        self.assertIn("old: failedSeen >= STUCK_AFTER ? STUCK_SAID", tick)
        self.assertIn("said: failedSeen >= STUCK_AFTER ? STUCK_SAID", tick)
        self.assertEqual([min(300, 5 * 2 ** f) for f in range(1, 7)], [10, 20, 40, 80, 160, 300])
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
                      "a fault of the dashboard to report"):
            self.assertIn(words, skill)
        self.assertNotIn("install", skill.lower())  # this file holds this one section and no install line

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
    ts = re.sub(r":\s*(\[string, number\]\[\]|Item\[\]|string|number|boolean)(?=[\s,)=;{])", "", ts)
    return ts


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
        tails = ["", "as of 3 s ago", "as of 2m 5s ago, old"]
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
            "machine": {"uptime": {"answer": d.VALUE, "value": 7200.0},
                        "load": {"answer": d.VALUE, "value": [0.5, 0.4, 0.3]}},
            "burning": {"processes": {"answer": d.VALUE, "value": {"mine": [{"program": "日本語のプロセス", "count": 1,
                                                                             "cpu_now": 3.0, "memory": 1, "oldest_s": 5}]}}}}}
        now = snap["at"] + 2
        v = d.views(snap, now)
        self.assertEqual(sorted(v), ["compact", "full", "line"])
        for size in v:
            for w in (20, 40, 80, 120):
                again = [d.fit(r["head"], [i[0] for i in r["items"]], w, d._age(snap, now, d.INTERVAL) if r["age"] else "",
                               r.get("more", 0)) for r in v[size]]
                self.assertEqual([ln for ln in again if ln.strip()], d.draw(snap, size, w, now), (size, w))
            for r in v[size]:
                for text, n in r["items"]:
                    self.assertEqual(n, d.cells(text))


def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
