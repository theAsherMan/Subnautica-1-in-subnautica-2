#!/usr/bin/env bash
# Launch Subnautica 2 the way the Steam "Play" button does: steam.exe -applaunch 1962700 <args>. Steam is started minimized if needed (ensure_steam).
# No gameplay args by default (new games start through the map's own start rules, research/sn2/README.md). Only display args are passed by autotest.sh
# (-windowed -ResX=1920 -ResY=1080 -WinX=0 -WinY=0).
# Usage: bash src/tools/launch_game.sh [extra game args...]
#   Opt-in start override for manual use only: SN2_START=<Tag> bash src/tools/launch_game.sh   (adds -OverridePlayerStart=<Tag>; unset/none = nothing added)
# History: steam://run/<id>//<args>/ did not start the game (2026-11-18); until 2026-11-22 the Shipping exe was started directly with SteamAppId set.
. "$(dirname "$0")/sn2_env.sh"
# RAM: only one heavy job at a time across parallel sessions. The launch is a heavy action (src/tools/heavy_action.sh): a direct call wraps
# itself in a DETACHED one-step action and returns once the launch is sent; that action keeps the lock until the game exits (tester quits),
# the claim timeout (SN2_ACTION_TIMEOUT, default 4 h), `heavy_action.sh end`, or the Claude session ends. Busy: exit 4 (SN2_LOCK_WAIT=<s> queues).
. "$(dirname "$0")/heavy_enter.sh"
heavy_enter --what game --wait "${SN2_LOCK_WAIT:-0}" --busy-exit 4 --timeout "${SN2_ACTION_TIMEOUT:-14400}" --then wait --detach --note "launch_game" -- "$0" "$@"
heavy_expect '^Subnautica2-Win64'   # the action keeps the lock for this process once it appears
# Steam client must be running and logged in (else the game logs "Steam API failed to initialize" and exits, 2026-11-22): ensure_steam starts it
# minimized (steam.exe -silent) if needed and waits up to SN2_STEAM_WAIT s (default 90); exit 6 (the action then releases) if it does not become ready.
. "$(dirname "$0")/autotest_lib.sh"
ensure_steam "${SN2_STEAM_WAIT:-90}" || { echo "NOT LAUNCHED: Steam not ready"; exit 6; }
ARGS="$*"
case "${SN2_START:-none}" in none|"") ;; *) ARGS="-OverridePlayerStart=$SN2_START $ARGS";; esac
# A copy outside Steam's library (no steamapps/appmanifest_1962700.acf two levels up), e.g. the old build that matches the 5.6 modkit
# (research/code/modkit_setup.md): -applaunch would start Steam's installed build, so start this copy's Shipping exe directly with
# SteamAppId/SteamGameId set (the pre-2026-11-22 launch, git b949409; needs the running Steam client, checked above)
if [ ! -f "$SN2_GAME_DIR/../../appmanifest_1962700.acf" ]; then
  W="$(cygpath -w "$SN2_GAME_DIR/Subnautica2/Binaries/Win64")"
  [ -f "$SN2_GAME_DIR/Subnautica2/Binaries/Win64/Subnautica2-Win64-Shipping.exe" ] || { echo "NOT LAUNCHED: no Shipping exe in $W"; exit 6; }
  AL=""; [ -n "${ARGS// /}" ] && AL="-ArgumentList '${ARGS//\'/\'\'}'"
  powershell -NoProfile -c "\$env:SteamAppId='1962700'; \$env:SteamGameId='1962700'; Start-Process -FilePath '$W\\Subnautica2-Win64-Shipping.exe' -WorkingDirectory '$W' $AL" \
    || { echo "NOT LAUNCHED: Start-Process failed"; exit 6; }
  echo "launched directly (copy outside the Steam library: $SN2_GAME_DIR) with: $ARGS"
  exit 0
fi
# steam.exe path: registry HKCU\Software\Valve\Steam\SteamExe, else the path of the running steam.exe process
STEAMEXE=$(reg query 'HKCU\Software\Valve\Steam' //v SteamExe 2>/dev/null | tr -d '\r' | sed -n 's/^ *SteamExe *REG_SZ *//p')
if [ -z "$STEAMEXE" ] || ! [ -f "$(cygpath -u "$STEAMEXE" 2>/dev/null)" ]; then
  STEAMEXE=$(powershell -NoProfile -c "(Get-Process steam -ErrorAction SilentlyContinue | Select-Object -First 1).Path" | tr -d '\r')
fi
STEAMEXE_U=$(cygpath -u "$STEAMEXE" 2>/dev/null)
if [ -z "$STEAMEXE" ] || [ ! -f "$STEAMEXE_U" ]; then echo "NOT LAUNCHED: steam.exe path not found"; exit 6; fi
# Steam may download a game update before it starts the game (9 min on 2026-12-04): keep the appear window open while it works on this launch
heavy_expect_busy "bash '$(dirname "$0")/steam_launch_busy.sh' '$(dirname "$STEAMEXE_U")' 1962700 '$(date '+%F %T')'"
# shellcheck disable=SC2086
"$STEAMEXE_U" -applaunch 1962700 $ARGS
echo "launched via Steam (-applaunch 1962700) with: $ARGS"
