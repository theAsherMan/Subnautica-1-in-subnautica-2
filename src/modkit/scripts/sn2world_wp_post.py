"""Post-conversion fixes for the World Partition L_SN2World (research/terrain/streaming.md "Conversion").
1. Every non-tile actor: is_spatially_loaded = False (always loaded). Tiles (StaticMeshActor tagged SN1Terrain): stay spatially loaded.
2. Tile static meshes: has_navigation_data = False (NavCollision is ~48 % of a cooked tile), assets saved.
3. Save the level.
Run in an open editor (heavy action): python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn2world_wp_post.py
Env SN2_WP_POST_DRY=1 reports only. Idempotent.
"""
import os
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
DRY = os.environ.get("SN2_WP_POST_DRY") == "1"
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if "L_SN2World" not in ues.get_editor_world().get_path_name() or "WPTest" in ues.get_editor_world().get_path_name():
    les.load_level(MAP)
lib = unreal.WorldPartitionBlueprintLibrary
descs = list(lib.get_actor_descs())
tile_guids, other_guids = [], []
for d in descs:
    nc = str(d.native_class)
    (tile_guids if "StaticMeshActor" in nc else other_guids).append(d.guid)
print(f"DESCS {len(descs)}: tiles {len(tile_guids)}, others {len(other_guids)}")
n_spatial_before = sum(1 for d in descs if d.is_spatially_loaded)
print("desc is_spatially_loaded True before:", n_spatial_before)

# 1. non-tile actors -> non-spatial
try:
    lib.load_actors(other_guids)
except Exception as ex:  # noqa: BLE001
    print("load_actors(other) FAILED", str(ex)[:300])
ok = bad = 0
for a in eas.get_all_level_actors():
    cn = a.get_class().get_name()
    if a.actor_has_tag("SN1Terrain") or cn in ("WorldSettings", "WorldDataLayers", "WorldPartitionMiniMap"):
        continue
    try:
        if a.get_editor_property("is_spatially_loaded"):
            if not DRY:
                a.set_editor_property("is_spatially_loaded", False)
            ok += 1
    except Exception as ex:  # noqa: BLE001
        bad += 1
        print(f"  is_spatially_loaded FAILED {cn} {a.get_name()}: {str(ex)[:120]}")
print(f"non-tile actors changed to non-spatial: {ok}, failed {bad}")

# 2. tile meshes: no navigation data
ea = unreal.EditorAssetLibrary
paths = [p for p in ea.list_assets("/Game/Mods/SN2EmptyWorld/SN1Terrain", recursive=False, include_folder=False)]
nav_ok = nav_bad = 0
for p in paths:
    m = ea.load_asset(p)
    if not isinstance(m, unreal.StaticMesh):
        continue
    try:
        if m.get_editor_property("has_navigation_data"):
            if not DRY:
                m.set_editor_property("has_navigation_data", False)
                ea.save_loaded_asset(m)
            nav_ok += 1
    except Exception as ex:  # noqa: BLE001
        nav_bad += 1
        if nav_bad < 4:
            print("  has_navigation_data FAILED", p, str(ex)[:150])
print(f"tile meshes nav off: changed {nav_ok} of {len(paths)}, failed {nav_bad}")

# 3. save
if not DRY:
    print("save_current_level ->", les.save_current_level())
    print("save_dirty_packages ->", unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True))
descs = list(lib.get_actor_descs())
print("AFTER descs", len(descs), "spatially loaded:", sum(1 for d in descs if d.is_spatially_loaded),
      "tiles spatial:", sum(1 for d in descs if "StaticMeshActor" in str(d.native_class) and d.is_spatially_loaded))
