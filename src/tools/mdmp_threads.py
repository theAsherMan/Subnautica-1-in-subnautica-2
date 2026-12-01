#!/usr/bin/env python3
"""List every thread of a minidump with RIP, RSP and the return addresses found in its saved stack (GC-watchdog diagnosis).

Usage: python -I mdmp_threads.py <dump.dmp> [--frames N] [--exe-only] [--names]
  Reads the ThreadList stream (3), ThreadNames stream (24) when present, and the memory list streams (5 / 9).
  For each thread prints: tid, name, RIP (module+offset), RSP, then up to N stack values that point into the game exe or other
  modules (sorted by stack depth, deepest last). Offsets are RVAs; map them with the CL-131439 RVA map in
  research/crashes/gc_watchdog_exe_analysis.md. Test-only diagnosis tool, read-only.
"""
import struct
import sys

args = sys.argv[1:]
frames = 14
exe_only = False
if '--frames' in args:
    i = args.index('--frames')
    frames = int(args[i + 1])
    del args[i:i + 2]
if '--exe-only' in args:
    exe_only = True
    args.remove('--exe-only')
path = args[0]
d = open(path, 'rb').read()
sig, ver, nstreams, dirrva = struct.unpack_from('<4sIII', d, 0)
streams = {}
for i in range(nstreams):
    st, size, rva = struct.unpack_from('<III', d, dirrva + 12 * i)
    streams.setdefault(st, []).append((size, rva))
print('streams present:', sorted(streams))


def mstring(rva):
    n = struct.unpack_from('<I', d, rva)[0]
    return d[rva + 4:rva + 4 + n].decode('utf-16le', 'replace')


mods = []
if 4 in streams:
    size, rva = streams[4][0]
    n = struct.unpack_from('<I', d, rva)[0]
    for i in range(n):
        off = rva + 4 + 108 * i
        base, simg, cks, ts, namerva = struct.unpack_from('<QIIII', d, off)
        mods.append((base, simg, mstring(namerva).replace(chr(92), '/').split('/')[-1]))


def modfor(addr):
    for base, size, name in mods:
        if base <= addr < base + size:
            return name, addr - base
    return None, None


mem = []
if 9 in streams:
    size, mrva = streams[9][0]
    n, baserva = struct.unpack_from('<QQ', d, mrva)
    cur = baserva
    for i in range(n):
        start, msz = struct.unpack_from('<QQ', d, mrva + 16 + 16 * i)
        mem.append((start, msz, cur))
        cur += msz
if 5 in streams:
    size, mrva = streams[5][0]
    n = struct.unpack_from('<I', d, mrva)[0]
    for i in range(n):
        start, msz, drva = struct.unpack_from('<QII', d, mrva + 4 + 16 * i)
        mem.append((start, msz, drva))
print('memory ranges:', len(mem), 'bytes saved: %d MB' % (sum(m[1] for m in mem) // (1 << 20)))


def read(addr, n):
    for start, msz, frva in mem:
        if start <= addr and addr + n <= start + msz:
            o = frva + (addr - start)
            return d[o:o + n]
    return None


names = {}
if 24 in streams:
    size, rva = streams[24][0]
    n = struct.unpack_from('<I', d, rva)[0]
    for i in range(n):
        tid, namerva = struct.unpack_from('<IQ', d, rva + 4 + 12 * i)
        names[tid] = mstring(namerva)

if 3 not in streams:
    print('no ThreadList stream')
    sys.exit(1)
size, rva = streams[3][0]
n = struct.unpack_from('<I', d, rva)[0]
print('threads:', n)
for i in range(n):
    o = rva + 4 + 48 * i
    tid, susp, pri_class, pri, teb, stk_start, stk_size, stk_rva, ctx_size, ctx_rva = struct.unpack_from('<IIIIQQIIII', d, o)
    rsp = struct.unpack_from('<Q', d, ctx_rva + 0x98)[0]
    rip = struct.unpack_from('<Q', d, ctx_rva + 0xF8)[0]
    mname, moff = modfor(rip)
    print('--- thread %d %s suspend=%d rip=%s+0x%X rsp=0x%X stack_saved=%d' % (tid, names.get(tid, ''), susp, mname, moff or 0, rsp, stk_size))
    shown = 0
    # stack bytes: the thread's own saved stack range first, else the memory list
    for j in range(0, 16384, 8):
        b = read(rsp + j, 8)
        if not b:
            break
        v = struct.unpack('<Q', b)[0]
        nm, off = modfor(v)
        if nm and (nm.startswith('Subnautica2') or (not exe_only and nm.endswith('.dll'))):
            print('    rsp+0x%04X %s+0x%X' % (j, nm, off))
            shown += 1
            if shown >= frames:
                break
