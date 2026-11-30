# Condenser: background lint and size fixing of research notes

For maintaining the mechanism only. Writers need nothing from this file (`research/README.md` "Lint and size: the condenser").
The procedure the condenser follows exists only in `.claude/agents/condenser.md` (Sonnet, effort medium); change it there.

## How it works (VERIFIED 2026-11-30)
- **Hook** `src/tools/research_lint_hook.py`, wired in `.claude/settings.json`: `pre` on PreToolUse Write|Edit|MultiEdit (timeout 2760 s),
  `post` on PostToolUse for every tool, `prompt` on UserPromptSubmit, `stop` on Stop, `substop` on SubagentStop.
- **Lint lines are split (user, 2026-11-30): size → condenser, everything else → the editing agent at once.** Size lines are those
  matching `condenser.SIZE_RE` (`is_size_line`): note or `##` section over the limit, OVERSIZE label, stale label. All other lines
  (broken links and headings, README listing, OPEN ↔ status.md, CR/C1, image size) are the writer's: it knows what it meant.
- **Writer feedback:** `post` after a writer's Write/Edit/MultiEdit under `research/` runs `research_lint.py` (about 0.15 s) and
  returns its non-size lines in or pointing at the note with exit 2 ("fix these now"). Size lines are not shown to the writer.
- **Turn-end check (user, 2026-11-30):** `post` also records the note in `edited/<session>.json` (per agent, this turn). On `stop` /
  `substop` the hook lints once; non-size ERROR lines naming those notes (minus notes an active condenser run holds) refuse the turn end
  (`{"decision": "block", "reason": errors}`). An allowed turn end clears the record, then `mark_ready` as below.
- **Condenser turn-end check (user, 2026-11-30):** its `stop` is refused while its batch notes (`active.json` "notes") or notes it
  wrote have a size ERROR (over 25 KB, no label), or another ERROR naming them that was not in the lint run that started the batch
  (`active.json` "baseline", compared without line numbers). Its way out of an impossible condensation is the OVERSIZE label
  (agent file, Procedure step 5): it turns the size error into a warning, so its session is not reopened again and again.
- **Safety net for both:** after `STOP_BLOCK_MAX` = 3 refusals in one turn the agent is let go (`STOP LET GO` in the log, errors listed).
- **Noting for the condenser:** the same `post` calls `condenser.queue([note], by={session, agent})`. One queue entry per note: `last_edit`, and `editors`
  (`"<session>|<agent_id or main>"` → done flag). All edits of a note merge into that entry, so several revisions make one job.
  An editor that edits again counts as active again.
- **Trigger:** a note is ready when every editor's turn has ended (`stop` / `substop` → `condenser.mark_ready`), or its last edit is
  `QUIET_S` = 30 s old. Then the runner runs `research_lint.py` **once** and passes each ready note's own size lines (`issues_for`)
  to the condenser. With none it logs `SKIP` and starts no agent. Writer errors are never passed on (turn-end check above).
- **Condenser session** (env `SN2_CONDENSER=1`): `post` lints at once after each of its edits and returns errors and warnings for that
  note (exit 2). It notes nothing and is never held.
- **Runner** `src/tools/condenser.py run`, started detached by `queue` (Windows `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`, plus
  `CREATE_BREAKAWAY_FROM_JOB` when allowed). It outlives the hook. Only one runner at a time across sessions (`runner.lock` holding a PID;
  a dead PID's lock is taken over). It takes all ready notes (others stay queued) and runs them in one headless
  `claude -p --agent condenser --model <frontmatter> --effort <frontmatter> --permission-mode acceptEdits` (cwd repo,
  `--add-dir <Workspace>`, `CLAUDECODE` removed). Allowed tools: Read/Grep/Glob/Edit/Write, read-only git, the lint, and read-only shell
  helpers (`cd grep tr wc diff sort head tail cat comm`). Limits: `RUN_TIMEOUT_S` 40 min, `STALL_S` 10 min without output → process tree killed.
- **Edits wait during a run; queued runs go first** (user, 2026-11-30). The `pre` hook holds a writer's Write/Edit under `research/`
  while `busy()`: a run is active (`active.json` with a live PID), or a live runner has a *ready* note queued. A queued note that is not
  ready yet holds nothing. The runner writes `active.json` before it takes a batch out of the queue, so no edit slips in between two runs.
  Polls 1 s, gives up after `HOLD_MAX_S` 45 min. The edit is never refused for the hold; the writer is not told. Logged `HELD <tool> of <note> for N s`.
- **Stale guard:** `post` records when each agent last read or wrote a note (`seen/<session>.json`). The condenser's edits are recorded in
  `condensed.json`. After any hold, `pre` denies an edit of a note the condenser changed after that agent last saw it, with Claude Code's
  own text (`condenser.STALE_MSG`: "File content has changed since it was last read. … Call Read on this file to refresh, then retry the
  edit."). The agent then re-reads, as with any file changed under it. Needed because Claude Code's Edit still applies to a changed file
  when its `old_string` matches (only Write refuses), see the tests below. Logged `STALE <tool> of <note> denied`.
- **No repeat size runs:** `state.json` stores each note's size after its run. Size lines for a note not grown by more than
  `REQUEUE_GROWTH` = 1 KB since are dropped, so a note the condenser could not shrink (e.g. OVERSIZE-labelled) does not start a run on every edit.
- **Report back:** the agent's final message (format in the agent file: `moved:` / `condensed:` lines) goes to
  `inbox/<session>/<run>__<agent_id|main>.md` for every editor of a note in the batch. The hook delivers it as `additionalContext` on that
  agent's next tool call (PostToolUse) or, for the main agent, on its next prompt (UserPromptSubmit), then moves it to
  `delivered/<session>/`. On SubagentStop, that subagent's waiting reports are re-addressed to `main`. A failed or killed run also sends a short report.
- Hook input fields (VERIFIED 2026-11-30, headless debug dump with `SN2_HOOK_DEBUG=<file>`): a subagent's PostToolUse carries `agent_id`
  and `agent_type`; the main agent's has neither; SubagentStop carries `agent_id`.

## Files and commands
- State in `<Workspace>/condenser/`: `queue.json`, `state.json`, `runner.lock`, `active.json`, `seen/`, `edited/`, `condensed.json`, `runner.out`,
  `condenser.log` (NOTED / TURN END / STOP BLOCKED / STOP LET GO / SKIP / RUN START / RUN END with exit, seconds, cost, changed files, any change outside the allowed
  files / HELD / STALE / DELIVERED), `runs/<ts>/` (`prompt.md`, `stream.jsonl`, `stderr.txt`, `result.json` with `permission_denials`,
  `changed`, `report`), `inbox/`, `delivered/`.
- `python -I src/tools/condenser.py status | queue <note>... | all | run | linecheck <note> <file>...`. `all` notes every note with a
  size line. `linecheck` prints the lines of the committed note (git HEAD) found in none of the files; the condenser's "nothing
  lost" check (allowed in its session). Lines reworded by uncommitted writer edits before the run also show up there.
- Lint: `src/tools/research_lint.py` ends with a `NOTE` line saying fixing is the condenser's job. A note over 25 KB is an error unless it
  carries `> **OVERSIZE (date):** <reason>`; there is no exemption list.

## Test runs (2026-11-30)
- Delivery VERIFIED in headless haiku sessions with a fixed `--session-id`: a pre-placed `__main` report was quoted by the model after
  UserPromptSubmit ($0.012), and a report copied into the inbox mid-turn was quoted after the next PostToolUse ($0.005).
- End to end VERIFIED (size path), run `<Workspace>/condenser/runs/20261130_180458` (simulated writer Edit of
  `research/code/autotest_verbs.md`, 16281 bytes): 130 s, $0.65. It split out `research/code/autotest_verbs_water.md` (7458 + 9558 bytes),
  re-pointed one link in `research/features/sn2_water_lighting.md` and registered the new file. Nothing changed outside the allowed files,
  and the report reached the inbox. Five Bash calls were refused (a Python script writing a file; `grep`/`tr` line-loss checks); the
  read-only helpers were allowed afterwards.
- Trigger VERIFIED (hook calls, `condenser.log`): main + subagent `a1` edited `process/burst.md`. The `a1` turn end logged
  "other editors still active"; the main turn end made it ready, and the runner took it 2 s later (lint once → SKIP). A single editor
  that never ended its turn triggered 31 s after its edit.
- Hold VERIFIED: a real headless haiku Write under `research/` was held 21 s, then went through. A ready queued note with a live runner
  PID held an edit 6 s; a not-ready one held it 0 s. Non-research edits and the condenser's own session were never held.
- Stale guard VERIFIED in a real headless haiku session. Without the guard, a held Edit on a note changed during the hold applied anyway
  (old_string still matched, with only a "modified on disk" note), while a held Write was refused by Claude Code itself. With the guard,
  the held Edit was refused with `PreToolUse:Edit hook error: File content has changed since it was last read. …`, and the condenser's
  change stayed. Hook calls: read → condenser change → Edit was denied; read again → Edit was allowed.
- Lint split VERIFIED in this session's own edits: an Edit adding `research/process/<missing>.md` got
  `ERROR process/condenser.md:40: unresolved reference …` back at once (PostToolUse exit 2); the fixing Edit got nothing.
  Size lines are still only in the condenser batch (`issues_for`).
- Turn-end check VERIFIED with simulated hook calls (made-up sessions; a broken reference written into a note): post → exit 2;
  stop refused 3 times, the 4th let go (`STOP LET GO`); in a new session the label on that line let the stop through; a subagent's
  edit refused its `substop` but not the main agent's `stop`. Condenser side (env `SN2_CONDENSER=1`, test `active.json` with a dead
  PID, a 27 KB test note whose "not listed" error was in the baseline): stop refused for the size error only; after adding the
  OVERSIZE label, allowed; without it, 3 refusals then let go. A writer editing that note was shown and held to "not listed" only,
  never to size. **UNTESTED:** a real model turn (writer or condenser) reacting to the refusal.
- Backlog run VERIFIED 2026-11-30 (`condenser.py queue`, one note per run, runs `20261130_191233` … `_192216`): 5 notes, 70-351 s
  each, $3.23 total, lint 8 warnings → 0. features/biome_ambience.md 16560 → 6689, code/modkit_scripting.md 17042 → 12611,
  crashes/gc_watchdog_tools.md 18264 → 8110, crashes/gc_watchdog_stacks_2026-11-24.md 18685 → 8221,
  crashes/gc_watchdog_renderpipe_2026-11-25.md 41700 → 12970 (OVERSIZE label removed); 11 new files. `linecheck` afterwards: every
  flagged line was a heading, a re-pointed link or a split line. Problems seen: 22 Bash calls refused (chained `cd … &&`, pipes,
  `<(...)`; agent file now forbids chaining and names `linecheck`); an Edit of `.claude/agents/static-analyst.md` refused (edits under
  `.claude/` are not allowed in its session; agent file now says to report such links); a crashing msys `grep` left
  `grep.exe.stackdump` in the repo root (deleted). Stale refs the runs reported were fixed by hand (static-analyst.md, two
  `src/` comments, gc_watchdog.md "Related files").
- Not yet seen: delivery to a real subagent by `agent_id`, the SubagentStop re-addressing, and two sessions editing at once.
