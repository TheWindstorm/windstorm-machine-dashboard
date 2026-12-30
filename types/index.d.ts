// The mod's two values in the session's state: what the band (and the rows below the prompt) and what the pane draw
// (G10.6, G10.10, G10.14, G10.18).
export type Item = [string, number] // an item's text and the terminal columns it takes, both from the collector
export type Share = [number | null, string | null] // G10.19: an item's share (for its bar) and its colour, or neither
export type Row = { head: string; items: Item[]; age: boolean; more?: number; marks?: (Share | null)[] } // more: items not carried, counted
export type Seg = { text: string; cells: number; colour: string | null; bold: boolean; press?: number } // G10.19: a piece of a row in one style; G10.20: press, a Button that moves the band's window (1 next rows, -1 previous)
export type Token = { segs: Seg[]; cells: number; sep: string } // split across rows only by its own words; sep: what goes before it on a row
export type Limits = { items: Item[]; marks: (Share | null)[] } // G10.19: the session's windows and context, as items
export type Context = { item: Item; mark: Share | null } // G10.19: the context window, as an item
// G10.20: the band's height, the person's own setting ("band_rows" in the dashboard's config.json): half the
// terminal's rows (the default), a number of rows, or all of them; bad is a setting that was there and could not be
// understood. Win: the band's own window under a cut, its first row (offset), how many it shows (body) of how many
// (total); moved by the n and p Buttons of its first row
export type CapRows = 'half' | 'all' | number
export type Cap = { rows: CapRows; bad: boolean; unread?: string }
export type Win = { offset: number; total: number; body: number }
export type Windowed = { rows: Seg[][]; win: Win }
// short: one short line for each panel (G10.24), null where the rows file holds none
export type Shown = { rows: Row[] | null; short?: Row[] | null; said: string; old: string; link: string; cap?: Cap; at?: number }

declare module 'claude-code' {
  interface PluginState {
    'windstorm-machine-dashboard': { band: Shown | null; pane: Shown | null }
  }
}
