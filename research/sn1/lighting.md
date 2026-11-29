# SN1 underwater lighting: why the shallow_ravine view is dark

Static-analysis conversation `<Workspace>/static_analysis/20261128_164118_sn1_ravine_darkness` (1 turn, $8.76, Opus; files in its `work/`: `scripts/sn1_light_eval.py`, `out/split/fog/*.glsl`, `out/split/deferred/*.glsl`, `out/main_mb.txt`, `out/profile_raw.txt`). **Everything it says is UNTESTED (static analysis 2026-11-28)** unless a line says VERIFIED/LOGGED with its own evidence. SN2 side: `research/features/biome_look.md`, `research/features/sn2_water_lighting.md`; sample poses and SN1 settings dump: `research/features/biome_shallows_boxes.md`.

## How SN1 darkens the ravine
Shot: SN1 camera (108.65, -49.68, 41.92), 49.7 m deep, sun about 83 deg elevation, dayScalar 0.472.

### Answer (ranked)
1. **High sun + shadow + ambient-only fill (UNTESTED; code evidence high, that it explains this shot medium).** SN1 renders deferred; Unity ambient is zero (`Main.unity` RenderSettings `m_AmbientMode 3`, colours 0, no GI bounce). A pixel the sun cannot reach gets only `lerp(_UweBottomAmbient,_UweTopAmbient, N.y*0.5+0.5) * ambientScale(1.5) * S(0.7) * T`; a sunlit pixel gets `0.904 * N.L * S * T * caustics`. With the sun 83 deg up, a vertical wall has N.L about 0.12 even unshadowed, under an arch it is in shadow: 7-10x less light than the sunlit floor (analyst figure), at any depth.
2. **Fixed exposure (UNTESTED, high).** `Hidden/Waterscape/ColorCorrection`: `out = clamp(2 * Exposure * linearHDR)` (Exposure 1.0). No eye adaptation, no tonemapper, colour grading off (`options.bin` ColorGrading 0), camera HDR on. A dark place stays dark.
3. **Depth attenuation T on sun and ambient, mostly red (UNTESTED, high; constants serialized in main.unity, equal to the live dump).** Worth about -30 % luma on a shadowed wall between 3 m and 49.7 m, almost all red.
4. **No fog in front of near walls (UNTESTED, high).** In-scatter starts at `startDistance` 25 m; walls are 3-20 m away. Far-water fog colour is sRGB (60,146,255) at 3 m and (10,119,254) at 49.7 m (luma 133 vs about 101).
5. **Post AO (UNTESTED, medium).** PPv1 AO on via `aoQuality` 3: intensity 1, radius 0.5. Bloom 0.2 / threshold 0.9: small.
6. Cave atmosphere volumes: ruled out for the near walls (below).

### Formulas (UNTESTED; shaders `Internal-DeferredShadingCustom` and `Hidden/WaterscapeFog` decoded from the bundles)
- Settings per voxel: `sigma = (absorption + scattering) * murkiness/100` = (0.22716, 0.03816, 0.00936) per m for safeShallows; `sigma_s` = 0.00216; `S = sunlightScale * waterTransmission` = 1 * 0.7; ambient factor `ambientScale` 1.5 (cave: 1).
- Sun (deferred pass, read at the PIXEL's world position): `d_sun = depth / cos(sun zenith)`; `sigma_k = sunAttenuation(0.25) * sigma`; `sigma_eff = sigma_k + cc * (min_rgb(sigma_k) - sigma_k)`; `T = exp(-d_sun * sigma_eff)`; sun term = `shadow * caustics * S * T`. Caustics (light cookie, size 10) only where P.y < 0. `cc` = `exp(-(dist_camera_to_pixel * 0.1 + d_sun * 0.0002))`: grey attenuation near the camera, per-channel beyond about 30 m.
- Ambient = hemisphere colour `* ambientScale * S * T`.
- Fog: `L = min(viewDist, distance to surface along ray) - startDistance`; if L > 0 `out = scene*e^(-sigma*L) + P*sigma_s*(SunLin*70 + TopAmb)*S*integral(...) + emissive*(1-e^(-sigma*L))/sigma`; Henyey-Greenstein g = -0.3; fog sun term has no shadow lookup; reads settings at the camera's voxel.
- T at a pixel 10 m away, sun 83.3 deg (`scripts/sn1_light_eval.py`): 3 m depth T (.895,.979,.993), 11 m (.665,.926,.974), 49.7 m (.157,.707,.889). Sun x0.7*T at 49.7 m: .11/.49/.62. Ambient x1.05*T: .16/.74/.93. At 30 m distance and 49.7 m depth red T = 0.067.

### Shadows (UNTESTED; high unless marked)
- User options High: shadows 50 m, 4 cascades. One directional light `AtmosphereDirector/defaultLights/SunAndCaustics` (soft shadows, strength 1, carries the shadow map AND the caustics cookie). Terrain chunks cast shadows; every opaque surface receives them. Sun elevation: dayScalar 0.472 = Timeline 11.55 h, elevation about 83.3 deg.

### Cave atmosphere volumes: RULED OUT for the near walls
**VERIFIED (2026-11-28, raw bundle bytes in `<SN1Dir>` `StreamingAssets/aa/StandaloneWindows64/caves*.prefab_*.bundle`):** `Caves*` volumes have `overrideBiome` `safeShallows_Cave` (sunlightScale 0.02), fog 15/75 m, `fadeDefaultLights` 0; the nearest centres are 38 m and 42.5 m from the ravine camera; the volume is read at each pixel's own position, so only pixels inside darken. Camera inside none (analyst check of 107 loaded volumes; caveat: dump taken about 60 m away). `biome` = safeShallows in the capture (LOGGED 2026-11-26).

### Measured from the shot PNGs (VERIFIED 2026-11-28, pixel means over hand-picked regions of `samples/safeShallows/*/{SN1,SN2}/shot.png`; luminance 0.299R+0.587G+0.114B)
| Region | SN1 RGB (L) | SN2 RGB (L) | SN2/SN1 L |
|---|---|---|---|
| ravine sunlit floor patch | (57,129,119) (106) | (185,211,145) (196) | 1.85 |
| ravine left / right wall | (38,46,33) (42) / (22,30,21) (26) | (107,58,34) (70) / (90,78,51) (78) | 2.2 |
| ravine window (fogged far wall) | (23,91,98) (71) | (89,211,181) (171) | 2.4 |
| ravine frame mean / 5-50-95-99 pct | 43 / 12-41-82-143 | 110 / 57-96-214-223 | 2.5 |
| natures_table far water (11 m) | (57,149,233) (131) | (136,190,191) (174) | 1.33 |
SN1 sunlit floor / wall = 2.5-4x; SN2 = 2.6x. SN2 terrain shadows work (sharp arch shadow on the floor, picture inspected 2026-11-28). SN2 far water B/R 1.0 vs SN1 4.1.

### Diagnostic runs: SN1 sun and fixed exposure in SN2 (2026-11-28; in-memory only, nothing shipped changed)
Harness: `samples.py plan --sun [--ppx ev=X]`, verbs `tod`, `sunread`, `sunrot`, `ppx` in `src/mods/SN2AutoTest/data/sundiag.lua` (plan fields `pre`, `preWait`, `sunlog`).
- SN2 sun arc in L_SN2World peaks at 51.31 deg (12:00), intensity constant 7.5, white (run `20261128_181448_sundiag`, **VERIFIED**, table `src/tools/sn2_sun_table.json`). SN1 elevations of the samples: natures_table 67.8, shallow_ravine 83.3, small_hill 85.1 deg; `sunrot` rotates `SunLightComponent` in memory (**LOGGED**).
- With SN1's sun (`20261128_181919_samples`) the ravine gap and the milky yellow-green cast stay (luminance now -> SN1: natures_table 174 (144), shallow_ravine 116 (46)): **the sun elevation is not the lever (VERIFIED, compare.png)**.
- Fixed exposure via `ppx` (BasePostProcess priority 100, min = max brightness, bias 0; EV units, LOWER = BRIGHTER; EV 8-14 black): `20261128_184237_sundiag3` central-crop luminance natures_table ev -2/0/2/4 = 211/144/44.5/9.9, shallow_ravine = 61.7/17.2/44.1/9.5 (ev0 ravine value non-monotone, probably a transient). At fixed exposure natures_table ev 0 = 144 = SN1 but murky green-teal; ravine ev -2 (62) has dark brown/orange walls, green sand. **Fixed exposure fixes brightness only (VERIFIED, shots); the hue is the open part.**
- Indirect light test (`ppx ind=0 / 0.3`) INCONCLUSIVE (wrong pose); re-run needed. The cheat toast "Time of day set to" shows in the HUD of shots after `tod` (cosmetic).

### Tests that would confirm the SN1 side (UNTESTED; needs the heavy lock and new SN1Inspector verbs, no generic get/set exists)
At the ravine pose read `Shader.GetGlobalFloat("settingsSampleDistance")`, `_UweTopAmbientColor`, `_UweBottomAmbientColor`, `_UweFogLightColor`, `QualitySettings.shadowDistance`, `RenderSettings.ambientProbe`, `ambientOcclusion.enabled`, sun intensity/colour; re-capture with `shadowDistance = 0` (analyst: walls brighten 7-10x), AO off, `WaterscapeVolume.sunAttenuation = 0` (red returns).

### SN2 reproduction
Moved to `research/features/sn2_water_lighting.md` (SN2's own engine-level sun/sky water extinction, the proposed ocean-region values from this file's sigma, the test plan). Older "where SN2 differs" / "recommended reproduction" text: `<Workspace>/reports/20261128_lighting_md_dropped_sections.md`.

### Not decoded / gaps
`settingsSampleDistance` inferred 0; which scene supplies RenderSettings at runtime; AO strength; shadow fade and cascade blend (native); `DayNightLight` could override the sun intensity; MarmosetUBER / SkyApplier; WaterSunShafts; LensWater; BiomeMapLookup `_Modifier`; rock albedo assumed (0.3,0.3,0.25).

### Dead ends
- FAILED (2026-11-28) cave/atmosphere volumes as the cause of the dark near walls: camera and near walls are outside every volume.
- FAILED (2026-11-28) depth-driven fog darkening as the main cause: SN1 fog starts at 25 m, its colour only drops from luma about 133 (3 m) to 101 (49.7 m).
- FAILED (2026-11-28) matching SN1's sun elevation in SN2 as the fix (run `20261128_181919_samples`).
- Tool note: `python -I` cannot import UnityPy (user-site package); the analyst used `sys.path.append(site.getusersitepackages())`.
