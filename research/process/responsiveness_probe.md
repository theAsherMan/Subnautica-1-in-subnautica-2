# Responsiveness probe (PC lag watch while agents work)

Why (user, 2026-12-02): after an 8 h autonomous session the PC was too laggy to use and needed a forced shutdown. The probe measures,
every 10 minutes while agents work, how fast the desktop answers a real mouse click; any lag over 10 s is investigated by a Fable agent.

## Tools
- `src/tools/resp_probe_app.py <log>`: Tk window "SN2 responsiveness probe" (topmost, DPI aware, at 200,200) with buttons **ping**
  (logs `ping`, shows "pong" with a forced repaint, logs `pong`) and **close** (logs `close`, exits). Logs `ready` with both button
  centres in screen pixels once laid out, and `press_ping` / `press_close` with the screen point of the press event Windows delivered.
- `src/tools/resp_probe.py [--every 600] [--limit 10] [--phase-timeout 120] [--out DIR]` (default out `<Workspace>/reports/responsiveness/`):
  per cycle launches the app and measures **boot** (launch -> window visible + `ready`), **ping** (button release -> `pong` logged),
  **close** (button release -> process gone). Clicks are real OS input: the cursor glides to the button, `user32.mouse_event` down/up
  (same input stream as a physical mouse; Windows hit-tests and queues them), cursor glides back. It clicks only if `WindowFromPoint`
  at the button belongs to the probe window (never clicks another app; "covered" is logged, not an alert). One JSON line per cycle in
  `probe.jsonl` (free RAM, commit, `limit_s`, the three lags, press points). Lag > `--limit` or a phase timeout = ALERT: writes
  `alert_<ts>.txt` (top CPU over 2 s, top private memory, CPU / Available MBytes / Pages Input / Page Reads / disk idle + queue,
  `heavy_action.sh status`) and exits 3 (loop mode stops so the watching agent is notified).
- **User-activity guard (2026-12-02, user question "what if the mouse is steering the character"):** before anything happens (no window, no
  cursor move) the driver waits until `GetLastInputInfo` shows no keyboard / mouse input for `--idle` s (default 60), checking every 5 s; if
  the user stays active for `--idle-wait` s (default 300) the cycle is logged `skipped` (exit 4 one-shot). Reason: a click while gaming
  would take focus from the game, the glide could jerk the camera, and a raw-input game would also see the injected click. VERIFIED
  (2026-12-02): `--idle 99999 --idle-wait 6` -> skipped, nothing shown; `--idle 0` -> normal cycle.
- Run: `python -I src/tools/resp_probe.py --every 600` with Bash `run_in_background`; on exit 3 start a Fable investigator on the alert
  file + `probe.jsonl`, then restart the loop. Not a heavy job (no lock).

## Results
- First mapping bug (2026-12-02): `ready` was logged before Tk laid out the window (buttons at 0,0); the covered-window guard refused the
  click (the point was VS Code). Fixed: `ready` waits until both buttons are mapped.
- Test cycles VERIFIED (2026-12-02, idle PC, `probe.jsonl` 20261202_162203): boot 0.16 s, ping 0.005 s, close 0.017 s; press events at
  the button centres (388,337 / 388,389). Alert path tested with `--limit 0.01` (exit 3, snapshot written; those lines have `limit_s` 0.01).
- Fullscreen check (2026-12-02, user request): both games run borderless (SN2 `GameUserSettings.ini` `FullscreenMode=1`, SN1 Unity
  FullScreenWindow). Stand-in borderless fullscreen window (focused; plain and `-topmost`): probe window shown on top, presses on the button
  centres, boot 0.16 s, ping 0.005 s, close 0.014 s. VERIFIED (2026-12-02, stand-in only). Real SN2 check not run: Steam was updating the
  game (launch did not start, `heavy_action` game-162432-7568). Exclusive fullscreen untested (neither game uses it).
