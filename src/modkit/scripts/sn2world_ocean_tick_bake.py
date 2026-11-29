"""Runs INSIDE the Unreal editor (Python). Bakes the REAL tick flags (bCanEverTick=True, TickGroup=TG_DuringPhysics, = the BP_Ocean_C class defaults) into the
saved ocean actor of a map, so that the map loads AND cooks with an ocean instance equal to the BP_Ocean_C CDO (the cook then stores no PrimaryActorTick delta and
the game falls back to its own class default, true). Root cause + recipe: research/features/caustics.md (investigator-caustics-tick, 2026-11-28).

Why this works (VERIFIED in editor 2026-11-28, throwaway map /Game/Temp/TickTmp): the modkit's stub class gives the CDO (true, DuringPhysics) but every instance loaded
or spawned in the editor (false, PrePhysics); a value equal to the CDO is not saved, so it comes back false after a load and the cooker writes a delta "false".
Saving the instance while the CDO is TEMPORARILY (in memory only) flipped to the default-constructed tick struct stores the explicit values (true, During) in the
map; after a reload they equal the real CDO, so the cooker omits them.

Run:  SN2_TICK_BAKE_MAP=/Game/Temp/L_TickBakeTest python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn2world_ocean_tick_bake.py     lines start with [TickBake]
Default map is the throwaway /Game/Temp/L_TickBakeTest (build it first with sn2world_ocean_tick_testmap.py; the editor reads env vars from ITS process, so wrap the call:
ue_run.py -c "import os; os.environ['SN2_TICK_BAKE_MAP']='<map>'; exec(open('<this script>').read())"). The real map /Game/Mods/SN2EmptyWorld/L_SN2World needs
SN2_TICK_BAKE_APPLY=1 (not applied by the investigator). Only the level package is saved (never save_dirty_packages: the flipped BP_Ocean CDO must not be saved).
Rebuilds the ocean from its T3D (like sn2world_ocean_tick.py), so BodySize / collision arrays are re-applied afterwards (same values as sn2world_map.py 4c0/4c).
"""
import os
import re
import subprocess
import unreal

NL = chr(10)
MAP = os.environ.get("SN2_TICK_BAKE_MAP", "/Game/Temp/L_TickBakeTest")
REAL = "/Game/Mods/SN2EmptyWorld/L_SN2World"
APPLY = os.environ.get("SN2_TICK_BAKE_APPLY") == "1"
OC_CLASS = "/Game/Blueprints/World/Water/BP_Ocean.BP_Ocean_C"
LINE_TRUE = "PrimaryActorTick=(TickGroup=TG_DuringPhysics,bCanEverTick=True)"
OCEAN_BODYSIZE = (1000000.0, 1000000.0, 100000.0)


def log(m):
    unreal.log(f"[TickBake] {m}")


def die(m):
    unreal.log_error(f"[TickBake] FATAL {m}")
    raise RuntimeError(m)


if MAP == REAL and not APPLY:
    die("refusing to touch the real L_SN2World without SN2_TICK_BAKE_APPLY=1")

eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
eal = unreal.EditorAssetLibrary
cls = unreal.load_class(None, OC_CLASS)
cdo = unreal.get_default_object(cls)


def oceans():
    return [a for a in eas.get_all_level_actors() if a.get_class().get_name() == "BP_Ocean_C"]


def t3d(actor):
    eas.set_selected_level_actors([actor])
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT COPY")
    return subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")


def set_clip(txt):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"], input=txt.encode("utf-8"), capture_output=True, timeout=60)
    if r.returncode != 0:
        die(f"Set-Clipboard failed {r.stderr[:200]!r}")


def tick_line(actor):
    m = re.search(r"PrimaryActorTick=\([^)]*\)", t3d(actor))
    return m.group(0) if m else None


def cdo_group():
    return str(cdo.get_editor_property("primary_actor_tick").get_editor_property("tick_group")).split(".")[-1].split(":")[0]


def with_line(txt):
    """T3D text with the actor's PrimaryActorTick line replaced by LINE_TRUE (inserted before RootComponent= when the actor has none)."""
    if "PrimaryActorTick=(" in txt:
        return re.subn(r"PrimaryActorTick=\([^)]*\)", LINE_TRUE, txt, count=1)
    lines = txt.split(NL)
    for i, ln in enumerate(lines):
        if ln.strip().startswith("RootComponent="):
            lines.insert(i, "         " + LINE_TRUE)
            return NL.join(lines), 1
    return txt, 0


def fix_collision(oc):
    for comp in [c for c in oc.get_components_by_class(unreal.ActorComponent) if c.get_class().get_name() == "WaterBodyOceanComponent"]:
        for prop in ("CollisionBoxes", "CollisionHullSets"):
            unreal.SN2GraphLibrary.clear_object_array(comp, prop)
        unreal.SN2GraphLibrary.notify_property_changed(comp, "CollisionExtents")


def reload_map():
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
        die("could not load " + MAP)


# ---- 0. map to work on
if not eal.does_asset_exist(MAP):
    die(f"{MAP} missing; for the throwaway map run sn2world_ocean_tick_testmap.py first (duplicate_asset of L_SN2World crashed the editor: old world not GC'd)")
reload_map()
ocs = oceans()
if len(ocs) != 1:
    die(f"{len(ocs)} oceans in {MAP} (want 1)")
oc = ocs[0]
log(f"before: {oc.get_name()} T3D {tick_line(oc)}; CDO tick group {cdo_group()}")
if tick_line(oc) is None:
    log("instance already equals the CDO in memory; the file may still lack the explicit values (they come back false after a load): continuing anyway")

# ---- 1. flip the CDO in memory to the default-constructed struct (false / PrePhysics). Instances equal to the old CDO would follow, ours does not
orig_group = cdo_group()
cdo.set_editor_property("primary_actor_tick", unreal.ActorTickFunction())
log(f"CDO flipped in memory: tick group {cdo_group()}")
try:
    # ---- 2. rebuild the ocean from its T3D with the real tick values (differs from the flipped CDO, so it is stored explicitly)
    txt = t3d(oc)
    new, n = with_line(txt)
    if n != 1:
        die("no anchor for the PrimaryActorTick line in the ocean T3D")
    loc = oc.get_actor_location()
    set_clip(new)
    eas.destroy_actor(oc)
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT PASTE")
    ocs = oceans()
    if len(ocs) != 1:
        die(f"after paste {len(ocs)} oceans (want 1)")
    oc = ocs[0]
    oc.set_actor_location(loc, False, True)
    oc.set_editor_property("BodySize", unreal.Vector(*OCEAN_BODYSIZE))   # the paste re-ran the construction script with BodySize 0 (sn2world_map.py 4c0)
    fix_collision(oc)                                                      # sn2world_map.py 4c
    log(f"rebuilt: {oc.get_name()} T3D {tick_line(oc)} (explicit true/During expected while the CDO is flipped)")
    # ---- 3. save the LEVEL ONLY
    saved = les.save_current_level()
    log(f"save_current_level -> {saved}")
    if not saved:
        die("save failed")
finally:
    # ---- 4. restore the CDO (take the struct from a keeper instance that holds the real values explicitly; destroyed again, never saved)
    keeper_txt = None
    try:
        k = eas.spawn_actor_from_class(cls, unreal.Vector(0, 0, 0))
        kt, kn = with_line(t3d(k))
        eas.destroy_actor(k)
        if kn == 1:
            set_clip(kt)
            unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT PASTE")
            keeper = oceans()[-1]
            cdo.set_editor_property("primary_actor_tick", keeper.get_editor_property("primary_actor_tick"))
            eas.destroy_actor(keeper)
    except Exception as ex:
        log(f"CDO restore FAILED ({ex}); restart the editor before doing anything else")
    log(f"CDO restored in memory: tick group {cdo_group()} (was {orig_group})")

# ---- 5. reload from disk and check
reload_map()
oc = oceans()[0]
line = tick_line(oc)
log(f"RELOADED {oc.get_name()}: T3D {line} -> {'PASSED (loads equal to the CDO: true/During)' if line is None else 'FAILED (still differs from the CDO)'}")
if line is not None:
    die("reloaded ocean still differs from the CDO tick values (bCanEverTick false); do NOT cook")
dirty = [str(p.get_name()) for p in unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages()]
log(f"dirty content packages (must not contain BP_Ocean): {dirty}")
unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
