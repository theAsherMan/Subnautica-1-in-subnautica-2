"""Runs INSIDE the Unreal editor (Python). Deletes ONE imported SN1 terrain set (World Partition map: its tiles are loaded from the actor descs first; actors tagged SN1Terrain_<set>, or labelled SM_<set>_tile_*,
and the assets /Game/Mods/SN2EmptyWorld/SN1Terrain/SM_<set>_tile_*), then saves. The set name is the first line of <Workspace>/sn1_import_set.txt.
Used by sn1_import_area.sh --replace-legacy. Output lines start with [SN1Delete].
"""
import os
import sys
import unreal

try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
except NameError:
    pass
import importlib
import sn1terrain_wp as W  # noqa: E402
importlib.reload(W)

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
ASSET_DIR = "/Game/Mods/SN2EmptyWorld/SN1Terrain"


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


with open(os.path.join(_workspace(), "sn1_import_set.txt"), encoding="utf-8") as fh:
    SET = fh.readline().strip()
if not SET or SET == "origin":
    raise RuntimeError(f"refusing to delete set {SET!r}")
tag, pre = f"SN1Terrain_{SET}", f"SM_{SET}_tile_"
if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
    raise RuntimeError("could not load " + MAP)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
nd = W.load_set(SET)    # L_SN2World is a World Partition map: the set's tiles are not loaded until asked for
n = 0
for a in list(eas.get_all_level_actors()):
    if a.actor_has_tag(tag) or a.get_actor_label().startswith(pre):
        eas.destroy_actor(a)
        n += 1
na = 0
for p in unreal.EditorAssetLibrary.list_assets(ASSET_DIR, recursive=False, include_folder=False):
    if os.path.basename(str(p)).startswith(pre):
        if unreal.EditorAssetLibrary.delete_asset(str(p).split(".")[0]):
            na += 1
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
left = len(W.tile_descs(SET).get(SET, []))
unreal.log(f"[SN1Delete] set {SET}: {nd} descs loaded, deleted {n} actors, {na} assets, level saved; descs left {left}")
assert left == 0, f"{left} descs of set {SET} remain after the delete"
