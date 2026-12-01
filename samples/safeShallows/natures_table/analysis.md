# safeShallows/natures_table - analysis 2026-12-01

SN1 shot 2026-11-26T09:34:15Z | SN2 shot 2026-12-01T09:29:50Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw 155.4 / pitch 5.5 vs measured 154.25 / 4.66
SN2 terrain: loaded (trace hit SM_origin_tile_0_2 at 460 cm, 58/58 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (83,157,191) | (9,95,135) |
| blue/red | 2.30 | 15.17 |
| mean luminance | 143.6 | 79.8 |
| colour distance | 111.4 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | bright cyan-blue | blue, greener ground | CLOSE |
| Fog / sight distance | table and background visible | table visible, background similar | CLOSE |
| Light (sun rays, caustics, brightness) | sun shafts, bright sand, surface highlights | surface highlights, dark green ground | DIFFERENT |
| Terrain shape | table rock with arches | same table with arches | MATCH |
| Objects (plants, coral, fish, prefabs) | pipe prefab, plants, coral | none | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 3,766 | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (10,106,138) B/R 13.81 L 88.2, now (9,95,135) B/R 15.17 L 79.8. Darker (L 88 -> 80), weather. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
