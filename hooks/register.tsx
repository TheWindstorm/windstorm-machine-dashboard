// G10: the dashboard under the terminal. A band above the prompt and a pane beside the transcript, both drawn from
// the skill's one snapshot on the mod's own timer, with no turn and no model call. The mod is THIN: it reads two
// files of the skill's state folder and draws the rows the collector already made (G10.6); when the snapshot is
// older than the interval it starts the skill's own collector by one fixed line and never waits for it (G10.2).
// It calls no model (G10.3), no network (G10.4) and writes no file (G10.5). tests/test_mod.py reads this source.
import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Item, Row, View, Views } from '../types'

const NAME = 'windstorm-machine-dashboard'
const view = atom({ plugin: 'windstorm-machine-dashboard', key: 'view' } as const, null)
const PANE = NAME
const EVERY_MS = 5000 // the timer's default; never faster than SLOWEST_FIRST_MS
const SLOWEST_FIRST_MS = 2000
const INTERVAL_S = 5 // as the collector's own: a snapshot younger than this is fresh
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

function fit(head: string, items: Item[], width: number, tail: string): string {
  const kept = items.filter(i => i[0] !== '')
  for (let k = kept.length; k >= 0; k--) {
    const dropped = kept.length - k
    const body = kept.slice(0, k)
    const bodyText = body.map(i => i[0]).join(SEP)
    const bodyCells = body.reduce((n, i) => n + i[1], 0) + (body.length > 1 ? (body.length - 1) * SEP.length : 0)
    const mores = dropped === 0 ? [''] : MORE.map(m => m.replace('{n}', String(dropped)))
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

function humanTime(s: number): string {
  s = Math.max(0, Math.floor(s))
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60)
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : m ? `${m}m ${s % 60}s` : `${s} s`
}

async function readJson($: EngineInterface, path: string): Promise<any> {
  try {
    return JSON.parse(await $.fs.read(path))
  } catch {
    return null
  }
}

function lines(v: View, size: 'line' | 'compact' | 'full', width: number): string[] {
  if (v.views === null) return [fit('', [['Machine Dashboard', 17]], width, v.said)]
  const rows: Row[] = v.views[size] ?? []
  const out = rows.map(r => fit(r.head, r.items, width, r.age ? v.old : '')).filter(l => l.trim() !== '')
  if (v.link && v.link.length <= width) out.push(v.link) // a link is shown whole or not at all
  return out
}

let held = '' // what the band and the pane draw now, as text: a tick that finds the same writes nothing
let started = false // a collector this mod started has not ended yet

async function tick($: EngineInterface): Promise<void> {
  const folder = await stateFolder($)
  const snap = await readJson($, `${folder}/snapshot.json`)
  const now = Date.now() / 1000
  const ours = snap !== null && snap.tool === NAME && snap.format === 1 && typeof snap.at === 'number'
  const age = ours ? now - snap.at : Infinity
  if (age > INTERVAL_S && !started) {
    started = true
    void $.process.run(collectorLine($), { cwd: $.plugin.root, timeoutMs: 60000 })
      .catch(() => undefined)
      .finally(() => { started = false })
  }
  const page = await readJson($, `${folder}/page.json`)
  const alive = page !== null && typeof page.key === 'string' && typeof page.port === 'number' &&
    typeof page.alive_at === 'number' && now - page.alive_at <= 3 * PAGE_BEAT_S
  const next: View = {
    views: ours && snap.views ? (snap.views as Views) : null,
    said: !ours ? 'no snapshot yet' : snap.views ? '' : 'the rows could not be drawn',
    old: ours && age > 3 * INTERVAL_S ? `as of ${humanTime(age)} ago, old` : '',
    link: alive ? `page: http://127.0.0.1:${page.port}/${page.key}/` : '',
  }
  const text = JSON.stringify(next)
  if (text === held) return // G10.10: the same drawing writes no state, so nothing redraws
  held = text
  await update($, view, () => next)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    void tick($).catch(() => undefined)
    $.clock.every(Math.max(SLOWEST_FIRST_MS, EVERY_MS), async () => { await tick($).catch(() => undefined) })
    void $.ui.open({ id: PANE, title: 'Machine Dashboard' })
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const v = await read($, view)
    if (v === null) return next(e)
    const { Box, Text } = $.ui.resolve(e)
    const width = Math.max(10, e.viewport?.columns ?? 80)
    return (
      <Box flexDirection="column">
        {lines(v, 'line', width).map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
      </Box>
    )
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const v = await read($, view)
    const { Box, Text } = $.ui.resolve(e)
    const width = Math.max(10, e.props.bodyColumns ?? PANE_WIDTH)
    const shown = v === null ? ['Machine Dashboard', 'reading…'] : lines(v, 'compact', width)
    return (
      <Box flexDirection="column">
        {shown.map((l, i) => <Text key={String(i)} wrap="truncate-end">{l}</Text>)}
      </Box>
    )
  })
}
