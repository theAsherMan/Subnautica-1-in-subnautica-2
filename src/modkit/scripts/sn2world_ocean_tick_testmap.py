"""Runs INSIDE the Unreal editor (Python). Test fixture for sn2world_ocean_tick_bake.py: builds the throwaway map /Game/Temp/L_TickBakeTest with ONE plain BP_Ocean_C
(instance tick values false/PrePhysics = what a copy of the L_Main ocean has in the editor, i.e. the broken state of L_SN2World). Saves only that map.
Delete afterwards with:  unreal.EditorAssetLibrary.delete_asset("/Game/Temp/L_TickBakeTest")      Output lines start with [TickTestMap].
"""
import os
import unreal

MAP = os.environ.get("SN2_TICK_TESTMAP", "/Game/Temp/L_TickBakeTest")
OC_CLASS = "/Game/Blueprints/World/Water/BP_Ocean.BP_Ocean_C"
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eal = unreal.EditorAssetLibrary


def log(m):
    unreal.log(f"[TickTestMap] {m}")


if eal.does_asset_exist(MAP):
    log(f"delete old {MAP}: {eal.delete_asset(MAP)}")
unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
log(f"new_level -> {les.new_level(MAP, False)}")
oc = eas.spawn_actor_from_class(unreal.load_class(None, OC_CLASS), unreal.Vector(0, 0, 0))
oc.set_editor_property("BodySize", unreal.Vector(1000000.0, 1000000.0, 100000.0))
for comp in [c for c in oc.get_components_by_class(unreal.ActorComponent) if c.get_class().get_name() == "WaterBodyOceanComponent"]:
    for prop in ("CollisionBoxes", "CollisionHullSets"):
        unreal.SN2GraphLibrary.clear_object_array(comp, prop)
    unreal.SN2GraphLibrary.notify_property_changed(comp, "CollisionExtents")
log(f"save_current_level -> {les.save_current_level()}")
unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
