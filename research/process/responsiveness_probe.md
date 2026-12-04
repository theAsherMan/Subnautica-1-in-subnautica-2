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
  `heavy_action.sh status`) and exits 3.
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
The PC was too laggy to use after the 2026-12-01 session; the user force-shut it down (time not recorded). Evidence so far (2026-12-02):
- Last pipeline: `sn1_import_area.sh CragField` (`<Workspace>/reports/sn1import_cragfield_20261201_222217.log`). All 3 sets imported
  (free RAM before the sets 6247, 5135, 4253 MB; the headroom restart did not fire, 4253 > 2048 + 2000), `state.json` written 22:48:19.
- Editor log (`<ModkitDir>/Subnautica2-Project/Saved/Logs/Subnautica2.log`) ends at 22:48:54 local, frame counter 50 -> 51 in about
  1 min after the state script: the editor froze. The stamp check at 22:48:37 got `NO EDITOR FOUND` (remote execution did not answer).
- The script then sat in `quit_editor_wait` and logged nothing more. The RAM guard (`ram_watch`) runs only during each set, so nothing
  watched memory after the import sets. Hypothesis (UNTESTED): the frozen editor kept or grew its ~10-12 GB private memory and the PC
  paged (pagefile on the HDD `D:`), which matches the gc_watchdog paging notes.
- A System event-log query (IDs 41, 6008, 2004 Resource-Exhaustion, 2026-12-01 22:30 to 12-02 16:00) returned nothing; re-check, a forced
  shutdown should leave 41 / 6008.
- Probable hang point (from the code, 2026-12-04): the quit request in `quit_editor_wait` (`ue_run.py -c quit_editor()`) had no time
  limit. A frozen editor that still accepts the remote-execution connection blocks it forever, so the 900 s `QUIT_MAX` loop never started.
- Fixes applied 2026-12-04 in `src/tools/sn1_import_area.sh` (UNTESTED): `timeout 120` on every quit request; `timeout 1800` on the
  state script and the stamp check; a second `ram_watch` for the whole editor session (`session_watch_start` after the editor launch,
  stopped after the final quit and in `cleanup`): quit request under 2048 MB free, kill under 400 MB.
- Next: a Fable investigator on this evidence (the cause is not confirmed). The fixes count as VERIFIED only after an import run that
  passes the state, stamp and quit stages with them in place.

