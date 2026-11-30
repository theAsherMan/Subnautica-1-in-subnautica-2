#!/usr/bin/env bash
# Copy a mod from src/mods into the game and into the drop-in install bundle.
# Usage: bash src/tools/install_mod.sh <ModName>        e.g. bash src/tools/install_mod.sh SN2BugShot
# Copies Scripts/ and data/ (if present), creates enabled.txt, and registers the mod in mods.txt. Paths come from local.config.
set -euo pipefail
. "$(dirname "$0")/sn2_env.sh"
MOD="${1:?mod name}"
# the game folder is shared by parallel sessions: install only inside a heavy action (src/tools/heavy_action.sh). A direct call wraps
# itself in a one-step action (tries the lock once, SN2_LOCK_WAIT=<s> queues; exit 4 if not granted). While your own action keeps the game
# open, install through it: bash src/tools/heavy_action.sh attach -- bash src/tools/install_mod.sh <Mod>  (or relaunch_on_exit.sh --install)
. "$(dirname "$0")/heavy_enter.sh"
heavy_enter --what game --wait "${SN2_LOCK_WAIT:-0}" --busy-exit 4 --timeout "${SN2_ACTION_TIMEOUT:-600}" --then close --note "install_mod $MOD" -- "$0" "$@"
SRC="$SN2_REPO/src/mods/$MOD"
# refuse Lua files with raw control characters (CR or anything < 0x20 except TAB/LF), see check_lua_ctl.py (2026-11-19 incident)
python "$(dirname "$0")/check_lua_ctl.py" "$SRC/Scripts/"*.lua || { echo "NOT INSTALLED: raw control characters in Lua (file:line above)"; exit 5; }
GAME="$SN2_UE4SS_DIR/Mods"
BUNDLE="$SN2_WORKSPACE/install/Win64/ue4ss/Mods"
[ -f "$SRC/Scripts/main.lua" ] || { echo "no $SRC/Scripts/main.lua"; exit 1; }
[ -d "$GAME" ] || { echo "UE4SS Mods folder not found: $GAME (install UE4SS, check SN2_GAME_DIR)"; exit 1; }
for DST in "$GAME" "$BUNDLE"; do
  mkdir -p "$DST/$MOD/Scripts"
  cp "$SRC/Scripts/"*.lua "$DST/$MOD/Scripts/"
  if [ -d "$SRC/data" ]; then mkdir -p "$DST/$MOD/data"; cp -r "$SRC/data/." "$DST/$MOD/data/"; fi
  : > "$DST/$MOD/enabled.txt"
  touch "$DST/mods.txt"
  grep -q "^$MOD :" "$DST/mods.txt" || printf '%s : 1\n' "$MOD" >> "$DST/mods.txt"
done
echo "installed $MOD ($(wc -l < "$SRC/Scripts/main.lua") lines) into game + bundle"
if tasklist 2>/dev/null | grep -qi "Subnautica2-Win64"; then
  echo "NOTE: the game is running; UE4SS only reads Lua at launch -> quit + relaunch to pick this up"
fi
