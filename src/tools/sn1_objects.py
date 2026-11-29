#!/usr/bin/env python
"""sn1_objects.py - decode Subnautica 1 baked placed objects (CellsCache + BatchObjectsCache).

Pure Python (stdlib only). Run with `python -I src/tools/sn1_objects.py <command> ...`.
Format notes: research/sn1/objects.md §5.

Commands
  dump   --box x0 x1 y0 y1 z0 z1 [--name N] [--src cells|batchobjects|both]
         write every object whose WORLD position is inside the Unity-space box (metres)
         to <Workspace>/sn1_objects/<name>.jsonl (one JSON object per line)
  census --box ... [--src ...]   category / top-prefab table for the box (no file written)
  census --jsonl FILE            same, from an existing dump
  near   --pos x y z --radius R [--box-pad M]   objects within R metres of a point (prints lines)
  match  --live FILE --radius R  compare a live SN1 `near` report (sn1_testspot1_near_*.txt) with the baked data

Record fields: classId, prefab, batch [bx,by,bz], cell [cx,cy,cz], level, id, parent,
  pos [x,y,z] (Unity WORLD), quat [x,y,z,w] (world), scale [x,y,z] (world lossy; exact when parents have uniform scale),
  lpos/lquat/lscale (the stored local values), active, cellLevel (LargeWorldEntity), kind (category).

Format (VERIFIED, see research notes):
  file = CellsFileHeader{1 version, 2 numCells}  (all messages protobuf, length-prefixed with a base128 varint, no field header)
         then numCells x ( CellHeaderEx{1 cellId{x,y,z}, 2 level, 3 dataLength, 4 legacyDataLength, 5 waiterDataLength, 6 allowSpawnRestrictions}
                           + dataLength bytes serialData + legacy bytes + waiter bytes )
  serialData = StreamHeader{1 signature=1369164567, 2 version}, LoopHeader{1 count}, then count x
         ( GameObjectData{1 CreateEmptyObject, 2 IsActive, 3 Layer, 4 Tag, 6 Id, 7 ClassId, 8 Parent, 9 OverridePrefab, 10 MergeObject},
           LoopHeader{1 componentCount}, componentCount x ( ComponentHeader{1 TypeName, 2 IsEnabled}, <component message> ) )
  Transform message = {1 localPosition{1 x,2 y,3 z fixed32}, 2 localRotation{1 x,2 y,3 z,4 w}, 3 localScale{1,2,3}}
  Missing fields take the prefab's value (position/rotation default 0 / identity when absent in the file would be wrong:
  protobuf-net only writes non-default values? the precompiled writer writes all, so fields are present).
"""
import sys, os, struct, json, math, argparse, collections, re, importlib.util

# ---------------------------------------------------------------- paths
def read_config():
    cfg = {}
    here = os.path.dirname(os.path.abspath(__file__))
    for up in (os.path.join(here, '..', '..'), '.'):
        p = os.path.join(up, 'local.config')
        if os.path.exists(p):
            for line in open(p, encoding='utf-8'):
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                cfg[k.strip()] = v.strip().strip('"')
            break
    return cfg

CFG = read_config()
SN1 = CFG.get('SN1_GAME_DIR', '')
WORK = CFG.get('SN2_WORKSPACE', '')
B18 = os.path.join(SN1, 'Subnautica_Data', 'StreamingAssets', 'SNUnmanagedData', 'Build18')
PREFABS_DB = os.path.join(SN1, 'Subnautica_Data', 'StreamingAssets', 'SNUnmanagedData', 'prefabs.db')

BATCH_M = 160.0
OFFS = (2048.0, 3040.0, 2048.0)

# ---------------------------------------------------------------- protobuf wire helpers
def varint(d, p):
    r = 0; s = 0
    while True:
        b = d[p]; p += 1
        r |= (b & 0x7F) << s
        if b < 0x80:
            return r, p
        s += 7

def parse_fields(d, p, end):
    """yield (field, wiretype, value) ; value = int | bytes (len-delimited) | fixed32 raw bytes"""
    while p < end:
        key, p = varint(d, p)
        f, w = key >> 3, key & 7
        if w == 0:
            v, p = varint(d, p)
        elif w == 2:
            n, p = varint(d, p)
            v = d[p:p + n]; p += n
        elif w == 5:
            v = d[p:p + 4]; p += 4
        elif w == 1:
            v = d[p:p + 8]; p += 8
        else:
            raise ValueError('wire type %d at %d' % (w, p))
        yield f, w, v

def lp_message(d, p):
    """read a base128 length-prefixed message; returns (bytes, newpos)"""
    n, p = varint(d, p)
    return d[p:p + n], p + n

def f32(b):
    return struct.unpack('<f', b)[0]

def parse_vec(b, n, default):
    out = list(default)
    for f, w, v in parse_fields(b, 0, len(b)):
        if 1 <= f <= n and w == 5:
            out[f - 1] = f32(v)
    return out

def parse_transform(b):
    pos = [0.0, 0.0, 0.0]; rot = [0.0, 0.0, 0.0, 1.0]; sc = [1.0, 1.0, 1.0]
    for f, w, v in parse_fields(b, 0, len(b)):
        if f == 1: pos = parse_vec(v, 3, pos)
        elif f == 2: rot = parse_vec(v, 4, rot)
        elif f == 3: sc = parse_vec(v, 3, sc)
    return pos, rot, sc

def parse_slots(b):
    """EntitySlotsPlaceholder component: {1 version, 2 repeated EntitySlotData}
    EntitySlotData: {1 version, 2 biomeType(int), 3 allowedTypes(flags: Small1 Medium2 Large4 Tall8 Creature16),
                     4 density(float), 5 localPosition{xyz}, 6 localRotation{xyzw}}"""
    out = []
    for f, w, v in parse_fields(b, 0, len(b)):
        if f != 2:
            continue
        sd = {'biome': 0, 'types': 0, 'density': 1.0, 'lpos': [0.0, 0.0, 0.0], 'lquat': [0.0, 0.0, 0.0, 1.0]}
        for ff, ww, vv in parse_fields(v, 0, len(v)):
            if ff == 2: sd['biome'] = vv
            elif ff == 3: sd['types'] = vv
            elif ff == 4: sd['density'] = f32(vv)
            elif ff == 5: sd['lpos'] = parse_vec(vv, 3, sd['lpos'])
            elif ff == 6: sd['lquat'] = parse_vec(vv, 4, sd['lquat'])
        out.append(sd)
    return out

def parse_gameobject(b):
    g = {'create_empty': False, 'active': False, 'layer': 0, 'tag': None, 'id': None, 'classId': None,
         'parent': None, 'override': False, 'merge': False}
    for f, w, v in parse_fields(b, 0, len(b)):
        if f == 1: g['create_empty'] = bool(v)
        elif f == 2: g['active'] = bool(v)
        elif f == 3: g['layer'] = v
        elif f == 4: g['tag'] = v.decode('utf-8', 'replace')
        elif f == 6: g['id'] = v.decode('ascii', 'replace')
        elif f == 7: g['classId'] = v.decode('ascii', 'replace')
        elif f == 8: g['parent'] = v.decode('ascii', 'replace')
        elif f == 9: g['override'] = bool(v)
        elif f == 10: g['merge'] = bool(v)
    return g

def parse_count(b):
    for f, w, v in parse_fields(b, 0, len(b)):
        if f == 1:
            return v
    return 0

def parse_cellheader(b):
    h = {'cell': [0, 0, 0], 'level': 0, 'dlen': 0, 'llen': 0, 'wlen': 0, 'allow': False}
    for f, w, v in parse_fields(b, 0, len(b)):
        if f == 1:
            c = [0, 0, 0]
            for ff, ww, vv in parse_fields(v, 0, len(v)):
                if 1 <= ff <= 3:
                    c[ff - 1] = vv if vv < 2 ** 31 else vv - 2 ** 32
            h['cell'] = c
        elif f == 2: h['level'] = v
        elif f == 3: h['dlen'] = v
        elif f == 4: h['llen'] = v
        elif f == 5: h['wlen'] = v
        elif f == 6: h['allow'] = bool(v)
    return h

# ---------------------------------------------------------------- stream of object trees
def read_tree(d, p, end):
    """Read one object tree (LoopHeader + objects) starting at p. Returns (objects, newpos).
    objects = list of dict(goData..., components=[(typeName, enabled)], tf=(pos,rot,scale)|None)"""
    b, p = lp_message(d, p)
    count = parse_count(b)
    objs = []
    for _ in range(count):
        gb, p = lp_message(d, p)
        g = parse_gameobject(gb)
        cb, p = lp_message(d, p)
        ncomp = parse_count(cb)
        comps = []
        tf = None
        for _ in range(ncomp):
            hb, p = lp_message(d, p)
            tname = None; en = False
            for f, w, v in parse_fields(hb, 0, len(hb)):
                if f == 1: tname = v.decode('utf-8', 'replace')
                elif f == 2: en = bool(v)
            pb, p = lp_message(d, p)
            comps.append(tname)
            if tname == 'UnityEngine.Transform':
                tf = parse_transform(pb)
            elif tname == 'EntitySlotsPlaceholder':
                g['slots'] = parse_slots(pb)
            elif tname == 'LargeWorldEntity':
                for f, w, v in parse_fields(pb, 0, len(pb)):
                    if f == 2: g['cellLevel'] = v
        g['components'] = comps
        g['tf'] = tf
        objs.append(g)
    return objs, p

def read_stream_header(d, p):
    b, p2 = lp_message(d, p)
    sig = ver = None
    for f, w, v in parse_fields(b, 0, len(b)):
        if f == 1: sig = v
        elif f == 2: ver = v
    if sig != 1369164567:
        return None, p
    return ver, p2

def iter_cells(path):
    """yield (header dict, list of object dicts) for each cell of a baked-batch-cells file"""
    d = open(path, 'rb').read()
    p = 0
    hb, p = lp_message(d, p)
    version = numcells = 0
    for f, w, v in parse_fields(hb, 0, len(hb)):
        if f == 1: version = v
        elif f == 2: numcells = v
    for _ in range(numcells):
        cb, p = lp_message(d, p)
        h = parse_cellheader(cb)
        h['version'] = version
        s0 = p
        sdata_end = p + h['dlen']
        objs = []
        if h['dlen'] > 0:
            ver, q = read_stream_header(d, p)
            if ver is not None:
                objs, q = read_tree(d, q, sdata_end)
        p = sdata_end
        legacy = []
        if h['llen'] > 0:
            ver, q = read_stream_header(d, p)
            if ver is not None:
                legacy, q = read_tree(d, q, p + h['llen'])
        p += h['llen']
        waiter = []
        wend = p + h['wlen']
        q = p
        while q < wend:
            t, q = read_tree(d, q, wend)
            waiter.extend(t)
        p = wend
        yield h, objs, legacy, waiter
    # p should equal len(d)
    iter_cells.last_end = (p, len(d))

def iter_batchobjects(path):
    """BatchObjectsCache file: a single object tree (stream header + tree)."""
    d = open(path, 'rb').read()
    ver, p = read_stream_header(d, 0)
    if ver is None:
        return []
    objs, p = read_tree(d, p, len(d))
    iter_batchobjects.last_end = (p, len(d))
    return objs

# ---------------------------------------------------------------- math
def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)

def qrot(q, v):
    x, y, z, w = q
    # v' = v + 2w(q x v) + 2 q x (q x v)
    vx, vy, vz = v
    tx = 2 * (y * vz - z * vy); ty = 2 * (z * vx - x * vz); tz = 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))

def compose(parent, child):
    """parent, child = (pos, rot, scale) -> world TRS of child (scale: component-wise product, exact only for uniform parent scale)"""
    pp, pr, ps = parent
    cp, cr, cs = child
    sp = (cp[0] * ps[0], cp[1] * ps[1], cp[2] * ps[2])
    r = qrot(pr, sp)
    return ((pp[0] + r[0], pp[1] + r[1], pp[2] + r[2]), qmul(pr, cr), (ps[0] * cs[0], ps[1] * cs[1], ps[2] * cs[2]))

IDENT = ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0))

def world_transforms(objs):
    """objs in file order (parents precede children). Returns list of world TRS per object (same order).
    Parent id not found in the tree -> treated as the identity (cells root is parented to host.cellsRoot, identity)."""
    by_id = {}
    out = []
    for o in objs:
        local = o['tf'] if o['tf'] else IDENT
        par = by_id.get(o['parent']) if o['parent'] else None
        w = compose(par, local) if par else local
        out.append(w)
        if o['id']:
            by_id[o['id']] = w
    return out

# ---------------------------------------------------------------- prefab db
def load_prefabs():
    d = open(PREFABS_DB, 'rb').read()
    n, = struct.unpack_from('<i', d, 0)
    p = 4; m = {}
    def rstr(p):
        l = 0; s = 0
        while True:
            b = d[p]; p += 1
            l |= (b & 0x7F) << s
            if b < 0x80: break
            s += 7
        return d[p:p + l].decode('utf-8'), p + l
    for _ in range(n):
        k, p = rstr(p); v, p = rstr(p)
        m[k] = v
    return m

def categorize(path, classId):
    """coarse category from the prefab path (UWE addressable key in prefabs.db)"""
    if path is None:
        return 'empty_marker' if classId is None else 'unknown'
    pl = path.lower()
    if pl.startswith('misc/cellroot'): return 'cellroot'
    if pl.startswith('misc/batchroot'): return 'batchroot'
    if pl.startswith('worldentities/slots/'): return 'slots'
    if pl.startswith('worldentities/doodads/coral_reef_light'): return 'doodad_coral_light'
    if pl.startswith('worldentities/doodads/coral_reef') : return 'doodad_coral_reef'
    if pl.startswith('worldentities/doodads/'): return 'doodad_other'
    if pl.startswith('worldentities/natural/'):
        return 'scenery_floating_stone' if 'floatingstone' in pl else 'resource_outcrop'
    if pl.startswith('worldentities/environment/wrecks/') or '/wrecks/' in pl: return 'wreck'
    if pl.startswith('worldentities/environment/'): return 'environment'
    if pl.startswith('worldentities/creatures/'): return 'creature'
    if pl.startswith('worldentities/eggs/'): return 'egg'
    if pl.startswith('worldentities/fragments/'): return 'fragment'
    if pl.startswith('worldentities/lights/'): return 'light'
    if pl.startswith('worldentities/vfx/'): return 'vfx'
    if pl.startswith('worldentities/atmosphere/'): return 'atmosphere'
    if pl.startswith('worldentities/tools/') or pl.startswith('worldentities/food/') or pl.startswith('worldentities/seeds/'): return 'pickup'
    if pl.startswith('worldentities/spawns/'): return 'spawner'
    return 'other'

# ---------------------------------------------------------------- batch helpers
def batch_of(u):
    return [int(math.floor((u[i] + OFFS[i]) / BATCH_M)) for i in range(3)]

def batch_range(box):
    x0, x1, y0, y1, z0, z1 = box
    lo = batch_of((x0, y0, z0)); hi = batch_of((x1, y1, z1))
    return lo, hi

def cells_path(bx, by, bz):
    return os.path.join(B18, 'CellsCache', 'baked-batch-cells-%d-%d-%d.bin' % (bx, by, bz))

def batchobj_path(bx, by, bz):
    return os.path.join(B18, 'BatchObjectsCache', 'batch-objects-%d-%d-%d.bin' % (bx, by, bz))

def make_record(o, w, prefabs, batch, cell, level, src):
    pos, rot, sc = w
    cid = o['classId']
    path = prefabs.get(cid) if cid else None
    lt = o['tf'] if o['tf'] else IDENT
    r = {'classId': cid, 'prefab': path, 'kind': categorize(path, cid), 'src': src,
         'batch': batch, 'cell': cell, 'level': level, 'id': o['id'], 'parent': o['parent'],
         'pos': [round(v, 4) for v in pos], 'quat': [round(v, 6) for v in rot], 'scale': [round(v, 5) for v in sc],
         'lpos': [round(v, 4) for v in lt[0]], 'lquat': [round(v, 6) for v in lt[1]], 'lscale': [round(v, 5) for v in lt[2]],
         'active': o['active'], 'layer': o['layer'], 'empty': o['create_empty'], 'merge': o['merge'],
         'components': o['components']}
    if 'slots' in o:
        r['slotCount'] = len(o['slots'])
    if 'cellLevel' in o:
        r['cellLevel'] = o['cellLevel']
    return r

def iter_box_records(box, src='both', include_outside=False, prefabs=None, with_waiter=True):
    """yield records whose world position lies in the box (or all of the touched batches when include_outside)."""
    if prefabs is None:
        prefabs = load_prefabs()
    x0, x1, y0, y1, z0, z1 = box
    lo, hi = batch_range(box)
    for bx in range(lo[0], hi[0] + 1):
        for by in range(lo[1], hi[1] + 1):
            for bz in range(lo[2], hi[2] + 1):
                b = [bx, by, bz]
                if src in ('cells', 'both'):
                    cp = cells_path(bx, by, bz)
                    if os.path.exists(cp):
                        for h, objs, legacy, waiter in iter_cells(cp):
                            groups = [('serial', objs)]
                            if with_waiter:
                                groups += [('legacy', legacy), ('waiter', waiter)]
                            for gname, g in groups:
                                if not g:
                                    continue
                                ws = world_transforms(g)
                                for o, w in zip(g, ws):
                                    p = w[0]
                                    if include_outside or (x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and z0 <= p[2] <= z1):
                                        yield make_record(o, w, prefabs, b, h['cell'], h['level'], 'cells.' + gname)
                if src in ('batchobjects', 'both'):
                    bp = batchobj_path(bx, by, bz)
                    if os.path.exists(bp):
                        objs = iter_batchobjects(bp)
                        ws = world_transforms(objs)
                        for o, w in zip(objs, ws):
                            p = w[0]
                            if include_outside or (x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and z0 <= p[2] <= z1):
                                yield make_record(o, w, prefabs, b, None, None, 'batchobjects')

# ---------------------------------------------------------------- runtime-spawn data (resources.assets)
RES_ASSETS = os.path.join(SN1, 'Subnautica_Data', 'resources.assets')

def load_entity_distributions():
    """Balance/EntityDistributions TextAsset (JSON with // comments) from resources.assets.
    Returns {classId: {'prefabPath':..., 'distribution':[{'biome':int,'count':int,'probability':float}]}}"""
    d = open(RES_ASSETS, 'rb').read()
    key = b'EntityDistributions\x00'
    i = d.find(key)
    while i >= 0:
        s = (i + 19 + 3) // 4 * 4          # TextAsset: name string (len-prefixed before i), then 4-aligned int32 length + text
        n, = struct.unpack_from('<i', d, s)
        txt = d[s + 4:s + 4 + n]
        if txt.lstrip().startswith(b'//') and 0 < n < 5000000:
            t = re.sub(r'(?m)^\s*//.*$', '', txt.decode('utf-8'))
            return json.loads(t)
        i = d.find(key, i + 1)
    raise RuntimeError('EntityDistributions not found in resources.assets')

def load_world_entity_data():
    """Resources/WorldEntities/WorldEntityData ScriptableObject: array of WorldEntityInfo
    {string classId; TechType techType(int); EntitySlot.Type slotType(int); bool prefabZUp(padded to 4); CellLevel cellLevel(int); Vector3 localScale}
    = 4+36 string + 28 bytes = 68 bytes per record, located by scanning for the run of 36-char GUID strings
    (int32 record count right before the first record). Returns {classId: dict}"""
    d = open(RES_ASSETS, 'rb').read()
    pf = load_prefabs()
    m = re.compile(rb'\x24\x00\x00\x00[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
    def ok(p):
        return p >= 0 and p + 68 <= len(d) and m.match(d, p) is not None
    i = -1
    for cid in pf:
        i = d.find(b'\x24\x00\x00\x00' + cid.encode())
        if i >= 0 and ok(i + 68) and ok(i - 68):
            break
    if i < 0:
        raise RuntimeError('no WorldEntityData record found')
    p = i
    while ok(p - 68):
        p -= 68
    count, = struct.unpack_from('<i', d, p - 4)
    out = {}
    for k in range(count):
        q = p + 68 * k
        cid = d[q + 4:q + 40].decode('ascii')
        tech, slot, zup, cell = struct.unpack_from('<iiii', d, q + 40)
        sc = struct.unpack_from('<fff', d, q + 56)
        out[cid] = {'techType': tech, 'slotType': slot, 'prefabZUp': bool(zup & 0xFF), 'cellLevel': cell, 'localScale': list(sc)}
    return out

def load_enum(name):
    """parse a decompiled `public enum X { A = 1, ... }` file from <Workspace>/sn1_decompiled/*/<name>.cs -> {int: name}"""
    base = os.path.join(WORK, 'sn1_decompiled')
    for sub in os.listdir(base):
        p = os.path.join(base, sub, name + '.cs')
        if os.path.exists(p):
            out = {}
            for mm in re.finditer(r'^\s*(\w+)\s*=\s*(-?\d+)', open(p, encoding='utf-8').read(), re.M):
                out[int(mm.group(2))] = mm.group(1)
            return out
    return {}

SLOT_TYPE_BITS = {0: 1, 1: 2, 2: 4, 3: 8, 4: 16}   # EntitySlot.Type (Small..Creature) -> EntitySlotType flag

def build_biome_table(dist):
    """dst[biome] = list of (classId, count, probability) following LootDistributionData.Initialize (file order)"""
    dst = collections.defaultdict(list)
    for cid, sd in dist.items():
        for b in (sd.get('distribution') or []):
            dst[b['biome']].append((cid, b['count'], b['probability']))
    return dst

def slot_outcomes(biome, types, density, dst, wed):
    """CSVEntitySpawner.GetPrefabForSlot (filterKnown fragment logic ignored): returns ([(classId, count, p)], pNothing).
    Candidates: skip 'None', skip ids with no WorldEntityInfo, skip if the slot does not allow the entity's slotType,
    p = probability/density (skip p<=0). One roll r = Random.value (r *= sum if sum>1); first candidate whose running sum >= r wins."""
    items = []
    for cid, count, prob in dst.get(biome, []):
        if cid == 'None':
            continue
        info = wed.get(cid)
        if info is None:
            continue
        if not (types & SLOT_TYPE_BITS.get(info['slotType'], 0)):
            continue
        pr = prob / density if density else 0.0
        if pr <= 0:
            continue
        items.append((cid, count, pr))
    tot = sum(i[2] for i in items)
    if tot <= 0:
        return [], 1.0
    if tot > 1.0:
        return [(c, n, pr / tot) for c, n, pr in items], 0.0
    return items, 1.0 - tot

def iter_slots(box, prefabs=None):
    """yield one record per EntitySlotData inside the EntitySlotsPlaceholder objects, filtered by the slot's WORLD position.
    World pose of the slot = placeholderWorld * (slot.lpos, slot.lquat) (EntitySlotsPlaceholder.Spawn parents the virtual entity
    to the placeholder with these local values)."""
    x0, x1, y0, y1, z0, z1 = box
    lo, hi = batch_range(box)
    for bx in range(lo[0], hi[0] + 1):
        for by in range(lo[1], hi[1] + 1):
            for bz in range(lo[2], hi[2] + 1):
                cp = cells_path(bx, by, bz)
                if not os.path.exists(cp):
                    continue
                for h, objs, legacy, waiter in iter_cells(cp):
                    for grp in (objs, legacy, waiter):
                        if not grp:
                            continue
                        ws = world_transforms(grp)
                        for o, w in zip(grp, ws):
                            for si, sd in enumerate(o.get('slots', [])):
                                wp, wr, wsc = compose(w, (tuple(sd['lpos']), tuple(sd['lquat']), (1.0, 1.0, 1.0)))
                                if x0 <= wp[0] <= x1 and y0 <= wp[1] <= y1 and z0 <= wp[2] <= z1:
                                    yield {'batch': [bx, by, bz], 'cell': h['cell'], 'level': h['level'], 'placeholder': o['id'],
                                           'slot': si, 'biome': sd['biome'], 'types': sd['types'], 'density': round(sd['density'], 4),
                                           'pos': [round(v, 4) for v in wp], 'quat': [round(v, 6) for v in wr],
                                           'pscale': [round(v, 4) for v in w[2]]}

# ---------------------------------------------------------------- commands
def outdir():
    d = os.path.join(WORK, 'sn1_objects')
    os.makedirs(d, exist_ok=True)
    return d

def print_census(recs):
    kinds = collections.Counter(); per_kind = collections.defaultdict(collections.Counter)
    for r in recs:
        kinds[r['kind']] += 1
        per_kind[r['kind']][r['prefab'] or ('<no prefab ' + str(r['classId']) + '>')] += 1
    tot = sum(kinds.values())
    print('total objects: %d' % tot)
    print('%-22s %8s  top prefabs' % ('category', 'count'))
    for k, n in kinds.most_common():
        tops = ', '.join('%s x%d' % (pp.split('/')[-1] if pp else pp, c) for pp, c in per_kind[k].most_common(4))
        print('%-22s %8d  %s' % (k, n, tops))

def cmd_dump(a):
    box = tuple(a.box)
    name = a.name or 'box'
    out = os.path.join(outdir(), name + '.jsonl')
    n = 0
    kinds = collections.Counter()
    with open(out, 'w', encoding='utf-8') as f:
        for r in iter_box_records(box, a.src):
            f.write(json.dumps(r, separators=(',', ':')) + '\n')
            n += 1; kinds[r['kind']] += 1
    print('wrote %d objects to %s' % (n, out))
    for k, c in kinds.most_common():
        print('  %-22s %d' % (k, c))

def spawn_context():
    prefabs = load_prefabs()
    dist = load_entity_distributions()
    wed = load_world_entity_data()
    return prefabs, dist, wed, build_biome_table(dist), load_enum('BiomeType'), load_enum('TechType')

QX_M90 = (-0.70710678, 0.0, 0.0, 0.70710678)   # Quaternion.Euler(-90, 0, 0) (prefabZUp correction)

def cmd_slots(a):
    """write every EntitySlotData in the box (world pose, biome, allowed types, density) + per-slot spawn probabilities"""
    prefabs, dist, wed, dst, bt, tt = spawn_context()
    out = os.path.join(outdir(), (a.name or 'slots') + '.jsonl')
    n = 0; types = collections.Counter(); biomes = collections.Counter()
    with open(out, 'w', encoding='utf-8') as f:
        for s in iter_slots(tuple(a.box)):
            oc, pn = slot_outcomes(s['biome'], s['types'], s['density'], dst, wed)
            s['biomeName'] = bt.get(s['biome'])
            s['pNothing'] = round(pn, 4)
            s['outcomes'] = [[c, prefabs.get(c), cnt, round(p, 5)] for c, cnt, p in sorted(oc, key=lambda x: -x[2])]
            f.write(json.dumps(s, separators=(',', ':')) + '\n')
            n += 1; types[s['types']] += 1; biomes[s['biomeName']] += 1
    print('wrote %d slots to %s' % (n, out))
    print('allowedTypes flags:', dict(types))
    print('top biomes:', biomes.most_common(12))

def draw_slot(s, dst, wed, rng):
    """one realisation of CSVEntitySpawner.GetPrefabForSlot + EntitySlotsPlaceholder.Spawn for slot s -> list of spawned entities"""
    oc, pn = slot_outcomes(s['biome'], s['types'], s['density'], dst, wed)
    if not oc:
        return []
    tot = sum(p for _, _, p in oc)
    r = rng.random()
    if tot > 1.0:
        r *= tot
    acc = 0.0; pick = None
    for cid, cnt, p in oc:
        acc += p
        if acc >= r:
            pick = (cid, cnt); break
    if pick is None:
        return []
    cid, cnt = pick
    info = wed[cid]
    res = []
    for j in range(cnt):
        pos = list(s['pos'])
        if j > 0:   # Random.insideUnitSphere * 4 added to the LOCAL position (placeholder frame; placeholder is identity-rotated here)
            while True:
                v = [rng.uniform(-1, 1) for _ in range(3)]
                if v[0] ** 2 + v[1] ** 2 + v[2] ** 2 <= 1:
                    break
            pos = [pos[i] + 4 * v[i] for i in range(3)]
        q = tuple(s['quat'])
        if info['prefabZUp']:
            q = qmul(q, QX_M90)
        res.append({'classId': cid, 'pos': [round(v, 4) for v in pos], 'quat': [round(v, 6) for v in q], 'scale': info['localScale'],
                    'cellLevel': info['cellLevel']})
    return res

def cmd_expected(a):
    """expected number of spawned entities per prefab / category in the box (sum over slots of p*count)"""
    import random
    prefabs, dist, wed, dst, bt, tt = spawn_context()
    exp = collections.Counter(); nslots = 0; nslot_with = 0
    for s in iter_slots(tuple(a.box)):
        nslots += 1
        oc, pn = slot_outcomes(s['biome'], s['types'], s['density'], dst, wed)
        if oc: nslot_with += 1
        for cid, cnt, p in oc:
            exp[cid] += p * cnt
    cat = collections.Counter(); percat = collections.defaultdict(collections.Counter)
    for cid, v in exp.items():
        pth = prefabs.get(cid)
        k = categorize(pth, cid)
        if wed[cid]['slotType'] == 4: k = 'creature'
        cat[k] += v; percat[k][(pth or cid).split('/')[-1] + ' [' + str(tt.get(wed[cid]['techType'], wed[cid]['techType'])) + ']'] += v
    print('slots in box: %d (with at least one candidate: %d); expected entities: %.0f' % (nslots, nslot_with, sum(exp.values())))
    for k, v in cat.most_common():
        print('%-22s %9.1f  %s' % (k, v, ', '.join('%s %.0f' % (n, c) for n, c in percat[k].most_common(6))))

def cmd_sample(a):
    """one random realisation of all slots in the box -> jsonl of spawned entities (seeded, so repeatable)"""
    import random
    prefabs, dist, wed, dst, bt, tt = spawn_context()
    rng = random.Random(a.seed)
    out = os.path.join(outdir(), (a.name or 'spawned_sample') + '.jsonl')
    n = 0; kinds = collections.Counter()
    with open(out, 'w', encoding='utf-8') as f:
        for s in iter_slots(tuple(a.box)):
            for e in draw_slot(s, dst, wed, rng):
                e['prefab'] = prefabs.get(e['classId']); e['techType'] = tt.get(wed[e['classId']]['techType'])
                e['biome'] = bt.get(s['biome']); e['slotBatch'] = s['batch']; e['slotCell'] = s['cell']
                e['kind'] = 'creature' if wed[e['classId']]['slotType'] == 4 else categorize(e['prefab'], e['classId'])
                f.write(json.dumps(e, separators=(',', ':')) + '\n'); n += 1; kinds[e['kind']] += 1
    print('wrote %d spawned entities (seed %d) to %s' % (n, a.seed, out))
    print(dict(kinds))

def cmd_exportdata(a):
    """write EntityDistributions.json and WorldEntityData.json (copied from resources.assets) to <Workspace>/sn1_objects/"""
    dist = load_entity_distributions(); wed = load_world_entity_data(); tt = load_enum('TechType')
    json.dump(dist, open(os.path.join(outdir(), 'EntityDistributions.json'), 'w'), indent=1)
    for cid, v in wed.items():
        v['techName'] = tt.get(v['techType'])
    json.dump(wed, open(os.path.join(outdir(), 'WorldEntityData.json'), 'w'), indent=1)
    print('EntityDistributions: %d entries, WorldEntityData: %d entries -> %s' % (len(dist), len(wed), outdir()))

def cmd_prefabscan(a):
    """for each prefab path in a dump (--jsonl), open its Addressables bundle (pure-Python UnityFS) and report whether it holds a
    PrefabPlaceholdersGroup and which other prefab ClassIds (GUID strings) occur in the serialized file = nested children
    (placeholder targets, slot prefabs). Transforms of the children are NOT decoded here (asset-extraction work)."""
    spec = importlib.util.spec_from_file_location('sn1_unityfs', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sn1_unityfs.py'))
    ufs = importlib.util.module_from_spec(spec); spec.loader.exec_module(ufs)
    AA = os.path.join(SN1, 'Subnautica_Data', 'StreamingAssets', 'aa', 'StandaloneWindows64')
    prefabs = load_prefabs(); rev = {v: k for k, v in prefabs.items()}
    byname = collections.defaultdict(list)
    for f in os.listdir(AA):
        if f.endswith('.bundle') and '.prefab_' in f:
            byname[f.split('.prefab_')[0]].append(f)
    cnt = collections.Counter()
    for l in open(a.jsonl, encoding='utf-8'):
        r = json.loads(l)
        if r['prefab'] and r['kind'] not in ('cellroot', 'slots', 'batchroot'):
            cnt[r['prefab']] += 1
    guid_re = re.compile(rb'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
    out = {}
    for path, n in cnt.most_common():
        base = os.path.basename(path)[:-7].lower()
        res = {'n': n, 'bundle': None}
        for f in byname.get(base, []):
            data, nodes = ufs.read_bundle(os.path.join(AA, f))
            cab = data[nodes[0][0]:nodes[0][0] + nodes[0][1]]
            guids = sorted(set(g.decode() for g in guid_re.findall(cab)))
            if rev.get(path) in guids or len(byname[base]) == 1:
                res = {'n': n, 'bundle': f, 'hasPlaceholdersGroup': b'PrefabPlaceholdersGroup' in cab,
                       'children': [[g, prefabs.get(g)] for g in guids if g != rev.get(path)]}
                break
        out[path] = res
    json.dump(out, open(os.path.join(outdir(), (a.name or 'prefab_children') + '.json'), 'w'), indent=1)
    nb = [p for p, v in out.items() if v['bundle'] is None]
    wp = [p for p, v in out.items() if v.get('hasPlaceholdersGroup')]
    print('prefabs scanned: %d, bundle not found: %d, with PrefabPlaceholdersGroup: %d' % (len(out), len(nb), len(wp)))
    for p in wp:
        print('  %4d x %s -> %d GUIDs' % (out[p]['n'], p, len(out[p]['children'])))

def cmd_census(a):
    if a.jsonl:
        recs = [json.loads(l) for l in open(a.jsonl, encoding='utf-8')]
    else:
        recs = list(iter_box_records(tuple(a.box), a.src))
    print_census(recs)

def cmd_near(a):
    x, y, z = a.pos; R = a.radius
    box = (x - R, x + R, y - R, y + R, z - R, z + R)
    for r in iter_box_records(box, a.src):
        p = r['pos']
        dd = math.sqrt((p[0] - x) ** 2 + (p[1] - y) ** 2 + (p[2] - z) ** 2)
        if dd <= R:
            print('%-16s %-60s pos=%.2f,%.2f,%.2f d=%.2f cid=%s' % (r['kind'], r['prefab'], p[0], p[1], p[2], dd, r['classId']))

LIVE_RE = re.compile(r'^\s*(.*?)\s+pos=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)\s+d=([\d.]+)\s+classId=(\S+)')

def parse_live(path):
    out = []
    txt = open(path, encoding='utf-8', errors='replace').read()
    for m in re.finditer(r'([^\[\]\n]*?)\s*pos=(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)\s+d=([\d.]+)\s+classId=([0-9a-f-]{36}|-)', txt):
        out.append({'name': m.group(1).strip(' ,;\t').split(' ')[-1] if m.group(1).strip() else '',
                    'pos': [float(m.group(2)), float(m.group(3)), float(m.group(4))],
                    'd': float(m.group(5)), 'classId': m.group(6)})
    return out

def cmd_match(a):
    live = parse_live(a.live)
    if not live:
        print('no live objects parsed'); return
    # centre = mean of live pos weighted? use the player pos arg
    cx, cy, cz = a.pos
    R = a.radius + 5
    box = (cx - R, cx + R, cy - R, cy + R, cz - R, cz + R)
    recs = list(iter_box_records(box, 'both'))
    by_cid = collections.defaultdict(list)
    for r in recs:
        if r['classId']:
            by_cid[r['classId']].append(r)
    withid = [l for l in live if l['classId'] != '-']
    print('live objects with classId: %d (total parsed %d), baked in box: %d' % (len(withid), len(live), len(recs)))
    prefabs, dist, wed, dst, bt, tt = spawn_context()
    slots = list(iter_slots(box))
    elig = collections.defaultdict(list)     # classId -> [(slot, p)] slots whose distribution can produce it
    for sl in slots:
        oc, pn = slot_outcomes(sl['biome'], sl['types'], sl['density'], dst, wed)
        for cid, cnt, p in oc:
            elig[cid].append((sl, p))
    print('slots in box: %d' % len(slots))
    res = collections.Counter(); errs = []; rows = []
    for l in withid:
        best = None; bd = 1e9
        for r in by_cid.get(l['classId'], []):
            dd = math.dist(l['pos'], r['pos'])
            if dd < bd:
                bd = dd; best = r
        if best is not None and bd < a.tol:
            res['baked object (non-slot)'] += 1; errs.append(('baked', bd)); continue
        sb = None; sd = 1e9
        for sl, p in elig.get(l['classId'], []):
            dd = math.dist(l['pos'], sl['pos'])
            if dd < sd:
                sd = dd; sb = (sl, p)
        creature = wed.get(l['classId'], {}).get('slotType') == 4
        if sb is not None and sd < a.tol:
            res['slot-spawned, at slot position'] += 1; errs.append(('slot', sd))
        elif sb is not None and creature:
            res['creature, eligible slot nearby (roams)'] += 1
        elif sb is not None:
            res['static, eligible slot but %.1f m away' % sd] += 1
        else:
            res['NO baked object and NO eligible slot'] += 1
        rows.append((l['name'], prefabs.get(l['classId']), None if sb is None else round(sd, 3), None if sb is None else round(sb[1], 3)))
    print('classification of %d live objects with a ClassId (tolerance %.2f m):' % (len(withid), a.tol))
    for k, c in res.most_common():
        print('  %3d  %s' % (c, k))
    for kind in ('baked', 'slot'):
        e = sorted(d for k, d in errs if k == kind)
        if e:
            print('%s position error: n=%d median %.4f  max %.4f m' % (kind, len(e), e[len(e) // 2], e[-1]))
    for r in rows:
        print('   ', r)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for nm in ('dump', 'census'):
        s = sub.add_parser(nm)
        s.add_argument('--box', type=float, nargs=6, metavar=('X0', 'X1', 'Y0', 'Y1', 'Z0', 'Z1'))
        s.add_argument('--name'); s.add_argument('--src', default='both', choices=['cells', 'batchobjects', 'both'])
        if nm == 'census': s.add_argument('--jsonl')
    s = sub.add_parser('exportdata')
    s = sub.add_parser('prefabscan')
    s.add_argument('--jsonl', required=True); s.add_argument('--name')
    for nm in ('slots', 'expected', 'sample'):
        s = sub.add_parser(nm)
        s.add_argument('--box', type=float, nargs=6, required=True, metavar=('X0', 'X1', 'Y0', 'Y1', 'Z0', 'Z1'))
        s.add_argument('--name')
        if nm == 'sample': s.add_argument('--seed', type=int, default=1)
    s = sub.add_parser('near')
    s.add_argument('--pos', type=float, nargs=3, required=True); s.add_argument('--radius', type=float, required=True)
    s.add_argument('--src', default='both', choices=['cells', 'batchobjects', 'both'])
    s = sub.add_parser('match')
    s.add_argument('--live', required=True); s.add_argument('--pos', type=float, nargs=3, required=True)
    s.add_argument('--radius', type=float, default=60); s.add_argument('--tol', type=float, default=1.5)
    a = ap.parse_args()
    {'dump': cmd_dump, 'census': cmd_census, 'near': cmd_near, 'match': cmd_match,
     'slots': cmd_slots, 'expected': cmd_expected, 'sample': cmd_sample,
     'exportdata': cmd_exportdata, 'prefabscan': cmd_prefabscan}[a.cmd](a)

if __name__ == '__main__':
    main()
