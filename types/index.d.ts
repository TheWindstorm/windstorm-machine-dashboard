// The mod's one value in the session's state: what the band and the pane draw (G10.6, G10.10).
export type Item = [string, number] // an item's text and the terminal columns it takes, both from the collector
export type Row = { head: string; items: Item[]; age: boolean }
export type Views = { line: Row[]; compact: Row[]; full: Row[] }
export type View = { views: Views | null; said: string; old: string; link: string }

declare module 'claude-code' {
  interface PluginState {
    'windstorm-machine-dashboard': { view: View | null }
  }
}
