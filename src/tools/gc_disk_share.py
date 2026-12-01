#!/usr/bin/env python3
"""GC-watchdog purge window: how much of the game disk's read traffic is the game's own IoStore reads (research/crashes/gc_watchdog_drain_2026-12-01.md).

Two modes, both read-only:
  python -I gc_disk_share.py runs <autotest folder>
      For every gc_ab_test.sh run folder that has disk_perf.csv + proc_io.csv + purge_window.txt (H8 series 2026-11-25/26, local time = UTC+8
      on the development machine): mean D: Disk Reads/sec and Read Bytes/sec in the purge window against the game process IO Read
      Operations/sec and IO Read Bytes/sec; 'other' = D: reads not issued by the game through ReadFile (paging hard faults, mapped-file faults,
      Defender, other processes; process IO counters do NOT count paging I/O). Needs the (0 D:) instance names of that machine.
  python -I gc_disk_share.py mem <OUTPREFIX> <HH:MM:SS from> <HH:MM:SS to>
      Per second, for the files written by src/tools/mem_perf_log.sh (OUTPREFIX_sys.csv + OUTPREFIX_game.csv): D: reads/s, game reads/s,
      Memory Page Reads/s, Pages Input/s, Available MB, and 'unexplained' = D: reads - game reads - Page Reads. Times are the local clock.
"""
import csv
import datetime as dt
import glob
import os
import re
import sys

SEP = chr(92)


def load(path):
    rows = list(csv.reader(open(path, encoding='utf-8', errors='replace')))
    hdr = rows[0]
    out = []
    for r in rows[1:]:
        try:
            t = dt.datetime.strptime(r[0], '%m/%d/%Y %H:%M:%S.%f')
        except Exception:
            continue
        vals = []
        for v in r[1:]:
            try:
                vals.append(float(v))
            except Exception:
                vals.append(None)
        out.append((t, vals))
    return hdr, out


def colmap(hdr):
    m = {}
    for i, h in enumerate(hdr):
        if i:
            parts = h.split(SEP)
            m[parts[-2] + '|' + parts[-1]] = i - 1
    return m


def mode_runs(root):
    res = []
    for run in sorted(glob.glob(os.path.join(root, '*gc_ab*'))):
        pw = os.path.join(run, 'purge_window.txt')
        dp = os.path.join(run, 'disk_perf.csv')
        pp = os.path.join(run, 'proc_io.csv')
        if not (os.path.exists(pw) and os.path.exists(dp) and os.path.exists(pp)):
            continue
        m = re.search(r'from (\d+)\.(\d+)\.(\d+)-(\d+)\.(\d+)\.(\d+):\d+ to (\d+)\.(\d+)\.(\d+)-(\d+)\.(\d+)\.(\d+):\d+', open(pw).read())
        if not m:
            continue
        g = [int(x) for x in m.groups()]
        t0 = dt.datetime(g[0], g[1], g[2], g[3], g[4], g[5]) + dt.timedelta(hours=8)
        t1 = dt.datetime(g[6], g[7], g[8], g[9], g[10], g[11]) + dt.timedelta(hours=8)
        try:
            result = open(os.path.join(run, 'result.txt')).read().split()[0]
        except Exception:
            result = '?'
        hd, disk = load(dp)
        hp, proc = load(pp)
        cm = colmap(hd)
        try:
            dr = cm['PhysicalDisk(0 D:)|Disk Reads/sec']
            db = cm['PhysicalDisk(0 D:)|Disk Read Bytes/sec']
        except KeyError:
            continue
        sd = []
        for t, v in disk:
            if t0 + dt.timedelta(seconds=2) <= t <= t1 - dt.timedelta(seconds=1) and v[dr] is not None and proc:
                best = min(proc, key=lambda x: abs((x[0] - t).total_seconds()))
                if abs((best[0] - t).total_seconds()) > 1.5 or best[1][0] is None:
                    continue
                sd.append((v[dr], v[db] / 1e6, best[1][0], best[1][1] / 1e6))
        if len(sd) < 3:
            continue
        n = len(sd)
        res.append((os.path.basename(run), result, (t1 - t0).total_seconds(), n,
                    sum(x[0] for x in sd) / n, sum(x[2] for x in sd) / n, sum(x[1] for x in sd) / n, sum(x[3] for x in sd) / n))
    print('run                          result     purge_s  n  D:rd/s game rd/s other rd/s other share | D:MB/s game MB/s')
    for r in res:
        other = r[4] - r[5]
        print('%-28s %-10s %7.1f %3d %7.0f %9.0f %10.0f %9.0f%% | %6.1f %8.1f' % (r[0], r[1], r[2], r[3], r[4], r[5], other, 100 * other / r[4], r[6], r[7]))


def mode_mem(prefix, f, t):
    hs, sysrows = load(prefix + '_sys.csv')
    hg, gamerows = load(prefix + '_game.csv') if os.path.exists(prefix + '_game.csv') else ([], [])
    cs = colmap(hs)
    day = sysrows[0][0].date()
    a = dt.datetime.combine(day, dt.datetime.strptime(f, '%H:%M:%S').time())
    b = dt.datetime.combine(day, dt.datetime.strptime(t, '%H:%M:%S').time())
    print('time     D:rd/s game rd/s PageReads/s PagesIn/s AvailMB  unexplained rd/s | D:MB/s idle%')
    tot = [0, 0, 0, 0]
    n = 0
    for tt, v in sysrows:
        if not (a <= tt <= b) or v[cs['PhysicalDisk(0 D:)|Disk Reads/sec']] is None:
            continue
        d = v[cs['PhysicalDisk(0 D:)|Disk Reads/sec']]
        pr = v[cs['Memory|Page Reads/sec']]
        pin = v[cs['Memory|Pages Input/sec']]
        av = v[cs['Memory|Available MBytes']]
        gr = float('nan')
        if gamerows:
            best = min(gamerows, key=lambda x: abs((x[0] - tt).total_seconds()))
            if abs((best[0] - tt).total_seconds()) <= 1.5 and best[1][0] is not None:
                gr = best[1][0]
        un = d - gr - pr
        print('%s %7.0f %9.0f %11.0f %9.0f %7.0f %12.0f | %6.1f %5.0f' % (tt.strftime('%H:%M:%S'), d, gr, pr, pin, av, un,
              v[cs['PhysicalDisk(0 D:)|Disk Read Bytes/sec']] / 1e6, v[cs['PhysicalDisk(0 D:)|% Idle Time']]))
        if gr == gr:
            n += 1
            tot[0] += d
            tot[1] += gr
            tot[2] += pr
            tot[3] += un
    if n:
        print('MEAN D: %.0f game %.0f PageReads %.0f unexplained %.0f (reads/s, %d s)' % (tot[0] / n, tot[1] / n, tot[2] / n, tot[3] / n, n))


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'runs':
        mode_runs(sys.argv[2])
    elif len(sys.argv) >= 5 and sys.argv[1] == 'mem':
        mode_mem(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(__doc__)
