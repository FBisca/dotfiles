/** `leaving` is one prompt long: it tells the model to drop the habit, then becomes `off`. */
export type Mode = 'on' | 'leaving' | 'off'

declare module 'claude-code' {
  interface PluginState {
    tldr: { mode: Mode }
  }
}
