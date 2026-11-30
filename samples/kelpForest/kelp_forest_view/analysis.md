# kelpForest/kelp_forest_view - analysis 2026-11-30

SN1 shot 2026-11-29T13:46:01Z | SN2 shot 2026-11-30T09:32:36Z, run `<Workspace>/autotest/20261130_172944_samples`, world L_SN2World, build 131439
Pose error: none recorded (fixed view, yaw 87.8, pitch -21.7, 46 m)
SN2 terrain: loaded (trace hit `SM_cm1_0_0_tile_3_2` at 1675 cm, 112/112 tiles visible, HUD "Loading Shaders...")
Shipped settings: first-guess `src/modkit/biomes/kelpForest.json` stamped on 68 regions (UNTESTED preset, `sn1_preset_from_anchor.py`).

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (38, 91, 69) | (1, 32, 45) |
| blue/red | 1.80 | 42.4 |
| mean luminance | 78 | 27 |

| Aspect | Verdict |
|---|---|
| Water colour / tint | DIFFERENT: SN1 green, SN2 deep blue-teal with red at about 0 |
| Fog / sight distance | DIFFERENT: SN2 shows only a faint pillar silhouette top centre; SN1 shows pillars, sand and kelp to the far fog |
| Light | DIFFERENT: SN2 about a third of SN1's luminance; the seabed 17 m below the camera is not readable |
| Terrain shape | PARTIAL: the tall pillar is in the same place; nothing else readable |
| Objects | DIFFERENT: no kelp, plants or fish (SN1 prefabs not imported); SN2 jellyfish at the right edge |

Calibration 2026-11-30 (run `<Workspace>/autotest/20261130_195407_samples`, weather unpinned, after baking loosened WLS extinction: ext (0.9596,0.9713,0.96), sky ext (0.9401,0.9622,0.9467), bias 2.4 unchanged): mean RGB (3, 45, 48), B/R 16.75, L 36 (was (1,32,45), 42.4, 27; SN1 (38,91,69), 1.80, 78). Brighter and less blue, still about half SN1's L and red/green far low. Remaining limiter: the baked MIC (BiomeAlbedo R about 0.09, extinction colour) not yet calibrated (`bp_mic` sweep plan `biomecal3.json` prepared, UNTESTED).

Change since the tester's F1 shot (2026-11-29, before the exposure-bias fix): L 8 -> 27, B/R 29 -> 42. Brighter, still far too dark and too blue.
Next: calibrate the preset: albedo/extinction toward green (keep red), higher exposure bias.

## Update 2026-12-01 (generic MIC-albedo mapping)

run `<Workspace>/autotest/20261201_073837_samples`, build 131439, terrain loaded (trace hit), shot 2026-12-01. Mean RGB SN2 (56,130,107) vs SN1 (38,91,69); B/R 1.89 vs 1.80; L 113 vs 78. Before: (3,45,48), B/R 16.7, L 36. BETTER: hue now green like SN1 (was blue-teal); L now 45% too bright (weather noise swings L about 2x). Fog/pillar silhouette visible; no kelp/plants (prefabs not imported). Preset blend 300 cm, bias 2.4.
