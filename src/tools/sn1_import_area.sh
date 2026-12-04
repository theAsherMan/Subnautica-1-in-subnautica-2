#!/usr/bin/env bash
# One command: import an area of the Subnautica 1 map into the SN2 replacement world (L_SN2World).
#   bash src/tools/sn1_import_area.sh <area> [--dry-run] [--replace-legacy spot1] [--reimport-all] [--no-test] [--regress]
# <area> = a biome name ("safe shallows"), a place from src/tools/sn1_areas.json, "x y z [radius]" (Unity metres) or "cell:i,j,k;...".
# Stages (one `STAGE <name> OK|FAIL|SKIP` line each in <Workspace>/reports/sn1import_<area>_<timestamp>.log):
#   resolve  plan (src/tools/sn1_area_resolve.py); --dry-run stops here, takes no lock
#   lock     the run wraps itself in ONE heavy action (src/tools/heavy_action.sh, kind sn1import; queues up to SN2_LOCK_WAIT s, default 10800;
#            claim timeout SN2_ACTION_TIMEOUT, default 6 h); every child runs inside it, the action releases at the end
#   extract  per new cell: src/tools/sn1_extract_terrain.py -> <Workspace>/sn1_extract/<set> (auto water point; 0 triangles = empty, skipped);
#            gate topo_check nonmanifold_edges == 0 and interior_open_edges == 0
#   seams    src/tools/sn1_seam_check.py between every face-sharing pair of (new + imported) sets: 0 open edges across the shared face
#   import   ONE editor session: src/modkit/scripts/sn1terrain_import.py per cell, then sn1terrain_state.py (state.json), then the editor is quit
#   cook     SN2_ALLOW_ATTACH_ABORTS=1 src/modkit/tools/cook_install.sh SN2EmptyWorld 2
#   plan     in-game verification plan src/mods/SN2AutoTest/plans/sn1area_<area>.json (one waypoint per new cell, 3 m above the seabed)
#   test     autotest_retry.sh sn1area_<area> --input engine; pass = result DONE and every cell: SN1PROBE trace HIT on a tile + ground surface all comps
# Restartable: extracted cells are kept (summary.json), imported cells are listed in <Workspace>/sn1_import/state.json (written from the editor).
# --reimport-all also re-imports every set listed in state.json (e.g. after L_SN2World was rebuilt). --replace-legacy spot1 deletes set spot1
# (actors + assets) first when a cell overlaps it. See research/terrain/import.md "Import an area" and .claude/skills/import-area/SKILL.md.
. "$(dirname "$0")/sn2_env.sh"
T="$SN2_REPO/src/tools"; MK="$SN2_REPO/src/modkit"; WS="$SN2_WORKSPACE"
SIA_ORIG_ARGS=("$@")
AREA=""; DRY=0; REPL=""; REALL=0; NOTEST=0; REGRESS=0
while [ $# -gt 0 ]; do case "$1" in
  --dry-run) DRY=1; shift;; --replace-legacy) REPL="$2"; shift 2;; --reimport-all) REALL=1; shift;; --no-test) NOTEST=1; shift;;
  --regress) REGRESS=1; shift;;
  *) AREA="${AREA:+$AREA }$1"; shift;; esac; done
[ -n "$AREA" ] || { sed -n 2,4p "$0"; exit 2; }
SLUG="$(printf '%s' "$AREA" | tr 'A-Z' 'a-z' | tr -c 'a-z0-9\n' '_' | sed 's/__*/_/g;s/^_//;s/_$//' | cut -c1-40)"
TS="$(date +%Y%m%d_%H%M%S)"
mkdir -p "$WS/reports" "$WS/sn1_import"
LOG="$WS/reports/sn1import_${SLUG}_${TS}.log"
PLANJ="$WS/sn1_import/plan_${SLUG}.json"
say() { echo "$(date +%H:%M:%S) $*" | tee -a "$LOG"; }
STAGE_T0=0; CUR=""
stage_begin() { CUR="$1"; STAGE_T0=$(date +%s); say "STAGE $1 START"; }
stage_end() { say "STAGE $CUR $1 ($(( $(date +%s) - STAGE_T0 )) s)${2:+ - $2}"; }
fail() { stage_end FAIL "$1"; say "SUMMARY FAIL at stage $CUR: $1 (log $LOG)"; exit 1; }
PYR=(python -I)
RESOLVE_ARGS=(); [ -n "$REPL" ] && RESOLVE_ARGS+=(--replace-legacy "$REPL")

stage_begin resolve
"${PYR[@]}" "$T/sn1_area_resolve.py" "${RESOLVE_ARGS[@]}" --json "$PLANJ" $AREA 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || fail "resolver error"
TODO="$("${PYR[@]}" "$T/sn1_import_helper.py" todo "$PLANJ" "$WS" $([ $REALL = 1 ] && echo --reimport-all))"; TODO="${TODO//$'\r'/}"   # python prints CRLF on Windows; a stray CR turns '-500.0' into an argparse option flag
# restartability: skip cells that are verified imported (state.json) unless --reimport-all; empty cells (extract says 0 triangles) are skipped
NEWSETS=(); declare -A CEN
while read -r s cx cy cz; do [ -n "$s" ] && { NEWSETS+=("$s"); CEN[$s]="$cx $cy $cz"; }; done <<< "$TODO"
# resume marker: written when the import stage has saved and the editor is closed, removed when the in-game test passed.
# If it exists, the import is done and the run resumes at seams/cook/test with the sets recorded in it (a rerun after a failed cook or test).
PEND="$WS/sn1_import/pending_cook_${SLUG}.txt"; RESUME=0; RESUMESETS=()
[ -s "$PEND" ] && { RESUME=1; read -r -a RESUMESETS < "$PEND"; RESUMESETS=("${RESUMESETS[@]//$'\r'/}"); }
# the legacy set is deleted by the import stage; do not try again on a rerun
[ -n "$REPL" ] && [ -f "$WS/sn1_import/legacy_replaced_${REPL}.txt" ] && REPL=""
stage_end OK "${#NEWSETS[@]} cells to process: ${NEWSETS[*]}$([ $RESUME = 1 ] && echo " ; RESUME at cook with ${RESUMESETS[*]}")"
[ "$DRY" = 1 ] && { say "SUMMARY DRY-RUN done (no lock taken, nothing changed)"; exit 0; }

# ---- lock
stage_begin lock
. "$T/heavy_enter.sh"
heavy_enter --what sn1import --wait "${SN2_LOCK_WAIT:-10800}" --busy-exit 1 --timeout "${SN2_ACTION_TIMEOUT:-21600}" --then close --note "sn1_import_area $SLUG" -- "$0" "${SIA_ORIG_ARGS[@]}"
# Quit the editor after a clean save and wait on real signals. Measured 2026-11-28: quit request -> "Log file closed" took ~6 min
# (graceful shutdown of a 4.9 GB editor), and the process then stayed alive (idle, no window) until killed. So: wait up to
# QUIT_MAX s for the editor log to say "Log file closed"; then allow 30 s for the process to exit; if it is still alive its shutdown
# is finished and it is hung, so kill it (NOTE, not a failure).
EDLOG="${SN2_MODKIT_DIR:?set SN2_MODKIT_DIR in local.config}/Subnautica2-Project/Saved/Logs/Subnautica2.log"
QUIT_MAX="${SN1_QUIT_MAX:-900}"
quit_editor_wait() {
  # bounded: remote_execution.py recv() has no timeout, so a frozen editor that accepted the connection would block the quit request forever
  # (2026-12-01: the state script ran RAM out and froze the editor; research/process/responsiveness_probe.md "Overnight lag")
  timeout 120 python -I "$MK/tools/ue_run.py" -c "unreal.SystemLibrary.quit_editor()" >/dev/null 2>&1
  local t=0 closed=0
  while tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe" && [ $t -lt $QUIT_MAX ]; do
    tail -n 5 "$EDLOG" 2>/dev/null | grep -aq "Log file closed" && { closed=1; break; }
    sleep 5; t=$((t+5))
  done
  if tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe"; then
    if [ $closed = 1 ]; then
      for _ in 1 2 3 4 5 6; do tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe" || break; sleep 5; done
      if tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe"; then
        powershell -NoProfile -Command "Get-Process UnrealEditor -ErrorAction SilentlyContinue | Stop-Process -Force" >/dev/null 2>&1
        say "NOTE: editor hung at shutdown after clean save (editor log closed) - killed"
      fi
    else
      return 1
    fi
  fi
  return 0
}
# RAM guard (user stop rule 2026-12-01: stop when whole-machine free RAM is under 2 GB): checked before every set and by a watcher while a set is
# imported. Under SN1_MIN_FREE_MB (default 2048) the run stops cleanly: the editor is asked to quit (it does after the running script), the
# `fail` below exits and the cleanup trap waits for the quit / kills a hung editor, the heavy action releases. Under SN1_CRIT_FREE_MB
# (default 400) the watcher kills the editor at once (a quit request waits for the running script, and the machine would be swapping);
# sets saved before are kept, the interrupted set is redone on the rerun.
MINFREE="${SN1_MIN_FREE_MB:-2048}"; CRITFREE="${SN1_CRIT_FREE_MB:-400}"
free_mb() { local v; v="$(python -I "$T/free_ram_mb.py" 2>/dev/null)"; echo "${v//$'\r'/}"; }
ram_guard() {   # $1 = where; stops the run when free RAM is low
  local f; f="$(free_mb)"; say "  RAM guard ($1): free ${f:-?} MB (limit $MINFREE)"
  if [ -n "$f" ] && [ "$f" -lt "$MINFREE" ]; then
    say "STOP RAM: whole-machine free RAM $f MB is under $MINFREE MB at $1 - stopping, quitting the editor, releasing the lock"
    fail "RAM guard: free RAM $f MB < $MINFREE MB at $1 (rerun after freeing RAM; sets saved so far are kept)"
  fi
}
ram_watch() {   # background: $1 = flag file (the watcher runs while it exists); writes $1.low when free RAM fell under the limit
  local f
  while [ -f "$1" ]; do
    f="$(free_mb)"
    if [ -n "$f" ] && [ "$f" -lt "$MINFREE" ] && [ ! -f "$1.low" ]; then
      echo "$f" > "$1.low"; say "STOP RAM (watcher): free RAM $f MB < $MINFREE MB during an import - quit requested"
      timeout 120 python -I "$MK/tools/ue_run.py" -c "unreal.SystemLibrary.quit_editor()" >/dev/null 2>&1 &
    fi
    if [ -n "$f" ] && [ "$f" -lt "$CRITFREE" ]; then
      say "STOP RAM (watcher): free RAM $f MB < $CRITFREE MB - killing the editor"
      powershell -NoProfile -Command "Get-Process UnrealEditor -ErrorAction SilentlyContinue | Stop-Process -Force" >/dev/null 2>&1
    fi
    sleep 10
  done
}
EDITOR_STARTED=0
# Session-wide RAM watcher: runs from the editor launch until the editor is closed (state script, stamp check and quit included; the
# per-set watcher below only covers the sets, and on 2026-12-01 the editor froze after them with nothing watching).
SWFLAG=""; SWPID=""
session_watch_start() { SWFLAG="$WS/sn1_import/ram_watch_session_$$"; : > "$SWFLAG"; rm -f "$SWFLAG.low"; ram_watch "$SWFLAG" & SWPID=$!; }
session_watch_stop() { [ -n "$SWFLAG" ] && rm -f "$SWFLAG" "$SWFLAG.low"; [ -n "$SWPID" ] && wait "$SWPID" 2>/dev/null; SWFLAG=""; SWPID=""; }
cleanup() {
  if [ "$EDITOR_STARTED" = 1 ] && tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe"; then
    if [ "${QUIT_FAILED:-0}" = 1 ] || ! quit_editor_wait; then
      # Quit request got no "Log file closed" within QUIT_MAX: the editor is hung or unreachable (2026-11-30: kelpForest run 1,
      # editor idle 20+ min, lock leaked). Imported cells were saved earlier (each import ends with a reload check) and the
      # run is idempotent, so kill our own editor instead of leaking the lock; failed cells are redone on the rerun.
      powershell -NoProfile -Command "Get-Process UnrealEditor -ErrorAction SilentlyContinue | Stop-Process -Force" >/dev/null 2>&1
      sleep 5
      say "NOTE: editor did not close within ${QUIT_MAX}s after quit request - killed (cells saved before this point are kept)"
    fi
  fi
  session_watch_stop
  # the heavy action around this run closes anything still running and releases the lock
}
trap cleanup EXIT
stage_end OK "heavy action $SN2_HEAVY_ACTION"

# ---- extract
stage_begin extract
IMPORTSETS=()
for s in "${NEWSETS[@]}"; do
  D="$WS/sn1_extract/$s"
  if [ -f "$D/summary.json" ] && [ "$REALL" = 0 -o -d "$D" ]; then say "  $s: extract exists, reusing ($D)"
  else
    say "  $s: extracting centre ${CEN[$s]}"
    "${PYR[@]}" "$T/sn1_extract_terrain.py" --center ${CEN[$s]} --size 500 --out "$D" >> "$WS/reports/sn1import_${SLUG}_${TS}_extract_$s.log" 2>&1 || fail "extractor failed for $s (see ${LOG%.log}_extract_$s.log)"
  fi
  G="$("${PYR[@]}" "$T/sn1_import_helper.py" gate "$WS" "$s")"; RC=$?; G="${G//$'\r'/}"
  say "  $s: $G"
  if [ $RC = 3 ]; then say "  $s: EMPTY cell, skipped"; continue; fi
  [ $RC = 0 ] || fail "$s topology gate failed: $G"
  IMPORTSETS+=("$s")
done
[ $RESUME = 1 ] && [ "${#IMPORTSETS[@]}" = 0 ] && IMPORTSETS=("${RESUMESETS[@]}")
stage_end OK "${#IMPORTSETS[@]} cells with terrain"

# ---- seams: new sets against every other extracted set (imported ones included)
stage_begin seams
ALLX=(); for d in "$WS"/sn1_extract/*/; do n="$(basename "$d")"; case "$n" in origin_*|origin_prefix|spot1) continue;; esac; [ -f "$d/summary.json" ] && ALLX+=("$n"); done
if [ "${#IMPORTSETS[@]}" = 0 ]; then stage_end SKIP "no new cells"; else
  "${PYR[@]}" "$T/sn1_seam_check.py" "${ALLX[@]}" 2>&1 | tee -a "$LOG"
  [ "${PIPESTATUS[0]}" = 0 ] || fail "seam check found open edges across a shared face (fix the cut in sn1_extract_terrain.py, do not skip)"
  stage_end OK
fi

if [ "${#IMPORTSETS[@]}" = 0 ] && [ -z "$REPL" ]; then
  say "STAGE import SKIP - nothing to import"; say "STAGE cook SKIP"; say "STAGE test SKIP"; say "SUMMARY NO-OP: nothing new (idempotent)"; exit 0
fi

# ---- import (one editor session)
stage_begin import
if [ $RESUME = 1 ] && [ "${#NEWSETS[@]}" = 0 ]; then stage_end SKIP "already imported (resume marker $PEND)"; else
if ! tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe"; then
  EDITOR_STARTED=1
  bash "$MK/tools/launch_editor.sh" >> "$LOG" 2>&1 || fail "editor not launched"
fi
session_watch_start
UP=0
for i in $(seq 1 120); do timeout 60 python -I "$MK/tools/ue_run.py" -c "print('up')" >/dev/null 2>&1 && { UP=1; break; }; sleep 10; done
[ $UP = 1 ] || fail "editor did not answer ue_run.py within 20 min"
say "  editor answering after about $(( $(date +%s) - STAGE_T0 )) s"
if [ -n "$REPL" ]; then
  printf '%s\n' "$REPL" > "$WS/sn1_import_set.txt"
  timeout 1800 python -I "$MK/tools/ue_run.py" "$MK/scripts/sn1terrain_delete_set.py" >> "$LOG" 2>&1 || fail "delete of legacy set $REPL failed"
  say "  legacy set $REPL deleted from the level"
fi
restart_editor() {   # $1 = reason
  say "  $1: restarting the editor before the next set"
  quit_editor_wait || { QUIT_FAILED=1; fail "editor did not finish shutting down within ${QUIT_MAX}s"; }
  bash "$MK/tools/launch_editor.sh" >> "$LOG" 2>&1 || fail "editor not relaunched"
  UP=0; for i in $(seq 1 120); do timeout 60 python -I "$MK/tools/ue_run.py" -c "print('up')" >/dev/null 2>&1 && { UP=1; break; }; sleep 10; done
  [ $UP = 1 ] || fail "editor did not answer after restart"
}
SETHEAD="${SN1_SET_HEADROOM_MB:-2000}"   # free RAM a set may use on top of the guard limit (sets used 1.1-1.6 GB, kooshZone 2026-12-01)
NSET=0
for s in "${IMPORTSETS[@]}"; do
  # the editor never gives imported-cell memory back: restart it when the next set would push free RAM under the guard limit
  F="$(free_mb)"
  if [ $NSET -gt 0 ] && [ -n "$F" ] && [ "$F" -lt $((MINFREE + SETHEAD)) ]; then restart_editor "free RAM $F MB < $MINFREE + $SETHEAD MB"; fi
  NSET=$((NSET + 1))
  ram_guard "before set $s"
  printf '%s\n' "$s" > "$WS/sn1_import_set.txt"
  OUT="${LOG%.log}_import_$s.log"
  WFLAG="$WS/sn1_import/ram_watch_$$"; : > "$WFLAG"; rm -f "$WFLAG.low"; ram_watch "$WFLAG" & WPID=$!
  # --wait: after a set the editor stays busy (mesh cards, PSO) and ue_run finds no editor for minutes (grassyPlateaus 2026-11-30, kelpForest run 1)
  timeout 3600 python -I "$MK/tools/ue_run.py" --wait 900 "$MK/scripts/sn1terrain_import.py" > "$OUT" 2>&1; RC=$?
  rm -f "$WFLAG"; wait "$WPID" 2>/dev/null
  grep -a "\[SN1Mem\]" "$OUT" | sed 's/^.*\[SN1Mem\] //' | awk '{split($(NF-1),b,"="); if (b[2]+0>m) m=b[2]+0} END {print "  editor private peak in the set script: " m " MB"}' | tee -a "$LOG"
  PEAK=$(grep -a "\[SN1Mem\]" "$OUT" | sed 's/^.*\[SN1Mem\] //' | awk '{split($(NF-1),b,"="); if (b[2]+0>m) m=b[2]+0} END {print m+0}')
  [ -f "$WFLAG.low" ] && { QUIT_FAILED=1; fail "RAM guard: free RAM fell to $(cat "$WFLAG.low") MB during the import of $s (limit $MINFREE MB); editor asked to quit"; }
  grep -a "RELOAD CHECK PASSED\|NORMAL CHECK\|TRACE RESULT\|lost \|WARNING\|STOP" "$OUT" | cut -c1-260 | tee -a "$LOG"
  [ $RC = 0 ] && grep -aq "RELOAD CHECK PASSED" "$OUT" || fail "import of $s failed (see $OUT)"
  grep -aq "lost 0 (must be 0)" "$OUT" || fail "import of $s lost triangles (see $OUT)"
  # also restart when the editor itself is big (about 1.2 GB per cell, +5 GB at its first mesh build)
  if [ "${PEAK:-0}" -gt "${SN1_RESTART_MB:-13000}" ] && [ "$s" != "${IMPORTSETS[${#IMPORTSETS[@]}-1]}" ]; then
    restart_editor "editor private $PEAK MB > ${SN1_RESTART_MB:-13000}"; NSET=0
  fi
done
# the state script loads tile meshes: only this run's sets (state_request.json); SN1_STATE_FULL=1 re-checks every set (500 meshes ran RAM out
# on 2026-12-01 with a 10 GB editor). Its RAM stop and timeout kill the editor at once (QUIT_FAILED) instead of a quit request it cannot answer.
printf '{"check": [%s], "full": %s}\n' "$(printf '"%s",' "${IMPORTSETS[@]}" | sed 's/,$//')" "$([ "${SN1_STATE_FULL:-0}" = 1 ] && echo true || echo false)" > "$WS/sn1_import/state_request.json"
timeout 1800 python -I "$MK/tools/ue_run.py" "$MK/scripts/sn1terrain_state.py" > "${LOG%.log}_state.log" 2>&1 || { QUIT_FAILED=1; fail "state script failed or timed out (see ${LOG%.log}_state.log)"; }
ram_stop_check() { [ -n "$SWFLAG" ] && [ -f "$SWFLAG.low" ] && { QUIT_FAILED=1; fail "RAM guard: free RAM fell to $(cat "$SWFLAG.low") MB during $1"; }; return 0; }
ram_stop_check "the state script"
grep -a "SET \|STATE" "${LOG%.log}_state.log" | cut -c1-260 | tee -a "$LOG"
for s in "${IMPORTSETS[@]}"; do
  V="$("${PYR[@]}" "$T/sn1_import_helper.py" verify "$WS" "$s")" || fail "state check: ${V//$'\r'/}"; V="${V//$'\r'/}"
  say "  $V"
done
# ambience stamp check (read only) and ocean tick-bake check; the bake is applied only when the check reports it lost
STAMPPY="$(cygpath -m "$MK/scripts/sn1biome_stamp.py")"; BAKEPY="$(cygpath -m "$MK/scripts/sn2world_ocean_tick_bake.py")"
STAMPLOG="${LOG%.log}_stamp.log"
timeout 1800 python -I "$MK/tools/ue_run.py" -c "import os; os.environ['SN2_STAMP_MODE']='check'; os.environ['SN2_STAMP_BIOMES']='all'; os.environ['SN2_STAMP_FILE']=r'$STAMPPY'; exec(open(os.environ['SN2_STAMP_FILE']).read())" > "$STAMPLOG" 2>&1 || say "  WARNING stamp check script failed (see $STAMPLOG)"
ram_stop_check "the stamp check"
grep -a "check mode\|DROPPED\|\[Stamp\].*MISMATCH\|\[Stamp\].*differs" "$STAMPLOG" | cut -c1-240 | tee -a "$LOG"
if grep -aq "DROPPED" "$STAMPLOG" || grep -aq "ocean tick ok False" "$STAMPLOG"; then
  say "  ocean tick bake lost: applying sn2world_ocean_tick_bake.py (recook needed, it is part of this run's cook)"
  timeout 1800 python -I "$MK/tools/ue_run.py" -c "import os; os.environ['SN2_TICK_BAKE_APPLY']='1'; exec(open(r'$BAKEPY').read())" > "${LOG%.log}_tickbake.log" 2>&1 || fail "tick bake failed (see ${LOG%.log}_tickbake.log)"
  grep -a "TickBake" "${LOG%.log}_tickbake.log" | tail -4 | cut -c1-240 | tee -a "$LOG"
fi
quit_editor_wait || { QUIT_FAILED=1; fail "editor did not finish shutting down within ${QUIT_MAX}s (log never closed)"; }
EDITOR_STARTED=0; session_watch_stop
[ -n "$REPL" ] && printf '%s\n' "$REPL" > "$WS/sn1_import/legacy_replaced_${REPL}.txt"
printf '%s\n' "${IMPORTSETS[*]}" > "$PEND"; rm -f "$PEND.cooked"
stage_end OK "${#IMPORTSETS[@]} cells imported"
fi

# ---- cook + install
stage_begin cook
# a resume with nothing new imported and a finished cook of exactly these sets (marker "$PEND.cooked", written below) skips the recook
if [ $RESUME = 1 ] && [ "${#NEWSETS[@]}" = 0 ] && [ -f "$PEND.cooked" ]; then
  stage_end SKIP "already cooked and installed (marker $PEND.cooked)"
else
SN2_ALLOW_ATTACH_ABORTS=1 bash "$MK/tools/cook_install.sh" SN2EmptyWorld 2 > "${LOG%.log}_cook.log" 2>&1; RC=$?
tail -4 "${LOG%.log}_cook.log" | cut -c1-240 | tee -a "$LOG"
[ $RC = 0 ] || fail "cook_install rc=$RC (see ${LOG%.log}_cook.log)"
printf '%s\n' "${IMPORTSETS[*]}" > "$PEND.cooked"
stage_end OK
fi

# ---- in-game verification
if [ "$NOTEST" = 1 ]; then say "STAGE plan SKIP (--no-test)"; say "STAGE test SKIP (--no-test)"; say "SUMMARY OK (not tested in game)"; exit 0; fi
stage_begin plan
PLANNAME="sn1area_${SLUG}"
PJ="$SN2_REPO/src/mods/SN2AutoTest/plans/${PLANNAME}.json"
# restrict the plan to the cells imported in this run
"${PYR[@]}" - "$PLANJ" "${IMPORTSETS[@]}" > "$WS/sn1_import/plan_${SLUG}_run.json" <<'PYEOF'
import json, sys
p = json.load(open(sys.argv[1], encoding="utf-8"))
keep = set(sys.argv[2:])
p["cells"] = [dict(c, status="new") for c in p["cells"] if c["set"] in keep]
print(json.dumps(p))
PYEOF
"${PYR[@]}" "$T/sn1_area_plan.py" "$WS/sn1_import/plan_${SLUG}_run.json" "$PJ" --name "$PLANNAME" 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || fail "could not place a waypoint for every cell"
stage_end OK "$PJ"
stage_begin test
NW=${#IMPORTSETS[@]}
TMO=$(( 240 + 90 * NW )); [ $TMO -lt 420 ] && TMO=420
say "  timeout $TMO s = launch/menu/world load about 240 s + 90 s per waypoint, floor 420 s"
bash "$T/autotest_retry.sh" "$PLANNAME" --input engine --timeout "$TMO" --timeout-reason "first run of this plan; estimate 240 s load + 90 s per waypoint" 2>&1 | tee -a "$LOG" | tail -5
RUNDIR="$(ls -d "$WS/autotest/"*_"$PLANNAME" 2>/dev/null | tail -1)"
RES="$(cat "$RUNDIR/result.txt" 2>/dev/null)"
say "  run folder $RUNDIR result $RES"
[ "$RES" = DONE ] || fail "in-game run ended $RES"
bash "$T/sn1_import_check_run.sh" "$RUNDIR" "${IMPORTSETS[@]}" 2>&1 | tee -a "$LOG"
[ "${PIPESTATUS[0]}" = 0 ] || fail "in-game verification: a cell has no terrain under the camera or tiles are not ground surface"
stage_end OK
if [ "$REGRESS" = 1 ]; then
  stage_begin regress
  bash "$T/autotest.sh" uwconfirm_sn2 --input engine --timeout 300 --timeout-reason "regression check, same plan as before" >> "$LOG" 2>&1
  R2="$(cat "$(ls -d "$WS/autotest/"*_uwconfirm_sn2 | tail -1)/result.txt" 2>/dev/null)"
  [ "$R2" = DONE ] || fail "uwconfirm_sn2 ended $R2"
  stage_end OK
fi
rm -f "$PEND" "$PEND.cooked"
say "SUMMARY OK: ${#IMPORTSETS[@]} cells imported, cooked, verified in game (shots in $RUNDIR/shots)"
