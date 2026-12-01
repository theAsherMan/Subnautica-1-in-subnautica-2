"""Runs INSIDE the Unreal editor. Step 0 (spike) of research/terrain/streaming.md section 5: builds /Game/Mods/SN2EmptyWorld/L_SN2WorldWPTest as a
WORLD PARTITION level to test whether a mod-cooked WP map streams its tiles in the shipped game and whether the `_Generated_` cell packages land in
chunk 2 (SN2EmptyWorld.utoc).

Contents: everything sn2world_map.py puts into L_SN2World (pod, ocean, standalone water region, air volume, sky, managers, Shallows start; all marked
non-spatially loaded) + the 16 existing SM_c1_0_0_tile_<i>_<k> assets at their L_SN2World locations (bounding-box centre of the OBJ, same rule as
sn1terrain_import.py), spatially loaded, default runtime grid. Reuses sn2world_map.py by exec of its source with three asserted text patches
(map path, new_level partitioned=True, the tick-bake step skipped: the real L_SN2World bake is not part of the spike).
Does NOT touch L_SN2World. Afterwards lists the actor descs and the editor's private bytes.
Run:  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn2world_wp_spike.py     Output lines start with [WPSpike].
"""
import glob
import os
import re
import subprocess

import unreal

SET = "c1_0_0"
TILE_PREFIX = f"/Game/Mods/SN2EmptyWorld/SN1Terrain/SM_{SET}_tile_"
SPIKE_MAP = "/Game/Mods/SN2EmptyWorld/L_SN2WorldWPTest"


def slog(m):
    unreal.log(f"[WPSpike] {m}")


def _workspace():
    w = os.environ.get("SN2_WORKSPACE")
    if w:
        return w
    here = os.path.dirname(os.path.abspath(__file__))
    cfg = os.path.join(here, "..", "..", "..", "local.config")
    for line in open(cfg, encoding="utf-8"):
        if line.startswith("SN2_WORKSPACE="):
            return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("SN2_WORKSPACE not found")


def ram_mb(tag):
    """Private bytes of this editor process (MB)."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {os.getpid()}).PrivateMemorySize64"],
                             capture_output=True, timeout=60).stdout.decode().strip()
        mb = int(out) / 1048576.0
        slog(f"RAM {tag}: editor private bytes {mb:.0f} MB")
        return mb
    except Exception as ex:  # noqa: BLE001
        slog(f"RAM {tag}: unreadable ({ex})")
        return None


def place_tiles():
    """Called from inside the patched sn2world_map.py source, before its save step (globals: eas, les, log, die)."""
    ws = _workspace()
    n = 0
    for f in sorted(glob.glob(os.path.join(ws, "sn1_extract", SET, "tile_*_*.obj"))):
        m = re.match(r"tile_(\d+)_(\d+)\.obj$", os.path.basename(f))
        if not m:
            continue
        mn = [1e30] * 3
        mx = [-1e30] * 3
        with open(f, encoding="ascii") as fh:
            for line in fh:
                if line.startswith("v "):
                    p = line.split()
                    for i in range(3):
                        v = float(p[1 + i])
                        mn[i] = min(mn[i], v)
                        mx[i] = max(mx[i], v)
        c = [(mn[i] + mx[i]) / 2 for i in range(3)]
        name = f"SM_{SET}_tile_{m.group(1)}_{m.group(2)}"
        mesh = unreal.load_asset(f"{TILE_PREFIX}{m.group(1)}_{m.group(2)}")
        if mesh is None:
            die(f"tile asset {name} missing")
        actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(c[0], c[1], c[2]))
        actor.set_actor_label(name)
        actor.tags = [unreal.Name("SN1Terrain"), unreal.Name(f"SN1Terrain_{SET}")]
        actor.set_folder_path("SN1Terrain")
        actor.static_mesh_component.set_static_mesh(mesh)
        n += 1
    slog(f"placed {n} tile actors")
    t0 = [a for a in eas.get_all_level_actors() if a.actor_has_tag("SN1Terrain")][0]
    slog(f"  sample tile {t0.get_actor_label()}: is_spatially_loaded={t0.get_editor_property('is_spatially_loaded')} runtime_grid={t0.get_editor_property('runtime_grid')}")
    # every other actor: always loaded (non-spatial)
    ok = bad = 0
    for a in eas.get_all_level_actors():
        if a.actor_has_tag("SN1Terrain"):
            continue
        cn = a.get_class().get_name()
        if cn in ("WorldSettings", "WorldDataLayers", "WorldPartitionMiniMap"):
            continue
        try:
            a.set_editor_property("is_spatially_loaded", False)
            ok += 1
        except Exception as ex:  # noqa: BLE001
            bad += 1
            slog(f"  is_spatially_loaded=False FAILED on {cn} {a.get_name()}: {str(ex)[:120]}")
    slog(f"non-spatial actors set: {ok} ok, {bad} failed")
    ram_mb("before save")


# ---------- patch + run sn2world_map.py ----------
src_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sn2world_map.py")
code = open(src_path, encoding="utf-8").read()


def patch(old, new):
    global code
    if code.count(old) != 1:
        raise RuntimeError(f"patch anchor not unique/found ({code.count(old)}): {old[:70]!r}")
    code = code.replace(old, new)


patch('NEW_MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"', f'NEW_MAP = "{SPIKE_MAP}"')
patch("created = les.new_level(NEW_MAP, False)", "created = les.new_level(NEW_MAP, True)")
patch("# ---------- 6. save ----------", "place_tiles()\n# ---------- 6. save ----------")
patch("exec(open(_bake).read())", "slog('tick bake skipped (spike map)')")
exec(compile(code, src_path, "exec"), globals())

# ---------- after the base script: describe the saved partitioned world ----------
slog("--- WP report ---")
w = ues.get_editor_world()
slog(f"world {w.get_path_name()} partitioned={unreal.WorldPartitionBlueprintLibrary.__name__ if hasattr(unreal, 'WorldPartitionBlueprintLibrary') else 'NO LIBRARY'}")
lib = getattr(unreal, "WorldPartitionBlueprintLibrary", None)
if lib is not None:
    slog("library members: " + ", ".join(n for n in dir(lib) if not n.startswith("_")))
    try:
        descs = lib.get_actor_descs()
        slog(f"get_actor_descs -> {len(descs)} descs")
        for d in list(descs)[:40]:
            slog(f"  desc {d}")
    except Exception as ex:  # noqa: BLE001
        slog(f"get_actor_descs FAILED: {str(ex)[:300]}")
try:
    wp = w.get_world_partition() if hasattr(w, "get_world_partition") else None
    slog(f"world partition object: {wp}")
    if wp is not None:
        for p in ("runtime_hash",):
            try:
                rh = wp.get_editor_property(p)
                slog(f"  {p} = {rh.get_class().get_name() if rh else None}")
                if rh is not None:
                    for q in ("runtime_partitions",):
                        try:
                            slog(f"  {q} = {rh.get_editor_property(q)}")
                        except Exception as ex:  # noqa: BLE001
                            slog(f"  {q} unreadable: {str(ex)[:120]}")
            except Exception as ex:  # noqa: BLE001
                slog(f"  {p} unreadable: {str(ex)[:120]}")
except Exception as ex:  # noqa: BLE001
    slog(f"world partition probe failed: {str(ex)[:200]}")
ram_mb("after save + reload (all loaded)")
slog("RESULT spike map built; see lines above")
