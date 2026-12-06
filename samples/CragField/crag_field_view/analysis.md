# CragField/crag_field_view - analysis 2026-12-06

SN1 shot 2026-12-06T06:55:36Z | SN2 shot 2026-12-06T07:07:43Z, run `<Workspace>/autotest/20261206_150535_samples`, world L_SN2World, build 131439 (old build)
Pose error: target yaw 90.0 / pitch -15.0, measured yaw 89.08 / pitch -14.06 (pawn z -17368.7 cm vs plan -17289 cm: the pawn settled 80 cm lower)
SN2 terrain: loaded (trace hit SM_c0_0_m2_tile_1_1 at 335 cm, 21/21 tiles visible, HUD "Loading Shaders... 4,824")

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (29,78,83) | (2,12,27) |
| blue/red | 2.83 | 12.14 |
| mean luminance | 68 | 11 |
| colour distance | 90.9 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | teal green-blue, bright | near-black navy, blue only | DIFFERENT |
| Fog / sight distance | clear, far ridge visible | seabed fades into black within a few metres | DIFFERENT |
| Light (sun rays, caustics, brightness) | caustic light on pale sand, lum 68 | almost no light at 174 m, lum 11 | DIFFERENT |
| Terrain shape | sand slope rising to a rock ridge at the upper right | a slope rising to the right is faintly visible as a dark silhouette | CLOSE (shape only, barely visible) |
| Objects (plants, coral, fish, prefabs) | gorgonian plants, tube plant, rock, a creature | none | DIFFERENT (objects missing) |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | none | PDA message "You are not on Zezura, pioneer." and "Loading Shaders... 4,824" in the HUD; no holes | n/a |

Change since the previous analysis: first pair for CragField (no previous analysis).
Probe (ENVPROBE at this view): no `ENVPROBE crag_field_view` line in the game log, so the region weights at this pose were not read. The CragField preset is cooked (see `research/features/biome_ambience.md`) but this view is as dark as the other deep presets; whether the region applies here is UNTESTED.
