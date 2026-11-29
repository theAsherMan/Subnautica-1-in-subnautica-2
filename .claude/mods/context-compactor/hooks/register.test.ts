import { expect, test } from 'claude-code/testing'

// Hooks below stand for the engine. `tokens` is what $.session.usage() reports.
function engine(on: any, tokens: number, log: string[]) {
  on('session.usage', () => ({ value: { startedAt: 0, rateLimits: [], context: { tokens, window: 1_000_000 } } }))
  on('clock.after', () => ({ value: undefined }))
  on('command.run', (_: unknown, e: any) => (log.push(`/${e.command}`), {}))
  on('turn.complete', () => ({ text: '' }))
  on('ui.log', () => ({ value: undefined }))
}

const end = (over: object = {}) => ({
  answer: 'done', durationMs: 1, isAborted: false, turnId: 't1', reason: 'answer', ...over,
})
const settle = () => new Promise(r => setTimeout(r, 50))

test('main turn end at 200k compacts', async ($, on) => {
  const log: string[] = []
  engine(on, 200_000, log)
  await $.turn.complete(end() as any)
  await settle()
  expect(log).toEqual(['/compact'])
})

test('main turn end under 200k does nothing', async ($, on) => {
  const log: string[] = []
  engine(on, 199_999, log)
  await $.turn.complete(end() as any)
  await settle()
  expect(log).toEqual([])
})

test('a subagent turn end is ignored', async ($, on) => {
  const log: string[] = []
  engine(on, 400_000, log)
  await $.turn.complete(end({ agentId: 'a1' }) as any)
  await settle()
  expect(log).toEqual([])
})

test('an interrupted turn is not compacted', async ($, on) => {
  const log: string[] = []
  engine(on, 300_000, log)
  await $.turn.complete(end({ isAborted: true, reason: 'aborted' }) as any)
  await settle()
  expect(log).toEqual([])
})
