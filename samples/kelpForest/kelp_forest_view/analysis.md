# kelpForest/kelp_forest_view - analysis 2026-12-01

SN1 shot 2026-11-29T13:46:01Z | SN2 shot 2026-12-01T02:19:34Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (38,91,69) | (9,81,78) |
| blue/red | 1.805 | 8.236 |
| mean luminance | 78.3 | 65.7 |
| colour distance | 31.8 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (56,130,107) B/R 1.89 L113, now (9,81,78) B/R 8.236 L66. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
