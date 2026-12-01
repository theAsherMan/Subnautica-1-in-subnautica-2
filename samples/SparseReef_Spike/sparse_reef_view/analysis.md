# SparseReef_Spike/sparse_reef_view - analysis 2026-12-01

SN1 shot 2026-11-30T12:54:54Z | SN2 shot 2026-12-01T02:19:18Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (11,27,24) | (6,14,10) |
| blue/red | 2.162 | 1.624 |
| mean luminance | 23.6 | 12.1 |
| colour distance | 19.9 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (8,17,12) B/R 1.60 L15, now (6,14,10) B/R 1.624 L12. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
