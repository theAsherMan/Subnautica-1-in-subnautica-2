"""Resolve an import request to a list of SN1 terrain cells (the plan). Stdlib + numpy, read-only; takes no lock.

  python -I src/tools/sn1_area_resolve.py "safe shallows"            # biome (case/space/underscore-insensitive)
  python -I src/tools/sn1_area_resolve.py <place>                    # name from src/tools/sn1_areas.json "places"
  python -I src/tools/sn1_area_resolve.py -- -1245 -267 210 [radius] # Unity metres x y z [radius_m]
  python -I src/tools/sn1_area_resolve.py "cell:0,0,1;1,0,0"         # explicit cells
Options: --json <file> write the plan; --replace-legacy spot1; --min-cell-px N; --rescan; --state <state.json>.

Cells: see sn1_areas.json. Vertical cells exist only where terrain surface exists, judged from the octree states
(cached in <Workspace>/sn1_import/treestate.npz: 0 uniform air, 1 uniform solid, 2 mixed = a surface passes through the 32 m tree).
Biome footprint = biomeMap.bin pixels (4 m) of the biome, 4-connected components >= 100 px (same filter as sn1_biome_transfer.py).
"""
import argparse, json, os, re, struct, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
ORIGIN = np.array([-2048, -3040, -2048], dtype=np.int64)
NB = (26, 20, 26)          # batches
NT = tuple(5 * n for n in NB)  # trees per axis
CELL = 500.0
CMIN = np.array([-250.0, -400.0, -250.0])
REG = os.path.join(HERE, "sn1_areas.json")


def cfg():
    d = {}
    for line in open(os.path.join(REPO, "local.config"), encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            d[k] = v.strip().strip('"')
    return d


def set_name(i, j, k):
    f = lambda v: ("m%d" % -v) if v < 0 else "%d" % v
    return "c%s_%s_%s" % (f(i), f(j), f(k))


def cell_bounds(i, j, k):
    umin = CMIN + CELL * np.array([i, j, k], dtype=np.float64)
    return umin, umin + CELL


def registry():
    return json.load(open(REG, encoding="utf-8"))


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


# ---------------------------------------------------------------- tree states
def batch_path(sn1, bx, by, bz):
    return os.path.join(sn1, "Subnautica_Data", "StreamingAssets", "SNUnmanagedData", "Build18",
                        "CompiledOctreesCache", "compiled-batch-%d-%d-%d.optoctrees" % (bx, by, bz))


WORLD_TREES = (128, 100, 128)  # 32 m octrees per axis: the world is 4096 x 3200 x 4096 m, so batches at x or z 25 hold only 3 trees there


def batch_dims(bx, by, bz):
    """Octrees per axis stored in batch file (bx,by,bz); edge batches are shorter (3 instead of 5)."""
    return tuple(min(5, WORLD_TREES[a] - 5 * b) for a, b in enumerate((bx, by, bz)))


def scan_batch(path, dims=(5, 5, 5)):
    """Tree states as a (5,5,5) list-order tx*25+ty*5+tz, or None if missing/unsupported.
    Edge batches store only dims=(nx,ny,nz) trees, in order (tx*ny+ty)*nz+tz (z fastest); trees beyond the stored
    ones lie outside the world (state 0 = empty). A tree count that does not match dims is an error."""
    if not os.path.exists(path):
        return None
    d = open(path, "rb").read()
    if struct.unpack_from("<i", d, 0)[0] < 4:
        return None
    nx, ny, nz = dims
    p, st = 4, []
    for _ in range(nx * ny * nz):
        n = struct.unpack_from("<H", d, p)[0]
        t, dn, lo, hi = d[p + 2], d[p + 3], d[p + 4], d[p + 5]
        if n > 1 or (lo + (hi << 8)) != 0:
            st.append(2)
        else:
            st.append(1 if ((t > 0) if dn == 0 else (dn >= 126)) else 0)
        p += 2 + 4 * n
    if p != len(d):
        raise ValueError("%s: parsed %d bytes of %d with dims %s" % (path, p, len(d), dims))
    out = [0] * 125
    i = 0
    for tx in range(nx):
        for ty in range(ny):
            for tz in range(nz):
                out[tx * 25 + ty * 5 + tz] = st[i]
                i += 1
    return out


class TreeStates:
    def __init__(self, ws, sn1, rescan=False):
        self.dir = os.path.join(ws, "sn1_import")
        self.file = os.path.join(self.dir, "treestate.npz")
        self.sn1 = sn1
        self.S = np.full(NT, -1, np.int8)  # -1 = batch not scanned yet
        if os.path.exists(self.file) and not rescan:
            try:
                self.S = np.load(self.file)["S"]
            except Exception:
                pass
        self.dirty = False

    def ensure(self, b0, b1):
        """Scan batches b0..b1 inclusive (clipped to the world) that are not scanned yet."""
        for bx in range(max(b0[0], 0), min(b1[0], NB[0] - 1) + 1):
            for by in range(max(b0[1], 0), min(b1[1], NB[1] - 1) + 1):
                for bz in range(max(b0[2], 0), min(b1[2], NB[2] - 1) + 1):
                    sl = (slice(bx * 5, bx * 5 + 5), slice(by * 5, by * 5 + 5), slice(bz * 5, bz * 5 + 5))
                    if (self.S[sl] >= 0).all():
                        continue
                    st = scan_batch(batch_path(self.sn1, bx, by, bz), batch_dims(bx, by, bz))
                    self.S[sl] = 0 if st is None else np.array(st, np.int8).reshape(5, 5, 5)
                    self.dirty = True

    def save(self):
        if self.dirty:
            os.makedirs(self.dir, exist_ok=True)
            np.savez_compressed(self.file, S=self.S)
            self.dirty = False

    def count(self, umin, umax):
        """Counts of (mixed, solid) trees whose centre lies in the half-open box [umin, umax)."""
        b0 = np.floor((umin - ORIGIN) / 160).astype(int)
        b1 = np.floor((umax - ORIGIN) / 160).astype(int)
        self.ensure(b0, b1)
        lo, hi = [], []
        for a in range(3):
            lo.append(max(int(np.ceil((umin[a] - ORIGIN[a] - 16) / 32)), 0))
            hi.append(min(int(np.ceil((umax[a] - ORIGIN[a] - 16) / 32)), NT[a]))
        if any(h <= l for l, h in zip(lo, hi)):
            return 0, 0
        sub = self.S[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
        return int((sub == 2).sum()), int((sub == 1).sum())


# ---------------------------------------------------------------- biome footprint
def load_map(sn1):
    b = os.path.join(sn1, "Subnautica_Data", "StreamingAssets", "SNUnmanagedData", "Build18")
    m = np.frombuffer(open(os.path.join(b, "biomeMap.bin"), "rb").read()[2:], dtype=np.uint8).reshape(1024, 1024)
    names = [l.strip() for l in open(os.path.join(b, "biomes.csv"), encoding="utf-8").read().splitlines()[1:] if l.strip()]
    return m, names


def biome_pixels(sn1, query, min_px=100):
    """Returns (biome name, X, Z) with the Unity x/z (pixel centres) of the kept footprint, or (None, candidates, None)."""
    from sn1_biome_transfer import components
    m, names = load_map(sn1)
    q = norm(query)
    exact = [i for i, n in enumerate(names) if norm(n) == q]
    cand = exact or [i for i, n in enumerate(names) if q and (q in norm(n))]
    if len(cand) != 1:
        return None, ([names[i] for i in cand] if cand else names), None
    idx = cand[0]
    xs, zs = [], []
    for n, px in components(m == idx):
        if n < min_px:
            continue
        a = np.array(px)  # (row=z, col=x)
        xs.append(a[:, 1] * 4 - 2048 + 2)
        zs.append(a[:, 0] * 4 - 2048 + 2)
    X = np.concatenate(xs) if xs else np.zeros(0, int)
    Z = np.concatenate(zs) if zs else np.zeros(0, int)
    return names[idx], X, Z


def seabed_cells(ts, X, Z):
    """Cell (i,j,k) -> pixel count, where j is the cell holding the topmost surface (highest non-air 32 m tree) of each footprint column."""
    gx = np.floor((X + 2048) / 32).astype(int)
    gz = np.floor((Z + 2048) / 32).astype(int)
    ts.ensure((int(gx.min()) // 5, 0, int(gz.min()) // 5), (int(gx.max()) // 5, NB[1] - 1, int(gz.max()) // 5))
    col = ts.S[gx, :, gz] > 0                      # (n, 100)
    anyc = col.any(axis=1)
    top = NT[1] - 1 - np.argmax(col[:, ::-1], axis=1)
    y = top * 32 + 16 - 3040.0
    ci = np.floor((X + 250) / CELL).astype(int)
    ck = np.floor((Z + 250) / CELL).astype(int)
    cj = np.floor((y + 400) / CELL).astype(int)
    cells = {}
    for u, c in zip(*np.unique(np.stack([ci, cj, ck], 1)[anyc], axis=0, return_counts=True)):
        cells[(int(u[0]), int(u[1]), int(u[2]))] = int(c)
    return cells


# ---------------------------------------------------------------- state
def load_state(ws, path=None):
    p = path or os.path.join(ws, "sn1_import", "state.json")
    try:
        return json.load(open(p, encoding="utf-8")).get("sets", {})
    except Exception:
        return {}


def boxes_overlap(a0, a1, b0, b1):
    return bool(np.all(np.minimum(a1, b1) - np.maximum(a0, b0) > 1e-6))


def resolve(args_query, a):
    C = cfg()
    reg = registry()
    ws, sn1 = C["SN2_WORKSPACE"], C["SN1_GAME_DIR"]
    ts = TreeStates(ws, sn1, rescan=a.rescan)
    cal = reg["calibration"]
    min_mixed = cal.get("min_mixed_trees_for_surface", 10)
    state = load_state(ws, a.state)
    legacy = reg["legacy"]
    imported = {k for k, v in legacy.items() if v.get("imported")} | set(state.keys())
    # a legacy set replaced on this machine (sn1_import_area.sh --replace-legacy writes <Workspace>/sn1_import/legacy_replaced_<set>.txt)
    # no longer exists, so it must not block its neighbours (2026-12-06: cm3_0_0 still showed overlaps_spot1 after spot1 was replaced)
    imported -= {k for k in legacy if os.path.exists(os.path.join(ws, "sn1_import", f"legacy_replaced_{k}.txt"))}
    q = " ".join(args_query).strip()
    kind, label, hcells, px = None, q, [], {}
    nums = None
    try:
        nums = [float(t) for t in q.replace(",", " ").split()]
    except ValueError:
        pass
    notes = []
    if q.lower().startswith("cell:"):
        kind = "cells"
        for part in q[5:].split(";"):
            i, j, k = (int(t) for t in part.replace(",", " ").split())
            hcells.append((i, j, k))
        label = "cells"
    elif nums is not None and len(nums) in (3, 4):
        kind = "point"
        p = np.array(nums[:3])
        r = nums[3] if len(nums) == 4 else 0.0
        label = "pt_%d_%d_%d" % tuple(round(v) for v in p)
        lo = np.floor((p - r - CMIN) / CELL).astype(int)
        hi = np.floor((p + r - CMIN) / CELL).astype(int)
        for i in range(lo[0], hi[0] + 1):
            for j in range(lo[1], hi[1] + 1):
                for k in range(lo[2], hi[2] + 1):
                    u0, u1 = cell_bounds(i, j, k)
                    d = np.maximum(np.maximum(u0 - p, p - u1), 0)
                    if float((d ** 2).sum()) <= r * r:
                        hcells.append((i, j, k))
    elif norm(q) in {norm(k) for k in reg["places"]}:
        kind = "place"
        name = [k for k in reg["places"] if norm(k) == norm(q)][0]
        pl = reg["places"][name]
        label = name
        sub = argparse.Namespace(**vars(a))
        return resolve(["%g %g %g %g" % (*pl["center"], pl["radius_m"])], sub) | {"kind": "place", "area": norm(name), "query": q}
    else:
        kind = "biome"
        bname, X, Z = biome_pixels(sn1, q)
        if bname is None:
            return {"error": "no unique biome/place for %r" % q, "candidates": X}
        label = bname
        if len(X) == 0:
            return {"error": "biome %r has no footprint in biomeMap.bin (0 pixels, or no component >= 100 px); use Unity coordinates "
                             "'x y z [radius_m]' or a place from sn1_areas.json" % bname, "candidates": []}
        allc = seabed_cells(ts, X, Z)
        keep = {kk: v for kk, v in allc.items() if v >= a.min_cell_px}
        notes.append("footprint %d px (4 m); the cells are those holding the topmost seabed surface under the footprint: %d cells hold >= %d px (%d smaller dropped)" % (
            len(X), len(keep), a.min_cell_px, len(allc) - len(keep)))
        for (i, j, k), n in sorted(keep.items()):
            u0, u1 = cell_bounds(i, j, k)
            if ts.count(u0, u1)[0] >= min_mixed:
                hcells.append((i, j, k))
                px[(i, j, k)] = n
    out_cells = []
    sp = legacy.get("spot1")
    sp0, sp1 = np.array(sp["umin"]), np.array(sp["umax"])
    tris_per_mixed = None
    om, _ = ts.count(*cell_bounds(0, 0, 0))
    if om:
        tris_per_mixed = cal["origin_triangles"] / om
    for (i, j, k) in sorted(set(hcells)):
        u0, u1 = cell_bounds(i, j, k)
        mixed, solid = ts.count(u0, u1)
        name = "origin" if (i, j, k) == (0, 0, 0) else set_name(i, j, k)
        c = {"set": name, "cell": [i, j, k], "umin": u0.tolist(), "umax": u1.tolist(), "center": ((u0 + u1) / 2).tolist(),
             "mixed_trees": mixed, "biome_px": px.get((i, j, k)) if kind == "biome" else None}
        c["est_triangles"] = int(round(mixed * tris_per_mixed)) if tris_per_mixed else None
        if mixed < min_mixed:
            c["status"] = "no_surface"
        elif name in imported:
            c["status"] = "imported"
        elif boxes_overlap(u0, u1, sp0, sp1) and "spot1" in imported:
            c["status"] = "overlaps_spot1" if a.replace_legacy != "spot1" else "new"
            c["overlaps_spot1"] = True
        else:
            c["status"] = "new"
        out_cells.append(c)
    ts.save()
    new = [c for c in out_cells if c["status"] == "new"]
    blocked = [c for c in out_cells if c["status"] == "overlaps_spot1"]
    tri = sum(c["est_triangles"] or 0 for c in new)
    plan = {
        "query": q, "area": norm(label) or "area", "kind": kind, "label": label, "cells": out_cells, "notes": notes,
        "replace_legacy": ["spot1"] if a.replace_legacy == "spot1" and any(c.get("overlaps_spot1") for c in new) else [],
        "blocked": [c["set"] for c in blocked],
        "estimate": {"new_cells": len(new), "triangles": tri,
                     "editor_minutes": round(tri / 1e6 * cal["editor_minutes_per_mtri"] + 7 + 0.3 * len(new), 1),
                     "cooked_mb": int(round(tri / 1e6 * cal["cooked_mb_per_mtri"]))},
    }
    return plan


def print_plan(plan):
    if "error" in plan:
        print("ERROR:", plan["error"])
        print("candidates:", ", ".join(plan.get("candidates", [])[:60]))
        return
    print("AREA %s (%s: %r)" % (plan["area"], plan["kind"], plan["query"]))
    for n in plan["notes"]:
        print("  note:", n)
    print("  %-10s %-9s %-14s %7s %10s %s" % ("set", "cell", "status", "mixed", "est_tris", "biome_px"))
    for c in plan["cells"]:
        print("  %-10s %-9s %-14s %7d %10s %s" % (c["set"], ",".join(map(str, c["cell"])), c["status"], c["mixed_trees"],
                                                  "-" if c["est_triangles"] is None else format(c["est_triangles"], ","), c["biome_px"] or ""))
    e = plan["estimate"]
    print("  NEW cells %d | est triangles %s | est editor minutes %s | est cooked MB %s" % (
        e["new_cells"], format(e["triangles"], ","), e["editor_minutes"], e["cooked_mb"]))
    if plan["blocked"]:
        print("  BLOCKED by legacy set spot1 (overlap): %s -> rerun with --replace-legacy spot1 (deletes spot1's actors and assets first)" % ", ".join(plan["blocked"]))
    if plan["replace_legacy"]:
        print("  will REPLACE legacy set(s):", ", ".join(plan["replace_legacy"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="+")
    ap.add_argument("--json", default=None)
    ap.add_argument("--replace-legacy", default=None)
    ap.add_argument("--min-cell-px", type=int, default=100, help="biome queries: drop cells holding fewer footprint pixels (4 m each)")
    ap.add_argument("--rescan", action="store_true")
    ap.add_argument("--state", default=None)
    a = ap.parse_args()
    t0 = time.time()
    plan = resolve(a.query, a)
    print_plan(plan)
    if a.json:
        json.dump(plan, open(a.json, "w", encoding="utf-8"), indent=1)
    print("resolved in %.1fs" % (time.time() - t0))
    return 1 if "error" in plan else 0


if __name__ == "__main__":
    sys.exit(main())
