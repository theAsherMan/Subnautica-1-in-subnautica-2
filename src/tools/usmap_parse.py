"""Offline usmap (v4, uncompressed) parser for decoding COOKED unversioned property blobs (research/code/modkit_widgets.md, 2026-11-28).
Usage: python -I src/tools/usmap_parse.py <Subnautica2-*.usmap> <Struct> [<Struct> ...]   prints each struct with its super chain and, for the chain, the
derived-first global property index of every property (the index the unversioned header fragments count in: BP own properties first, then up the native chain).
Parsed from the format observed in the game build CL-131439 usmap; type id 28 = Optional (one inner type), 26 Enum, 9 Struct, 8 Array, 25 Set, 24 Map."""
import struct, sys, json, pickle
EXPL = True

def parse(path):
    d = open(path, 'rb').read()
    magic, ver = struct.unpack_from('<HB', d, 0)
    assert magic == 0x30C4
    p = 3
    if ver >= 1:
        hv = struct.unpack_from("<i", d, p)[0]; p += 4
        assert hv == 0
    comp = d[p]; p += 1
    csize, usize = struct.unpack_from('<II', d, p); p += 8
    assert comp == 0 and csize == usize, (comp, csize, usize)
    b = d[p:p + usize]
    q = 0
    def u8():
        nonlocal q; v = b[q]; q += 1; return v
    def u16():
        nonlocal q; v = struct.unpack_from('<H', b, q)[0]; q += 2; return v
    def u32():
        nonlocal q; v = struct.unpack_from('<I', b, q)[0]; q += 4; return v
    def i32():
        nonlocal q; v = struct.unpack_from('<i', b, q)[0]; q += 4; return v
    def i64():
        nonlocal q; v = struct.unpack_from('<q', b, q)[0]; q += 8; return v
    n = u32()
    names = []
    for _ in range(n):
        ln = u16() if ver >= 2 else u8()
        names.append(b[q:q + ln].decode('utf-8', 'replace')); q += ln
    def nm(i):
        return names[i] if i >= 0 else None
    ne = u32()
    enums = {}
    for _ in range(ne):
        en = nm(i32())
        cnt = u16() if ver >= 3 else u8()
        vals = []
        for _ in range(cnt):
            if EXPL:
                vals.append((i64(), nm(i32())))
            else:
                vals.append(nm(i32()))
        enums[en] = vals
    def ptype():
        t = u8()
        if t == 26:  # Enum
            inner = ptype(); en = nm(i32()); return ('Enum', inner, en)
        if t == 9:
            return ('Struct', nm(i32()))
        if t in (8, 25):
            return ('Array' if t == 8 else 'Set', ptype())
        if t == 28:
            return ("Optional", ptype())
        if t == 24:
            k = ptype(); v = ptype(); return ('Map', k, v)
        return (t,)
    ns = u32()
    structs = {}
    for _ in range(ns):
        sn = nm(i32()); sup = nm(i32())
        pc = u16(); spc = u16()
        props = []
        for _ in range(spc):
            si = u16(); ad = u8(); pn = nm(i32()); pt = ptype()
            props.append((si, ad, pn, pt))
        structs[sn] = {'super': sup, 'propcount': pc, 'props': props}
    return structs, enums



def chain_index(structs, name):
    """[(global_index, struct, local_index, prop_name, type)] derived-first for the super chain of `name`."""
    chain = []
    n = name
    while n and n in structs:
        chain.append(n)
        n = structs[n]['super']
    rows, base = [], 0
    for c in chain:                      # derived first
        for (si, ad, pn, pt) in sorted(structs[c]['props']):
            rows.append((base + si, c, si, pn, pt))
        base += structs[c]['propcount']
    return rows


if __name__ == '__main__':
    st, _en = parse(sys.argv[1])
    for nm_ in sys.argv[2:]:
        for r in chain_index(st, nm_):
            print(*r)
