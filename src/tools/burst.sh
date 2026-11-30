#!/usr/bin/env bash
# Burst comparison (time-varying effects, e.g. caustics): the same pod-relative pose in L_SN2World (our mods) and in stock L_Main,
# 8 frames over 1 s each (autotest view "burst"), compiled into <Workspace>/burst/<ts>/compare_<view>.png (mod above, stock below).
# Usage: bash src/tools/burst.sh [--only mod|stock] [burst.py plan options: --offset X,Y,Z --mod-at X,Y,Z --views NAME:YAW:PITCH,... --frames N --span S]
#   --mod-at = absolute camera position (UE cm) for the mod run only, instead of the pod offset (e.g. a shallow SN1 spot; pair with --only mod).
# Run with run_in_background (two game runs, ~10 min). One heavy action for the whole job (queues up to SN2_LOCK_WAIT s, default 3600).
# Stock run: the LogicMods paks (SN2EmptyWorld, SN2BugShot) are moved to Content/Paks_burst_disabled/ while the lock is held and moved back
# on exit (trap; a leftover stash from an aborted run is restored first). UE4SS Lua mods (the harness) stay. Start = Shallows (Deep crashes in L_Main).
. "$(dirname "$0")/sn2_env.sh"
TOOLS="$SN2_REPO/src/tools"
BURST_ORIG_ARGS=("$@")
ONLY=""; [ "$1" = --only ] && { ONLY="$2"; shift 2; }
PAKS="$SN2_GAME_DIR/Subnautica2/Content/Paks/LogicMods"
STASH="$SN2_GAME_DIR/Subnautica2/Content/Paks_burst_disabled"
OUTD="$SN2_WORKSPACE/burst/$(date +%Y%m%d_%H%M%S)"; mkdir -p "$OUTD"

restore_paks() {
  [ -d "$STASH" ] || return 0
  for d in "$STASH"/*/; do
    [ -d "$d" ] || continue
    n=$(basename "$d")
    if [ -e "$PAKS/$n" ]; then echo "WARNING: $PAKS/$n exists again (reinstalled meanwhile?); stash kept at $d"; else mv "$d" "$PAKS/$n" && echo "restored pak mod $n"; fi
  done
  rmdir "$STASH" 2>/dev/null
}
# the whole job is one heavy action (src/tools/heavy_action.sh); a direct call wraps itself in it (exit 2 if the lock is not granted)
. "$TOOLS/heavy_enter.sh"
heavy_enter --what game --wait "${SN2_LOCK_WAIT:-3600}" --busy-exit 2 --timeout "${SN2_ACTION_TIMEOUT:-7200}" --then close --note "burst caustics compare" -- "$0" "${BURST_ORIG_ARGS[@]}"
cleanup() { restore_paks; rm -f "$SN2_REPO/src/mods/SN2AutoTest/plans/burst_mod.json" "$SN2_REPO/src/mods/SN2AutoTest/plans/burst_stock.json"; }
trap cleanup EXIT
trap 'exit 130' INT TERM
restore_paks   # leftover from an aborted run
python "$TOOLS/burst.py" plan "$@" || exit 2
cp "$SN2_REPO/src/mods/SN2AutoTest/plans/burst_mod.json" "$SN2_REPO/src/mods/SN2AutoTest/plans/burst_stock.json" "$OUTD/"

last_run() { ls -d "$SN2_WORKSPACE/autotest/"*_"$1" 2>/dev/null | tail -1; }
MOD=""; STOCK=""
if [ "$ONLY" != stock ]; then
  [ -d "$PAKS/SN2EmptyWorld" ] || { echo "SN2EmptyWorld pak not installed - the mod run would not be L_SN2World"; exit 2; }
  SN2_START=Shallows bash "$TOOLS/autotest_retry.sh" burst_mod --input engine --timeout 600
  MOD=$(last_run burst_mod); echo "MOD_RUN $MOD $(cat "$MOD/result.txt" 2>/dev/null)"
fi
if [ "$ONLY" != mod ]; then
  mkdir -p "$STASH"
  for n in SN2EmptyWorld SN2BugShot; do [ -d "$PAKS/$n" ] && mv "$PAKS/$n" "$STASH/$n" && echo "disabled pak mod $n"; done
  SN2_START=Shallows bash "$TOOLS/autotest_retry.sh" burst_stock --input engine --timeout 600
  STOCK=$(last_run burst_stock); echo "STOCK_RUN $STOCK $(cat "$STOCK/result.txt" 2>/dev/null)"
  restore_paks
fi
[ -n "$MOD" ] && python "$TOOLS/burst.py" montage "$(cygpath -w "$MOD")" "$(cygpath -w "$OUTD/montage_mod.png")" "OUR MOD (L_SN2World)"
[ -n "$STOCK" ] && python "$TOOLS/burst.py" montage "$(cygpath -w "$STOCK")" "$(cygpath -w "$OUTD/montage_stock.png")" "STOCK SN2 (L_Main)"
[ -n "$MOD" ] && [ -n "$STOCK" ] && python "$TOOLS/burst.py" compare "$(cygpath -w "$MOD")" "$(cygpath -w "$STOCK")" "$(cygpath -w "$OUTD")"
{ echo "mod_run=$MOD"; echo "stock_run=$STOCK"; for r in $MOD $STOCK; do grep -h "BURST\|VIEWERR" "$r/driver.log"; done; } > "$OUTD/burst_info.txt"
echo "BURST_OUT $OUTD"
