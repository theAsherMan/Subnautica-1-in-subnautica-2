# Context compaction of the main agent (Claude Code mod)

Pass-1 text: `git show 3449200:research/process/context_compaction.md`.

## Context compaction of the main agent (Claude Code mod, built 2026-11-28)
Mod `context-compactor` in `.claude/mods/context-compactor/` (hooks module `hooks/register.ts`), enabled for this project in `.claude/settings.json`
(`enabledPlugins: context-compactor@sn2-mods`). Main loop only; subagents keep their frontmatter `autoCompactWindow` (implementer 150k, investigator 500k).
- v0.3.0 (2026-11-29): on `turn.complete` of a main-loop turn (`e.agentId` absent, `e.reason === 'answer'`, not `isAborted`) with
  `$.session.usage().context.tokens >= 200000` (`LIMIT` at the top of `register.ts`) -> `$.clock.after(0, ...)` -> `$.command.run({ command: 'compact' })`
  (= the person typing /compact; queued until the session is idle; rejects if called directly inside the turn's hook, hence the timer). Log lines start `context-compactor:`.
- Use `$.command.run`, not `$.session.compact()`: the VS Code extension runs a headless SDK session, where `$.session.compact()` throws
  `not available in a headless (-p / SDK) session yet: compaction here runs inside a turn (a /compact prompt)`. `$.prompt.submit({ text: '/compact' })`
  is refused too (`a text beginning with / would run a command as the user; run one with $.command.run({ command })`). VERIFIED (2026-11-29, headless
  `claude -p --input-format stream-json` probe with `--plugin-dir`, LIMIT lowered to 1000: log `compacted at 43062 tokens`, `compact_boundary` in the output).
- Limit: it only compacts between turns; a single long turn can grow past 200k until it ends (the engine's own autocompact, per-model `/autocompact`
  = `auto` = model limit, still catches it).
- Why not the built-in setting: `modelSettings.<model>.autoCompactWindow` applies to subagents too, and agent frontmatter can only lower it, so
  a 200k window would cap the investigator's 500k. User chose the mod (2026-11-29).
- Status: unit tests PASS 2026-11-29 (`claude plugin test .claude/mods/context-compactor`, 4 tests); `claude plugin validate` passes.
  Live behaviour at 200k in a VS Code session UNTESTED (headless mechanism VERIFIED above).
- `claude` is not on PATH in Git Bash; use the bundled exe `~/.vscode/extensions/anthropic.claude-code-<ver>-win32-x64/resources/native-binary/claude.exe`.
- New machine: the marketplace is per user, so run once from the repo root: `claude plugin marketplace add ./.claude/mods`
  (the project setting then enables the mod). The plugin is read in place from the repo folder; edits apply at the next session start.

Dead ends:
- v0.1.0 (2026-11-28): also compacted mid-turn at 200k by `$.turn.abort` + compact + `$.prompt.submit` "continue", and at turn end >150k.
  FAILED (2026-11-29, user report): did not work in real sessions (symptom not recorded; most likely the same headless `$.session.compact()` error as v0.2.0); replaced. `git show 7221ba9:.claude/mods/context-compactor/hooks/register.ts`.
- v0.2.0 (2026-11-29): `$.session.compact()` retried every 1 s from `turn.complete`. FAILED (2026-11-29): VS Code session logged
  `gave up compacting: HooksError: ... $.session.compact: not available in a headless (-p / SDK) session yet`.
