# Responsiveness probe (PC lag watch while agents work)

Why (user, 2026-12-02): after an 8 h autonomous session the PC was too laggy to use and needed a forced shutdown. The probe measures
how fast the desktop answers a real mouse click after each piece of heavy work and every 10 lock-free minutes; any lag over 10 s is
investigated by a Fable agent.

## Tools
- `src/tools/resp_probe_app.py <log>`: Tk window "SN2 responsiveness probe" (topmost, DPI aware, at 200,200) with buttons **ping**
  (logs `ping`, shows "pong" with a forced repaint, logs `pong`) and **close** (logs `close`, exits). Logs `ready` with both button
  centres in screen pixels once laid out, and `press_ping` / `press_close` with the screen point of the press event Windows delivered.
- `src/tools/resp_probe.py` (one run) / `--watch` (default out `<Workspace>/reports/responsiveness/`): per run launches the app and
  measures **boot** (launch -> window visible + `ready`), **ping** (button release -> `pong` logged), **close** (button release -> process
  gone). Clicks are real OS input: the cursor glides to the button, `user32.mouse_event` down/up (same input stream as a physical mouse;
  Windows hit-tests and queues them), cursor glides back. It clicks only if `WindowFromPoint` at the button belongs to the probe window
  (never clicks another app; "covered" is logged, not an alert). On close the app calls `SetForegroundWindow` on the window that had the
  focus before (a running game keeps focus; `focus_restored` in the record).
- **Record per run (for the Fable investigator):** one JSON line in `probe.jsonl`, also for skipped runs: the three lags, `error`,
  `triggers` (event, action id, what, details: step number, rc, duration, command), `lock` (holder at run time), free RAM, commit,
  `top_mem` (top 8 processes by working set), idle times, press points. Lag > `--limit` (10 s) or a phase timeout = ALERT: also writes
  `alert_<ts>.txt` (top CPU over 2 s, top private memory, CPU / Available MBytes / Pages Input / Page Reads / disk idle + queue,
  `heavy_action.sh status`) and exits 3. Memory load ≥ `--ram-alert` (95 %) is also an ALERT, even on a run skipped because the user is active (`ram_alert` field).
  Added 2026-12-04 after the 17:35 run logged 99 % (uaa.exe 21.8 GB, lock free) only as "skipped". UNTESTED.
- **When it runs (`--watch`, user rule 2026-12-04):** (1) after every finished piece of heavy work: each step of a heavy action
  (`step_end`), the end of the hold on what the steps started (`hold_end`: game / editor exited or closed) and each attached command
  (`attach_end`: `heavy_action.sh attach`, auto-attached `ue_run.py`). `heavy_action.sh` / `ue_run.py` append these to
  `<Workspace>/locks/events.log` (tab-separated: epoch, event, action id, what, details); events within `--grace` s (5), or that arrive
  while a run waits for the user to be idle, share one run. (2) On lock release (detected from `heavy.info` disappearing or its owner
  process dying). (3) Every `--every` s (600) of lock-free time: the timer starts at the first run after the lock was let go; while the
  lock is held there are no periodic runs. Nested steps (heavy tools called inside a step) do not emit events; their parent step does.
- **User-activity guard (2026-12-02, user question "what if the mouse is steering the character"):** before anything happens (no window, no
  cursor move) the driver waits until `GetLastInputInfo` shows no keyboard / mouse input for `--idle` s (default 60), checking every 5 s; if
  the user stays active for `--idle-wait` s (default 300) the run is logged `skipped` (exit 4 one-shot). Reason: a click while gaming
  would take focus from the game, the glide could jerk the camera, and a raw-input game would also see the injected click. VERIFIED
  (2026-12-02): `--idle 99999 --idle-wait 6` -> skipped, nothing shown; `--idle 0` -> normal cycle.
- Run: `python -I src/tools/resp_probe.py --watch` with Bash `run_in_background`, before heavy work; it exits only on an alert (3).
  Then start an investigator with model fable, pointing it at the alert file and `probe.jsonl` (the runs before the alert, with their
  triggers, show which heavy step preceded the lag), and restart the watcher at once. Not a heavy job (no lock).

## Results
- First mapping bug (2026-12-02): `ready` was logged before Tk laid out the window (buttons at 0,0); the covered-window guard refused the
  click (the point was VS Code). Fixed: `ready` waits until both buttons are mapped.
- Test cycles VERIFIED (2026-12-02, idle PC, `probe.jsonl` 20261202_162203): boot 0.16 s, ping 0.005 s, close 0.017 s; press events at
  the button centres (388,337 / 388,389). Alert path tested with `--limit 0.01` (exit 3, snapshot written; those lines have `limit_s` 0.01).
- Fullscreen check (2026-12-02, user request): both games run borderless (SN2 `GameUserSettings.ini` `FullscreenMode=1`, SN1 Unity
  FullScreenWindow). Stand-in borderless fullscreen window (focused; plain and `-topmost`): probe window shown on top, presses on the button
  centres, boot 0.16 s, ping 0.005 s, close 0.014 s. VERIFIED (2026-12-02, stand-in only). Real SN2 check not run: Steam was updating the
  game (launch did not start, `heavy_action` game-162432-7568). Exclusive fullscreen untested (neither game uses it).

## Overnight lag 2026-12-01 — OPEN (2026-12-02)
Result of the Fable investigator (2026-12-04, event logs + editor / script logs; raw extract `<Workspace>/reports/20261204_lag_20261201_eventlog_raw.txt`):
- **Not overnight: about 9 min of thrash.** The PC was shut down 22:50-22:52 (Winlogon 4005, logoff, Kernel-Power 42) and stayed off until 06:32 (Kernel-General 1 clock jump). VERIFIED (2026-12-04, System / Application event logs).
- **Cause: the import's state script ran RAM out.** `sn1_import_area.sh CragField` (`<Workspace>/reports/sn1import_cragfield_20261201_222217.log`): a fresh editor leaves 6.2-6.6 GB free; `src/modkit/scripts/sn1terrain_state.py` `load_asset`s every tile mesh of every set (500 meshes, 33 sets) and private memory only grows despite `collect_garbage()`: 10417 MB at 22:41:10, 14999 MB (working set 7663) at 22:43:47; the editor logged "AssetCompile memory estimate is greater than available" from 22:42:57; its last trivial step took 4 min 05 s (0.2 s in the bloodKelp run). Pagefile only on the HDD `D:` (15360 MB), RAM 16327 MB. LOGGED (2026-12-04; thrash inferred from the working-set drop and stall, no sampler ran). Every 12-01 editor session that ran the state script logged the same warning.
- Ruled out (2026-12-04): editor frozen overnight (PC off); claim timeout failure (deadline 04:22, PC off at 22:52); disk errors / C: full (no events); commit limit (no 2004 events). The script was killed by the logoff 2 min 44 s after its last line, not stuck in `quit_editor_wait`. Kernel-Power 41 / 6008 belong to the 06:32 boot: the user powered on, the PC still behaved weirdly, the user cut power at 06:33:41 (user, 2026-12-04). That boot was a Fast Startup resume (Kernel-Boot 27 BootType 1, valid hibernation file), so the kernel / driver state of the 22:43 episode came back; the 16:09 cold boot cleared it. Recovery rule: after such an episode use Restart (always a full boot), not Shut down.
- **The 2026-12-04 fixes:** the session `ram_watch` kill (< 400 MB free) would have stopped the thrash, but the state script would then fail on every run (UNTESTED). `timeout 1800` kills only the client, the editor keeps running the script. `remote_execution.py` `_receive_message` `recv` has no timeout (lines 451-466), so `timeout` on the client is the only bound.
- **Fixes applied 2026-12-04 (UNTESTED until the next import passes the state, stamp and quit stages):** (1) `sn1terrain_state.py` is incremental: `sn1_import_area.sh` writes `<Workspace>/sn1_import/state_request.json` `{"check": [this run's sets], "full": false}`; other sets whose actor count matches the previous `state.json` keep their flags without a mesh load (`"carried": true`); `SN1_STATE_FULL=1` or no request file = full check. (2) `sn1_import_area.sh`: `ram_stop_check` fails on `$SWFLAG.low` after the state script and the stamp check; a RAM stop or a failed / timed-out state script sets `QUIT_FAILED=1` (cleanup kills the editor at once); `timeout` on every remaining `ue_run.py` call. Open: (3) user decision, pagefile on the SSD (C: has 8.9 GB free).
