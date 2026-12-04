#!/usr/bin/env bash
# Exit 0 while Steam is still working on a launch it was asked for (downloading an update first, install script, cloud sync, ...).
# Usage: bash src/tools/steam_launch_busy.sh <steam dir> <appid> <since "YYYY-MM-DD HH:MM:SS">
# Reads <steam dir>/logs/console_log.txt: busy = the newest "GameAction [AppID <appid>" line is not older than <since> and its task is not
# Completed. A launch waiting on a Steam dialog ("waiting for user response") is not busy (nobody may answer it).
# Why (2026-12-04): Steam downloaded a 462 MB game update before starting the game; the launch took 9 min 18 s, past heavy_action's 300 s
# appear window, so the action released the lock and the game then ran unlocked.
log="$1/logs/console_log.txt"
[ -f "$log" ] || exit 1
last=$(grep -a "GameAction \[AppID $2," "$log" | tail -1)
[ -n "$last" ] || exit 1
ts=$(printf '%s' "$last" | sed -n 's/^\[\([0-9-]* [0-9:]*\)\].*/\1/p')
[[ "$ts" < "$3" ]] && exit 1
printf '%s' "$last" | grep -q "task to Completed\|waiting for user response" && exit 1
exit 0
