import type { Register } from 'claude-code'

// Main agent only: when a main-loop turn ends with >= LIMIT tokens in context, run /compact.
// Subagents are left to their own frontmatter `autoCompactWindow`.
// `$.command.run` (= the person typing /compact) is used, not `$.session.compact()`: the latter
// is not available in headless/SDK sessions (the VS Code extension). command.run queues the
// command until the session is idle, but rejects when called inside a hook the turn waits on,
// so it is started from a timer.
export const LIMIT = 200_000

export const register: Register = on => {
  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId !== undefined || e.isAborted || e.reason !== 'answer') return result
    const tokens = (await $.session.usage()).context.tokens ?? 0
    if (tokens < LIMIT) return result
    $.clock.after(0, async () => {
      try {
        await $.command.run({ command: 'compact' })
        $.ui.log(`context-compactor: compacted at ${tokens} tokens`)
      } catch (err) {
        $.ui.log(`context-compactor: /compact failed: ${String(err)}`)
      }
    })
    return result
  })
}
