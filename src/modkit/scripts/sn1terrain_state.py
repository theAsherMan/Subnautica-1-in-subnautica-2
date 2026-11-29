"""Runs INSIDE the Unreal editor (Python), READ-ONLY. Lists the SN1 terrain sets that are really imported in /Game/Mods/SN2EmptyWorld/L_SN2World
(the source of truth for src/tools/sn1_area_resolve.py) and writes <Workspace>/sn1_import/state.json:
  {"sets": {"<set>": {"actors": n, "complex_as_simple": bool, "ground_udata": bool, "assets": n}}, "time": "<iso>"}
A set is every tag SN1Terrain_<set> (older actors without a per-set tag are grouped by their label prefix SM_<set>_tile_).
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
importlib.reload(U)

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
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
sets = {}
for a in eas.get_all_level_actors():
    lab = a.get_actor_label()
    name = None
    for t in a.get_editor_property("tags"):
        s = str(t)
        if s.startswith(TAG + "_"):
            name = s[len(TAG) + 1:]
    if name is None and a.actor_has_tag(TAG) and "_tile_" in lab and lab.startswith("SM_"):
        name = lab[3:].rsplit("_tile_", 1)[0]
    if name is None:
        continue
    d = sets.setdefault(name, {"actors": 0, "complex_as_simple": True, "ground_udata": True})
    d["actors"] += 1
    sm = a.static_mesh_component.static_mesh
    if sm is None:
        d["complex_as_simple"] = d["ground_udata"] = False
        continue
    flag = sm.get_editor_property("body_setup").get_editor_property("collision_trace_flag")
    if flag != unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE:
        d["complex_as_simple"] = False
    if not U.has_ground_udata(sm):
        d["ground_udata"] = False
assets = unreal.EditorAssetLibrary.list_assets(ASSET_DIR, recursive=False, include_folder=False)
for name, d in sets.items():
    pre = f"SM_{name}_tile_"
    d["assets"] = sum(1 for p in assets if os.path.basename(str(p)).startswith(pre))
out = os.path.join(_workspace(), "sn1_import")
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "state.json"), "w", encoding="utf-8") as fh:
    json.dump({"sets": sets, "time": datetime.datetime.now().isoformat(timespec="seconds")}, fh, indent=1)
for name in sorted(sets):
    log(f"SET {name}: {json.dumps(sets[name])}")
log(f"STATE written: {len(sets)} sets")
