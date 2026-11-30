# GrassyPlateaus/plateaus_view - analysis 2026-11-30

SN1 shot 2026-11-29T13:46:20Z | SN2 shot 2026-11-30T09:32:22Z, run `<Workspace>/autotest/20261130_172944_samples`, world L_SN2World, build 131439
Pose error: none recorded (fixed view, yaw -134.5 UE / 225.5 SN1, pitch -15.5, 81 m)
SN2 terrain: loaded (trace hit `SM_cm1_0_0_tile_2_1` at 1156 cm, 112/112 tiles visible, HUD "Loading Shaders...")
Shipped settings: first-guess `src/modkit/biomes/grassyPlateaus.json` stamped on 53 regions (UNTESTED preset).

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (92, 119, 127) | (8, 51, 66) |
| blue/red | 1.38 | 8.8 |
| mean luminance | 114 | 43 |

| Aspect | Verdict |
|---|---|
| Water colour / tint | DIFFERENT: SN1 pale blue-grey, SN2 saturated dark blue, red nearly gone |
| Fog / sight distance | CLOSE: the far central pillar is visible in both at about the same fog depth |
| Light | DIFFERENT: SN2 under half SN1's luminance; rock reads olive-green and unlit, no bright sand floor |
| Terrain shape | MATCH: mesa on the right, shelves left and bottom, central pillar |
| Objects | DIFFERENT: no white sand, red coral, anemones, lifepod or fish (not imported) |

Calibration 2026-11-30 (run `<Workspace>/autotest/20261130_195407_samples`, weather unpinned, baked WLS ext (0.9853,0.9849,0.9876), sky ext (0.9781,0.9801,0.9834), bias 3.024 -> 2.95): mean RGB (13, 70, 76), B/R 5.73, L 58 (was (8,51,66), 8.8, 43; SN1 (92,119,127), 1.38, 114). This is the first waypoint, so the frame is read while shaders still load (settled frames were about L 75 in sweeps); predicted L 115 was not reached. Remaining limiter: baked MIC albedo/extinction colour (UNTESTED sweep `biomecal3.json`).

Change since the tester's F1 shot (2026-11-29, before the exposure-bias fix): L 17 -> 43, B/R 126 -> 8.8. Best of the three new views; still too dark and blue.
Next: higher exposure bias and a less blue extinction (let red through).

## Update 2026-12-01 (generic MIC-albedo mapping)

run `<Workspace>/autotest/20261201_073837_samples`, build 131439, terrain loaded (trace hit), shot 2026-12-01. Mean RGB SN2 (174,140,129) vs SN1 (92,119,127); B/R 0.74 vs 1.38; L 146 vs 114. Before: (13,70,76), B/R 5.73, L 58. MIXED: brightness closer, but hue now too warm: whole scene salmon/orange (compare.png), SN1 is blue-teal. Plateau albedo/red balance too strong (bias 2.95 and MIC albedo exp(-20*dsigma) over-pass red). Terrain shape matches. Needs a further tuning pass.
