# Terrain

SN1 terrain extraction, import and in-game checks, plus legacy Lua recipes.

- [checks_origin.md](checks_origin.md) — In-game check of the SN1 origin cube.
- [checks_spot1.md](checks_spot1.md) — In-game checks of SN1 terrain at spot 1.
- [extract.md](extract.md) — SN1 terrain extraction pipeline.
- [extract_origin_mesh_fixes.md](extract_origin_mesh_fixes.md) — origin cube extraction run, non-manifold hole fix (`make_manifold`), float-tie seam fix, texture streaks, saw-toothed cube edge.
- [import.md](import.md) — Importing SN1 terrain into SN2: editor script, cook, import area.
- [import_biome_batches_later.md](import_biome_batches_later.md) — Crater port batches 4 onward (underwaterIslands, mushroomForest, kooshZone, bloodKelp, CragField, seaTreaderPath): editor-growth cause, RAM guard, test-driver fixes.
- [import_biome_batches.md](import_biome_batches.md) — Crater port batches by biome: run results, RAM/disk use, silent editor after large cells, overnight RAM thrash 2026-12-01 (state script).
- [legacy_lua.md](legacy_lua.md) — Old Lua terrain recipes and early terrain facts.
- [streaming.md](streaming.md) — Streaming the imported terrain: per-tile cost, World Partition for L_SN2World (decision, options, plan, acceptance test).
- [streaming_cost.md](streaming_cost.md) — Per-tile cost of the imported terrain and in-game RAM / VRAM measurements (SN2 lobby baseline, thrash, resident-tile budget).
- [streaming_sn1.md](streaming_sn1.md) — How SN1 streams its terrain: batch window, clipmap levels, placed-object cells.
- [streaming_sn2_wp.md](streaming_sn2_wp.md) — SN2 World Partition facts: L_Main grids, server cvars, per-player sources, editor Python API, ModActor streaming-source blocker.
