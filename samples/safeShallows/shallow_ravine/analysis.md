# safeShallows/shallow_ravine - analysis 2026-12-01

SN1 shot 2026-11-26T09:30:04Z | SN2 shot 2026-12-01T09:29:59Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw -97.8 / pitch 2.0 vs measured -99.18 / 3.33
SN2 terrain: loaded (trace hit SM_origin_tile_2_2 at 890 cm, 67/67 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (29,50,44) | (8,20,16) |
| blue/red | 1.50 | 1.93 |
| mean luminance | 45.5 | 17.5 |
| colour distance | 46.0 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | teal in the opening | green in the opening | CLOSE |
| Fog / sight distance | - | - | - |
| Light (sun rays, caustics, brightness) | opening bright, sand lit | opening dimmer, floor green-lit | DIFFERENT |
| Terrain shape | arch over the ravine, rocks both sides | same arch and opening | MATCH |
| Objects (plants, coral, fish, prefabs) | plants, coral, a fish | none | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 3,517 | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (10,25,18) B/R 1.71 L 21.5, now (8,20,16) B/R 1.93 L 17.5. Darker (L 21.5 -> 17.5), weather. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
