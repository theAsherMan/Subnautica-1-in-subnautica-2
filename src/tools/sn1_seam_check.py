"""Offline seam check between adjacent extracted terrain cells (stdlib + numpy; read-only, no lock).

  python -I src/tools/sn1_seam_check.py origin cm1_0_0 [more sets...]   # every face-sharing pair among the given set names
  python -I src/tools/sn1_seam_check.py --dir <extract root> ...
Sets are read from <Workspace>/sn1_extract/<set>/ (tile_*.obj + summary.json). For each pair that shares a face, the triangles near the shared
plane of both cells are merged BY POSITION (0.1 cm snap) and the open edges (odd use count or non-zero signed direction sum) lying on the
shared face (away from the face rectangle's own border by 300 cm) are counted. Pass = 0 open edges. Exit code 1 on any failure.
Vertices that make_manifold split (same position, different index) are re-merged here, so manifoldness is NOT judged, only openness.
"""
import argparse, glob, json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
UEAX = {0: 1, 1: 2, 2: 0}  # unity axis -> UE axis
WIN_CM = 3000.0            # keep triangles with a vertex this close to the plane
BORDER_CM = 300.0


def workspace():
    for line in open(os.path.join(REPO, "local.config"), encoding="utf-8"):
        line = line.strip()
        if line.startswith("SN2_WORKSPACE="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("SN2_WORKSPACE missing in local.config")


def load_obj(path):
    vs, fs = [], []
    with open(path) as f:
        for line in f:
            if line.startswith("v "):
                vs.append(line[2:])
            elif line.startswith("f "):
                fs.append(line[2:])
    v = np.fromstring(" ".join(vs), sep=" ", dtype=np.float64).reshape(-1, 3) if vs else np.zeros((0, 3))
    f = (np.fromstring(" ".join(fs), sep=" ", dtype=np.int64).reshape(-1, 3) - 1) if fs else np.zeros((0, 3), np.int64)
    return v, f


def load_set_near(d, ue_axis, plane_cm):
    """All tiles of a set -> (verts, tris) restricted to triangles with a vertex within WIN_CM of the plane."""
    V, F, off = [], [], 0
    for p in sorted(glob.glob(os.path.join(d, "tile_*.obj"))):
        v, f = load_obj(p)
        if not len(f):
            continue
        near = np.abs(v[:, ue_axis] - plane_cm) <= WIN_CM
        keep = near[f].any(axis=1)
        f = f[keep]
        if not len(f):
            continue
        used = np.unique(f)
        remap = np.zeros(len(v), np.int64)
        remap[used] = np.arange(len(used))
        V.append(v[used])
        F.append(remap[f] + off)
        off += len(used)
    if not V:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.concatenate(V), np.concatenate(F)


def adjacency(sa, sb):
    """(unity axis, plane unity coordinate, rect lo/hi in the other two unity axes) if the cubes share a face, else None."""
    a0, a1 = np.array(sa["cube_unity_min"]), np.array(sa["cube_unity_max"])
    b0, b1 = np.array(sb["cube_unity_min"]), np.array(sb["cube_unity_max"])
    for ax in range(3):
        for (x0, x1, y0, y1) in ((a0, a1, b0, b1), (b0, b1, a0, a1)):
            if abs(x1[ax] - y0[ax]) < 1e-6:
                other = [o for o in range(3) if o != ax]
                lo = np.maximum(x0[other], y0[other])
                hi = np.minimum(x1[other], y1[other])
                if np.all(hi - lo > 1e-6):
                    return ax, float(x1[ax]), other, lo, hi
    return None


def check_pair(root, na, nb):
    sa = json.load(open(os.path.join(root, na, "summary.json")))
    sb = json.load(open(os.path.join(root, nb, "summary.json")))
    adj = adjacency(sa, sb)
    if adj is None:
        return None
    ax, plane_u, other, lo_u, hi_u = adj
    ue_ax = UEAX[ax]
    plane_cm = plane_u * 100.0
    if sa.get("empty") or sb.get("empty"):
        return {"a": na, "b": nb, "axis_unity": ax, "plane_unity": plane_u, "skipped": "one side empty (0 triangles)", "open_edges_on_face": 0, "pass": True}
    va, fa = load_set_near(os.path.join(root, na), ue_ax, plane_cm)
    vb, fb = load_set_near(os.path.join(root, nb), ue_ax, plane_cm)
    V = np.concatenate([va, vb])
    F = np.concatenate([fa, fb + len(va)])
    # canonical vertex id: own index, except vertices near the plane are merged by snapped position
    q = np.round(V * 10.0).astype(np.int64)
    key_to_id, ids = {}, np.arange(len(V))
    nearv = np.nonzero(np.abs(V[:, ue_ax] - plane_cm) <= WIN_CM)[0]
    snapped = 0
    offs = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)]
    for vi in nearv.tolist():
        kk = tuple(q[vi])
        hit = key_to_id.get(kk)
        if hit is None:
            for o in offs:
                hit = key_to_id.get((kk[0] + o[0], kk[1] + o[1], kk[2] + o[2]))
                if hit is not None:
                    snapped += 1
                    break
        if hit is None:
            key_to_id[kk] = vi
            ids[vi] = vi
        else:
            ids[vi] = hit
    T = ids[F]
    T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]).astype(np.int64)
    lo = np.minimum(e[:, 0], e[:, 1])
    hi = np.maximum(e[:, 0], e[:, 1])
    dr = np.where(e[:, 0] < e[:, 1], 1, -1)
    n = len(V)
    uk, inv = np.unique(lo * n + hi, return_inverse=True)
    inv = inv.reshape(-1)
    cnt = np.bincount(inv)
    tot = np.bincount(inv, weights=dr).astype(np.int64)
    el, eh = uk // n, uk % n
    mid = (V[el] + V[eh]) / 2
    on_face = np.abs(mid[:, ue_ax] - plane_cm) <= BORDER_CM
    for d, u_ax in enumerate(other):
        c = mid[:, UEAX[u_ax]]
        on_face &= (c >= lo_u[d] * 100.0 + BORDER_CM) & (c <= hi_u[d] * 100.0 - BORDER_CM)
    openm = (tot != 0) | (cnt % 2 == 1)
    n_open = int((openm & on_face).sum())
    res = {"a": na, "b": nb, "axis_unity": ax, "plane_unity": plane_u, "face_rect_unity": [lo_u.tolist(), hi_u.tolist()],
           "tris_a_near": int(len(fa)), "tris_b_near": int(len(fb)), "edges_on_face": int(on_face.sum()),
           "open_edges_on_face": n_open, "snapped_vertices": snapped, "pass": n_open == 0}
    if n_open:
        m = mid[openm & on_face]
        res["open_examples_ue_cm"] = m[:5].round(1).tolist()
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="+")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    root = a.dir or os.path.join(workspace(), "sn1_extract")
    names = a.sets
    out, bad = [], 0
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            r = check_pair(root, names[i], names[j])
            if r is None:
                continue
            out.append(r)
            bad += 0 if r["pass"] else 1
            print("SEAM %-10s | %-10s plane axis %d at %.1f: open edges on face %d (%s)%s" % (
                r["a"], r["b"], r["axis_unity"], r["plane_unity"], r["open_edges_on_face"], "PASS" if r["pass"] else "FAIL",
                "  [" + r["skipped"] + "]" if r.get("skipped") else "  tris near: %d / %d, face edges %d, snapped %d" % (
                    r["tris_a_near"], r["tris_b_near"], r["edges_on_face"], r["snapped_vertices"])))
            if not r["pass"]:
                print("   examples (UE cm):", r.get("open_examples_ue_cm"))
    print("SEAMS checked %d, failed %d" % (len(out), bad))
    if a.json:
        json.dump(out, open(a.json, "w"), indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
