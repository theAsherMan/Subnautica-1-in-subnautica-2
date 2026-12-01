# kooshZone/koosh_zone_view - analysis 2026-12-01

SN1 shot 2026-12-01T11:50:08Z | SN2 shot 2026-12-01T12:31:21Z, run `<Workspace>/autotest/20261201_202928_samples`, world L_SN2World, build 131439
Pose error: target yaw 90.0 / pitch -15.0 vs measured 89.08 / -14.06
SN2 terrain: loaded (trace hit SM_c2_0_2_tile_0_0 at 336 cm, 40/40 tiles visible, HUD "Compiling Initial Shaders...")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (63,80,111) | (24,16,54) |
| blue/red | 1.76 | 2.24 |
| mean luminance | 78 | 21 |
| colour distance | 93.5 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | mid blue, slightly teal | dark violet; red above green (R 24 > G 16) | DIFFERENT |
| Fog / sight distance | far bulbs visible to ~100 m, soft blue haze | horizon fades into flat violet within ~60-80 m | CLOSE |
| Light (sun rays, caustics, brightness) | bright white sand with caustics, about 3.7x brighter | dark brown-violet ground, no caustics visible | DIFFERENT |
| Terrain shape | flat sand plain, gentle rise to the right, slight dip ahead | same gently rolling plain at the same height (camera 3.4 m above the seabed in both) | MATCH |
| Objects (plants, coral, fish, prefabs) | giant bulb bushes (left, centre right), small bulb bushes, purple koosh fields, red coral | none: the bulb bushes and koosh plants are SN1 entities, not terrain | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 5,050; no holes | - |

Change since the previous analysis: first pair for this biome (kooshZone imported 2026-12-01, 6 cells, commit 0b3dd41; 47 regions with the first-guess preset `src/modkit/biomes/kooshZone.json`).
Probe (ENVPROBE at this view): the surrounding regions are kooshZone (WLS BiomeExtinction (0.947,0.911,0.942), WaterFogDistance 20000) plus the ocean fallback. The violet cast follows the preset: WL albedo (1.0,0.64,0.98) and WL extinction with green lowest (0.911) let red and blue through more than green, while SN1's view is blue. Calibration (albedo toward blue-teal, higher bias) is the same open follow-up as for the other presets (`research/features/biome_ambience.md` 5).
Run note: the first 4 launches of this sample crashed at New Game (GC watchdog, `research/crashes/gc_watchdog_instances.md` (h)); the 5th was DONE.
