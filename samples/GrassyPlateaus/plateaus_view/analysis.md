# GrassyPlateaus/plateaus_view - analysis 2026-12-01

SN1 shot 2026-11-29T13:46:20Z | SN2 shot 2026-12-01T09:28:52Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw -134.5 / pitch -15.5 vs measured -133.22 / -14.56
SN2 terrain: loaded (trace hit SM_cm1_0_0_tile_2_1 at 1155 cm, 21/21 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (92,119,127) | (16,48,76) |
| blue/red | 1.38 | 4.78 |
| mean luminance | 114.2 | 43.0 |
| colour distance | 116.6 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | pale cyan, very bright | deep navy blue | DIFFERENT |
| Fog / sight distance | far pillar clearly visible | far pillar faint | DIFFERENT |
| Light (sun rays, caustics, brightness) | sun shafts, bright white sand | dark, no shafts | DIFFERENT |
| Terrain shape | mesa left and right, central pillar | same two mesas and central pillar | MATCH |
| Objects (plants, coral, fish, prefabs) | red grass, blue anemones, a lifepod-like wreck | none | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 5,273; no holes | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (29,71,97) B/R 3.35 L 63.7, now (16,48,76) B/R 4.78 L 43.0. Darker again (L 64 -> 43, weather); the plateaus preset was already the furthest from SN1 (too dark/blue). All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
