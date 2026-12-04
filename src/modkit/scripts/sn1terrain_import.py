"""Runs INSIDE the Unreal editor (Python). Imports the extracted Subnautica 1 terrain tiles (OBJ, UE axes, cm, absolute) into the SN2 replacement
map /Game/Mods/SN2EmptyWorld/L_SN2World as cooked static meshes with collision.

  * input   : <Workspace>/sn1_extract/spot1/tile_<i>_<k>.obj  (SN1_TILE_DIR env var overrides the folder; SN2_WORKSPACE env var gives <Workspace>)
  * assets  : /Game/Mods/SN2EmptyWorld/SN1Terrain/SM_spot1_tile_<i>_<k>   (vertices recentred on the tile bounds centre; Nanite on; complex-as-simple collision)
  * actors  : one StaticMeshActor per tile in L_SN2World, tag "SN1Terrain", outliner folder "SN1Terrain", located at the tile bounds centre
  * normals : recomputed (angle + area weighted, smooth); UVs: planar world-space (X,Y)/100 cm
  * material: one SN2 material for every tile (MATERIAL below; research/terrain/legacy_lua.md §3)
  * the OBJ winding is used AS IS (VERIFIED seabed normals +Z under UE's convention, see the self-check; do not flip)
Sets: the set name (spot1 | origin) is read from <Workspace>/sn1_import_set.txt (first line; default spot1). Input dir sn1_extract/<set>, assets
SM_<set>_tile_*, actors tagged "SN1Terrain" (common) + "SN1Terrain_<set>". The origin set also logs pod / Tadpole clearance traces.
World Partition map (2026-12-01): tiles are spatially loaded actors on the default grid; the set is found / loaded / unloaded via actor descs (sn1terrain_wp.py);
new meshes get has_navigation_data=False. Idempotent per set: deletes only the actors of the set being imported and overwrites its assets. Safe to re-run. MUST be re-run (for every set)
after a rebuild of L_SN2World (sn2world_map.py creates a fresh level without these actors).
Self-check at the end: reload the level from disk, assert 16 tagged actors at the expected locations, assert collision complex-as-simple, line trace
straight down from spot + 3 m.
Run:  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn1terrain_import.py        Output lines start with [SN1Terrain].
"""
import glob
import json
import math
import os
import re
import time
import unreal
import sys

try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
except NameError:
    pass
import importlib
import sn1terrain_udata as U  # noqa: E402
import sn1terrain_wp as W  # noqa: E402
importlib.reload(U)
importlib.reload(W)  # the editor keeps imported modules between runs

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
ASSET_DIR = "/Game/Mods/SN2EmptyWorld/SN1Terrain"
TAG = "SN1Terrain"                              # common tag on every set's actors (kept for older code)
FOLDER = "SN1Terrain"
# Per-set data. The set name comes from <Workspace>/sn1_import_set.txt (first line), else env SN1_SET, else "spot1"
# (ue_run.py does not forward environment variables to the editor, hence the file).
SETS = {
    "spot1": {"spot": (21045.0, -124547.0, -26733.0)},     # SN1 spot centre in UE cm (map offset 0,0,0)
    # origin cube: viewpoint Unity (40,-18,-10) -> UE (-1000, 4000, -1800); seabed 9.125 m below -> z -2712.5
    "origin": {"spot": (-1000.0, 4000.0, -2712.0)},
}
POD = (0.0, 0.0, 100.0)               # BP_StaticLifepod_Surface_C location (cm)
TADPOLE = (-731.0, -951.0, -300.0)    # Tadpole spawn point (cm)
MATERIAL = "/Game/Art/Environment/Biome/CoralGarden/Rocks/Material/MI_CG_RockSmooth_01a_Triplanar"
UV_CM = 100.0

def _workspace():
    """SN2_WORKSPACE from the environment, else from <RepoDir>/local.config (git-ignored)."""
    w = os.environ.get("SN2_WORKSPACE")
    if w:
        return w
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    with open(os.path.join(repo, "local.config"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("SN2_WORKSPACE="):
                return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("SN2_WORKSPACE not set and not in local.config")


WORKSPACE = _workspace()


def _set_name():
    f = os.path.join(WORKSPACE, "sn1_import_set.txt")
    if os.path.isfile(f):
        with open(f, encoding="utf-8") as fh:
            n = fh.readline().strip()
            if n:
                return n
    return os.environ.get("SN1_SET", "spot1")


SET = _set_name()
SET_TAG = f"SN1Terrain_{SET}"
PREFIX = f"SM_{SET}_tile_"
TILE_DIR = os.environ.get("SN1_TILE_DIR", os.path.join(WORKSPACE, "sn1_extract", SET))


def _spot_for(set_name):
    """Known sets: table above. Grid cells (src/tools/sn1_areas.json): the extractor's own open-water point (summary.json
    selfcheck.water_point_unity, x/z) at its ray-hit height (water_ray_hit_y), so the normal check and the trace start in open water above
    the seabed and hit this cell's own surface (a cube centre is often buried in rock). Fallback: the cube centre at spot_ray_hit_y."""
    if set_name in SETS:
        return SETS[set_name]["spot"]
    sj = os.path.join(TILE_DIR, "summary.json")
    if not os.path.isfile(sj):
        raise RuntimeError(f"unknown set {set_name!r} and no {sj}")
    with open(sj, encoding="utf-8") as fh:
        sm = json.load(fh)
    lo, hi = sm["cube_unity_min"], sm["cube_unity_max"]
    cx, cy, cz = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2
    sc = sm.get("selfcheck") or {}
    wp, wh = sc.get("water_point_unity"), sc.get("water_ray_hit_y")
    if wp is not None and wh is not None and not sc.get("water_voxel_inside_solid"):
        # open-water voxel inside the cube with seabed below it: the cube centre itself is often buried in rock (no ray hit)
        return (100.0 * wp[2], 100.0 * wp[0], 100.0 * wh)
    hit = sc.get("spot_ray_hit_y")
    return (100.0 * cz, 100.0 * cx, 100.0 * (hit if hit is not None else cy))   # unity (x,y,z) -> UE (100z, 100x, 100y)


SPOT = _spot_for(SET)
W.mem("start")

T0 = time.time()
eal = unreal.EditorAssetLibrary
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)


def log(m):
    unreal.log(f"[SN1Terrain] {m}")


def die(m):
    unreal.log_error(f"[SN1Terrain] STOP: {m}")
    raise RuntimeError(m)


def setp(obj, name, value):
    try:
        obj.set_editor_property(name, value)
        return True
    except Exception as e:  # noqa: BLE001
        unreal.log_warning(f"[SN1Terrain] set {type(obj).__name__}.{name} failed: {e}")
        return False


def setq(obj, name, value):
    """set_editor_property without Pre/PostEditChange (no StaticMesh rebuild). Fails loudly: a silent miss would ship a wrong tile."""
    obj.set_editor_property(name, value, unreal.PropertyAccessChangeNotifyMode.NEVER)


def parse_obj(path):
    """stdlib-only OBJ parse -> (verts [(x,y,z)], tris [(a,b,c)] 0-based, material-group counts)"""
    verts, tris, groups, cur = [], [], {}, None
    with open(path, encoding="ascii") as fh:
        for line in fh:
            if line.startswith("v "):
                p = line.split()
                verts.append((float(p[1]), float(p[2]), float(p[3])))
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) - 1 for t in line.split()[1:]]
                for j in range(1, len(idx) - 1):
                    tris.append((idx[0], idx[j], idx[j + 1]))
                    groups[cur] = groups.get(cur, 0) + 1
            elif line.startswith("usemtl"):
                cur = line.split()[1]
    return verts, tris, groups


def tile_files():
    out = []
    for f in glob.glob(os.path.join(TILE_DIR, "tile_*_*.obj")):
        m = re.match(r"tile_(\d+)_(\d+)\.obj$", os.path.basename(f))
        if m:
            out.append((int(m.group(1)), int(m.group(2)), f))
    return sorted(out)


def first(res):
    return res[0] if isinstance(res, tuple) else res


# ---------- 0. level ----------
files = tile_files()
EXPECTED_TILES = len(files)
if EXPECTED_TILES < 1:
    die(f"no tile OBJs in {TILE_DIR}")
log(f"set {SET}: {EXPECTED_TILES} tiles from {TILE_DIR}, tag {SET_TAG}, asset prefix {PREFIX}")
ok = unreal.EditorLoadingAndSavingUtils.load_map(MAP)
log(f"load_map({MAP}) -> {ok}")
W.mem("after load_map")
if not ok:
    die("could not load L_SN2World")
def _in_set(a):
    """Actor belongs to THIS set: own tag, or (spot1 actors imported before per-set tags) label prefix. Other sets' actors are never touched."""
    return a.actor_has_tag(SET_TAG) or a.get_actor_label().startswith(PREFIX)


# L_SN2World is a World Partition map (research/terrain/streaming.md "Conversion of L_SN2World"): opening it loads no tile. Replacing a set:
# load only THAT set's old actors from the actor descs, delete them; the new ones are saved and unloaded again below, so the editor holds one set at most.
by_set = {k: len(v) for k, v in W.tile_descs().items()}
log(f"descs before: {sum(by_set.values())} tile descs in {len(by_set)} sets; set {SET} has {by_set.get(SET, 0)}")
n_old = W.load_set(SET)
old = [a for a in W.loaded_tiles(eas, SET) if _in_set(a)]
for a in old:
    eas.destroy_actor(a)
log(f"loaded {n_old} descs of set {SET}, deleted {len(old)} existing actors of set {SET}; kept {sum(by_set.values()) - n_old} tile descs of other sets (not loaded)")

W.mem("after load_set+delete old")
mat = eal.load_asset(MATERIAL)
if not mat:
    die(f"material {MATERIAL} not found")
try:
    parent = mat.get_editor_property("parent")
    log(f"material {mat.get_path_name()} ({type(mat).__name__}) parent = {parent.get_path_name() if parent else None}")
except Exception:  # noqa: BLE001
    log(f"material {mat.get_path_name()} ({type(mat).__name__})")

# ---------- 1. build assets + actors ----------
expected = {}      # actor label -> expected centre
best_spot = [1e30, None, None]    # (dist, dm, tri id) closest triangle below the spot, for the normal check
tri_total = 0
tri_lost = 0      # triangles in the OBJ that the DynamicMesh refused (must stay 0)
for (ti, tk, path) in files:
    t1 = time.time()
    name = f"{PREFIX}{ti}_{tk}"
    asset_path = f"{ASSET_DIR}/{name}"
    verts, tris, groups = parse_obj(path)
    if not verts or not tris:
        die(f"{path}: empty")
    mn = [min(v[i] for v in verts) for i in range(3)]
    mx = [max(v[i] for v in verts) for i in range(3)]
    c = [(mn[i] + mx[i]) / 2 for i in range(3)]
    vecs = [unreal.Vector(v[0] - c[0], v[1] - c[1], v[2] - c[2]) for v in verts]
    uvs = [unreal.Vector2D(v[0] / UV_CM, v[1] / UV_CM) for v in verts]
    buf = unreal.GeometryScriptSimpleMeshBuffers()
    buf.set_editor_property("vertices", vecs)
    buf.set_editor_property("uv0", uvs)
    buf.set_editor_property("triangles", [unreal.IntVector(a, d, b) for (a, b, d) in tris])
    dm = unreal.DynamicMesh()
    unreal.GeometryScript_MeshEdits.append_buffers_to_mesh(dm, buf, 0, False)
    nt = unreal.GeometryScript_MeshQueries.get_num_triangle_i_ds(dm)
    if nt != len(tris):
        tri_lost += len(tris) - nt
        log(f"  WARNING {name}: dynamic mesh kept {nt} of {len(tris)} OBJ triangles ({len(tris) - nt} lost = holes; non-manifold edge or degenerate triangle in the OBJ, see research/sn1/README.md)")
    nopt = unreal.GeometryScriptCalculateNormalsOptions()
    setp(nopt, "area_weighted", True)
    setp(nopt, "angle_weighted", True)
    unreal.GeometryScript_Normals.recompute_normals(dm, nopt)
    t2 = time.time()
    W.mem(f"{name} after dynmesh+normals")

    # normal check: mean face-normal Z over a sample + the face normal of the triangle (by CPU centroid) just below the spot
    step = max(1, len(tris) // 300)
    sz, n = 0.0, 0
    for k in range(0, len(tris), step):
        fnv = first(unreal.GeometryScript_MeshQueries.get_triangle_face_normal(dm, k))
        sz += fnv.z
        n += 1
    log(f"  {name}: sampled mean face-normal Z = {sz / n:.3f} over {n} triangles")
    for k in range(0, len(tris), 1):
        a, b, d = tris[k]
        cx = (verts[a][0] + verts[b][0] + verts[d][0]) / 3
        cy = (verts[a][1] + verts[b][1] + verts[d][1]) / 3
        cz = (verts[a][2] + verts[b][2] + verts[d][2]) / 3
        if cz > SPOT[2] + 300:
            continue
        dist = math.hypot(cx - SPOT[0], cy - SPOT[1])
        if dist < best_spot[0]:
            best_spot[:] = [dist, name, (cx, cy, cz, first(unreal.GeometryScript_MeshQueries.get_triangle_face_normal(dm, k)))]

    W.mem(f"{name} before exists/delete")
    if eal.does_asset_exist(asset_path):
        W.mem(f"{name} exists")
        eal.delete_asset(asset_path)
        W.mem(f"{name} after delete")
    opts = unreal.GeometryScriptCreateNewStaticMeshAssetOptions()
    setp(opts, "enable_nanite", True)
    setp(opts, "enable_collision", True)
    setp(opts, "collision_mode", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    setp(opts, "enable_recompute_normals", False)
    setp(opts, "enable_recompute_tangents", True)
    # One mesh build per edit: UStaticMesh::PostEditChangeProperty ends in an unconditional Build(), and set_editor_property /
    # set_material call it (2026-12-04 investigation: +133 MB editor private bytes per tile between create and save, >= 4 builds).
    # So the Nanite settings go into the create options (built once there), the other edits skip the notification (NEVER), and
    # the last edit (has_navigation_data) notifies once: one rebuild that applies them all. research/terrain/import_biome_batches.md
    nan = opts.get_editor_property("nanite_settings")
    setp(nan, "enabled", True)
    setp(nan, "fallback_target", unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
    setp(nan, "fallback_percent_triangles", 1.0)
    setp(opts, "nanite_settings", nan)
    out = unreal.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(dm, asset_path, opts)
    W.mem(f"{name} after create asset")
    mesh = eal.load_asset(asset_path)
    if not mesh:
        die(f"{asset_path} not created ({out})")
    sm = list(mesh.get_editor_property("static_materials"))   # = set_material(0, mat) without its transaction + rebuild
    sm[0].set_editor_property("material_interface", mat)
    if sm[0].get_editor_property("material_slot_name") == unreal.Name("None"):
        sm[0].set_editor_property("material_slot_name", mat.get_fname())
    setq(mesh, "static_materials", sm)
    log("  ground user data: " + U.add_ground_udata(mesh))   # Habitat Builder ground surface (research/features/README.md); no rebuild
    bs = mesh.get_editor_property("body_setup")
    if bs and bs.get_editor_property("collision_trace_flag") != unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE:
        setq(bs, "collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    W.mem(f"{name} after quiet edits")
    setp(mesh, "has_navigation_data", False)   # LAST, notifies = the one rebuild. NavCollision is ~48 % of a cooked tile; SN2 creature nav is not used on the SN1 terrain (streaming.md step 1)
    nv = mesh.get_editor_property("nanite_settings")
    if not nv.get_editor_property("enabled") or nv.get_editor_property("fallback_target") != unreal.NaniteFallbackTarget.PERCENT_TRIANGLES:
        die(f"{asset_path}: Nanite settings from the create options did not stick ({nv})")
    eal.save_asset(asset_path, only_if_is_dirty=False)
    W.mem(f"{name} after save asset")

    actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(c[0], c[1], c[2]))
    actor.set_actor_label(name)
    actor.tags = [unreal.Name(TAG), unreal.Name(SET_TAG)]
    actor.set_folder_path(FOLDER)
    actor.set_editor_property("is_spatially_loaded", True)   # tiles stream by distance: spatially loaded, default grid (empty runtime_grid)
    actor.static_mesh_component.set_static_mesh(mesh)
    expected[name] = tuple(c)
    W.mem(f"{name} after actor")
    del dm, buf, vecs, uvs
    if os.environ.get("SN1_GC_PER_TILE", "0") == "1":
        unreal.SystemLibrary.collect_garbage()
        W.mem(f"{name} after gc")
    tri_total += nt
    log(f"{name}: verts {len(verts)} tris {nt} groups {groups} centre ({c[0]:.1f},{c[1]:.1f},{c[2]:.1f}) "
        f"size ({mx[0] - mn[0]:.0f},{mx[1] - mn[1]:.0f},{mx[2] - mn[2]:.0f}) | parse+buf+normals {t2 - t1:.1f} s, asset+actor {time.time() - t2:.1f} s")

log(f"triangles in OBJ files vs kept by DynamicMesh: lost {tri_lost} (must be 0)")
log(f"built {len(expected)} tiles, {tri_total} triangles in {time.time() - T0:.1f} s")
if best_spot[1]:
    d, nm, (cx, cy, cz, fnv) = best_spot
    log(f"NORMAL CHECK: triangle nearest below the spot is in {nm} at ({cx:.0f},{cy:.0f},{cz:.0f}) {d:.0f} cm from the spot XY; "
        f"GeometryScript face normal = ({fnv.x:.3f},{fnv.y:.3f},{fnv.z:.3f})  {'OK (Z>0)' if fnv.z > 0 else 'FAIL (Z<=0)'}")

# ---------- 2. save ----------
W.mem("before save level")
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
log(f"save_current_level -> {les.save_current_level()}")
log(f"save_dirty_packages -> {unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)}")
W.mem("after save")

# ---------- 3. self-check on a fresh load from disk ----------
# Unload the set (saved above), reopen the map from disk and count the descs; then load only this set again for the per-actor checks.
W.unload_set(SET)
W.mem("after unload_set (1)")
unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
W.mem("after new_blank_map")
if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
    die("reload failed")
W.mem("after reload")
cnt = {k: len(v) for k, v in W.tile_descs().items()}
n_desc = cnt.get(SET, 0)
log(f"after reload: {sum(cnt.values())} tile descs in total, per set {cnt}; {n_desc} of set {SET}; loaded tile actors before load_set: {len(W.loaded_tiles(eas))}")
assert n_desc == EXPECTED_TILES, f"expected {EXPECTED_TILES} tile descs of set {SET}, found {n_desc}"
bad = [str(d.label) for d in W.tile_descs(SET)[SET] if not d.is_spatially_loaded or str(d.runtime_grid) not in ("", "None")]
assert not bad, f"descs not spatially loaded / not on the default grid: {bad[:5]}"
W.load_set(SET)
W.mem("after load_set (2)")
every = W.loaded_tiles(eas)
got = [a for a in every if _in_set(a)]
log(f"after load_set: {len(every)} tile actors loaded (must be only this set), {len(got)} of set {SET}")
assert len(every) == len(got) == EXPECTED_TILES, f"expected {EXPECTED_TILES} loaded actors of set {SET} only, found {len(got)} of {len(every)}"
for a in got:
    lab = a.get_actor_label()
    e = expected[lab]
    l = a.get_actor_location()
    assert max(abs(l.x - e[0]), abs(l.y - e[1]), abs(l.z - e[2])) < 1.0, f"{lab} at ({l.x},{l.y},{l.z}) expected {e}"
    comp = a.static_mesh_component
    sm = comp.static_mesh
    assert sm is not None and sm.get_name() == lab, f"{lab}: mesh {sm}"
    flag = sm.get_editor_property("body_setup").get_editor_property("collision_trace_flag")
    assert flag == unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE, f"{lab}: collision {flag}"
    assert a.get_editor_property("tags")[0] == TAG, lab
    assert a.actor_has_tag(SET_TAG), f"{lab}: missing tag {SET_TAG}"
    assert U.has_ground_udata(sm), f"{lab}: mesh has no ground user data (Habitat Builder)"
    assert not sm.get_editor_property("has_navigation_data"), f"{lab}: mesh has navigation data (NavCollision) on"
    assert a.is_spatially_loaded, f"{lab}: not spatially loaded"
    assert str(a.get_folder_path()) == FOLDER, f"{lab}: folder {a.get_folder_path()}"
    nanite = sm.get_editor_property("nanite_settings").get_editor_property("enabled")
    log(f"  ok {lab}: loc ({l.x:.1f},{l.y:.1f},{l.z:.1f}) complex-as-simple nanite={nanite} folder={a.get_folder_path()} "
        f"material={comp.get_material(0).get_name() if comp.get_material(0) else None}")
log(f"RELOAD CHECK PASSED: {EXPECTED_TILES} actors of set {SET} (descs and loaded), locations, complex-as-simple collision, ground user data, nav data off, spatially loaded; total tile descs: {sum(cnt.values())}")
os.makedirs(os.path.join(WORKSPACE, "sn1_import"), exist_ok=True)
with open(os.path.join(WORKSPACE, "sn1_import", f"result_{SET}.json"), "w", encoding="utf-8") as fh:
    json.dump({"set": SET, "actors": len(got), "tiles": EXPECTED_TILES, "triangles": tri_total, "triangles_lost": tri_lost,
               "complex_as_simple": True, "ground_udata": True, "seconds": round(time.time() - T0, 1)}, fh)

W.mem("after reload check")
world = ues.get_editor_world()
start = unreal.Vector(SPOT[0], SPOT[1], SPOT[2] + 300.0)
end = unreal.Vector(SPOT[0], SPOT[1], SPOT[2] - 3000.0)
ignore = []
result = None
for attempt in range(6):
    try:
        res = None
        for chan in (unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, unreal.TraceTypeQuery.TRACE_TYPE_QUERY2):
            res = unreal.SystemLibrary.line_trace_single(world, start, end, chan, True, ignore,
                                                         unreal.DrawDebugTrace.NONE, True)
            log(f"  trace channel {chan}: res={res!r}")
            if res is not None:
                break
    except Exception as e:  # noqa: BLE001
        log(f"TRACE call failed: {e!r}")
        break
    hit = res[-1] if isinstance(res, tuple) else res
    if hit is None or (isinstance(res, tuple) and len(res) == 2 and res[0] is False):
        log(f"TRACE attempt {attempt}: no hit (res={res!r})")
        break
    # Python HitResult exposes no editor properties; use to_tuple()
    # (blocking_hit, initial_overlap, time, distance, location, impact_point, normal, impact_normal, phys_mat, hit_actor, ...)
    tp = hit.to_tuple()
    log(f"  hit tuple: {[str(x)[:60] for x in tp]}")
    act = tp[9]
    loc = tp[5]
    nrm = tp[7]
    dist = start.z - loc.z
    lab = act.get_actor_label() if act else "?"
    log(f"TRACE attempt {attempt}: hit '{lab}' ({act.get_class().get_name() if act else '?'}) at ({loc.x:.0f},{loc.y:.0f},{loc.z:.0f}) "
        f"distance from spot+3m = {dist / 100:.2f} m, impact normal ({nrm.x:.3f},{nrm.y:.3f},{nrm.z:.3f})")
    if act and act.actor_has_tag(TAG):
        result = (dist, lab, nrm.z)
        break
    if not act:
        break
    ignore.append(act)
if result:
    log(f"TRACE RESULT: hit SN1Terrain actor {result[1]} {result[0] / 100:.2f} m below spot+3m (so {(result[0] - 300) / 100:.2f} m below the spot), normal Z {result[2]:.3f}")
else:
    log("TRACE RESULT: NO SN1Terrain hit")

# ---------- 4. origin set only: pod footprint and Tadpole spawn clearance ----------
def terrain_hit(p0, p1):
    """first SN1Terrain hit on the segment p0 -> p1 (cm); returns (x, y, z, label) or None"""
    ign = []
    for _ in range(6):
        res = unreal.SystemLibrary.line_trace_single(world, unreal.Vector(*p0), unreal.Vector(*p1),
                                                     unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, True, ign, unreal.DrawDebugTrace.NONE, True)
        if res is None:
            return None
        tp = (res[-1] if isinstance(res, tuple) else res).to_tuple()
        act, loc = tp[9], tp[5]
        if act and act.actor_has_tag(TAG):
            return (loc.x, loc.y, loc.z, act.get_actor_label())
        if not act:
            return None
        ign.append(act)
    return None


if SET == "origin":
    nearest = {"pod": [1e30, None], "tadpole": [1e30, None]}
    for (_ti, _tk, f) in files:
        vv, _t, _g = parse_obj(f)
        for v in vv:
            for key, pt in (("pod", POD), ("tadpole", TADPOLE)):
                d = math.sqrt((v[0] - pt[0]) ** 2 + (v[1] - pt[1]) ** 2 + (v[2] - pt[2]) ** 2)
                if d < nearest[key][0]:
                    nearest[key] = [d, v]
    for key, pt in (("pod", POD), ("tadpole", TADPOLE)):
        d, v = nearest[key]
        log(f"NEAREST VERTEX to {key} {pt}: {d / 100:.2f} m at ({v[0]:.0f},{v[1]:.0f},{v[2]:.0f})")
    pods = [a for a in eas.get_all_level_actors() if a.get_class().get_name() == "BP_StaticLifepod_Surface_C"]
    for a in pods:
        l = a.get_actor_location()
        log(f"POD actor {a.get_actor_label()} at ({l.x:.0f},{l.y:.0f},{l.z:.0f})")
    # (a) pod: vertical traces on a 1 m grid within 3 m (horizontal) of the pod centre, up from far below and down from above
    best_up = None
    n_hit = 0
    for dx in range(-300, 301, 100):
        for dy in range(-300, 301, 100):
            if dx * dx + dy * dy > 300 * 300:
                continue
            # +37/+53 cm offset: the pod XY (0,0) lies exactly on a tile seam and a ray along the seam slips between tiles
            h = terrain_hit((POD[0] + dx + 37, POD[1] + dy + 53, -20000.0), (POD[0] + dx + 37, POD[1] + dy + 53, POD[2] + 3000.0))
            if h:
                n_hit += 1
                if best_up is None or h[2] > best_up[2]:
                    best_up = h
    log(f"POD FOOTPRINT: {n_hit} vertical traces hit terrain within 3 m horizontal of the pod; highest terrain z {best_up[2] if best_up else None} cm "
        f"(pod z {POD[2]:.0f}) -> terrain top is {((POD[2] - best_up[2]) / 100) if best_up else None} m below the pod origin")
    h_down = terrain_hit((POD[0] + 37, POD[1] + 53, POD[2] + 3000.0), (POD[0] + 37, POD[1] + 53, -20000.0))
    log(f"POD: first terrain hit going down from 30 m above the pod at its XY: {h_down}")
    # (b) Tadpole spawn
    hd = terrain_hit(TADPOLE, (TADPOLE[0], TADPOLE[1], TADPOLE[2] - 20000.0))
    hu = terrain_hit(TADPOLE, (TADPOLE[0], TADPOLE[1], TADPOLE[2] + 20000.0))
    log(f"TADPOLE spawn {TADPOLE}: terrain below at {hd}  -> clearance {((TADPOLE[2] - hd[2]) / 100) if hd else None} m; terrain above {hu}")
    # origin viewpoint trace (spot) is the self-check trace above

# ---------- 5. unload the set again (saved above; the editor never holds more than one set) ----------
n_unl = W.unload_set(SET)
W.mem("after unload_set (2)")
log(f"unloaded set {SET} ({n_unl} descs); tile actors still loaded: {len(W.loaded_tiles(eas))}")
log(f"DONE in {time.time() - T0:.1f} s")
