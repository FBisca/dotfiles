import { expect, test } from 'claude-code/testing'

import { withBadge } from '../hooks/badge'
import { readRows } from '../hooks/rows'

const fence = (source: string, isClosed = true) => ({
  plugin: 'tldr',
  component: 'CodeBlock',
  requestId: 'fence',
  surface: 'terminal',
  props: { language: 'tldr', source, isClosed },
}) as const

const FULL = 'result: Both work\nnext: Run `/reload`\nnext: **Open `pi`** twice\ndecide: Merge it?\nwatch out: none tested live\ngit: feat/tldr-mode'

test('rows: keys in any case, continued lines, unknown text ignored', () => {
  expect(readRows('Result: one\n  more\n- next: two\ngit:')).toEqual([
    { key: 'result', text: 'One more' },
    { key: 'next', text: 'Two' },
  ])
  expect(readRows('risk: old name\nnext: **run** it\nnext: `npm` first\ndecide: app.ts or not\ngit: main, pushed').map(row => row.text)).toEqual([
    'Old name', '**Run** it', '`npm` first', 'app.ts or not', 'main, pushed',
  ])
  expect(readRows('Risk: x')[0]?.key).toBe('watch out')
  expect(readRows('just prose')).toEqual([])
})

test('off by default, on adds the rule, off says so once', async ($, on) => {
  const seen: (readonly string[])[] = []
  on('command.register', () => ({ value: { command: 'tldr' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('prompt.submit', (_, e) => { seen.push(e.context ?? []); return { text: e.text } })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })

  const run = (args: string) => $.command.run({ command: 'tldr', args, origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } })
  const ask = async () => { await $.prompt.submit({ text: 'hi', wait: false, origin: { kind: 'composer' } }); return seen.at(-1) ?? [] }

  expect((await ask()).length).toBe(0)
  await run('')
  expect((await ask())[0]).toMatch(/^TLDR mode is on/)
  expect((await ask()).length).toBe(1)
  await run('off')
  expect((await ask())[0]).toMatch(/now off/)
  expect((await ask()).length).toBe(0)
  expect((await run('maybe')).text).toMatch(/^Use/)
  expect((await ask()).length).toBe(0)
})

test('the card shows every row, numbers the steps and turns amber when it waits on you', async $ => {
  const ui = await $.ui.mount(fence(FULL))
  for (const text of [/✓ Result/, /→ Next/, /\? Decide/, /! Watch Out/, /^None tested live$/, /⎇ Git/, /^1\. Run \/reload$/, /^2\. Open pi twice$/]) {
    expect(await ui.find({ type: 'Text', text })).toBeDefined()
  }
  expect((await ui.find({ type: 'Box' }))?.props.borderColor).toBe('warning')
  await ui.unmount()

  const calm = await $.ui.mount({ ...fence('result: Done'), requestId: 'calm' })
  expect((await calm.find({ type: 'Box' }))?.props.borderColor).toBe('subtle')
  expect(await calm.find({ type: 'Text', text: /Next/ })).toBeUndefined()
  await calm.unmount()
})

test('the badge is flush right, whatever colors the line has, and gives way on a narrow row', () => {
  const plain = (text: string) => text.replace(/\x1b\[[0-9;]*m/g, '')
  expect(plain(withBadge('\x1b[35mmain\x1b[0m ▰▱', 30))).toBe('main ▰▱              TLDR MODE')
  expect(plain(withBadge('one\ntwo', 20))).toBe('one        TLDR MODE\ntwo')
  expect(plain(withBadge('', 12))).toBe('   TLDR MODE')
  expect(withBadge('main', 14)).toBe('main')
})

test('the status line carries the badge only while the mode is on', async ($, on) => {
  on('ui.render', { component: 'StatusLine' }, ($, e) => {
    const { Text } = $.ui.resolve(e)
    // Only the engine's own drawing may hold escape codes.
    return <Text>{(e.props.text ?? '').replace(/\x1b\[[0-9;]*m/g, '')}</Text>
  })
  const ui = await $.ui.mount({
    plugin: 'tldr', component: 'StatusLine', requestId: 'status', surface: 'terminal',
    props: { text: 'mine', isManaged: false, isWorking: false, maxRows: 5, columns: 80 },
  })
  expect((await ui.find({ type: 'Text' }))?.text).toBe('mine')
  await $.command.run({ command: 'tldr', args: 'on', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 80 } })
  expect((await ui.find({ type: 'Text' }))?.text).toMatch(/^mine .*TLDR MODE/)
  await ui.unmount()
})

test('a fence it cannot read goes to the engine', async ($, on) => {
  on('ui.render', ($, e) => {
    const { Text } = $.ui.resolve(e)
    return <Text>engine</Text>
  })
  const ui = await $.ui.mount(fence('just prose'))
  expect((await ui.find({ type: 'Text' }))?.text).toBe('engine')
  await ui.unmount()
})
