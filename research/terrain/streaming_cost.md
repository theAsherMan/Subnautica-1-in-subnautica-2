# Streaming the imported terrain: per-tile cost and RAM measurements

Split from `research/terrain/streaming.md` (investigation of 2026-12-01), which holds the streaming decision, options, plan (section 5, with the step-0 spike), acceptance test and open points.

### 1. Per-cell cost
Static numbers (**VERIFIED 2026-12-01**, `retoc list --path --size` of the installed `SN2EmptyWorld.utoc`, and uaa export sizes of three tiles):
- 15 sets = 240 tile meshes, 25.04 M triangles (sum of `<Workspace>/sn1_extract/<set>/summary.json`, average 104k per tile, largest 276k). Cooked container 2,938 MB compressed; **uncompressed 4,581 MB export data + 734 MB bulk (Nanite streaming pages)**; per tile 19.1 MB export + 3.1 MB bulk on average, per set 220 - 580 MB (average 305 MB export + 49 MB bulk). About 183 bytes of export data per triangle.
- Composition of a cooked tile (three tiles read: `SM_cm2_0_0_tile_2_2` 11.77 MB, `SM_c1_0_0_tile_1_1` 13.2 MB, `SM_origin_tile_0_0` 38.5 MB): **NavCollision 48 - 49 %** (5.79 / 6.50 / 18.44 MB), **BodySetup (complex collision) 28 - 31 %** (3.34 / 3.74 / 11.92 MB), StaticMesh incl. Nanite root data 21 - 22 % (2.64 / 2.95 / 8.17 MB), plus the bulk file (Nanite pages, streamed, 2.2 MB in the first tile).
- The NavCollision export is a second copy of the collision triangles for navmesh export. `UStaticMesh::bHasNavigationData` (`has_navigation_data` in Python) is documented in engine source as "set to false for distant meshes to save memory on collision data" (`Engine/Classes/Engine/StaticMesh.h`). SN2 creatures use Mercuna, and the map has no nav volume. Setting it false on all tiles should remove about half of the export bytes per tile. **UNTESTED** (nobody has flipped it, cooked and run).
- Nanite: the game sets `r.Nanite.Streaming.StreamingPoolSize 512` and `MaxPoolSizeInMB 1024` (device profile lines in the game log), so the Nanite GPU geometry pool is capped no matter how many tiles exist; the root pages of every loaded mesh must stay in it. No Nanite or VRAM warnings in the plateaus run log.
**Measured in game, one run, plan `sn1area_grassyplateaus` (15 sets = 240 tiles), `--input engine`, hidden desktop, `src/tools/ram_sample.ps1` at 1 sample/s, 2026-12-01 07:00 - 07:09 local** (run `autotest/20261201_065920_sn1area_grassyplateaus`, CSV `<Workspace>/reports/inv_streaming_game_ram.csv`; **LOGGED 2026-12-01**: numbers are read from the sampler, the run itself ended `TIMEOUT`, see below):

| moment | game private bytes | game working set | GPU used (whole card) | system free RAM |
|---|---|---|---|---|
| process start, before lobby (07:00:40) | 0.3 GB | 3.1 GB | 0.65 GB (other apps) | 5.6 GB |
| **lobby, up for play** (07:02:01 - 07:02:12) | **11.5 - 11.6 GB** | 9.6 - 9.7 GB | 4.6 - 4.8 GB | 0.7 - 0.9 GB |
| lobby torn down, world loading (07:02:35) | 10.1 GB (lowest) | 8.6 GB | 4.6 GB | 1.7 GB |
| **world loaded, flat from 07:03:31** | **14.4 - 14.5 GB**, peak 14.66 GB | 9.3 - 10.0 GB (trimmed by Windows) | 5.08 - 5.14 GB | 0.2 - 0.4 GB (min 196 MB) |

- **The SN2 lobby alone takes 11.5 GB private / 9.6 GB working set on this 16 GB machine**: private bytes jump from 3.3 GB to 11.5 GB in the 35 s around "lobby up" (07:01:27 - 07:02:01). Only about 1.4 GB of it is released when the lobby world is torn down. So SN2 itself leaves about 2 - 5 GB of the 16 GB for everything we add (VS Code, Defender, Steam and the OS take the rest). This, not the terrain, is why the wall is hit so early.
- **Terrain cost (upper bound, cannot be separated further with one run):** world loaded minus the post-teardown low point = +4.3 GB private; minus the lobby value = +2.9 GB. Both include the in-world SN2 baseline (player, HUD, systems), so the 240 tiles cost at most **about 18 MB private per tile, 290 MB per 16-tile set** and plausibly 12 MB / 195 MB. That is the same size as the static export data (19.1 MB per tile). **Plan with 19 MB per tile = 300 MB per set.** A clean split needs the step-0 spike map (16 tiles) or a run on an empty L_SN2World; not done.
- **VRAM is not the constraint:** the whole card goes from 4.6 - 4.8 GB (lobby) to 5.1 GB with the world, so all of world + terrain is at most about 0.45 GB, at most about 1.9 MB per tile (Nanite streams pages on demand, pool capped). The card has 8 GB and other apps use 0.6 GB.
- **Memory thrash is a cost of its own:** same plan and same installed pak: LoadMap of L_SN2World took **239 s** here against **69.9 s** on 2026-11-30, `Bringing up level for play took` 14.9 s against 6.9 s, and the sampler (and so the whole machine) produced no sample from 07:04:56 to 07:07:24 (150 s freeze, working set trimmed to 1.65 GB, commit 28.7 GB of the 43 GB limit, pagefile 1.3 - 2.1 GB). The harness then hit its 420 s timeout (`TIMEOUT`, `FORCED_KILL` after the clean quit did not finish; no crash; the first timeout of this plan; the timeout was based on one good run, **not** a harness fault). The run never returned to the lobby, so the "after quit" figure was not measured. Any acceptance test must therefore set its timeout from the free RAM at start, or run with the editor, browser and other Code windows closed.
- Budget: in-world SN2 leaves about 1.5 - 2 GB for us at best, so **at most about 50 resident tiles (about 1 GB at 19 MB; about 0.5 GB with NavCollision off) is the design limit.** Tiles are 125 m (16 per 500 m set), so a source with loading range 300 m (planned initial value) keeps 30 - 40 tiles (cells touching the circle), about 0.7 GB; about 400 m is the ceiling, a second player standing elsewhere doubles it.

Earlier RAM data and why it could not separate terrain from baseline (**VERIFIED 2026-12-01**, `<Workspace>/reports/batch2_ram.log`, `autotest/20261130_214100_sn1area_grassyplateaus/Subnautica2.log`):
- The game already held 9.4 GB working set in the lobby, before L_SN2World began to load (21:42:25 local, with the log lines `LogStaticMesh: [SM_...] Mesh is marked for CPU read.` showing a start-up preload of SN2's own assets, 15 s); during the world load it moved only between 8.7 and 9.8 GB, then fell to 4.8 GB when the world was torn down. Free RAM was already about 1 GB before the world load and 300 MB at the peak, so Windows was trimming the working set: working set is the wrong metric under this pressure. The sampler `src/tools/ram_sample.ps1` records private bytes (commit), system commit, pagefile and GPU memory instead.
- LoadMap of L_SN2World takes 28.9 s with 7 cell sets (112 tiles), 48.7 s with 13, 69.9 s with 15 (game logs of the three area runs): linear in tile count, about 0.3 s per tile.
- Same machine: editor private bytes were about 20 GB (working set 4 GB) with 15 sets loaded (sample 2026-12-01 06:38, ambience stamp running); pagefile peak 6.1 GB, `D:\pagefile.sys` 26.8 GB. GPU is an RTX 2060 SUPER with **8 GB** VRAM (`nvidia-smi`), not 4 GB.

### 2. Stock L_Main vs L_SN2World memory (investigator 2026-12-04, offline reads only)
Question (user, 2026-12-04): SN2's world is bigger than ours and does not overload RAM; why. Answer: in game it does not differ much; the overload is the editor import.
- **In game, same range.** Stock L_Main (build 131439, 32 min): private 10.0-12.6 GB, mean 10.9 GB (`<Workspace>/reports/memory_log.csv`; map attributed from the probe notes). L_SN2World on World Partition: 9.0-10.8 GB (`20261201_115838_sn1stream`). SN2 lobby alone: 11.5 GB (section 1). LOGGED (2026-12-04, recorded runs, no new run).
- **How L_Main bounds memory.** VERIFIED (2026-12-04, old `L_Main.json` dump, build 131439):
  - Four runtime grids: MainGrid loading range 12,800 cm; LongRangeGrid 30,000; HLOD0_256m_512m 51,200; HLOD1_512m_1024m 60,000. The two HLOD grids are `bClientOnlyVisible`.
  - Tiny cells: build 141370 has 13,200 `L_Main/_Generated_` cells. Cooked size: median 10.6 KB, p90 212 KB, total 1,437 MB. Only 865 carry a `.ubulk` (2,676 MB, about the 869 HLOD actors: HLOD proxy bulk, about 3.5 MB each).
  - Terrain: 5 Landscape actors and instanced kit meshes. `SM_*` median export 172 KB, bulk 346 KB.
  - Rock collision comes from `LODForCollision` 3: BodySetup 76-81 KB.
  - Caps: `r.Nanite.Streaming.StreamingPoolSize 512`, `r.Streaming.PoolSize 600/800`.
- **Ours.** VERIFIED (2026-12-04, `retoc list --path --size` of the 12-01 `SN2EmptyWorld.utoc`, 456 tiles):
  - Per tile: `SN1Terrain` export 8.2 MB (about SN2's p99 mesh) and bulk 2.8 MB. That is 5.0 GB in all, against 4.1 GB for all of L_Main's cell data.
  - The tile's largest part is full-resolution complex collision.
  - No HLOD is built (415 cells, 2.4 KB median, tile actors only).
  - Default grid; 20-63 tiles resident, about 0.2-0.7 GB.
- **Editor import cost per tile.** LOGGED (2026-12-04, `[SN1Mem]` deltas of 40 import logs, 288 tiles):
  - Mean net growth 113 MB (median 82, p90 259).
  - The create call itself: -18 MB. Create → save (the property edits): **+133 MB**.
  - Cause from engine source (UE 5.6 modkit), UNTESTED:
    - `UStaticMesh::PostEditChangeProperty` (`StaticMesh.cpp` ~5025-5107) ends in an unconditional `Build()`.
    - Python `set_editor_property` notifies by default.
    - `UStaticMesh::SetMaterial` also notifies, inside an `FScopedTransaction`.
    - So the old recipe built each tile at least 4 times.
    - `fallback_percent_triangles = 1.0` makes the Nanite fallback a full-resolution copy (`NaniteBuilder.cpp` ~599-609).
- **Applied 2026-12-04 (UNTESTED, editor not usable on build 141370 yet):** `src/modkit/scripts/sn1terrain_import.py` puts the Nanite settings into the create options, then sets the materials (`static_materials`), the collision flag and the ground data with `notify_mode NEVER` (`setq`). The last edit, `has_navigation_data = False`, notifies once and gives the single rebuild. Check on the next import: the `after quiet edits` and `after save asset` `[SN1Mem]` lines, and whether the per-tile growth drops below 133 MB.
- **Not applied, needs a measurement first:**
  - (a) A reduced Nanite fallback (`RELATIVE_ERROR` about 0.1-0.25, roughly 0.2-0.5 m on a 125 m tile). It probably also coarsens complex collision, since collision comes from the fallback LOD (UNTESTED), so ground traces and Habitat Builder placement must be checked.
  - (b) A dedicated `SN1Terrain` grid at 15,000-20,000 cm (`streaming.md` section 5 step 6). It saves at most about 0.5 GB.
  - (c) A low-poly collision mesh, as SN2's `LODForCollision` does.
  - Decisive test: an editor probe building one about-100k-triangle tile per variant in a fresh editor (current recipe / single build / + fallback RE 0.2 / non-Nanite / + no complex collision), then cooking and comparing `retoc list --path --size`.
- **Lowest system Available MB (16 GB PC)** (LOGGED 2026-12-04, re-read of `<Workspace>/reports`). "Available" includes the reclaimable standby cache.

  | Run | Lowest | Median | Below 500 MB | Process at the low point |
  |---|---|---|---|---|
  | Game on L_SN2World before the World Partition conversion (`inv_streaming_game_ram.csv`, 12-01 07:00) | 196 MB | 1,099 MB | 102 of 297 samples | game private up to 14.7 GB |
  | Game on L_SN2World after the conversion (`ram_uwi_retest.csv`, 12-01 14:24) | 536 MB | 2,034 MB | 0 | game private 10.8 GB |
  | Editor import, batch 2 (`batch2_ram.log`, 11-30) | 160 MB | 3,183 MB | 9 of 437 samples | editor working set 9.2 GB |
  | Editor, CragField state script (12-01 22:43) | no sampler ran | | | editor private 15.0 GB, thrashed |

- Not a map-size problem: the GC watchdog in the lobby purge (`research/crashes/gc_watchdog.md`; same stack on L_Main).
