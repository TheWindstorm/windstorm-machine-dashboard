// G10: the dashboard under the terminal. A band above the prompt and a pane beside the transcript, both drawn from
// the rows the skill's collector made, on the mod's own timer, with no turn and no model call. The mod is THIN: it
// reads three small files of the skill's state folder (the rows, page.json, the mark of failed starts) and draws
// (G10.6, G10.13); when the rows are older than the interval it starts the skill's own collector by one fixed line
// and never waits for it (G10.2), and after a failed start it waits longer (G10.15). It calls no model (G10.3), no
// network (G10.4), and writes one file, that mark, in the state folder (G10.5). The band is looked at every 10 s and
// the pane every 5 s while it is placed, and each is redrawn only when its own text changes (G10.10, G10.14).
// tests/test_mod.py reads this source.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Item, Row, Shown } from '../types'

const NAME = 'windstorm-machine-dashboard'
const band = atom({ plugin: 'windstorm-machine-dashboard', key: 'band' } as const, null)
const pane = atom({ plugin: 'windstorm-machine-dashboard', key: 'pane' } as const, null)
const PANE = NAME
const EVERY_MS = 5000 // the timer's default; never faster than SLOWEST_FIRST_MS
const SLOWEST_FIRST_MS = 2000
const BAND_EVERY = 2 // the band is looked at every second tick: 10 s
const INTERVAL_S = 5 // as the collector's own: rows younger than this are fresh
const RETRY_FIRST_S = 5 // G10.15: after a failed start the next waits 5 s times 2 for each failure in a row,
const RETRY_MOST_S = 300 // never more than 5 minutes
const REFUSED_EXIT = 3 // as the collector's own: it refused the state folder, so nothing is written there
const STUCK_AFTER = 3 // and after three failed starts in a row the band says it is not updating
const STUCK_SAID = 'not updating: ask here "why is the machine dashboard not updating?"' // the skill's text answers it
const PAGE_BEAT_S = 5 // the page's program renews page.json this often while it runs (G10.12)
const PANE_WIDTH = 48 // the pane's rows are fitted to its body, this wide when the engine has not said

// G10.2: the one program the mod starts, by one fixed line: the skill's own collector, its fixed path under the
// plugin's own folder, fixed arguments; nothing from the snapshot, the layout or the session is in it.
function collectorLine($: EngineInterface): readonly string[] {
  return ['python3', '-I', `${$.plugin.root}/scripts/dashboard.py`, 'collect']
}

async function stateFolder($: EngineInterface): Promise<string> {
  const home = (await $.env.get('HOME')) ?? ''
  const { platform } = await $.session.info()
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
// fit:end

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

function lines(v: Shown, width: number): string[] {
  if (v.rows === null) return [fit('', [['Machine Dashboard', 17]], width, v.said, 0)]
  const out = v.rows.map(r => fit(r.head, r.items, width, r.age ? v.old : '', r.more ?? 0)).filter(l => l.trim() !== '')
  if (v.link && v.link.length <= width) out.push(v.link) // a link is shown whole or not at all
  return out
}

function count(x: any): number {
  return typeof x === 'number' && Number.isFinite(x) && x >= 0 ? x : 0
}

let heldBand = '' // what the band draws now, as text: a look that finds the same writes nothing
let heldPane = '' // and the pane
let started = false // a collector this mod started has not ended yet
let failedSeen = 0 // failed starts in a row, as the mark said at the last look; rows that are fresh say none
let ownFailed = 0 // and as this session counted them itself, for a state folder where the mark cannot be written
let ownNextAt = 0
let ticks = 0

// G10.15: a start that failed (an exit that is not 0) or was ended at its limit makes the next try wait longer, by a
// mark in the state folder that every session reads before a start; a good run of the collector removes the mark.
async function markFailed($: EngineInterface, folder: string, refused: boolean): Promise<void> {
  const mark = await readJson($, `${folder}/starts.json`)
  const failed = Math.max(count(mark?.failed), ownFailed) + 1
  const wait = Math.min(RETRY_MOST_S, RETRY_FIRST_S * 2 ** failed)
  ownFailed = failed
  ownNextAt = Date.now() / 1000 + wait // held here too: a mark that cannot be written still makes this session wait
  if (refused) return // the collector refused the state folder: nothing is written there
  await $.fs.write(`${folder}/starts.json`, JSON.stringify({ failed, next_at: ownNextAt }))
}

// a time further ahead than the longest wait (a clock moved back, a damaged mark) is not believed: the try is due
function believed(at: number, now: number): number {
  return at <= now + RETRY_MOST_S ? at : 0
}

async function maybeStart($: EngineInterface, folder: string, now: number): Promise<void> {
  const mark = await readJson($, `${folder}/starts.json`)
  failedSeen = Math.max(count(mark?.failed), ownFailed)
  if (now < Math.max(believed(count(mark?.next_at), now), believed(ownNextAt, now))) return
  started = true
  void $.process.run(collectorLine($), { cwd: $.plugin.root, timeoutMs: 60000 })
    .then(r => r.exitCode, () => -1) // rejected: it could not start, or it was ended at its limit
    .then(code => (code === 0 ? undefined : markFailed($, folder, code === REFUSED_EXIT)))
    .catch(() => undefined)
    .finally(() => { started = false })
}

async function tick($: EngineInterface): Promise<void> {
  const folder = await stateFolder($)
  const rows = await readJson($, `${folder}/views.json`)
  const now = Date.now() / 1000
  const ours = rows !== null && rows.tool === NAME && rows.format === 1 && typeof rows.at === 'number'
  const age = ours ? now - rows.at : Infinity
  if (age <= INTERVAL_S) failedSeen = ownFailed = ownNextAt = 0
  if (age > INTERVAL_S && !started) await maybeStart($, folder, now)
  const bandDue = ticks++ % BAND_EVERY === 0
  const placed = (await $.ui.panes()).some(p => p.id === PANE && p.isPlaced)
  if (!bandDue && !placed) return // G10.14: nothing to look at this tick
  const page = await readJson($, `${folder}/page.json`)
  const alive = page !== null && typeof page.key === 'string' && typeof page.port === 'number' &&
    typeof page.alive_at === 'number' && now - page.alive_at <= 3 * PAGE_BEAT_S
  const views = ours && rows.views ? rows.views : null
  const common = {
    said: failedSeen >= STUCK_AFTER ? STUCK_SAID : !ours ? 'no snapshot yet' : rows.views ? '' : 'the rows could not be drawn',
    old: failedSeen >= STUCK_AFTER ? STUCK_SAID : ours && age > 3 * INTERVAL_S ? `as of ${settledAge(age)} ago, old` : '',
    link: alive ? `page: http://127.0.0.1:${page.port}/${page.key}/` : '',
  }
  if (bandDue) {
    const next: Shown = { rows: views ? (views.line as Row[]) : null, ...common }
    const text = JSON.stringify(next)
    if (text !== heldBand) { // G10.10: the same drawing writes no state, so nothing redraws
      heldBand = text
      await update($, band, () => next)
    }
  }
  if (placed) {
    const next: Shown = { rows: views ? (views.compact as Row[]) : null, ...common }
    const text = JSON.stringify(next)
    if (text !== heldPane) {
      heldPane = text
      await update($, pane, () => next)
    }
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    void tick($).catch(() => undefined)
    $.clock.every(Math.max(SLOWEST_FIRST_MS, EVERY_MS), async () => { await tick($).catch(() => undefined) })
    void $.ui.open({ id: PANE, title: 'Machine Dashboard' })
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const v = await read($, band)
    if (v === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const width = Math.max(10, e.viewport?.columns ?? 80)
    return (
      <Box flexDirection="column">
        {lines(v, width).map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const v = await read($, pane)
    const { Box, Text } = $.ui.resolve(e)
    const width = Math.max(10, e.props.bodyColumns ?? PANE_WIDTH)
    const shown = v === null ? ['Machine Dashboard', 'reading…'] : lines(v, width)
    return (
      <Box flexDirection="column">
        {shown.map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
      </Box>
    )
  })
}
