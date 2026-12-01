# safeShallows/small_hill - analysis 2026-12-01

SN1 shot 2026-11-26T09:32:02Z | SN2 shot 2026-12-01T09:30:08Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw 147.5 / pitch -31.6 vs measured 148.28 / -30.56
SN2 terrain: loaded (trace hit SM_origin_tile_1_1 at 930 cm, 71/71 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (93,147,152) | (11,71,65) |
| blue/red | 1.64 | 5.70 |
| mean luminance | 136.0 | 58.0 |
| colour distance | 141.0 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | bright cyan | green | DIFFERENT |
| Fog / sight distance | far rocks visible | far rocks visible | CLOSE |
| Light (sun rays, caustics, brightness) | sun shafts, bright sand, caustics | caustics on dark green ground | DIFFERENT |
| Terrain shape | rock left, ridges and rock pillars ahead | same rock left, ridges and pillars | MATCH |
| Objects (plants, coral, fish, prefabs) | grass lines, purple coral | none | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 3,239; a bubble prefab at right | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (21,105,80) B/R 3.76 L 85.7, now (11,71,65) B/R 5.70 L 58.0. Darker (L 86 -> 58, red 21 -> 11), weather. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
