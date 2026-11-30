# JellyshroomCaves/mushroom_cave_view - analysis 2026-11-30

SN1 shot 2026-11-29T13:46:37Z | SN2 shot 2026-11-30T09:32:28Z, run `<Workspace>/autotest/20261130_172944_samples`, world L_SN2World, build 131439
Pose error: none recorded (fixed view, yaw -17.1 UE / 342.9 SN1, pitch -20.8, 213 m)
SN2 terrain: loaded (trace hit `SM_cm1_0_0_tile_3_0` at 1976 cm, 112/112 tiles visible, HUD "Loading Shaders...")
Shipped settings: first-guess `src/modkit/biomes/jellyshroomCaves.json` on 1 region (box +-36 x +-41 m around Unity (-358, -208), y -240..-115; UNTESTED preset: SN1 sun 0 and ambient 0 -> bias -0.6, leak 0).

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (78, 34, 104) | (1, 2, 2) |
| blue/red | 1.34 | 2.2 |
| mean luminance | 48 | 2 |

| Aspect | Verdict |
|---|---|
| Water colour / tint | not judged: frame black |
| Fog / sight distance | not judged |
| Light | DIFFERENT: SN2 black apart from the HUD; SN1 lit magenta/purple by the glowing jellyshroom caps and a coloured light |
| Terrain shape | not judged (cannot be seen) |
| Objects | DIFFERENT: no jellyshrooms, stalactites or coral (not imported) |

Change since the tester's F1 shot: L 0.8 -> 2. No real change.
Verdict: SN1 lights this cave with emissive objects and a light, not with water settings (sun 0, ambient 0). A water preset alone cannot reproduce it; it needs a purple fill (region ambient/emissive) or the glowing objects and lights ported.

## Update 2026-12-01 (generic MIC-albedo mapping)

run `<Workspace>/autotest/20261201_073837_samples`, build 131439, terrain loaded (trace hit), shot 2026-12-01. Mean RGB SN2 (2,3,4), L 3 vs SN1 (78,34,104), L 48. Unchanged: preset deliberately not touched this round; still black.
