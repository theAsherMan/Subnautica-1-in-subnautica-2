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


def mem(stage):
    """Log this editor process's private bytes and working set (ctypes GetProcessMemoryInfo) as '[SN1Mem] <stage> private=<MB> ws=<MB>'; returns private MB.
    Diagnostic for the per-cell editor growth (research/terrain/import_biome_batches.md batch 4)."""
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t), ("PrivateUsage", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = wintypes.HANDLE
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    c = PMC()
    c.cb = ctypes.sizeof(PMC)
    if not psapi.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb):
        unreal.log_warning(f"[SN1Mem] {stage}: GetProcessMemoryInfo failed")
        return -1
    priv, ws = c.PrivateUsage / 1048576.0, c.WorkingSetSize / 1048576.0
    unreal.log(f"[SN1Mem] {stage} private={priv:.0f} ws={ws:.0f}")
    return priv
