import { expect, test } from 'claude-code/testing'

const NOW = 1_795_862_019_000

function seed(on: any, view: unknown) {
  on('state.get', (_: unknown, e: { key: string }) =>
    e.key === 'now' ? { value: { value: NOW, version: 1 } } : { value: { value: view, version: 1 } },
  )
}

const band = (surface: 'terminal' | 'vscode') =>
  ({
    plugin: 'heavy-lock-band',
    component: 'AbovePrompt',
    surface,
    props: { hasSurvey: false, isCollapsed: false, isWorking: false, maxRows: 20, columns: 100 },
  }) as any

test('held lock shows the job, the holder and how long the game has run', async ($, on) => {
  seed(on, {
    holder: {
      owner: 'claude-pid-23128',
      ownerPid: '23128',
      what: 'game',
      note: 'sundiag sun scan',
      since: NOW - 14 * 60_000,
      lastActive: NOW - 1000,
      isOwnerAlive: true,
    },
    procs: [{ name: 'Subnautica2-Win64-Shipping', count: 1, startedAt: NOW - (12 * 60 + 5) * 1000 }],
    error: null,
  })
  for (const surface of ['terminal', 'vscode'] as const) {
    const ui = await $.ui.mount(band(surface))
    expect((await ui.find({ type: 'Text', text: /heavy lock: game/ }))?.text).toContain('heavy lock: game')
    expect((await ui.find({ type: 'Text', text: /held 14m 00s/ }))?.text).toContain('claude-pid-23128')
    expect((await ui.find({ type: 'Text', text: /Shipping/ }))?.text).toBe('  Subnautica2-Win64-Shipping running 12m 05s')
    await ui.unmount()
  }
})

test('free lock', async ($, on) => {
  seed(on, { holder: null, procs: [], error: null })
  const ui = await $.ui.mount(band('vscode'))
  expect((await ui.find({ type: 'Text', text: /free/ }))?.text).toBe('○ heavy lock free')
  await ui.unmount()
})

test('dead holder reads as stale', async ($, on) => {
  seed(on, {
    holder: { owner: 'x', ownerPid: '1', what: 'cook', note: '', since: NOW - 5000, lastActive: NOW, isOwnerAlive: false },
    procs: [],
    error: null,
  })
  const ui = await $.ui.mount(band('terminal'))
  expect((await ui.find({ type: 'Text', text: /stale/ }))?.text).toContain('holder session gone (pid 1)')
  await ui.unmount()
})
