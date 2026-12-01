# UnderwaterIslands_Island/islands_view - analysis 2026-12-01

SN1 shot 2026-11-30T12:55:13Z | SN2 shot 2026-12-01T02:19:26Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (35,82,117) | (12,77,132) |
| blue/red | 3.338 | 11.221 |
| mean luminance | 74.3 | 67.1 |
| colour distance | 28.2 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (65,120,148) B/R 2.27 L111, now (12,77,132) B/R 11.221 L67. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
