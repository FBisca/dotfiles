import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { Mode } from '../types'
import { withBadge } from './badge'
import { KEYS, readRows } from './rows'
import type { Key } from './rows'
import { RULE, STOP } from './rule'

const mode = atom({ plugin: 'tldr', key: 'mode' } as const, 'off' as Mode)

const LOOK = {
  result: { label: '✓ Result', color: 'success' },
  next: { label: '→ Next', color: 'suggestion' },
  decide: { label: '? Decide', color: 'warning' },
  'watch out': { label: '! Watch Out', color: 'error' },
  git: { label: '⎇ Git', color: 'inactive' },
} as const satisfies Record<Key, { label: string; color: string }>

const CODE = /(`[^`]+`)/
const BOLD = /(\*\*[^*]+\*\*)/

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'tldr',
      description: 'End every answer of this session with a TLDR card',
      argumentHint: '[on|off]',
    })

    return next(e)
  })

  on('command.run', { command: 'tldr' }, async ($, e) => {
    const arg = e.args.trim().toLowerCase()
    if (arg !== '' && arg !== 'on' && arg !== 'off') return { text: 'Use /tldr, /tldr on or /tldr off.' }

    const before = await read($, mode)
    const isOn = arg === '' ? before !== 'on' : arg === 'on'
    const after: Mode = isOn ? 'on' : before === 'off' ? 'off' : 'leaving'
    await update($, mode, () => after, { lasts: 'transcript' })

    return { text: isOn ? 'TLDR is on for this session.' : 'TLDR is off.' }
  })

  // The system prompt is fixed for a running conversation, so the rule rides on each prompt instead.
  on('prompt.submit', async ($, e, next) => {
    const now = await read($, mode)
    if (now === 'off') return next(e)
    if (now === 'leaving') await update($, mode, () => 'off' as Mode, { lasts: 'transcript' })

    return next({ ...e, context: [...(e.context ?? []), now === 'on' ? RULE : STOP] })
  })

  // This row refuses a layout around the engine's drawing, so the badge is padded into its text.
  on('ui.render', { component: 'StatusLine' }, async ($, e, next) => {
    if ((await read($, mode)) !== 'on') return next(e)

    return next({ ...e, props: { ...e.props, text: withBadge(e.props.text ?? '', e.props.columns) } })
  })

  // Drawn whatever the mode is, so cards already in the conversation stay cards.
  on('ui.render', { component: 'CodeBlock', props: { language: 'tldr' } }, ($, e, next) => {
    const { Box, Text } = $.ui.resolve(e)
    if (!e.props.isClosed) return <Text dimColor>TLDR…</Text>

    const rows = readRows(e.props.source)
    if (rows.length === 0) return next(e)

    const code = (text: string) =>
      text.split(CODE).filter(part => part !== '').map(part =>
        part.length > 2 && part.startsWith('`') && part.endsWith('`') ? <Text color="claude">{part.slice(1, -1)}</Text> : part)
    const inline = (text: string) =>
      text.split(BOLD).filter(part => part !== '').flatMap(part =>
        part.length > 4 && part.startsWith('**') && part.endsWith('**') ? [<Text weight="semibold">{code(part.slice(2, -2))}</Text>] : code(part))
    const isWaiting = rows.some(row => row.key === 'next' || row.key === 'decide')
    const groups = KEYS.map(key => ({ key, texts: rows.filter(row => row.key === key).map(row => row.text) })).filter(group => group.texts.length > 0)

    return (
      <Box flexDirection="column" gap={1} borderStyle="round" borderColor={isWaiting ? 'warning' : 'subtle'} paddingX={1}>
        <Text weight="semibold">TLDR</Text>
        {groups.map(({ key, texts }) => (
          <Box flexDirection="column">
            <Text color={LOOK[key].color} weight="semibold">{LOOK[key].label}</Text>
            {texts.map((text, index) => <Text>{key === 'next' && texts.length > 1 ? `${index + 1}. ` : ''}{inline(text)}</Text>)}
          </Box>
        ))}
      </Box>
    )
  })
}
