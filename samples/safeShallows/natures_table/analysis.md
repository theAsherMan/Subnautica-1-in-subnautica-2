# safeShallows/natures_table - analysis 2026-11-29

SN2 shot run `<Workspace>/autotest/20261129_213038_samples`, world L_SN2World, build 131439. Shipped settings: baked water light, fixed EV 0 + volume bias 2.4, no runtime writes, no sunrot, no ppx, no weather pin. SN2 terrain: loaded (112/112 tiles visible, downward trace hit an SN1Terrain tile), pose matches. Weather and time of day were not logged (no pin; ENVPROBE prints regions only); the nature's-table shot shows a partly cloudy sky at the surface, so weather is clear/partial.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (83, 157, 191) | (20, 115, 130) |
| blue/red | 2.30 | 6.41 |
| mean luminance | 144 | 96 |
| colour distance | | 97.4 |

| Aspect | Verdict |
|---|---|
| Water colour / tint | DIFFERENT: SN2 is green-teal, not SN1 blue-aquamarine; red is nearly gone (R 20) so B/R is far above SN1 |
| Fog / sight distance | CLOSE: table structure readable at distance |
| Light | PARTIAL: caustic patterns visible on the sand; frame L 88-96 vs SN1 144 (bakeverify run measured 150 on the same pose, so the sample view varies with weather) |
| Terrain shape | MATCH |
| Objects | DIFFERENT: no plants, coral or pipes (SN1 prefabs not imported) |

Change since the previous analysis (2026-11-28, runtime-tuned): colour distance 19.1 -> 97.4, B/R 1.97 -> 6.41, L 139 -> 96. WORSE on colour: the old numbers came from runtime ppx/sun overrides; this is the shipped bake. Caustics now appear. Hue is too green and dark, needs fog/extinction retune at source.
Probe: region WLS BiomeExtinction (0.75, 0.90, 0.97), WaterFogDistance 7500.

## Update 2026-12-01 (generic MIC-albedo mapping)

run `<Workspace>/autotest/20261201_073837_samples`, build 131439, terrain loaded (trace hit), shot 2026-12-01. SN2 (33,150,157) vs SN1 (83,157,191); B/R 4.76 vs 2.30; L 126 vs 144. Before: (20,115,130), 6.41, L 96. BETTER: luminance and green/red closer; still too little red.
