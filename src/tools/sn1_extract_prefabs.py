#!/usr/bin/env python
"""sn1_extract_prefabs.py - export Subnautica 1 prefab render data (meshes, materials, textures) offline.

Run with `python -I src/tools/sn1_extract_prefabs.py <mode> ...` (-I: isolated; the script adds the user
site-packages dir itself so `pip install --user UnityPy` is found). Needs UnityPy, numpy, Pillow.
Notes and results: research/sn1/assets.md. SN1 data is read from <SN1Dir> (local.config SN1_GAME_DIR)
and written ONLY to <Workspace>/sn1_assets/ (local.config SN2_WORKSPACE). Never commit those outputs.

Modes
  --prefab X [X ...]   X = prefab path ("WorldEntities/Natural/limestone.prefab"), ClassId (guid from
                       prefabs.db), or a name fragment (must match exactly one prefab).
  --list FILE          one X per line (# comments allowed)
  --survey FILE|all    classify prefabs WITHOUT exporting (components, shaders, risks) -> survey.json/.txt
                       in <Workspace>/sn1_assets/_survey/ ; FILE = list file or `all`
  --resolve X          print the Addressables asset path + bundle list for X and exit
Options
  --out DIR            output root (default <Workspace>/sn1_assets)
  --lod N              LOD to export when a LODGroup exists (default 0); all others are listed in the manifest
  --no-textures        skip PNG export
  --no-recurse         do not follow PrefabPlaceholder nested prefabs (they are still listed)
  --keep-disabled      also export disabled renderers / inactive GameObjects (default: skipped, listed)

Output per prefab: <out>/<PrefabName>/prefab.json (manifest), mesh.json (baked mesh, UE axes/cm), mesh.obj
(same geometry for viewers); textures in <out>/_textures/*.png (shared, referenced from the manifest).
"""
import sys, os, site, json, base64, struct, math, argparse, collections, hashlib, re, time

sys.path.append(site.getusersitepackages())  # python -I drops user site-packages

# ---------------------------------------------------------------- paths / config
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
SA = os.path.join(SN1, 'Subnautica_Data', 'StreamingAssets')
AA = os.path.join(SA, 'aa')
BUNDLE_DIR = os.path.join(AA, 'StandaloneWindows64')
PREFABS_DB = os.path.join(SA, 'SNUnmanagedData', 'prefabs.db')
DEFAULT_OUT = os.path.join(WORK, 'sn1_assets')

# ---------------------------------------------------------------- prefabs.db
def load_prefabs_db():
    d = open(PREFABS_DB, 'rb').read()
    n, = struct.unpack_from('<i', d, 0)
    p = 4
    def s():
        nonlocal p
        l = 0; sh = 0
        while True:
            b = d[p]; p += 1
            l |= (b & 0x7f) << sh; sh += 7
            if not b & 0x80:
                break
        r = d[p:p + l].decode('utf-8'); p += l
        return r
    return [(s(), s()) for _ in range(n)]

# ---------------------------------------------------------------- Addressables catalog (binary ContentCatalogData)
class Catalog:
    """Decodes aa/catalog.json. Key -> entries; a BundledAssetProvider entry's dependency bucket lists the
    bundles (own bundle first, then shared duplicateassetssorted_* bundles, then builtin shaders)."""

    def __init__(self, path=None):
        c = json.load(open(path or os.path.join(AA, 'catalog.json'), encoding='utf-8'))
        self.internal_ids = c['m_InternalIds']
        self.providers = c['m_ProviderIds']
        kd = base64.b64decode(c['m_KeyDataString'])
        bd = base64.b64decode(c['m_BucketDataString'])
        ed = base64.b64decode(c['m_EntryDataString'])
        nb, = struct.unpack_from('<i', bd, 0)
        p = 4
        self.buckets = []
        for _ in range(nb):
            off, n = struct.unpack_from('<ii', bd, p); p += 8
            ents = struct.unpack_from('<%di' % n, bd, p); p += 4 * n
            self.buckets.append((off, ents))
        self.keys = [self._key(kd, b[0]) for b in self.buckets]
        ne, = struct.unpack_from('<i', ed, 0)
        self.entries = [struct.unpack_from('<7i', ed, 4 + 28 * i) for i in range(ne)]
        # entry = (internalIdIdx, providerIdx, depKeyIdx(bucket), depHash, dataIdx, primaryKeyIdx, resTypeIdx)
        self.by_key = {}
        for i, k in enumerate(self.keys):
            if isinstance(k, str):
                self.by_key[k.lower()] = i

    @staticmethod
    def _key(kd, o):
        t = kd[o]; o += 1
        if t == 0:
            l, = struct.unpack_from('<i', kd, o); return kd[o + 4:o + 4 + l].decode('ascii')
        if t == 1:
            l, = struct.unpack_from('<i', kd, o); return kd[o + 4:o + 4 + l].decode('utf-16le')
        if t == 2: return struct.unpack_from('<H', kd, o)[0]
        if t == 3: return struct.unpack_from('<I', kd, o)[0]
        if t == 4: return struct.unpack_from('<i', kd, o)[0]
        return ('?%d' % t,)

    def resolve(self, prefab_path):
        """prefab path (Addressables key) -> {'asset': internal id, 'bundles': [absolute bundle paths]} or None"""
        b = self.by_key.get(prefab_path.lower())
        if b is None:
            return None
        for e in self.buckets[b][1]:
            en = self.entries[e]
            if 'BundledAssetProvider' not in self.providers[en[1]]:
                continue
            bundles = []
            if en[2] >= 0:
                for d in self.buckets[en[2]][1]:
                    iid = self.internal_ids[self.entries[d][0]]
                    bundles.append(os.path.join(BUNDLE_DIR, iid.replace('\\', '/').split('/')[-1]))
            return {'asset': self.internal_ids[en[0]], 'bundles': bundles}
        return None

# ---------------------------------------------------------------- math (Unity space; left-handed, Y up, metres)
import numpy as np

def quat_to_mat(q):
    x, y, z, w = q
    n = x * x + y * y + z * z + w * w
    if n == 0:
        return np.eye(3)
    s = 2.0 / n
    xx, yy, zz = x * x * s, y * y * s, z * z * s
    xy, xz, yz = x * y * s, x * z * s, y * z * s
    wx, wy, wz = w * x * s, w * y * s, w * z * s
    return np.array([[1 - (yy + zz), xy - wz, xz + wy],
                     [xy + wz, 1 - (xx + zz), yz - wx],
                     [xz - wy, yz + wx, 1 - (xx + yy)]])

def trs_mat(p, q, s):
    m = np.eye(4)
    m[:3, :3] = quat_to_mat(q) * np.array(s)[None, :]
    m[:3, 3] = p
    return m

def v3(d):
    return [d['x'], d['y'], d['z']]

def u2ue_vec(p):   # Unity (x,y,z) m -> UE (X,Y,Z) cm; cyclic permutation, handedness kept
    return [100.0 * p[2], 100.0 * p[0], 100.0 * p[1]]

def u2ue_dir(p):
    return [p[2], p[0], p[1]]

def u2ue_quat(q):  # (x,y,z,w) -> (z,x,y,w)
    return [q[2], q[0], q[1], q[3]]

# ---------------------------------------------------------------- UnityPy access
UP = None
ENV = None
LOADED = {}

def init_unitypy():
    global UP, ENV
    if UP is None:
        import UnityPy
        UP = UnityPy
        ENV = UnityPy.Environment()
    return UP

def norm(p):
    return os.path.normpath(p).replace(os.sep, '/')

def load_bundles(paths):
    init_unitypy()
    for p in paths:
        p = norm(p)
        if p not in LOADED:
            LOADED[p] = ENV.load_file(p)
            try:
                LOADED_BYTES[0] += os.path.getsize(p)
            except OSError:
                pass
    return [LOADED[norm(p)] for p in paths]

CUR_DEPS = []        # dependency bundles of the current prefab that are not loaded yet (lazy loading)
LOADED_BYTES = [0]

def maybe_reset(limit=2.5e9):
    """drop all loaded bundles when the raw size passes `limit` (UnityPy keeps them decompressed in RAM)"""
    global ENV
    if LOADED_BYTES[0] > limit:
        LOADED.clear(); LOADED_BYTES[0] = 0
        import gc
        ENV = UP.Environment(); gc.collect()

def deref(sf, ptr):
    """ptr = {'m_FileID','m_PathID'} dict relative to SerializedFile sf -> ObjectReader or None.
    External files that are not loaded yet are pulled in lazily from CUR_DEPS."""
    if not ptr or ptr.get('m_PathID', 0) == 0:
        return None
    from UnityPy.classes.PPtr import PPtr
    pp = PPtr(m_FileID=ptr['m_FileID'], m_PathID=ptr['m_PathID'], assetsfile=sf)
    while True:
        try:
            return pp.deref()
        except FileNotFoundError:
            if not CUR_DEPS:
                return None
            load_bundles([CUR_DEPS.pop(0)])
        except Exception:
            return None

def tt(o):
    """typetree dict of an ObjectReader (MonoBehaviour: base fields only)"""
    if o.type.name == 'MonoBehaviour':
        return o.read_typetree(check_read=False)
    return o.read_typetree()

# ---------------------------------------------------------------- prefab walk
class Node:
    __slots__ = ('go', 'tf', 'name', 'parent', 'children', 'comps', 'tfd', 'goo', 'path', 'active')

def mono_info(o):
    """script class of a MonoBehaviour + raw tail bytes after the base header"""
    d = tt(o)
    sc = deref(o.assets_file, d.get('m_Script'))
    cls = ns = asm = None
    if sc is not None:
        try:
            s = sc.read_typetree()
            cls, ns, asm = s.get('m_ClassName'), s.get('m_Namespace'), s.get('m_AssemblyName')
        except Exception:
            pass
    return d, cls, ns, asm

def raw_string_after_header(o):
    """MonoBehaviour raw layout: m_GameObject(12) m_Enabled(1,pad4) m_Script(12) m_Name(string) then fields."""
    raw = bytes(o.get_raw_data())
    p = 12 + 4 + 12
    n, = struct.unpack_from('<i', raw, p); p += 4 + n; p = (p + 3) & ~3
    return raw, p

def read_aligned_string(raw, p):
    n, = struct.unpack_from('<i', raw, p); p += 4
    s = raw[p:p + n].decode('utf-8', 'replace'); p += n; p = (p + 3) & ~3
    return s, p

def find_prefab_root(env_files_objs, asset_path, bundles):
    """find the root GameObject via the AssetBundle m_Container of the primary bundle"""
    for o in env_files_objs:
        if o.type.name == 'AssetBundle':
            d = o.read_typetree()
            for name, info in d['m_Container']:
                if name.lower() == asset_path.lower():
                    return deref(o.assets_file, info['asset'])
    return None

def build_tree(root_go):
    """returns list of Node (index 0 = root) with transform dicts; root = prefab root GameObject reader"""
    nodes = []
    sf = root_go.assets_file
    def comps_of(go_d):
        out = []
        for c in go_d['m_Component']:
            o = deref(sf_cur[0], c['component'])
            if o is not None:
                out.append(o)
        return out
    sf_cur = [sf]
    def rec(go_o, parent_idx, path):
        sf_cur[0] = go_o.assets_file
        gd = go_o.read_typetree()
        n = Node()
        n.goo = go_o; n.name = gd['m_Name']; n.parent = parent_idx; n.children = []
        n.active = bool(gd.get('m_IsActive', True))
        n.path = (path + '/' + n.name) if path else n.name
        n.comps = {}
        n.tf = None
        for o in comps_of(gd):
            t = o.type.name
            n.comps.setdefault(t, []).append(o)
        tfo = (n.comps.get('Transform') or n.comps.get('RectTransform') or [None])[0]
        n.tfd = tfo.read_typetree() if tfo is not None else None
        idx = len(nodes); nodes.append(n)
        if parent_idx is not None:
            nodes[parent_idx].children.append(idx)
        if n.tfd:
            for ch in n.tfd['m_Children']:
                cto = deref(tfo.assets_file, ch)
                if cto is None:
                    continue
                cgo = deref(cto.assets_file, cto.read_typetree()['m_GameObject'])
                if cgo is not None:
                    rec(cgo, idx, n.path)
        return idx
    rec(root_go, None, '')
    return nodes

def local_mat(n):
    t = n.tfd
    return trs_mat(v3(t['m_LocalPosition']), [t['m_LocalRotation'][k] for k in 'xyzw'], v3(t['m_LocalScale']))

def to_root_mats(nodes):
    """local->prefab-root matrices, root's own TRS EXCLUDED (the placed instance overrides it)"""
    mats = [None] * len(nodes)
    mats[0] = np.eye(4)
    def rec(i):
        for c in nodes[i].children:
            mats[c] = mats[i] @ local_mat(nodes[c])
            rec(c)
    rec(0)
    return mats

def node_id(o):
    return (o.assets_file.name, o.path_id)

# ---------------------------------------------------------------- materials / textures
def is_normal_slot(slot):
    return 'bump' in slot.lower() or 'normal' in slot.lower()


def prop_dict(pairs):
    return {k: v for k, v in pairs}

def tex_format_name(v):
    try:
        from UnityPy.enums import TextureFormat
        return TextureFormat(int(v)).name
    except Exception:
        return str(v)

class TextureStore:
    def __init__(self, outdir, enabled=True):
        self.dir = os.path.join(outdir, '_textures')
        self.enabled = enabled
        self.idx_path = os.path.join(self.dir, 'index.json')
        self.index = {}
        if enabled:
            os.makedirs(self.dir, exist_ok=True)
            if os.path.exists(self.idx_path):
                self.index = json.load(open(self.idx_path, encoding='utf-8'))

    def save(self):
        if self.enabled:
            json.dump(self.index, open(self.idx_path, 'w', encoding='utf-8'), indent=1)

    def export(self, tex_o, slot):
        """-> manifest dict for the texture (file relative to the output root, or None)"""
        key = '%s|%d' % (tex_o.assets_file.name, tex_o.path_id)
        if not self.enabled:      # survey mode: metadata only, no image data read
            t = tex_o.read_typetree()
            return {'name': t.get('m_Name'), 'width': t.get('m_Width'), 'height': t.get('m_Height'),
                    'unity_format': tex_format_name(t.get('m_TextureFormat')), 'is_normal_slot': is_normal_slot(slot)}
        d = tex_o.read()
        info = {'name': d.m_Name, 'width': d.m_Width, 'height': d.m_Height,
                'unity_format': tex_format_name(d.m_TextureFormat),
                'mips': getattr(d, 'm_MipCount', None), 'is_normal_slot': is_normal_slot(slot)}
        if key in self.index:
            info.update(self.index[key]); return info
        if not self.enabled:
            return info
        try:
            img = d.image.convert('RGBA')
        except Exception as e:
            info['error'] = 'decode failed: %s' % e
            return info
        arr = np.asarray(img).astype(np.float32) / 255.0
        extra = {}
        if is_normal_slot(slot):
            fmt = info['unity_format']
            r_std = float(arr[..., 0].std()); a_std = float(arr[..., 3].std())
            r_mean = float(arr[..., 0].mean())
            dxt5nm = fmt.startswith('DXT5') and r_mean > 0.9 and r_std < 0.02 and a_std > 0.005
            if dxt5nm:
                x = arr[..., 3] * 2 - 1; y = arr[..., 1] * 2 - 1       # DXT5nm: X in alpha, Y in green
            else:
                x = arr[..., 0] * 2 - 1; y = arr[..., 1] * 2 - 1
            z = np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
            # Unity tangent space is OpenGL-style (green = +bitangent = +v up). UE textures are DirectX-style
            # (green down, matches v flipped to top-origin). Invert green so UE needs no "Flip Green Channel".
            g = -y
            out = np.stack([x * 0.5 + 0.5, g * 0.5 + 0.5, z * 0.5 + 0.5, np.ones_like(z)], -1)
            from PIL import Image
            img = Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGBA')
            extra = {'normal_decoded_as': 'DXT5nm (x=alpha,y=green)' if dxt5nm else 'RGB (x=red,y=green)',
                     'normal_convention': 'DirectX/UE (green inverted vs Unity); z reconstructed'}
        base = re.sub(r'[^A-Za-z0-9_.-]', '_', d.m_Name) or 'tex'
        fn = base + '.png'; n = 1
        used = {v['file'] for v in self.index.values()}
        while ('_textures/' + fn) in used:
            n += 1; fn = '%s_%d.png' % (base, n)
        if not is_normal_slot(slot) and not np.any(arr[..., 3] < 0.999):
            img = img.convert('RGB')                                    # drop an all-opaque alpha channel
        img.save(os.path.join(self.dir, fn))
        info['has_alpha'] = bool(np.any(arr[..., 3] < 0.999)) if not is_normal_slot(slot) else False
        info['file'] = '_textures/' + fn
        info.update(extra)
        self.index[key] = {k: info[k] for k in ('file', 'has_alpha') if k in info}
        self.index[key].update(extra)
        return info

def material_manifest(mat_o, texstore):
    d = mat_o.read_typetree()
    sh = deref(mat_o.assets_file, d.get('m_Shader'))
    shader = None
    if sh is not None:
        try:
            s = sh.read_typetree()
            shader = (s.get('m_ParsedForm') or {}).get('m_Name') or s.get('m_Name')
        except Exception:
            shader = '?'
    sp = d['m_SavedProperties']
    tags = dict(d.get('stringTagMap') or [])
    tex = {}
    for name, te in sp['m_TexEnvs']:
        to = deref(mat_o.assets_file, te['m_Texture'])
        if to is None or to.type.name not in ('Texture2D',):
            if to is not None:
                tex[name] = {'name': '?', 'unity_type': to.type.name}
            continue
        e = texstore.export(to, name)
        e['scale'] = [te['m_Scale']['x'], te['m_Scale']['y']]
        e['offset'] = [te['m_Offset']['x'], te['m_Offset']['y']]
        tex[name] = e
    floats = {k: round(v, 6) for k, v in sp['m_Floats']}
    colors = {k: [round(v[c], 6) for c in 'rgba'] for k, v in sp['m_Colors']}
    kw = (d.get('m_ShaderKeywords') or '').split()
    cutout = any(k in kw for k in ('_ALPHATEST_ON', 'MARMO_ALPHA_CLIP', 'MARMO_ALPHA_CLIP_ON')) or tags.get('RenderType') in ('TransparentCutout', 'Grass')
    transp = tags.get('RenderType') in ('Transparent', 'Fade') or d.get('m_CustomRenderQueue', 2000) >= 3000
    cull = floats.get('_MyCullVariable', floats.get('_Cull'))
    return {'name': d['m_Name'], 'shader': shader, 'two_sided': (cull == 0) if cull is not None else None, 'cull_value': cull, 'keywords': kw, 'render_queue': d.get('m_CustomRenderQueue'),
            'render_type': tags.get('RenderType'), 'blend_guess': 'transparent' if transp else ('cutout' if cutout else 'opaque'),
            'textures': tex, 'floats': floats, 'colors': colors}

# ---------------------------------------------------------------- mesh baking
def light_mesh_info(mesh_o):
    """survey mode: counts only (no vertex decode)"""
    d = mesh_o.read_typetree()
    nv = (d.get('m_VertexData') or {}).get('m_VertexCount', 0)
    subs = [[None] * (sm['indexCount'] // 3) for sm in d['m_SubMeshes']]
    return {'name': d['m_Name'], 'V': np.zeros((nv, 3)), 'N': None, 'UV0': None, 'UV1': None, 'C': None, 'T': None,
            'subs': subs, 'BI': None, 'BW': None, 'bindpose': [], 'readable': d.get('m_IsReadable')}

def get_mesh_arrays(mesh_o):
    from UnityPy.helpers.MeshHelper import MeshHandler
    m = mesh_o.read()
    h = MeshHandler(m)
    h.process()
    subs = h.get_triangles()
    V = np.array(h.m_Vertices, dtype=np.float64).reshape(-1, 3) if h.m_Vertices else np.zeros((0, 3))
    nv = len(V)
    def arr(a, k):
        if not a:
            return None
        x = np.array(a, dtype=np.float64)
        return x.reshape(nv, -1)[:, :k] if x.size and x.size % nv == 0 else None
    out = {'name': m.m_Name, 'V': V, 'N': arr(h.m_Normals, 3), 'UV0': arr(h.m_UV0, 2), 'UV1': arr(h.m_UV1, 2),
           'C': arr(h.m_Colors, 4), 'T': arr(h.m_Tangents, 4), 'subs': subs,
           'BI': h.m_BoneIndices, 'BW': h.m_BoneWeights,
           'bindpose': [np.array([[bp['e%d%d' % (r, c)] if isinstance(bp, dict) else getattr(bp, 'e%d%d' % (r, c)) for c in range(4)] for r in range(4)]) for bp in (m.m_BindPose or [])],
           'readable': m.m_IsReadable}
    return out

class Baker:
    """Accumulates parts into one mesh (UE axes, cm). Sections are keyed by material identity."""
    def __init__(self):
        self.P = []; self.N = []; self.UV0 = []; self.UV1 = []; self.C = []
        self.tris = collections.OrderedDict()   # section key -> list of (a,b,c) triangle triples (global idx)
        self.nv = 0
        self.has = {'N': False, 'UV0': False, 'UV1': False, 'C': False}

    def add(self, ma, M, skin_mats, section_keys, flip_check=None):
        V = ma['V']; nv = len(V)
        if nv == 0:
            return 0
        if skin_mats is not None and ma['BI'] and ma['BW']:
            BI = np.array(ma['BI'], dtype=np.int64).reshape(nv, -1); BW = np.array(ma['BW'], dtype=np.float64).reshape(nv, -1)
            h = np.concatenate([V, np.ones((nv, 1))], 1)
            Vw = np.zeros((nv, 3)); Nw = np.zeros((nv, 3))
            for k in range(BI.shape[1]):
                w = BW[:, k]
                if not np.any(w):
                    continue
                for b in np.unique(BI[w > 0, k]):
                    sel = (BI[:, k] == b) & (w > 0)
                    mb = skin_mats[b]
                    Vw[sel] += w[sel, None] * (h[sel] @ mb.T)[:, :3]
                    if ma['N'] is not None:
                        Nw[sel] += w[sel, None] * (ma['N'][sel] @ mb[:3, :3].T)
            Pm = Vw; Nm = Nw if ma['N'] is not None else None
            det = 1.0
        else:
            Pm = (np.concatenate([V, np.ones((nv, 1))], 1) @ M.T)[:, :3]
            Nm = None
            det = np.linalg.det(M[:3, :3])
            if ma['N'] is not None:
                Nm = ma['N'] @ np.linalg.inv(M[:3, :3])   # inverse-transpose: row vectors n @ inv(A) == (inv(A)^T n)
        P = np.stack([100 * Pm[:, 2], 100 * Pm[:, 0], 100 * Pm[:, 1]], 1)
        self.P.append(P)
        if Nm is not None:
            Nm = Nm / np.maximum(np.linalg.norm(Nm, axis=1, keepdims=True), 1e-12)
            if det < 0:
                pass   # mirrored instance: normals keep their outward meaning after inverse-transpose
            self.N.append(np.stack([Nm[:, 2], Nm[:, 0], Nm[:, 1]], 1)); self.has['N'] = True
        else:
            self.N.append(np.zeros((nv, 3)))
        for k, key in (('UV0', 'UV0'), ('UV1', 'UV1')):
            a = ma[key]
            lst = self.UV0 if k == 'UV0' else self.UV1
            if a is not None:
                b = a.copy(); b[:, 1] = 1.0 - b[:, 1]
                lst.append(b); self.has[k] = True
            else:
                lst.append(np.zeros((nv, 2)))
        if ma['C'] is not None:
            self.C.append(ma['C']); self.has['C'] = True
        else:
            self.C.append(np.ones((nv, 4)))
        ntri = 0
        for si, tris in enumerate(ma['subs']):
            key = section_keys[min(si, len(section_keys) - 1)] if section_keys else 0
            lst = self.tris.setdefault(key, [])
            for t in tris:
                if len(t) != 3:
                    continue
                a, b, c = t
                if det < 0:
                    b, c = c, b      # mirrored transform reverses winding; restore outward orientation
                lst.append((a + self.nv, b + self.nv, c + self.nv))
                ntri += 1
        self.nv += nv
        return ntri

    def finish(self):
        if self.nv == 0:
            return None
        P = np.concatenate(self.P); N = np.concatenate(self.N)
        U0 = np.concatenate(self.UV0); U1 = np.concatenate(self.UV1); C = np.concatenate(self.C)
        tri = []; sections = []
        for key, lst in self.tris.items():
            sections.append({'key': key, 'first_triangle': len(tri), 'triangle_count': len(lst)})
            tri.extend(lst)
        T = np.array(tri, dtype=np.int64).reshape(-1, 3)
        return {'P': P, 'N': N if self.has['N'] else None, 'UV0': U0 if self.has['UV0'] else None,
                'UV1': U1 if self.has['UV1'] else None, 'C': C if self.has['C'] else None, 'T': T, 'sections': sections}

def winding_check(P, N, T, step=1):
    """fraction of triangles whose numeric (b-a)x(c-a) agrees with the averaged vertex normals"""
    if N is None or len(T) == 0:
        return None
    a, b, c = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    fn = np.cross(b - a, c - a)
    vn = N[T[:, 0]] + N[T[:, 1]] + N[T[:, 2]]
    d = np.einsum('ij,ij->i', fn, vn)
    ok = d > 0; bad = d < 0
    tot = ok.sum() + bad.sum()
    return float(ok.sum() / tot) if tot else None

def write_mesh(outdir, bk, section_names):
    fin = bk.finish()
    if fin is None:
        return None
    P, N, U0, U1, C, T = fin['P'], fin['N'], fin['UV0'], fin['UV1'], fin['C'], fin['T']
    sect = []
    for s, nm in zip(fin['sections'], section_names):
        s = dict(s); s['material'] = nm; s.pop('key'); sect.append(s)
    def flat(a, nd):
        return [round(float(x), nd) for x in a.reshape(-1)]
    mesh = {'format': 'sn1prefab-mesh-v1',
            'units': 'cm', 'axes': 'UE: X=100*unity.z, Y=100*unity.x, Z=100*unity.y',
            'uv': 'u unchanged, v = 1 - v_unity (UE top-origin); png files are saved top-origin',
            'winding': 'triangle index order is the Unity order; numeric (b-a)x(c-a) points outward in UE axes (same convention as the terrain OBJ) -> emit a,d,b like sn1terrain_import.py',
            'vertex_count': int(len(P)), 'triangle_count': int(len(T)),
            'bounds_cm': {'min': [float(x) for x in P.min(0)], 'max': [float(x) for x in P.max(0)]},
            'sections': sect,
            'positions': flat(P, 3), 'normals': flat(N, 5) if N is not None else None,
            'uv0': flat(U0, 5) if U0 is not None else None, 'uv1': flat(U1, 5) if U1 is not None else None,
            'colors': flat(C, 4) if C is not None else None, 'triangles': [int(x) for x in T.reshape(-1)]}
    json.dump(mesh, open(os.path.join(outdir, 'mesh.json'), 'w'), separators=(',', ':'))
    with open(os.path.join(outdir, 'mesh.obj'), 'w') as f:
        f.write('# sn1_extract_prefabs: UE axes, cm. faces keep Unity order (numeric normal outward)\n')
        for p in P:
            f.write('v %.3f %.3f %.3f\n' % tuple(p))
        if U0 is not None:
            for u in U0:
                f.write('vt %.5f %.5f\n' % (u[0], 1.0 - u[1]))   # OBJ v is bottom-origin
        if N is not None:
            for n in N:
                f.write('vn %.5f %.5f %.5f\n' % tuple(n))
        for s in sect:
            f.write('usemtl %s\n' % re.sub(r'\s', '_', s['material']))
            for t in T[s['first_triangle']:s['first_triangle'] + s['triangle_count']]:
                idx = ['%d%s' % (i + 1, ('/%d/%d' % (i + 1, i + 1)) if (U0 is not None and N is not None) else ('//%d' % (i + 1) if N is not None else ('/%d' % (i + 1) if U0 is not None else ''))) for i in t]
                f.write('f %s %s %s\n' % tuple(idx))
    return {'vertex_count': int(len(P)), 'triangle_count': int(len(T)), 'bounds_cm': mesh['bounds_cm'],
            'winding_agrees_with_normals': winding_check(P, N, T), 'has_uv1': U1 is not None, 'has_colors': C is not None,
            'sections': sect}

# ---------------------------------------------------------------- prefab analysis + export
INTERESTING = {'Pickupable', 'BreakableResource', 'ResourceTracker', 'LargeWorldEntity', 'PrefabIdentifier',
               'PrefabPlaceholdersGroup', 'PrefabPlaceholder', 'Constructable', 'Drillable', 'LiveMixin',
               'TechTag', 'SkyApplier', 'FruitPlant', 'CoralBlendWhite', 'WorldForces', 'EntityTag',
               'VFXFabricating', 'LightmappedPrefab', 'EcoTarget', 'PlayerCinematicController', 'Creature'}

def analyse_and_export(key, info, cat, texstore, outdir, opts, depth=0, export=True, nested_log=None):
    """key = prefab path; returns manifest dict"""
    t0 = time.time()
    res = cat.resolve(key)
    if res is None:
        return {'prefab': key, 'error': 'not in catalog'}
    maybe_reset()
    bfs = load_bundles(res['bundles'][:1])
    CUR_DEPS[:] = [b for b in res['bundles'][1:] if norm(b) not in LOADED]
    root = None
    for sf in bfs[0].files.values():
        if not hasattr(sf, 'objects'):
            continue
        for o in sf.objects.values():
            if o.type.name == 'AssetBundle':
                d = o.read_typetree()
                for nm, ai in d['m_Container']:
                    if nm.lower() == res['asset'].lower():
                        root = deref(sf, ai['asset'])
    if root is None:
        return {'prefab': key, 'error': 'root GameObject not found in container'}
    nodes = build_tree(root)
    mats = to_root_mats(nodes)
    man = {'prefab': key, 'asset': res['asset'], 'bundles': [os.path.basename(b) for b in res['bundles']],
           'node_count': len(nodes)}
    rt = nodes[0].tfd
    man['root_local'] = {'note': 'root GameObject own TRS in the asset; NOT applied to parts (the placed instance overrides it)',
                         'pos_unity': v3(rt['m_LocalPosition']), 'quat_unity': [rt['m_LocalRotation'][k] for k in 'xyzw'],
                         'scale_unity': v3(rt['m_LocalScale'])} if rt else None
    # ---- LOD groups
    lod_of = {}      # renderer node_id -> lod index
    lod_info = []
    for n in nodes:
        for lg in n.comps.get('LODGroup', []):
            d = lg.read_typetree()
            entry = {'node': n.path, 'lods': []}
            for li, l in enumerate(d['m_LODs']):
                rids = []
                for r in l['renderers']:
                    ro = deref(lg.assets_file, r['renderer'])
                    if ro is not None:
                        rids.append(node_id(ro))
                        lod_of.setdefault(node_id(ro), li)
                entry['lods'].append({'index': li, 'screen_relative_height': round(l['screenRelativeHeight'], 4),
                                      'renderer_count': len(rids)})
            lod_info.append(entry)
    man['lod_groups'] = lod_info
    # ---- components survey
    comp_count = collections.Counter(); scripts = collections.Counter(); flags = set(); nested = []
    lights = []; colliders = []; particles = []; other_renderers = []
    parts = []; skipped = []
    bk = Baker(); sect_names = {}; materials = {}
    for i, n in enumerate(nodes):
        for t, lst in n.comps.items():
            comp_count[t] += len(lst)
        for mb in n.comps.get('MonoBehaviour', []):
            d, cls, ns, asm = mono_info(mb)
            scripts[cls or '?'] += 1
            if cls in INTERESTING:
                flags.add(cls)
            if cls == 'PrefabPlaceholder':
                raw, p = raw_string_after_header(mb)
                cid, p = read_aligned_string(raw, p)
                nested.append({'node': n.path, 'classId': cid, 'node_index': i,
                               'local_unity': {'pos': v3(n.tfd['m_LocalPosition']), 'quat': [n.tfd['m_LocalRotation'][k] for k in 'xyzw'], 'scale': v3(n.tfd['m_LocalScale'])},
                               'to_root_mat_unity': mats[i].tolist(), 'active': n.active})
            if cls == 'LargeWorldEntity':
                raw, p = raw_string_after_header(mb)
                cl, = struct.unpack_from('<i', raw, p)
                man['cell_level'] = {0: 'Near', 1: 'Medium', 2: 'Far', 3: 'VeryFar', 10: 'Batch', 100: 'Global'}.get(cl, cl)
        for L in n.comps.get('Light', []):
            d = L.read_typetree(); lights.append({'node': n.path, 'type': d.get('m_Type'), 'range': d.get('m_Range'), 'intensity': d.get('m_Intensity'),
                                                   'color': [round(d['m_Color'][c], 3) for c in 'rgba'] if d.get('m_Color') else None})
        for t in ('BoxCollider', 'SphereCollider', 'CapsuleCollider', 'MeshCollider', 'TerrainCollider'):
            for c in n.comps.get(t, []):
                colliders.append({'node': n.path, 'type': t})
        for t in ('ParticleSystem', 'ParticleSystemRenderer', 'TrailRenderer', 'LineRenderer', 'SpriteRenderer', 'BillboardRenderer'):
            for c in n.comps.get(t, []):
                (particles if t.startswith('Particle') else other_renderers).append({'node': n.path, 'type': t})
    # ---- renderers
    for i, n in enumerate(nodes):
        for kind in ('MeshRenderer', 'SkinnedMeshRenderer'):
            for r in n.comps.get(kind, []):
                rd = r.read_typetree()
                nid = node_id(r)
                lod = lod_of.get(nid)
                enabled = bool(rd.get('m_Enabled', True))
                rec = {'node': n.path, 'kind': kind, 'lod': lod, 'enabled': enabled, 'active': n.active}
                # mesh
                if kind == 'MeshRenderer':
                    mf = (n.comps.get('MeshFilter') or [None])[0]
                    mo = deref(mf.assets_file, mf.read_typetree()['m_Mesh']) if mf is not None else None
                else:
                    mo = deref(r.assets_file, rd.get('m_Mesh'))
                if mo is None:
                    rec['skipped'] = 'no mesh'; skipped.append(rec); continue
                if lod not in (None, opts['lod']):
                    rec['skipped'] = 'LOD %s not exported' % lod; skipped.append(rec); continue
                if not opts['keep_disabled'] and (not enabled or not n.active):
                    rec['skipped'] = 'disabled/inactive'; skipped.append(rec); continue
                try:
                    ma = light_mesh_info(mo) if (not export and opts.get('light')) else get_mesh_arrays(mo)
                except Exception as e:
                    rec['skipped'] = 'mesh decode failed: %s' % e; skipped.append(rec); continue
                mat_keys = []; mat_names = []
                for mp in rd['m_Materials']:
                    mo2 = deref(r.assets_file, mp)
                    if mo2 is None:
                        mat_keys.append(('none',)); mat_names.append('missing_material'); continue
                    k = node_id(mo2)
                    if k not in materials:
                        materials[k] = material_manifest(mo2, texstore)
                    mat_keys.append(k); mat_names.append(materials[k]['name'])
                skin_mats = None
                if kind == 'SkinnedMeshRenderer':
                    bones = []
                    # bone transforms -> root-relative matrices via node lookup
                    tf_to_node = {}
                    for j, nn in enumerate(nodes):
                        if nn.tfd is not None:
                            tfo = (nn.comps.get('Transform') or nn.comps.get('RectTransform'))[0]
                            tf_to_node[node_id(tfo)] = j
                    ok = bool(rd['m_Bones']); skin_mats = []
                    for bi, bp in enumerate(rd['m_Bones']):
                        bo = deref(r.assets_file, bp)
                        j = tf_to_node.get(node_id(bo)) if bo is not None else None
                        if j is None or bi >= len(ma['bindpose']):
                            ok = False; break
                        skin_mats.append(mats[j] @ ma['bindpose'][bi])
                    if not ok:
                        skin_mats = None
                        rec['skin_note'] = 'no bones (rigid, renderer transform used)' if not rd['m_Bones'] else 'bones not resolved: renderer transform used'
                    rec['bones'] = len(rd['m_Bones'])
                M = mats[i]
                if kind == 'SkinnedMeshRenderer' and skin_mats is not None:
                    pass
                sect_keys = mat_keys
                if len(ma['subs']) > len(mat_keys):
                    rec['note'] = 'more submeshes than materials; extras use the last material'
                ntri = bk.add(ma, M, skin_mats, sect_keys) if export else sum(len(s) for s in ma['subs'])
                for k, nm in zip(mat_keys, mat_names):
                    sect_names.setdefault(k, nm)
                rec.update({'mesh': ma['name'], 'vertices': int(len(ma['V'])), 'triangles': int(ntri), 'submeshes': len(ma['subs']),
                            'materials': mat_names, 'mesh_readable': ma['readable'], 'has_uv1': ma['UV1'] is not None,
                            'has_colors': ma['C'] is not None, 'has_normals': ma['N'] is not None,
                            'local_to_root_unity': {'pos': [round(x, 5) for x in M[:3, 3]],
                                                    'det': round(float(np.linalg.det(M[:3, :3])), 5)}})
                if ma['V'].size:
                    rec['mesh_bounds_unity_m'] = {'min': [round(float(x), 4) for x in ma['V'].min(0)], 'max': [round(float(x), 4) for x in ma['V'].max(0)]}
                parts.append(rec)
    man.update({'component_counts': dict(comp_count), 'scripts': dict(scripts), 'flags': sorted(flags), 'parts': parts, 'skipped': skipped,
                'nested_prefabs': [{k: v for k, v in x.items() if k != 'to_root_mat_unity'} for x in nested],
                'lights': lights, 'colliders': colliders, 'particles': particles, 'other_renderers': other_renderers})
    # ---- classify
    cls = []
    if any(p['kind'] == 'SkinnedMeshRenderer' for p in parts): cls.append('skinned')
    if particles: cls.append('particles')
    if nested: cls.append('nested')
    if not parts and not nested: cls.append('no_mesh')
    if parts and not cls: cls.append('static_mesh')
    man['class'] = cls
    man['shaders'] = sorted({m['shader'] for m in materials.values() if m['shader']})
    man['blend'] = sorted({m['blend_guess'] for m in materials.values()})
    man['materials'] = []
    order = list(bk.tris.keys()) if export else list(materials.keys())
    for k in materials:
        man['materials'].append(materials[k])
    # ---- export
    if export and parts:
        os.makedirs(outdir, exist_ok=True)
        names = [sect_names.get(k, str(k)) for k in bk.tris.keys()]
        names_dedup = []
        for nm in names:
            c = names_dedup.count(nm)
            names_dedup.append(nm if c == 0 else '%s__%d' % (nm, c + 1))
        mi = write_mesh(outdir, bk, names_dedup)
        man['mesh'] = mi
        man['section_materials'] = names
        # material index per section for convenience
        mi_name = {m['name']: j for j, m in enumerate(man['materials'])}
        man['section_to_material_index'] = [mi_name.get(nm) for nm in names]
    # ---- nested prefabs: recursive export of each distinct class id; instances kept as transforms (UE axes, cm)
    if export and nested:
        inst = []
        for x in nested:
            M = np.array(x['to_root_mat_unity'])
            sc = [float(np.linalg.norm(M[:3, c])) for c in range(3)]
            R = M[:3, :3] / np.array(sc)[None, :]
            inst.append({'classId': x['classId'], 'prefab': info.get(x['classId']),
                         'pos_ue_cm': [round(v, 3) for v in u2ue_vec(M[:3, 3])],
                         'matrix_unity_to_root': [[round(float(v), 6) for v in row] for row in M.tolist()],
                         'scale_xyz_unity': [round(s, 5) for s in sc], 'active': x['active']})
        man['nested_instances'] = inst
        if opts['recurse'] and depth < 3:
            for cid in sorted({x['classId'] for x in nested}):
                pth = info.get(cid)
                if not pth or pth.lower() in nested_log:
                    continue
                nested_log.add(pth.lower())
                sub = os.path.join(opts['out'], safe_name(pth))
                try:
                    subm = analyse_and_export(pth, info, cat, texstore, sub, opts, depth + 1, True, nested_log)
                    write_manifest(sub, subm)
                except Exception as e:
                    print('  nested %s failed: %s' % (pth, e))
    man['seconds'] = round(time.time() - t0, 2)
    return man

def write_manifest(outdir, man):
    os.makedirs(outdir, exist_ok=True)
    txt = json.dumps(man, indent=1, default=str)
    # collapse arrays of scalars onto one line
    scalar = r'(?:-?[0-9.eE+-]+|"[^"\n]*"|true|false|null)'
    txt = re.sub(r'\[\s*(' + scalar + r'(?:,\s*' + scalar + r')*)\s*\]',
                 lambda m: '[' + re.sub(r',\s+', ', ', m.group(1)) + ']', txt)
    open(os.path.join(outdir, 'prefab.json'), 'w', encoding='utf-8').write(txt)

COLLIDING = set()    # base names used by more than one prefab path (filled in main); those get '<parentdir>__' prefixed

def safe_name(path):
    base = os.path.splitext(os.path.basename(path))[0]
    if base in COLLIDING:
        base = os.path.basename(os.path.dirname(path)) + '__' + base
    return re.sub(r'[^A-Za-z0-9_.-]', '_', base)

# ---------------------------------------------------------------- preview (numpy z-buffer rasteriser, textured, 4 views)
def render_preview(outdir, root, man, size=360):
    from PIL import Image, ImageDraw
    mesh = json.load(open(os.path.join(outdir, 'mesh.json')))
    P = np.array(mesh['positions']).reshape(-1, 3); T = np.array(mesh['triangles']).reshape(-1, 3)
    N = np.array(mesh['normals']).reshape(-1, 3) if mesh['normals'] else None
    UV = np.array(mesh['uv0']).reshape(-1, 2) if mesh['uv0'] else None
    mats = {m['name']: m for m in man['materials']}
    tri_tex = {}; tri_col = {}
    for s, nm in zip(mesh['sections'], man.get('section_materials', [])):
        m = mats.get(nm); img = None
        if m and '_MainTex' in m['textures'] and 'file' in m['textures']['_MainTex']:
            try:
                img = np.asarray(Image.open(os.path.join(root, m['textures']['_MainTex']['file'])).convert('RGB'), dtype=np.float32) / 255.0
            except Exception:
                img = None
        col = np.array((m or {}).get('colors', {}).get('_Color', [0.7, 0.7, 0.7, 1])[:3]) if m else np.array([0.7, 0.7, 0.7])
        for t in range(s['first_triangle'], s['first_triangle'] + s['triangle_count']):
            tri_tex[t] = img; tri_col[t] = col
    ext = P.max(0) - P.min(0); c = (P.max(0) + P.min(0)) / 2; Pc = P - c
    def view(R, label):
        Q = Pc @ R.T                              # x right, y up, z toward the camera
        sc = (size * 0.86) / max(1e-6, (Q[:, :2].max(0) - Q[:, :2].min(0)).max())
        ctr = (Q[:, :2].max(0) + Q[:, :2].min(0)) / 2
        X = (Q[:, 0] - ctr[0]) * sc + size / 2; Y = size / 2 - (Q[:, 1] - ctr[1]) * sc
        img = np.full((size, size, 3), 0.22, np.float32); zb = np.full((size, size), -1e18)
        for t in range(len(T)):
            a, b, cc = T[t]
            x0, x1, x2 = X[a], X[b], X[cc]; y0, y1, y2 = Y[a], Y[b], Y[cc]
            minx = max(int(math.floor(min(x0, x1, x2))), 0); maxx = min(int(math.ceil(max(x0, x1, x2))), size - 1)
            miny = max(int(math.floor(min(y0, y1, y2))), 0); maxy = min(int(math.ceil(max(y0, y1, y2))), size - 1)
            if minx > maxx or miny > maxy:
                continue
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-12:
                continue
            gx, gy = np.meshgrid(np.arange(minx, maxx + 1) + 0.5, np.arange(miny, maxy + 1) + 0.5)
            w0 = ((y1 - y2) * (gx - x2) + (x2 - x1) * (gy - y2)) / den
            w1 = ((y2 - y0) * (gx - x2) + (x0 - x2) * (gy - y2)) / den
            w2 = 1 - w0 - w1
            m = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not m.any():
                continue
            z = w0 * Q[a, 2] + w1 * Q[b, 2] + w2 * Q[cc, 2]
            sub = zb[miny:maxy + 1, minx:maxx + 1]
            m &= z > sub
            if not m.any():
                continue
            n = np.cross(Q[b] - Q[a], Q[cc] - Q[a]); nl = np.linalg.norm(n)
            shade = 0.45 + 0.55 * abs(n[2] / nl) if nl > 0 else 0.6
            tex = tri_tex.get(t)
            if tex is not None and UV is not None:
                u = w0 * UV[a, 0] + w1 * UV[b, 0] + w2 * UV[cc, 0]; v = w0 * UV[a, 1] + w1 * UV[b, 1] + w2 * UV[cc, 1]
                h, w = tex.shape[:2]
                px = tex[np.clip((v % 1.0 * h).astype(int), 0, h - 1), np.clip((u % 1.0 * w).astype(int), 0, w - 1)]
            else:
                px = np.broadcast_to(tri_col[t], gx.shape + (3,))
            region = img[miny:maxy + 1, minx:maxx + 1]
            region[m] = px[m] * shade
            sub[m] = z[m]
        im = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))
        ImageDraw.Draw(im).text((4, 3), label, fill=(255, 255, 0))
        return im
    def rot(yaw, pitch):   # camera rotation about UE Z (yaw) then tilt (pitch); returns rows = (right, up, toward-camera)
        cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
        right = np.array([-sy, cy, 0.0]); fwd = np.array([cy * cp, sy * cp, sp])      # camera sits along +fwd
        up = np.cross(fwd, right) * -1.0
        up = np.array([-cy * sp, -sy * sp, cp])
        return np.stack([right, up, fwd])
    ims = [view(rot(0, math.pi / 2 - 1e-3), 'top (from +Z)'), view(rot(0, 0), 'front (from +X)'), view(rot(math.pi / 2, 0), 'side (from +Y)'),
           view(rot(math.radians(35), math.radians(30)), 'iso')]
    sheet = Image.new('RGB', (size * 2, size * 2))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % 2) * size, (i // 2) * size))
    ImageDraw.Draw(sheet).text((4, size * 2 - 14), 'extent cm X %.0f Y %.0f Z %.0f' % tuple(ext), fill=(255, 255, 255))
    sheet.save(os.path.join(outdir, 'preview.png'))

# ---------------------------------------------------------------- CLI
def read_list(fn):
    """one prefab spec per line; lines starting with # are comments"""
    return [l.strip() for l in open(fn, encoding='utf-8') if l.strip() and not l.lstrip().startswith('#')]

def pick(spec, rows, by_cid):
    spec = spec.strip()
    if spec in by_cid:
        return by_cid[spec]
    low = spec.lower()
    ex = [r[1] for r in rows if r[1].lower() == low]
    if ex:
        return ex[0]
    ex = [r[1] for r in rows if os.path.basename(r[1]).lower() in (low, low + '.prefab')]
    if len(ex) == 1:
        return ex[0]
    ex = [r[1] for r in rows if low in r[1].lower()]
    if len(ex) == 1:
        return ex[0]
    raise SystemExit('%r matches %d prefabs: %s' % (spec, len(ex), ex[:8]))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--prefab', nargs='+'); ap.add_argument('--list'); ap.add_argument('--survey'); ap.add_argument('--resolve')
    ap.add_argument('--out', default=DEFAULT_OUT); ap.add_argument('--lod', type=int, default=0)
    ap.add_argument('--no-textures', action='store_true'); ap.add_argument('--no-recurse', action='store_true')
    ap.add_argument('--keep-disabled', action='store_true'); ap.add_argument('--no-preview', action='store_true')
    a = ap.parse_args()
    if not SN1 or not WORK:
        raise SystemExit('local.config missing SN1_GAME_DIR / SN2_WORKSPACE')
    rows = load_prefabs_db()
    by_cid = {r[0]: r[1] for r in rows}
    cc = collections.Counter(os.path.splitext(os.path.basename(r[1]))[0] for r in rows)
    COLLIDING.update(k for k, v in cc.items() if v > 1)
    info = by_cid
    cat = Catalog()
    opts = {'light': True, 'lod': a.lod, 'keep_disabled': a.keep_disabled, 'recurse': not a.no_recurse, 'out': a.out}
    if a.resolve:
        p = pick(a.resolve, rows, by_cid)
        print(p); print(json.dumps(cat.resolve(p), indent=1)); return
    if a.survey:
        specs = [r[1] for r in rows] if a.survey == 'all' else read_list(a.survey)
        paths = [pick(s, rows, by_cid) for s in specs]
        sd = os.path.join(a.out, '_survey'); os.makedirs(sd, exist_ok=True)
        ts = TextureStore(a.out, False)
        out = {}
        for i, pth in enumerate(paths):
            try:
                m = analyse_and_export(pth, info, cat, ts, None, opts, 0, False, set())
                for k in ('parts', 'skipped', 'lights', 'colliders', 'particles', 'other_renderers', 'materials', 'nested_prefabs'):
                    pass
                out[pth] = {'class': m.get('class'), 'shaders': m.get('shaders'), 'blend': m.get('blend'), 'flags': m.get('flags'),
                            'parts': len(m.get('parts', [])), 'skinned': sum(1 for x in m.get('parts', []) if x['kind'] == 'SkinnedMeshRenderer'),
                            'verts': sum(x['vertices'] for x in m.get('parts', [])), 'tris': sum(x['triangles'] for x in m.get('parts', [])),
                            'nested': len(m.get('nested_prefabs', [])), 'particles': len(m.get('particles', [])), 'lights': len(m.get('lights', [])),
                            'lod_groups': len(m.get('lod_groups', [])), 'scripts': m.get('scripts'), 'error': m.get('error'),
                            'unreadable': sum(1 for x in m.get('parts', []) if x.get('mesh_readable') is False),
                            'skip': [s.get('skipped') for s in m.get('skipped', [])],
                            'texslots': sorted({s for mm in m.get('materials', []) for s in mm['textures']})}
            except Exception as e:
                out[pth] = {'error': 'EXC %s' % e}
            if (i + 1) % 25 == 0:
                print('survey %d/%d' % (i + 1, len(paths)), flush=True)
        json.dump(out, open(os.path.join(sd, 'survey_%s.json' % ('all' if a.survey == 'all' else safe_name(a.survey))), 'w'), indent=0)
        print('survey done', len(out)); return
    specs = list(a.prefab or [])
    if a.list:
        specs += read_list(a.list)
    if not specs:
        ap.print_help(); return
    os.makedirs(a.out, exist_ok=True)
    ts = TextureStore(a.out, not a.no_textures)
    for s in specs:
        p = pick(s, rows, by_cid)
        od = os.path.join(a.out, safe_name(p))
        t0 = time.time()
        nested_log = {p.lower()}
        m = analyse_and_export(p, info, cat, ts, od, opts, 0, True, nested_log)
        write_manifest(od, m)
        ts.save()
        if m.get('mesh') and not a.no_preview:
            try:
                render_preview(od, a.out, m)
            except Exception as e:
                print('  preview failed:', e)
        mm = m.get('mesh') or {}
        print('%-60s %-18s parts=%d verts=%s tris=%s shaders=%s (%.1fs)' % (p, ','.join(m.get('class', [])) or m.get('error'), len(m.get('parts', [])),
              mm.get('vertex_count'), mm.get('triangle_count'), ','.join(m.get('shaders', [])), time.time() - t0), flush=True)

if __name__ == '__main__':
    main()
