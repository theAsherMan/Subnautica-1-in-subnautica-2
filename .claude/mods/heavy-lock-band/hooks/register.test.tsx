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

const holder = (id: string, what: string) => ({
  owner: `action:${id}`,
  ownerPid: '19288',
  what,
  note: 'x | step 2/3',
  since: NOW - 14 * 60_000,
  lastActive: NOW - 1000,
  isOwnerAlive: true,
})

const action = (over: Record<string, unknown>) => ({
  id: 'game-201500-1234',
  what: 'game',
  note: 'kelp calibration',
  phase: 'steps',
  step: 2,
  steps: 3,
  cmd: 'bash src/tools/autotest.sh kelp --timeout 600',
  then: 'close',
  deadline: NOW + 46 * 60_000,
  idleS: 0,
  activityAt: 0,
  sessionPid: '23180',
  isMine: true,
  ...over,
})

test('action running a step: kind, note, yours, claim time left, the step and the game', async ($, on) => {
  seed(on, {
    holder: holder('game-201500-1234', 'game'),
    action: action({}),
    queue: [{ owner: 'editor-201700-9', what: 'editor', isMine: false }],
    procs: [{ name: 'Subnautica2-Win64-Shipping', count: 1, startedAt: NOW - (12 * 60 + 5) * 1000 }],
    error: null,
  })
  for (const surface of ['terminal', 'vscode'] as const) {
    const ui = await $.ui.mount(band(surface))
    expect((await ui.find({ type: 'Text', text: /heavy action: game/ }))?.text).toContain('heavy action: game')
    expect((await ui.find({ type: 'Text', text: /\(yours\)/ }))?.text).toContain('(yours)')
    expect((await ui.find({ type: 'Text', text: /claim 46m 00s left/ }))?.text).toContain('held 14m 00s')
    expect((await ui.find({ type: 'Text', text: /step 2\/3/ }))?.text).toBe(
      '  step 2/3: bash src/tools/autotest.sh kelp --timeout 600',
    )
    expect((await ui.find({ type: 'Text', text: /Shipping/ }))?.text).toBe('  Subnautica2-Win64-Shipping running 12m 05s')
    expect((await ui.find({ type: 'Text', text: /queue/ }))?.text).toBe('  queue (1): editor-201700-9')
    await ui.unmount()
  }
})

test('action in its wait phase: holding the editor, idle countdown', async ($, on) => {
  seed(on, {
    holder: holder('editor-200047-1', 'editor'),
    action: action({
      id: 'editor-200047-1',
      what: 'editor',
      phase: 'wait',
      step: 2,
      steps: 2,
      cmd: 'holding UnrealEditor.exe ',
      idleS: 1200,
      activityAt: NOW - 5 * 60_000,
      isMine: false,
    }),
    queue: [],
    procs: [{ name: 'UnrealEditor', count: 1, startedAt: NOW - 30 * 60_000 }],
    error: null,
  })
  const ui = await $.ui.mount(band('vscode'))
  expect((await ui.find({ type: 'Text', text: /waiting while/ }))?.text).toBe(
    '  waiting while UnrealEditor running 30m 00s run · closes after 15m 00s more idle',
  )
  expect(await ui.find({ type: 'Text', text: /\(yours\)/ })).toBe(undefined)
  await ui.unmount()
})

test('free lock with a queue', async ($, on) => {
  seed(on, { holder: null, action: null, queue: [{ owner: 'cook-1', what: 'cook', isMine: true }], procs: [], error: null })
  const ui = await $.ui.mount(band('vscode'))
  expect((await ui.find({ type: 'Text', text: /free/ }))?.text).toBe('○ heavy lock free')
  expect((await ui.find({ type: 'Text', text: /queue/ }))?.text).toBe('  queue (1): cook-1 (yours)')
  await ui.unmount()
})

test('dead action process reads as stale', async ($, on) => {
  seed(on, {
    holder: { ...holder('cook-1', 'cook'), isOwnerAlive: false },
    action: action({ id: 'cook-1', what: 'cook' }),
    queue: [],
    procs: [],
    error: null,
  })
  const ui = await $.ui.mount(band('terminal'))
  expect((await ui.find({ type: 'Text', text: /stale/ }))?.text).toContain('action process gone (pid 19288)')
  await ui.unmount()
})

test('a holder that is not a heavy action is labelled, and a view from the old version still draws', async ($, on) => {
  seed(on, {
    holder: {
      owner: 'claude-pid-23128',
      ownerPid: '23128',
      what: 'game',
      note: 'sundiag',
      since: NOW - 5 * 60_000,
      lastActive: NOW,
      isOwnerAlive: true,
    },
    procs: [],
    error: null,
  })
  const ui = await $.ui.mount(band('terminal'))
  expect((await ui.find({ type: 'Text', text: /not a heavy action/ }))?.text).toContain('claude-pid-23128')
  await ui.unmount()
})
