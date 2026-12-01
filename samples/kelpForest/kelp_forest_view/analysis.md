# kelpForest/kelp_forest_view - analysis 2026-12-01

SN1 shot 2026-11-29T13:46:01Z | SN2 shot 2026-12-01T09:29:41Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw 87.8 / pitch -21.7 vs measured 88.58 / -20.31
SN2 terrain: loaded (trace hit SM_cm1_0_0_tile_3_2 at 1676 cm, 52/52 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (38,91,69) | (5,70,71) |
| blue/red | 1.80 | 14.38 |
| mean luminance | 78.3 | 55.9 |
| colour distance | 39.9 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | murky green | teal-green | CLOSE |
| Fog / sight distance | dense green fog, ~40 m | similar fog, rock pillar fades at a similar range | CLOSE |
| Light (sun rays, caustics, brightness) | soft, light sand | dark ground, no shafts | DIFFERENT |
| Terrain shape | rock pillar centre, rocks left | same pillar centre, rock left | MATCH |
| Objects (plants, coral, fish, prefabs) | kelp stalks, green plants, fish | none | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 4,051 | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (9,81,78) B/R 8.24 L 65.7, now (5,70,71) B/R 14.38 L 55.9. Slightly darker (L 66 -> 56) and red lower (9 -> 5), weather. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
