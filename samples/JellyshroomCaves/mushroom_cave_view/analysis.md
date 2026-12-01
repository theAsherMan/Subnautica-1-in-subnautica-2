# JellyshroomCaves/mushroom_cave_view - analysis 2026-12-01

SN1 shot 2026-11-29T13:46:37Z | SN2 shot 2026-12-01T09:29:01Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw -17.1 / pitch -20.8 vs measured -17.92 / -20.00
SN2 terrain: loaded (trace hit SM_cm1_0_0_tile_3_0 at 1974 cm, 30/30 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (78,34,104) | (1,2,2) |
| blue/red | 1.34 | 2.14 |
| mean luminance | 48.4 | 1.9 |
| colour distance | 131.5 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | purple | black | DIFFERENT |
| Fog / sight distance | cave visible | nothing visible | DIFFERENT |
| Light (sun rays, caustics, brightness) | jellyshroom glow lights the cave | no light sources | DIFFERENT |
| Terrain shape | stalactites, jellyshroom pads | not visible (black) | DIFFERENT |
| Objects (plants, coral, fish, prefabs) | jellyshrooms, fish | none | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 5,042 | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (2,3,4) B/R 2.62 L 3.1, now (1,2,2) B/R 2.14 L 1.9. Unchanged: still black (no light source; jellyshroom lights are a known follow-up). All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
