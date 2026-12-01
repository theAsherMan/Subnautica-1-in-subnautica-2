# MushroomForest/mushroom_forest_view - analysis 2026-12-01

SN1 shot 2026-11-30T12:55:34Z | SN2 shot 2026-12-01T09:29:11Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw 90.0 / pitch -15.0 vs measured 88.58 / -16.25
SN2 terrain: loaded (trace hit SM_cm2_0_1_tile_3_3 at 446 cm, 51/51 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (52,100,103) | (9,51,58) |
| blue/red | 2.00 | 6.15 |
| mean luminance | 90.3 | 42.9 |
| colour distance | 79.1 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | teal, green-blue | darker teal-green | CLOSE |
| Fog / sight distance | trunks visible to ~80 m, soft | trunks visible to a similar range, slightly murkier | CLOSE |
| Light (sun rays, caustics, brightness) | bright sand, caustics | darker ground, long trunk shadows across the slope (sun shadows on) | DIFFERENT |
| Terrain shape | tree trunks, sand slope rising right | same trunks at the same places, same slope right | MATCH |
| Objects (plants, coral, fish, prefabs) | glowing mushroom caps, red coral, plants, fish | trunks only (the caps are not terrain), no plants or fish | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 4,914; no holes | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (14,63,68) B/R 4.87 L 52.8, now (9,51,58) B/R 6.15 L 42.9. First pair after the mushroomForest import is complete (23 sets, commit 8a35f9c); terrain shape matches. The caps are SN1 entities, not terrain. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
