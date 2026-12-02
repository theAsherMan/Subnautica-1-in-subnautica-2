# Process and tooling

How to run things: the loop, the heavy lock, autotest, tools.

- [ue4ss_lua_facts.md](ue4ss_lua_facts.md) — Water A/B and builder-probe Lua facts (from core_rules).
- [core_rules.md](core_rules.md) — Always: edit, install, relaunch loop, user protocol, UE4SS Lua rules, crash table.
- [autotest.md](autotest.md) — Running autotest: harness, plan format, hidden-desktop default, mandatory timeouts, retry policy.
- [autotest_input.md](autotest_input.md) — Screen-identity menu navigation (OS mode) and engine input mode (default): widget chains, death/respawn, FocusGuard.
- [autotest_input_dead_ends.md](autotest_input_dead_ends.md) — Failed input approaches (one line each).
- [autotest_menu_path.md](autotest_menu_path.md) — OS-mode input facts, menu path by hand with click coordinates, lobby calls from Lua.
- [autotest_saves.md](autotest_saves.md) — SN2 save system, test-world cleanup rules and implementation.
- [autotest_hidden_desktop.md](autotest_hidden_desktop.md) — Hidden desktop mechanism, holder, capture, dialog dismissal, run 4 results.
- [autotest_startup.md](autotest_startup.md) — Start-up hang, Steam launch, start-up speed-up phase table.
- [bug_reports.md](bug_reports.md) — F1 bug report popup (paused) and its collector.
- [burst.md](burst.md) — Burst comparison tool for screenshots.
- [condenser.md](condenser.md) — Background condenser agent that fixes oversized research notes: hook, runner, report delivery (maintainers only).
- [context_compaction.md](context_compaction.md) — Claude Code mod that compacts the main agent context.
- [heavy_lock.md](heavy_lock.md) — Before heavy jobs: heavy actions (`heavy_action.sh`, declare the steps up front), recipes, parallel sessions.
- [heavy_lock_internals.md](heavy_lock_internals.md) — When changing or debugging the lock scripts: `heavy_lock.sh` commands and state, heavy process names, band mod, dead ends.
- [offline_tools.md](offline_tools.md) — Offline tools (repak, retoc, modkit, packaged file list).
- [responsiveness_probe.md](responsiveness_probe.md) — PC lag watch: real-click probe app every 10 min, alert snapshot, Fable investigates lags > 10 s.
- [static_analysis.md](static_analysis.md) — Investigator conversations with the static analyst.
