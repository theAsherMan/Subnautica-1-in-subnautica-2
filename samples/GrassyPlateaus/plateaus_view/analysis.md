# GrassyPlateaus/plateaus_view - analysis 2026-12-01

SN1 shot 2026-11-29T13:46:20Z | SN2 shot 2026-12-01T02:18:54Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (92,119,127) | (29,71,97) |
| blue/red | 1.379 | 3.348 |
| mean luminance | 114.2 | 63.7 |
| colour distance | 85.5 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (174,140,129) B/R 0.74 L146, now (29,71,97) B/R 3.348 L64. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
