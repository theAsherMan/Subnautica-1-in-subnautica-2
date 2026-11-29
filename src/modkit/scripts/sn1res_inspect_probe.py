"""Runs INSIDE the Unreal editor. READ-ONLY probe (nothing is saved): which SN2 resource Blueprints exist, what they are made of, and how the game's own
dev map places them (research/features/resources.md "Resources / flora", investigation 2026-11-26).

  A. For every Blueprint under /Game/Blueprints/World/ResourceNode, /ResourceDeposits and the *_Destructible / WorldPopSpawned BPs: parent class, the
     class-default values of the properties listed in PROPS, and the component list (CDO).
  B. Every UWEBreakableData / UWEResonatableData asset: Content[] (ResourceClass, NumResourcesToDrop, DropChance...), NumHitsToBreak.
  C. Opens /Game/Maps/L_Default_DevMap (read-only cooked map), counts actors whose class name contains "Resource", and writes the T3D text of the first
     actor of every class to <Workspace>/reports/sn1res/devmap_<class>.t3d (EDIT COPY of the selection).

Output: <Workspace>/reports/sn1res/inspect_probe.txt (and the t3d files); lines also logged with prefix [SN1Res].
Run:  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn1res_inspect_probe.py
"""
import os
import re
import subprocess
import unreal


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
OUTDIR = os.path.join(WS, "reports", "sn1res")
os.makedirs(OUTDIR, exist_ok=True)
OUT = open(os.path.join(OUTDIR, "inspect_probe.txt"), "w", encoding="utf-8")


def log(m):
    OUT.write(m + "\n")
    OUT.flush()
    unreal.log(f"[SN1Res] {m}")


ar = unreal.AssetRegistryHelpers.get_asset_registry()
eal = unreal.EditorAssetLibrary


def assets_under(path):
    return [str(a.package_name) + "." + str(a.asset_name) for a in ar.get_assets_by_path(path, recursive=True)]


# ---------------------------------------------------------------- A: blueprints
bp_paths = []
for d in ("/Game/Blueprints/World/ResourceNode", "/Game/Blueprints/World/ResourceDeposits"):
    bp_paths += assets_under(d)
for p in ("/Game/Blueprints/Items/Resources/BP_WorldPopSpawnedTitanium", "/Game/Blueprints/Items/Resources/BP_WorldPopSpawnedCopper",
          "/Game/Blueprints/Items/Resources/BP_WorldPopSpawnedResourceItem_BaseClass", "/Game/Blueprints/Items/Resources/BP_Titanium",
          "/Game/Blueprints/Items/Resources/BP_Copper", "/Game/Blueprints/Items/Resources/BP_Salt",
          "/Game/Blueprints/Items/Resources/Deprecated/BP_Diamond", "/Game/Blueprints/Items/Resources/Deprecated/BP_Tungsten",
          "/Game/Blueprints/Items/Resources/BP_Lithium", "/Game/Blueprints/Items/Resources/BP_Sulfur",
          "/Game/GameplayCueNotifies/ResourceNodes/Titanium/BP_ResourceNode_Titanium_Destructible",
          "/Game/GameplayCueNotifies/ResourceNodes/Titanium/BP_ResonateDeposit_Titanium_Destructible",
          "/Game/Prototyping/Resources/TitaniumNew/BP_ResourceNode_Titanium_New",
          "/Game/Blueprints/Destructibles/BP_DynamicResource_DestructibleParent",
          "/DynamicResources/Blueprints/BP_DynamicResourceParent"):
    bp_paths.append(p + "." + p.rsplit("/", 1)[1])
log(f"A: {len(bp_paths)} blueprint paths")
for op in bp_paths:
    pkg = op.split(".")[0]
    try:
        bp = unreal.load_asset(pkg)
    except Exception as e:  # noqa
        bp = None
    if bp is None:
        log(f"BP {op}: LOAD FAILED")
        continue
    cls = None
    try:
        cls = unreal.load_class(None, pkg + "." + pkg.rsplit("/", 1)[1] + "_C")
    except Exception as e:  # noqa
        pass
    parent = "?"
    try:
        parent = str(bp.get_editor_property("parent_class").get_path_name())
    except Exception as e:  # noqa
        parent = f"ERR {e}"
    line = f"BP {pkg.rsplit('/', 1)[1]} parent={parent}"
    log(line)
    if cls is None:
        log("   class load failed")
        continue
    try:
        cdo = unreal.get_default_object(cls)
    except Exception as e:  # noqa
        log(f"   CDO failed {e}")
        continue
    for prop in ("is_breaking_disabled", "resource_node_name", "scale_deviation_percentage", "asset_data", "static_mesh", "asset_user_data"):
        try:
            v = cdo.get_editor_property(prop)
            log(f"   {prop} = {v}")
        except Exception as e:  # noqa
            pass
    try:
        sds = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)
        handles = sds.k2_gather_subobject_data_for_blueprint(bp)
        for h in handles:
            d = unreal.SubobjectDataBlueprintFunctionLibrary.get_data(h)
            o = unreal.SubobjectDataBlueprintFunctionLibrary.get_associated_object(d) if hasattr(unreal.SubobjectDataBlueprintFunctionLibrary, "get_associated_object") else None
            extra = ""
            if isinstance(o, unreal.StaticMeshComponent):
                sm = o.get_editor_property("static_mesh")
                extra = f" mesh={sm.get_path_name() if sm else None} collision={o.get_editor_property('collision_profile_name')}"
            log(f"   comp {o.get_name() if o else h}: {o.get_class().get_name() if o else ''}{extra}")
    except Exception as e:  # noqa
        log(f"   components failed: {e}")

# ---------------------------------------------------------------- B: breakable / resonatable data
for d in ("/Game/Data/BreakableData", "/Game/Data/Resonatable", "/Game/Data/CrushableData"):
    for op in assets_under(d):
        pkg = op.split(".")[0]
        a = unreal.load_asset(pkg)
        if a is None:
            log(f"DA {op}: LOAD FAILED")
            continue
        s = f"DA {pkg.rsplit('/', 1)[1]} class={a.get_class().get_name()}"
        for prop in ("num_hits_to_break", "num_hits_to_break_with_tool", "resource_node_name", "resonate_range", "break_cue_tag", "hit_cue_tag"):
            try:
                s += f" {prop}={a.get_editor_property(prop)}"
            except Exception as e:  # noqa
                pass
        log(s)
        try:
            for c in a.get_editor_property("content"):
                log(f"    content: class={c.get_editor_property('resource_class')} n={c.get_editor_property('num_resources_to_drop')} "
                    f"chance={c.get_editor_property('drop_chance')} impulse={c.get_editor_property('spawn_impulse')} "
                    f"autopickup={c.get_editor_property('auto_pickup')}")
        except Exception as e:  # noqa
            log(f"    content read failed: {e}")

# ---------------------------------------------------------------- C: dev map
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
MAP = "/Game/Maps/L_Default_DevMap"
if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
    log(f"C: load_map {MAP} FAILED")
else:
    acts = eas.get_all_level_actors()
    log(f"C: {MAP}: {len(acts)} actors")
    counts = {}
    first = {}
    for a in acts:
        n = a.get_class().get_name()
        if "Resource" in n or "WorldPop" in n or "Deposit" in n or "Breakable" in n:
            counts[n] = counts.get(n, 0) + 1
            first.setdefault(n, a)
    for n, c in sorted(counts.items()):
        log(f"   {n}: {c}")
    for n, a in first.items():
        try:
            eas.set_selected_level_actors([a])
            unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT COPY")
            txt = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
            with open(os.path.join(OUTDIR, f"devmap_{n}.t3d"), "w", encoding="utf-8") as f:
                f.write(txt)
            log(f"   wrote devmap_{n}.t3d ({len(txt)} chars) loc={a.get_actor_location()}")
        except Exception as e:  # noqa
            log(f"   t3d failed for {n}: {e}")
log("DONE")
OUT.close()
