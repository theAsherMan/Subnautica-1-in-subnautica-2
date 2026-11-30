#!/usr/bin/env bash
# One-at-a-time lock for the RAM-heavy jobs (game, modkit editor, cook, SN1, SN1 builder), shared by parallel Claude sessions on this PC.
# LOW LEVEL: sessions never take the lock with this script. They declare their heavy work up front with src/tools/heavy_action.sh, which
# acquires as owner "action:<id>" (owner_pid = the action's wrapper process), runs the steps and always releases. A direct `acquire` by any
# other owner is REFUSED (exit 7) unless that owner already holds the lock (legacy holder renewing) or SN2_LOCK_DIRECT=1 (tests only).
# Usage:
#   bash src/tools/heavy_lock.sh status              holder (+ action phase/step), running heavy processes, verdict, queue
#   bash src/tools/heavy_lock.sh acquire <what> [--wait SECONDS] [--note TEXT]     (heavy_action.sh only)
#        Exit 0 = held. --wait 0 (default) tries once; --wait N polls every SN2_LOCK_POLL s (15), FIFO queue. 3 = caller's session gone, 7 = refused.
#   bash src/tools/heavy_lock.sh release [--force]   give the lock back (--force: even if another session holds it - ask the user first)
#   bash src/tools/heavy_lock.sh check               exit 0 if this owner holds the lock, 1 otherwise (prints nothing; also renews)
#   bash src/tools/heavy_lock.sh renew               holder only: reset the lease (exit 1 if not held by you)
#   bash src/tools/heavy_lock.sh note <text>         holder only: replace the note shown to other sessions (keeps 'since')
#   bash src/tools/heavy_lock.sh pids                "<image> <pid>" of every running heavy process
#   bash src/tools/heavy_lock.sh hold [--every S] [--max S]   legacy holder heartbeat (actions renew themselves)
# Owner identity: SN2_LOCK_OWNER if set, else "claude-pid-<CLAUDE_PID>". heavy_action.sh sets SN2_LOCK_OWNER=action:<id> + SN2_LOCK_OWNER_PID.
# Lease: the lock is free when: nobody holds it; OR the holder's owner_pid process is gone (immediate; for an action the heavy processes it
# recorded in <locks>/actions/<id>/owned are then closed by the next acquirer, so a killed action leaves nothing running); OR no heavy process
# has run and nothing renewed the lock for SN2_LOCK_IDLE s (300). Free + a heavy process running that nobody owns = busy, except that an
# action of kind `editor` may adopt an already-open editor. FIFO queue in <locks>/queue. History: <Workspace>/locks/history.log.
# The whole script is one function called on the last line, so replacing the file (write temp + mv) never breaks a running copy.
heavy_lock_main() {
. "$(dirname "$0")/sn2_env.sh"
local LOCKS="${SN2_LOCK_DIR:-$SN2_WORKSPACE/locks}"
local INFO="$LOCKS/heavy.info" GUARD="$LOCKS/.guard" QDIR="$LOCKS/queue"
local IDLE="${SN2_LOCK_IDLE:-300}"
local POLL="${SN2_LOCK_POLL:-15}"
local QTTL="${SN2_LOCK_QTTL:-$(( POLL * 4 > 60 ? POLL * 4 : 60 ))}"   # a queued waiter that has not polled for this long is dead
local PROCS="${SN2_HEAVY_PROCS:-Subnautica2-Win64 UnrealEditor AutomationTool UnrealBuildTool UnrealPak ShaderCompileWorker sn1build Subnautica.exe}"
# UAT (cook_install's BuildCookRun) runs as "dotnet.exe AutomationTool.dll", so its image name never matches AutomationTool: dotnet processes
# count as heavy only when their command line names one of these.
local DOTNET_HEAVY="${SN2_HEAVY_DOTNET:-AutomationTool UnrealBuildTool}"
local ADOPTABLE_FOR_EDITOR="${SN2_ADOPT_EDITOR:-UnrealEditor ShaderCompileWorker}"
local ME="${SN2_LOCK_OWNER:-${CLAUDE_PID:+claude-pid-$CLAUDE_PID}}"
ME="${ME:-manual}"
local ME_PID="${CLAUDE_PID:-}"
[ -n "${SN2_LOCK_OWNER:-}" ] && ME_PID="${SN2_LOCK_OWNER_PID:-}"
mkdir -p "$LOCKS" "$QDIR"

local STALE_WHY="" RUNNING="" MSG=""
declare -gA L
now() { date +%s; }
log() { printf '%s %s owner=%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" "$ME" "${2:-}" >> "$LOCKS/history.log"; }

# short critical section around every read-modify-write of heavy.info (mkdir is atomic); a guard older than 60 s is from a killed caller
guard_on() {
  local t0; t0=$(now)
  until mkdir "$GUARD" 2>/dev/null; do
    if [ -d "$GUARD" ] && [ $(( $(now) - $(stat -c %Y "$GUARD" 2>/dev/null || now) )) -gt 60 ]; then rmdir "$GUARD" 2>/dev/null; continue; fi
    [ $(( $(now) - t0 )) -gt 90 ] && { echo "heavy_lock: could not get $GUARD" >&2; exit 9; }
    sleep 0.3
  done
}
guard_off() { rmdir "$GUARD" 2>/dev/null; }

# heavy.info is plain key=value lines (also read by src/modkit/tools/ue_run.py). Keys: owner owner_pid what note since seen renewed.
# 'seen' doubles as the last-activity stamp that older copies of this script understand, so renew writes both seen and renewed.
read_info() { L=(); [ -f "$INFO" ] || return 1; while IFS='=' read -r k v; do [ -n "$k" ] && L[$k]="${v%$'\r'}"; done < "$INFO"; return 0; }
write_info() { local tmp="$INFO.tmp.$$"; { for k in owner owner_pid what note since seen renewed; do printf '%s=%s\n' "$k" "${L[$k]:-}"; done; } > "$tmp" && mv -f "$tmp" "$INFO"; }

heavy_running() {  # prints the running heavy image names, one per line
  local re images; re=$(echo "$PROCS" | tr ' ' '|')
  images="$(tasklist //FO CSV //NH 2>/dev/null | cut -d, -f1 | tr -d '"')"
  echo "$images" | grep -iE "^($re)" | sort -u
  if echo "$images" | grep -qix 'dotnet.exe'; then
    local dre; dre=$(echo "$DOTNET_HEAVY" | tr ' ' '|')
    { wmic process where "name='dotnet.exe'" get CommandLine 2>/dev/null \
      || powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"name='dotnet.exe'\" | ForEach-Object CommandLine" 2>/dev/null; } \
      | grep -oiE "($dre)" | sort -u | sed 's/^/dotnet:/'
  fi
}
pid_alive() { [ -n "$1" ] && tasklist //FI "PID eq $1" //FO CSV //NH 2>/dev/null | grep -q "\"$1\""; }
heavy_pids() {  # "<image> <pid>" per running heavy process (dotnet.exe only when its command line names a DOTNET_HEAVY token)
  local re dre all; re=$(echo "$PROCS" | tr ' ' '|'); dre=$(echo "$DOTNET_HEAVY" | tr ' ' '|')
  all="$(tasklist //FO CSV //NH 2>/dev/null | tr -d '"\r' | awk -F, '{print $1" "$2}')"
  echo "$all" | grep -qi '^System ' || return 1   # tasklist failed (it happens under load): no answer, not "nothing running"
  echo "$all" | grep -iE "^($re)"
  if echo "$all" | grep -qi '^dotnet.exe '; then
    powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"name='dotnet.exe'\" | ForEach-Object { [string]\$_.ProcessId + ' ' + \$_.CommandLine }" 2>/dev/null \
      | tr -d '\r' | grep -iE "($dre)" | awk '{print "dotnet.exe "$1}'
  fi
  return 0
}
# a dead action (owner_pid gone) cannot close what it started: close the heavy processes it recorded, so nothing is left running unowned
reap_dead_action() {
  local id="${1#action:}" f img pid n=0 live
  f="$LOCKS/actions/$id/owned"
  if [ -f "$f" ]; then
    live="$(heavy_pids)" || live="$(sleep 2; heavy_pids)"
    while read -r img pid; do
      [ -n "$pid" ] || continue
      if echo "$live" | grep -qix "$img $pid"; then taskkill //F //T //PID "$pid" >/dev/null 2>&1; n=$((n+1)); log REAP "action=$id $img pid=$pid"; fi
    done < <(tr -d '\r' < "$f")
    [ $n -gt 0 ] && { echo "heavy_lock: closed $n heavy process(es) left running by dead action $id"; sleep 3; }
  fi
  rm -rf "$LOCKS/actions/$id"
}
action_line() {  # one line about the holder's action (phase, step, time left), nothing if the holder is not an action
  local id="${L[owner]#action:}" f k v; [ "$id" != "${L[owner]:-}" ] || return 0
  f="$LOCKS/actions/$id/info"; [ -f "$f" ] || return 0
  local -A A; while IFS='=' read -r k v; do [ -n "$k" ] && A[$k]="${v%$'\r'}"; done < "$f"
  echo "action: id=$id phase=${A[phase]:-?} step=${A[step]:-?}/${A[steps]:-?} then=${A[then]:-?} timeout_in=$(( ${A[deadline]:-0} - $(now) ))s session_pid=${A[session_pid]:-none} log=${A[log]:-}"
}

# --- FIFO queue of waiting sessions: one file per owner, name = <epoch-ns>.<sanitised owner>, content = owner, mtime = last poll ---
qfile_of_me() { local f; for f in "$QDIR"/*."$(printf '%s' "$ME" | tr -c 'A-Za-z0-9_-' '_')"; do [ -f "$f" ] && { echo "$f"; return; }; done; }
q_join() {  # register (keeps position) or refresh my queue entry
  local f; f="$(qfile_of_me)"
  if [ -z "$f" ]; then f="$QDIR/$(date +%s%N).$(printf '%s' "$ME" | tr -c 'A-Za-z0-9_-' '_')"; fi
  printf '%s\n' "$ME" > "$f"
}
q_leave() { local f; f="$(qfile_of_me)"; [ -n "$f" ] && rm -f "$f"; return 0; }
q_head() {  # owner of the first live queue entry (prunes dead ones), empty if none
  local f
  for f in "$QDIR"/*; do
    [ -f "$f" ] || continue
    if [ $(( $(now) - $(stat -c %Y "$f" 2>/dev/null || now) )) -gt "$QTTL" ]; then rm -f "$f"; continue; fi
    head -n1 "$f" | tr -d '\r'; return
  done
}

# sets STALE_WHY to the reason the current holder no longer counts, or empty if the holder is valid; updates 'seen' while heavy processes run
evaluate() {
  STALE_WHY=""
  RUNNING="$(heavy_running)"
  if [ -n "$RUNNING" ]; then L[seen]=$(now); write_info; fi
  if [ -n "${L[owner_pid]:-}" ] && ! pid_alive "${L[owner_pid]}"; then STALE_WHY="holder session gone (pid ${L[owner_pid]})"; return; fi
  local last=${L[since]:-0}
  [ "${L[seen]:-0}" -gt "$last" ] && last=${L[seen]}
  [ "${L[renewed]:-0}" -gt "$last" ] && last=${L[renewed]}
  if [ -z "$RUNNING" ] && [ $(( $(now) - last )) -gt "$IDLE" ]; then STALE_WHY="lease expired: no heavy process and no renewal for $(( $(now) - last )) s > ${IDLE} s"; fi
}

describe() { echo "holder=${L[owner]} what=${L[what]} since=$(date -d "@${L[since]}" '+%H:%M:%S' 2>/dev/null)${L[note]:+ note=${L[note]}}"; }

# one attempt; exit status 0 = held by me; sets MSG. $3 = 1 when I am a --wait caller (queued).
try_acquire() {
  local what="$1" note="$2" queued="${3:-0}" qh
  # orphan guard: a harness that outlived its Claude session still carries that session's CLAUDE_PID. Granting it the lock would make
  # the lock look stale at once (owner_pid dead) while its game runs unowned (seen 2026-11-29: orphaned autotest_retry bakediag5).
  if [ -n "$ME_PID" ] && ! pid_alive "$ME_PID"; then
    log REFUSE_ORPHAN "what=$what owner_pid=$ME_PID${note:+ note=$note}"
    MSG="REFUSED: caller's session is gone (owner_pid $ME_PID) - orphaned job, not starting heavy work"; return 3
  fi
  if [ "${ME#action:}" = "$ME" ] && [ "${SN2_LOCK_DIRECT:-0}" != 1 ]; then
    guard_on; read_info; local holder="${L[owner]:-}"; guard_off
    if [ "$holder" != "$ME" ]; then
      log REFUSE_DIRECT "what=$what"
      MSG="REFUSED: the heavy lock is taken only through src/tools/heavy_action.sh (declare the steps up front; research/process/heavy_lock.md)"; return 7
    fi
  fi
  guard_on
  [ "$queued" = 1 ] && q_join
  if read_info; then
    if [ "${L[owner]}" = "$ME" ]; then
      case ",${L[what]}," in *",$what,"*) ;; *) L[what]="${L[what]},$what" ;; esac
      L[since]=$(now); L[renewed]=$(now); L[owner_pid]="$ME_PID"; [ -n "$note" ] && L[note]="$note"
      write_info; guard_off; q_leave; MSG="held (renewed): $(describe)"; return 0
    fi
    evaluate
    if [ -z "$STALE_WHY" ]; then guard_off; MSG="BUSY: $(describe); running: $(echo $RUNNING)"; return 1; fi
    qh="$(q_head)"
    if [ -n "$qh" ] && [ "$qh" != "$ME" ]; then guard_off; MSG="BUSY: holder ${L[owner]} is stale ($STALE_WHY) but $qh is queued first"; return 1; fi
    log TAKEOVER "from=${L[owner]} reason=$STALE_WHY"
    echo "heavy_lock: taking over from ${L[owner]} ($STALE_WHY)"
    case "$STALE_WHY" in "holder session gone"*) case "${L[owner]}" in action:*) reap_dead_action "${L[owner]}" ;; esac ;; esac
    rm -f "$INFO"
  else
    qh="$(q_head)"
    if [ -n "$qh" ] && [ "$qh" != "$ME" ]; then guard_off; MSG="BUSY: free, but $qh is queued first"; return 1; fi
  fi
  RUNNING="$(heavy_running)"
  if [ -n "$RUNNING" ]; then
    local foreign; foreign=$(echo "$RUNNING" | grep -viE "^($(echo "$ADOPTABLE_FOR_EDITOR" | tr ' ' '|'))" || true)
    if [ "$what" != editor ] || [ -n "$foreign" ]; then
      guard_off; MSG="BUSY: no holder, but heavy processes run that no session owns: $(echo $RUNNING) - the previous owner should close them; if none exists, ask the user"; return 1
    fi
    echo "heavy_lock: adopting the already-open editor"
  fi
  L=([owner]="$ME" [owner_pid]="$ME_PID" [what]="$what" [note]="$note" [since]=$(now) [seen]=0 [renewed]=$(now))
  write_info; guard_off; q_leave; log ACQUIRE "what=$what${note:+ note=$note}"
  MSG="acquired: $(describe)"; return 0
}

# holder-only lease reset; exit 0 if I hold the lock
renew_me() {
  guard_on
  if read_info && [ "${L[owner]}" = "$ME" ]; then L[renewed]=$(now); L[seen]=$(now); write_info; guard_off; return 0; fi
  guard_off; return 1
}

local cmd="${1:-status}"; shift || true
case "$cmd" in
  acquire)
    local WHAT="${1:?what (game|editor|cook|build)}"; shift
    local WAIT=0 NOTE="" T0 LASTMSG="" Q=0
    while [ $# -gt 0 ]; do case "$1" in --wait) WAIT="$2"; shift 2 ;; --note) NOTE="$2"; shift 2 ;; *) echo "unknown arg $1"; exit 2 ;; esac; done
    [ "$WAIT" -gt 0 ] && Q=1
    T0=$(now)
    [ "$Q" = 1 ] && trap 'q_leave' EXIT
    while :; do
      local RC=0; try_acquire "$WHAT" "$NOTE" "$Q" || RC=$?
      [ "$RC" = 0 ] && { echo "heavy_lock: $MSG"; exit 0; }
      [ "$RC" = 3 ] && { echo "heavy_lock: $MSG"; exit 3; }
      [ "$RC" = 7 ] && { echo "heavy_lock: $MSG"; exit 7; }
      [ "$MSG" != "$LASTMSG" ] && { echo "heavy_lock: $MSG"; LASTMSG="$MSG"; }
      [ $(( $(now) - T0 )) -ge "$WAIT" ] && { echo "heavy_lock: NOT ACQUIRED after $(( $(now) - T0 )) s"; exit 1; }
      sleep "$POLL"
    done ;;
  release)
    guard_on
    if read_info; then
      if [ "${L[owner]}" = "$ME" ] || [ "${1:-}" = --force ]; then
        rm -f "$INFO"; log RELEASE "from=${L[owner]}${1:+ $1}"; guard_off
        local R; R="$(heavy_running)"; echo "heavy_lock: released"
        [ -n "$R" ] && echo "heavy_lock: WARNING still running: $(echo $R) - close what you started; other sessions wait while it runs"
        exit 0
      fi
      guard_off; echo "heavy_lock: not yours ($(describe)); use --force only if the user says so"; exit 1
    fi
    guard_off; echo "heavy_lock: not held"; exit 0 ;;
  check)
    renew_me ;;
  renew)
    renew_me && { echo "heavy_lock: renewed"; exit 0; }; echo "heavy_lock: not held by you"; exit 1 ;;
  note)
    guard_on
    if read_info && [ "${L[owner]}" = "$ME" ]; then L[note]="$*"; L[renewed]=$(now); write_info; guard_off; exit 0; fi
    guard_off; echo "heavy_lock: not held by you"; exit 1 ;;
  pids)
    heavy_pids || { echo "heavy_lock: tasklist gave no answer" >&2; exit 1; }; exit 0 ;;
  hold)
    local EVERY=20 MAX=3600 T1
    while [ $# -gt 0 ]; do case "$1" in --every) EVERY="$2"; shift 2 ;; --max) MAX="$2"; shift 2 ;; *) echo "unknown arg $1"; exit 2 ;; esac; done
    renew_me || { echo "heavy_lock: not held by you, nothing to hold"; exit 1; }
    T1=$(now); log HOLD "start every=${EVERY}s max=${MAX}s"
    while :; do
      sleep "$EVERY"
      [ $(( $(now) - T1 )) -ge "$MAX" ] && { log HOLD "end: max reached"; echo "heavy_lock: hold ended (max ${MAX} s)"; exit 0; }
      [ -n "$ME_PID" ] && ! pid_alive "$ME_PID" && { log HOLD "end: owner pid gone"; exit 0; }
      renew_me || { log HOLD "end: lock no longer mine"; echo "heavy_lock: hold ended (lock no longer yours)"; exit 0; }
    done ;;
  status)
    guard_on
    if read_info; then
      evaluate; guard_off
      echo "$(describe) owner_pid=${L[owner_pid]:-none}${L[owner]:+$([ "${L[owner]}" = "$ME" ] && echo ' (this session)')}"
      action_line
      [ -n "$STALE_WHY" ] && echo "verdict: FREE - stale: $STALE_WHY" || echo "verdict: HELD"
    else
      guard_off; RUNNING="$(heavy_running)"; echo "no holder"
      [ -n "$RUNNING" ] && echo "verdict: BUSY - unowned heavy processes running" || echo "verdict: FREE"
    fi
    echo "heavy processes running: $(echo ${RUNNING:-none})"
    echo "queue: $(q_head >/dev/null; for f in "$QDIR"/*; do [ -f "$f" ] && printf '%s ' "$(head -n1 "$f" | tr -d '\r')"; done)"
    echo "you are: $ME" ;;
  *) sed -n 2,24p "$0"; exit 2 ;;
esac
}
heavy_lock_main "$@"
exit $?
