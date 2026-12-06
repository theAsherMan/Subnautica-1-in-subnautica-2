"""Write the in-game verification plan for an import: one waypoint per new cell, 3 m above the seabed near the cell centre.
  python -I src/tools/sn1_area_plan.py <area-plan.json> <out plan.json> [--name sn1area_<x>]
<area-plan.json> is the resolver's --json output (cells with status new) or an orchestrator list; positions come from the extracted OBJs
(<Workspace>/sn1_extract/<set>/tile_*.obj, UE cm). Waypoint offset = UE position - pod (0,0,100). Each waypoint runs sn1probe + buildprobe ground
+ a downward look + a shot (autotest views "script"). Stdlib + numpy.
"""
import argparse, glob, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
POD = (0.0, 0.0, 100.0)


def workspace():
    for line in open(os.path.join(REPO, "local.config"), encoding="utf-8"):
        if line.startswith("SN2_WORKSPACE="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("SN2_WORKSPACE missing")


def verts(path):
    out = []
    with open(path) as f:
        for line in f:
            if line.startswith("v "):
                out.append(line[2:])
    return np.fromstring(" ".join(out), sep=" ", dtype=np.float64).reshape(-1, 3) if out else np.zeros((0, 3))


def seabed_point(ws, name, umin, umax):
    cx_u, cz_u = (umin[0] + umax[0]) / 2, (umin[2] + umax[2]) / 2
    cy_ue, cx_ue = cx_u * 100.0, cz_u * 100.0         # UE x = 100 z_unity, UE y = 100 x_unity
    top_ue = umax[1] * 100.0
    V = []
    for p in sorted(glob.glob(os.path.join(ws, "sn1_extract", name, "tile_*.obj"))):
        v = verts(p)
        if len(v):
            V.append(v)
    V = np.concatenate(V) if V else np.zeros((0, 3))
    if not len(V):
        return None
    # the last radius covers the whole cell: a cell whose terrain is only a cliff along one edge (seaTreaderPath cm4_m1_m1, 2026-12-06:
    # nearest vertex 196 m from the centre, open water down the whole centre column) still gets a waypoint
    for rad in (4000.0, 8000.0, 15000.0, 1e9):
        m = np.hypot(V[:, 0] - cx_ue, V[:, 1] - cy_ue) <= rad
        if m.sum() < 5:
            continue
        W = V[m]
        # topmost vertex per 5 m column, take the column nearest the centre; prefer columns whose top is below the cell's top face
        # (a top AT the face is a cut, the rock goes on into the cell above, so a camera there would sit on the cut edge)
        key = np.floor(W[:, :2] / 500.0).astype(np.int64)
        best = {}
        for k, z, x, y in zip(map(tuple, key), W[:, 2], W[:, 0], W[:, 1]):
            if k not in best or z > best[k][0]:
                best[k] = (z, x, y)
        inner = {k: v for k, v in best.items() if v[0] < top_ue - 500.0} or best
        k0 = min(inner, key=lambda k: np.hypot(inner[k][1] - cx_ue, inner[k][2] - cy_ue))
        z, x, y = inner[k0]
        return (float(x), float(y), float(z) + 300.0)
    return None


def water_point(ws, name):
    """Camera point from the extractor's own measurement (<Workspace>/sn1_extract/<set>/summary.json selfcheck): the open-water voxel
    above the ground (water_voxel_inside_solid False, water_ray_hit_y = ground under it), ground hit + 3 m (on the water ray, so open water) = a few metres above the
    measured ground. Returns UE cm (x, y, z) or None. (The old seabed_point used the topmost OBJ vertex of a
    5 m column, which put c0_0_m1's camera against/inside rock: trace NOHIT, run 5 2026-11-28.)"""
    try:
        sc = json.load(open(os.path.join(ws, "sn1_extract", name, "summary.json"), encoding="utf-8")).get("selfcheck", {})
    except (OSError, ValueError):
        return None
    w, hit = sc.get("water_point_unity"), sc.get("water_ray_hit_y")
    if not w or sc.get("water_voxel_inside_solid") or hit is None:
        return None
    ux, uy, uz = w
    return (uz * 100.0, ux * 100.0, (hit + 3.0) * 100.0)


def interior_xy(ws, name, pt):
    """Keep the camera XY off mesh vertices and edges. Both camera sources sit on the 1 m mesh grid (seabed_point = an OBJ vertex,
    water_point = a voxel position); on the outer edge of the extracted terrain a vertical trace through such a boundary vertex misses
    (c0_0_3, runs 20261201_141636 and _142436: camera (146000, 0) was a corner vertex of tile_1_1 with nothing on the y > 0 side).
    Returns pt itself if its XY lies strictly inside an OBJ triangle of this set, else pt shifted by the first of (+-30, +-20) cm
    (asymmetric, so not on a quad diagonal) that does, else pt unchanged."""
    cands = [(0.0, 0.0), (30.0, 20.0), (30.0, -20.0), (-30.0, 20.0), (-30.0, -20.0)]
    tris = []
    for p in sorted(glob.glob(os.path.join(ws, "sn1_extract", name, "tile_*.obj"))):
        vs, fs = [], []
        with open(p) as f:
            for line in f:
                if line.startswith("v "):
                    vs.append(line[2:])
                elif line.startswith("f "):
                    fs.append(" ".join(t.split("/")[0] for t in line[2:].split()[:3]))
        if not vs or not fs:
            continue
        V = np.fromstring(" ".join(vs), sep=" ").reshape(-1, 3)
        if not (V[:, 0].min() - 100 <= pt[0] <= V[:, 0].max() + 100 and V[:, 1].min() - 100 <= pt[1] <= V[:, 1].max() + 100):
            continue
        F = np.fromstring(" ".join(fs), sep=" ", dtype=np.int64).reshape(-1, 3) - 1
        tris.append((V[F[:, 0], :2], V[F[:, 1], :2], V[F[:, 2], :2]))
    for dx, dy in cands:
        for A, B, C in tris:
            q = np.array([pt[0] + dx, pt[1] + dy])
            d = (B[:, 1] - C[:, 1]) * (A[:, 0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (A[:, 1] - C[:, 1])
            ok = np.abs(d) > 1e-9
            dd = np.where(ok, d, 1.0)
            l1 = ((B[:, 1] - C[:, 1]) * (q[0] - C[:, 0]) + (C[:, 0] - B[:, 0]) * (q[1] - C[:, 1])) / dd
            l2 = ((C[:, 1] - A[:, 1]) * (q[0] - C[:, 0]) + (A[:, 0] - C[:, 0]) * (q[1] - C[:, 1])) / dd
            l3 = 1.0 - l1 - l2
            if np.any(ok & (l1 > 0.01) & (l2 > 0.01) & (l3 > 0.01)):
                return (pt[0] + dx, pt[1] + dy, pt[2])
    return pt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("out")
    ap.add_argument("--name", default=None)
    a = ap.parse_args()
    plan = json.load(open(a.plan, encoding="utf-8"))
    ws = workspace()
    wps, skipped = [], []
    for c in plan["cells"]:
        if c.get("status") not in ("new", "replaced"):
            continue
        pt = water_point(ws, c["set"]) or seabed_point(ws, c["set"], c["umin"], c["umax"])
        if pt is None:
            skipped.append(c["set"])
            continue
        pt = interior_xy(ws, c["set"], pt)
        off = [round(pt[0] - POD[0], 1), round(pt[1] - POD[1], 1), round(pt[2] - POD[2], 1)]
        nm = c["set"]
        # UE cm bounds of the cell in XY (UE x = 100 z_unity, UE y = 100 x_unity): sn1_import_check_run.sh asserts the camera is inside
        bounds = [round(c["umin"][2] * 100.0), round(c["umax"][2] * 100.0), round(c["umin"][0] * 100.0), round(c["umax"][0] * 100.0)]
        wps.append({"name": nm, "offset": off, "cellBounds": bounds, "views": "script", "steps": [
            {"cmd": "o2fill", "args": "", "wait": 6},
            {"cmd": "sn1probe", "args": nm + "_cell", "wait": 2},
            {"cmd": "buildprobe", "args": "ground", "wait": 2},
            {"cmd": "look", "args": "0 -45", "wait": 3},
            {"shot": nm + "_down"},
            {"cmd": "look", "args": "0 0", "wait": 2},
            {"shot": nm + "_fwd"}]})
    name = a.name or os.path.splitext(os.path.basename(a.out))[0]
    json.dump({"name": name, "worldLevel": None, "start": "new", "waypoints": wps, "settleSeconds": 15,
               "_note": "generated by src/tools/sn1_area_plan.py; waypoint offsets = UE position - pod (0,0,100); pass = SN1PROBE TRACE HIT on an SM_c*_tile_* owner + SN1TERRAIN groundSurface == comps"},
              open(a.out, "w", encoding="utf-8"), indent=1)
    print("plan %s: %d waypoints%s" % (a.out, len(wps), (", no seabed found for " + ",".join(skipped)) if skipped else ""))
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
