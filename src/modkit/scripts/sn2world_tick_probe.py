"""Runs INSIDE the Unreal editor (Python). READ-ONLY diagnostic (investigator-caustics-tick, 2026-11-28): why does the saved BP_Ocean_C instance of
/Game/Mods/SN2EmptyWorld/L_SN2World carry PrimaryActorTick bCanEverTick=False? See research/features/caustics.md.
Run:  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn2world_tick_probe.py     Output lines start with [TickProbe].
Env SN2_TICKPROBE_PART = "A" (map soundness + ocean state), "B" (CDO / native-class tick values in a throwaway blank map), default "AB".
Never saves anything.
"""
import os
import re
import subprocess
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
PART = os.environ.get("SN2_TICKPROBE_PART", "AB")


def log(m):
    unreal.log(f"[TickProbe] {m}")


eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)


def t3d(actor):
    eas.set_selected_level_actors([actor])
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT COPY")
    return subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")


def tick_line(actor):
    m = re.search(r"PrimaryActorTick=\([^)]*\)", t3d(actor))
    return m.group(0) if m else None


def tick_struct(obj):
    try:
        s = obj.get_editor_property("primary_actor_tick")
    except Exception as ex:
        return f"unreadable {ex}"
    out = {}
    for f in ("start_with_tick_enabled", "tick_group", "end_tick_group", "tick_interval", "tick_even_when_paused", "allow_tick_on_dedicated_server"):
        try:
            out[f] = str(s.get_editor_property(f))
        except Exception as ex:
            out[f] = "ERR"
    return out


def cls_name(a):
    return a.get_class().get_name()


def by_class(name):
    return [a for a in eas.get_all_level_actors() if cls_name(a) == name]


if "A" in PART:
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    ok = unreal.EditorLoadingAndSavingUtils.load_map(MAP)
    log(f"load_map({MAP}) -> {ok}")
    counts = {}
    for a in eas.get_all_level_actors():
        counts[cls_name(a)] = counts.get(cls_name(a), 0) + 1
    log(f"actors {sum(counts.values())}: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])[:25]))
    sn1 = [a for a in eas.get_all_level_actors() if "SN1Terrain" in [str(t) for t in a.tags]]
    log(f"SN1Terrain-tagged actors: {len(sn1)}")
    for n in ("BP_Ocean_C", "BP_UWEOceanBiomeRegionActor_C", "BP_BoxVolume_C", "BP_StaticLifepod_Surface_C", "WaterZone", "BP_UWESky_C"):
        log(f"count {n} = {len(by_class(n))}")
    ocs = by_class("BP_Ocean_C")
    if len(ocs) == 1:
        oc = ocs[0]
        l = oc.get_actor_location()
        log(f"ocean {oc.get_name()} loc ({l.x:.0f},{l.y:.0f},{l.z:.0f}) BodySize {oc.get_editor_property('BodySize')}")
        for cac in oc.get_components_by_class(unreal.ChildActorComponent):
            log(f"  CAC {cac.get_name()} relLoc {cac.relative_location} relScale {cac.relative_scale3d} child_actor_class {cac.get_editor_property('child_actor_class')}")
        log(f"  tick: is_actor_tick_enabled={oc.is_actor_tick_enabled()} struct={tick_struct(oc)} T3D {tick_line(oc)}")
    regs = by_class("BP_UWEOceanBiomeRegionActor_C")
    for r in regs[:50]:
        pass
    alone = [r for r in regs if "SS_" not in r.get_actor_label() and r.get_actor_scale3d().x > 100000]
    for r in alone:
        l, s = r.get_actor_location(), r.get_actor_scale3d()
        log(f"big region {r.get_name()} loc ({l.x:.0f},{l.y:.0f},{l.z:.0f}) scale ({s.x:.0f},{s.y:.0f},{s.z:.0f})")
    for a in by_class("BP_BoxVolume_C"):
        l, s = a.get_actor_location(), a.get_actor_scale3d()
        log(f"box volume {a.get_actor_label()} loc ({l.x:.0f},{l.y:.0f},{l.z:.0f}) scale ({s.x:.0f},{s.y:.0f},{s.z:.0f})")

if "B" in PART:
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    ocean_cls = unreal.load_class(None, "/Game/Blueprints/World/Water/BP_Ocean.BP_Ocean_C")
    log(f"BP_Ocean_C class -> {ocean_cls}")
    nat_cls = None
    for nm in ("UWEWaterBodyOcean", "WaterBodyOcean"):
        nat_cls = getattr(unreal, nm, None)
        log(f"unreal.{nm} -> {nat_cls}")
        if nat_cls:
            break
    for tag, cls in (("BP_Ocean_C", ocean_cls), ("native", nat_cls), ("StaticMeshActor", unreal.StaticMeshActor)):
        if cls is None:
            continue
        cdo = unreal.get_default_object(cls)
        log(f"[{tag}] CDO tick: is_actor_tick_enabled={cdo.is_actor_tick_enabled()} struct={tick_struct(cdo)}")
        a = eas.spawn_actor_from_class(cls, unreal.Vector(0, 0, 0))
        if a is None:
            log(f"[{tag}] spawn failed")
            continue
        log(f"[{tag}] instance tick: is_actor_tick_enabled={a.is_actor_tick_enabled()} struct={tick_struct(a)} T3D {tick_line(a)}")
        eas.destroy_actor(a)
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
log("done (nothing saved)")
