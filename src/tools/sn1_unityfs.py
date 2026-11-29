#!/usr/bin/env python
"""sn1_unityfs.py - minimal pure-Python UnityFS (Unity 2019.4, bundle format 7) reader for the Subnautica 1 Addressables bundles.
read_bundle(path) -> (data: bytes of all decompressed blocks, nodes: [(offset, size, flags, name)]).
Supports LZ4 / LZ4HC / uncompressed blocks (what SN1 uses); LZMA raises. The node whose name has no '.resS' suffix is the
SerializedFile (CAB-...); data[off:off+size] is that file. Use with python -I (run via importlib from sn1_objects.py).
Offline reading of the user's own install only; never commit extracted data.
"""
import struct


def lz4_block(src, usize):
    out = bytearray(); p = 0; n = len(src)
    while p < n:
        t = src[p]; p += 1
        ll = t >> 4
        if ll == 15:
            while True:
                b = src[p]; p += 1; ll += b
                if b != 255: break
        out += src[p:p+ll]; p += ll
        if p >= n: break
        off = src[p] | (src[p+1] << 8); p += 2
        ml = t & 15
        if ml == 15:
            while True:
                b = src[p]; p += 1; ml += b
                if b != 255: break
        ml += 4
        st = len(out) - off
        if off >= ml: out += out[st:st+ml]
        else:
            for i in range(ml): out.append(out[st+i])
    return bytes(out)
def read_bundle(path):
    d = open(path,'rb').read()
    assert d[:7] == b'UnityFS'
    p = 8
    ver, = struct.unpack_from('>i', d, p); p += 4
    p = d.index(b'\0', p) + 1
    p = d.index(b'\0', p) + 1
    size, csz, usz, flags = struct.unpack_from('>qIII', d, p); p += 20
    if ver >= 7: p = (p + 15) // 16 * 16
    if flags & 0x80: bi = d[len(d)-csz:]
    else: bi = d[p:p+csz]; p += csz
    ct = flags & 0x3F
    if ct == 0: bi = bi
    elif ct in (2,3): bi = lz4_block(bi, usz)
    else: raise Exception('lzma bundle info')
    q = 16
    nb, = struct.unpack_from('>i', bi, q); q += 4
    blocks = []
    for i in range(nb):
        u, c, f = struct.unpack_from('>IIH', bi, q); q += 10
        blocks.append((u,c,f))
    nn, = struct.unpack_from('>i', bi, q); q += 4
    nodes = []
    for i in range(nn):
        off, sz, fl = struct.unpack_from('>qqI', bi, q); q += 20
        e = bi.index(b'\0', q); name = bi[q:e].decode(); q = e + 1
        nodes.append((off, sz, fl, name))
    data = bytearray()
    for u, c, f in blocks:
        chunk = d[p:p+c]; p += c
        t = f & 0x3F
        if t == 0: data += chunk
        elif t in (2,3): data += lz4_block(chunk, u)
        else: raise Exception('lzma block')
    return bytes(data), nodes
