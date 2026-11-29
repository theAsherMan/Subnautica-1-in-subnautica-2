"""Runs INSIDE the Unreal editor. Placement probe for SN2 resource Blueprints in /Game/Mods/SN2EmptyWorld/L_SN2World (research/features/resources.md "Resources / flora",
investigation 2026-11-26). Everything it adds is tagged "SN1ResProbe" and removed again at the end (mode "clean"); the map is saved only in the
modes that say so.

Modes (first line of <Workspace>/sn1res_mode.txt, default "spawn"; ue_run.py does not forward arguments):
  spawn  : load L_SN2World, delete old probe actors, spawn one actor of every CANDIDATES class (a row at y = 30000 + i*500, x = 0, z = 500), read back
           class, mesh, scale, collision, data-asset links, bounds; save the level.      (editor session 1)
  check  : load L_SN2World from disk again, list probe actors and read the same values (proves they survive save + reload).
  break  : after "check": call UWEBreakableStatics.BreakBreakableNoAbility on every probe node in the EDITOR world and report which new actors appear
           (drop items) - not saved.
  clean  : delete every actor tagged SN1ResProbe and save the level; verifies none is left.
Output: <Workspace>/reports/sn1res/place_probe_<mode>.txt, lines also logged with prefix [SN1Res].
Run:  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn1res_place_probe.py
"""
import os
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
TAG = "SN1ResProbe"
CANDIDATES = [
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Titanium.BP_ResourceNode_Titanium_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Copper.BP_ResourceNode_Copper_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Lead.BP_ResourceNode_Lead_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Gold.BP_ResourceNode_Gold_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Silver.BP_ResourceNode_Silver_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Salt.BP_ResourceNode_Salt_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Quartz.BP_ResourceNode_Quartz_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Sulfur.BP_ResourceNode_Sulfur_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Celestine.BP_ResourceNode_Celestine_C",
    "/Game/Blueprints/World/ResourceNode/BP_ResourceNode_Shell.BP_ResourceNode_Shell_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Titanium.BP_ResourceDeposit_Titanium_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Copper.BP_ResourceDeposit_Copper_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Lead.BP_ResourceDeposit_Lead_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Gold.BP_ResourceDeposit_Gold_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Silver.BP_ResourceDeposit_Silver_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Salt.BP_ResourceDeposit_Salt_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Quartz.BP_ResourceDeposit_Quartz_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Lithium.BP_ResourceDeposit_Lithium_C",
    "/Game/Blueprints/World/ResourceDeposits/BP_ResourceDeposit_Sulfur.BP_ResourceDeposit_Sulfur_C",
    "/Game/Blueprints/Items/Resources/BP_WorldPopSpawnedTitanium.BP_WorldPopSpawnedTitanium_C",
    "/Game/Blueprints/Items/Resources/BP_WorldPopSpawnedCopper.BP_WorldPopSpawnedCopper_C",
    "/Game/Blueprints/Items/Resources/BP_Quartz.BP_Quartz_C",
    "/Game/Blueprints/Items/Resources/BP_Salt.BP_Salt_C",
    "/Game/Blueprints/Items/Resources/BP_Titanium.BP_Titanium_C",
    "/Game/Blueprints/Items/Resources/BP_MetalSalvage.BP_MetalSalvage_C",
]


def _workspace():
    w = os.environ.get("SN2_WORKSPACE")
    if w:
        return w
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    with open(os.path.join(repo, "local.config"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("SN2_WORKSPACE="):
                return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("SN2_WORKSPACE not found")


WS = _workspace()
try:
    with open(os.path.join(WS, "sn1res_mode.txt"), encoding="utf-8") as f:
        MODE = f.readline().strip() or "spawn"
except OSError:
    MODE = "spawn"
OUTDIR = os.path.join(WS, "reports", "sn1res")
os.makedirs(OUTDIR, exist_ok=True)
OUT = open(os.path.join(OUTDIR, f"place_probe_{MODE}.txt"), "w", encoding="utf-8")


def log(m):
    OUT.write(m + "\n")
    OUT.flush()
    unreal.log(f"[SN1Res] {m}")


eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def probes():
    return [a for a in eas.get_all_level_actors() if TAG in [str(t) for t in a.tags]]


def describe(a):
    s = f"{a.get_class().get_name()} label={a.get_actor_label()} loc={a.get_actor_location()} rot={a.get_actor_rotation()} scale={a.get_actor_scale3d()}"
    try:
        o, e = a.get_actor_bounds(False)
        s += f" bounds_extent=({e.x:.0f},{e.y:.0f},{e.z:.0f})"
    except Exception as ex:  # noqa
        s += f" bounds ERR {ex}"
    log("  " + s)
    for c in a.get_components_by_class(unreal.ActorComponent):
        cs = f"     comp {c.get_name()}: {c.get_class().get_name()}"
        if isinstance(c, unreal.StaticMeshComponent):
            sm = c.get_editor_property("static_mesh")
            cs += f" mesh={sm.get_path_name() if sm else None} collision_profile={c.get_collision_profile_name()} mobility={c.get_editor_property('mobility')}"
        try:
            aud = c.get_editor_property("asset_user_data")
            for u in aud:
                try:
                    das = u.get_editor_property("data_assets")
                    cs += f" data_assets={[d.get_path_name() for d in das]}"
                except Exception as ex:  # noqa
                    cs += f" data_assets ERR({u.get_class().get_name()}: {ex})"
        except Exception:  # noqa
            pass
        log(cs)


def load():
    if MODE != "spawn":
        # load a small other map first so L_SN2World is really re-read from disk
        unreal.EditorLoadingAndSavingUtils.load_map("/Game/Maps/GameplayZoos/L_GameplayZoo_SupplyCrates")
    if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
        raise RuntimeError("load_map failed")
    log(f"loaded {MAP}: {len(eas.get_all_level_actors())} actors, {len(probes())} probe actors")


log(f"MODE {MODE}")
load()

if MODE == "spawn":
    for a in probes():
        eas.destroy_actor(a)
    n0 = len(eas.get_all_level_actors())
    for i, path in enumerate(CANDIDATES):
        cls = unreal.load_class(None, path)
        if cls is None:
            log(f"{path}: CLASS LOAD FAILED")
            continue
        a = eas.spawn_actor_from_class(cls, unreal.Vector(0.0, 30000.0 + i * 500.0, 500.0), unreal.Rotator(0, 0, 0))
        if a is None:
            log(f"{path}: SPAWN FAILED")
            continue
        a.tags = [TAG]
        a.set_actor_label(f"SN1ResProbe_{i}_{path.rsplit('.', 1)[1]}")
        a.set_folder_path("SN1ResProbe")
        describe(a)
    log(f"actors {n0} -> {len(eas.get_all_level_actors())}")
    ok = unreal.EditorLoadingAndSavingUtils.save_current_level()
    log(f"save_current_level -> {ok}")
elif MODE == "check":
    for a in probes():
        describe(a)
elif MODE == "break":
    before = set(a.get_name() for a in eas.get_all_level_actors())
    inst = probes()
    for a in inst:
        nm = a.get_class().get_name()
        if "ResourceNode" not in nm:
            continue
        try:
            r = unreal.UWEBreakableStatics.break_breakable_no_ability(inst[0], a)
            log(f"BreakBreakableNoAbility({nm}) -> {r}")
        except Exception as ex:  # noqa
            log(f"BreakBreakableNoAbility({nm}) ERR {ex}")
            break
    after = [a for a in eas.get_all_level_actors() if a.get_name() not in before]
    log(f"new actors after break: {len(after)}")
    for a in after[:40]:
        log(f"   new {a.get_class().get_name()} at {a.get_actor_location()}")
    log("not saved (break mode)")
elif MODE == "clean":
    for a in probes():
        eas.destroy_actor(a)
    ok = unreal.EditorLoadingAndSavingUtils.save_current_level()
    log(f"save_current_level -> {ok}; probe actors left: {len(probes())}; total actors {len(eas.get_all_level_actors())}")
log("DONE")
OUT.close()
