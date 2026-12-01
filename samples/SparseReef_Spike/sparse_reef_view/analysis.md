# SparseReef_Spike/sparse_reef_view - analysis 2026-12-01

SN1 shot 2026-11-30T12:54:54Z | SN2 shot 2026-12-01T09:29:21Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw 90.0 / pitch -15.0 vs measured 88.58 / -16.25
SN2 terrain: loaded (trace hit SM_cm1_0_m1_tile_1_0 at 551 cm, 69/69 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (11,27,24) | (4,10,9) |
| blue/red | 2.16 | 1.93 |
| mean luminance | 23.6 | 8.7 |
| colour distance | 24.3 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | dark green-teal | near black, faint green | DIFFERENT |
| Fog / sight distance | rock wall fills the view | wall barely visible | DIFFERENT |
| Light (sun rays, caustics, brightness) | faint shafts at right | none visible | DIFFERENT |
| Terrain shape | rock wall face | a dark surface fills the frame (wall, too dark to judge) | CLOSE |
| Objects (plants, coral, fish, prefabs) | none | none | MATCH |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 4,552 | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (6,14,10) B/R 1.62 L 12.1, now (4,10,9) B/R 1.93 L 8.7. Darker (L 12 -> 9, weather); was already too dark. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
