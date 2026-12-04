#!/usr/bin/env bash
# Switch the game between modded and vanilla (game closed).
#   bash src/tools/game_mods.sh off     move UE4SS + our pak mods out of <GameDir> into <RepoDir>/game_mods/ (git-ignored)
#                                       and clear the WorldLevel override, so New Game starts vanilla L_Main
#   bash src/tools/game_mods.sh on      move them back (the SN2EmptyWorld lobby actor sets WorldLevel again by itself)
#   bash src/tools/game_mods.sh status  show where each item is and the current WorldLevel
# Why WorldLevel: UWELobbyStatics.SetWorldLevel (called by SN2EmptyWorld in the lobby) persists the map in
# GameUserSettings.ini [UWE.PersistentInfo] WorldLevel=...; with the mod gone New Game fails with
# "Failed to load package '/Game/Mods/SN2EmptyWorld/L_SN2World'" (2026-12-02).
set -u
. "$(dirname "$0")/sn2_env.sh"
G="$SN2_GAME_DIR/Subnautica2"
S="$SN2_REPO/game_mods"
INI="${LOCALAPPDATA:-$HOME/AppData/Local}/Subnautica2/Saved/Config/Windows/GameUserSettings.ini"
ITEMS="Binaries/Win64/dwmapi.dll Binaries/Win64/ue4ss Content/Paks/LogicMods/SN2EmptyWorld Content/Paks/LogicMods/SN2BugShot"

game_running() { tasklist 2>/dev/null | grep -qi "^Subnautica2"; }
worldlevel() { grep -m1 '^WorldLevel=' "$INI" 2>/dev/null || echo "WorldLevel=(not set: vanilla L_Main)"; }

status() {
  for f in $ITEMS; do
    if [ -e "$G/$f" ]; then w="game"; elif [ -e "$S/$f" ]; then w="game_mods"; else w="MISSING"; fi
    printf '%-42s %s\n' "$f" "$w"
  done
  worldlevel
}

move_all() {  # $1 = from dir, $2 = to dir
  local rc=0
  for f in $ITEMS; do
    # an empty leftover folder tree at the target (seen 2026-12-04: ue4ss/Mods recreated empty while the mods were off) is no copy
    if [ -d "$2/$f" ] && [ -e "$1/$f" ] && [ -z "$(find "$2/$f" -type f | head -1)" ]; then rm -r "$2/$f"; fi
    if [ -e "$2/$f" ]; then echo "skip $f: already in $2"; rc=1; continue; fi
    [ -e "$1/$f" ] || { echo "absent $f"; continue; }
    mkdir -p "$(dirname "$2/$f")" && mv "$1/$f" "$2/$f" && echo "moved $f" || { echo "FAILED $f"; rc=1; }
  done
  return $rc
}

case "${1:-status}" in
  status) status ;;
  off|on)
    game_running && { echo "game is running: quit it first"; exit 1; }
    if [ "$1" = off ]; then
      move_all "$G" "$S"; rc=$?
      [ -f "$INI" ] && cp "$INI" "$S/GameUserSettings.ini.bak" && sed -i '/^WorldLevel=\/Game\/Mods\//d' "$INI"
    else
      move_all "$S" "$G"; rc=$?
    fi
    status; exit $rc ;;
  *) echo "usage: game_mods.sh off|on|status"; exit 2 ;;
esac
