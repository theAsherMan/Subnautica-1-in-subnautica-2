# Map build recipe: building an SN1 area in L_SN2World

Index of every step needed to turn one SN1 area into a playable area of our replacement map `/Game/Mods/SN2EmptyWorld/L_SN2World`, in build order.
Each step names the tool, the current status and the note that holds the details. Details live in the linked notes; keep this file a short index and
update a step's status here when its note changes. Written 2026-11-29 from the notes as they stood that day; absorbs the old 2026-11-14 "Add a biome" list
from the superseded `<Workspace>\WORLD_MODDING_NOTES.md` (outside git, history only).

## Scope decisions
- Target level: our own `L_SN2World`, not an edited `L_Main` (user, 2026-11-18; `research/sn2/l_sn2world_map.md` "World replacement — options").
- Content goes in at source (modkit editor scripts, cooked into `SN2EmptyWorld`), not as Lua patches at launch. Lua is for tests and thin runtime glue.
- Coordinates: UE (X, Y, Z) cm = 100 * (unity.z, unity.x, unity.y), offset (0, 0, 0): SN1 origin = lifepod start, SN1 sea level = SN2 ocean surface
  (`research/terrain/import.md` "5. SN1 import design"; derivation UNTESTED, imports at these coordinates look right, VERIFIED 2026-11-23).
- Decorations use SN1's own meshes and textures; breakable resources use SN2's resource Blueprints; an SN1 resource with no SN2 type gets an obvious
  "NOT IMPLEMENTED" placeholder (user, 2026-11-26; `research/features/resources.md` "Resources / flora").
- **Audio uses SN2's own music and ambience only; SN1 ambience is not researched or ported (user, 2026-11-29).**
- Distribution: ship a converter that runs on the user's own SN1 install, never SN1-derived data (`research/status.md` "Distribution target").

## Steps
| # | Step | Tool / recipe | Status | Details |
|---|---|---|---|---|
| 0 | Replacement map (once) | `src/modkit/scripts/sn2world_map.py`, ModActor graph `sn2emptyworld_graph.py` | VERIFIED 2026-11-18..2026-11-27 | `research/sn2/l_sn2world_map.md`, `l_sn2world_pod.md`, `l_sn2world_water.md` |
| 1 | Terrain | `bash src/tools/sn1_import_area.sh "<area>"` (skill `import-area`) | VERIFIED 2026-11-29 (Safe Shallows, 6 cells) | `research/terrain/import.md` "Import an area" |
| 2 | Base-building ground | automatic in step 1 | VERIFIED 2026-11-28 / 2026-11-29 | `research/features/base_building.md` |
| 3 | Water look per biome | `sn1_biome_transfer.py`, `sn2world_water_mats.py`, `sn2world_exposure.py`, `sn2world_water_light.py` | Safe Shallows calibrated VERIFIED 2026-11-28; at-source light bake FAILED 2026-11-29 (OPEN) | `research/features/biome_look.md` |
| 4 | Caustics | `sn2world_ocean_tick_bake.py` | FIXED 2026-11-29 | `research/features/caustics.md` |
| 5 | Decorations (SN1 meshes) | `sn1_objects.py`, `sn1_extract_prefabs.py`; SN2 placement not built | extraction VERIFIED 2026-11-26; placement not started | `research/sn1/objects.md`, `research/sn1/assets.md` |
| 6 | Breakable resources | editor spawn of `BP_ResourceNode_*` | editor placement VERIFIED 2026-11-26; in game UNTESTED (OPEN) | `research/features/resources.md` |
| 7 | Creatures and spawn zones | `UWEBoxWorldZone` + region DA | UNTESTED; no SN1→SN2 species mapping yet | `research/features/placement.md` "Creature spawns" |
| 8 | Temperature | `BP_AreaTemperature_Proto_C` | UNTESTED | `research/features/placement.md` "Hot / cold area" |
| 9 | Music and ambience | `UWEMusicVolume`, `FMODAmbientSound` | UNTESTED | `research/features/placement.md` "Music and ambience" |
| 10 | Creature navigation | Mercuna nav volumes | UNTESTED, not started | `research/features/placement.md` "Creature spawns" |
| 11 | PDA entries | content plugin | UNTESTED (2026-11-14 notes only) | this file, step 11 |
| 12 | Boundary, streaming, RAM | edge ring, World Partition cells | OPEN (recommendation 2026-12-01, UNTESTED) | `research/terrain/streaming.md` |
| 13 | Verify the area | `sn1_import_area.sh` test stage, "use the samples", `uwconfirm_sn2` | VERIFIED tools 2026-11-27 / 2026-11-29 | `samples/README.md`, `research/process/autotest.md` |

### 0. Replacement map (once, already built)
- `sn2world_map.py` builds `L_SN2World` from `L_Main` copies: pod moved to the origin, ocean `BP_Ocean_C` with `CollisionBoxes` cleared, sky,
  standalone water region at (0, 0, -5e6) plus an air volume, and a single `BP_ShallowsPlayerStart_C`, so New Game starts in the pod with the intro skipped.
  VERIFIED 2026-11-18 (map), 2026-11-19 (pod, swim physics), 2026-11-22 (start), 2026-11-27 (region water MID, blue water).
- Open: character select is missing on this path, (`research/sn2/l_sn2world_map.md` "Open problems"). L_SN2World is a World Partition map since 2026-12-01 (`research/terrain/streaming.md` "Conversion of L_SN2World"); the lifepod data-layer error is gone with it.
  Cooked differences against L_Main are listed in `research/sn2/l_sn2world_water_region.md` "Task B".
- **Gotcha:** any editor load and save of `L_SN2World` can drop the ocean tick bake and darken the whole map. Re-run step 4 after any script that saves the map.

### 1. Terrain
- One command: `bash src/tools/sn1_import_area.sh "<area>" [--dry-run]`. It resolves cells, extracts each 160 m cube from the SN1 octrees, runs the
  topology and seam gates, imports the cells as Nanite StaticMeshActors tagged `SN1Terrain`, cooks, installs, and checks in game.
  Idempotent: `<Workspace>/sn1_import/state.json`. Named places: `src/tools/sn1_areas.json`.
- Status: Safe Shallows (origin plus 6 cells, 112 terrain actors, cooked `SN2EmptyWorld.ucas` 1.31 GB) VERIFIED 2026-11-29, run 7, 12 shots.
- Open: per-voxel material table, texture streaks, extractor scaling, and the SN1 arch/tower at spot 1 (voxel terrain or prefab?)
  (`research/terrain/import.md` "Open items for terrain import"). Terrain disappeared for the user twice (`research/terrain/checks_origin.md`
  "Imported terrain disappears"). Seafloor grass is per terrain chunk in SN1 (`VoxelandGrassBuilder`), not a placed object, and is not ported (`research/sn1/objects.md`).

### 2. Base-building ground (Habitat Builder)
- Every SN1 terrain StaticMesh needs a `UWEAssetUserData` with `DA_SandSurfaceData`; otherwise `IsGroundSurface` rejects it and the builder refuses placement.
  `sn1terrain_import.py` adds it (`sn1terrain_udata.add_ground_udata`) and asserts it after reload. After a tile re-import done any other way, run `sn1terrain_ground_udata.py`.
- Status: VERIFIED 2026-11-28 (placement works in game); run 7 of 2026-11-29 showed groundSurface on 112 of 112 actors.

### 3. Water look per biome
1. SN1 biome boxes: `python -I src/tools/sn1_biome_transfer.py <biome> --settings <waterbiomes dump>` writes `<Workspace>/sn1_biomes/<biome>.json`
   (box regions and converted water light) (`research/features/biome_shallows_boxes.md`).
2. Place the box regions (`BP_UWEWaterBiomeRegionActor_C`) and bake the water MIC values at source with `sn2world_water_mats.py`.
   `BiomeRegionVolumeType` = 1 is set at runtime by the ModActor graph.
2b. Stamp the biome look (added 2026-11-29): regions tagged `SN1Biome_<biome>` get WaterLightSettings, MIC and region post-process from `src/modkit/biomes/<biome>.json` via `sn1biome_stamp.py` (`src/modkit/biomes/README.md`; `research/features/biome_ambience.md` section 4). Re-bake the ocean tick after the save, then cook.
3. Exposure: the `SN2_ExposurePPV` post-process volume (`sn2world_exposure.py`). Luminance comes from the exposure bias, hue from the MICs
   (`research/features/biome_look.md` "6c. Underwater calibration").
4. Sun and sky extinction, fog: the ocean region `WaterLightSettings` and the sky fog `VolumetricFogExtinctionScale` (`sn2world_water_light.py`;
   `research/features/sn2_water_lighting.md`, `sn2_water_fog.md`, `sn2_water_calibration.md`).
- Status: Safe Shallows calibration VERIFIED 2026-11-28 (natures_table meets acceptance; ravine too bright). The at-source bake of step 4 (bias 2.4 fix) VERIFIED 2026-11-29: bakeverify nt L 150, ravine 36-41, small_hill 165 (`research/features/sn2_water_calibration.md` "At-source bake and verify"). Shipped-settings samples are greener/darker than SN1 (nt L 96, B/R 6.41): hue tuning open (status Next steps 21/23).
- Open: local look from the 42 boxes, sight distance, god rays, haze/weather per run, other biomes (`research/features/biome_look.md` "Status and next steps").

### 4. Caustics
- The ocean actor must tick, or `RT_Caustics` is never written. `sn2world_ocean_tick_bake.py` restores the CDO tick values on `BP_Ocean_C_0`.
  `sn2world_map.py` step 8 calls it (a full rebuild that exercises this is UNTESTED).
- Check after any map save: the reloaded ocean T3D must have no `bCanEverTick=False` (`sn2world_tick_probe.py`).
- Status: FIXED 2026-11-29 (`research/features/caustics.md`). The same baked tick trap exists on 3 more pod classes; whether they need to tick is UNTESTED.

### 5. Decorations (plants, coral, rocks, doodads, with SN1 meshes)
- SN1 side done: placed objects decoded per cell (`src/tools/sn1_objects.py`; origin cube 12,362 objects), runtime slots modelled (`research/sn1/objects_slots.md`),
  and 213 prefabs exported as one baked mesh per prefab (`sn1prefab-mesh-v1` `mesh.json`, UE axes/cm) by `src/tools/sn1_extract_prefabs.py`.
  VERIFIED 2026-11-26 (`research/sn1/assets.md`).
- SN2 side not started: import each prefab mesh as a StaticMesh (Geometry Script path as for terrain), recreate materials (SN1 triplanar
  rocks project from world position, `research/sn1/assets.md` §4), and place instances as instanced static meshes per prefab (plan in
  `research/terrain/extract.md` "Whole-map pipeline", Stage 2).
- Decide whether slot-spawned objects (rolled at runtime in SN1) use a fixed seeded draw (`sn1_objects.py sample --seed 1`) or SN2's spawn system.

### 6. Breakable resources
- Map each SN1 outcrop or pickup to an SN2 Blueprint (mapping table in `research/features/resources.md` "SN1 breakable resources -> SN2 resource Blueprints").
  Place with editor Python: `unreal.load_class(None, ".../BP_ResourceNode_<X>.BP_ResourceNode_<X>_C")` + `spawn_actor_from_class`, tags `SN1Res`; class defaults supply everything.
- Status: editor placement, save and reload VERIFIED 2026-11-26. Survives the cook, breaks, drops, `ResourceId` sharing: UNTESTED (OPEN). Placeholder for no-SN2-type resources: design only.

### 7. Creatures and spawn zones
- Systemic spawns: a `UWEBoxWorldZone` (box 100 x 200 x 120 m) whose `RegionAsset` is a `UWEWorldRegionDataAsset`; copy `DA_L_Template_World` + `_Config`
  and list `DA_WPResource_*` entries (species, density, surfaces). Per-species caps: `PopSettings/DA_<Creature>PopulationSettings`. Home areas: `UWEHabitationVolume`.
- Status: class and property names VERIFIED 2026-11-14 (`research/sn2/world_systems.md` "Spawn system"); never spawned or tested in L_SN2World (UNTESTED).
- Not started: an SN1 creature → SN2 species table (SN1 creature slots are in `research/sn1/objects_slots.md`). `build_idea.md` prefers reusing SN2 creatures where they fit.

### 8. Temperature (hot and cold areas)
- Spawn `BP_AreaTemperature_Proto_C`; set `Temperature`, `Radius`, `ContributionType`, `BoxExtent` on `BPC_AreaTemperatureRegionVolume_Proto_C`.
  Heat damage and resistance items already work through the player's effects. Vents: `BP_BO_HeatVent_{Small,Medium,Large}_C`. UNTESTED.

### 9. Music and ambience (SN2 assets only)
- Music: `UWEMusicVolume`, `MusicVolumeComponent.Config` = a `DA_Music_*_Playlist` (`/Game/Data/AudioData/MusicData/`), `Priority` above neighbours.
  Playlists exist for shallows, plateaus, coral gardens, sparse plains, caves and more (`research/sn2/world_systems.md` "Audio").
- Ambience: `FMODAmbientSound` with an existing event (`/Game/FMOD/Events/sfx/environment/ambience/underwater/...`) or the `DA_Ambience_*` data. No new banks needed.
- Choosing which SN2 playlist goes with which SN1 biome is a per-biome design choice. Status: UNTESTED.

### 10. Creature navigation
- SN2 creatures use Mercuna 3D nav (`MercunaNavGridVolume`, baked octrees; 39+ in L_Main). New terrain has no pathing until nav volumes are placed
  and baked in the modkit. The 17-actor list of L_SN2World (`research/sn2/l_sn2world_map.md` "Replacement map L_SN2World") has no nav volume,
  so L_SN2World probably has no nav at all (inferred, not checked in the editor). UNTESTED; needed before step 7 can be judged.

### 11. PDA entries (databank, scans)
- From the 2026-11-14 notes: `DatabankEntry` / `ScanData` / story goals via a content plugin (auto-scanned from `<GameDir>/Mods/`), so the PDA
  knows the area. Asset counts in `research/sn2/assets.md` "Gameplay data". UNTESTED, low priority.

### 12. World boundary, streaming and RAM
- Boundary: `BP_EdgeOfWorldVolume_C` ring (58 in L_Main, z = +100 m); `BP_Ocean_C.BodySize` 10 km square. The SN1 map footprint needs the ring
  moved or rebuilt (`research/terrain/import.md` "5. SN1 import design", step 4). UNTESTED.
- Whole map: 160 m cubes, a 26 x 20 x 26 world. At 15 cell sets (240 tiles, 2.9 GB cooked) the game and the editor hit the RAM wall (2026-11-30); imports are paused until the
  terrain streams by player distance. Recommendation (2026-12-01, UNTESTED): World Partition for L_SN2World, tiles in their own runtime partition, per-player sources built in,
  plus NavCollision off per tile; plan, acceptance test and the ModActor blocker: `research/terrain/streaming.md`. Never-loaded SN2 terrain is solved by design (own level).
- Alternative delivery: the first-launch builder builds meshes on the user's PC instead of shipping a cooked pak (`research/sn1/first_launch_builder.md` §10, UNTESTED).

### 13. Verify the area
- Terrain: the import's own test stage (camera per cell, line trace HIT, shots).
- Look: say "use the samples" (`samples/README.md`); retake SN2 photos after any change. Regression: `uwconfirm_sn2` after any change to the map or the ModActor.
- Every in-game run can hit the open lobby-to-world GC watchdog crash; the harness retries once (`research/crashes/gc_watchdog.md`).

## Rules that apply to every step
- Heavy work (editor, cook, game, SN1) takes the heavy lock (`CLAUDE.md` "Parallel sessions").
- Install right before launch; the game folder is shared. Cook and install with `src/modkit/tools/cook_install.sh`, with `SN2_ALLOW_ATTACH_ABORTS=1`
  for the 2 known ocean `AttachTo` lines (`research/code/modkit_scripting.md`).
- After an editor script saves `L_SN2World`, check that the ocean still ticks (step 4) and that other sessions' actors survived (112 `SN1Terrain`, pod, region, air volume).
