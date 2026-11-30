# safeShallows/small_hill - analysis 2026-11-29

SN2 shot run `<Workspace>/autotest/20261129_213038_samples`, world L_SN2World, build 131439. Shipped settings: baked water light, fixed EV 0 + volume bias 2.4, no runtime writes, no sunrot, no ppx, no weather pin. SN2 terrain: loaded (112/112 tiles visible, downward trace hit an SN1Terrain tile), pose matches. Weather and time of day were not logged (no pin; ENVPROBE prints regions only); the nature's-table shot shows a partly cloudy sky at the surface, so weather is clear/partial.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (93, 147, 152) | (49, 106, 69) |
| blue/red | 1.64 | 1.41 |
| mean luminance | 136 | 92 |
| colour distance | | 101.6 |

| Aspect | Verdict |
|---|---|
| Water colour / tint | DIFFERENT: green (G 106 vs B 69), SN1 is cyan-blue |
| Fog / sight distance | CLOSE: rock formations readable in the distance |
| Light | PARTIAL: strong caustics on the sand; L 92 vs 136 (frame L 85-165 across runs, weather-dependent) |
| Terrain shape | MATCH |
| Objects | DIFFERENT: no plants; first-person hands visible |

Change since the previous analysis (2026-11-28): colour distance 30.4 -> 101.6, B/R 1.20 -> 1.41, L 142 -> 92. B/R closer to SN1 but the image is greener and darker; caustics now present.
Probe: region WLS BiomeExtinction (0.75, 0.90, 0.97).

## Update 2026-12-01 (generic MIC-albedo mapping)

run `<Workspace>/autotest/20261201_073837_samples`, build 131439, terrain loaded (trace hit), shot 2026-12-01. SN2 (49,141,106) vs SN1 (93,147,152); B/R 2.15 vs 1.64; L 119 vs 136. Before: (49,107,69), 1.41, L 92. BETTER on L; SN2 slightly greener than SN1 (SN1 is more cyan).
