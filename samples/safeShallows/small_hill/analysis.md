# safeShallows/small_hill - analysis 2026-12-01

SN1 shot 2026-11-26T09:32:02Z | SN2 shot 2026-12-01T02:20:00Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (93,147,152) | (21,105,80) |
| blue/red | 1.637 | 3.762 |
| mean luminance | 136.0 | 85.7 |
| colour distance | 109.1 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (49,141,106) B/R 2.15 L119, now (21,105,80) B/R 3.762 L86. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
