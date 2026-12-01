"""Runs INSIDE the Unreal editor (Python). Helpers for the terrain scripts on the World Partition map L_SN2World
(research/terrain/streaming.md "Conversion of L_SN2World", plan step 4).

On a WP map the editor loads only the non-spatial actors when the map is opened (VERIFIED 2026-12-01: 333 loaded actors, 0 tiles, 573 descs, 240 tile descs),
so `EditorActorSubsystem.get_all_level_actors()` never sees the tiles. A set's tiles are found from the actor descs by label (`SM_<set>_tile_<i>_<k>`,
class StaticMeshActor; descs carry guid, label, native_class, bounds but no tags), loaded with `WorldPartitionBlueprintLibrary.load_actors(guids)`
(synchronous) and unloaded with `unload_actors(guids)` (the actors must be saved first). The editor then holds at most one set.
"""
import re
import unreal

LIB = unreal.WorldPartitionBlueprintLibrary
_RE = re.compile(r"^SM_(.+)_tile_(\d+)_(\d+)$")


def tile_descs(set_name=None):
    """{set name: [ActorDesc]} of every terrain tile actor desc of the open map (or only of set_name)."""
    out = {}
    for d in LIB.get_actor_descs():
        if "StaticMeshActor" not in str(d.native_class):
            continue
        m = _RE.match(str(d.label))
        if m and (set_name is None or m.group(1) == set_name):
            out.setdefault(m.group(1), []).append(d)
    return out


def load_set(set_name):
    """Load the tile actors of one set into the editor; returns the number of descs."""
    descs = tile_descs(set_name).get(set_name, [])
    if descs:
        LIB.load_actors([d.guid for d in descs])
    return len(descs)


def unload_set(set_name):
    """Unload the tile actors of one set (they must be saved); returns the number of descs."""
    descs = tile_descs(set_name).get(set_name, [])
    if descs:
        LIB.unload_actors([d.guid for d in descs])
    unreal.SystemLibrary.collect_garbage()
    return len(descs)


def loaded_tiles(eas, set_name=None):
    """Loaded tile actors (all sets, or one)."""
    pre = f"SM_{set_name}_tile_" if set_name else None
    out = []
    for a in eas.get_all_level_actors():
        lab = a.get_actor_label()
        if a.get_class().get_name() == "StaticMeshActor" and _RE.match(lab) and (pre is None or lab.startswith(pre)):
            out.append(a)
    return out
