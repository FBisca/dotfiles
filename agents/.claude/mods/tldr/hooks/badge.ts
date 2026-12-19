export const BADGE = 'TLDR MODE'

const GAP = 2
// Colors (SGR) and links (OSC 8) take no cells.
const ESCAPES = /\x1b\[[0-9;:]*m|\x1b\]8;[^\x07\x1b]*(?:\x07|\x1b\\)/g

const cells = (text: string): number => [...text.replace(ESCAPES, '')].length

// Puts the badge, dim, at the right edge of the first line; with no room the line stays as it is.
export const withBadge = (text: string, columns: number): string => {
  const [first = '', ...rest] = text.split('\n')
  const room = columns - cells(first) - BADGE.length
  if (room < GAP) return text

  return [`${first}${' '.repeat(room)}\x1b[2m${BADGE}\x1b[22m`, ...rest].join('\n')
}
