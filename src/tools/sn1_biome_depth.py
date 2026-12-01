"""Deepest extracted SN1 terrain per biome (2D biomeMap.bin footprint), to pick `sn1_biome_transfer.py --y-bottom`.

Usage: python -I src/tools/sn1_biome_depth.py [--biome NAME ...] [--cells c0_0_2,cm2_0_2,...]
Reads every `<Workspace>/sn1_extract/<cell>/tile_*.obj` (UE axes, cm, absolute: unity x = UE y/100, unity y = UE z/100, unity z = UE x/100), maps
each vertex to its biomeMap pixel (row = floor((unity z + 2048) / 4), col = floor((unity x + 2048) / 4)) and prints per biome: vertex count,
deepest and 1st-percentile unity y, and the cell holding the deepest vertex. Only extracted cells count: a biome whose deep parts are not
extracted yet reports too shallow a floor. Read-only.
"""
import argparse
import glob
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sn1_biome_transfer import cfg, load_map  # noqa: E402


def obj_vertices(path):
    with open(path, "rb") as f:
        lines = [l[2:] for l in f.read().split(b"\n") if l.startswith(b"v ")]
    if not lines:
        return np.zeros((0, 3))
    return np.array(b" ".join(lines).split(), dtype=np.float64).reshape(-1, 3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--biome", action="append", default=[])
    ap.add_argument("--cells", default="", help="comma list of cell folders (default: all in sn1_extract)")
    a = ap.parse_args()
    C = cfg()
    m, names = load_map(C["SN1_GAME_DIR"])
    root = os.path.join(C["SN2_WORKSPACE"], "sn1_extract")
    cells = [c for c in a.cells.split(",") if c] or sorted(d for d in os.listdir(root) if glob.glob(os.path.join(root, d, "tile_*.obj")))
    ys = {}   # biome index -> list of (y array, cell)
    for cell in cells:
        for t in sorted(glob.glob(os.path.join(root, cell, "tile_*.obj"))):
            v = obj_vertices(t)
            if not len(v):
                continue
            ux, uy, uz = v[:, 1] / 100.0, v[:, 2] / 100.0, v[:, 0] / 100.0
            r = np.clip(np.floor((uz + 2048) / 4).astype(int), 0, 1023)
            c = np.clip(np.floor((ux + 2048) / 4).astype(int), 0, 1023)
            b = m[r, c]
            for bi in np.unique(b):
                ys.setdefault(int(bi), []).append((uy[b == bi], cell))
        print("scanned %s" % cell, file=sys.stderr, flush=True)
    want = set(a.biome)
    print("%-18s %10s %9s %9s  %s" % ("biome", "vertices", "min_y", "p1_y", "deepest cell"))
    for bi in sorted(ys, key=lambda k: names[k] if k < len(names) else str(k)):
        nm = names[bi] if bi < len(names) else str(bi)
        if want and nm not in want:
            continue
        allv = np.concatenate([y for y, _ in ys[bi]])
        cell = min(ys[bi], key=lambda yc: yc[0].min())[1]
        print("%-18s %10d %9.1f %9.1f  %s" % (nm, len(allv), allv.min(), np.percentile(allv, 1), cell))


if __name__ == "__main__":
    main()
