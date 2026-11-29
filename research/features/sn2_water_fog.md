# SN2 underwater fog: the sky fog writer and the milky veil — OPEN (2026-11-28)

Question: what sets `BP_UWESky_C_0`'s ExponentialHeightFog at runtime, and which at-source change gives SN1's underwater look (saturated blue far water, no milky veil on near terrain; SN1 side `research/sn1/lighting.md`). Companion: `research/features/sn2_water_lighting.md` (region `WaterLightSettings`, sun/sky attenuation). Status 2026-11-29: the veil is the sky fog (fogtest); with it off, the open work is the red extinction and the one fixed EV (redsweep below).

## 1. Writer of the fog density and falloff: VERIFIED (2026-11-28, cooked bytecode + logs)
- **`BP_UWESky_C::UpdateWeather`** (export 29 of `<ModkitDir>\scratch_bp\sky_json\BP_UWESky.json`, from `retoc to-legacy --no-shaders --version UE5_6 -f Weather` + `uaa.exe`, recipe in `research/features/caustics.md` "Mechanism") does `BlendGlobalWeatherVariables(WeatherSyncComponent.CurrentWeather, .NextWeather, TransitionAlpha)` then `ExponentialHeightFog:SetFogDensity(..ExponentialHeightFogDensity)` and `:SetFogHeightFalloff(..Falloff)`. Weather assets: `/UWEWeather/WeatherTypes/DA_Clear, DA_ClearGameStart, DA_CloudyA, DA_CloudyB, DA_Misty, DA_SparseClouds, DA_DistantStormy, DA_StormA/B, DA_Storm_Quick, DA_LobbyWeather`.
- Nothing else writes the fog. The rest is the BP default: StartDistance 50000, `bEnableVolumetricFog` true, VolumetricFogScatteringDistribution 0.5, VolumetricFogAlbedo (202,222,242), VolumetricFogDistance 50000, StartDistance 250, NearFadeIn 20, ExtinctionScale 1.
- **Per-run fog differs because the weather at world load is random** (`LogSN2Weather: Weather changed!` in `Subnautica2.log`); same values in L_Main and L_SN2World:

| Weather (current -> next) | FogDensity | FogHeightFalloff |
|---|---|---|
| CloudyA -> Clear | 0.0976 (up to 0.1033 in fogtest) | 0.346-0.367 |
| CloudyB -> CloudyB / Clear | 0.190-0.2013 | 1.60-1.70 |
| Misty -> CloudyA / CloudyB | 0.0326 / 0.0386 | 0.039 / 0.120 |
| Clear -> Misty / CloudyA | 0.0111 / 0.0157 | 0.0255 / 0.0467 |

  The spread inside one weather is the blend toward Next at load (`TransitionAlpha` > 0). Not the time of day (`tod 12:00` + FreezeTime gave 0.2013 and 0.0111 at identical frozen time).
- **UpdateWeather is not a per-frame writer in L_SN2World. LOGGED (2026-11-28, `222916_wls2`):** a runtime write (`fogab density0`) held for minutes; per-run value constant across 2-3 min. A Lua write sticks until the next weather event. Cause UNTESTED.
- **Weather pin from Lua FAILED (2026-11-29):** `cm:SetCurrentWeather('DA_Clear')` / `SetNextWeather` return ok but `WeatherSyncComponent` stays `CloudyA` (fogtest) / `Misty` (redsweep). Untried: `EnableWeather(false)` first, writing `CurrentWeatherOverride` / `NextWeatherOverride` / `TransitionAlphaOverride` on `BP_UWESky_C_0.WeatherSyncComponent` (instance properties; at-source option is the same two overrides = `DA_Clear` in L_SN2World).

## 2. Stock-engine facts that shape the tests (VERIFIED 2026-11-28, UE 5.6 source in the modkit copy)
- `UExponentialHeightFogComponent::AddFogIfNeeded` (`<ModkitDir>/UE_5.6_SN2/Engine/Source/Runtime/Engine/Private/Components/ExponentialHeightFogComponent.cpp` L110) registers the fog only if `(FogDensity + SecondFogData.FogDensity) * 1000 > UE_DELTA`; `ShouldRenderVolumetricFog` (`Renderer/Private/VolumetricFog.cpp` L1189) needs a registered fog with `bEnableVolumetricFog`. So density 0, `voloff` and `off` all kill the WHOLE volumetric pipeline including the Volume-domain `M_OceanVolume` water (shots `222916_wls2/shots/04_density0`, `05_voloff`: terrain pure orange, no water tint). That is why those earlier tests proved nothing; `VolumetricFogExtinctionScale = 0` or `FogDensity = 1e-4` keep the pipeline and the water.
- Sky volumetric extinction (stock math, UNTESTED in the shipped engine) = `0.5 * FogDensity/1000 * 2^(-FogHeightFalloff/1000 * (z-800)) * VolumetricFogExtinctionScale` per cm. Volume-domain materials add to the same froxel grid.

## fogtest results: VERIFIED (2026-11-29, run `20261129_012154_fogtest`, DONE on third launch; the two earlier launches died in the lobby GC watchdog, LOGGED)
- Whole run was CloudyA (fog 0.1033). Sun held (`SUNREAD` elev 83.30 ravine, 67.84 nt, Intensity 7.5, 6500 K). `fogset` works (READBACK): ext 1.0 -> 0.0, density 1e-4 and x10, albedo (202,222,242) -> (10,119,254); `fogset restore` resets ext/albedo only.
- Metrics (frame L = 0.2126R+0.7152G+0.0722B of the mean; floor x.4-.6 y.8-.95; wall x.05-.25 y.4-.6; top x.4-.6 y.02-.15):

| Shot | L | B/R | wall | top |
|---|---|---|---|---|
| rav_clear | 44.8 | 7.40 | 2,20,17 | 12,97,94 |
| rav_ext0 | 49.4 | 6.68 | 2,22,17 | 12,99,94 |
| nt_base | 126.2 | 4.52 | 23,162,198 | 129,212,244 |
| nt_ext0 | 118.2 | 5.55 | 8,146,188 | 96,196,242 |
| nt_dens1e-4 | 116.7 | 5.66 | 7,143,187 | 82,189,240 |
| nt_dens10x | 170.3 | 1.74 | 112,198,212 | 184,223,237 |
| nt_albedo_blue | 132.5 | 3.92 | 33,169,197 | 108,202,241 |
| sh_clear | 115.3 | 1.93 | 34,97,85 | 46,160,199 |

- SN1 refs: ravine L 45.5, B/R 1.50, floor 24,68,78; natures_table L 143.6, B/R 2.30, far water about 57,149,233; small_hill L 136.0, B/R 1.64.
- **Verdict (VERIFIED 2026-11-29):** the milky veil is the sky ExponentialHeightFog volumetric term. ext 0 and density 1e-4 give the same result and keep the water (nt wall red 23 -> 8, top red 129 -> 96). Fog x10 whitens everything. Albedo is not the lever. After the veil is gone the remaining gap vs SN1 is too little red in the water (far water red 8 vs 57): water-volume extinction, not sky fog. Ravine B/R stays about 7 vs SN1 1.50.
- Shots viewed (VERIFIED 2026-11-29, `fogtest/shots`): `05_nt_base` 12 m blue water, green arch, mild cyan horizon haze; `06_nt_ext0` deeper blue, clearer far rock; `01_rav_clear` 51 m dark green ravine, mint sunlit floor patch, near-black walls.

## Calibration runs
redsweep, calib2 (weather pin m3 works) and calib3 results live in `sn2_water_calibration.md`.

## 5. Recommended at-source changes (UNTESTED; none applied)
- **A.** Bake the sky fog harmless in L_SN2World (BP_UWESky_C_0 instance, editor map script): `VolumetricFogExtinctionScale` = 0.0 (keep registered, volumetric on, density > 0); pin weather with `CurrentWeatherOverride`/`NextWeatherOverride` = `DA_Clear`. Never density 0 / `voloff` as a fix (kills the water).
- **B.** Raise red in the ocean region `WATER_LIGHT_SETTINGS` (`src/modkit/scripts/sn2world_map.py` L371): BiomeExtinction (0.75, 0.90, 0.97) and Skylight (0.65, 0.87, 0.96) from the runtime sweep (cooked now 0.55 / 0.45); check the other `BP_UWEWaterBiomeRegionActor_C_*` regions' values in the map too. Water fog knobs `WaterFogDistance/Thickness/BaseThickness` (7500/10/4, `MI_WV_Ocean` in `sn2world_water_mats.py`) and `BiomeEmissive` (0) remain unexplored. No MID writes (they grey the scene).

## Dead ends and corrections
- FAILED (2026-11-28) "the veil is the sky fog, proven by density 0 / voloff": both also remove the water volume (section 2). Re-proven correctly by ext 0 / density 1e-4 (2026-11-29).
- FAILED (2026-11-28) time of day as the cause of run-to-run fog; FAILED (2026-11-28) decoding per-weather density from the `DA_*` raw exports (`RawExport` unversioned structs); values come from run logs.
- FAILED (2026-11-29) pinning weather with `SetCurrentWeather`/`SetNextWeather` (m1) and with the `*Override` fields (m2, only forces fog density); m3 (direct `CurrentWeather`/`NextWeather` write + `UpdateWeather`) works, see calib2 results.
- Tool note: `<ModkitDir>\scratch_bp\sky_leg` and `sky_json` hold the exported sky/weather assets.

Note (2026-11-29): EV figures quoted from `ppx` runs mean fixed EV 0 + volume bias 2.4 (see `sn2_water_calibration.md` "At-source bake and verify").
