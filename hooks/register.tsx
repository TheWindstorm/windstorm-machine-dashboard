// G10: the dashboard under the terminal. A band above the prompt and a docked pane, both drawn from
// the rows the skill's collector made, on the mod's own timer, with no turn and no model call. The mod is THIN: it
// reads three small files of the skill's state folder (the rows, page.json, the mark of failed starts) and draws
// (G10.6, G10.13); when the rows are older than the interval it starts the skill's own collector by one fixed line
// and never waits for it (G10.2), and after a failed start it waits longer (G10.15). It calls no model (G10.3), no
// network (G10.4), and writes one file, that mark, only beside rows the collector wrote (G10.5). One timer of 10 s
// looks at the band, and at the pane while it is placed; each is redrawn only when its own text changes (G10.10,
// G10.14). tests/test_mod.py reads this source.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Item, Row, Shown } from '../types'

const NAME = 'windstorm-machine-dashboard'
const band = atom({ plugin: 'windstorm-machine-dashboard', key: 'band' } as const, null)
const pane = atom({ plugin: 'windstorm-machine-dashboard', key: 'pane' } as const, null)
const PANE = NAME
const EVERY_MS = 10000 // one look every 10 s, at the band and at a placed pane; never faster than SLOWEST_FIRST_MS
const SLOWEST_FIRST_MS = 2000
const INTERVAL_S = 5 // as the collector's own: rows younger than this are fresh
const OLD_AFTER_S = 4 * (EVERY_MS / 1000) // the rows are said old after four looks with no newer rows: 40 s
const RETRY_FIRST_S = 5 // G10.15: after a failed start the next waits 5 s times 2 for each failure in a row,
const RETRY_MOST_S = 300 // never more than 5 minutes
const REFUSED_EXIT = 3 // as the collector's own: it refused the state folder, so nothing is written there
const BUSY_EXIT = 4 // as the collector's own: another run holds the lock
const NEWER_EXIT = 6 // as the collector's own: a newer version of the tool is at work in the folder (G2.12)
const OFF_EXIT = 5 // as the collector's own: collect --if-made found no state folder, so it was taken off (G13.2)
const VERSION = '0.1.0' // the tool's own version, as scripts/dashboard.py says it (a test holds the two the same)
const STUCK_AFTER = 3 // and after three failed starts in a row the band says it is not updating
const STUCK_SAID = 'not updating: ask here "why is the machine dashboard not updating?"' // the skill's text answers it
// shorter whole forms, for a band too narrow for the whole words: the question whole, then the words alone
const STUCK_FORMS = [STUCK_SAID, 'not updating: ask "why is the machine dashboard not updating?"', 'not updating']
// G10.17: on a Mac whose first python3 cannot be started here, the band names a question the skill's text answers
const MAC_HELD_SAID = 'waiting for Python: ask here "why is the machine dashboard waiting for Python?"'
const MAC_HELD_FORMS = [MAC_HELD_SAID, 'waiting for Python: ask "why is the machine dashboard waiting for Python?"', 'waiting for Python']
const FIT_MARGIN = 1 // cells kept free inside what the engine gives: its marks are the engine's and may change
const COMMAND = 'machine-dashboard' // D: the one command the mod registers: it opens and closes the pane
// the command's own answer where its handler fails: one fixed line, display only, in the handler's own kind
const PANE_FAILED = 'Machine Dashboard pane: it could not be opened or closed just now; type /machine-dashboard again.'
const PAGE_BEAT_S = 5 // the page's program renews page.json this often while it runs (G10.12)
const PANE_WIDTH = 48 // the pane's rows are fitted to its body, this wide when the engine has not said

// G10.2: the one program the mod starts, by one fixed line: the skill's own collector, its fixed path under the
// plugin's own folder, fixed arguments; nothing from the snapshot, the layout or the session is in it. Its first
// element is `python3` by name on Linux; on a Mac it is the python3 file the fence judged (G10.17), by its full path.
// G13.2: until this session has seen the dashboard set up here, every look may make the state folder (collect); once
// it has seen it, no look does (collect --if-made), so a folder the tool's uninstall took away is not made again by a
// session already open.
function collectorLine($: EngineInterface, first: boolean, exe: string): readonly string[] {
  return first ? [exe, '-I', collectorFile($), 'collect'] : [exe, '-I', collectorFile($), 'collect', '--if-made']
}

function collectorFile($: EngineInterface): string {
  return `${$.plugin.root}/scripts/dashboard.py`
}

async function stateFolder($: EngineInterface): Promise<string> {
  const home = (await $.env.get('HOME')) ?? ''
  const { platform } = await $.session.info()
  if (platform === 'windows') return winFolder((await $.env.get('LOCALAPPDATA')) ?? null)
  if (platform === 'macos') return `${home}/Library/Application Support/${NAME}`
  const data = await $.env.get('XDG_DATA_HOME')
  const base = data ? data : home + '/.local/share'
  return `${base}/${NAME}`
}

// fit:start  G8.3 as the terminal command draws it: items dropped whole from the end, then "+N more"; the tail
// dropped last; a word never cut. The columns of each item come from the collector (Python's cells()).
const SEP = ' · '
const MORE = ['+{n} more on the page', '+{n} more', '+{n}']

function wordsFit(text: string, width: number): string {
  let out = ''
  for (const w of text.split(' ')) {
    const cand = out ? out + ' ' + w : w
    if (cand.length > width) break
    out = cand
  }
  return out
}

function fit(head: string, items: Item[], width: number, tail: string, more: number): string {
  const kept = items.filter(i => i[0] !== '')
  for (let k = kept.length; k >= 0; k--) {
    const dropped = kept.length - k + more // `more`: items the row does not carry, so never "on the page"
    const body = kept.slice(0, k)
    const bodyText = body.map(i => i[0]).join(SEP)
    const bodyCells = body.reduce((n, i) => n + i[1], 0) + (body.length > 1 ? (body.length - 1) * SEP.length : 0)
    const mores = dropped === 0 ? [''] : (more ? MORE.slice(1) : MORE).map(m => m.replace('{n}', String(dropped)))
    for (const more of mores) {
      const parts: [string, number][] = []
      if (bodyText) parts.push([bodyText, bodyCells])
      if (more) parts.push([more, more.length])
      if (tail) parts.push([tail, tail.length])
      const joined = parts.map(p => p[0]).join(SEP)
      const joinedCells = parts.reduce((n, p) => n + p[1], 0) + (parts.length > 1 ? (parts.length - 1) * SEP.length : 0)
      const spaced = head.endsWith(' ') || !head
      const line = spaced ? head + joined : head + ' ' + joined
      const cells = parts.length ? head.length + (spaced ? 0 : 1) + joinedCells : line.length // measured before the trim, as cells(line)
      if (cells <= width) return line.trimEnd()
    }
  }
  for (const t of [tail, '']) {
    const line = head.endsWith(' ') ? (head + t).trimEnd() : [head.trim(), t].filter(x => x).join(' ')
    if (line.length <= width) return line
  }
  return wordsFit(head.trim(), width)
}

// G8.3 (D109): lines dropped whole next to each other are one line, saying how many and where they are, as the
// terminal command's merge_dropped: a line that is only its head and "+N more on the page", and the unlabelled lines
// after it that are only that, become the first one's head and the sum, in the longest form that fits.
const PURE = /^(.{10})\+(\d+) more on the page$/

function mergeDropped(lines: string[], width: number): string[] {
  const out: string[] = []
  let head = ''
  let n = 0
  let run: string[] = []
  const close = () => {
    if (run.length === 1) out.push(run[0])
    else if (run.length > 1) {
      const said = MORE.map(m => head + m.replace('{n}', String(n)))
      out.push(said.find(x => x.length <= width) ?? head.trimEnd())
    }
    run = []
  }
  for (const ln of lines) {
    const m = PURE.exec(ln)
    if (m && run.length && m[1] === ' '.repeat(10)) {
      n += Number(m[2])
      run.push(ln)
      continue
    }
    close()
    if (m) {
      head = m[1]
      n = Number(m[2])
      run = [ln]
    } else out.push(ln)
  }
  close()
  return out
}

// G10.15: words that must arrive whole (the not-updating question): the longest form that fits whole, the items
// giving way to it; never a cut form. With none whole, the row without them.
function fitWhole(head: string, items: Item[], width: number, forms: string[], more: number): string {
  for (const t of forms) {
    const line = fit(head, items, width, t, more)
    if (!t || line.includes(t)) return line
  }
  return fit(head, items, width, '', more)
}

// The band's name alone, before any rows: where it gives way to the words, no count stands for it (a person
// misses no item there).
function fitNamed(name: Item, width: number, forms: string[]): string {
  const line = fitWhole('', [name], width, forms, 0)
  return line.includes(name[0]) ? line : fitWhole('', [], width, forms, 0)
}
// fit:end

// limits:start  G7.7: the limit windows this session reports, as items, with no engine call in it, so a test runs it
// as it is. Only a window the engine gave, with a number, is an item; one it did not give is never a 0.
type Window = { kind: string; percentUsed: number; resetsAt?: string }
const WINDOW_NAMES: Record<string, string> = { five_hour: '5-hour', seven_day: 'week' }

// the time to a reset in settled steps (5 minutes from an hour up, 1 minute below), so a row's text changes seldom
function untilReset(iso: unknown, nowS: number): string {
  const at = typeof iso === 'string' ? Date.parse(iso) / 1000 : NaN
  if (!Number.isFinite(at)) return ''
  const s = at - nowS
  if (s <= 0) return 'resets now'
  let m = Math.ceil(s / 60)
  if (m >= 60) m = Math.ceil(m / 5) * 5
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), min = m % 60
  return 'resets in ' + (d ? `${d}d ${h}h` : h ? (min ? `${h}h ${min}m` : `${h}h`) : `${m} min`)
}

function limitItems(raw: unknown, nowS: number): Item[] {
  const out: Item[] = []
  for (const w of Array.isArray(raw) ? raw : []) {
    if (!w || typeof w.kind !== 'string' || typeof w.percentUsed !== 'number' || !Number.isFinite(w.percentUsed)) continue
    const name = WINDOW_NAMES[w.kind] ?? (/^[a-z0-9_ -]{1,24}$/i.test(w.kind) ? w.kind : 'a limit window')
    const used = Math.round(w.percentUsed * 10) / 10
    const until = untilReset(w.resetsAt, nowS)
    const text = `${name} ${used}% used` + (until ? `, ${until}` : '')
    out.push([text, text.length])
  }
  return out
}
// what the pane's Limits row says when the engine gave none: the words, and nothing is drawn as 0
const NO_WINDOWS: Item[] = [['Claude Code gave no limit window in this session', 48]]
// limits:end

// G10.14: the age in settled minutes, so a band whose rows are old changes its words once a minute, not each tick
function settledAge(s: number): string {
  const m = Math.floor(Math.max(0, s) / 60)
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60)
  return d ? `${d}d ${h}h` : h ? `${h}h ${m % 60}m` : m ? `${m} min` : 'under a minute'
}

async function readJson($: EngineInterface, path: string): Promise<any> {
  try {
    return JSON.parse(await $.fs.read(path))
  } catch {
    return null
  }
}

// G2.12: what was read, never where the newer one runs: this session's dashboard is version A, a version B is in
// use here; whole forms, the longest that fits
function newerForms(b: string): string[] {
  const v = /^[0-9]+(\.[0-9]+)*$/.test(b) && b.length <= 32 ? `version ${b}` : 'a newer version'
  return [`this session's dashboard is version ${VERSION}; ${v} is in use on this machine; restart this session to see it`,
    `${v} is in use here; restart this session to see it`, `restart this session to see ${v}`, 'restart this session']
}
let newerNow: string[] | null = null // the forms of the newer line while it is drawn

function forms(said: string): string[] {
  if (said === STUCK_SAID) return STUCK_FORMS
  if (said === MAC_HELD_SAID) return MAC_HELD_FORMS
  return newerNow !== null && said === newerNow[0] ? newerNow : [said]
}

function lines(v: Shown, width: number): string[] {
  if (v.rows === null) return [fitNamed(['Machine Dashboard', 17], width, forms(v.said))]
  const fitted = v.rows.map(r => fitWhole(r.head, r.items, width, r.age ? forms(v.old) : [''], r.more ?? 0))
    .filter(l => l.trim() !== '')
  const out = mergeDropped(fitted, width)
  if (v.link && v.link.length <= width) out.push(v.link) // a link is shown whole or not at all
  return out
}

function count(x: any): number {
  return typeof x === 'number' && Number.isFinite(x) && x >= 0 ? x : 0
}

type Own = { failed: number; nextAt: number; seenAt: number; pending: boolean; pendingSeen: number; newer: number; off: number }
type Mark = { failed: number; nextAt: number }
type Step = { own: Own; write: Mark | null }

// decide:start  G10.15: what a session does about starts, with no engine call in it, so a test runs it as it is.
// `rowsAt` is the "at" of the rows of this tool read at the look (-1 for none): the time their run began.
const NO_MARK = { failed: 0, nextAt: 0 }
const CLEAR = { failed: 0, nextAt: 0, seenAt: -1, pending: false, pendingSeen: -1, newer: 0, off: 0 }

// a time further ahead than the longest wait (a clock moved back, a damaged mark) is not believed: the try is due
function believed(at: number, now: number): number {
  return at <= now + RETRY_MOST_S ? at : 0
}

// one failed start. The count rises once per round: while a believed wait (the mark's or this session's own) is
// still running, the session takes that count and time as its own and adds nothing.
function counted(own: Own, mark: Mark, now: number, seenAt: number): Own {
  const waiting = Math.max(believed(mark.nextAt, now), believed(own.nextAt, now))
  if (waiting > now) return { ...own, failed: Math.max(own.failed, mark.failed), nextAt: waiting, seenAt }
  const failed = Math.max(own.failed, mark.failed) + 1
  return { ...own, failed, nextAt: now + Math.min(RETRY_MOST_S, RETRY_FIRST_S * 2 ** failed), seenAt }
}

// rows of this tool other than those seen: a run wrote them since, even after a clock moved back; no rows are none
function other(rowsAt: number, seen: number): boolean { return rowsAt >= 0 && rowsAt !== seen }

// at each look: rows other than those a count or a busy answer saw clear it at once (never the rows' age); a busy
// answer whose rows are still the same at the next look is one failed start, by this session's own count.
function looked(own: Own, rowsAt: number, mark: Mark, now: number): Own {
  if (own.pending) {
    own = other(rowsAt, own.pendingSeen) ? { ...own, pending: false } : { ...counted(own, mark, now, own.pendingSeen), pending: false }
  }
  if (own.failed > 0 && other(rowsAt, own.seenAt)) return { ...CLEAR }
  return own
}

function due(own: Own, mark: Mark, now: number): boolean {
  return now >= Math.max(believed(mark.nextAt, now), believed(own.nextAt, now))
}

// a start ended. Busy never touches the shared mark; the mark is written only for a failure that raised the count,
// beside rows of this tool read at the start's look (`beside`), and never into a folder the collector refused.
// G2.12: a newer version at work keeps the folder: no mark, no failure counted, a wait by its own count to the cap
// G13.2: taken off (exit 5) the same: no mark, no failure counted, its own wait to the cap, and never the question.
function ended(own: Own, code: number, mark: Mark, now: number, rowsAt: number, beside: boolean): Step {
  if (code === NEWER_EXIT) {
    const newer = own.newer + 1
    return { own: { ...own, newer, nextAt: now + Math.min(RETRY_MOST_S, RETRY_FIRST_S * 2 ** newer) }, write: null }
  }
  if (code === OFF_EXIT) {
    const off = own.off + 1
    return { own: { ...own, off, nextAt: now + Math.min(RETRY_MOST_S, RETRY_FIRST_S * 2 ** off) }, write: null }
  }
  if (code === 0) {
    return { own: own.newer || own.off ? { ...own, newer: 0, off: 0, nextAt: own.failed ? own.nextAt : 0 } : own, write: null }
  }
  if (code === BUSY_EXIT) return { own: { ...own, pending: true, pendingSeen: rowsAt }, write: null }
  const next = counted(own, mark, now, rowsAt)
  const rose = next.failed > Math.max(own.failed, mark.failed)
  return { own: next, write: rose && beside && code !== REFUSED_EXIT ? { failed: next.failed, nextAt: next.nextAt } : null }
}

// G2.12: a version as the collector reads one: dotted whole numbers, at most 32 characters; each number kept as its
// digits with no leading zero, so numbers too long for a JavaScript number still compare rightly
function versionParts(v: unknown): string[] | null {
  if (typeof v !== 'string' || v.length > 32 || !/^[0-9]+(\.[0-9]+)*$/.test(v)) return null
  return v.split('.').map(x => x.replace(/^0+(?=[0-9])/, ''))
}

// below 0, 0 or above 0 as a is older than, the same as or newer than b: number by number, a prefix older
function compareVersions(a: string[], b: string[]): number {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const x = a[i] ?? '', y = b[i] ?? ''
    if (x !== y) return x.length !== y.length ? x.length - y.length : x < y ? -1 : 1
  }
  return a.length - b.length
}

// a start is wanted when the rows are older than the interval, or were written by an OLDER version than this one, or
// by one whose version is no version, whatever their age: an older session's timer never holds a newer one out
function wanted(age: number, version: unknown): boolean {
  if (age > INTERVAL_S) return true
  const theirs = versionParts(version)
  const mine = versionParts(VERSION)
  return mine !== null && (theirs === null || compareVersions(theirs, mine) < 0)
}

// G13.2: a start that failed while the collector's own file reads as absent is the plugin taken off, not a failure
// (`there`: what the engine answered, null when it could not be asked)
function exitOf(code: number, there: boolean | null): number {
  return code !== 0 && there === false ? OFF_EXIT : code
}

// G13.2: whether this session has seen the dashboard set up here: rows of this tool read at a look, or a start of its
// own that ended with 0, busy or newer (each proves the folder was there). Only then is a look's form --if-made, so
// exit 5 comes only to a session that once saw it set up, and "taken off" is then true.
function sawSetUp(seen: boolean, ours: boolean, code: number | null): boolean {
  return seen || ours || code === 0 || code === BUSY_EXIT || code === NEWER_EXIT
}

// taken off: the question is never shown, whatever was counted before, until a look succeeds
function stuck(own: Own, mark: Mark, now: number): boolean {
  if (own.off > 0) return false
  return Math.max(own.failed, believed(mark.nextAt, now) > 0 ? mark.failed : 0) >= STUCK_AFTER
}
// decide:end

// winpython:start  G15.5: on Windows, which Python the start names. Each name in turn, python then py -3, is
// started once by a fixed line that prints the file of the Python it runs; the first that ends 0 with one absolute
// .exe line is the one started, by that full path. No name is ever started bare: the Microsoft Store's stand-in opens
// the Store only when started with no arguments; with arguments it says Python was not found and ends 9009 (seen
// 2026-12-03), so it is passed over, as is any other answer. A Python installed from the Store prints its own file
// and is kept. None: the band waits for Python and names its question, as on a Mac; asked again only while held, at
// most every 5 minutes. G15.2: the state folder is the collector's, LOCALAPPDATA's own; not set: '' (no folder, so
// nothing is read or started there).
const WIN_NAMES: readonly (readonly string[])[] = [['python'], ['py', '-3']]
const WIN_PROBE: readonly string[] = ['-I', '-c', 'import sys; print(sys.executable)']
const WIN_PROBE_LIMIT_MS = 15000
// Python's install manager (its python, py and python3) installs a runtime by itself when a launch finds none; "0" is
// false to it. Set for the probe alone, over the session's environment: the dashboard never starts an install.
const WIN_PROBE_ENV: Readonly<Record<string, string>> = { PYTHON_MANAGER_AUTOMATIC_INSTALL: '0' }
type ProbeAnswer = { exitCode: number; stdout: string }

function winExe(r: ProbeAnswer | null): string | null {
  if (r === null || r.exitCode !== 0) return null
  const lines = r.stdout.split(/\r?\n/).filter(l => l.trim() !== '')
  if (lines.length !== 1) return null
  const file = (lines[0] ?? '').trim()
  return /^([A-Za-z]:\\|\\\\)/.test(file) && /\.exe$/i.test(file) ? file : null
}

async function winPython($: EngineInterface): Promise<string | null> {
  for (const name of WIN_NAMES) {
    const r = await $.process.run([...name, ...WIN_PROBE], { cwd: $.plugin.root, timeoutMs: WIN_PROBE_LIMIT_MS,
                                                          env: { ...WIN_PROBE_ENV } })
      .catch(() => null) // it could not be started (not on the PATH), or it did not answer in time
    const exe = winExe(r)
    if (exe !== null) return exe
  }
  return null
}

function winFolder(local: string | null): string {
  return local ? `${local.replace(/\\+$/, '')}\\${NAME}` : ''
}
// winpython:end

// macfence:start  G10.17: on a Mac, which python3 the start names, found by file reads alone (nothing is started for
// it). Each read is the engine's $.fs.stat(path, { resolve: true }), and what it answers is the engine's claim (the
// types of 2.1.332): a stat with realPath is there; a rejection ending " failed: ENOENT" is absent; any other
// rejection, and a stat with no realPath (a look the engine refused, or a link that leads nowhere: the same answer),
// is could not be read. The first python3 found in an absolute PATH entry is the one started, by its full path; an
// entry that is not absolute, or whose python3 cannot be read, is passed over. One that lands on Apple's own
// /usr/bin/python3 is started only where the tools read says yes; no python3, or Apple's without the tools (no, or
// could not be read), starts nothing, with no mark and no count, and the read comes again at most every 5 minutes.
// The tools read is three places, any one there is yes (D84): the selected-folder link, the command line tools'
// python3, and Xcode's own python3 (a Mac where Xcode is the selected folder needs no link file, seen 2026-12-04).
const APPLE_PYTHON = '/usr/bin/python3'
const TOOLS_LINK = '/var/db/xcode_select_link'
const TOOLS_PYTHON = '/Library/Developer/CommandLineTools/usr/bin/python3'
const XCODE_PYTHON = '/Applications/Xcode.app/Contents/Developer/usr/bin/python3'
const MAC_READ_AGAIN_S = 300
type Look = { kind: string | null; realPath: string | null; error: string | null }
type Found = { file: string; lands: string }

function pathEntries(path: string | null): string[] {
  return (path ?? '').split(':').filter(e => e.startsWith('/'))
}

function pythonIn(entry: string): string {
  return `${entry.replace(/\/+$/, '')}/python3`
}

function lookWord(l: Look, want: string): string {
  if (l.error !== null) return / failed: ENOENT$/.test(l.error) ? 'absent' : 'unread'
  if (l.realPath === null) return 'unread'
  return l.kind === want ? 'there' : 'absent'
}

function firstPython(entries: string[], looks: Look[]): Found | null {
  for (let i = 0; i < entries.length && i < looks.length; i++) {
    const l = looks[i]
    if (l !== undefined && lookWord(l, 'file') === 'there') return { file: pythonIn(entries[i] ?? ''), lands: l.realPath ?? '' }
  }
  return null
}

function toolsWord(link: Look, clt: Look, xcode: Look): string {
  const w = [lookWord(link, 'dir'), lookWord(clt, 'file'), lookWord(xcode, 'file')]
  return w.includes('there') ? 'yes' : w.includes('unread') ? 'unread' : 'no'
}

function macStart(found: Found | null, tools: string | null): string | null {
  if (found === null) return null
  return found.lands === APPLE_PYTHON && tools !== 'yes' ? null : found.file
}

function readAgain(lastAt: number, now: number): boolean {
  return now - lastAt >= MAC_READ_AGAIN_S || now < lastAt
}

let pyKept: string | null | undefined // the start's first element; undefined: not read yet; null: held
let pyReadAt = -Infinity
let pyFound: Found | null | undefined // the walk's answer, kept while a start is named; walked again only while held
let pyMac: boolean | undefined
let pyWin: boolean | undefined
function look($: EngineInterface, path: string): Promise<Look> {
  return $.fs.stat(path, { resolve: true }).then(
    st => ({ kind: st.kind, realPath: st.realPath ?? null, error: null }),
    no => ({ kind: null, realPath: null, error: String(no?.message ?? no) }))
}

async function pythonHere($: EngineInterface, now: number): Promise<string | null> {
  if (pyKept === null && !readAgain(pyReadAt, now)) return null
  if (pyWin === undefined) pyWin = (await $.session.info()).platform === 'windows'
  if (pyWin) { // G15.5: asked once a session, and again only while held
    if (pyKept === undefined || pyKept === null) { pyReadAt = now; pyKept = await winPython($) }
    return pyKept
  }
  if (pyMac === undefined) pyMac = (await $.session.info()).platform === 'macos'
  if (!pyMac) return (pyKept = 'python3') // Linux: the line as it is
  if (pyFound === undefined || pyKept === null) { // the walk: at the first start, and again only while held
    pyReadAt = now
    const entries = pathEntries((await $.env.get('PATH')) ?? null)
    const looks: Look[] = []
    for (const entry of entries) { // in order, and no further than the first python3 there
      const l = await look($, pythonIn(entry))
      looks.push(l)
      if (lookWord(l, 'file') === 'there') break
    }
    pyFound = firstPython(entries, looks)
  }
  // the tools read comes before EVERY start of Apple's python3: it is never kept from an earlier start
  const tools = pyFound !== null && pyFound.lands === APPLE_PYTHON
    ? toolsWord(await look($, TOOLS_LINK), await look($, TOOLS_PYTHON), await look($, XCODE_PYTHON)) : null
  pyKept = macStart(pyFound, tools)
  if (pyKept === null) pyReadAt = now
  return pyKept
}
// macfence:end

let heldBand = '' // what the band draws now, as text: a look that finds the same writes nothing
let heldPane = '' // and the pane
let started = false // a collector this mod started has not ended yet
let seenHere = false // G13.2: this session has seen the dashboard set up here (a module variable: a load starts it over)
let own: Own = { ...CLEAR }

async function readMark($: EngineInterface, folder: string): Promise<Mark> {
  const m = await readJson($, `${folder}/starts.json`)
  return { failed: count(m?.failed), nextAt: count(m?.next_at) }
}

function start($: EngineInterface, folder: string, rowsAt: number, beside: boolean, first: boolean, exe: string): void {
  started = true
  void $.process.run(collectorLine($, first, exe), { cwd: $.plugin.root, timeoutMs: 60000 })
    .then(r => r.exitCode, () => -1) // rejected: it could not start, or it was ended at its limit
    .then(async ran => exitOf(ran, ran === 0 ? null : await $.fs.exists(collectorFile($)).catch(() => null)))
    .then(async code => {
      seenHere = sawSetUp(seenHere, false, code)
      const step = ended(own, code, code === 0 ? NO_MARK : await readMark($, folder), Date.now() / 1000, rowsAt, beside)
      own = step.own
      if (step.write) await $.fs.write(`${folder}/starts.json`, JSON.stringify({ failed: step.write.failed, next_at: step.write.nextAt }))
    })
    .catch(() => undefined)
    .finally(() => { started = false })
}

// G15.2: a Windows session with no LOCALAPPDATA has no state folder: nothing is read or started, and the band says it
// is not updating, whose question the skill's text answers (the collector's own words then name the cause)
const NO_FOLDER_SHOWN: Shown = { rows: null, said: STUCK_SAID, old: STUCK_SAID, link: '' }

let folderKept: string | null = null // the state folder, worked out once a session: three engine calls fewer a tick
async function tick($: EngineInterface): Promise<void> {
  const folder = folderKept ?? (folderKept = await stateFolder($))
  if (folder === '') { // G15.2: before anything is read or started
    return draw($, NO_FOLDER_SHOWN, (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced), () => NO_FOLDER_SHOWN)
  }
  const rows = await readJson($, `${folder}/views.json`)
  const now = Date.now() / 1000
  const ours = rows !== null && rows.tool === NAME && rows.format === 1 && typeof rows.at === 'number'
  const rowsAt = ours ? rows.at : -1
  const age = ours ? now - rows.at : Infinity
  const want = wanted(age, ours ? rows.version : null)
  const mark = want ? await readMark($, folder) : NO_MARK
  own = looked(own, rowsAt, mark, now)
  seenHere = sawSetUp(seenHere, ours, null)
  const exe = want && !started && due(own, mark, now) ? await pythonHere($, now) : undefined
  if (typeof exe === 'string') start($, folder, rowsAt, ours, !seenHere, exe) // null: held by the Mac's fence (G10.17)
  const stuckNow = stuck(own, mark, now)
  const heldNow = want && pyKept === null
  const placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  const page = await readJson($, `${folder}/page.json`)
  const alive = page !== null && typeof page.key === 'string' && typeof page.port === 'number' &&
    typeof page.alive_at === 'number' && now - page.alive_at <= 3 * PAGE_BEAT_S
  const views = ours && rows.views ? rows.views : null
  // G2.12: beside rows of a known format, whoever wrote them, they are drawn with the usual age words; the newer line
  // only where the format is unknown and a newer version said it holds the folder
  newerNow = !ours && own.newer > 0 ? newerForms(typeof rows?.version === 'string' ? rows.version : '') : null
  // G13.2: taken off, and no rows of this tool read: the band passes (no row, no blank row: seen with the engine)
  const offNow = own.off > 0 && !ours
  const common = {
    said: stuckNow ? STUCK_SAID : heldNow ? MAC_HELD_SAID : offNow ? 'taken off here' : newerNow !== null ? newerNow[0] ?? '' : !ours ? 'no snapshot yet' : rows.views ? '' : 'the rows could not be drawn',
    old: stuckNow ? STUCK_SAID : heldNow ? MAC_HELD_SAID : ours && age > OLD_AFTER_S ? `last read ${settledAge(age)} ago` : '',
    link: alive ? `page: http://127.0.0.1:${page.port}/${page.key}/` : '',
  }
  const windows = limitItems(await sessionWindows($, now), now)
  const nextBand: Shown | null = offNow ? null : { rows: views ? withLimits(views.line as Row[], windows, false) : null, ...common }
  await draw($, nextBand, placed, () => ({ rows: views ? withLimits(views.compact as Row[], windows, true) : null, ...common }))
}

// the one place the band and the pane are written: the pane's rows are made only while it is placed (G10.14)
async function draw($: EngineInterface, nextBand: Shown | null, placed: boolean, paneOf: () => Shown): Promise<void> {
  const textBand = JSON.stringify(nextBand)
  if (textBand !== heldBand) { // G10.10: the same drawing writes no state, so nothing redraws
    heldBand = textBand
    await update($, band, () => nextBand)
  }
  if (placed) {
    const nextPane = paneOf()
    const textPane = JSON.stringify(nextPane)
    if (textPane !== heldPane) {
      heldPane = textPane
      await update($, pane, () => nextPane)
    }
  }
}

// usage:start  G7.7: the session's own windows, free in its plain form (no breakdown: no request is made) but not in
// CPU: asked at most once in 60 s, the last answer kept between, so a look costs a session no call. A countdown is made
// anew in every look from the kept answer. An answer that does not come is no window, never a 0, and never ends the look
const USAGE_EVERY_S = 60
let usageAt = -Infinity
let usageKept: Promise<unknown> | null = null
async function askUsage($: EngineInterface): Promise<unknown> {
  try {
    return (await $.session.usage()).rateLimits
  } catch {
    return []
  }
}
function sessionWindows($: EngineInterface, now: number): Promise<unknown> {
  if (!usageKept || now < usageAt || now - usageAt >= USAGE_EVERY_S) { // a clock moved back asks again
    usageAt = now
    usageKept = askUsage($) // two looks at once share the one ask
  }
  return usageKept
}
// usage:end

// G7.7: the windows drawn: in the band, as items after the first of its row; in the pane, a row of their own after
// its first row (a short screen cuts the last rows off), with the words for none where the engine gave none
function withLimits(rows: Row[], windows: Item[], pane: boolean): Row[] {
  if (pane) return [...rows.slice(0, 1), { head: 'Limits    ', items: windows.length ? windows : NO_WINDOWS, age: false }, ...rows.slice(1)]
  if (!windows.length || !rows.length) return rows
  return [{ ...rows[0]!, items: [...rows[0]!.items.slice(0, 1), ...windows, ...rows[0]!.items.slice(1)] }, ...rows.slice(1)]
}

// D: the pane opens only when the person asks, by this one command; typed again, it closes the pane. The answer is
// one line marked for display only: no model call, no network, no write, nothing started.
async function paneCommand($: EngineInterface): Promise<string> {
  let placed: boolean
  try {
    placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  } catch {
    return 'Machine Dashboard pane: whether it is open could not be read.'
  }
  if (placed) {
    try {
      await $.ui.close({ id: PANE })
    } catch {
      return 'Machine Dashboard pane: it could not be closed.'
    }
    try {
      return (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
        ? 'Machine Dashboard pane: it could not be closed.'
        : `Machine Dashboard pane closed; /${COMMAND} opens it again.`
    } catch {
      return 'Machine Dashboard pane: whether it closed could not be read.'
    }
  }
  try {
    const opened = await $.ui.open({ id: PANE, title: 'Machine Dashboard' })
    return opened.isPlaced ? `Machine Dashboard pane open; /${COMMAND} closes it.`
      : `Machine Dashboard pane could not be placed${opened.reason ? `: ${opened.reason}` : ''}.`
  } catch {
    return 'Machine Dashboard pane: whether it opened could not be read.'
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    void tick($).catch(() => undefined)
    $.clock.every(Math.max(SLOWEST_FIRST_MS, EVERY_MS), async () => { await tick($).catch(() => undefined) })
    void $.command.register({ name: COMMAND, description: 'Open or close the Machine Dashboard pane' })
      .catch(() => undefined)
    return next(e)
  })

  on('command.run', { command: COMMAND }, async $ => ({ text: await paneCommand($), isTextDisplayOnly: true }))
    .catch(() => ({ text: PANE_FAILED, isTextDisplayOnly: true }))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const v = await read($, band)
    if (v === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    // C: the cells the engine gives the band (its column less the five of its [-] mark), less a margin of one
    const width = Math.max(10, typeof e.props?.bodyColumns === 'number' ? e.props.bodyColumns - FIT_MARGIN
      : (e.viewport?.columns ?? 80) - 5 - FIT_MARGIN)
    return (
      <Box flexDirection="column">
        {lines(v, width).map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const v = await read($, pane)
    const { Box, Text } = $.ui.resolve(e)
    const width = Math.max(10, (e.props.bodyColumns ?? PANE_WIDTH) - FIT_MARGIN)
    const shown = v === null ? ['Machine Dashboard', 'reading…'] : lines(v, width)
    return (
      <Box flexDirection="column">
        {shown.map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
      </Box>
    )
  })
}
