# Biome ambience presets

One JSON per SN1 biome: `<biome>.json`, the biome name = the SN1 biome key used by `src/tools/sn1_biome_transfer.py` and in the actor tag `SN1Biome_<biome>`.
A preset holds everything that makes the biome look right, tuned once:

| Key | What it does | Stamped onto |
|---|---|---|
| `water_light` | `FUWEWaterLightSettings` (extinction, skylight extinction, scales, albedo, fog, blend type/distance, caustics) | `BiomeVolumeComponent.WaterLightSettings` of every region |
| `volume_material` | overrides of the derived `MI_OceanVolume` parameters (fog in-scatter) | one `MI_WV_<biome>_<NNN>` MaterialInstanceConstant per region, on `WaterStaticMeshComponent` |
| `post_process` | fixed exposure (min = max, bias), `LumenSkylightLeaking`, `blend_radius` | `PostProcessComponent` of every region |
| `audio` | `music` / `ambience` asset paths (stock `DA_Music_*` / `DA_Ambience_*`, `null` + TODO if none fits) | not stamped yet (needs a `UWEMusicVolume` actor), kept so the data lives in one place |

Keys starting with `_` are comments. Any `water_light` key left out takes the game default.

## Mark a region as a biome
1. Place a `BP_UWEWaterBiomeRegionActor_C` box (or let `src/modkit/scripts/sn1biome_regions.py` place the SN1 boxes). Size = ACTOR SCALE: box half extent = 50 x scale per axis, so scale = half_cm / 50. Do not write `BoxExtent`. Yaw is allowed.
2. Give it the tags `SN1Biome` and `SN1Biome_<biome>` (e.g. `SN1Biome_safeShallows`).
3. Run the stamp (editor open, heavy lock held). `SN2_STAMP_MODE` = `check` (read only, default) or `apply`; `SN2_STAMP_BIOMES` = comma list of preset names or `all`. `ue_run.py -c` env vars persist in the editor, so set both every time:
   `python -I src/modkit/tools/ue_run.py -c "import os; os.environ['SN2_STAMP_MODE']='apply'; os.environ['SN2_STAMP_BIOMES']='all'; os.environ['SN2_STAMP_FILE']=r'<RepoDir>/src/modkit/scripts/sn1biome_stamp.py'; exec(open(os.environ['SN2_STAMP_FILE']).read())"`
   The script path in `SN2_STAMP_FILE` MUST be absolute (`ue_run.py -c` runs inside the editor, whose working directory is not the repo; a relative path fails with FileNotFoundError).
   It saves, reloads, reads every value back and checks the `BP_Ocean_C` tick bake (prints `[Stamp] RESULT PASSED|FAILED`; on a lost tick run `sn2world_ocean_tick_bake.py` with `SN2_TICK_BAKE_APPLY=1`). Then cook: `SN2_ALLOW_ATTACH_ABORTS=1 bash src/modkit/tools/cook_install.sh SN2EmptyWorld 2`.
   Idempotent: regions that already match are not rewritten; only actors tagged `SN1Biome_<biome>` are touched.

## Add a biome
Copy `safeShallows.json` to `<biome>.json`, edit the values, tag the boxes, run the stamp. Nothing else changes: the stamp script is generic.
Ask for the SN1 start values with `sn1_biome_transfer.py <biome> --settings <waterbiomes dump>` (its `water_light_t3d` is the first guess; calibrate in game).
Depth: SN1's open-water biomes come from a 2D map and reach the seabed, so every open-water biome uses `--y-bottom -1000` (the default -200 leaves deep water without a region); `python -I src/tools/sn1_biome_depth.py [--biome B]` prints the deepest extracted terrain per biome. Cave biomes below are cut out with `--carve`.
Do not let boxes of unlike biomes overlap (the game ranks overlapping regions by distance, not by a designer priority); overlap boxes of one biome only.
`sn1_biome_transfer.py` flags for this: `--avoid <plan.json>` subtracts boxes already placed, `--carve X0 X1 Z0 Z1 Y` removes a footprint below depth Y, `--box X0 X1 Z0 Z1` builds a box for a biome that is not in biomes.csv (jellyshroomCaves). First-guess presets: `python -I src/tools/sn1_preset_from_anchor.py <biome...>` (formula in its docstring; albedo floored at 0.001 because a true 0 cannot be read back by the stamp).

## Global vs regional (the split)
- Regional (per preset): water light, volume material, region post process (exposure, leak, grading), blend radius/distance.
- Global, one actor each, cannot be per region: the sky fog `VolumetricFogExtinctionScale = 0` on `BP_UWESky_C_0`, weather, sun.
- Fallback outside every box = the ocean region's WaterLightSettings (`sn2world_water_light.py`) + the unbound `PostProcessVolume_0` "SN2_ExposurePPV". Both hold the Safe Shallows values for now. The global PPV has priority 0: below every region PP (the game rewrites region PP priority to 43 - slot, i.e. 1..42), above the ocean region PP (-100) and the sky PP (-1000), so the active region's PP wins inside a box and the PPV still wins over the sky outside.
