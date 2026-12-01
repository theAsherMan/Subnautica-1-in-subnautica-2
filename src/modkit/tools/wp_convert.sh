#!/usr/bin/env bash
# Convert /Game/Mods/SN2EmptyWorld/L_SN2World to a World Partition level IN PLACE with the engine's WorldPartitionConvertCommandlet
# (research/terrain/streaming.md "Conversion"). Steps: 1) back up the mod content folder (+ external-actor folders) to
# <Workspace>/backups/L_SN2World_preWP_<timestamp>/, 2) run the commandlet headless (UnrealEditor-Cmd, no editor window).
# Must run inside a heavy action (what=editor) - the commandlet loads the whole map (all tiles) like the editor does.
# Usage: bash src/modkit/tools/wp_convert.sh [--backup-only]
# Flags: -AllowCommandletRendering is required (without it: 'The option "-AllowCommandletRendering" is required'); -NullRHI is also needed
# (without it: Assertion failed NumRefs > 0, ShaderResource.cpp:520). MSYS_NO_PATHCONV keeps Git Bash from rewriting /Game/... paths.
# Restore: delete Content/Mods/SN2EmptyWorld (+ the two __External*__/Mods/SN2EmptyWorld dirs) in the modkit project and copy the backup back.
set -euo pipefail
. "$(dirname "$0")/../../tools/sn2_env.sh"
: "${SN2_MODKIT_DIR:?set SN2_MODKIT_DIR in local.config}"
ENGINE="${SN2_ENGINE_DIR:-$SN2_MODKIT_DIR/UE_5.6_SN2}"
PROJ="$SN2_MODKIT_DIR/Subnautica2-Project"
win() { cygpath -w "$1" 2>/dev/null || echo "$1"; }
TS="$(date +%Y%m%d_%H%M%S)"
B="$SN2_WORKSPACE/backups/L_SN2World_preWP_$TS"
if [ -z "${WP_SKIP_BACKUP:-}" ]; then   # WP_SKIP_BACKUP=1: reuse an earlier backup (map unchanged since)
mkdir -p "$B/Content/Mods"
cp -r "$PROJ/Content/Mods/SN2EmptyWorld" "$B/Content/Mods/"
for d in __ExternalActors__ __ExternalObjects__; do
  if [ -d "$PROJ/Content/$d/Mods/SN2EmptyWorld" ]; then mkdir -p "$B/Content/$d/Mods"; cp -r "$PROJ/Content/$d/Mods/SN2EmptyWorld" "$B/Content/$d/Mods/"; fi
done
echo "BACKUP $B ($(du -sh "$B" | cut -f1))"
fi
[ "${1:-}" = "--backup-only" ] && exit 0
export TEMP="$(win "$SN2_MODKIT_DIR/Temp")" TMP="$(win "$SN2_MODKIT_DIR/Temp")"
UEDDC="$(win "$SN2_MODKIT_DIR/DDC")"
LOG="$SN2_MODKIT_DIR/wp_convert.log"
MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' env "UE-LocalDataCachePath=$UEDDC" "$ENGINE/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" "$(win "$PROJ/Subnautica2.uproject")" \
  -run=WorldPartitionConvertCommandlet /Game/Mods/SN2EmptyWorld/L_SN2World -AllowCommandletRendering -NullRHI -Verbose -unattended -nop4 -nosplash \
  -abslog="$(win "$LOG")" > "$SN2_MODKIT_DIR/wp_convert.out" 2>&1 && rc=0 || rc=$?
echo "commandlet exit $rc, log $LOG"
grep -E "LogWorldPartitionConvertCommandlet" "$LOG" | tail -40 | cut -c1-240
exit $rc
