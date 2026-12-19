export const KEYS = ['result', 'next', 'decide', 'risk', 'git'] as const
export type Key = (typeof KEYS)[number]
export type Row = { key: Key; text: string }

const LINE = /^\s*(?:[-*]\s+)?(result|next|decide|risk|git)\s*:\s*(.*)$/i

// A line without a key continues the row above it. No rows means the fence isn't ours to draw.
export const readRows = (source: string): Row[] => {
  const rows: Row[] = []
  for (const line of source.split(/\r?\n/)) {
    const match = LINE.exec(line)
    const last = rows.at(-1)
    if (match) rows.push({ key: (match[1] ?? '').toLowerCase() as Key, text: (match[2] ?? '').trim() })
    else if (last && line.trim() !== '') last.text = `${last.text} ${line.trim()}`.trim()
  }
  return rows.filter(row => row.text !== '')
}
