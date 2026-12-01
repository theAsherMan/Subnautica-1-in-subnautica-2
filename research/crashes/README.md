# Crashes

Crash investigations. Open: the GC-watchdog crash (lobby to world) and the Deep-start crash in L_Main. Solved crashes are one-line rules in `process/core_rules.md` "Crashes".

- [gc_watchdog.md](gc_watchdog.md) — Lobby to world GC-watchdog crash: summary (H8 explanation), dead ends, next test.
- [gc_watchdog_instances.md](gc_watchdog_instances.md) — The 11 dated instances and the four ending variants (moved from the core_rules crash table).
- [gc_watchdog_plan_history.md](gc_watchdog_plan_history.md) — Old step 0b verbatim: hypotheses H1-H8 and every update.
- [crash_table_full.md](crash_table_full.md) — Full rows of the solved-crash table.
- [deep_start_crash.md](deep_start_crash.md) — OPEN: default (Deep) start crash in L_Main, AV READ 0x20 at exe+0x162AD90.
- [gc_watchdog_census_2026-11-24.md](gc_watchdog_census_2026-11-24.md) — Census and ON/OFF A/B diagnostic series, 2026-11-24.
- [gc_watchdog_logs_2026-11-23.md](gc_watchdog_logs_2026-11-23.md) — Purge-time log analysis and lobby object census.
- [gc_watchdog_renderpipe_2026-11-25.md](gc_watchdog_renderpipe_2026-11-25.md) — Render side: command dispatch, fence bundler state (H5), render command pipe (H6) and the H6 series.
- [gc_watchdog_sampled_crash_2026-11-25.md](gc_watchdog_sampled_crash_2026-11-25.md) — First sampled GC crash: not-ready objects, timeout semantics, blocked threads, IsFenceComplete pumping, candidate fixes.
- [gc_watchdog_vt_release_2026-11-25.md](gc_watchdog_vt_release_2026-11-25.md) — H7 series: a virtual texture release blocks the render thread; HDD, H8 hypothesis, disk counters.
- [gc_watchdog_io_queue_2026-11-26.md](gc_watchdog_io_queue_2026-11-26.md) — H8 series: IoStore queue scans, what the lobby reads, purge ends when the BelowNormal queue empties; dead ends.
- [gc_watchdog_vtprio_2026-11-26.md](gc_watchdog_vtprio_2026-11-26.md) — Fix directions; fix 1 (`r.VT.IOPriority_HighPagePri`) route analysis and setup attempts.
- [gc_watchdog_exe_analysis.md](gc_watchdog_exe_analysis.md) — Shipping exe analysis by byte reading (method) and the CL-131439 RVA map.
- [gc_watchdog_drain_2026-12-01.md](gc_watchdog_drain_2026-12-01.md) — 2026-12-01: drain model over 224 loads, memory-pressure check, recommended fix (ModActor cvars), dead ends.
- [gc_watchdog_dumps_2026-12-01.md](gc_watchdog_dumps_2026-12-01.md) — 2026-12-01 two more dumps: failure log text, abort path in engine source, fault site in the exe, render thread in the VT release.
- [gc_watchdog_stacks_2026-11-24.md](gc_watchdog_stacks_2026-11-24.md) — Per-thread CPU sampling and GameThread stack sampling of a slow purge.
- [gc_watchdog_purge_source_2026-11-25.md](gc_watchdog_purge_source_2026-11-25.md) — Engine source of the purge loop: not-ready busy-poll, timeout, render fences, per-class waits, run 3 timeline.
- [gc_watchdog_stack_series_2026-11-25.md](gc_watchdog_stack_series_2026-11-25.md) — All-thread stack series attempts (timeouts, screenshots) and boot-phase timings.
- [gc_watchdog_tools.md](gc_watchdog_tools.md) — GC-watchdog diagnosis tools: A/B harness `gc_ab_test.sh`, diag mode, `--vt-prio`, purge statistics, object census.
- [gc_watchdog_samplers.md](gc_watchdog_samplers.md) — Thread CPU and stack samplers of the game process and their analysers.
- [gc_watchdog_io_tools.md](gc_watchdog_io_tools.md) — Disk/IO counters and the IoStore request scanner + mapper (H8).
