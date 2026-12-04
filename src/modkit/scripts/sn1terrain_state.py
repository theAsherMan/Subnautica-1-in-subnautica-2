"""Runs INSIDE the Unreal editor (Python), READ-ONLY. Lists the SN1 terrain sets that are really imported in /Game/Mods/SN2EmptyWorld/L_SN2World
(the source of truth for src/tools/sn1_area_resolve.py) and writes <Workspace>/sn1_import/state.json:
  {"sets": {"<set>": {"actors": n, "complex_as_simple": bool, "ground_udata": bool, "assets": n[, "carried": true]}}, "time": "<iso>"}
A set is every actor desc labelled SM_<set>_tile_<i>_<k> (World Partition map: tiles are not loaded; research/terrain/streaming.md step 4).
Run:  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn1terrain_state.py      Output lines start with [SN1State].
"""
import datetime
import json
import os
import sys
import unreal

try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
except NameError:
    pass
import importlib
import sn1terrain_udata as U  # noqa: E402
import sn1terrain_wp as W  # noqa: E402
importlib.reload(U)
importlib.reload(W)

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
ASSET_DIR = "/Game/Mods/SN2EmptyWorld/SN1Terrain"
TAG = "SN1Terrain"


def _workspace():
    w = os.environ.get("SN2_WORKSPACE")
    if w:
        return w
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    with open(os.path.join(repo, "local.config"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("SN2_WORKSPACE="):
                return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("SN2_WORKSPACE not set")


def log(m):
    unreal.log(f"[SN1State] {m}")


cur = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
if not cur or cur.get_path_name().split(".")[0] != MAP:
    if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
        raise RuntimeError("could not load " + MAP)
# L_SN2World is a World Partition map: opening it loads only the non-spatial actors, so the sets come from the actor descs (label SM_<set>_tile_<i>_<k>).
# The per-tile checks (collision, ground user data) read the tile's mesh ASSET (same name as the label), so no tile actor is ever loaded.
eal = unreal.EditorAssetLibrary
out = os.path.join(_workspace(), "sn1_import")
# Incremental (2026-12-04): loading all 500 tile meshes ran a 10 GB editor out of RAM (2026-12-01, research/terrain/import_biome_batches.md
# "Overnight lag"). <out>/state_request.json {"check": [sets], "full": bool} (written by sn1_import_area.sh) names this run's sets; any other
# set whose actor count matches the previous state.json keeps its previous flags (no mesh load). No request file or "full" = check every set.
req, prev = {"full": True}, {}
try:
    with open(os.path.join(out, "state_request.json"), encoding="utf-8") as fh:
        req = json.load(fh)
    with open(os.path.join(out, "state.json"), encoding="utf-8") as fh:
        prev = json.load(fh).get("sets", {})
except (OSError, ValueError):
    req = {"full": True}
check = set(req.get("check") or [])
W.mem("state: start")
sets = {}
for name, descs in W.tile_descs().items():
    p = prev.get(name)
    if not req.get("full") and name not in check and p and p.get("actors") == len(descs):
        sets[name] = {"actors": len(descs), "complex_as_simple": p.get("complex_as_simple", False),
                      "ground_udata": p.get("ground_udata", False), "carried": True}
        continue
    d = sets.setdefault(name, {"actors": 0, "complex_as_simple": True, "ground_udata": True})
    for desc in descs:
        d["actors"] += 1
        sm = eal.load_asset(f"{ASSET_DIR}/{desc.label}")
        if sm is None:
            d["complex_as_simple"] = d["ground_udata"] = False
            continue
        flag = sm.get_editor_property("body_setup").get_editor_property("collision_trace_flag")
        if flag != unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE:
            d["complex_as_simple"] = False
        if not U.has_ground_udata(sm):
            d["ground_udata"] = False
    unreal.SystemLibrary.collect_garbage()
    W.mem(f"state: after set {name}")
assets = unreal.EditorAssetLibrary.list_assets(ASSET_DIR, recursive=False, include_folder=False)
for name, d in sets.items():
    pre = f"SM_{name}_tile_"
    d["assets"] = sum(1 for p in assets if os.path.basename(str(p)).startswith(pre))
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "state.json"), "w", encoding="utf-8") as fh:
    json.dump({"sets": sets, "time": datetime.datetime.now().isoformat(timespec="seconds")}, fh, indent=1)
for name in sorted(sets):
    log(f"SET {name}: {json.dumps(sets[name])}")
log(f"STATE written: {len(sets)} sets ({sum(1 for d in sets.values() if d.get('carried'))} carried over without a mesh load, full={bool(req.get('full'))})")
