#!/usr/bin/env python3
"""First-guess biome presets (src/modkit/biomes/<biome>.json) from SN1 settings, anchored on the calibrated Safe Shallows preset.
Offline, no game, no lock. Research: research/features/biome_ambience.md "5. Biome bundle follow-ups".

  python -I src/tools/sn1_preset_from_anchor.py kelpForest grassyPlateaus jellyshroomCaves [--settings <waterbiomes dump>] [--dry]

Formula "v1 + anchor correction" (UNTESTED, first guess):
 1. v1 = sn1_biome_transfer.sn2_light(SN1 settings)  (extinction exp(-sigma), skylight, albedo = scattering/sigma, fog = 300/mean(sigma) cm).
 2. Anchor: v1 of safeShallows vs the calibrated safeShallows.json values gives a per-channel correction c:
      ExtDir / ExtSky : exponent k_c = ln(cal_c) / ln(v1_c)      -> value' = value ** k_c         (a longer/shorter effective water path)
      BiomeAlbedo     : factor f_c = cal_c / v1_c                -> value' = renormalise_to_max_1(value * f_c)
      WaterFogDistance: factor f = cal / v1                      -> value' = value * f   (clamped 1000..20000 cm)
 3. Region material (MI_OceanVolume instance) vectors keep the same relation to water_light that the Safe Shallows preset has:
      ExtinctionColor(Dir=Sky) : MIC_c = WL_c ** r_c,  r_c = ln(SS_MIC_c) / ln(SS_WL_ExtDir_c)
      BiomeAlbedo              : MIC_c = renormalise(WL_c * g_c), g_c = SS_MIC_alb_c / SS_WL_alb_c
      scalars: fog distance (+ reciprocal) follow the new water_light, the rest copied from safeShallows.
 4. SN1 emissive: derived_emissive goes to water_light Advanced.BiomeEmissive AND the material vector BiomeEmissive (nearest SN2 parameter).
 5. SN1 sunlightScale / ambientScale have no per-biome SN2 parameter; nearest = region post_process auto_exposure_bias:
      bias = 2.4 + log2(eff), eff = ((sunlightScale) + (ambientScale / 1.5)) / 2, floored at 2**-3 (jellyshroomCaves has both 0 = dark, lit by emissive).
    lumen_skylight_leaking: SS value 0.27 scaled by eff (0 when eff is 0).
"""
import argparse, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import sn1_biome_transfer as T

AUDIO = {
    "kelpForest": ("/Game/Data/AudioData/MusicData/DA_Music_Shallows_Playlist", None),
    "grassyPlateaus": ("/Game/Data/AudioData/MusicData/DA_Music_Shallows_Playlist", None),
    "jellyshroomCaves": (None, None),
    "sparseReef": ("/Game/Data/AudioData/MusicData/DA_Music_Shallows_Playlist", None),
    "underwaterIslands": (None, None),
    "mushroomForest": (None, None),
}


# Generic MIC albedo (2026-12-01): in-scatter colour = exp(-A * (sigma_c - min sigma)), A metres of scatter path; A=20 fits Safe Shallows
# (red 18, green 27.7 implied by the verified MIC albedo 0.02/0.45/1). Replaces the WL-albedo * gmic scaling, which starved red in clear water.
MIC_ALB_A = 20.0
# 2026-12-01 v2: the path length is not constant, the optical depth is: A_biome = MIC_ALB_TAU / mean(sigma), TAU = 20 m * mean(SS sigma 0.09288).
# A constant 20 m left clear biomes (plateaus, mushroom: mean sigma 0.026-0.028) with red albedo 0.5 = salmon cast; their colour builds over a longer path.
MIC_ALB_TAU = 20.0 * (0.22716 + 0.03816 + 0.00936) / 3.0


# Per-biome overrides: kelp/plateau boxes are only ~27-42 m wide, so the stock 2000 cm blend never reaches full weight (biomecal3: PP weight 0.136).
BLEND_CM = {"kelpForest": 300.0, "grassyPlateaus": 300.0}
BIAS = {"grassyPlateaus": 2.95}  # calibrated by hand 2026-11-30 (biomecal2)


def norm1(v):
    """Normalise to max 1; floor at 0.001 per channel (SN1 scattering 0 = black in-scatter: 0.001 is visually the same, and UE omits exact-default 0
    fields from the exported text, so a true 0 cannot be read back by the stamp's verification: 'WLS BiomeAlbedo missing', 2026-11-30)."""
    m = max(v) or 1.0
    return [max(0.001, x / m) for x in v]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("biomes", nargs="+")
    ap.add_argument("--settings")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    C = T.cfg()
    sfile = a.settings or os.path.join(C["SN2_WORKSPACE"], "sn1_shots", "safeShallows_dump.json")
    dump = json.load(open(sfile, encoding="utf-8"))
    ss = json.load(open(os.path.join(REPO, "src", "modkit", "biomes", "safeShallows.json"), encoding="utf-8"))
    cal, mic = ss["water_light"], ss["volume_material"]["vectors"]
    v1 = T.sn2_light(T.find_settings(dump, "safeShallows"))
    kdir = [math.log(cal["BiomeExtinction"][c]) / math.log(v1["BiomeExtinction"][c]) for c in range(3)]
    ksky = [math.log(cal["BiomeExtinctionSkylight"][c]) / math.log(v1["BiomeExtinctionSkylight"][c]) for c in range(3)]
    falb = [cal["BiomeAlbedo"][c] / v1["BiomeAlbedo"][c] for c in range(3)]
    ffog = cal["WaterFogDistance"] / v1["WaterFogDistance"]
    rmic = [math.log(mic["BiomeExtinctionColorDirectionalLight"][c]) / math.log(cal["BiomeExtinction"][c]) for c in range(3)]
    gmic = [mic["BiomeAlbedo"][c] / cal["BiomeAlbedo"][c] for c in range(3)]
    print("anchor: kdir", [round(x, 4) for x in kdir], "ksky", [round(x, 4) for x in ksky], "falb", [round(x, 4) for x in falb],
          "ffog", round(ffog, 4), "rmic", [round(x, 4) for x in rmic], "gmic", [round(x, 4) for x in gmic])
    for biome in a.biomes:
        s = T.find_settings(dump, biome)
        w = T.sn2_light(s)
        ext = [w["BiomeExtinction"][c] ** kdir[c] for c in range(3)]
        sky = [w["BiomeExtinctionSkylight"][c] ** ksky[c] for c in range(3)]
        alb = norm1([w["BiomeAlbedo"][c] * falb[c] for c in range(3)])
        fog = min(T.FOG_MAX_CM, max(T.FOG_MIN_CM, w["WaterFogDistance"] * ffog))
        wl = {"BiomeExtinction": [round(x, 4) for x in ext], "BiomeExtinctionSkylight": [round(x, 4) for x in sky],
              "BiomeExtinctionScaleDirectionalLight": 12.5, "BiomeExtinctionScaleSkylight": 17.5,
              "BiomeAlbedo": [round(x, 4) for x in alb], "WaterFogDistance": round(fog, 1), "WaterFogThickness": 10.0, "WaterFogBaseThickness": 4.0,
              "BiomeBlendType": "XYSeperateZ", "BiomeBlendDistanceXYAndZ": [2000.0, 100.0], "CausticsSettings": {"DepthFadeMax": 45000.0}}
        em = s.get("derived_emissive") or [0, 0, 0]
        if max(abs(x) for x in em[:3]) > 1e-6:
            wl["Advanced"] = {"BiomeEmissive": [float("%.6g" % x) for x in em[:3]]}
        mext = [round(ext[c] ** rmic[c], 4) for c in range(3)]
        sg = [max(1e-6, x) for x in s["derived_extinction_per_m"]]
        a_eff = MIC_ALB_TAU / (sum(sg) / 3.0)
        malb = [round(x, 4) for x in norm1([math.exp(-a_eff * (sg[c] - min(sg))) for c in range(3)])]
        vm = json.loads(json.dumps(ss["volume_material"]))
        vm["_note"] = "Derived from water_light with the Safe Shallows relation (src/tools/sn1_preset_from_anchor.py step 3). UNTESTED first guess."
        vm["scalars"]["WaterFogDistance"] = wl["WaterFogDistance"]
        vm["scalars"]["WaterFogDistanceRcp"] = 1.0 / wl["WaterFogDistance"]
        vm["vectors"]["BiomeExtinctionColorDirectionalLight"] = mext + [1.0]
        vm["vectors"]["BiomeExtinctionColorSkylight"] = mext + [1.0]
        vm["vectors"]["BiomeAlbedo"] = malb + [1.0]
        vm["vectors"]["BiomeEmissive"] = [float("%.6g" % x) for x in em[:3]] + [1.0]
        eff = (s["sunlightScale"] + s["ambientScale"] / 1.5) / 2.0
        eff_f = max(eff, 2.0 ** -3)
        pp = dict(ss["post_process"])
        pp["_note"] = ("First guess (UNTESTED): bias = 2.4 + log2(eff), eff = (sunlightScale %.3g + ambientScale %.3g / 1.5) / 2 = %.3g (floor 2^-3); "
                       "leaking = 0.27 * eff (0 when eff = 0). SN1 sunlightScale/ambientScale have no per-biome SN2 parameter; this is the nearest." % (
                           s["sunlightScale"], s["ambientScale"], eff))
        pp["auto_exposure_bias"] = round(2.4 + math.log2(eff_f), 3)
        pp["lumen_skylight_leaking"] = round(0.27 * min(eff, 1.5), 3) if eff > 0 else 0.0
        if biome in BIAS:
            pp["auto_exposure_bias"] = BIAS[biome]
        if biome in BLEND_CM:
            pp["blend_radius"] = BLEND_CM[biome]
            wl["BiomeBlendDistanceXYAndZ"] = [BLEND_CM[biome], 100.0]
        mus, amb = AUDIO.get(biome, (None, None))
        out = {"biome": biome,
               "_note": "First-guess preset (UNTESTED %s): SN1 key '%s' in WaterBiomeManager.biomeSettings, formula v1 + Safe Shallows anchor correction, see src/tools/sn1_preset_from_anchor.py. Keys starting with _ are comments." % ("2026-11-30", biome),
               "sn1_settings": {k: s[k] for k in ("absorption", "scattering", "murkiness", "emissive", "emissiveScale", "sunlightScale", "ambientScale", "startDistance")},
               "water_light": wl, "volume_material": vm, "post_process": pp,
               "audio": {"_note": "Not stamped yet (needs a UWEMusicVolume actor). TODO: pick the fitting stock DA_Music_*/DA_Ambience_* asset; null = none chosen yet.",
                         "music": mus, "ambience": amb}}
        path = os.path.join(REPO, "src", "modkit", "biomes", biome + ".json")
        print(biome, "WL ext", wl["BiomeExtinction"], "sky", wl["BiomeExtinctionSkylight"], "alb", wl["BiomeAlbedo"], "fog", wl["WaterFogDistance"],
              "| MIC ext", mext, "alb", malb, "| bias", pp["auto_exposure_bias"], "leak", pp["lumen_skylight_leaking"])
        if not a.dry:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(out, f, indent=1)
                f.write("\n")
            print("wrote", path)


if __name__ == "__main__":
    sys.exit(main())
