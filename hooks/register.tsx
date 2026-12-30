// G10: the dashboard under the terminal. A band above the prompt and a docked pane, both drawn from
// the rows the skill's collector made, on the mod's own timer, with no turn and no model call. The mod is THIN: it
// reads three small files of the skill's state folder (the rows, page.json, the mark of failed starts) and draws
// (G10.6, G10.13); when the rows are older than the interval it starts the skill's own collector by one fixed line
// and never waits for it (G10.2): the run's own end draws its rows (G10.14); after a failed start it waits longer
// (G10.15). It calls no model (G10.3), no network (G10.4), and writes one file, that mark, only beside rows the
// collector wrote (G10.5). One timer of 30 s looks at the band, and at the pane while it is placed; each is redrawn
// only when its own text changes (G10.10, G10.14). tests/test_mod.py reads this source, tests/test_looks.py runs it.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Cap, CapRows, Context, Item, Limits, Row, Seg, Share, Shown, Token, Win, Windowed } from '../types'

const NAME = 'windstorm-machine-dashboard'
const band = atom({ plugin: 'windstorm-machine-dashboard', key: 'band' } as const, null)
const pane = atom({ plugin: 'windstorm-machine-dashboard', key: 'pane' } as const, null)
const PANE = NAME
const EVERY_MS = 30000 // one look every 30 s, at the band and at a placed pane
const BUSY_LOOK_MS = 1000 // after a start that found another run at work: one more look, this much later
const INTERVAL_S = 5 // as the collector's own: rows younger than this are fresh
// the rows are said old at the third look with no newer rows. Rows read just after a look are some seconds younger than
// three looks then, so the mark is 85 s and the words are there by the time the values are 90 s old
const OLD_AFTER_S = 3 * (EVERY_MS / 1000) - INTERVAL_S
const RETRY_FIRST_S = 5 // G10.15: after a failed start the next waits 5 s times 2 for each failure in a row,
const RETRY_MOST_S = 300 // never more than 5 minutes
const REFUSED_EXIT = 3 // as the collector's own: it refused the state folder, so nothing is written there
const BUSY_EXIT = 4 // as the collector's own: another run holds the lock
const NEWER_EXIT = 6 // as the collector's own: a newer version of the tool is at work in the folder (G2.12)
const OFF_EXIT = 5 // as the collector's own: collect --if-made found no state folder, so it was taken off (G13.2)
const VERSION = '0.2.0' // the tool's own version, as scripts/dashboard.py says it (a test holds the two the same)
const STUCK_AFTER = 3 // and after three failed starts in a row the band says it is not updating
const STUCK_SAID = 'not updating: ask here "why is the machine dashboard not updating?"' // the skill's text answers it
// shorter whole forms, for a band too narrow for the whole words: the question whole, then the words alone
const STUCK_FORMS = [STUCK_SAID, 'not updating: ask "why is the machine dashboard not updating?"', 'not updating: ask "why is the dashboard not updating?"', 'not updating']
// G10.26 (row D153): rows whose time is more than this ahead of the clock (a clock moved forward, a run, the clock put
// back) are read again at once and said so, never drawn as current; within it they are as fresh rows
const AHEAD_S = INTERVAL_S
const AHEAD_SAID = 'read at a time ahead of the clock here'
const AHEAD_FORMS = [AHEAD_SAID, 'ahead of the clock here', 'ahead of the clock']
// G10.17: on a Mac whose first python3 cannot be started here, the band names a question the skill's text answers
const MAC_HELD_SAID = 'waiting for Python: ask here "why is the machine dashboard waiting for Python?"'
const MAC_HELD_FORMS = [MAC_HELD_SAID, 'waiting for Python: ask "why is the machine dashboard waiting for Python?"', 'waiting for Python: ask "why waiting for Python?"', 'waiting for Python']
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
    if (run.length === 1) out.push(...run)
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
      head = m[1] ?? ''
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

// pack:start  G10.19: under the terminal, every value of the full size, packed across the width: each panel's head with
// its first item, then its items one after another, a new row only where the width ends; an item wider than the
// width goes on over more rows by its words. Nothing is dropped for width. A share has a bar of 10 cells; a share or a
// heat has its colour: ours for a share (green under 70%, yellow from 70%, red from 90%), a heat's by its band.
const BAR_CELLS = 10
const PCT_BANDS = [70, 90] // ours, as the collector's OUR_PCT_BANDS (a test holds the two and the plan the same)
const GAP = '   ' // between two panels on one row
const LEGEND = 'bars: our bands, yellow from 70%, red from 90%' // G8.7: whose bands, said once in the first row

function cellsOf(text: string): number { // a wide character counts two, as the collector's cells()
  let n = 0
  for (const ch of text) {
    const c = ch.codePointAt(0) ?? 0
    n += (c >= 0x1100 && c <= 0x115f) || (c >= 0x2e80 && c <= 0xa4cf) || (c >= 0xac00 && c <= 0xd7a3) ||
      (c >= 0xf900 && c <= 0xfaff) || (c >= 0xfe30 && c <= 0xfe4f) || (c >= 0xff00 && c <= 0xff60) ||
      (c >= 0xffe0 && c <= 0xffe6) || (c >= 0x1f300 && c <= 0x1faff) || (c >= 0x20000 && c <= 0x3fffd) ? 2 : 1
  }
  return n
}

function pctColour(p: number): string {
  return p >= (PCT_BANDS[1] ?? 90) ? 'red' : p >= (PCT_BANDS[0] ?? 70) ? 'yellow' : 'green'
}

function bar(p: number): string {
  const n = Math.max(0, Math.min(BAR_CELLS, Math.round(p / 10)))
  return '█'.repeat(n) + '░'.repeat(BAR_CELLS - n)
}

function seg(text: string, colour: string | null = null, bold = false): Seg {
  return { text, cells: cellsOf(text), colour, bold }
}

function itemSegs(item: Item, mark: Share | null | undefined): Seg[] {
  const colour = mark && typeof mark[1] === 'string' ? mark[1] : null
  const share = mark && typeof mark[0] === 'number' && Number.isFinite(mark[0]) ? mark[0] : null
  const out: Seg[] = share === null ? [] : [seg(bar(share) + ' ', colour)]
  out.push({ text: item[0], cells: item[1], colour, bold: false })
  return out
}

const ROW_SEP = ' │ ' // between two rows of one panel on one row

function token(segs: Seg[], sep: string): Token {
  return { segs, cells: segs.reduce((n, x) => n + x.cells, 0), sep }
}

// G10.12 (row D143): the page's link whole, or, where no row holds it (a pane or a band beside the chat), whole words
// that say where it is; never a part of it, and never nothing while the page is on
const LINK_ELSEWHERE = ['page: on; its link is in the terminal you started it in', 'page: on; its link is where you started it', 'page: on']
function linkFor(link: string, width: number): string {
  return [link, ...LINK_ELSEWHERE].find(f => f.length <= width) ?? 'page: on'
}

// the rows as tokens. A row of the full size is one token where it fits the width, so a program's figures stay
// together; a row wider than that gives one token an item. A head is never left alone at a row's end: it goes with
// its panel's first item. `note` (the cut, said) comes second in the first row; the legend and `tail` (the age or
// the band's own words) last in it.
function tokens(rows: Row[], width: number, tail: string, note: string, link: string): Token[] {
  const out: Token[] = []
  const shares = rows.some(x => (x.marks ?? []).some(m => m && typeof m[0] === 'number'))
  rows.forEach((r, ri) => {
    const its = r.items.map((it, k) => itemSegs(it, r.marks?.[k])).filter((_, k) => (r.items[k]?.[0] ?? '') !== '')
    if (ri === 0 && note) its.splice(Math.min(1, its.length), 0, [seg(note)])
    if (r.more) its.push([seg(`+${r.more} more`)])
    if (ri === 0 && shares) its.push([seg(LEGEND)])
    if (r.age && tail) its.push([seg(tail)])
    const head = r.head.trim()
    const lead = head ? [seg(head, null, true), seg(' ')] : []
    const first = ri === 0 || head !== '' ? GAP : ROW_SEP
    const whole: Seg[] = [...lead]
    its.forEach((x, k) => { if (k) whole.push(seg(SEP)); whole.push(...x) })
    const all = token(whole, first)
    if (ri !== 0 && all.cells <= width) { out.push(all); return }
    its.forEach((x, k) => out.push(token(k === 0 ? [...lead, ...x] : x, k === 0 ? first : SEP)))
    if (!its.length && head) out.push(token(lead.slice(0, 1), first))
    if (ri === 0 && link) out.push(token([seg(linkFor(link, width))], ALONE))
  })
  return out
}

// a token wider than the width, over rows by its words; a word wider than the width is cut into widths
function split(t: Token, width: number): Seg[][] {
  const words: Seg[] = []
  for (const x of t.segs) {
    x.text.split(' ').forEach((w, i, all) => {
      if (w) words.push({ ...x, text: w, cells: cellsOf(w) })
      if (i < all.length - 1) words.push({ ...x, text: ' ', cells: 1 })
    })
  }
  const rows: Seg[][] = []
  let row: Seg[] = [], used = 0
  for (let w of words) {
    if (w.text === ' ' && used === 0) continue
    while (w.cells > width) { // a word no row holds: cut into widths, never dropped
      if (row.length) { rows.push(row); row = []; used = 0 }
      let cut = '', n = 0
      for (const ch of w.text) { const c = cellsOf(ch); if (n + c > width) break; cut += ch; n += c }
      rows.push([{ ...w, text: cut, cells: n }])
      w = { ...w, text: w.text.slice(cut.length), cells: w.cells - n }
    }
    if (used + w.cells > width) { rows.push(row); row = []; used = 0; if (w.text === ' ') continue }
    row.push(w); used += w.cells
  }
  if (row.length) rows.push(row)
  return rows
}

// the page's link (G10.12, row D137) has a row of its own right under the first row's, where the least cut leaves the
// first row and a higher band shows both: as the last row it stood below every default band, where nobody saw it
const ALONE = '\n'
function pack(rows: Row[], width: number, tail: string, note: string, link: string = ''): Seg[][] {
  const out: Seg[][] = []
  let row: Seg[] = [], used = 0
  for (const t of tokens(rows, width, tail, note, link)) {
    if (t.sep === ALONE) {
      if (row.length) out.push(row)
      out.push([...t.segs])
      row = []; used = 0
      continue
    }
    if (row.length && used + t.sep.length + t.cells > width) { out.push(row); row = []; used = 0 }
    if (!row.length && t.cells > width) {
      const parts = split(t, width)
      out.push(...parts.slice(0, -1))
      row = parts[parts.length - 1] ?? []
      used = row.reduce((n, x) => n + x.cells, 0)
      continue
    }
    if (row.length) { row.push(seg(t.sep)); used += t.sep.length }
    row.push(...t.segs)
    used += t.cells
  }
  if (row.length) out.push(row)
  return out.map(r => joined(r))
}

// pieces of one style joined, so a row is a few runs; the row's end has no space
function joined(r: Seg[]): Seg[] {
  const m: Seg[] = []
  for (const x of r) {
    const last = m[m.length - 1]
    if (last && last.colour === x.colour && last.bold === x.bold) m[m.length - 1] = { ...last, text: last.text + x.text, cells: last.cells + x.cells }
    else m.push({ ...x })
  }
  const end = m[m.length - 1]
  if (end) m[m.length - 1] = { ...end, text: end.text.trimEnd(), cells: cellsOf(end.text.trimEnd()) }
  return m
}

// the longest of the whole forms that fits (G10.15's words arrive whole or in a shorter whole form)
function tailFor(said: string[], width: number): string {
  return said.find(f => cellsOf(f) <= width) ?? said[said.length - 1] ?? ''
}

// G10.19, the cut said: where the rows are more than the engine gives (fullscreen's slot), the first row says how many
// are below and how to read them; the engine's own window and its "n more" row reach every one of them
function packed(rows: Row[], width: number, tail: string, maxRows: number | null, link: string = ''): Seg[][] {
  let note = ''
  let out = pack(rows, width, tail, note, link)
  for (let k = 0; k < 4 && maxRows !== null && out.length > maxRows; k++) {
    const next = `${out.length - Math.max(1, maxRows - 1)} more rows below: focus the band to read them (ctrl+x tab)`
    if (next === note) break
    note = next
    out = pack(rows, width, tail, note, link)
  }
  return out
}
// withlimits:start
// G7.7, G10.19: the windows and the context drawn: in the band, as items after the first of its first row; in the pane,
// a row of their own after its first row, with the words for none where the engine gave no window (in the band in
// short words: G7.8, row D154)
function withLimits(rows: Row[], lim: Limits, pane: boolean): Row[] {
  const none = lim.items.length === 1 // the context item alone: the engine gave no window
  if (pane) {
    const items = none ? [...NO_WINDOWS, ...lim.items] : lim.items
    const marks = none ? [null, ...lim.marks] : lim.marks
    return [...rows.slice(0, 1), { head: 'Limits    ', items, age: false, marks }, ...rows.slice(1)]
  }
  const first = rows[0]
  if (!first) return rows
  const marks = first.marks ?? first.items.map(() => null)
  const items = none ? [...NO_WINDOWS_BAND, ...lim.items] : lim.items
  const its = none ? [null, ...lim.marks] : lim.marks
  return [{ ...first, items: [...first.items.slice(0, 1), ...items, ...first.items.slice(1)],
    marks: [...marks.slice(0, 1), ...its, ...marks.slice(1)] }, ...rows.slice(1)]
}
// withlimits:end
// G10.19: each window's share and its colour in our bands, one for each item limitItems makes, in its order; none for a
// window that has reset (row D202)
function limitMarks(raw: unknown, nowS: number): (Share | null)[] {
  const out: (Share | null)[] = []
  for (const w of Array.isArray(raw) ? raw : []) {
    if (!w || typeof w.kind !== 'string' || typeof w.percentUsed !== 'number' || !Number.isFinite(w.percentUsed)) continue
    out.push(hasReset(w.resetsAt, nowS) ? null : [w.percentUsed, pctColour(w.percentUsed)])
  }
  return out
}

// G10.19: the live context, beside the week: the share Claude Code's own /context gives (compactShare). Where only the
// share of the model's whole window is known the words say so, with no bar and no colour: Claude Code can compact long
// before that window is full, so our bands would stay green to the end. Where it gave no figure, the words say so
const CONTEXT_UNREAD = 'context not read yet: Claude Code gave no figure'
function contextItem(raw: any): Context {
  if (!raw || !Number.isFinite(raw.share)) { // Number.isFinite: no string and no null passes
    const said = raw && Number.isFinite(raw.percent) ? `context ${Math.round(raw.percent)}% of the model's window` : CONTEXT_UNREAD
    return { item: [said, said.length], mark: null }
  }
  const p = Math.round(raw.share)
  const text = `context ${p}% used`
  return { item: [text, text.length], mark: [p, pctColour(p)] }
}

// G10.20: the band's height (the maintainer's rulings of 2026-12-05 and 2026-12-06 on D96). By default half the
// terminal's rows, so the band's first row and the conversation stay on screen (row D98: on the main screen the engine
// lets the band take the whole height, and with every row the prompt pushed the first rows above the screen's top).
// Past the cut every row is still drawn, in a window of the band's own: its first row says which rows show, of how
// many, and holds two Buttons, "n: next rows" and "p: previous rows", whose hotkeys the engine arms while the band
// holds the focus (ctrl+x tab, or a click). The engine scrolls no tree that fits it, so the band moves its own window
// (row D97). The person sets "band_rows" in the dashboard's config.json: "half" (the default), a number of rows, or
// "all" (no cap of ours: the engine's own window, G10.19). Never less than 2 rows, never more than the engine gives.
const CAP_KEY = 'band_rows'
const CAP_MOST = 1000
const CAP_BAD = `"${CAP_KEY}" in config.json not understood: half the terminal used`
const HALF: Cap = { rows: 'half', bad: false }
function capOf(text: string | null): Cap { // null: no config.json, so the default
  if (text === null) return HALF
  let c: any = null
  try { c = JSON.parse(text) } catch { return { rows: 'half', bad: true } }
  if (c === null || typeof c !== 'object' || Array.isArray(c)) return { rows: 'half', bad: true }
  if (!Object.prototype.hasOwnProperty.call(c, CAP_KEY)) return HALF
  const v = c[CAP_KEY]
  if (v === 'half' || v === 'all') return { rows: v, bad: false }
  if (typeof v === 'number' && Number.isInteger(v) && v >= 1 && v <= CAP_MOST) return { rows: v, bad: false }
  return { rows: 'half', bad: true }
}
// G1.9 (row D150): a config.json the engine could not read is said with the engine's own code, never taken for none.
// Only a refusal whose code is exactly ENOENT is "no config.json"; any other code, or a wording not known (a later
// Claude Code may say it otherwise), is could not be read. Seen on Claude Code 2.1.341, steered, not signed in:
// $.fs.exists answered false for a folder it may not enter and for a loop of links; $.fs.read refused with EACCES or
// ELOOP, and with ENOENT where nothing was there.
function capOfRefusal(no: any): Cap {
  const code = (typeof no?.code === 'string' && no.code) || / failed: ([A-Z][A-Z0-9_]*)$/.exec(String(no?.message ?? ''))?.[1]
  if (code === 'ENOENT') return HALF
  return { rows: 'half', bad: true, unread: code || 'unknown error' }
}
function capSaid(cap: Cap): string {
  if (cap.unread) return `config.json could not be read (${cap.unread}): half the terminal used`
  return cap.bad ? CAP_BAD : ''
}
// `under`: the rows drawn below the prompt (G10.18), which stand in the default half too
function capLimit(cap: CapRows, termRows: number, maxRows: number, under: number = 0): number | null { // null: no cap of ours
  if (cap === 'all') return null
  const want = cap === 'half' ? Math.floor(termRows / 2) - under : cap
  return Math.max(2, Math.min(want, maxRows))
}
// the first row under a cut: which rows show, of how many, the keys, and the two Buttons that move the window
const NEXT_ROWS: Seg = { ...seg('n: next rows'), press: 1 }
const PREVIOUS_ROWS: Seg = { ...seg('p: previous rows'), press: -1 }
const KEYS_CELLS = NEXT_ROWS.cells + 1 + PREVIOUS_ROWS.cells
function cutRow(first: number, last: number, total: number, width: number): Seg[] {
  const said = tailFor([`rows ${first}-${last} of ${total} · ctrl+x tab, then `, `rows ${first}-${last} of ${total}: `],
    width - KEYS_CELLS)
  return [seg(said), NEXT_ROWS, seg(' '), PREVIOUS_ROWS]
}
// the rows under the cut: the first row says the cut, the rest a window over every row from where it stands
function windowed(content: Seg[][], limit: number, offset: number, width: number): Windowed {
  if (content.length <= limit) return { rows: content, win: { offset: 0, total: content.length, body: 0 } }
  const body = limit - 1
  const off = Math.max(0, Math.min(offset, content.length - body))
  return { rows: [cutRow(off + 1, off + body, content.length, width), ...content.slice(off, off + body)],
    win: { offset: off, total: content.length, body } }
}
// n (1) and p (-1): the window a page on or back, stopped at the ends; null where it does not move
function bandPage(win: Win, dir: number): Win | null {
  if (!win.body) return null
  const to = Math.max(0, Math.min(win.offset + dir * win.body, win.total - win.body))
  return to === win.offset ? null : { ...win, offset: to }
}

// G10.24, G10.18 (rows D90, D71): one short line for each panel, as the collector made them, below the prompt and first
// in a pane too short for every row. A line gives up its last items to the width and counts them; no panel is left out:
// where Claude Code leaves fewer rows than there are panels, the last rows hold two or more, each with its share.
const UNDER_MOST = 5 // Claude Code's own limit for the place below the prompt
const SHORT_MORE = ['+{n} more', '+{n}']
const SHORT_HEAD = 10 // a head's columns, as in the terminal view
// the session's windows, and its context where a figure was given, stand first in the Fuel and money line, with their
// colours and no bar; nothing given adds nothing (no line there says nothing)
function withShortLimits(rows: Row[], lim: Limits): Row[] {
  const items: Item[] = []
  const colours: Share[] = []
  lim.items.forEach((it, k) => {
    if (it[0] === CONTEXT_UNREAD) return
    items.push(it)
    colours.push([null, lim.marks[k]?.[1] ?? null])
  })
  if (!rows.length || !items.length) return rows
  const at = rows.findIndex(r => r.head.trim() === 'Fuel')
  if (at < 0) return [...rows, { head: 'Fuel      ', items, age: false, marks: colours }]
  return rows.map((r, k) => k !== at ? r
    : { ...r, items: [...items, ...r.items], marks: [...colours, ...(r.marks ?? r.items.map(() => null))] })
}
function shortLine(r: Row, width: number, tail: string, pad: number): Seg[] {
  const its = r.items.map((it, k) => itemSegs(it, r.marks?.[k])).filter((_, k) => (r.items[k]?.[0] ?? '') !== '')
  const head = r.head.trim()
  const lead = head ? [seg(head, null, true), seg(' '.repeat(Math.max(1, pad - head.length)))] : []
  for (const end of tail ? [tail, ''] : ['']) {
    for (let k = its.length; k > 0; k--) {
      const left = its.length - k + (r.more ?? 0)
      for (const more of left ? SHORT_MORE.map(m => m.replace('{n}', String(left))) : ['']) {
        const row = [...lead]
        const parts = [...its.slice(0, k), ...[more, end].filter(x => x !== '').map(x => [seg(x)])]
        parts.forEach((x, i) => { if (i) row.push(seg(SEP)); row.push(...x) })
        if (row.reduce((n, x) => n + x.cells, 0) <= width) return joined(row)
      }
    }
  }
  return [seg(wordsFit(`${head} +${its.length + (r.more ?? 0)}`, width), null, true)] // too narrow for one figure
}
function shortLines(rows: Row[], room: number, width: number, tail: string): Seg[][] {
  const out: Seg[][] = []
  for (let at = 0, left = room; at < rows.length && left > 0; left--) {
    const n = Math.max(1, Math.floor((rows.length - at) / left)) // the first rows hold one panel, the last ones the rest
    const share = Math.floor((width - (n - 1) * GAP.length) / n)
    const row: Seg[] = []
    rows.slice(at, at + n).forEach((r, k) => {
      if (k) row.push(seg(GAP))
      row.push(...shortLine(r, share, r.age ? tail : '', n > 1 ? 0 : SHORT_HEAD))
    })
    out.push(joined(row))
    at += n
  }
  return out
}
// the rows of what stands at the place already, as next(e) answered it: the engine's own drawing shows the command's
// text; another plugin's own tree is counted by its boxes and lines, and there the engine may give no text at all
function treeRows(n: any, text: any, width: number): number {
  const linesOf = (t: any): number => typeof t === 'string' && t !== '' ? t.split('\n').length : 0
  if (typeof n === 'string') return linesOf(n)
  if (n === null || typeof n !== 'object') return 0
  if (n.type === 'engine') return linesOf(text)
  const p = n.props ?? {}
  if (p.display === 'none') return 0
  const kids = Array.isArray(n.children) ? n.children : []
  if (n.type === 'Text') {
    const words = (x: any): string => typeof x === 'string' ? x : (Array.isArray(x?.children) ? x.children : []).map(words).join('')
    const said = words(n)
    if (said === '') return 0
    if (String(p.wrap ?? '').startsWith('truncate')) return linesOf(said)
    return said.split('\n').reduce((k, l) => k + Math.max(1, Math.ceil(cellsOf(l) / width)), 0)
  }
  if (n.type !== 'Box') return 1
  const rows = kids.map((k: any) => treeRows(k, text, width))
  const inside = p.flexDirection === 'column' ? rows.reduce((a: number, b: number) => a + b, 0) : Math.max(0, ...rows)
  const side = (name: string, end: string): number => Number(p[name + end] ?? p[name + 'Y'] ?? p[name] ?? 0) || 0
  const around = side('padding', 'Top') + side('padding', 'Bottom') + (p.borderStyle ? 2 : 0)
  return (typeof p.height === 'number' ? p.height : inside + around) + side('margin', 'Top') + side('margin', 'Bottom')
}
// the rows left below the prompt: the engine's limit less the rows already there, which are kept
function underRoom(theirs: number, maxRows: number): number {
  return Math.max(0, Math.min(UNDER_MOST, maxRows) - theirs)
}
// and never more than the band leaves of half the terminal: the conversation comes first. A band of the default height
// makes room down to two rows; one of the person's own height does not, so the rows below take what it leaves, or none.
// bandRows: the rows the band drew last, null before its first drawing; termRows null: the height is not known
function underHalf(cap: CapRows, termRows: number | null, bandRows: number | null): number {
  if (termRows === null) return UNDER_MOST
  const half = Math.floor(termRows / 2)
  const its = cap === 'half' ? 2 : bandRows ?? (cap === 'all' ? half : cap)
  return Math.max(0, half - its)
}
// the rows the band leaves for the place below the prompt: every line there is, as far as the room last seen there goes
// (never what was last drawn there: before the first reading that is nothing); before any drawing there, every line
// there is, for two whole looks, and then none: a Claude Code or a screen may never draw that place
const UNDER_LOOKS = 2
function underTakes(roomThere: number | null, looksDone: number, linesThere: number): number {
  return Math.min(roomThere ?? (looksDone >= UNDER_LOOKS ? 0 : UNDER_MOST), linesThere)
}
// pack:end

// limits:start  G7.7: the limit windows this session reports, as items, with no engine call in it, so a test runs it
// as it is. Only a window the engine gave, with a number, is an item; one it did not give is never a 0.
type Window = { kind: string; percentUsed: number; resetsAt?: string }
const WINDOW_NAMES: Record<string, string> = { five_hour: '5-hour', seven_day: 'week' }

// the time to a reset in settled steps (5 minutes from an hour up, 1 minute below), so a row's text changes seldom
// G10.23 (row D158): a moment as this machine's clock shows it, the collector's clock_words by hand (no locale): "3:17 PM"
// today, "Tue 3:17 PM" within the last six days, "Dec 2" before that, with ", 2025" in another year. The clock's offset
// (minutes east of UTC at that moment) is the engine's own Date unless one is handed in, so no time zone is read here
const WEEKDAY_WORDS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const MONTH_WORDS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
function localOffset(s: number): number {
  return -new Date(s * 1000).getTimezoneOffset()
}

function clockWords(t: number, now: number, offsetAt = localOffset): string {
  const lt = new Date((t + offsetAt(t) * 60) * 1000), ln = new Date((now + offsetAt(now) * 60) * 1000)
  const hour = lt.getUTCHours()
  const hm = `${hour % 12 || 12}:${String(lt.getUTCMinutes()).padStart(2, '0')} ${hour < 12 ? 'AM' : 'PM'}`
  const year = lt.getUTCFullYear()
  if (year === ln.getUTCFullYear() && lt.getUTCMonth() === ln.getUTCMonth() && lt.getUTCDate() === ln.getUTCDate()) return hm
  if (now - t > 0 && now - t < 6 * 86400) return `${WEEKDAY_WORDS[(lt.getUTCDay() + 6) % 7]} ${hm}`
  const day = `${MONTH_WORDS[lt.getUTCMonth()]} ${lt.getUTCDate()}`
  return year === ln.getUTCFullYear() ? day : `${day}, ${year}`
}

// row D202: true once the window's reset is past; a window that carries no time for it keeps its figure, for the engine
// does not say how old a reading is
function hasReset(iso: unknown, nowS: number): boolean {
  const at = typeof iso === 'string' ? Date.parse(iso) / 1000 : NaN
  return Number.isFinite(at) && at <= nowS
}

function untilReset(iso: unknown, nowS: number, offsetAt = localOffset): string {
  const at = typeof iso === 'string' ? Date.parse(iso) / 1000 : NaN
  if (!Number.isFinite(at)) return ''
  const s = at - nowS
  if (s <= 0) { // D158: the window reset at a time already gone: said as that clock time, never "resets now"
    const words = clockWords(at, nowS, offsetAt)
    return 'reset ' + (/^[0-9]/.test(words) ? `at ${words}` : words)
  }
  let m = Math.ceil(s / 60)
  if (m >= 60) m = Math.ceil(m / 5) * 5
  const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), min = m % 60
  return 'resets in ' + (d ? `${d}d ${h}h` : h ? (min ? `${h}h ${min}m` : `${h}h`) : `${m} min`)
}

function limitItems(raw: unknown, nowS: number, offsetAt = localOffset): Item[] {
  const out: Item[] = []
  for (const w of Array.isArray(raw) ? raw : []) {
    if (!w || typeof w.kind !== 'string' || typeof w.percentUsed !== 'number' || !Number.isFinite(w.percentUsed)) continue
    const name = WINDOW_NAMES[w.kind] ?? (/^[a-z0-9_ -]{1,24}$/i.test(w.kind) ? w.kind : 'a limit window')
    const used = Math.round(w.percentUsed * 10) / 10
    const until = untilReset(w.resetsAt, nowS, offsetAt)
    // a window that has reset: the percent was the ended window's, so it is not drawn (row D202)
    const text = hasReset(w.resetsAt, nowS) ? `${name} ${until}, not read since` : `${name} ${used}% used` + (until ? `, ${until}` : '')
    out.push([text, text.length])
  }
  return out
}
// what the pane's Limits row says when the engine gave none: the words, and nothing is drawn as 0
// and why (row D203), in the engine's own terms: its list is empty off a subscription or before the first reading
const NO_WINDOWS: Item[] = [['No limit window given. Claude Code gives them on a subscription plan, after its first answer.', 93]]
// G7.8 (row D154): the band's short form of the same words, where the windows would stand
const NO_WINDOWS_BAND: Item[] = [['limits: none given this session', 31]]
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

// beside:start  G2.12 (row D128): a session started before an update keeps the version it started with, and draws the
// newer one's rows. After a day of that it says so, in the newer line's own words, where its age would stand.
const BESIDE_S = 86400
let newerSince = 0 // when rows a newer version wrote were first read here; its own rows, written while no newer one is at work, do not put it back
function newerRows(version: unknown): boolean {
  const theirs = versionParts(version), mine = versionParts(VERSION)
  return theirs !== null && mine !== null && compareVersions(theirs, mine) > 0
}
// beside:end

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
  if (said === AHEAD_SAID) return AHEAD_FORMS
  if (said === MAC_HELD_SAID) return MAC_HELD_FORMS
  return newerNow !== null && said === newerNow[0] ? newerNow : [said]
}

function lines(v: Shown, width: number): string[] {
  if (v.rows === null) return [fitNamed(['Machine Dashboard', 17], width, forms(v.said))]
  const fitted = v.rows.map(r => fitWhole(r.head, r.items, width, r.age ? forms(v.old) : [''], r.more ?? 0))
    .filter(l => l.trim() !== '')
  const out = mergeDropped(fitted, width)
  if (v.link) out.push(linkFor(v.link, width))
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
  if (age > INTERVAL_S || age < -AHEAD_S) return true // G10.26: rows from ahead of the clock are read again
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
let drewHere = false // this load has drawn once: its first look draws at once, whatever it starts
let seenHere = false // G13.2: this session has seen the dashboard set up here (a module variable: a load starts it over)
let own: Own = { ...CLEAR }

async function readMark($: EngineInterface, folder: string): Promise<Mark> {
  const m = await readJson($, `${folder}/starts.json`)
  return { failed: count(m?.failed), nextAt: count(m?.next_at) }
}

function start($: EngineInterface, folder: string, rowsAt: number, beside: boolean, first: boolean, exe: string): void {
  started = true
  let answer = -1
  void $.process.run(collectorLine($, first, exe), { cwd: $.plugin.root, timeoutMs: 60000 })
    .then(r => r.exitCode, () => -1) // rejected: it could not start, or it was ended at its limit
    .then(async ran => exitOf(ran, ran === 0 ? null : await $.fs.exists(collectorFile($)).catch(() => null)))
    .then(async code => {
      answer = code
      seenHere = sawSetUp(seenHere, false, code)
      const step = ended(own, code, code === 0 ? NO_MARK : await readMark($, folder), Date.now() / 1000, rowsAt, beside)
      own = step.own
      if (step.write) await $.fs.write(`${folder}/starts.json`, JSON.stringify({ failed: step.write.failed, next_at: step.write.nextAt }))
    })
    .catch(() => undefined)
    .finally(() => { started = false; lookAfter($, answer) })
}

// G10.14: the look that started a run ends here, when the run has ended, whatever its answer: it reads what is there now
// and draws it once. Where another run was at work, its rows are a moment away: one more look, a second later, and no other.
function lookAfter($: EngineInterface, code: number): void {
  if (code === BUSY_EXIT) void $.clock.after(BUSY_LOOK_MS, () => tick($, true).catch(missed))
  else void tick($, true).catch(missed)
}

// G15.2: a Windows session with no LOCALAPPDATA has no state folder: nothing is read or started, and the band says it
// is not updating, whose question the skill's text answers (the collector's own words then name the cause)
const NO_FOLDER_SHOWN: Shown = { rows: null, said: STUCK_SAID, old: STUCK_SAID, link: '' }

let folderKept: string | null = null // the state folder, worked out once a session: three engine calls fewer a tick
// G10.20: the person's "band_rows", read at every look so a change shows within one; no config.json is the default,
// and one there that cannot be read is said, never taken for none
async function readCap($: EngineInterface, folder: string): Promise<Cap> {
  const path = `${folder}/config.json`
  let text: string
  try {
    text = await $.fs.read(path)  // read, never asked first whether it is there: that answer is false for what it may not read
  } catch (no) {
    return capOfRefusal(no)
  }
  return capOf(text)
}
// one look. `after`: the end of a look whose own run has ended: it starts nothing and counts nothing (G10.15)
async function tick($: EngineInterface, after: boolean = false): Promise<void> {
  const folder = folderKept ?? (folderKept = await stateFolder($))
  if (folder === '') { // G15.2: before anything is read or started
    return draw($, NO_FOLDER_SHOWN, (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced), () => NO_FOLDER_SHOWN)
  }
  const rows = await readJson($, `${folder}/views.json`)
  const now = Date.now() / 1000
  const ours = rows !== null && rows.tool === NAME && rows.format === 1 && typeof rows.at === 'number'
  // G2.14: there and not read (or not this tool's rows) is never said as not there; a refusal to answer is no absence
  const there = !ours && (rows !== null || await $.fs.exists(`${folder}/views.json`).catch(() => true))
  const rowsAt = ours ? rows.at : -1
  const age = ours ? now - rows.at : Infinity
  const want = wanted(age, ours ? rows.version : null)
  const mark = want ? await readMark($, folder) : NO_MARK
  if (!after) own = looked(own, rowsAt, mark, now)
  seenHere = sawSetUp(seenHere, ours, null)
  const exe = !after && want && !started && due(own, mark, now) ? await pythonHere($, now) : undefined
  if (typeof exe === 'string') { // null: held by the Mac's fence (G10.17)
    start($, folder, rowsAt, ours, !seenHere, exe)
    if (drewHere) return // what stands stays until that run ends (lookAfter), or the next look comes
  }
  const stuckNow = stuck(own, mark, now)
  const heldNow = want && pyKept === null
  const placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  const page = await readJson($, `${folder}/page.json`)
  const alive = page !== null && typeof page.key === 'string' && typeof page.port === 'number' &&
    typeof page.alive_at === 'number' && now - page.alive_at <= 3 * PAGE_BEAT_S
  const views = !ours || !rows.views ? null
    : stuckNow || heldNow ? { ...rows.views, full: withMoment(rows.views.full, rows.at_said) } : rows.views // D130
  // G2.12: beside rows of a known format, whoever wrote them, they are drawn with the usual age words; the newer line
  // only where the format is unknown and a newer version said it holds the folder, or beside the rows after a day (D128)
  const beside = ours && newerRows(rows.version)
  if (beside && newerSince === 0) newerSince = now
  const late = beside && now - newerSince >= BESIDE_S
  newerNow = !ours && own.newer > 0 ? newerForms(typeof rows?.version === 'string' ? rows.version : '') : late ? newerForms(rows.version) : null
  // G13.2: taken off, and no rows of this tool read: the band passes (no row, no blank row: seen with the engine)
  const offNow = own.off > 0 && !ours
  const common = {
    said: stuckNow ? STUCK_SAID : heldNow ? MAC_HELD_SAID : offNow ? 'taken off here' : !ours && newerNow !== null ? newerNow[0] ?? '' : there ? 'the snapshot could not be read' : !ours ? 'no snapshot yet' : rows.views ? '' : 'the rows could not be drawn',
    old: stuckNow ? STUCK_SAID : heldNow ? MAC_HELD_SAID : ours && age < -AHEAD_S ? AHEAD_SAID : ours && age > OLD_AFTER_S ? lastRead(age) : late && newerNow !== null ? newerNow[0] ?? '' : '',
    link: alive ? `page: http://127.0.0.1:${page.port}/${page.key}/` : '',
  }
  const usage: any = await sessionWindows($, now)
  const windows = limitItems(usage?.rateLimits, now)
  const ctx = contextItem(usage?.contextShare)
  const cap = await readCap($, folder)
  const lim = { items: [...windows, ctx.item], marks: [...limitMarks(usage?.rateLimits, now), ctx.mark] }
  // G10.19: the band and the pane both draw the full size; the pane never less than the band
  // G10.24: the short lines, for below the prompt; rows an older version wrote have none, and nothing is drawn there
  const short = views && Array.isArray(views.short) ? withShortLimits(views.short as Row[], lim) : null
  const nextBand: Shown | null = offNow ? null : { rows: views ? withLimits(views.full as Row[], lim, false) : null, short, ...common, cap }
  await draw($, nextBand, placed, () => ({ rows: views ? withLimits(views.full as Row[], lim, true) : null, short, ...common }), ours ? rows.at : 0)
}

// the one place the band and the pane are written: the pane's rows are made only while it is placed (G10.14)
async function draw($: EngineInterface, nextBand: Shown | null, placed: boolean, paneOf: () => Shown, at: number = 0): Promise<void> {
  drewHere = true
  const textBand = JSON.stringify(nextBand)
  if (textBand !== heldBand) { // G10.10: the same drawing writes no state, so nothing redraws
    heldBand = textBand
    await update($, band, () => nextBand && { ...nextBand, at })
  }
  bandAt = at
  if (placed) {
    const nextPane = paneOf()
    const textPane = JSON.stringify(nextPane)
    if (textPane !== heldPane) {
      heldPane = textPane
      await update($, pane, () => ({ ...nextPane, at }))
    }
    paneAt = at
  }
  wholeAt = Date.now() / 1000
  wholeLooks++
  // G10.18: lines are there and their place was never drawn: from now on the band has its whole half
  if (wholeLooks === UNDER_LOOKS && nextBand?.short?.length && underPlace === null) {
    try { $.ui.invalidate('ui.render') } catch {} // the next drawing says it
  }
}

// G10.15 (row D130): beside the not-updating and the waiting words, which take the age's place, when the last reading was
// made, in the collector's own words: a date and a time, so they stay true with no redraw
function withMoment(rows: any, said: any): any {
  if (typeof said !== 'string' || !/^[A-Z][a-z][a-z] [0-9]{1,2}, [0-9]{1,2}:[0-9][0-9] [AP]M$/.test(said)) return rows
  const item = [`last reading ${said}`, 13 + said.length]
  return rows.map((r: any) => r.age ? { ...r, items: [...r.items, item] } : r)
}

// aged:start  G10.14 (row D127): a look that fails ends before it draws, so what its last whole look drew stays, with
// the words of that moment. So the age's words are worked out again as the band and the pane are drawn, from the time
// the values drawn were read. While the looks work and the rows come, nothing here acts.
const STALE_AFTER_S = 300 // from 5 minutes the words also say that the values are stale, where the width takes them
const STALE = ': these values are stale'
let loadedAt = Date.now() / 1000 // a load keeps the state and starts these variables over
let wholeAt = loadedAt // when a look last ended whole
let wholeLooks = 0 // the whole looks of this load
let bandAt = 0 // when the values the band draws were read, by the last whole look; 0: none in this load yet
let paneAt = 0 // and the pane's, at the last whole look that found it placed
let lateSaid = ''
function lastRead(age: number): string {
  const words = `last read ${settledAge(age)} ago`
  return age >= STALE_AFTER_S ? words + STALE : words
}
function ageForms(said: string): string[] {
  return said.endsWith(STALE) ? [said, said.slice(0, -STALE.length)] : forms(said)
}
function aged(v: Shown, at: number, now: number): Shown {
  // the later of the last whole look's time and the state's own, which a write brings with it before that look ends; a
  // load has no look of its own at first, and waits as long for one before it takes the state's
  const kept = typeof v.at === 'number' && v.at <= now ? v.at : 0
  const read = at === 0 && now - loadedAt <= OLD_AFTER_S ? 0 : Math.max(at, kept)
  if (v.rows === null || read === 0 || now - read <= OLD_AFTER_S || v.old === STUCK_SAID || v.old === MAC_HELD_SAID) return v
  const old = lastRead(now - read)
  if (old === v.old) return v
  heldBand = heldPane = '' // these words are in no state: the next whole look writes its own
  return { ...v, old }
}
// a look that failed: nothing it was about to draw is taken as drawn
function missed(): void { heldBand = heldPane = '' }
// before each look: where none has ended whole for OLD_AFTER_S (each fails, or a call never answers), the band and the
// pane are drawn again, once each time their age's words change
function overdue($: EngineInterface): void {
  const now = Date.now() / 1000
  const said = now - wholeAt > OLD_AFTER_S ? lastRead(now - (bandAt || loadedAt)) : ''
  if (said === lateSaid) return
  lateSaid = said
  try {
    if (said) $.ui.invalidate('ui.render')
  } catch {} // the look itself is still tried
}
// aged:end

let begun = false // G10.25: once a session, however many screens join it

function begin($: EngineInterface): void {
  if (begun) return
  begun = true
  void tick($).catch(missed)
  $.clock.every(EVERY_MS, async () => { overdue($); await tick($).catch(missed) })
  void $.command.register({ name: COMMAND, description: 'Open or close the Machine Dashboard pane' })
    .catch(() => undefined)
}

// usage:start  G7.7: the session's own windows, free in the plain form (no breakdown: no request is made) but not in
// CPU: asked at most once in 60 s, the last answer kept between, so a look costs a session no call. A countdown is made
// anew in every look from the kept answer. An answer that does not come is no window, never a 0, and never ends the look
const USAGE_EVERY_S = 60
let usageAt = -Infinity
let usageKept: Promise<unknown> | null = null
async function askUsage($: EngineInterface): Promise<unknown> {
  try {
    const u = await $.session.usage()
    return { rateLimits: u.rateLimits, contextShare: await compactShare($, u.context) }
  } catch {
    return { rateLimits: [], contextShare: null }
  }
}
// D145, G10.19: the plain figure is the share of the model's whole window; /context counts against the window Claude
// Code compacts at, which the engine gives with a breakdown alone. "summary" is estimated here and sends no request
// ("full" would). That window can move as the session grows or by the person's own setting, so nothing of it is kept:
// it is asked with each plain ask that gave a figure
async function compactShare($: EngineInterface, c: any): Promise<unknown> {
  if (typeof c?.tokens !== 'number') return c // no reply yet, or just compacted
  try {
    const b: any = (await $.session.usage({ breakdown: 'summary' })).context.breakdown
    if (typeof b?.percentage === 'number') return { ...c, share: b.percentage }
  } catch { /* the model's share alone, said as that */ }
  return c
}
function sessionWindows($: EngineInterface, now: number): Promise<unknown> {
  if (!usageKept || now < usageAt || now - usageAt >= USAGE_EVERY_S) { // a clock moved back asks again
    usageAt = now
    usageKept = askUsage($) // two looks at once share the one ask
  }
  return usageKept
}
// usage:end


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
    if (opened.isPlaced) void tick($, true).catch(missed) // its rows now, not at the next look; this look starts nothing
    return opened.isPlaced ? `Machine Dashboard pane open; /${COMMAND} closes it.`
      : `Machine Dashboard pane could not be placed${opened.reason ? `: ${opened.reason}` : ''}.`
  } catch {
    return 'Machine Dashboard pane: whether it opened could not be read.'
  }
}

const COLOURS: Record<string, string> = { green: 'success', yellow: 'warning', red: 'error' } // the colours of the person's own look

// G10.19: the rows packed, each a run of coloured pieces; the words alone where there are no rows (G10.15). G10.20:
// the band's rows under the person's cap (maxRows given), in a window from `offset`; the pane's (maxRows null) all
const NO_WIN: Win = { offset: 0, total: 0, body: 0 }
function rowsOf(v: Shown, width: number, maxRows: number | null, termRows: number | null, offset: number, under: number = 0): Windowed {
  if (v.rows === null) return { rows: lines(v, width).map(l => [seg(l)]), win: NO_WIN }
  const ageRow = v.rows.find(r => r.age)
  const tail = ageRow ? tailFor(ageForms(v.old), width) : ''
  const cap = v.cap ?? HALF
  const limit = maxRows === null ? null : capLimit(cap.rows, termRows ?? maxRows, maxRows, under)
  if (limit === null) return { rows: packed(v.rows, width, tail, maxRows, v.link), win: NO_WIN }
  return windowed(pack(v.rows, width, tail, capSaid(cap), v.link), limit, offset, width)
}

// the age's words in the short lines' first: the longest whole form that leaves half the line to its figures
function shortTail(v: Shown, width: number): string {
  return v.old ? tailFor(ageForms(v.old), Math.floor(width / 2)) : ''
}

let underPlace: number | null = null // G10.18: the room last seen below the prompt; null before the first drawing there
let bandNow: number | null = null // and the band's own, 0 while the person has collapsed it
let termNow: number | null = null // the terminal's rows as the band last saw them
let bandWin: Win = NO_WIN // G10.20: where the band's own window stands, kept between draws; moved by n and p


function drawn(Box: any, Text: any, Button: any, rows: Seg[][], move: ((dir: number) => void) | null) {
  const piece = (x: Seg, k: number) => (
    <Text key={String(k)} color={x.colour ? COLOURS[x.colour] : undefined} bold={x.bold || undefined}>{x.text}</Text>)
  return (
    <Box flexDirection="column">
      {rows.map((row, i) => move && row.some(x => x.press) ? (
        <Box key={String(i)} flexDirection="row">
          {row.map((x, k) => x.press ? (
            <Button key={x.press > 0 ? 'next-rows' : 'previous-rows'} plain hotkey={x.press > 0 ? 'n' : 'p'}
              label={x.press > 0 ? 'next rows' : 'previous rows'} onPress={() => move(x.press as number)} />
          ) : piece(x, k))}
        </Box>
      ) : (
        <Text key={String(i)} wrap="truncate-end">{row.map(piece)}</Text>
      ))}
    </Box>
  )
}

export const register: Register = on => {
  begun = false
  // G10.25: nothing starts where nobody is there to read it. Claude Code's own word on that decides; where it gives
  // none, that nothing draws does. An app that joins the session later brings a person, so it starts then
  on('session.start', async ($, e, next) => {
    if (typeof e.isInteractive === 'boolean' ? e.isInteractive : e.surface !== null) begin($)
    return next(e)
  })
  on('session.attach', async ($, e, next) => {
    begin($)
    return next(e)
  })

  on('command.run', { command: COMMAND }, async $ => ({ text: await paneCommand($), isTextDisplayOnly: true }))
    .catch(() => ({ text: PANE_FAILED, isTextDisplayOnly: true }))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const held = await read($, band)
    const v = held && aged(held, bandAt, Date.now() / 1000) // D127
    if (v === null) return next(e)
    const { Box, Text, Button } = $.ui.resolve(e)
    // C: the cells the engine gives the band (its column less the five of its [-] mark), less a margin of one
    const width = Math.max(10, typeof e.props?.bodyColumns === 'number' ? e.props.bodyColumns - FIT_MARGIN
      : (e.viewport?.columns ?? 80) - 5 - FIT_MARGIN)
    const maxRows = typeof e.props?.maxRows === 'number' ? e.props.maxRows : null
    const termRows = typeof e.viewport?.rows === 'number' ? e.viewport.rows : null
    const out = rowsOf(v, width, maxRows, termRows, bandWin.offset, underTakes(underPlace, wholeLooks, v.short?.length ?? 0))
    bandWin = out.win
    termNow = termRows
    bandNow = e.props?.isCollapsed ? 0 : out.rows.length
    return drawn(Box, Text, Button, out.rows, dir => {
      const to = bandPage(bandWin, dir)
      if (to === null) return
      bandWin = to
      $.ui.invalidate('ui.render')
    })
  })

  // G10.18: below the prompt, under whatever line stands there (the person's own command's, another plugin's), which is
  // kept as the engine draws it; ours take only the rows left of the engine's limit. No setting is read or written
  on('ui.render', { component: 'StatusLine' }, async ($, e, next) => {
    const held = await read($, band)
    const v = held && aged(held, bandAt, Date.now() / 1000) // D127
    const width = Math.max(10, e.props.columns - FIT_MARGIN)
    const under = await next(e) // a plain tree: what stands there already, another plugin's own drawing too
    const was = underPlace
    underPlace = underRoom(treeRows(under, e.props.text, width), e.props.maxRows)
    if (underPlace !== was && v?.short?.length) {
      try { $.ui.invalidate('ui.render') } catch {} // the band was drawn for another room: once more, for this one
    }
    const room = v && Math.min(underPlace,
      underHalf((v.cap ?? HALF).rows, e.viewport?.rows ?? termNow, bandNow))
    const rows = v && room ? shortLines(v.short ?? [], room, width, shortTail(v, width)) : []
    if (!rows.length) return under
    const { Box, Text, Button } = $.ui.resolve(e)
    return (
      <Box flexDirection="column">
        {under}
        {drawn(Box, Text, Button, rows, null)}
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const held = await read($, pane)
    const v = held && aged(held, paneAt, Date.now() / 1000) // D127
    const { Box, Text, Button } = $.ui.resolve(e)
    const width = Math.max(10, (e.props.bodyColumns ?? PANE_WIDTH) - FIT_MARGIN)
    if (v === null) {
      return (
        <Box flexDirection="column">
          {['Machine Dashboard', 'reading…'].map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
        </Box>
      )
    }
    const all = rowsOf(v, width, null, null, 0).rows // the pane scrolls as its body is taller: nothing is cut there
    // G10.24: where the pane shows fewer rows than there are, the short lines come first, so it shows every panel
    const isShort = v.rows !== null && all.length > (e.props.scroll?.bodyRows ?? Infinity)
    const first = isShort ? shortLines(v.short ?? [], UNDER_MOST, width, shortTail(v, width)) : []
    return drawn(Box, Text, Button, [...first, ...all], null)
  })
}
