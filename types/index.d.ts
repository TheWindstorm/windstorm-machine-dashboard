// The mod's two values in the session's state: what the band and what the pane draw (G10.6, G10.10, G10.14).
export type Item = [string, number] // an item's text and the terminal columns it takes, both from the collector
export type Share = [number | null, string | null] // G10.19: an item's share (for its bar) and its colour, or neither
export type Row = { head: string; items: Item[]; age: boolean; more?: number; marks?: (Share | null)[] } // more: items not carried, counted
export type Seg = { text: string; cells: number; colour: string | null; bold: boolean } // G10.19: a piece of a row in one style
export type Token = { segs: Seg[]; cells: number; sep: string } // split across rows only by its own words; sep: what goes before it on a row
export type Limits = { items: Item[]; marks: (Share | null)[] } // G10.19: the session's windows and context, as items
export type Context = { item: Item; mark: Share | null } // G10.19: the context window, as an item
// G10.20: the band's height, the person's own setting ("band_rows" in the dashboard's config.json): all of the rows
// (the default), half the terminal's rows, or a number of rows; bad is a setting that was there and could not be
// understood. Win: how many rows a cut of the person's shows (body) of how many (total); it never moves (row D97)
export type CapRows = 'half' | 'all' | number
export type Cap = { rows: CapRows; bad: boolean }
export type Win = { offset: number; total: number; body: number }
export type Windowed = { rows: Seg[][]; win: Win }
export type Shown = { rows: Row[] | null; said: string; old: string; link: string; cap?: Cap }

declare module 'claude-code' {
  interface PluginState {
    'windstorm-machine-dashboard': { band: Shown | null; pane: Shown | null }
  }
}
