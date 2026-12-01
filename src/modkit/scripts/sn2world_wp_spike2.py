"""Runs INSIDE the Unreal editor. Spike 2 (research/terrain/streaming.md): read-only probe of how to reach the World Partition runtime hash of
/Game/Mods/SN2EmptyWorld/L_SN2WorldWPTest from Python (grid cell size / loading range). Saves nothing. Output lines start with [WPSpike2].
Run:  python -I src/modkit/tools/ue_run.py --wait 600 src/modkit/scripts/sn2world_wp_spike2.py
"""
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2WorldWPTest"


def L(m):
    unreal.log(f"[WPSpike2] {m}")


les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(MAP)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
w = ues.get_editor_world()
L(f"world {w.get_path_name()}")
ws = w.get_world_settings()
L(f"world settings {ws.get_class().get_name()}")
for n in ("world_partition", "partition", "world_partition_runtime_hash", "default_runtime_hash"):
    try:
        L(f"ws.{n} = {ws.get_editor_property(n)}")
    except Exception as ex:  # noqa: BLE001
        L(f"ws.{n} unreadable: {str(ex)[:100]}")
for n in ("get_world_partition", "get_world_partition_runtime_cell_data"):
    L(f"world.{n}: {hasattr(w, n)}")
L("world members with 'partition': " + ", ".join(m for m in dir(w) if "partition" in m.lower()))
L("settings members with 'partition': " + ", ".join(m for m in dir(ws) if "partition" in m.lower()))
for cn in ("WorldPartition", "WorldPartitionRuntimeHashSet", "WorldPartitionRuntimeSpatialHash", "RuntimePartitionLHGrid"):
    c = getattr(unreal, cn, None)
    L(f"unreal.{cn}: {c is not None}" + (": " + ", ".join(m for m in dir(c) if not m.startswith('_'))[:600] if c is not None else ""))
try:
    objs = unreal.find_object(w, "WorldPartition")
    L(f"find_object(world,'WorldPartition') -> {objs}")
except Exception as ex:  # noqa: BLE001
    L(f"find_object failed: {str(ex)[:150]}")
L("done")
