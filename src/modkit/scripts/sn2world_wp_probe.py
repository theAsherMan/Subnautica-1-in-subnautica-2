"""Probe the converted World Partition L_SN2World: counts of actor descs by class, WP object, runtime hash, partitions.
Run: python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn2world_wp_probe.py   (editor open, inside a heavy action)
"""
import collections
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
if "L_SN2World" not in unreal.EditorLevelLibrary.get_editor_world().get_path_name():
    les.load_level(MAP)
w = unreal.EditorLevelLibrary.get_editor_world()
print("WORLD", w.get_path_name())
lib = unreal.WorldPartitionBlueprintLibrary
print("LIB", [n for n in dir(lib) if not n.startswith("_")])
descs = list(lib.get_actor_descs())
print("DESCS", len(descs))
if descs:
    d = descs[0]
    print("DESC0 type", type(d).__name__, [n for n in dir(d) if not n.startswith("_")][:60])
    print("DESC0", d)
cnt = collections.Counter()
for d in descs:
    try:
        cnt[str(d.get_editor_property("native_class")) if False else str(getattr(d, "native_class", "?"))] += 1
    except Exception as ex:  # noqa: BLE001
        cnt["ERR " + str(ex)[:60]] += 1
for k, v in cnt.most_common(20):
    print("  CLASS", v, k)
ws = w.get_world_settings()
wp = ws.get_editor_property("world_partition")
print("WP", wp)
if wp is not None:
    print("WP props", [n for n in dir(wp) if not n.startswith("_")][:80])
    for p in ("runtime_hash", "editor_hash"):
        try:
            rh = wp.get_editor_property(p)
            print(" ", p, rh, rh.get_class().get_name() if rh else None)
            if rh is not None:
                print("   members", [n for n in dir(rh) if not n.startswith("_")][:80])
                for q in ("runtime_partitions", "runtime_partition_descs"):
                    try:
                        print("   ", q, rh.get_editor_property(q))
                    except Exception as ex:  # noqa: BLE001
                        print("   ", q, "unreadable", str(ex)[:150])
        except Exception as ex:  # noqa: BLE001
            print(" ", p, "unreadable", str(ex)[:150])
