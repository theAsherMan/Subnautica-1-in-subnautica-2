# MushroomForest/mushroom_forest_view - analysis 2026-12-01

SN1 shot 2026-11-30T12:55:34Z | SN2 shot 2026-12-01T02:19:10Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (52,100,103) | (14,63,68) |
| blue/red | 2.003 | 4.865 |
| mean luminance | 90.3 | 52.8 |
| colour distance | 63.9 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (111,118,93) B/R 0.84 L115, now (14,63,68) B/R 4.865 L53. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
