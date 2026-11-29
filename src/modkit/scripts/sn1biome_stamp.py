"""Runs INSIDE the Unreal editor. Stamps a biome preset (src/modkit/biomes/<biome>.json) onto every region actor tagged "SN1Biome_<biome>" in
/Game/Mods/SN2EmptyWorld/L_SN2World. "Mark a region as <biome>" = give it the tag, run this (research/features/biome_ambience.md section 4).

Per tagged BP_UWEWaterBiomeRegionActor_C it sets
  * BiomeVolumeComponent.WaterLightSettings   from preset "water_light"      (T3D copy / edit / paste: the struct is not reliably exposed to Python)
  * WaterStaticMeshComponent.OverrideMaterials[0] = MIC /Game/Mods/SN2EmptyWorld/WaterVolume/MI_WV_<biome>_<NNN> (parent MI_OceanVolume) from "volume_material"
  * PostProcessComponent.Settings (fixed exposure min/max/bias, LumenSkylightLeaking) and BlendRadius, from "post_process"
It touches NOTHING else: no other actor is modified, the sky fog / global PostProcessVolume / ocean are only read and checked. Idempotent: an actor
that already matches is not rewritten; a second run changes nothing. After the save it reloads from disk, reads every value back, and checks the
BP_Ocean_C tick bake (bCanEverTick=False in its T3D = lost: run sn2world_ocean_tick_bake.py, SN2_TICK_BAKE_APPLY=1) and the global PPV priority
(must be < the lowest region PP priority 1, i.e. <= 0). Prints "[Stamp] RESULT PASSED|FAILED".
The audio block of a preset is not stamped (needs a UWEMusicVolume actor; UNTESTED) and is only checked for being present.

Inputs (set inside the editor, ue_run.py does not forward env; ue_run -c env vars PERSIST, so set both every time):
  SN2_STAMP_MODE   = "check" (default, read only) or "apply"
  SN2_STAMP_BIOMES = comma list of preset names, or "all" (every src/modkit/biomes/*.json); default "all"
  SN2_STAMP_FILE   = absolute path of this file, only needed when run as a statement (ue_run.py -c "..."); in file mode __file__ is used.
Run:  python -I src/modkit/tools/ue_run.py -c "import os; os.environ['SN2_STAMP_MODE']='apply'; os.environ['SN2_STAMP_BIOMES']='all'; os.environ['SN2_STAMP_FILE']=r'<RepoDir>/src/modkit/scripts/sn1biome_stamp.py'; exec(open(os.environ['SN2_STAMP_FILE']).read())"
Output lines start with [Stamp].
"""
import glob
import json
import os
import re
import subprocess
import time
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
DIR = "/Game/Mods/SN2EmptyWorld/WaterVolume"
PARENT = "/Game/Materials/Water/MI_OceanVolume"
REGION_CLS = "BP_UWEWaterBiomeRegionActor_C"
OCEAN_CLS = "BP_UWEOceanBiomeRegionActor_C"
PPV_LABEL = "SN2_ExposurePPV"
TAG = "SN1Biome"
MODE = os.environ.get("SN2_STAMP_MODE", "check")
WANT = os.environ.get("SN2_STAMP_BIOMES", "all")
T0 = time.time()


def log(m):
    unreal.log(f"[Stamp] {m}")


def die(m):
    unreal.log_error(f"[Stamp] STOP: {m}")
    raise RuntimeError(m)


def _here():
    f = globals().get("__file__") or os.environ.get("SN2_STAMP_FILE")
    if not f:
        die("no __file__ and SN2_STAMP_FILE not set")
    return os.path.abspath(f)


PRESET_DIR = os.path.join(os.path.dirname(os.path.dirname(_here())), "biomes")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


# ---------- presets ----------
def load_presets():
    files = sorted(glob.glob(os.path.join(PRESET_DIR, "*.json")))
    allp = {}
    for f in files:
        with open(f, encoding="utf-8") as fh:
            allp[os.path.splitext(os.path.basename(f))[0]] = json.load(fh)
    names = sorted(allp) if WANT.strip() == "all" else [n.strip() for n in WANT.split(",") if n.strip()]
    out = {}
    for n in names:
        if n not in allp:
            die(f"no preset {n}.json in {PRESET_DIR}")
        p = allp[n]
        for k in ("water_light", "volume_material", "post_process"):
            if k not in p:
                die(f"preset {n}: missing '{k}'")
        out[n] = p
    if not out:
        die("no presets selected")
    return out


# ---------- T3D value text ----------
def fnum(v):
    return repr(float(v))


def to_t3d(v):
    """JSON value -> UE struct text: list of 3 = colour (R,G,B,A=1), list of 2 = (X,Y), dict = struct, str = bare enum, number = float."""
    if isinstance(v, dict):
        return "(" + ",".join(f"{k}={to_t3d(x)}" for k, x in v.items() if not k.startswith("_")) + ")"
    if isinstance(v, (list, tuple)):
        if len(v) == 3:
            return f"(R={fnum(v[0])},G={fnum(v[1])},B={fnum(v[2])},A=1.0)"
        if len(v) == 2:
            return f"(X={fnum(v[0])},Y={fnum(v[1])})"
        die(f"list of {len(v)} in a preset (want 2 or 3)")
    if isinstance(v, str):
        return v
    return fnum(v)


def group_after(txt, key):
    """The balanced '(...)' text after 'key=' (first occurrence as a field: preceded by '(' or ','), or None."""
    m = re.search(r"[(,\s]" + re.escape(key) + r"=\(", txt)
    if not m:
        return None
    i = txt.find("(", m.start() + 1 + len(key))
    d = 0
    for j in range(i, len(txt)):
        d += (txt[j] == "(") - (txt[j] == ")")
        if d == 0:
            return txt[i:j + 1]
    return None


def matches(txt, spec, path=""):
    """True if the T3D struct text `txt` carries every field of the preset dict `spec` with its value (tolerance 1e-4). Returns (ok, first diff)."""
    for k, v in spec.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict):
            g = group_after(txt, k)
            if g is None:
                return False, f"{path}{k} missing"
            ok, d = matches(g, v, path + k + ".")
            if not ok:
                return False, d
        elif isinstance(v, (list, tuple)):
            names = ("R", "G", "B") if len(v) == 3 else ("X", "Y")
            g = group_after(txt, k)
            if g is None:
                return False, f"{path}{k} missing"
            for n, want in zip(names, v):
                m = re.search(r"[(,]" + n + r"=([-0-9.eE+]+)", g)
                if not m or abs(float(m.group(1)) - float(want)) > 1e-4 * max(1.0, abs(float(want))):
                    return False, f"{path}{k}.{n}={m.group(1) if m else None} want {want}"
        elif isinstance(v, str):
            m = re.search(r"[(,]" + re.escape(k) + r"=([A-Za-z_0-9]+)", txt)
            if not m or m.group(1) != v:
                return False, f"{path}{k}={m.group(1) if m else None} want {v}"
        else:
            m = re.search(r"[(,]" + re.escape(k) + r"=([-0-9.eE+]+)", txt)
            if not m or abs(float(m.group(1)) - float(v)) > 1e-4 * max(1.0, abs(float(v))):
                return False, f"{path}{k}={m.group(1) if m else None} want {v}"
    return True, ""


# ---------- clipboard / T3D ----------
def clip_get():
    return subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")


def clip_set(txt):
    rc = subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"], input=txt.encode("utf-8"),
                        capture_output=True, timeout=120)
    if rc.returncode != 0:
        die(f"Set-Clipboard failed: {rc.stderr[:200]!r}")


def copy_t3d(actors):
    eas.set_selected_level_actors(actors)
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT COPY")
    t = clip_get()
    eas.set_selected_level_actors([])
    return t


def actor_blocks(txt):
    out, pos = [], 0
    for m in re.finditer(r"[ \t]*Begin Actor .*?End Actor[^\n]*\n", txt, re.S):
        out.append((None, txt[pos:m.start()]))
        lab = re.search(r'ActorLabel="([^"]+)"', m.group(0))
        out.append((lab.group(1) if lab else "", m.group(0)))
        pos = m.end()
    out.append((None, txt[pos:]))
    return out


def wls_group(blk):
    k = blk.find("WaterLightSettings=")
    if k < 0:
        return None
    return group_after(blk[k - 1:], "WaterLightSettings")


# ---------- map access ----------
def load():
    if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
        die(f"load_map({MAP}) failed")


def tagged(biome):
    t = f"{TAG}_{biome}"
    return sorted([a for a in eas.get_all_level_actors() if t in [str(x) for x in a.tags]], key=lambda a: a.get_actor_label())


def comp(actor, name, cls):
    cs = [c for c in actor.get_components_by_class(cls) if c.get_name() == name]
    if len(cs) != 1:
        die(f"{actor.get_name()}: {len(cs)} components named {name}")
    return cs[0]


# ---------- volume material (same mapping as sn2world_water_mats.py) ----------
def make_mic(name, vm):
    path = f"{DIR}/{name}"
    if eal.does_asset_exist(path):
        mic = unreal.load_asset(path)
    else:
        mic = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, DIR, unreal.MaterialInstanceConstant,
                                                                      unreal.MaterialInstanceConstantFactoryNew())
    if mic is None:
        die(f"create/load {path} failed")
    mel.set_material_instance_parent(mic, unreal.load_asset(PARENT))
    mic.set_editor_property("scalar_parameter_values", [])
    mic.set_editor_property("vector_parameter_values", [])
    for k, v in vm["scalars"].items():
        mel.set_material_instance_scalar_parameter_value(mic, k, float(v))
    for k, v in vm["vectors"].items():
        mel.set_material_instance_vector_parameter_value(mic, k, unreal.LinearColor(*v))
    bpo = unreal.MaterialInstanceBasePropertyOverrides()
    bpo.set_editor_property("override_blend_mode", True)
    bpo.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mic.set_editor_property("base_property_overrides", bpo)
    mel.update_material_instance(mic)
    if not eal.save_asset(path, only_if_is_dirty=False):
        die(f"save_asset {path} failed")
    return mic


def mic_ok(actor, name, vm):
    m = comp(actor, "WaterStaticMeshComponent", unreal.StaticMeshComponent).get_material(0)
    if m is None or m.get_name() != name or m.get_class().get_name() != "MaterialInstanceConstant":
        return False, f"material {m.get_path_name() if m else None} want {name}"
    for k, v in vm["scalars"].items():
        if abs(mel.get_material_instance_scalar_parameter_value(m, k) - float(v)) > 1e-4 * max(1.0, abs(float(v))):
            return False, f"scalar {k}"
    for k, v in vm["vectors"].items():
        g = mel.get_material_instance_vector_parameter_value(m, k)
        if any(abs(a - b) > 1e-4 for a, b in zip((g.r, g.g, g.b), v[:3])):
            return False, f"vector {k}"
    return True, ""


# ---------- region post process ----------
PP_FIELDS = (("auto_exposure_min", "auto_exposure_min_brightness"), ("auto_exposure_max", "auto_exposure_max_brightness"),
             ("auto_exposure_bias", "auto_exposure_bias"), ("lumen_skylight_leaking", "lumen_skylight_leaking"))


def pp_comp(actor):
    return comp(actor, "PostProcessComponent", unreal.PostProcessComponent)


def pp_ok(actor, pp):
    c = pp_comp(actor)
    st = c.get_editor_property("settings")
    for key, prop in PP_FIELDS:
        if key in pp:
            if not st.get_editor_property("override_" + prop) or abs(st.get_editor_property(prop) - float(pp[key])) > 1e-5:
                return False, f"{prop}={st.get_editor_property(prop)} override={st.get_editor_property('override_' + prop)} want {pp[key]}"
    if "blend_radius" in pp and abs(c.get_editor_property("blend_radius") - float(pp["blend_radius"])) > 1e-3:
        return False, f"blend_radius={c.get_editor_property('blend_radius')} want {pp['blend_radius']}"
    return True, ""


def pp_apply(actor, pp):
    c = pp_comp(actor)
    st = c.get_editor_property("settings")
    for key, prop in PP_FIELDS:
        if key in pp:
            st.set_editor_property("override_" + prop, True)
            st.set_editor_property(prop, float(pp[key]))
    c.set_editor_property("settings", st)
    if "blend_radius" in pp:
        c.set_editor_property("blend_radius", float(pp["blend_radius"]))
    actor.modify()


# ---------- global checks (read only) ----------
def ocean_tick_ok():
    oc = [a for a in eas.get_all_level_actors() if a.get_class().get_name() == "BP_Ocean_C"]
    if len(oc) != 1:
        log(f"BP_Ocean_C actors: {len(oc)} (want 1)")
        return False
    bad = "bCanEverTick=False" in copy_t3d([oc[0]])
    log(f"ocean {oc[0].get_name()} tick {'DROPPED (bCanEverTick=False): run sn2world_ocean_tick_bake.py' if bad else 'ok'}")
    return not bad


def globals_ok():
    ps = [a for a in eas.get_all_level_actors() if a.get_actor_label() == PPV_LABEL]
    ok = len(ps) == 1
    if ok:
        pr = ps[0].get_editor_property("priority")
        log(f"global PPV {PPV_LABEL} priority {pr} (must be <= 0: below every region PP, whose runtime priority is 43 - slot >= 1)")
        ok = pr <= 0.0
    oc = [a for a in eas.get_all_level_actors() if a.get_class().get_name() == OCEAN_CLS]
    log(f"ocean region actors: {len(oc)} (fallback look outside every box)")
    return ok and len(oc) == 1


# ---------- per-biome state ----------
def biome_state(biome, p, label):
    """Returns (list of (actor, [problems])). Problems empty = the actor matches the preset."""
    regs = tagged(biome)
    if not regs:
        die(f"no actor tagged {TAG}_{biome}")
    out = []
    txt = copy_t3d(regs)
    blocks = {lab: blk for lab, blk in actor_blocks(txt) if lab is not None}
    for i, a in enumerate(regs):
        probs = []
        if a.get_class().get_name() != REGION_CLS:
            probs.append(f"class {a.get_class().get_name()}")
        g = wls_group(blocks.get(a.get_actor_label(), ""))
        if g is None:
            probs.append("WaterLightSettings absent")
        else:
            ok, d = matches(g, p["water_light"])
            if not ok:
                probs.append("WLS " + d)
        ok, d = mic_ok(a, f"MI_WV_{biome}_{i:03d}", p["volume_material"])
        if not ok:
            probs.append("MIC " + d)
        ok, d = pp_ok(a, p["post_process"])
        if not ok:
            probs.append("PP " + d)
        out.append((a, probs))
    n_bad = sum(1 for _, pr in out if pr)
    log(f"[{label}] {biome}: {len(regs)} regions, {n_bad} differ from the preset" + (f"; first: {next(pr for _, pr in out if pr)}" if n_bad else ""))
    return out


def stamp_wls(biome, p, regs):
    """T3D route for the actors whose WaterLightSettings differs: set the preset text, destroy, paste. Transform / label / tags travel in the T3D."""
    want = "WaterLightSettings=" + to_t3d(p["water_light"])
    txt = copy_t3d(regs)
    parts, n = [], 0
    for lab, blk in actor_blocks(txt):
        if lab is None:
            parts.append(blk)
            continue
        g = wls_group(blk)
        if g is not None:
            k = blk.find("WaterLightSettings=")
            blk = blk[:k] + want + blk[k + len("WaterLightSettings=") + len(g):]
        else:
            m = re.search(r'Begin Object Name="BiomeVolumeComponent"[^\n]*\n', blk)
            if not m:
                die(f"{lab}: no BiomeVolumeComponent block in the T3D")
            blk = blk[:m.end()] + "            " + want + "\r\n" + blk[m.end():]
        parts.append(blk)
        n += 1
    if n != len(regs):
        die(f"T3D of {len(regs)} regions has {n} actor blocks")
    tr = {a.get_actor_label(): (a.get_actor_location(), a.get_actor_rotation(), a.get_actor_scale3d()) for a in regs}
    clip_set("".join(parts))
    for a in regs:
        eas.destroy_actor(a)
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT PASTE")
    eas.set_selected_level_actors([])
    back = tagged(biome)
    for a in back:
        l, r, s = tr[a.get_actor_label()]
        cl, cs = a.get_actor_location(), a.get_actor_scale3d()
        if (cl - l).length() > 1.0 or any(abs(x - y) > 1e-3 * max(1.0, abs(y)) for x, y in zip((cs.x, cs.y, cs.z), (s.x, s.y, s.z))):
            log(f"transform of {a.get_actor_label()} changed by the paste: restoring")
            a.set_actor_transform(unreal.Transform(l, r, s), False, True)
    return back


presets = load_presets()
log(f"mode {MODE}; presets {sorted(presets)} from {PRESET_DIR}")
load()
for b, p in presets.items():
    biome_state(b, p, "before")
gok = globals_ok()
if MODE == "check":
    log(f"check mode: read only; globals ok {gok}; ocean tick ok {ocean_tick_ok()}")
elif MODE == "apply":
    for b, p in presets.items():
        st = biome_state(b, p, "pre-apply")
        regs = [a for a, _ in st]
        if any(any(x.startswith("WLS") or x.startswith("WaterLightSettings") for x in pr) for _, pr in st):
            regs = stamp_wls(b, p, regs)
            log(f"{b}: WaterLightSettings pasted on {len(regs)} regions")
        else:
            log(f"{b}: WaterLightSettings already match, not rewritten")
        for i, a in enumerate(regs):
            name = f"MI_WV_{b}_{i:03d}"
            if not mic_ok(a, name, p["volume_material"])[0]:
                comp(a, "WaterStaticMeshComponent", unreal.StaticMeshComponent).set_material(0, make_mic(name, p["volume_material"]))
                a.modify()
            if not pp_ok(a, p["post_process"])[0]:
                pp_apply(a, p["post_process"])
        for _, pr in biome_state(b, p, "in memory"):
            if pr:
                die(f"{b}: values did not stick in memory ({pr}); NOT saving")
    saved = les.save_current_level()
    log(f"save_current_level -> {saved}")
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    if not saved:
        die("save failed")
    load()
    allok = True
    for b, p in presets.items():
        allok = allok and not any(pr for _, pr in biome_state(b, p, "after reload"))
    tick = ocean_tick_ok()
    gok = globals_ok()
    log(f"values {allok} ocean tick {tick} globals {gok} in {time.time() - T0:.1f} s")
    log(f"RESULT {'PASSED' if allok and tick and gok else 'FAILED'}")
else:
    die("unknown SN2_STAMP_MODE " + MODE)
