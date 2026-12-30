"""G10.14, G10.20 (rows D48, D20): when the mod looks, starts, and draws. The mod's own `register`, its look, its start and its
decision about starts are run whole in node, on a stand-in engine with a planted clock, planted files and planted runs of the
collector. What Claude Code itself does with a drawing is not read here: it is seen at a sitting on a stock guest."""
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
import marks  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(ROOT, "hooks", "register.tsx")

ENGINE = r"""
const NAME = 'windstorm-machine-dashboard', PANE = NAME, COMMAND = 'x', PAGE_BEAT_S = 5, FIT_MARGIN = 1, PANE_WIDTH = 48
const lacking = e => { if (e instanceof ReferenceError || e instanceof TypeError) { console.error(e); process.exit(1) } }
const T0 = 1000000
let clock = T0
Date.now = () => Math.round(clock * 1000)
const rest = async () => { for (let i = 0; i < 12; i++) await new Promise(r => setImmediate(r)) }
let timers = []                                  // [due, fn, every]
const at = (s, fn, every) => { timers.push([clock + s, fn, every]) }
async function go(seconds) {                     // the planted clock, timer by timer
  const end = clock + seconds
  for (;;) {
    timers.sort((a, b) => a[0] - b[0])
    if (!timers.length || timers[0][0] > end + 1e-6) break
    const [due, fn, every] = timers.shift()
    clock = due
    if (every) timers.push([due + every, fn, every])
    void fn(); await rest()
  }
  clock = end
}
let views = null, page = null, mark = null, plan = [], starts = [], reads = 0, draws = [], off = false, columns = 120, last = null, placed = false, opens = true, panes = [], shut = false
const readJson = async (_, p) => { reads++; return p.endsWith('views.json') ? views : p.endsWith('page.json') ? page : mark }
const written = (value, when) => { views = { tool: NAME, format: 1, version: VERSION, at: when, views: { full: [{ head: '', items: [[String(value), 1]], age: true }] } } }
const hooks = {}; let registered = 0
const on = (event, matcher, hook) => { hooks[typeof matcher === 'function' ? event : event + ':' + (matcher.component || matcher.command)] = hook || matcher; return { catch: () => undefined } }
const atom = k => ({ key: k.key, v: null })
const band = { v: null }, pane = { v: null }
const read = async (_, a) => a.v
const update = async (_, a, f) => { a.v = f(a.v); if (a === band) await render(); else panes.push([Math.round((clock - T0) * 10) / 10, a.v.rows[0].items[0][0]]) }
const collectorLine = (_, first) => first ? ['collect'] : ['collect', '--if-made']
const collectorFile = () => 'x'
const $ = {
  plugin: { root: '/p' },
  clock: { every: (ms, fn) => at(ms / 1000, fn, ms / 1000), after: (ms, fn) => at(ms / 1000, fn) },
  command: { register: async () => { registered++ } },
  fs: { exists: async p => { if (shut === 'error') throw new Error('refused'); return p.endsWith('views.json') ? views !== null || shut : true }, write: async (_, s) => { const m = JSON.parse(s); mark = m } },
  ui: { panes: async () => [{ id: PANE, isPlaced: placed }], open: async () => { placed = opens; return { isPlaced: opens } }, close: async () => { placed = false }, resolve: () => ({}), invalidate: () => { void render() } },
  process: { run: (line) => {                    // one planted run: { s: how long, code, wrote: whether it wrote rows }
    const r = plan.length ? plan.shift() : { s: 0.2, code: 0, wrote: true }
    starts.push([clock - T0, line.join(' '), off])
    return new Promise((ok, no) => at(r.s, () => {
      if (r.wrote && !off) written('run ' + (clock - T0).toFixed(1), clock)
      if (r.other) written('other ' + (clock - T0).toFixed(1), clock)
      const code = off && line.includes('--if-made') ? OFF_EXIT : r.code  // as the collector's own answer, the folder gone
      code === 'limit' ? no(new Error('limit')) : ok({ exitCode: code })
    }))
  } },
}
const stateFolder = async () => '/planted', pythonHere = async () => 'python3'
let pyKept = 'python3', newerNow = null, folderKept = null
const newerForms = () => [''], sessionWindows = async () => null, limitItems = () => [], contextItem = () => ({ item: ['', 0], mark: null })
const limitMarks = () => [], forms = s => [s], readCap = async () => ({ rows: 'half' }), withLimits = r => r
const settledAge = s => Math.floor(s) + ' s', NO_FOLDER_SHOWN = null
let newerSince = 0; const newerRows = () => false
const tailFor = f => f[0], withShortLimits = r => r
const shortLines = (rows, room) => rows.slice(0, room), HALF = { rows: 'half' }, cellsOf = t => t.length
const below = async (text, maxRows, tree = { type: 'engine', ref: 1 }, rows = 50) => {   // tree: what stands there already, as next(e) answers it
  const got = await hooks['ui.render:StatusLine']($, { props: { text, maxRows, columns }, viewport: { rows, columns } }, async () => tree)
  return got === tree ? 'PASSED' : got }
const rowsOf = (v, width, maxRows, termRows, offset, under) => ({ rows: { v, width, offset, under }, win: { offset, total: 60, body: 10 } })
const drawn = (_b, _t, _u, rows, move) => ({ ...rows, move })
async function render() {                        // the engine draws the band again: the mod's own hook, then what it answered
  last = await hooks['ui.render:AbovePrompt']($, { props: { bodyColumns: columns, maxRows: 50 }, viewport: { rows: 50, columns } }, async () => 'PASSED')
  if (last === 'PASSED') { draws.push([clock - T0, 'PASSED']); return }
  const v = last.v
  draws.push([Math.round((clock - T0) * 10) / 10, v.rows ? v.rows[0].items[0][0] : v.said, v.old, last.width, last.offset, v.rows ? Math.round((clock - (views ? views.at : 0)) * 10) / 10 : null])
}
async function born(rowsAge) {                   // a session starts; rowsAge: how old the rows in the folder are, null: none
  if (rowsAge !== null) written('kept', clock - rowsAge)
  register(on)
  await hooks['session.start']($, {}, async () => undefined)
  await rest()
}
const out = {}, see = () => { const d = draws, s = starts; draws = []; starts = []; return { draws: d, starts: s } }
"""

DRIVES = {
    "usual": "await born(400); out.first = see(); await go(29); out.run = see(); await go(91.5); out.looks = see()",
    "none": "await born(null); out.first = see(); await go(5); out.run = see()",
    "unread": "shut = true; await born(null); out.there = see()",
    "refused": "shut = 'error'; await born(null); out.there = see()",
    "foreign": "views = { tool: 'another', format: 1 }; await born(null); out.first = see()",
    "fresh": "await born(2); out.first = see(); await go(29); out.run = see()",
    "fails": "await born(2); see(); plan = [{ s: 0.2, code: 1 }]; await go(40); out.fails = see()",
    "nothing": "await born(2); see(); plan = [{ s: 0.2, code: 0 }]; await go(40); out.nothing = see()",
    "limit": "await born(2); see(); plan = [{ s: 60, code: 'limit' }]; await go(59); out.before = see(); await go(32); out.limit = see()",
    "slow": "await born(2); see(); plan = [{ s: 100, code: 0, wrote: true }]; await go(59); out.one = see(); await go(41); out.two = see(); await go(31); out.end = see()",
    "held": "await born(2); see(); plan = [{ s: 20, code: 0, wrote: true }]; await go(35); see(); last.move(1); await rest(); out.key = see();"
            " columns = 80; await render(); out.resize = see(); out.reads0 = reads; await go(1); out.reads1 = reads",
    "busy": "await born(2); see(); plan = [{ s: 0.1, code: 4 }]; at(30.5, () => written('theirs', clock)); await go(50); out.busy = see()",
    "busyold": "await born(2); see(); plan = [{ s: 0.1, code: 4 }]; await go(59); out.old = see(); await go(5); out.next = see(); out.failed = own.failed",
    "off": "await born(2); see(); plan = [{ s: 5, code: 5 }]; await go(31); off = true; views = null; await go(60); out.off = see(); out.mark = mark",
    "pane": "await born(2); see(); await go(7); const r = reads; out.said = await paneCommand($); await rest(); out.panes = panes.slice(); out.seen = see(); out.reads = reads - r;"
            " out.closed = await paneCommand($); await rest(); opens = false; out.no = await paneCommand($); await rest(); out.after = panes.length; out.starts = see().starts",
    "ahead": "await born(-86400); out.first = see(); await go(1); out.run = see()",
    "nearly": "await born(-3); out.first = see(); await go(1); out.run = see()",
    "aheadfails": "plan = Array(20).fill({ s: 0.2, code: 1 }); await born(-86400); await go(400); out.fails = see(); out.mark = mark",
    "below": "await born(2); views.views.short = [1, 2, 3].map(() => ({ head: 'x', items: [['x', 1]], age: false })); await tick($, true); const r = reads;"
             " const u = async () => { await render(); return last.under }; out.under = [await u()];"
             " for (const [t, m] of [['mine', 3], [null, 5], ['mine', 1], [null, 0]]) out.under.push([await below(t, m), await u()]);"
             " const mine = { type: 'Text', props: {}, children: ['another plugin'] };"  # its own drawing: Claude Code gives no text
             " for (const [n, m, h] of [[mine, 3, 50], [mine, 1, 50], [{ type: 'engine', ref: 1 }, 5, 7]]) out.under.push([await below(null, m, n, h), await u()]);"
             " views.views = { full: views.views.full }; await tick($, true); out.older = [await below(null, 5), last.under]; see(); out.reads = reads - r; out.starts = see().starts",
    "late": "await born(2); const u = async () => { await render(); return last.under }; out.before = [await below(null, 5), await u()];"  # drawn, with no line yet
            " views.views.short = [1, 2, 3].map(() => ({ head: 'x', items: [['x', 1]], age: false })); for (let k = 0; k < 3; k++) await tick($, true); out.first = await u();"
            " see(); out.lines = await below(null, 5); out.asked = see().draws.length; await below(null, 5); out.again = see().draws.length;"
            " await below(null, 2); out.changed = see().draws.length; out.less = await u(); see(); await below(null, 2); out.settled = see().draws.length",
    "never": "await born(2); views.views.short = [1, 2, 3].map(() => ({ head: 'x', items: [['x', 1]], age: false })); wholeLooks = 0; await tick($, true); see(); await render(); out.first = last.under;"
             " out.takes = []; for (let k = 0; k < 4; k++) { await tick($, true); await render(); out.takes.push(last.under) }",
    "nobody": "out.of = {}; for (const [name, e] of Object.entries({ person: { isInteractive: true, surface: 'terminal' }, print: { isInteractive: false, surface: null }, sdk: { isInteractive: false, surface: 'desktop' },"
              " older: { surface: null }, unseen: { isInteractive: true, surface: null }, plain: {} })) {"
              " timers.length = 0; reads = 0; registered = 0; see(); let passed = 0; register(on);"
              " const got = await hooks['session.start']($, e, async x => { passed++; return x }); await rest(); await go(120);"
              " const w = see(); out.of[name] = [timers.length, w.starts.length, w.draws.length, reads, registered, passed, got === e];"
              " const a = { surface: 'mobile', clientId: 'c' }, back = []; for (let k = 0; k < 2; k++) back.push(await hooks['session.attach']($, a, async x => x) === a);"
              " await rest(); await go(120); out.of[name].push([timers.filter(t => t[2]).length, registered, back]) }",
    "key": "await born(2); see(); const r = reads; last.move(1); await rest(); out.key = see(); last.move(-1); await rest(); out.back = see();"
           " columns = 70; await render(); out.resize = see(); out.reads = reads - r; out.clock = clock - T0",
}


def piece(text, a, b):
    return text[text.index(a):text.index(b)]


def plain(ts):
    """The mod's own lines as plain JavaScript: their type marks taken out."""
    kinds = r"CapRows|Promise<[\w\[\]| ]+>|\(\) => Shown|EngineInterface|Register|Own|Mark|Step|Win|Shown|Item\[\]|string\[\]|readonly string\[\]|unknown|string|number|boolean|any|void|null"
    return re.sub(rf"(?<=[\w)?$])\??:\s*(?:{kinds})(?:\s*\|\s*(?:{kinds}))*(?=\s*(?:[,)={{;]|$))", "", ts, flags=re.M).replace(" as Row[]", "").replace(" as number", "")


def mod():
    with open(MOD, encoding="utf-8") as f:
        text = f.read()
    consts = "\n".join(re.findall(r"^const (?!NAME|PANE\b|COMMAND|PAGE_BEAT_S|FIT_MARGIN|PANE_WIDTH|COLOURS)[A-Z_]+ = (?:\d+|'[^']*'|.*_S\b.*|.*EVERY_MS.*)(?: //.*)?$",
                                  text[:text.index("// decide:start")], re.M))
    page = re.search(r"^function bandPage\(.*?^}\n", text, re.M | re.S).group(0)
    page += re.search(r"^function count\(.*?^}\n", text, re.M | re.S).group(0)
    own = piece(text, "let heldBand", "// G15.2: a Windows session with no")
    look = piece(text, "async function tick(", "// usage:start")
    reg = piece(text, "async function paneCommand(", "\nconst COLOURS") + "\n" + piece(text, "// the age's words in the short lines'", "\n\nfunction drawn") + "\n" + text[text.index("export const register"):].replace("export const", "const")
    reg = re.sub(r"return \(\s*<Box.*?</Box>\s*\)", "return null", reg, flags=re.S)
    win = re.search(r"^const NO_WIN\b.*$", text, re.M).group(0)
    under = piece(text, "// the rows of what stands at the place", "// pack:end").replace("const UNDER_LOOKS = 2\n", "")
    js = plain("\n".join((piece(text, "// decide:start", "// decide:end"), win, page, own, look, under, reg)))
    for was, now in (("function missed() {", "function missed(e) { lacking(e);"), (".catch(() => undefined)", ".catch(lacking)")):
        assert was in js, was  # a name this stand-in lacks stops the run: it is never taken for a look that failed
        js = js.replace(was, now)
    return consts, js


@unittest.skipUnless(shutil.which("node"), "no node program here to run the mod's look")
class Looks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        consts, js = mod()
        where = tempfile.mkdtemp()
        cls.out = {}
        for name, drive in DRIVES.items():
            path = os.path.join(where, f"{name}.js")
            with open(path, "w", encoding="utf-8") as f:
                f.write(consts + ENGINE + js + "\n;(async () => { " + drive + "; process.stdout.write(JSON.stringify(out)) })()\n")
            run = subprocess.run([marks.node("the mod's look"), path], capture_output=True, text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
            assert run.returncode == 0, name + ": " + run.stderr
            cls.out[name] = json.loads(run.stdout)

    def words(self, seen):
        return [[x[0], x[1]] for x in seen["draws"]]

    def test_G10_14_a_look_that_starts_a_run_draws_once_when_that_run_ends(self):
        o = self.out["usual"]
        self.assertEqual([x[0] for x in o["looks"]["starts"]], [30, 60, 90, 120])
        self.assertEqual(self.words(o["looks"]), [[30.2, "run 30.2"], [60.2, "run 60.2"], [90.2, "run 90.2"], [120.2, "run 120.2"]])
        for x in o["looks"]["draws"]:
            self.assertEqual(x[5], 0, x)  # never the numbers from before its own run

    def test_G10_20_the_first_draw_a_key_and_a_resize_never_wait_for_the_next_look(self):
        first = self.out["usual"]
        self.assertEqual(self.words(first["first"]), [[0, "kept"]])  # at once, what is there, with its age
        self.assertEqual(first["first"]["draws"][0][2], "last read 400 s ago: these values are stale")
        self.assertEqual(self.words(first["run"]), [[0.2, "run 0.2"]])  # and the new rows as its own run ends
        self.assertEqual(first["run"]["draws"][0][2], "")
        self.assertEqual(self.words(self.out["none"]["first"]), [[0, "no snapshot yet"]])
        self.assertEqual(self.words(self.out["none"]["run"]), [[0.2, "run 0.2"]])
        k = self.out["key"]
        self.assertEqual([[x[0], x[4]] for x in k["key"]["draws"]], [[0, 10]])  # n: the next rows, the clock not moved
        self.assertEqual([[x[0], x[4]] for x in k["back"]["draws"]], [[0, 0]])  # p: back
        self.assertEqual([[x[0], x[3]] for x in k["resize"]["draws"]], [[0, 69]])
        self.assertEqual((k["reads"], k["clock"]), (0, 0))  # from what is held: no file read, no look waited for

    def test_G10_18_the_band_gives_the_rows_below_the_prompt_their_place_and_older_rows_draw_none(self):
        o = self.out["below"]
        # not drawn there for two looks: none; then the lines there are, as far as the room there goes, a line kept or not
        self.assertEqual(o["under"], [0, [None, 2], [None, 3], ["PASSED", 0], ["PASSED", 0],
                                      [None, 2], ["PASSED", 0], [None, 3]])  # another plugin's line; a terminal of 7 lines,
        # where one line is drawn there and the band is at its least, two rows, with one or with three
        self.assertEqual(o["older"][0], "PASSED")  # rows with no short lines: the place as it was
        self.assertEqual((o["reads"], o["starts"]), (2, []))  # the one later look's two files: the drawings read none

    def test_G10_18_lines_that_come_after_the_place_was_drawn_empty_have_their_rows_from_the_first_drawing(self):
        """Seen on a real Mac: the place was drawn before the first reading, with nothing; the reading came, and the band
        held the whole half until the next look, with the lines under it."""
        o = self.out["late"]
        self.assertEqual(o["before"], ["PASSED", 0])  # no line there: the band's whole half
        self.assertEqual((o["first"], o["lines"]), (3, None))  # the band's first drawing with lines leaves their three rows
        self.assertEqual((o["asked"], o["again"]), (0, 0))  # the room is as it was: no second drawing asked for
        self.assertEqual((o["changed"], o["less"], o["settled"]), (1, 2, 0))  # less room there: once more, for that room, and then still

    def test_G10_25_in_a_session_with_no_person_the_mod_starts_nothing_and_the_session_goes_on(self):
        of = self.out["nobody"]["of"]
        for name in ("print", "sdk", "older"):  # no timer, no collector, no drawing, no file read, no command; passed on once, as it was
            self.assertEqual(of[name][:7], [0, 0, 0, 0, 0, 1, True], name)
        for name in ("person", "unseen", "plain"):  # a person, a person whose screen is not named yet, and a Claude Code that says neither
            timers, starts, draws, reads, registered, passed, same = of[name][:7]
            self.assertTrue(timers and reads and registered == 1 and passed == 1 and same, (name, of[name]))
        self.assertTrue(of["person"][1])  # and the collector ran for the first of them
        for name, w in of.items():  # an app that joins a session begun with nobody in it starts it then, once; elsewhere it adds nothing
            self.assertEqual(w[7], [1, 1, [True, True]], name)

    def test_G10_18_where_the_place_is_never_drawn_the_band_has_its_whole_half_from_the_second_look(self):
        self.assertEqual(self.out["never"]["takes"], [0, 0, 0, 0])  # the second look, and every one after it
        self.assertEqual(self.out["never"]["first"], 3)  # one look: a place not drawn yet is held

    def test_G2_14_rows_that_are_there_and_not_read_are_never_said_as_not_there(self):
        said = "the snapshot could not be read"
        self.assertEqual(self.words(self.out["none"]["first"]), [[0, "no snapshot yet"]])  # not there: as before
        for name in ("unread", "refused"):  # there; and where even that was refused: an error is never an absence
            self.assertEqual(self.words(self.out[name]["there"]), [[0, said]], name)
        self.assertEqual(self.words(self.out["foreign"]["first"]), [[0, said]])  # read, and not rows of this tool

    def test_G10_16_an_opened_pane_is_drawn_at_once_and_its_look_starts_nothing(self):
        o = self.out["pane"]
        self.assertTrue(o["said"].startswith("Machine Dashboard pane open;"), o["said"])
        self.assertEqual(o["panes"], [[7, "kept"]])  # the clock has not moved: no wait for the next look
        self.assertEqual((o["seen"]["starts"], o["seen"]["draws"], o["starts"]), ([], [], []))  # the rows are 9 s old: still no start
        self.assertTrue(o["closed"].startswith("Machine Dashboard pane closed;"), o["closed"])
        self.assertIn("could not be placed", o["no"])
        self.assertEqual(o["after"], 1)  # none for a pane that closed, or that was not placed

    def test_G10_14_rows_that_are_fresh_are_drawn_at_once_and_nothing_is_started(self):
        o = self.out["fresh"]
        self.assertEqual((self.words(o["first"]), o["first"]["starts"]), ([[0, "kept"]], []))
        self.assertEqual((o["run"]["draws"], o["run"]["starts"]), ([], []))

    def test_G10_14_a_run_that_fails_or_brings_nothing_still_ends_the_look_drawn_once(self):
        for how in ("fails", "nothing"):
            o = self.out[how][how]
            self.assertEqual([x[0] for x in o["starts"]], [30], how)
            self.assertEqual(o["draws"], [], how)  # the same rows, 32 s old: the same text, so nothing is drawn
        o = self.out["limit"]
        self.assertEqual([x[0] for x in o["limit"]["starts"]], [], "no second start while the first run works, then its wait")
        self.assertEqual([x[:3] for x in o["limit"]["draws"]], [[90, "kept", "last read 92 s ago"]])

    def test_G10_14_a_slow_run_leaves_what_stands_and_the_ages_words_come_on_time(self):
        o = self.out["slow"]
        self.assertEqual([x[0] for x in o["one"]["starts"]], [30])
        self.assertEqual(o["one"]["draws"], [])  # what stands stays
        self.assertEqual(o["two"]["starts"], [])  # the next looks come while it works: no second start
        self.assertEqual([x[:3] for x in o["two"]["draws"]], [[90, "kept", "last read 92 s ago"]])
        self.assertEqual([x[:3] for x in o["end"]["draws"]][-1], [130, "run 130.0", ""])
        h = self.out["held"]
        self.assertEqual([[x[0], x[1], x[4]] for x in h["key"]["draws"]], [[35, "kept", 10]])  # a key while it works
        self.assertEqual([[x[0], x[1], x[3]] for x in h["resize"]["draws"]], [[35, "kept", 79]])  # and a resize
        self.assertEqual(h["reads1"], h["reads0"])

    def test_G10_14_another_run_at_work_is_one_more_look_and_never_a_chain(self):
        o = self.out["busy"]["busy"]
        self.assertEqual([x[0] for x in o["starts"]], [30])
        self.assertEqual(self.words(o), [[31.1, "theirs"]])
        o = self.out["busyold"]
        self.assertEqual([x[0] for x in o["old"]["starts"]], [30])  # old rows still: no more looks before the next
        self.assertEqual(o["old"]["draws"], [])
        self.assertEqual([x[0] for x in o["next"]["starts"]], [])  # the busy answer counts one at the next look, as before,
        self.assertEqual(o["failed"], 1)  # and not at the look a second later

    def test_G13_2_taken_off_while_a_run_works_nothing_is_made_again(self):
        o = self.out["off"]
        self.assertEqual([x[0] for x in o["off"]["starts"]], [30, 60, 90])  # none at the run's end; later looks by their own wait
        self.assertEqual({x[1] for x in o["off"]["starts"]}, {"collect --if-made"})  # the form that never makes the folder
        self.assertEqual(o["off"]["draws"], [[35, "PASSED"]])
        self.assertIsNone(o["mark"])

    def test_G10_26_rows_from_ahead_of_the_clock_are_said_and_read_again_never_drawn_as_current(self):
        # row D153: rows whose time is ahead of this machine's clock (a clock moved forward, a run, the clock put back)
        o = self.out["ahead"]
        self.assertEqual(self.words(o["first"]), [[0, "kept"]])  # drawn at once, as ever, but with the words
        self.assertEqual(o["first"]["draws"][0][2], "read at a time ahead of the clock here")
        self.assertEqual([x[0] for x in o["first"]["starts"]], [0])  # and a run is started, as for old rows
        self.assertEqual([x[:3] for x in o["run"]["draws"]], [[0.2, "run 0.2", ""]])  # its rows: no words
        o = self.out["nearly"]  # within the interval ahead: as fresh rows, no start and no words
        self.assertEqual([x[:3] for x in o["first"]["draws"]], [[0, "kept", ""]])
        self.assertEqual((o["first"]["starts"], o["run"]["starts"], o["run"]["draws"]), ([], [], []))


    def test_G10_26_rows_from_ahead_that_no_run_replaces_wait_as_failed_starts_never_each_look(self):
        o = self.out["aheadfails"]  # row D153: rows from ahead that no run can replace (each start fails)
        self.assertEqual([x[0] for x in o["fails"]["starts"]], [0, 30, 60, 120, 210, 390])  # 5 s times 2 per failure
        self.assertEqual(o["mark"]["failed"], 6)  # the mark of failed starts counts them, as for old rows
        late = {x[2] for x in o["fails"]["draws"] if x[0] >= 60.2}  # from the third failed start: not updating
        self.assertTrue(late and all(w.startswith("not updating") for w in late), late)

def tearDownModule():
    machine_guard.check()  # G14.3: a test that reached this machine fails the run


if __name__ == "__main__":
    import finish
    finish.main()
