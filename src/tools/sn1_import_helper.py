"""Small JSON helpers for src/tools/sn1_import_area.sh (stdlib only).
  todo <plan.json> <workspace> [--reimport-all]   lines "<set> <cx> <cy> <cz>" (Unity centre) for cells to extract/import
  gate <workspace> <set>        topo gate on the extracted set: rc 0 ok, 3 empty (0 triangles), 1 fail; prints the numbers
  tiles <workspace> <set>       number of tile OBJs
  verify <workspace> <set>      compare <workspace>/sn1_import/state.json with the extract: rc 0 ok
  sets <workspace>              names of all sets in state.json
"""
import glob, json, os, sys


def summ(ws, s):
    with open(os.path.join(ws, "sn1_extract", s, "summary.json"), encoding="utf-8") as f:
        return json.load(f)


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "todo":
        plan = json.load(open(args[0], encoding="utf-8"))
        ws = args[1]
        out = {}
        for c in plan["cells"]:
            if c["status"] == "new":
                out[c["set"]] = c["center"]
        if "--reimport-all" in args:
            try:
                st = json.load(open(os.path.join(ws, "sn1_import", "state.json"), encoding="utf-8"))["sets"]
            except Exception:
                st = {}
            for s in st:
                p = os.path.join(ws, "sn1_extract", s, "summary.json")
                if os.path.exists(p):
                    sm = json.load(open(p, encoding="utf-8"))
                    lo, hi = sm["cube_unity_min"], sm["cube_unity_max"]
                    out[s] = [(lo[i] + hi[i]) / 2 for i in range(3)]
        for s, c in out.items():
            print(s, c[0], c[1], c[2])
        return 0
    if cmd == "gate":
        sm = summ(args[0], args[1])
        if sm.get("empty") or not sm.get("total_triangles"):
            print("EMPTY 0 triangles")
            return 3
        t = sm["selfcheck"]["tile_gap_check"]["topology_index_based"]
        print("triangles %d tiles %d nonmanifold_edges %d interior_open_edges %d open_near_cube_border %d" % (
            sm["total_triangles"], len(sm["tiles"]), t["nonmanifold_edges"], t["interior_open_edges"], t.get("open_near_cube_border", -1)))
        return 0 if t["nonmanifold_edges"] == 0 and t["interior_open_edges"] == 0 else 1
    if cmd == "tiles":
        print(len(glob.glob(os.path.join(args[0], "sn1_extract", args[1], "tile_*.obj"))))
        return 0
    if cmd == "verify":
        ws, s = args
        try:
            st = json.load(open(os.path.join(ws, "sn1_import", "state.json"), encoding="utf-8"))["sets"].get(s)
        except Exception:
            st = None
        n = len(glob.glob(os.path.join(ws, "sn1_extract", s, "tile_*.obj")))
        ok = bool(st) and st["actors"] == n and st["assets"] >= n and st["complex_as_simple"] and st["ground_udata"]
        print("%s: state %s, tile OBJs %d -> %s" % (s, json.dumps(st), n, "OK" if ok else "MISMATCH"))
        return 0 if ok else 1
    if cmd == "sets":
        try:
            print(" ".join(json.load(open(os.path.join(args[0], "sn1_import", "state.json"), encoding="utf-8"))["sets"]))
        except Exception:
            pass
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
