#!/usr/bin/env bash
# Cook + package the modkit project and install one Blueprint mod's pak chunk into the game's LogicMods folder
# (same steps as the SN2 Mod Tools "Cook & Install" menu, but scriptable and with TEMP inside SN2_MODKIT_DIR).
# Usage: bash src/modkit/tools/cook_install.sh <ModName> <ChunkId>      e.g. bash src/modkit/tools/cook_install.sh SN2Terrain 1
# ChunkId = Rules.ChunkId of Content/Mods/<ModName>/PAL_<ModName>. Log: <SN2_MODKIT_DIR>/cook_<ModName>.log
# First run builds the Shipping target (~12 min) + full cook (~7 min); later runs are incremental.
set -euo pipefail
. "$(dirname "$0")/../../tools/sn2_env.sh"
MOD="${1:?mod name}"; CHUNK="${2:?chunk id}"
# RAM: the cook is a heavy action (src/tools/heavy_action.sh). A direct call wraps itself in a one-step action (queues up to SN2_LOCK_WAIT s,
# default 3600, exit 4 if not granted; claim timeout SN2_ACTION_TIMEOUT, default 2 h). Inside an action (e.g. after editor steps) it just runs.
. "$SN2_REPO/src/tools/heavy_enter.sh"
heavy_enter --what cook --wait "${SN2_LOCK_WAIT:-3600}" --busy-exit 4 --timeout "${SN2_ACTION_TIMEOUT:-7200}" --then close --note "cook_install $MOD" -- "$0" "$@"
: "${SN2_MODKIT_DIR:?set SN2_MODKIT_DIR in local.config}"
ENGINE="${SN2_ENGINE_DIR:-$SN2_MODKIT_DIR/UE_5.6_SN2}"
PROJ="$SN2_MODKIT_DIR/Subnautica2-Project"
LOG="$SN2_MODKIT_DIR/cook_$MOD.log"
win() { cygpath -w "$1" 2>/dev/null || echo "$1"; }
export TEMP="$(win "$SN2_MODKIT_DIR/Temp")" TMP="$(win "$SN2_MODKIT_DIR/Temp")"
mkdir -p "$SN2_MODKIT_DIR/Temp"
cmd.exe //c "$(win "$ENGINE/Engine/Build/BatchFiles/RunUAT.bat") BuildCookRun -project=$(win "$PROJ/Subnautica2.uproject") -platform=Win64 -clientconfig=Shipping -build -cook -stage -pak -iostore -archive -archivedirectory=$(win "$PROJ")\\ -nocompileeditor -installed -iterativecooking -cookincremental -nop4 -utf8output -unattended" > "$LOG" 2>&1 || { echo "COOK FAILED - see $LOG"; tail -5 "$LOG"; exit 1; }
grep -E "Packages Cooked|BUILD SUCCESSFUL" "$LOG" | tail -2
# Guard: the cooker drops an attach it cannot do ("AttachTo: ... is not static, cannot attach ... which is static to it. Aborting.") and the cooked map
# silently loses the parent. Any such line for this mod's maps = failed cook unless SN2_ALLOW_ATTACH_ABORTS=1 (e.g. the known ocean WaterSpline lines).
ABORTS="$(grep -E "AttachTo: .*Aborting" "$LOG" | grep -F "/Game/Mods/$MOD/" || true)"
if [ -n "$ABORTS" ]; then
  echo "AttachTo aborts in the cook log for /Game/Mods/$MOD/ ($(echo "$ABORTS" | wc -l) lines):"
  echo "$ABORTS" | sed -E 's/^.*AttachTo: /  AttachTo: /' | cut -c1-330 | sort | uniq -c
  if [ "${SN2_ALLOW_ATTACH_ABORTS:-0}" != "1" ]; then
    echo "NOT INSTALLING (cooked map lost attachments). Fix the map, or set SN2_ALLOW_ATTACH_ABORTS=1 to install anyway. Log: $LOG"
    exit 3
  fi
  echo "SN2_ALLOW_ATTACH_ABORTS=1 set - installing despite the abort lines"
fi
PAKS="$PROJ/Windows/Subnautica2/Content/Paks"
DST="$SN2_GAME_DIR/Subnautica2/Content/Paks/LogicMods/$MOD"
if tasklist 2>/dev/null | grep -qi "Subnautica2-Win64"; then echo "game is running - quit it, then re-run to install"; exit 1; fi
mkdir -p "$DST"
# Copy to .new first, then swap all three, so a busy target cannot leave a mixed install (new .pak with old .ucas/.utoc).
# A 2.6 GB .ucas can be held briefly by a scanner after the game quits ("Device or resource busy", 2026-12-01): retry the swap.
for e in pak ucas utoc; do cp "$PAKS/pakchunk$CHUNK-Windows.$e" "$DST/$MOD.$e.new"; done
for e in ucas utoc pak; do
  ok=0; for try in 1 2 3 4 5 6; do mv -f "$DST/$MOD.$e.new" "$DST/$MOD.$e" 2>/dev/null && { ok=1; break; }; echo "install: $MOD.$e busy (try $try/6)"; sleep 10; done
  [ $ok = 1 ] || { echo "INSTALL FAILED: $DST/$MOD.$e stays busy; staged copy left at $MOD.$e.new"; exit 5; }
done
ls -la "$DST"
echo "installed $MOD (chunk $CHUNK). Uninstall = delete $DST"
