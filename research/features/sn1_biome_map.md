# SN1 biome map (biomeMap.bin, biomes.csv)

Split out of `research/features/biome_look.md` 2026-12-06 (water look and calibration stay there).

## 6. Biome map
- `biomeMap.bin` = 2-byte header + 1024 x 1024 `uint8` cells, 4 m per pixel across 4096 m. Values 0-18 index `biomes.csv`. **VERIFIED (2026-11-19, file)**
- `biomes.csv` has a header line `name`; skip it, then the order is 0-based (index mapping confirmed by the signals.csv check below):

  | Index | Biome | Index | Biome |
  |---|---|---|---|
  | 0 | safeShallows | 10 | crashZone |
  | 1 | kelpForest | 11 | void |
  | 2 | grassyPlateaus | 12 | sparseReef |
  | 3 | underwaterIslands | 13 | dunes |
  | 4 | mushroomForest | 14 | bloodKelp |
  | 5 | kooshZone | 15 | mountains |
  | 6 | grandReef | 16 | seaTreaderPath |
  | 7 | arctic | 17 | bloodKelpTwo |
  | 8 | inactiveLavaZone | 18 | CragField |
  | 9 | unassigned | | |

  - The most common value is 11 (359,220 px), "void" around the edges. 7, 8 and 9 never occur.
- Deep biomes (Lost River, Lava Zones) are not in this 2D map; they come from the atmosphere volumes (§5).
- **Axis orientation: `row = floor((unity.z + 2048) / 4)`, `col = floor((unity.x + 2048) / 4)`** (pixel centre: `x = col*4 - 2046`, `z = row*4 - 2046`). All 8 flips/transposes were tested against `signals.csv`; this one matches every row whose biome is in the 2D map (10/14). The 4 misses are floatingIsland, JellyshroomCaves, lavazone and one underwaterIslands entry at the lavazone position, all volume biomes. Pixel (512, 512) = origin/lifepod = safeShallows. **VERIFIED (2026-11-24, file + signals.csv)**
  ```python
  m = np.frombuffer(open(B + "biomeMap.bin", "rb").read()[2:], dtype=np.uint8).reshape(1024, 1024)  # m[row=z, col=x]
  names = [l.strip() for l in open(B + "biomes.csv").read().splitlines()[1:] if l.strip()]
  ```
- How SN1 picks the biome at a point (decompiled `WaterBiomeManager.GetBiome`): if an `AtmosphereVolume` encloses the point, its `overrideBiome` wins; otherwise `LargeWorld.GetBiome(pos)` reads this 2D map (the open-water fallback). **VERIFIED (2026-11-24, decompiled code)**
- **Safe Shallows (value 0), 4-connected components** (Unity metres; computed from the file 2026-11-24):

  | Component | Pixels | Area | x range | z range | Centroid (x, z) |
  |---|---|---|---|---|---|
  | Main (contains origin) | 18,827 | 0.301 km² | -248 ... 536 | -508 ... 388 | (51, -83) |
  | West lobe | 4,394 | 0.070 km² | -924 ... -388 | 60 ... 260 | (-665, 157) |
  | Stray pixel | 1 | - | 508 | 104 | - |

  Main-area border pixels by neighbour: kelpForest 637, grassyPlateaus 270, crashZone 86, mushroomForest 12. The shape is irregular, so the SN2 transfer uses a box decomposition (`research/features/biome_shallows_boxes.md`).
