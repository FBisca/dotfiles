export const KEYS = ['result', 'next', 'decide', 'watch out', 'git'] as const
export type Key = (typeof KEYS)[number]
export type Row = { key: Key; text: string }

// `risk` is what `watch out` was called first; conversations from then still hold it.
const LINE = /^\s*(?:[-*]\s+)?(result|next|decide|watch out|risk|git)\s*:\s*(.*)$/i
// A plain lowercase word, bold or not: never a path, a branch or `code`.
const WORD = /^(?:\*\*)?[a-z]+(?=[\s,:;*]|$)/

const capital = ({ key, text }: Row): Row =>
  key !== 'git' && WORD.test(text) ? { key, text: text.replace(/[a-z]/, letter => letter.toUpperCase()) } : { key, text }

// A line without a key continues the row above it. No rows means the fence isn't ours to draw.
export const readRows = (source: string): Row[] => {
  const rows: Row[] = []
  for (const line of source.split(/\r?\n/)) {
    const match = LINE.exec(line)
    const last = rows.at(-1)
    if (match) {
      const key = (match[1] ?? '').toLowerCase()
      rows.push({ key: key === 'risk' ? 'watch out' : (key as Key), text: (match[2] ?? '').trim() })
    } else if (last && line.trim() !== '') last.text = `${last.text} ${line.trim()}`.trim()
  }
  return rows.filter(row => row.text !== '').map(capital)
}
