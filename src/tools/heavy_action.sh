#!/usr/bin/env bash
# The ONLY way to use the heavy lock (game, modkit editor, cook, SN1, SN1 builder; list in CLAUDE.md "Parallel sessions").
# Declare the heavy work up front; the action takes the lock, runs the steps in order and always gives the lock back.
#
#   bash src/tools/heavy_action.sh [run] --what <kind> --timeout <s> [options] -- '<step 1>' '<step 2>' ...
#     --what K        kind shown to other sessions: game | editor | cook | sn1 | sn1import | ...      (required)
#     --timeout S     the longest the action may hold the lock (claim timeout, counted from the grant)  (required, exit 8 without)
#     --wait S        how long to queue for the lock (default 0 = try once; FIFO behind earlier waiters)
#     --note T        free text shown to other sessions (status, heavy-lock band)
#     --then wait     (default) after the last step keep the lock while heavy processes the steps started still run
#                     (game, editor), until they exit; commands can attach meanwhile (see attach)
#     --then close    close whatever heavy process is still running right after the last step
#     --idle S        in the wait phase: close and release after S s without attached commands
#                     (default 1200 when an UnrealEditor.exe is open, otherwise off)
#     --keep-going    run the remaining steps after a failing step (default: stop at the first failure)
#     --detach        run the action in a detached process; this call prints its log until the steps are done (or it ended) and returns
#                     while the action keeps holding the lock in the wait phase (launch_game.sh / launch_editor.sh use this)
#     --busy-exit N   exit code when the lock is not granted (default 4)
#     --id NAME       action id ([A-Za-z0-9_-]); default <kind>-<HHMMSS>-<random>
#     Each step is one bash command line, run with bash -c in the caller's directory, with SN2_HEAVY_ACTION=<id> and
#     SN2_LOCK_OWNER=action:<id> exported (the tools see the lock as theirs and do not wrap themselves again).
#     Nested (run from a step or attached command of an action that holds the lock): the steps run inline under that action's
#     lock (no second action, no queueing behind the parent); only --timeout, --keep-going and --busy-exit apply.
#     Exit: 0 all steps ok | rc of the failing step | 4 (--busy-exit) lock not granted | 3 caller's session gone | 8 no --timeout
#           | 124 claim timeout hit | 125 lock lost | 130 ended by `end` during the steps | 131 Claude session gone | 143 signal | 2 usage
#   bash src/tools/heavy_action.sh attach [--id ID] -- <command...>
#     Run one command inside an action that is in its wait phase (e.g. install a mod, a cook while the editor is open). Without --id:
#     the action holding the lock. Only the session that started the action may attach (SN2_ATTACH_ANY=1 overrides).
#     ue_run.py needs no attach: from the starting session it attaches by itself while the action waits on an open editor.
#   bash src/tools/heavy_action.sh end [--id ID] [--wait S] [--force]
#     Finish an action now: stop a running step, close the heavy processes it started (editor: quit_editor first, up to
#     SN2_EDITOR_QUIT_MAX s), release. Returns at once unless --wait S. --force = another session's action (ask the user first).
#   bash src/tools/heavy_action.sh status        heavy_lock status + every live action
#
# The lock can not be left dangling: the action is its owner (owner_pid = this wrapper process). It releases at the end of the steps
# (or when the processes it started exit), at the claim timeout, on `end`, when its Claude session (CLAUDE_PID) is gone, after --idle,
# and on TERM/INT/HUP. If the wrapper is killed outright, the lock is free at once and the next acquirer closes the heavy processes the
# action recorded (<locks>/actions/<id>/owned). Everything heavy that runs while the action holds the lock counts as the action's.
# Log of a detached action: <locks>/actions/<id>.log (kept 7 days). Notes: research/process/heavy_lock.md.
# The whole script is one function called on the last line, so replacing the file (write temp + mv) never breaks a running copy.
heavy_action_main() {
. "$(dirname "$0")/sn2_env.sh"
HA_HERE="$(cd "$(dirname "$0")" && pwd)"
HL="$HA_HERE/heavy_lock.sh"
UE_RUN="$SN2_REPO/src/modkit/tools/ue_run.py"
LOCKS="${SN2_LOCK_DIR:-$SN2_WORKSPACE/locks}"
AROOT="$LOCKS/actions"
POLL="${SN2_ACTION_POLL:-2}"; RENEW_EVERY="${SN2_ACTION_RENEW:-20}"; SCAN_EVERY="${SN2_ACTION_SCAN:-5}"
EDITOR_IDLE="${SN2_ACTION_EDITOR_IDLE:-1200}"; EDITOR_QUIT_MAX="${SN2_EDITOR_QUIT_MAX:-900}"
EDITOR_RE="${SN2_ACTION_EDITOR_RE:-^UnrealEditor\.exe }"
EDLOG="${SN2_MODKIT_DIR:-}/Subnautica2-Project/Saved/Logs/Subnautica2.log"
mkdir -p "$AROOT"
find "$AROOT" -maxdepth 1 -name '*.log' -mtime +7 -delete 2>/dev/null

now() { date +%s; }
say() { echo "$(date +%H:%M:%S) $*"; }
pid_alive() { [ -n "$1" ] && tasklist //FI "PID eq $1" //FO CSV //NH 2>/dev/null | grep -q "\"$1\""; }
holder_owner() { sed -n 's/^owner=//p' "$LOCKS/heavy.info" 2>/dev/null | tr -d '\r' | head -1; }
info_get() { sed -n "s/^$2=//p" "$AROOT/$1/info" 2>/dev/null | tr -d '\r' | head -1; }
kill_tree() { local wp; wp="$(cat "/proc/$1/winpid" 2>/dev/null)"; [ -n "$wp" ] && taskkill //F //T //PID "$wp" >/dev/null 2>&1; kill "$1" 2>/dev/null; return 0; }
usage() { sed -n 2,40p "$0"; }
# <locks>/events.log: one line per finished piece of heavy work, read by the responsiveness watcher (resp_probe.py --watch), which
# probes the PC's responsiveness after each one. Tab-separated: epoch, event (step_end|hold_end|attach_end), action id, what, details.
ev() { printf '%s\t%s\t%s\t%s\t%s\n' "$(now)" "$1" "$2" "$3" "$(printf '%s' "$4" | tr '\t\r\n' '   ' | cut -c1-300)" >> "$LOCKS/events.log" 2>/dev/null; return 0; }

# ---------------------------------------------------------------- run
ai_write() { local k tmp="$AD/info.tmp"; { for k in id owner what note wrapper_pid session_pid steps step cmd phase then idle timeout deadline log started; do printf '%s=%s\n' "$k" "${AI[$k]:-}"; done; } > "$tmp" && mv -f "$tmp" "$AD/info"; }
SCAN_OK=0 SCAN_FAILS=0
scan_owned() {  # record every heavy process running now as the action's; pids.now = the current list (kept as is when tasklist gives no answer: SCAN_OK=0)
  if bash "$HL" pids 2>/dev/null > "$AD/pids.new"; then tr -d '\r' < "$AD/pids.new" | sort -u > "$AD/pids.now"; SCAN_OK=1; else SCAN_OK=0; SCAN_FAILS=$((SCAN_FAILS + 1)); fi
  sort -u "$AD/owned" "$AD/pids.now" > "$AD/owned.tmp" 2>/dev/null && mv -f "$AD/owned.tmp" "$AD/owned"
  return 0
}
owned_alive() { comm -12 <(sort -u "$AD/owned") <(sort -u "$AD/pids.now"); }
all_exited() {  # true only when two answered scans 2 s apart both see none of the action's processes (the first = the scan just made);
  # a scan without answer (tasklist fails under load) proves nothing: retried, up to 8 times, then the processes count as gone (logged)
  local good=0 tries=0
  [ -z "$(owned_alive)" ] || return 1
  [ "$SCAN_OK" = 1 ] && good=1
  while [ "$good" -lt 2 ] && [ "$tries" -lt 8 ]; do
    sleep 2; tries=$((tries + 1)); scan_owned
    [ -z "$(owned_alive)" ] || return 1
    [ "$SCAN_OK" = 1 ] && good=$((good + 1))
  done
  [ "$good" -lt 2 ] && say "HEAVY_ACTION $ID WARNING: the process list gave no answer $tries times in a row; counting the action's processes as gone"
  return 0
}
tick() {  # bookkeeping while the lock is held; sets STOP on claim timeout, end request, session gone, lost lock
  local t; t=$(now)
  [ -z "$STOP" ] && [ "$t" -ge "$DEADLINE" ] && STOP=timeout
  [ -z "$STOP" ] && [ -f "$AD/end" ] && STOP=end
  if [ $(( t - LAST_RENEW )) -ge "$RENEW_EVERY" ]; then LAST_RENEW=$t; bash "$HL" renew >/dev/null 2>&1 || { [ -z "$STOP" ] && STOP=lost; }; fi
  if [ $(( t - LAST_SCAN )) -ge "$SCAN_EVERY" ]; then
    LAST_SCAN=$t; scan_owned
    [ -z "$STOP" ] && [ -n "$SESSION" ] && ! pid_alive "$SESSION" && STOP=session
  fi
  return 0
}
close_owned() {
  AI[phase]=closing; ai_write
  scan_owned; local alive t0 closed_at img pid
  alive="$(owned_alive)"; [ -n "$alive" ] || return 0
  if echo "$alive" | grep -qiE "$EDITOR_RE"; then
    say "HEAVY_ACTION $ID closing the editor (quit_editor, up to ${EDITOR_QUIT_MAX} s)"
    if [ -n "${SN2_EDITOR_QUIT_CMD:-}" ]; then bash -c "$SN2_EDITOR_QUIT_CMD" >/dev/null 2>&1
    else timeout 120 python -I "$UE_RUN" -c "unreal.SystemLibrary.quit_editor()" >/dev/null 2>&1; fi
    t0=$(now); closed_at=0
    while [ $(( $(now) - t0 )) -lt "$EDITOR_QUIT_MAX" ]; do
      sleep 5; bash "$HL" renew >/dev/null 2>&1; scan_owned
      owned_alive | grep -qiE "$EDITOR_RE" || break
      # measured 2026-11-28: the log closes after a clean shutdown and the process can then hang (idle) until killed
      [ "$closed_at" = 0 ] && [ -f "$EDLOG" ] && tail -n 5 "$EDLOG" 2>/dev/null | grep -aq "Log file closed" && closed_at=$(now)
      [ "$closed_at" != 0 ] && [ $(( $(now) - closed_at )) -ge 30 ] && break
    done
  fi
  scan_owned; alive="$(owned_alive)"
  # anything else with a window (the game): WM_CLOSE first, like the window's X button, and wait up to SN2_GAME_CLOSE_MAX s (60).
  # A force kill before the lobby leaves both crash marks and the next launch blocks on the unclean-exit dialog (2026-12-04).
  if [ -n "$alive" ]; then
    local wpids; wpids="$(echo "$alive" | awk '{print $2}' | tr '\n' ' ')"
    say "HEAVY_ACTION $ID asking to close (WM_CLOSE, up to ${SN2_GAME_CLOSE_MAX:-60} s): $(echo "$alive" | awk '{print $1}' | sort -u | tr '\n' ' ')"
    # shellcheck disable=SC2086
    local cmax="${SN2_GAME_CLOSE_MAX:-60}"
    python -I "$HA_HERE/close_windows.py" $wpids >/dev/null 2>&1 || cmax=0   # no window found: nothing to wait for
    t0=$(now)
    while [ $(( $(now) - t0 )) -lt "$cmax" ]; do
      sleep 2; bash "$HL" renew >/dev/null 2>&1; scan_owned; [ -z "$(owned_alive)" ] && break
    done
    scan_owned; alive="$(owned_alive)"
    [ -z "$alive" ] && say "HEAVY_ACTION $ID closed cleanly after $(( $(now) - t0 )) s"
  fi
  while read -r img pid; do
    [ -n "$pid" ] || continue
    taskkill //F //T //PID "$pid" >/dev/null 2>&1 && say "HEAVY_ACTION $ID killed $img (pid $pid)"
  done <<< "$alive"
  for _ in $(seq 1 15); do scan_owned; [ -z "$(owned_alive)" ] && break; sleep 2; done
  [ -n "$(owned_alive)" ] && say "HEAVY_ACTION $ID WARNING still running after close: $(owned_alive | awk '{print $1}' | sort -u | tr '\n' ' ')"
  return 0
}
finish() {  # idempotent: close what the action started, release, report; also the EXIT trap
  [ "${FINISHED:-0}" = 1 ] && return 0; FINISHED=1
  trap '' TERM INT HUP
  if [ "${HELD:-0}" = 1 ]; then close_owned; bash "$HL" release >/dev/null 2>&1; HELD=0; fi
  [ "${WAITED:-0}" = 1 ] && ev hold_end "$ID" "$WHAT" "reason=${STOP:-${WHY:-done}} held=${AI[cmd]:-}"
  case "$STOP" in
    timeout) RC=124 ;; session) RC=131 ;; lost) RC=125 ;; signal) RC=143 ;;
    end) if [ "$PHASE_AT_STOP" = steps ]; then RC=130; else RC=$LAST_RC; fi ;;
    *) RC=$LAST_RC ;;
  esac
  rm -rf "$AD"
  say "HEAVY_ACTION $ID END reason=${STOP:-${WHY:-done}} rc=$RC held=$(( $(now) - ${T0:-$(now)} ))s"
}
cmd_run() {
  local ORIG=("$@") WHAT="" TMO="" WAIT=0 NOTE="" THEN=wait IDLE="" KEEP=0 BUSY=4 DETACH=0 STEPS=() i n ts rc SP AQ arc ALIVE idle last f
  ID=""; LOG=""
  while [ $# -gt 0 ]; do case "$1" in
    --what) WHAT="$2"; shift 2;; --timeout) TMO="$2"; shift 2;; --wait) WAIT="$2"; shift 2;; --note) NOTE="$2"; shift 2;;
    --id) ID="$2"; shift 2;; --then) THEN="$2"; shift 2;; --idle) IDLE="$2"; shift 2;; --keep-going) KEEP=1; shift;;
    --busy-exit) BUSY="$2"; shift 2;; --detach) DETACH=1; shift;; --log) LOG="$2"; shift 2;;
    --) shift; STEPS=("$@"); break;;
    *) echo "heavy_action: unknown argument '$1' (steps go after --)"; return 2;; esac; done
  [ -n "$WHAT" ] || { echo "REFUSED: --what <game|editor|cook|sn1|...> is required"; return 2; }
  case "$TMO" in ''|*[!0-9]*|0) echo "REFUSED: --timeout <seconds> is required (the longest this action may hold the heavy lock)"; return 8;; esac
  case "$WAIT" in ''|*[!0-9]*) echo "heavy_action: bad --wait '$WAIT'"; return 2;; esac
  case "$THEN" in wait|close) ;; *) echo "heavy_action: --then wait|close"; return 2;; esac
  case "$IDLE" in *[!0-9]*) echo "heavy_action: bad --idle '$IDLE'"; return 2;; esac
  [ ${#STEPS[@]} -gt 0 ] || { echo "REFUSED: no steps (list them after --, one quoted command line each)"; return 2; }
  case "$ID" in *[!A-Za-z0-9_-]*) echo "heavy_action: bad --id '$ID' ([A-Za-z0-9_-] only)"; return 2;; esac
  # ---- nested: called from a step (or attached command) of an action that holds the lock. A second action would queue behind its own
  # parent and block until --wait ran out, so the steps run inline under the parent's lock instead. The parent keeps everything else
  # (claim timeout, end, session watch, wait phase for what the steps start, closing); --wait/--then/--idle/--detach/--id are ignored,
  # this --timeout still bounds these steps (exit 124).
  if [ -n "${SN2_HEAVY_ACTION:-}" ]; then
    if ! bash "$HL" check; then echo "REFUSED: heavy action $SN2_HEAVY_ACTION no longer holds the heavy lock"; return "$BUSY"; fi
    local P="$SN2_HEAVY_ACTION" end=$(( $(now) + TMO )) NSP=""
    trap '[ -n "$NSP" ] && kill_tree "$NSP"; exit 143' TERM INT HUP
    n=${#STEPS[@]}; LAST_RC=0
    say "HEAVY_ACTION $P nested ($WHAT): running $n step(s) inside the parent action (its lock, timeout and wait phase apply)"
    for i in "${!STEPS[@]}"; do
      say "HEAVY_ACTION $P nested step $((i + 1))/$n: ${STEPS[i]}"
      bash -c "${STEPS[i]}" & NSP=$!
      while kill -0 "$NSP" 2>/dev/null; do
        sleep 1
        if [ "$(now)" -ge "$end" ]; then kill_tree "$NSP"; wait "$NSP" 2>/dev/null
          say "HEAVY_ACTION $P nested step $((i + 1))/$n KILLED: nested --timeout ${TMO}s reached"; return 124; fi
      done
      wait "$NSP"; rc=$?; NSP=""
      say "HEAVY_ACTION $P nested step $((i + 1))/$n rc=$rc"
      if [ "$rc" != 0 ]; then LAST_RC=$rc; [ "$KEEP" = 1 ] || break; fi
    done
    return "$LAST_RC"
  fi
  SESSION="${CLAUDE_PID:-}"
  if [ -n "$SESSION" ] && ! pid_alive "$SESSION"; then echo "REFUSED: caller's session is gone (CLAUDE_PID $SESSION) - orphaned job, not starting heavy work"; return 3; fi
  [ -n "$ID" ] || ID="$(printf '%s' "$WHAT" | tr -c 'A-Za-z0-9_-' '_' | cut -c1-20)-$(date +%H%M%S)-$RANDOM"
  AD="$AROOT/$ID"
  if [ -d "$AD" ]; then
    f="$(info_get "$ID" wrapper_pid)"
    if [ -n "$f" ] && pid_alive "$f"; then echo "REFUSED: action id $ID is in use"; return 2; fi
    rm -rf "$AD"
  fi

  if [ "$DETACH" = 1 ]; then  # same action in a detached process; follow its log until the steps are done or it ended
    local ARGS=() a skip=0 line total seen=0 wp="" t0
    for a in "${ORIG[@]}"; do
      if [ "$skip" = 1 ]; then ARGS+=("$a"); continue; fi
      case "$a" in --detach) ;; --) skip=1; ARGS+=("$a");; *) ARGS+=("$a");; esac
    done
    LOG="$AROOT/$ID.log"; : > "$LOG"
    # nohup, not setsid: the setsid on this PATH may come from another MSYS2 runtime and drops the environment (seen 2026-11-30);
    # a nohup'ed background process outlives the Bash tool call that started it (VERIFIED 2026-11-30)
    ( nohup bash "$HA_HERE/heavy_action.sh" run --id "$ID" --log "$LOG" "${ARGS[@]}" </dev/null >>"$LOG" 2>&1 & )
    echo "heavy_action: detached action $ID, log $LOG"
    t0=$(now)
    while :; do
      sleep 1
      total=$(wc -l < "$LOG")
      if [ "$total" -gt "$seen" ]; then
        sed -n "$((seen + 1)),${total}p" "$LOG"
        line="$(sed -n "$((seen + 1)),${total}p" "$LOG" | grep -E "HEAVY_ACTION $ID (STEPS_DONE|END|NOT_STARTED) " | tail -1)"
        seen=$total
        if [ -n "$line" ]; then
          rc="$(echo "$line" | sed -n 's/.* rc=\([0-9]*\).*/\1/p')"
          case "$line" in *STEPS_DONE*) echo "heavy_action: the action keeps the lock in the background (end it: bash src/tools/heavy_action.sh end --id $ID)";; esac
          return "${rc:-1}"
        fi
      fi
      [ -z "$wp" ] && wp="$(info_get "$ID" wrapper_pid)"
      if [ $(( $(now) - t0 )) -gt 20 ] && { [ -z "$wp" ] || ! pid_alive "$wp"; } && [ ! -d "$AD" ]; then
        sed -n "$((seen + 1)),\$p" "$LOG"; echo "heavy_action: detached action $ID died without an END line (log $LOG)"; return 1
      fi
    done
  fi

  SELF="$(cat /proc/$$/winpid)"
  mkdir -p "$AD/attached"; : > "$AD/owned"; : > "$AD/pids.now"
  export SN2_LOCK_OWNER="action:$ID" SN2_LOCK_OWNER_PID="$SELF" SN2_HEAVY_ACTION="$ID"
  declare -gA AI=([id]="$ID" [owner]="action:$ID" [what]="$WHAT" [note]="$NOTE" [wrapper_pid]="$SELF" [session_pid]="$SESSION"
                  [steps]="${#STEPS[@]}" [step]=0 [phase]=lock_wait [then]="$THEN" [idle]="$IDLE" [timeout]="$TMO" [deadline]=0
                  [log]="${LOG:-caller output}" [started]="$(now)")
  ai_write
  STOP=""; WHY=""; LAST_RC=0; HELD=0; WAITED=0; FINISHED=0; PHASE_AT_STOP=""; T0=""; LAST_RENEW=0; LAST_SCAN=0
  trap '[ -z "$STOP" ] && STOP=signal' TERM INT HUP
  trap 'finish' EXIT
  say "HEAVY_ACTION $ID START what=$WHAT claim-timeout=${TMO}s wait=${WAIT}s then=$THEN steps=${#STEPS[@]} wrapper_pid=$SELF session_pid=${SESSION:-none}"
  for i in "${!STEPS[@]}"; do say "  step $((i + 1)): ${STEPS[i]}"; done

  # ---- the lock (the waiter runs as a child so end / session death / signals can cancel the wait)
  bash "$HL" acquire "$WHAT" --wait "$WAIT" --note "${NOTE:-$WHAT}" & AQ=$!
  last=$(now)
  while kill -0 "$AQ" 2>/dev/null; do
    sleep 1
    [ -z "$STOP" ] && [ -f "$AD/end" ] && STOP=end
    if [ -z "$STOP" ] && [ -n "$SESSION" ] && [ $(( $(now) - last )) -ge 10 ]; then last=$(now); pid_alive "$SESSION" || STOP=session; fi
    [ -n "$STOP" ] && { kill_tree "$AQ"; break; }
  done
  wait "$AQ"; arc=$?
  if [ -n "$STOP" ]; then
    bash "$HL" check && bash "$HL" release >/dev/null 2>&1
    trap - EXIT; rm -rf "$AD"; say "HEAVY_ACTION $ID NOT_STARTED rc=130 reason=$STOP while waiting for the lock"; return 130
  fi
  if [ "$arc" != 0 ]; then
    trap - EXIT; rm -rf "$AD"
    case "$arc" in 3) rc=3;; *) rc=$BUSY;; esac
    say "HEAVY_ACTION $ID NOT_STARTED rc=$rc (heavy lock not granted: bash src/tools/heavy_lock.sh status). If an action of yours holds it,"
    say "  run the command inside it (bash src/tools/heavy_action.sh attach -- <cmd>) or queue a new action with --wait <s>."
    return "$rc"
  fi
  HELD=1; T0=$(now); DEADLINE=$(( T0 + TMO )); AI[deadline]=$DEADLINE; LAST_RENEW=$T0; ai_write

  # ---- the steps, in order
  n=${#STEPS[@]}
  for i in "${!STEPS[@]}"; do
    [ -n "$STOP" ] && break
    AI[phase]=steps; AI[step]=$((i + 1)); AI[cmd]="$(printf '%s' "${STEPS[i]}" | tr '\r\n' '  ' | cut -c1-200)"; ai_write
    bash "$HL" note "${NOTE:+$NOTE | }step $((i + 1))/$n" >/dev/null 2>&1
    say "HEAVY_ACTION $ID step $((i + 1))/$n START: ${STEPS[i]}"
    ts=$(now)
    bash -c "${STEPS[i]}" & SP=$!
    while kill -0 "$SP" 2>/dev/null; do sleep "$POLL"; tick; [ -n "$STOP" ] && break; done
    if [ -n "$STOP" ] && kill -0 "$SP" 2>/dev/null; then
      PHASE_AT_STOP=steps; kill_tree "$SP"; wait "$SP" 2>/dev/null
      say "HEAVY_ACTION $ID step $((i + 1))/$n KILLED ($STOP) after $(( $(now) - ts )) s"; LAST_RC=1
      ev step_end "$ID" "$WHAT" "step=$((i + 1))/$n rc=killed($STOP) dur=$(( $(now) - ts ))s cmd=${STEPS[i]}"; break
    fi
    wait "$SP"; rc=$?
    say "HEAVY_ACTION $ID step $((i + 1))/$n END rc=$rc ($(( $(now) - ts )) s)"
    ev step_end "$ID" "$WHAT" "step=$((i + 1))/$n rc=$rc dur=$(( $(now) - ts ))s cmd=${STEPS[i]}"
    if [ "$rc" != 0 ]; then LAST_RC=$rc; [ "$KEEP" = 1 ] || break; fi
  done
  [ -n "$STOP" ] && [ -z "$PHASE_AT_STOP" ] && PHASE_AT_STOP=steps

  # ---- wait phase: keep the lock while what the steps started still runs
  if [ -z "$STOP" ] && [ "$THEN" = wait ]; then
    scan_owned; all_exited || true; ALIVE="$(owned_alive)"
    [ -z "$ALIVE" ] && [ ! -f "$AD/expect" ] && say "HEAVY_ACTION $ID no heavy process running after the steps: nothing to hold (process scans without answer so far: $SCAN_FAILS)"
    # a launcher step declared the process it started (heavy_expect): if it was never seen yet, give it time to appear
    if [ -z "$ALIVE" ] && [ -f "$AD/expect" ]; then
      local re ts2; re="$(tr -d '\r' < "$AD/expect" | paste -sd'|')"
      if ! grep -qiE "$re" "$AD/owned"; then
        say "HEAVY_ACTION $ID waiting up to ${SN2_ACTION_APPEAR:-300} s for the launched process ($re) to appear"
        ts2=$(now)
        while [ $(( $(now) - ts2 )) -lt "${SN2_ACTION_APPEAR:-300}" ]; do
          sleep "$POLL"; tick; [ -n "$STOP" ] && break
          owned_alive | grep -qiE "$re" && break
          # the launcher says its launch is still in progress (heavy_expect_busy, e.g. Steam downloading an update): restart the window
          if [ -f "$AD/expect_busy" ] && bash -c "$(cat "$AD/expect_busy")" >/dev/null 2>&1; then
            [ -z "$BUSY_SAID" ] && { say "HEAVY_ACTION $ID the launcher reports the launch still in progress: waiting on (claim timeout still applies)"; BUSY_SAID=1; }
            ts2=$(now)
          fi
        done
        ALIVE="$(owned_alive)"
        [ -z "$ALIVE" ] && [ -z "$STOP" ] && say "HEAVY_ACTION $ID WARNING: the launched process did not appear"
      fi
    fi
    if [ -n "$ALIVE" ] && [ -z "$STOP" ]; then
      idle="$IDLE"; if [ -z "$idle" ]; then if echo "$ALIVE" | grep -qiE "$EDITOR_RE"; then idle=$EDITOR_IDLE; else idle=0; fi; fi
      AI[phase]=wait; AI[idle]=$idle; AI[cmd]="holding $(echo "$ALIVE" | awk '{print $1}' | sort -u | tr '\n' ' ')"; ai_write; touch "$AD/activity"; WAITED=1
      bash "$HL" note "${NOTE:+$NOTE | }holding: $(echo "$ALIVE" | awk '{print $1}' | sort -u | tr '\n' ' ')" >/dev/null 2>&1
      say "HEAVY_ACTION $ID WAIT: holding the lock while $(echo "$ALIVE" | awk '{print $1}' | sort -u | tr '\n' ' ')runs. Ends when it exits, at the claim timeout (in $(( DEADLINE - $(now) )) s)$([ "$idle" -gt 0 ] && echo ", after $idle s without attached commands"), or on: bash src/tools/heavy_action.sh end --id $ID"
      say "  attach: bash src/tools/heavy_action.sh attach --id $ID -- <cmd>   (ue_run.py from the same session attaches by itself)"
      say "HEAVY_ACTION $ID STEPS_DONE rc=$LAST_RC"
      while :; do
        sleep "$POLL"; tick
        [ -n "$STOP" ] && { PHASE_AT_STOP=wait; break; }
        [ "$LAST_SCAN" -ge $(( $(now) - POLL )) ] || continue   # the rest only right after a process scan
        all_exited && { WHY=exited; break; }
        if [ "$idle" -gt 0 ]; then
          for f in "$AD/attached"/*; do [ -f "$f" ] || continue; if pid_alive "$(basename "$f")"; then touch "$AD/activity"; else rm -f "$f"; fi; done
          last=$(stat -c %Y "$AD/activity" 2>/dev/null || now)
          [ $(( $(now) - last )) -ge "$idle" ] && { STOP=idle; PHASE_AT_STOP=wait; say "HEAVY_ACTION $ID idle for $idle s - closing"; break; }
        fi
      done
    fi
  fi
  finish; trap - EXIT
  return "$RC"
}

# ---------------------------------------------------------------- attach / end / status
resolve_id() {  # $1 = --id value or empty -> ID of that action or of the action holding the lock; RESOLVE_ERR on failure
  local h; h="$(holder_owner)"; RESOLVE_ERR=""
  if [ -n "$1" ]; then ID="$1"; [ -d "$AROOT/$ID" ] || { RESOLVE_ERR="no live action $ID"; return 1; }; return 0; fi
  case "$h" in action:*) ID="${h#action:}";; *) RESOLVE_ERR="no heavy action holds the lock (holder: ${h:-none})"; return 1;; esac
}
same_session() {  # the caller may act on action $ID
  local sp; sp="$(info_get "$ID" session_pid)"
  [ -z "$sp" ] || [ -z "${CLAUDE_PID:-}" ] || [ "$sp" = "$CLAUDE_PID" ] || [ "${SN2_ATTACH_ANY:-0}" = 1 ]
}
cmd_attach() {
  local want="" me rc
  while [ $# -gt 0 ]; do case "$1" in --id) want="$2"; shift 2;; --) shift; break;; *) break;; esac; done
  [ $# -gt 0 ] || { echo "usage: heavy_action.sh attach [--id ID] -- <command...>"; return 2; }
  resolve_id "$want" || { echo "REFUSED: $RESOLVE_ERR"; return 5; }
  [ "$(holder_owner)" = "action:$ID" ] || { echo "REFUSED: action $ID does not hold the lock (holder: $(holder_owner))"; return 5; }
  same_session || { echo "REFUSED: action $ID belongs to another session (pid $(info_get "$ID" session_pid))"; return 5; }
  [ "$(info_get "$ID" phase)" = wait ] || { echo "REFUSED: action $ID is in phase '$(info_get "$ID" phase)'; commands attach only in its wait phase"; return 5; }
  me="$(cat /proc/$$/winpid)"; printf '%s\n' "$*" > "$AROOT/$ID/attached/$me"; touch "$AROOT/$ID/activity"
  export SN2_LOCK_OWNER="action:$ID" SN2_LOCK_OWNER_PID="$(info_get "$ID" wrapper_pid)" SN2_HEAVY_ACTION="$ID"
  local t0; t0=$(now)
  if [ $# = 1 ]; then bash -c "$1"; else "$@"; fi; rc=$?
  ev attach_end "$ID" "$(info_get "$ID" what)" "rc=$rc dur=$(( $(now) - t0 ))s cmd=$*"
  rm -f "$AROOT/$ID/attached/$me"; [ -d "$AROOT/$ID" ] && touch "$AROOT/$ID/activity"
  return $rc
}
cmd_end() {
  local want="" force=0 wait=0 t0
  while [ $# -gt 0 ]; do case "$1" in --id) want="$2"; shift 2;; --force) force=1; shift;; --wait) wait="$2"; shift 2;; *) echo "unknown arg $1"; return 2;; esac; done
  resolve_id "$want" || { echo "heavy_action: $RESOLVE_ERR"; return 1; }
  [ "$force" = 1 ] || same_session || { echo "REFUSED: action $ID belongs to another session (pid $(info_get "$ID" session_pid)); --force only if the user says so"; return 5; }
  touch "$AROOT/$ID/end"; echo "heavy_action: end requested for $ID (phase $(info_get "$ID" phase)); it closes what it started and releases"
  t0=$(now)
  while [ "$wait" -gt 0 ] && [ -d "$AROOT/$ID" ] && [ $(( $(now) - t0 )) -lt "$wait" ]; do sleep 2; done
  [ "$wait" -gt 0 ] && { [ -d "$AROOT/$ID" ] && { echo "heavy_action: $ID still closing after $wait s"; return 1; } || echo "heavy_action: $ID ended"; }
  return 0
}
cmd_status() {
  local d id wp
  bash "$HL" status
  for d in "$AROOT"/*/; do
    [ -d "$d" ] || continue; id="$(basename "$d")"; wp="$(info_get "$id" wrapper_pid)"
    echo "action $id: what=$(info_get "$id" what) phase=$(info_get "$id" phase) step=$(info_get "$id" step)/$(info_get "$id" steps) session=$(info_get "$id" session_pid) wrapper=$wp $(pid_alive "$wp" && echo alive || echo DEAD) log=$(info_get "$id" log)"
  done
  return 0
}

local sub="${1:-}"
case "$sub" in
  run) shift; cmd_run "$@" ;;
  attach) shift; cmd_attach "$@" ;;
  end) shift; cmd_end "$@" ;;
  status) cmd_status ;;
  --*) cmd_run "$@" ;;
  *) usage; return 2 ;;
esac
}
heavy_action_main "$@"
exit $?
