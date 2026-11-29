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
    V = []
    for p in sorted(glob.glob(os.path.join(ws, "sn1_extract", name, "tile_*.obj"))):
        v = verts(p)
        if len(v):
            V.append(v[(np.abs(v[:, 0] - cx_ue) < 15000) & (np.abs(v[:, 1] - cy_ue) < 15000)])
    V = np.concatenate(V) if V else np.zeros((0, 3))
    if not len(V):
        return None
    for rad in (4000.0, 8000.0, 15000.0):
        m = np.hypot(V[:, 0] - cx_ue, V[:, 1] - cy_ue) <= rad
        if m.sum() < 5:
            continue
        W = V[m]
        # topmost vertex per 5 m column, take the column nearest the centre
        key = np.floor(W[:, :2] / 500.0).astype(np.int64)
        best = {}
        for k, z, x, y in zip(map(tuple, key), W[:, 2], W[:, 0], W[:, 1]):
            if k not in best or z > best[k][0]:
                best[k] = (z, x, y)
        k0 = min(best, key=lambda k: np.hypot(best[k][1] - cx_ue, best[k][2] - cy_ue))
        z, x, y = best[k0]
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
        off = [round(pt[0] - POD[0], 1), round(pt[1] - POD[1], 1), round(pt[2] - POD[2], 1)]
        nm = c["set"]
        # UE cm bounds of the cell in XY (UE x = 100 z_unity, UE y = 100 x_unity): sn1_import_check_run.sh asserts the camera is inside
        bounds = [round(c["umin"][2] * 100.0), round(c["umax"][2] * 100.0), round(c["umin"][0] * 100.0), round(c["umax"][0] * 100.0)]
        wps.append({"name": nm, "offset": off, "cellBounds": bounds, "views": "script", "steps": [
            {"cmd": "o2fill", "args": "", "wait": 1},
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
