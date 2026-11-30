# safeShallows/shallow_ravine - analysis 2026-11-29

SN2 shot run `<Workspace>/autotest/20261129_213038_samples`, world L_SN2World, build 131439. Shipped settings: baked water light, fixed EV 0 + volume bias 2.4, no runtime writes, no sunrot, no ppx, no weather pin. SN2 terrain: loaded (112/112 tiles visible, downward trace hit an SN1Terrain tile), pose matches. Weather and time of day were not logged (no pin; ENVPROBE prints regions only); the nature's-table shot shows a partly cloudy sky at the surface, so weather is clear/partial.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (29, 50, 44) | (10, 28, 17) |
| blue/red | 1.50 | 1.72 |
| mean luminance | 46 | 24 |
| colour distance | | 39.8 |

| Aspect | Verdict |
|---|---|
| Water colour / tint | CLOSE: B/R 1.72 vs 1.50 by number, but the lit patches are green rather than SN1 teal |
| Fog / sight distance | DIFFERENT: SN2 is a dark tube, the far opening is not visible as in SN1 |
| Light | PARTIAL: caustic ripples on the floor patches; overall too dark (24 vs 46, frame L about 21-41 across runs) |
| Terrain shape | MATCH |
| Objects | DIFFERENT: no plants, coral or fish |

Change since the previous analysis (2026-11-28): colour distance 109.3 -> 39.8, B/R 0.80 -> 1.72, L 113 -> 24. BETTER on colour and no longer over-bright; now slightly dark.
Probe: region WLS BiomeExtinction (0.75, 0.90, 0.97).

## Update 2026-12-01 (generic MIC-albedo mapping)

run `<Workspace>/autotest/20261201_073837_samples`, build 131439, terrain loaded (trace hit), shot 2026-12-01. SN2 (16,38,23) vs SN1 (29,50,44); B/R 1.46 vs 1.50; L 32 vs 46. Before: (10,28,17), 1.72, L 24. BETTER (B/R matches, L closer).
