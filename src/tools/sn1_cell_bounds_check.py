"""Assert a check camera lies inside the cell's XY bounds from the autotest plan (waypoint "cellBounds" = [xmin, xmax, ymin, ymax], UE cm).
  python -I src/tools/sn1_cell_bounds_check.py <plan.json> <set> <cam_x> <cam_y>
Prints OK <bounds> or OUT <bounds> cam=...; exit 0 / 1. Used by sn1_import_check_run.sh.
"""
import json, sys

plan, name, cx, cy = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
for w in json.load(open(plan, encoding="utf-8"))["waypoints"]:
    if w.get("name") == name and w.get("cellBounds"):
        b = w["cellBounds"]
        ok = b[0] <= cx <= b[1] and b[2] <= cy <= b[3]
        print(("OK" if ok else "OUT"), "bounds=%s cam=(%.0f,%.0f)" % (b, cx, cy))
        sys.exit(0 if ok else 1)
print("OK no cellBounds for " + name)
