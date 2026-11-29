# SN2 water calibration runs (redsweep, calib2, calib3)
Tables and results of the in-game calibration sweeps. Background and fog mechanism: `sn2_water_fog.md`; extinction model: `sn2_water_lighting.md`. Moved here from `sn2_water_fog.md` 2026-11-29 to keep that file under the size limit.

## redsweep results (2026-11-29, run `20261129_013145_redsweep`, DONE first launch, 17 shots)
Setup: sky fog veil off by `fogset VolumetricFogExtinctionScale=0` once at warm-up; `wls_set` BiomeExtinction (R, 0.90, 0.97) / Skylight (R-0.10, 0.87, 0.96) on `BP_UWEOceanBiomeRegionActor_C_3`; sun elevations 83.30 / 67.84 / 85.06 held; weather was Misty (fog density 0.0326), NOT comparable in absolute brightness with fogtest (0.1033).
- **Ext-scale 0 held all run: VERIFIED (2026-11-29, 17 `fogread` lines):** `VolumetricFogExtinctionScale=0.00000`, `FogDensity=0.03258` at every waypoint.
- **EV direction: VERIFIED (2026-11-29, metrics):** lower `ppx ev` is BRIGHTER (nt L 158 at EV 0 -> 194 at EV -1; ravine L 53 at EV -1 -> 88 at EV -2).
- Metrics (same crop method; SN1: ravine L 45.5 B/R 1.50, nt 143.6 / 2.30, sh 136 / 1.64):

| R | Shot | L | B/R | floor | wall | top |
|---|---|---|---|---|---|---|
| 0.65 | rav EV-2 | 75.0 | 2.45 | 104 | 38.8 | 49,160,138 |
| 0.65 | rav EV-1 | 48.8 | 3.37 | 56 | 18.7 | 17,110,91 |
| 0.65 | nt EV0 | 157.2 | 2.80 | 168 | 169 | 130,214,244 |
| 0.65 | nt EV-1 | 193.7 | 1.86 | 198 | 206 | 136,224,250 |
| 0.65 | sh EV0 | 165.3 | 1.38 | 183 | 136 | 50,196,218 |
| 0.75 | rav EV-2 | 88.3 | 1.36 | 103 | 59.8 | 80,170,145 |
| 0.75 | rav EV-1 | 53.0 | 1.68 | 61 | 30.0 | 36,118,94 |
| 0.75 | nt EV0 | 158.0 | 2.68 | 170 | 169 | 100,200,241 |
| 0.75 | nt EV-1 | 194.5 | 1.81 | 199 | 206 | 147,227,250 |
| 0.75 | sh EV0 | 166.3 | 1.34 | 188 | 136 | 52,197,218 |
| 0.85 | rav EV-2 | 92.2 | 1.00 | 111 | 65.1 | 97,168,144 |
| 0.85 | rav EV-1 | 56.0 | 1.15 | 65 | 33.1 | 50,117,93 |
| 0.85 | nt EV0 | 158.1 | 2.58 | 171 | 170 | 129,215,244 |
| 0.85 | nt EV-1 | 195.2 | 1.76 | 200 | 207 | 167,232,251 |
| 0.85 | sh EV0 | 167.5 | 1.28 | 186 | 138 | 53,196,218 |
| 0.55 (cooked) | nt EV0 | 160.9 | 2.54 | 168 | 169 | 109,206,242 |

- **Shots viewed (VERIFIED 2026-11-29, `redsweep/shots`):** `07_r75_rav_evm1` 51 m: cave mouth with mint-cyan sunlit floor patch, teal water through the opening, walls dark olive-green with a faint brown/red cast (not dark teal); `02_r65_rav_evm1`: walls near-black green, the whole frame more blue-green, closest to dark teal but too dark/saturated; `12_r85_rav_evm1`: walls clearly brown-orange/red, cave water paler (red leaks, wrong for SN1). `08_r75_nt_ev0` 12 m: saturated cyan-blue water, clean sky-blue top, turquoise rock arch and sand, light haze at the horizon, no milky veil; `10_r75_sh_ev0` 3 m: yellow-sand foreground, turquoise rocks, vivid light-blue water behind, strong caustic ripples, no white veil. All shots keep a "Loading Shaders" overlay (360-4,210 shaders).
- **R barely moves nt and sh** (nt B/R 2.80 -> 2.58, sh 1.38 -> 1.28 over R 0.65 -> 0.85; baseline 0.55 gives 2.54 at nt, so the nt trend is not monotonic: 0.55 baseline is a different warm-up/weather). Only the ravine responds strongly (B/R at EV-1: 3.37 / 1.68 / 1.15). Caveat: `wls_set` writes ONE ocean region (`oceanRegions=1`) while ENVPROBE lists many `BP_UWEWaterBiomeRegionActor_C_*` with BiomeExtinction (0.797,0.963,0.991) / Skylight (0.304,0.831,0.956) that it does not touch; the response at nt may be limited by them (UNTESTED).
- **Recommendation (a) red:** R = 0.75 (ravine B/R 1.68 at EV-1, 1.36 at EV-2 vs SN1 1.50; 0.65 too blue, 0.85 too red). (b) one fixed EV: no single EV fits all three. Lower EV brightens; nt (+10 % at EV 0) and sh (+22 % at EV 0) are already brighter than SN1, the ravine (+16 % at EV-1) is brighter at EV-1 and would be about 32 at EV 0 (extrapolated by x1.67 per EV, UNTESTED, about -30 % vs SN1). EV 0 is the least-bad measured compromise: nt L 158 (+10 %), sh 166 (+22 %), ravine about 32 (-30 %, not measured). At EV -0.5 (extrapolated) ravine about 41 (-10 %) but nt about +22 %, sh about +34 %. The nt/sh excess is probably the Misty-vs-CloudyA weather and unsimulated SN1 sky/exposure; a pinned weather is needed before fixing the number.

## calib2 results (2026-11-29, run `20261129_014404_calib2`, result EXITED = plan finished, game quit to lobby; 15/15 shots, 1 attempt, 0 crashes)
- **Weather pin WORKS: VERIFIED (2026-11-29, log `WLS weather CHECK` lines + 15 `weather read` lines all `current=DA_Clear next=DA_Clear fogDensity=0.0111...`).** Warm-up started at CloudyB. m1 (cheat manager `EnableWeather(false)`/`SetCurrentWeather`/`SetNextWeather` + `UpdateWeather`) left CloudyB. m2 (`WeatherSyncComponent.CurrentWeatherOverride`/`NextWeatherOverride`/`TransitionAlphaOverride`) left current=CloudyB but forced density 0.01 / falloff 0.026 (a fog-only override). **m3 (write `WeatherSyncComponent.CurrentWeather`, `.NextWeather`, `.TransitionAlpha=0`, then `sky:UpdateWeather()`) set current=next=DA_Clear and held for the whole run.** Use `weather Clear auto` in warm-up (tries m1, m2, m3 and stops at the first that reads back right).
- Weather did NOT explain the earlier 35 % swing: nt_ext0 under Clear is L 157-158 at EV 0, the same as redsweep (Misty, 158-161). fogtest's 118 (CloudyA) was the odd one out.
- Metrics (frame L / B/R; floor, wall, top RGB; SN1 refs ravine 45.5/1.50, nt 143.6/2.30, sh 136/1.64). Candidate A = BiomeExt (0.75,0.9165,0.9708) Sky (0.65,0.885,0.9594); control B = (0.75,0.90,0.97)/(0.65,0.87,0.96).

| shot | L | B/R | floor | wall | top |
|---|---|---|---|---|---|
| A rav EV0 | 28.2 | 2.93 | 11,42,36 | 7,11,6 | 11,72,56 |
| A rav EV-0.5 | 38.9 | 2.62 | 16,56,47 | 10,16,9 | 17,92,70 |
| A rav EV-1 | 48.7 | 2.32 | 21,73,64 | 16,23,13 | 28,114,91 |
| A nt EV0 / -0.5 | 158.2 / 179.6 | 2.69 / 2.07 | 122,188,158 / 142,198,174 | 64,198,211 / 92,215,224 | 104,204,242 / 117,215,247 |
| A sh EV0 / -0.5 | 167.3 / 186.1 | 1.33 / 1.27 | 181,190,150 / 194,202,168 | 92,155,111 / 120,180,139 | 53,198,219 / 80,215,231 |
| B rav EV0 / -0.5 | 31.1 / 39.9 | 2.07 / 1.92 | 12,42,35 / 16,55,47 | 16,14,8 / 23,20,11 | 15,75,58 / 23,95,73 |
| B nt EV0 / -0.5 | 157.1 / 177.4 | 2.72 / 2.17 | 119,185,156 / 144,199,175 | 63,197,210 / 91,214,224 | 127,215,245 / 150,227,249 |
| B sh EV0 / -0.5 | 166.2 / 185.4 | 1.33 / 1.27 | 181,188,147 / 195,202,169 | 91,154,109 / 118,177,137 | 52,197,219 / 78,215,231 |
| A all-regions nt EV0 | 158.7 | 2.66 | 125,188,157 | 63,198,211 | 95,199,241 |

- **SN1 green/blue (A) does not fix the ravine:** ravine:shallows ratio at EV0 is 1:5.9 (A) and 1:5.3 (B) vs SN1 1:3.0 (45.5:136); A is darker AND bluer in the ravine (B/R 2.93 vs 2.07 at EV0; SN1 1.50). nt and sh differ <1 % between A and B. VERIFIED (2026-11-29, shot metrics). The ravine still needs ~+60 % light at EV0 (L 31 vs 45.5), which EV alone buys only at the cost of nt/sh being too bright.
- **One EV:** EV 0 with B (cooked values stay): ravine -32 % L (+38 % B/R), nt +9 % L (+18 % B/R), sh +22 % L (-19 % B/R). EV -0.5 makes ravine -12 % but nt +24 %, sh +36 %. EV 0 has the smaller total deviation; EV +0.5 was not tested.
- **All-regions write changes nothing:** A on all 43 regions (`wls_set ... all`, `regions=43 all=true`) vs A on the ocean region only: L 158.7 vs 158.2, B/R 2.66 vs 2.69, floor/wall within 3 RGB; the top crop differs by about 9 R (caustic/cloud noise). The 42 `BP_UWEWaterBiomeRegionActor_C` boxes are our own SN1 biome transfer (`src/tools/sn1_biome_transfer.py`, `biome_shallows_boxes.md`), not stock SN2, and do not drive the look here (volType 0, ppW 0). VERIFIED (2026-11-29).
- Active region at a pose: NOT exposed. `ENVPROBE REGION` prints `cameraInBounds=?` and `boundsExtent=(?)` for every region; the tracker's current-volume properties read `?` (UNTESTED via function calls).
- Shots (B EV0): ravine = near-black walls, one bright saturated green lit rock slab in a cave, green water, sun shaft from the opening at the top; nt = bright cyan-turquoise water, sandy-green rock arch, caustic ripples on floor, sky patches white at the surface, shadows soft; sh = turquoise water, olive-yellow sand with strong caustics, green-grey rocks.


## calib3 results: Lumen skylight leaking sweep (2026-11-29)
Run `20261129_015517_calib3` (1 attempt, 0 crashes), plan `plans/calib3.json`: warm-up (`weather Clear auto`, `fogset VolumetricFogExtinctionScale=0`, 10 s), then wls_set B (0.75,0.90,0.97 / 0.65,0.87,0.96), EV 0 only, `leak` in {0, 0.1, 0.25, 0.5} at ravine, natures_table, small_hill; ravine leak-0 repeat at the end. Weather was DA_Clear at all 13 non-warm-up waypoints. VERIFIED (2026-11-29, shot metrics + logs).
- `leak <v>` writes `bOverride_LumenSkylightLeaking=true`, `LumenSkylightLeaking=v` on the pawn `BasePostProcess` PostProcessComponent (the one `ppx` uses, NOT SN2_ExposurePPV). Read-back held for 0, 0.1, 0.25, 0.5. Default: bOverride=false, value 0.0. `PostProcessVolume_0` (unbound, prio 10) has leak 0, no override. Cvar `r.UWESkylightLeakingPrototypeAbsorption` reads 0.0 / 0. VERIFIED (2026-11-29, `WLS leak READ/PPV/CVAR` lines).
- SN1 refs: ravine L 45.5 / B/R 1.50 / wall 34,45,35; nt 143.6 / 2.30; sh 136 / 1.64.

| shot | L | B/R | wall RGB | floor RGB |
|---|---|---|---|---|
| warmup (leak 0) | 36.4 | 6.26 | 5,17,11 | 5,54,59 |
| leak 0 ravine (first) | 27.0 | 2.90 | 7,10,5 | 12,40,37 |
| leak 0 nt | 158.0 | 2.60 | 63,197,210 | 118,184,155 |
| leak 0 sh | 166.1 | 1.34 | 92,154,110 | 181,190,150 |
| 0.1 ravine | 34.9 | 2.24 | 19,21,15 | 13,46,40 |
| 0.1 nt / sh | 157.4 / 167.2 | 2.73 / 1.35 | | |
| 0.25 ravine | 44.3 | 2.40 | 23,33,27 | 16,56,50 |
| 0.25 nt / sh | 158.4 / 168.9 | 2.71 / 1.37 | | |
| 0.5 ravine | 56.4 | 2.52 | 31,52,47 | 22,72,67 |
| 0.5 nt / sh | 159.3 / 170.4 | 2.69 / 1.39 | | |
| leak 0 ravine (repeat, end) | 30.0 | 2.07 | 16,14,7 | 14,43,36 |

- Result: leak raises the ravine about +48 L per 1.0 and barely moves nt (+0.3 % at 0.5) and sh (+2.6 % at 0.5). Ravine reaches SN1 L 45.5 at leak about 0.26; best value 0.25-0.3 (0.25: ravine -3 %, nt +10 %, sh +24 % vs SN1, the nt/sh excess is the EV-0 offset, not the leak). At 0.25 ravine B/R is still 2.40 (SN1 1.50) and wall 23,33,27 is about -28 % vs SN1 34,45,35. At 0.5 ravine overshoots (+24 % L).
- Shots: leak 0 (repeat) = near-black red-brown walls, bright green lit slab, teal shaft at top, very strong shadows. Leak 0.25 (`07_l025_rav_k0.png`) = walls readable dark teal-olive with rock texture, lit slab, floor and shadows still clearly present; reads close to SN1. Leak 0.5 (`10_l050_rav_k0.png`) = walls fully lit blue-green-teal, shadows mostly washed flat; too flat and too blue-green. VERIFIED (2026-11-29).
- Drift: the final leak-0 ravine repeat (L 30.0, B/R 2.07, wall 16,14,7) differs from the first leak-0 shot (27.0, 2.90, wall 7,10,5): about +11 % L, -0.8 B/R, wall R doubled. First shot matches calib2 A (28.2 / 2.93), repeat matches calib2 B (31.1 / 2.07), so the calib2 A-vs-B ravine difference was ordering/warm-up noise, not the green/blue values. Honest leak-0 baseline is about 30. Leak steps within a pose are compared against shots with similar warm-up, so the +48 L/leak slope is only about +-10 % uncertain. VERIFIED (2026-11-29).
- Next: bake `LumenSkylightLeaking` about 0.25-0.3 at source (PPV on the map, not the pawn component), then re-check ravine/nt/sh. UNTESTED.

## At-source bake and verify (2026-11-29): DONE
Recipe: `src/modkit/scripts/sn2world_water_light.py` (env `SN2_WATER_LIGHT_MODE` = check/apply) bakes into `L_SN2World`: ocean region BiomeExtinction (0.75,0.90,0.97) / Skylight (0.65,0.87,0.96); sky `BP_UWESky_C_0` fog `VolumetricFogExtinctionScale=0`; `PostProcessVolume_0` (SN2_ExposurePPV) leak 0.27, exposure min=max=EV 0 and **bias 2.4** (the pre-bake volume value). Steps: apply, check must print `values ok True` and `ocean tick ok True` (an editor save drops the BP_Ocean_C tick: re-run `sn2world_ocean_tick_bake.py`, see `caustics.md`), close editor, `SN2_ALLOW_ATTACH_ABORTS=1 bash src/modkit/tools/cook_install.sh SN2EmptyWorld 2`. **VERIFIED (2026-11-29, editor read-back + run `20261129_212543_bakeverify`).**
- Bake with bias 0 was 5x too dark (2^2.4 = 5.3 x linear). The runtime `ppx ev=N` writes the pawn component (bias 0) but the volume's bias 2.4 still won, so every earlier `ppx` EV number was really "fixed EV + volume bias 2.4". Decisive test: runtime `ppv bias=2.4 min=0 max=0` on the dark cooked map restored calib3 (nt L 33 -> 149). **VERIFIED (2026-11-29, `20261129_204538_bakediag5`).**
- Verify (bias 2.4 cook, no runtime writes except weather pin and sunrot, `20261129_212543_bakeverify`, 263 s, 0 crashes): nt L 150.1 (target 149), small_hill 164.9 (165), ravine 36.5 first / 40.9 repeat (41, first within 10 % after warm-up noise); caustic networks visible on nt and ravine floor. **VERIFIED (2026-11-29, shots).**
- Samples retaken with shipped settings (`20261129_213038_samples`, no pin/sunrot/ppx): see `samples/safeShallows/*/analysis.md`; nt L 96 / B/R 6.41, ravine L 24 / B/R 1.72, small_hill L 92 / B/R 1.41 (SN1: 144/2.30, 46/1.50, 136/1.64); terrain loaded on all three. The water is greener and darker than SN1 in the plain game: remaining work in status Next steps items 21/23.
- Dead ends (all FAILED 2026-11-29): runtime vs cooked write semantics (`bakediag3`); full runtime replication of calib3 except the PPV (`bakediag4`); shader warm-up counter; another session editing the map; region/tracker mismatch; config/pak differences. First bake also lacked caustics (tick dropped by the editor save).
- GC watchdog lobby crashes during this work: see `crashes/gc_watchdog_instances.md` (f).
