# SN2 underwater light: how sun and sky are attenuated, and how to reproduce SN1's per-channel look

Question (2026-11-28): which SN2 mechanism reproduces SN1's per-channel sunlight depth attenuation (SN1 side: `research/sn1/lighting.md`), and how to set it at source in L_SN2World so the Safe Shallows ravine walls come out dark teal instead of orange-brown. Static-analysis conversation `<Workspace>/static_analysis/20261128_185045_sn2_sun_depth_attenuation` (only turn 1 produced output; the `context-compactor` mod, deleted 2026-12-06, ended analyst turns past about 220k tokens, see `research/process/static_analysis.md`). Everything it said is **UNTESTED (static analysis 2026-11-28)**; file reads are marked VERIFIED.

## SN2 sun and sky attenuation underwater — OPEN (2026-11-28)

### Mechanism (best reading; the existence of the parts is VERIFIED)
- **SN2's shipping engine is modified and has its own water-lighting renderer path.** VERIFIED (2026-11-28, strings of `Subnautica2-Win64-Shipping.exe`):
  - engine show flags `UWEWaterLighting`, `UWEWaterCaustics`, `UWEWaterExtinctionView`, `UWEWaterExtinctionDirectionalLight`, `UWEWaterExtinctionSkylight`, `UWEWaterFogReflection`, `UWEWaterFogVolumeDebug`, `UWESkylightDebug`; View uniform members `EnableWaterLighting` ... `EnableWaterExtinctionSkylight`;
  - uniform buffer `FUWEWaterParameters`: `WaterBounds*`, `BaseHeight`, `WaterFogBounds*`, `WaterSurface*`, `WaterExtinctionDirectionalLight`, `WaterExtinctionSkylight`, `WaterScattering_BaseHeight`, `WaterEmissive_DirectionalLightAngleBias`, `WaterNeutralColorStrength`, `WaterFogDistanceRcp..StartDepthBias..NeutralStrengthFar`, `WaterBloomExtinction`, `WaterSkylightTint`, `WaterBodyBlend`, `WaterFogCount`, `WaterSurfaceCount`;
  - debug view `Debug.DrawDebugWaterTransmittance`, cvar `r.UWESkylightLeakingPrototypeAbsorption`, MPC `/UWEWater/Materials/MPC/MPC_Biome`, NPC `/UWEWater/VFX/NPC_Biome`; the modkit engine copy documents the same layout (`<ModkitDir>/UE_5.6_SN2/Engine/Source/Runtime/Engine/Public/SceneView.h` L1117-1167).
- **Reading (inference):** sun and sky light on a lit surface are multiplied by a water transmittance from 2 view slots (inner / outer body, `WaterBodyBlend`), filled by `UUWEBiomeTrackerSubsystem` from the regions' `BiomeVolumeComponent.WaterLightSettings` (`BiomeExtinction`, `BiomeExtinctionSkylight`, `BiomeExtinctionScaleDirectionalLight/Skylight` 12.5 / 17.5, `DirectionalLightAngleBias`, `StartDepthBias*`, `BiomeNeutral*`). Working assumption A: `T_c(d) = BiomeExtinction_c ^ (d / Scale)`, d in metres. UNTESTED (formula only in shader bytecode).
- **The MIC values do NOT drive surface light.** `BiomeExtinctionColor*` live in the Volume-domain `M_OceanVolume` (fog in-scatter only, `research/sn2/l_sn2world_water.md`); the tuned MIC (0.40,0.92,0.97) left sand at 51 m red (R 185). VERIFIED (2026-11-28, shots).
- Sun settings are identical in both maps. **VERIFIED (2026-11-28, UE4SS.log `UWPROBE uw DIRLIGHT`, runs `20261127_170201_uwprobe_lmain`, `20261127_170840_uwprobe_sn2`):** SunDirectionalLight intensity 7.5, white, 6500 K, IndirectLightingIntensity 2, light function `MID_MI_LF_CausticsLightFunction_v2` (caustics only), `bEnableLightFunctionOnLumen` false; SkyLight 1.25 white. Nothing in the sky actor tints the sun with depth.

### Numbers vs SN1 (computed 2026-11-28, assumption A)
SN1 sun transmittance `exp(-0.25 sigma d/cos)` at 49.7 m is (0.059, 0.622, 0.890); with SN1's camera-distance colour-correction term `cc = exp(-(dist*0.1 + d_sun*0.0002))` the effective T at the ravine is (0.157, 0.707, 0.889). Converted to region values (T^(12.5/49.7), skylight scale 17.5):
- **sn1 (too strong)**: BiomeExtinction (0.4917,0.8876,0.9712), Skylight (0.3702,0.8462,0.9599); ravine red killed (R 1-6 vs SN1 24-34).
- **cc**: (0.628,0.9165,0.9708) / (0.521,0.885,0.9594). **mid** (hand-picked): (0.55,0.90,0.97) / (0.45,0.87,0.96).
- Region baseline in this map: (0.9072,0.9452,0.9550) / (0.6000,0.7607,0.8000).
The 42 SN1 boxes (formula v1) are volType 0 (Brush) at runtime and probably not tracked; do not rely on them.

### In-game tests (hidden, engine input; verbs in `research/code/autotest_verbs_water.md`)
Writes go through `BP_UWEOceanBiomeRegionActor_C_3.BiomeVolumeComponent.WaterLightSettings` (the only ocean region). Metrics: `samples.py` `stats` style, full 1920x1080 frame L = luma, B/R = mean B over mean R; floor crop x .4-.6, y .8-.95; wall crop x .05-.25, y .4-.6; sky crop x .4-.6, y .02-.15.
- **The write holds. VERIFIED (2026-11-28, UE4SS.log `WLS wls_set` lines, runs `20261128_201630_wls`, `20261128_222916_wls2`):** read-back immediately and after 3 s equals the written values (no per-tick overwrite). Pawn positions VERIFIED (`manifest.tsv`): ravine (4190, 10850, -5050.7), natures_table (8376, -14108, -1174.7).
- **WaterLightSettings is the lever for the colour of lit surfaces. VERIFIED (2026-11-28, shots of run `20261128_201630_wls`):**

| Shot (run 201630, EV -2 ravine / 0 nt) | frame L | B/R | floor RGB | wall RGB |
|---|---|---|---|---|
| SN1 ravine | 45.5 | 1.50 | 24,68,78 | 34,45,35 |
| rav_base | 37.0 | 1.85 | 22,53,44 | 22,28,29 |
| rav_ext (0.02,0.5,0.9) | 11.6 | 2103 | 0,17,58 | 0,4,16 |
| rav_sn1 | 33.1 | 14.0 | 6,49,60 | 1,15,16 |
| SN1 natures_table | 143.6 | 2.30 | 129,170,141 | 56,147,226 |
| nt_base | 146.1 | 2.09 | 71,129,137 | 86,169,195 |
| nt_sn1 | 139.5 | 2.78 | 45,126,140 | 63,166,198 |
| nt_sn1_nofog (`fogab off`) | 47.3 | 0.94 | 136,117,74 | 46,35,27 |

  rav_sn1 = dark teal-green, red gone; rav_ext near black navy. nt shots: the same milky pale-cyan haze at 12 m, the table only a faint darker shape; ext/sn1 only darken and blue-shift the seabed.

#### Run `20261128_222916_wls2` (7 waypoints, 1 attempt; ravine EV -2, nt EV 0; installed pak 22:11, so its baseline differs from run 201630)
Fog this run (`fogread`): density 0.01110, falloff 0.02551, albedo (202,222,242), ExtinctionScale 1, vol true (the density is weather-driven, see `sn2_water_fog.md`).

| Shot | frame L | B/R | mean RGB | floor RGB | wall RGB |
|---|---|---|---|---|---|
| SN1 ravine | 45.5 | 1.50 | 29,51,44 | 24,68,78 | 34,45,35 |
| rav_cc | 64.4 | 3.12 | 21,77,66 | 5,90,87 | 17,36,23 |
| rav_mid | 73.9 | 3.37 | 22,89,75 | 27,127,112 | 12,45,29 |
| SN1 natures_table | 143.6 | 2.30 | 83,157,191 | 129,170,141 | 56,147,226 |
| nt_base | 160.2 | 2.45 | 78,182,190 | 133,189,155 | 69,199,210 |
| nt_cc | 159.4 | 2.71 | 71,182,192 | 114,188,157 | 63,198,210 |
| nt_cc_density0 | 89.4 | 0.87 | 95,88,83 | 208,189,145 | 86,71,56 |
| nt_cc_voloff | 140.2 | 1.38 | 117,145,161 | 208,189,145 | 101,131,167 |

- **VERIFIED (2026-11-28, shots `<run>/shots/00..06`):** rav_mid = bright pale-mint floor patch, dark green walls; R matches SN1 (27 vs 24) but G/B and frame L are about 1.6x too high; `cc` over-kills floor red (R 5), rejected. nt_cc is almost identical to nt_base (haze, teal rock). density0 and voloff both remove the haze (orange sand/rock, navy or sky-blue water above), but both also switch off the whole volumetric pipeline incl. the water volume (`research/features/sn2_water_fog.md` section 2), so they do NOT prove the veil is the sky fog.
- Pose failure: waypoints 6-7 were not teleported (driver guard `wi < 5`, fixed to `if ENG or wi < 5`); sh_cc was the natures_table pose and is INVALID.

### At-source change (APPLIED 2026-11-28) and verification run `20261128_235137_wlsverify`
- **Applied. VERIFIED (2026-11-28, editor read-back from disk after save):** ocean region actor `BP_UWEOceanBiomeRegionActor_C` `BiomeVolumeComponent.WaterLightSettings`: `BiomeExtinction` (0.55,0.90,0.97,1) and `BiomeExtinctionSkylight` (0.45,0.87,0.96,1), every other field untouched (L_Main shipped values were (0.9072,0.9452,0.9550) / (0.6000,0.7607,0.8000)). `WATER_LIGHT_SETTINGS` in `src/modkit/scripts/sn2world_map.py` carries the same values, so a rebuild matches.
- **Recipe:** editor open (`launch_editor.sh`), then `ue_run.py -c "import os; os.environ['SN2_WATER_LIGHT_MODE']='apply'; exec(open(r'<abs path of src/modkit/scripts/sn2world_water_light.py>').read())"` (mode `check` is the default and read-only); script loads the map fresh, touches only the region actor (struct route `get_editor_property` chain worked first try), saves, reloads, reads back, prints `RESULT PASSED`. Then `SN2_ALLOW_ATTACH_ABORTS=1 bash src/modkit/tools/cook_install.sh SN2EmptyWorld 2` (exit 0). Do not rebuild the map with `sn2world_map.py` (other sessions patch L_SN2World).
- **Cooked values in game. VERIFIED (2026-11-28, run `20261128_235137_wlsverify`, `wls_read` at all 3 waypoints, no `wls_set` in the plan):** the new values are read at runtime. All 3 waypoints teleported (TELEPORT 1-3, manifest pawn positions match).
- **Metrics (fixed exposure: ravine EV -2, others EV 0, sun SN1 elevations; fog density this run 0.10928, LOGGED `fogread`):**

| Shot | frame L | B/R | mean RGB | note |
|---|---|---|---|---|
| SN1 ravine | 45.5 | 1.50 | 29,51,44 | floor 24,68,78 |
| wls2 rav_mid (runtime wls_set, same values) | 73.9 | 3.37 | 22,89,75 | floor 27,127,112 |
| wlsverify rav_ev2 | 32.8 | 10.94 | | floor 2,50,58 |
| SN1 natures_table | 143.6 | 2.30 | 83,157,191 | |
| wlsverify nt_ev0 | 134.1 | 3.86 | 47,155,181 | |
| SN1 small_hill | 136.0 | 1.64 | | |
| wlsverify sh_ev0 | 103.5 | 2.48 | | |

- **Shots. VERIFIED (2026-11-28, `<Workspace>/autotest/20261128_235137_wlsverify/shots/`):** `00_rav_ev2_k0.png` 51 m: a bright mint-green sunlit floor patch and a lit wall slab inside a dark navy-green ravine, almost no red anywhere, the rest of the frame near black; "Loading Shaders" overlay visible top left. `01_nt_ev0_k0.png` 12 m: blue water above with surface glare, sandy rock mass in green-olive tones (red low), no milky haze this run. `02_sh_ev0_k0.png` 3 m: green-yellow seabed and rock terraces with hard dark shadows, blue water behind; sand reads olive, SN1 reference is warmer.
- **Result vs wls2 (OPEN finding):** nt and sh are in the SN1 range on brightness but red is low (B/R 3.86 vs 2.30, 2.48 vs 1.64). The ravine does NOT reproduce wls2 rav_mid: it is much darker and bluer (L 32.8 vs 73.9, floor R 2 vs 27). Untested candidates: baseline change from other sessions' map edits before the 23:51 cook, runtime fog density differing per run (0.109 vs 0.0111 in wls2), `wls_set` at runtime in wls2 differing from the cooked load path, first waypoint shader warm-up (6 s preWait, overlay visible). Needs a repeat run with a different waypoint order or fog read-back before tuning. Update 2026-11-29: ravine difference explained by weather, see `sn2_water_fog.md` "fogtest results".

### Other levers (not applied)
- Note (2026-11-29): every "EV" figure in this file was measured as fixed EV on the pawn component + the volume bias 2.4 still active (fixed EV 0 + volume bias 2.4), not bias 0; the baked map uses min=max=0 and bias 2.4 (`sn2_water_calibration.md`). Fixed exposure (`SN2_ExposurePPV` min = max brightness; EV about 0 shallows, about -2 to -2.7 ravine; user decision 2026-11-28: no depth-driven exposure); fog: `research/features/sn2_water_fog.md` section 3; if walls stay orange the SN2 rock/sand albedo (`MI_CG_RockSmooth_01a_Triplanar`) needs a darker neutral MIC. Not recommended: sun light function (caustics only), Lua MID writes (grey the scene, `research/features/biome_look.md`).

### What stays uncertain / failures
- calib2 (2026-11-29, run `20261129_014404_calib2`, weather pinned to DA_Clear, VERIFIED): SN1-derived green/blue (A) vs cooked values (B) differ <1 % at nt/sh and make the ravine darker and bluer (L 28.2 vs 31.1 at EV0); writing all 43 regions equals ocean-only. Keep B. At EV 0: ravine L -32 %, nt +9 %, sh +22 % vs SN1. Details: `sn2_water_calibration.md` "calib2 results".
- calib3 (2026-11-29, run `20261129_015517_calib3`, VERIFIED): `LumenSkylightLeaking` on the pawn BasePostProcess lifts the ravine (+48 L per 1.0; 0.25 gives L 44.3 vs SN1 45.5, walls dark teal-olive, shadows kept) and barely changes nt/sh; 0.5 overshoots and flattens shadows. Ravine leak-0 repeat drifted 27.0 -> 30.0. Details: `sn2_water_calibration.md` "calib3 results".
- Red sweep with sky veil off (run `20261129_013145_redsweep`, Misty weather, `wls_set` on the ONE ocean region): ravine B/R at EV-1 3.37 / 1.68 / 1.15 for red 0.65 / 0.75 / 0.85 (SN1 1.50), nt and sh barely react (nt B/R 2.80-2.58, sh 1.38-1.28). VERIFIED (2026-11-29, metrics + viewed shots). Details and the EV discussion: `research/features/sn2_water_calibration.md` "redsweep results".
- small_hill measured in run `20261129_012154_fogtest` (`sh_clear`): L 115.3, B/R 1.93 (SN1 136.0 / 1.64); the driver teleport fix held (11 TELEPORT lines). VERIFIED (2026-11-29, shot `10_sh_clear_k0.png`: 3 m, green-yellow rock terraces, blue water behind, hands visible).
- Units and formula of `BiomeExtinctionScale*`; whether the transmittance also reaches the volumetric fog and Lumen sky fill; which volume owns the two view slots in L_SN2World; who sets the fog density at runtime (ANSWERED 2026-11-28: `BP_UWESky_C::UpdateWeather` from the random weather, `research/features/sn2_water_fog.md` section 1); `DirectionalLightAngleBias` / `StartDepthBias*` semantics; L_Main deep-region values.

## Dead ends
- FAILED (2026-11-28) treating the MIC `BiomeExtinctionColor*` as the surface sun attenuation: the tuned MIC (0.40,0.92,0.97) left the sand at 51 m red (R 185).
- FAILED (2026-11-28) the sun's light function as an attenuator: its parameter list holds caustics only (`research/features/caustics.md` "Mechanism").
- FAILED (2026-11-28) the SN1-derived sun rates as region values (`sn1` 0.4917.. and `cc` 0.628..): both over-kill ravine floor red (R 1-6 and 5 vs SN1 24).
