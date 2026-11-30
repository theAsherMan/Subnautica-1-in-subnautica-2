#!/usr/bin/env bash
# Relaunch the game after the tester quits it: queues a DETACHED heavy action (src/tools/heavy_action.sh) that waits for the heavy lock (the
# running game's action releases it when the game exits), checks the game is really gone (3 checks 2 s apart, + 4 s), installs the given
# mods, then launches through launch_game.sh. The action keeps the lock until that new game exits (or its claim timeout / end / session end).
# Usage: bash src/tools/relaunch_on_exit.sh [--install <Mod>]... [game args...]
# Run it with the Bash tool's run_in_background=true; it returns (one notification) when the relaunch is sent.
# NOTE: tasklist truncates image names to 25 chars -> match "Subnautica2-Win64", not the full exe name.
. "$(dirname "$0")/sn2_env.sh"
T="$(cd "$(dirname "$0")" && pwd)"
STEPS=('gone=0; while [ $gone -lt 3 ]; do if tasklist 2>/dev/null | grep -qi "Subnautica2-Win64"; then gone=0; else gone=$((gone+1)); fi; sleep 2; done; echo "game exited at $(date +%H:%M:%S); relaunching"; sleep 4')
while [ "${1:-}" = --install ]; do STEPS+=("$(printf '%q ' bash "$T/install_mod.sh" "$2")"); shift 2; done
STEPS+=("$(printf '%q ' bash "$T/launch_game.sh" "$@")")
exec bash "$T/heavy_action.sh" run --what game --wait "${SN2_LOCK_WAIT:-7200}" --timeout "${SN2_ACTION_TIMEOUT:-14400}" --then wait --detach --note "relaunch" -- "${STEPS[@]}"
