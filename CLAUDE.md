# Subnautica 1 → Subnautica 2 project

Long-term goal: render the entire Subnautica 1 map inside Subnautica 2, as a UE4SS mod. `build_idea.md` holds the project owner's notes for later — background only;
do not start work from it unless asked.

## Before doing anything
Read `research/README.md` (folder map, rules for notes), `research/status.md` (state of play, open next steps), then `research/process/core_rules.md` (edit → install → relaunch → test loop,
UE4SS Lua rules, crash rules). Then read the README.md of the folder your task touches (`process/ crashes/ sn2/ terrain/ features/ sn1/ code/`) and only the files it lists for the task. Do not rediscover what they already record — re-verify only when
something contradicts them or the game has been updated (check the build in `<GameDir>\version.txt` against CL-131439).

## Machine paths come from `local.config`
This repo is shared; never write a personal name or machine-specific path into tracked files. Paths are placeholders, resolved from the git-ignored
`local.config` (template `local.config.example`): `<GameDir>` = `SN2_GAME_DIR`, `<Workspace>` = `SN2_WORKSPACE` (reports, crashes, save_backups, install
bundle — outside git), `<ModkitDir>` = `SN2_MODKIT_DIR`, `<RepoDir>` = this repo. Read `local.config` to get the real values on the current machine.
If it is missing, ask the user for the paths and create it.

## Where the code lives
- Lua mods: `src/mods/<Mod>/Scripts/main.lua` (SN2BugShot = F1 bug report, SN2Tadpole = F4, SN2AutoTest + SN2Census = test-only; old SN2WorldProbe/SN2IntroProbe/SN2WorldLevel deleted 2026-11-23, recover with `git show 40820f3:src/mods/<Mod>/Scripts/main.lua`). Terrain is done by the modkit mod `SN2Terrain` (`src/modkit`); the old Lua terrain mod SN2TerrainEdit was deleted 2026-11-16 (recover with `git show e30f3d0:src/mods/SN2TerrainEdit/Scripts/main.lua`). Shell/Python tools: `src/tools/` (all source `src/tools/sn2_env.sh` for paths).
  `src/tools/bin`, `downloads`, `sn2_packaged_files.txt` are gitignored. Code map: `research/code/README.md`.
- Import SN1 terrain: say "import <area>" -> skill `import-area` -> `bash src/tools/sn1_import_area.sh "<area>" [--dry-run]` (resolve cells, extract, seam check, editor import, cook, in-game check; `research/terrain/import.md` "Import an area").
- Launch: `bash src/tools/launch_game.sh` (adds `-OverridePlayerStart=Shallows` = intro skipped, empty hotbar; no mod involved). It is a heavy action that holds the lock until the tester quits the game; with installs: `bash src/tools/heavy_action.sh --what game --timeout 14400 --detach -- 'bash src/tools/install_mod.sh <Mod>' 'bash src/tools/launch_game.sh'`.
- Install: `bash src/tools/install_mod.sh <Mod>`. UE4SS reads Lua only at game launch — a full quit + relaunch is required
  (`bash src/tools/relaunch_on_exit.sh --install <Mod>` in the background, then ask the tester to quit: it queues for the lock, installs, relaunches). Save backup: `bash src/tools/backup_saves.sh`.
- Watch results with the Monitor tool on `bash src/tools/watch_log.sh`; re-arm it after expiry and after any session restart.
- SN1 vs SN2 comparison samples: `samples/<biome>/<shot>/{SN1,SN2}/` (picture + info.json each). When the user says **"use the samples"**, follow
  `samples/README.md` step by step (take the prescribed SN2 photos with one autotest run, `src/tools/samples.py` import + analyze, write each
  `analysis.md`, record the result in `research/`). New SN1 references come from the SN1Inspector `capture` verb: either an automated run (`src/tools/sn1_run.sh` with a capture script,
  heavy job, takes the lock) or `src/tools/sn1_live.py capture` in an SN1 session the user started. Capturing them is the agent's job; the user need not do it.
- Modkit (Unreal editor) work: `src/modkit/` — editor Python scripts in `scripts/`, runner `tools/ue_run.py` (runs them inside the open editor),
  `tools/cook_install.sh <Mod> <ChunkId>`, `tools/launch_editor.sh` (opens the editor; use it instead of double-clicking `Launch-Editor.cmd`), editor add-on source `plugins/SN2GraphTools` (copied into the modkit project). See `research/code/modkit_setup.md`.
- Static analysis: `src/tools/static_analysis.sh` = a conversation with the `static-analyst` agent (Fable, medium, read-only) about the installed SN1/SN2
  game code. Investigator only (rules in `.claude/agents/investigator.md`); the planner does not use it. Recipe: `research/process/static_analysis.md` "Static analysis".

## Parallel sessions: one heavy job at a time
RAM allows only one of these at a time: the game, the modkit editor, a cook, Subnautica 1 (any SN1 launch, incl. `sn1_run.sh`), or the SN1 builder / terrain extractor. Several sessions may run at once, so they share one heavy lock. **You never take or release it by hand: declare the heavy work up front as a heavy action** (user rule 2026-11-30):
  `bash src/tools/heavy_action.sh --what <game|editor|cook|sn1|...> --timeout <claim s> [--wait <queue s>] [--note T] -- '<step 1>' '<step 2>' ...`
  It takes the lock, runs the steps in order, keeps the lock only while what the steps started still runs (game, editor), then closes it and releases, also on claim timeout, `heavy_action.sh end`, Claude session end, an editor idle 20 min, or a crash. Run it with `run_in_background` (it lasts as long as its steps). `heavy_lock.sh acquire` by hand is refused (exit 7).
- This list is the single source of truth: `research/process/heavy_lock.md` and the agent files in `.claude/agents/` point here instead of copying it. When you change it, also update `SN2_HEAVY_PROCS` in `src/tools/heavy_lock.sh` (the process-name prefixes the lock counts as heavy work), and make sure the new job's launcher script calls `heavy_enter` (`src/tools/heavy_enter.sh`).
- Check `bash src/tools/heavy_action.sh status` before planning heavy work.
- Static analysis (`static_analysis.sh`) is not a heavy job: it only reads, never takes the lock, and may run while another session holds it.
- The heavy tools (launch_game, install_mod, launch_editor, cook_install, autotest, autotest_retry, sn1_run, sn1_import_area, burst, gc_ab_test) called directly wrap themselves into a one-step action, so their usual command lines still work (busy: exit 4 or 2; `SN2_LOCK_WAIT=<s>` queues). `launch_game.sh` / `launch_editor.sh` return once the launch is sent; their detached action holds the lock until the game / editor exits.
- Interactive editor work: open it with `launch_editor.sh` (or as a step), then call `python -I src/modkit/tools/ue_run.py ...` as often as needed; from the session that opened it, ue_run attaches by itself. Any other command inside your open action: `heavy_action.sh attach -- <cmd>`. Finish with `heavy_action.sh end` (quits the editor cleanly, releases).
- Nesting is safe: a heavy tool or a `heavy_action.sh` call made inside an action (as a step or attached command) runs inline under that action's lock; it never queues behind it.
- To wait for the lock, give the action `--wait <s>` (FIFO queue); do not poll. Never `heavy_action.sh end --force` / `heavy_lock.sh release --force` another session's work unless the user says so.
- Install your mods right before you launch, in the same action (the game folder is shared between sessions). Details: `research/process/heavy_lock.md`.

## Working with the tester
- The tester (the person at the PC) plays and presses the in-game keys; you cannot. Give the exact key, where to be, and what should happen. Ask what is visible — the log only proves calls ran.
- Game console commands are disabled in the test save — build test actions (teleport, spawn) into the Lua mods.
- Keep tests non-destructive: in-memory changes only; run `bash src/tools/backup_saves.sh` (copies `%LOCALAPPDATA%\Subnautica2\Saved\SaveGames\` to
  `<Workspace>\save_backups\<timestamp>\`) before anything that could reach a save.
- The finished mod must not keep hidden Subnautica 2 terrain in RAM — prefer destroy / never-load over hide.

## Keep the research log current (required)
The `research/` folder is the project's memory between sessions. Update it **as you go, in the same turn as the finding**, not at the end:
- New fact, recipe, class/property name, path, signature or gotcha → add it to the matching file (`sn2/` game systems and assets, `terrain/`, `features/`, `sn1/`,
  `code/` mods and modkit, `process/` tooling, `crashes/`). Create a new file only for a genuinely new area, in the matching folder,
  and list it in that folder's README.md. A hook lints each note you edit right after the edit and returns its errors to you
  (broken links, README listing, OPEN lines): fix them at once; your turn cannot end while they remain.
- **Open topics** get ` — OPEN (YYYY-MM-DD)` (date opened) at the end of their heading, and exactly one line in `research/status.md` "Next steps"
  that points at that heading. The lint checks both directions. On closing, remove the tag and the status.md line, then condense.
  Full rule: `research/README.md` "Open topics".
- **Size is not your job.** After your edits the background **condenser** agent condenses and splits any note you touched that is
  over the size limit. Its report of what moved where is delivered to you. See `research/README.md` "Lint and size: the condenser".
- Every claim carries a status: **VERIFIED (date)** = seen in game, **LOGGED (date)** = log says it ran but effect unconfirmed, **UNTESTED**, **FAILED (date)** with the reason.
  Only upgrade a status with new evidence; never mark something VERIFIED on log output alone. Static analysis is information, not evidence:
  its claims stay **UNTESTED (static analysis <date>, <conversation folder>)** until a test confirms them.
- Failures and dead ends are worth recording (what was tried, the exact error text, why it failed) so they are not retried blindly.
- **Condense once solved.** While a problem is open (OPEN-tagged), keep the full working notes. When it is solved, or an approach is replaced:
  - Rewrite its section as the current recipe or state, with statuses.
  - Shorten each failed attempt to one line in a "Dead ends" list: date, what was tried, exact error or symptom, why it failed (keep **FAILED (date)**).
  - Delete run-by-run narratives, superseded plans and "Update:" / "superseded by" chains. Keep a run ID only where it is the evidence for a current claim.
  - Keep section headings that other files link to, or update those links.
  - Removed text stays in git history; when it may still help, add a pointer such as `git show <commit>:research/<file>`.
- When a test changes what works, update the "State of play" table and "Next steps" in `research/status.md`.
- Write for the implementer: exact paths, class/function names, signatures, code snippets, numbers. No narrative for the tester.
- Raw dumps go to `<Workspace>\reports\`; crash dumps to `<Workspace>\crashes\` (record cause + rule in `research/process/core_rules.md`, "Crashes").
