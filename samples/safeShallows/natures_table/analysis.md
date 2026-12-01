# safeShallows/natures_table - analysis 2026-12-01

SN1 shot 2026-11-26T09:34:15Z | SN2 shot 2026-12-01T02:19:42Z, run `<Workspace>/autotest/20261201_101608_samples`, world L_SN2World, build 131439
SN2 terrain: loaded (terrain_check.loaded = True)
Shipped settings: MIC albedo v2 (optical-depth-normalised path, `src/tools/sn1_preset_from_anchor.py` MIC_ALB_TAU), presets stamped and cooked 2026-12-01.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (83,157,191) | (10,106,138) |
| blue/red | 2.299 | 13.808 |
| mean luminance | 143.6 | 88.2 |
| colour distance | 103.4 | |

Change since the previous analysis (v1, run 20261201_073837_samples): SN2 was (33,150,157) B/R 4.76 L126, now (10,106,138) B/R 13.808 L88. Weather and sun differ between runs
(untouched Safe Shallows poses shifted too: natures_table B/R 4.76 -> 13.81, L 126 -> 88), so only the relative change against the
untouched Safe Shallows poses is meaningful; absolute B/R and L are not. Verdict: see research/features/biome_ambience.md 4b.
