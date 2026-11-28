// The mod's two values in the session's state: what the band and what the pane draw (G10.6, G10.10, G10.14).
export type Item = [string, number] // an item's text and the terminal columns it takes, both from the collector
export type Row = { head: string; items: Item[]; age: boolean; more?: number } // more: items not carried, counted
export type Shown = { rows: Row[] | null; said: string; old: string; link: string }

declare module 'claude-code' {
  interface PluginState {
    'windstorm-machine-dashboard': { band: Shown | null; pane: Shown | null }
  }
}
