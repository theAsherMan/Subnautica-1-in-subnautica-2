# UnderwaterIslands_Island/islands_view - analysis 2026-12-01

SN1 shot 2026-11-30T12:55:13Z | SN2 shot 2026-12-01T09:29:32Z, run `<Workspace>/autotest/20261201_172659_samples`, world L_SN2World, build 131439
Pose error: target yaw 90.0 / pitch -15.0 vs measured 88.58 / -16.25
SN2 terrain: loaded (trace hit SM_c0_0_2_tile_2_3 at 1010 cm, 31/31 tiles visible, HUD "Compiling|Loading Shaders... {a}")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (35,82,117) | (10,69,131) |
| blue/red | 3.34 | 13.47 |
| mean luminance | 74.3 | 61.2 |
| colour distance | 31.5 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | mid blue, slightly teal | saturated deep blue, no green | CLOSE |
| Fog / sight distance | pillars at ~60 m soft, background blue | same pillars visible at a similar distance | CLOSE |
| Light (sun rays, caustics, brightness) | faint sun shafts top left, bright pale sand | no shafts visible, ground dark grey-blue (untextured) | DIFFERENT |
| Terrain shape | flat-topped rise, three rock pillars, big boulder right | same rise, same three pillars and the boulder right, same silhouettes | MATCH |
| Objects (plants, coral, fish, prefabs) | red sea fans, a Seamoth-like fish, bubbles | none (flora/fauna not ported) | DIFFERENT |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 4,314 top left; no holes | - |

Change since the previous analysis (run `20261201_101608_samples`): SN2 was (12,77,132) B/R 11.22 L 67.1, now (10,69,131) B/R 13.47 L 61.2. The retake in between (run `20261201_152444_samples`, not committed) had no island because the World Partition tile was not yet active 7 s after the teleport; the driver now waits for streaming (STREAMWAIT). Terrain shape is a match; the colour gap is texture + albedo. All 9 SN2 shots of this run are 9-32 % darker than run `20261201_101608_samples` (ambience presets unchanged since; only the region depth changed, and the untouched jellyshroomCaves region dropped too, L 3 -> 2), so the brightness drop is weather / sun, not the change. Settings: MIC albedo v2 presets; since the previous analysis all open-water biome regions reach -1000 m instead of -200 m (`research/features/biome_ambience.md` 6); none of these poses is below 200 m, so the region change should not show here.
Probe (ENVPROBE at this view): not run in this plan.
