#!/usr/bin/env bash
# Memory + game-disk counter logger for the GC-watchdog drain test (research/crashes/gc_watchdog_drain_2026-12-01.md "3. Memory pressure and paging: what the data says").
# Read-only, unelevated (typeperf, 1 Hz). Not a heavy job: it only reads counters.
#   bash src/tools/mem_perf_log.sh start [OUTPREFIX] [MAXSECONDS]   -> OUTPREFIX_sys.csv (always) and OUTPREFIX_game.csv (once the game exe is up)
#   bash src/tools/mem_perf_log.sh stop  [OUTPREFIX]
# Default OUTPREFIX = <Workspace>/reports/memperf_<timestamp>; default MAXSECONDS = 900 (typeperf ends by itself).
# _sys.csv columns: Memory Page Reads/sec, Pages Input/sec, Pages Output/sec, Available MBytes, Standby Cache Normal Priority Bytes,
#   Free & Zero Page List Bytes, Paging File % Usage, D: Disk Reads/sec, D: Disk Read Bytes/sec, D: Avg. Disk sec/Read, D: % Idle Time,
#   MsMpEng + System process IO Read Operations/sec.
# _game.csv: the game process IO Read Operations/sec and IO Read Bytes/sec (started when the exe exists; PDH needs the instance at start).
# Compare per second: D: Disk Reads/sec  vs  game IO Read Operations/sec + Page Reads/sec  (what is left is other processes / Defender).
# D: is the game disk on the development machine (PhysicalDisk instance "0 D:"); change DISK below on another machine.
. "$(dirname "$0")/sn2_env.sh"
DISK='0 D:'
cmd="${1:-}"; shift || true
PFX="${1:-}"; MAXS="${2:-900}"
mkdir -p "$SN2_WORKSPACE/reports"
if [ -z "$PFX" ]; then
  if [ "$cmd" = "stop" ]; then PFX="$(ls -t "$SN2_WORKSPACE"/reports/memperf_*_pids.txt 2>/dev/null | head -1)"; PFX="${PFX%_pids.txt}"
  else PFX="$SN2_WORKSPACE/reports/memperf_$(date +%Y%m%d_%H%M%S)"; fi
fi
case "$cmd" in
  start)
    SYSCSV="$(cygpath -w "${PFX}_sys.csv")"; GAMECSV="$(cygpath -w "${PFX}_game.csv")"
    MSYS_NO_PATHCONV=1 typeperf '\Memory\Page Reads/sec' '\Memory\Pages Input/sec' '\Memory\Pages Output/sec' '\Memory\Available MBytes' \
      '\Memory\Standby Cache Normal Priority Bytes' '\Memory\Free & Zero Page List Bytes' '\Paging File(_Total)\% Usage' \
      "\\PhysicalDisk($DISK)\\Disk Reads/sec" "\\PhysicalDisk($DISK)\\Disk Read Bytes/sec" "\\PhysicalDisk($DISK)\\Avg. Disk sec/Read" "\\PhysicalDisk($DISK)\\% Idle Time" \
      '\Process(MsMpEng)\IO Read Operations/sec' '\Process(System)\IO Read Operations/sec' \
      -si 1 -sc "$MAXS" -f CSV -y -o "$SYSCSV" > "${PFX}_sys.log" 2>&1 &
    echo $! > "${PFX}_pids.txt"
    ( for i in $(seq 1 "$MAXS"); do tasklist 2>/dev/null | grep -q "Subnautica2-Win64" && break; sleep 1; done
      MSYS_NO_PATHCONV=1 exec typeperf '\Process(Subnautica2-Win64-Shipping)\IO Read Operations/sec' '\Process(Subnautica2-Win64-Shipping)\IO Read Bytes/sec' \
        -si 1 -sc "$MAXS" -f CSV -y -o "$GAMECSV" ) > "${PFX}_game.log" 2>&1 &
    echo $! >> "${PFX}_pids.txt"
    echo "mem_perf_log started: ${PFX}_sys.csv ${PFX}_game.csv (max ${MAXS}s)"
    ;;
  stop)
    [ -f "${PFX}_pids.txt" ] || { echo "no pid file for ${PFX}"; exit 1; }
    while read -r p; do kill "$p" 2>/dev/null; done < "${PFX}_pids.txt"
    rm -f "${PFX}_pids.txt"
    echo "mem_perf_log stopped: ${PFX}"
    ;;
  *) echo "usage: mem_perf_log.sh start [OUTPREFIX] [MAXSECONDS] | stop [OUTPREFIX]"; exit 2 ;;
esac
