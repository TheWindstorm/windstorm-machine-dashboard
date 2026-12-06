// The mod's two values in the session's state: what the band and what the pane draw (G10.6, G10.10, G10.14).
export type Item = [string, number] // an item's text and the terminal columns it takes, both from the collector
export type Share = [number | null, string | null] // G10.19: an item's share (for its bar) and its colour, or neither
export type Row = { head: string; items: Item[]; age: boolean; more?: number; marks?: (Share | null)[] } // more: items not carried, counted
export type Seg = { text: string; cells: number; colour: string | null; bold: boolean } // G10.19: a piece of a row in one style
export type Token = { segs: Seg[]; cells: number; sep: string } // split across rows only by its own words; sep: what goes before it on a row
export type Limits = { items: Item[]; marks: (Share | null)[] } // G10.19: the session's windows and context, as items
export type Context = { item: Item; mark: Share | null } // G10.19: the context window, as an item
export type Shown = { rows: Row[] | null; said: string; old: string; link: string }

declare module 'claude-code' {
  interface PluginState {
    'windstorm-machine-dashboard': { band: Shown | null; pane: Shown | null }
  }
}
