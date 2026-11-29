"""Runs INSIDE the Unreal editor (Python). Patches ONLY three actors of /Game/Mods/SN2EmptyWorld/L_SN2World (research/features/sn2_water_lighting.md,
sn2_water_calibration.md "calib3 results"):
  1. the ocean region BP_UWEOceanBiomeRegionActor_C (the single one): BiomeVolumeComponent.WaterLightSettings.BiomeExtinction / BiomeExtinctionSkylight.
  2. the sky BP_UWESky_C_0: its ExponentialHeightFog component VolumetricFogExtinctionScale = 0 (removes the milky sky-fog volumetric veil underwater).
  3. the unbound PostProcessVolume (label SN2_ExposurePPV, name PostProcessVolume_0, priority 0, below every region PP): LumenSkylightLeaking override, and fixed exposure
     (min = max = EV 0, bias 2.4 = the pre-bake volume value; bias 0 made the cooked map 5x too dark).
All other fields stay. The map is loaded fresh from disk; it is NOT rebuilt (sn2world_map.py).
Run (check, read only, default):  python -I src/modkit/tools/ue_run.py src/modkit/scripts/sn2world_water_light.py     Output lines start with [WaterLight].
Apply (ue_run does not forward env to the editor, so set it inside the editor):
  python -I src/modkit/tools/ue_run.py -c "import os; os.environ['SN2_WATER_LIGHT_MODE']='apply'; exec(open(r'<abs path of this file>').read())"
SN2_WATER_LIGHT_MODE = "check" or "apply" (patch, save, reload from disk, read back, prints RESULT PASSED / FAILED).
Routes for the region in apply: struct (editor property on the component), then T3D (EDIT COPY, edit the WaterLightSettings text, destroy, EDIT PASTE).
"""
import os
import re
import subprocess
import unreal

MAP = "/Game/Mods/SN2EmptyWorld/L_SN2World"
MODE = os.environ.get("SN2_WATER_LIGHT_MODE", "check")
REGION_CLS = "BP_UWEOceanBiomeRegionActor_C"
SKY_CLS = "BP_UWESky_C"
PPV_LABEL = "SN2_ExposurePPV"
EXT = (0.75, 0.90, 0.97, 1.0)
EXT_SKY = (0.65, 0.87, 0.96, 1.0)
FOG_EXT_SCALE = 0.0
LEAK = 0.27
EXPOSURE_EV = 0.0  # fixed exposure: min = max = this (volume bias below is 2.4)
EXPOSURE_BIAS = 2.4
PPV_PRIORITY = 0.0  # below every region PP (runtime 43 - slot >= 1), above ocean (-100) and sky (-1000); was 10 until 2026-11-29


def log(m):
    unreal.log(f"[WaterLight] {m}")


def die(m):
    unreal.log_error(f"[WaterLight] FATAL {m}")
    raise RuntimeError(m)


eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
ues = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)


def load():
    unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    if not unreal.EditorLoadingAndSavingUtils.load_map(MAP):
        die("could not load " + MAP)


def regions():
    return [a for a in eas.get_all_level_actors() if a.get_class().get_name() == REGION_CLS]


def region():
    rs = regions()
    if len(rs) != 1:
        die(f"{len(rs)} {REGION_CLS} actors (want 1): {[r.get_name() for r in rs]}")
    return rs[0]


def sky_fog():
    sk = [a for a in eas.get_all_level_actors() if a.get_class().get_name() == SKY_CLS]
    if len(sk) != 1:
        die(f"{len(sk)} {SKY_CLS} actors (want 1)")
    fogs = [c for c in sk[0].get_components_by_class(unreal.ExponentialHeightFogComponent)]
    if len(fogs) != 1:
        die(f"{len(fogs)} ExponentialHeightFogComponent on the sky (want 1)")
    return sk[0], fogs[0]


def ppv():
    ps = [a for a in eas.get_all_level_actors() if a.get_actor_label() == PPV_LABEL]
    if len(ps) != 1:
        die(f"{len(ps)} actors labelled {PPV_LABEL} (want 1)")
    return ps[0]


def t3d(actor):
    eas.set_selected_level_actors([actor])
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT COPY")
    return subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace")


def wls_text(actor):
    txt = t3d(actor)
    k = txt.find("WaterLightSettings=")
    if k < 0:
        return None, txt
    # the value is one balanced-parenthesis group
    i = txt.find("(", k)
    depth = 0
    for j in range(i, len(txt)):
        depth += (txt[j] == "(") - (txt[j] == ")")
        if depth == 0:
            return txt[k:j + 1], txt
    return None, txt


def rgb(t3d_txt, field):
    m = re.search(field + r"=\(R=([-\d.eE+]+),G=([-\d.eE+]+),B=([-\d.eE+]+),A=([-\d.eE+]+)\)", t3d_txt)
    return tuple(float(x) for x in m.groups()) if m else None


def close(a, b):
    return a is not None and all(abs(x - y) < 1e-4 for x, y in zip(a, b))


def region_ok(actor):
    w, _ = wls_text(actor)
    return w is not None and close(rgb(w, "BiomeExtinction"), EXT) and close(rgb(w, r"BiomeExtinctionSkylight"), EXT_SKY)


def fog_val():
    _, f = sky_fog()
    return f.get_editor_property("volumetric_fog_extinction_scale")


def fog_ok():
    return abs(fog_val() - FOG_EXT_SCALE) < 1e-6


def ppv_state():
    p = ppv()
    st = p.get_editor_property("settings")
    g = st.get_editor_property
    return dict(
        unbound=p.get_editor_property("unbound"), priority=p.get_editor_property("priority"), enabled=p.get_editor_property("enabled"),
        ov_leak=g("override_lumen_skylight_leaking"), leak=g("lumen_skylight_leaking"),
        ov_min=g("override_auto_exposure_min_brightness"), min=g("auto_exposure_min_brightness"),
        ov_max=g("override_auto_exposure_max_brightness"), max=g("auto_exposure_max_brightness"),
        ov_bias=g("override_auto_exposure_bias"), bias=g("auto_exposure_bias"))


def ppv_ok():
    s = ppv_state()
    return (s["unbound"] and s["enabled"] and abs(s["priority"] - PPV_PRIORITY) < 1e-6 and s["ov_leak"] and abs(s["leak"] - LEAK) < 1e-5
            and s["ov_min"] and abs(s["min"] - EXPOSURE_EV) < 1e-5 and s["ov_max"] and abs(s["max"] - EXPOSURE_EV) < 1e-5
            and s["ov_bias"] and abs(s["bias"] - EXPOSURE_BIAS) < 1e-5)


def report(tag):
    ra = region()
    w, _ = wls_text(ra)
    log(f"[{tag}] region {ra.get_name()} loc {ra.get_actor_location()} scale {ra.get_actor_scale3d()}")
    log(f"[{tag}] T3D WaterLightSettings: {w}")
    if w:
        # the "BiomeExtinction=" search must not match "BiomeExtinctionSkylight=" (regex requires '=(' right after the name)
        log(f"[{tag}] BiomeExtinction {rgb(w, 'BiomeExtinction')}  BiomeExtinctionSkylight {rgb(w, 'BiomeExtinctionSkylight')}")
    sk, _ = sky_fog()
    log(f"[{tag}] sky {sk.get_name()} VolumetricFogExtinctionScale {fog_val()}")
    log(f"[{tag}] PPV {ppv().get_name()} {ppv_state()}")


def struct_route(actor):
    comp = actor.get_editor_property("BiomeVolumeComponent")
    s = comp.get_editor_property("WaterLightSettings")
    s.set_editor_property("BiomeExtinction", unreal.LinearColor(*EXT))
    s.set_editor_property("BiomeExtinctionSkylight", unreal.LinearColor(*EXT_SKY))
    comp.set_editor_property("WaterLightSettings", s)


def t3d_route(actor):
    w, txt = wls_text(actor)
    if w is None:
        die("no WaterLightSettings in the region T3D; refusing to guess")
    e = "BiomeExtinction=(R=%s,G=%s,B=%s,A=1.0)" % EXT[:3]
    es = "BiomeExtinctionSkylight=(R=%s,G=%s,B=%s,A=1.0)" % EXT_SKY[:3]
    new_w = re.sub(r"BiomeExtinction=\(R=[^)]*\)", e, w, count=1)
    new_w = re.sub(r"BiomeExtinctionSkylight=\(R=[^)]*\)", es, new_w, count=1)
    if "BiomeExtinction=" not in new_w:
        new_w = new_w.replace("WaterLightSettings=(", "WaterLightSettings=(" + e + ",", 1)
    if "BiomeExtinctionSkylight=" not in new_w:
        new_w = new_w.replace("WaterLightSettings=(", "WaterLightSettings=(" + es + ",", 1)
    new = txt.replace(w, new_w, 1)
    loc, rot, sc = actor.get_actor_location(), actor.get_actor_rotation(), actor.get_actor_scale3d()
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"], input=new.encode("utf-8"), capture_output=True, timeout=60)
    if r.returncode != 0:
        die(f"Set-Clipboard failed: {r.stderr[:200]!r}")
    eas.destroy_actor(actor)
    unreal.SystemLibrary.execute_console_command(ues.get_editor_world(), "EDIT PASTE")
    a = region()
    a.set_actor_transform(unreal.Transform(loc, rot, sc), False, True)
    return a


def apply_region():
    ra = region()
    if region_ok(ra):
        log("region: already the target values")
        return
    try:
        struct_route(ra)
        ok = region_ok(region())
        log(f"region struct route -> {'ok' if ok else 'did not stick (T3D unchanged)'}")
    except Exception as ex:
        ok = False
        log(f"region struct route FAILED: {type(ex).__name__}: {ex}")
    if not ok:
        ra = t3d_route(region())
        ok = region_ok(ra)
        log(f"region t3d route -> {'ok' if ok else 'FAILED'}")
    if not ok:
        die("neither route set the region values; NOT saving")


def apply_fog():
    sk, f = sky_fog()
    f.set_editor_property("volumetric_fog_extinction_scale", FOG_EXT_SCALE)
    sk.modify()
    log(f"sky fog set -> {fog_val()}")


def apply_ppv():
    p = ppv()
    st = p.get_editor_property("settings")
    st.set_editor_property("override_lumen_skylight_leaking", True)
    st.set_editor_property("lumen_skylight_leaking", LEAK)
    st.set_editor_property("override_auto_exposure_min_brightness", True)
    st.set_editor_property("auto_exposure_min_brightness", EXPOSURE_EV)
    st.set_editor_property("override_auto_exposure_max_brightness", True)
    st.set_editor_property("auto_exposure_max_brightness", EXPOSURE_EV)
    st.set_editor_property("override_auto_exposure_bias", True)
    st.set_editor_property("auto_exposure_bias", EXPOSURE_BIAS)
    p.set_editor_property("settings", st)
    p.set_editor_property("priority", PPV_PRIORITY)
    log(f"ppv set -> {ppv_state()}")


def ocean_tick_ok():
    """Any editor save of the level can drop the BP_Ocean_C_0 tick bake (research/features/caustics.md). Loaded, a good ocean has NO PrimaryActorTick
    line in its T3D (equal to the CDO); the broken one has bCanEverTick=False. If this fails, run sn2world_ocean_tick_bake.py (SN2_TICK_BAKE_APPLY=1) and recook."""
    oc = [a for a in eas.get_all_level_actors() if a.get_class().get_name() == "BP_Ocean_C"]
    if len(oc) != 1:
        return False
    bad = "bCanEverTick=False" in t3d(oc[0])
    log(f"ocean {oc[0].get_name()} tick {'DROPPED (bCanEverTick=False)' if bad else 'ok'}")
    return not bad


def all_ok():
    return region_ok(region()) and fog_ok() and ppv_ok() and ocean_tick_ok()


load()
report("before")
if MODE == "check":
    log(f"check mode: read only; values ok {region_ok(region()) and fog_ok() and ppv_ok()}; ocean tick ok {ocean_tick_ok()}")
elif MODE == "apply":
    apply_region()
    apply_fog()
    apply_ppv()
    if not (region_ok(region()) and fog_ok() and ppv_ok()):
        die("values did not stick in memory; NOT saving")
    saved = les.save_current_level()
    log(f"save_current_level -> {saved}")
    unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
    if not saved:
        die("save failed")
    load()
    report("reload from disk")
    ok_vals = region_ok(region()) and fog_ok() and ppv_ok()
    ok_tick = ocean_tick_ok()
    log(f"values {ok_vals} ocean tick {ok_tick}")
    log(f"RESULT {'PASSED' if ok_vals and ok_tick else 'FAILED'}")
else:
    die("unknown SN2_WATER_LIGHT_MODE " + MODE)
