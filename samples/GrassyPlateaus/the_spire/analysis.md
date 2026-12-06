# GrassyPlateaus/the_spire - analysis 2026-12-06

New sample (user F1 report `bugshots/20261206_132025_002` "the spire", 2026-12-06, played on the old build 131439; the user's own frame is `SN2/user_reference.png`).
SN1 shot 2026-12-06T05:48:53Z (sn1_run `20261206_134626`) | SN2 shot 2026-12-06T06:07:44Z, run `<Workspace>/autotest/20261206_140445_samples`, world L_SN2World, build 131439
Pose error: target yaw -88.16 / pitch -23.96 vs measured -87.27 / -22.46; camera 55 cm lower than the target (pawn -6060, camera -6035 vs -5980)
SN2 terrain: NOT CONFIRMED by the probe (no hit within 40 m below the camera; 42/42 tiles visible, HUD "Loading Shaders... 4,672"). The spire itself (imported SN1 terrain) fills the frame, so the tiles are present; the seabed is more than 40 m below this 61 m-deep camera. Water/fog/light rows are judged with that caveat.

| Metric | SN1 | SN2 |
|---|---|---|
| mean RGB | (80,128,148) | (80,148,176) |
| blue/red | 1.86 | 2.18 |
| mean luminance | 120 | 136 |
| colour distance | 34.1 | |

| Aspect | SN1 | SN2 | Verdict |
|---|---|---|---|
| Water colour / tint | muted blue-teal | brighter, more saturated cyan | CLOSE |
| Fog / sight distance | seabed 40-60 m below clearly visible with its light sand / dark rock pattern, far plateau edges visible | seabed not visible at all; the spire's lower half fades into haze | DIFFERENT (SN2 haze far too strong below the camera) |
| Light (sun rays, caustics, brightness) | faint sun shafts top left, bright sand below | even bright haze, no shafts | DIFFERENT |
| Terrain shape | hourglass spire on a rock base, second short pillar left | same hourglass spire, same proportions and outline | MATCH |
| Objects (plants, coral, fish, prefabs) | 9 floating rocks with purple crystals around the spire, red/blue plants on top and on the ledges, dark seabed patches | none (terrain only, untextured beige rock) | DIFFERENT (objects not ported) |
| Artefacts (HUD messages, "Loading Shaders" count, holes) | - | Loading Shaders 4,672; PDA "You are not on Zezura, pioneer."; no holes | - |

Change since the previous analysis: first analysis of this shot.
Probe (ENVPROBE at this view): 404 regions listed. The nearest water biome region (`..._1638079791`, centre (57600, -38400, -49750), 47 m away horizontally) has WaterFogDistance 20000, BiomeExtinction (0.942,0.941,0.951), BiomeAlbedo (0.793,0.835,1). The probe does not report `cameraInBounds`, so which region the camera is in is UNTESTED.
Main gaps: SN2 hides the seabed below the spire (in SN1 it is clear), and the floating crystal rocks and plants are missing.
