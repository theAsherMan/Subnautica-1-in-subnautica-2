---
name: import-area
description: Import an area of the Subnautica 1 map into the Subnautica 2 replacement world (L_SN2World) with one command. Use when the user says "import <area>", "import the safe shallows", "bring <biome or place> over from SN1", "add SN1 terrain for X", or asks for more SN1 terrain in SN2.
---

# Import an SN1 area into SN2

One command does everything: resolve the area to cube cells, extract each cell from the SN1 game files, check the meshes, check the seams to neighbours,
import into the editor (one session), cook, install, and verify in game.

```
bash src/tools/sn1_import_area.sh "<area>" [--dry-run] [--replace-legacy spot1] [--reimport-all] [--no-test] [--regress]
```

`<area>` = a biome name ("safe shallows"), a named place from `src/tools/sn1_areas.json` `places`, Unity coordinates `"x y z [radius_m]"`, or `"cell:i,j,k;i,j,k"`.

## Steps
1. Run with `--dry-run` first (no lock, no changes, about 1 s). Show the user the plan: cells, which are already imported, which are blocked by the legacy set `spot1`, the estimates (triangles, editor minutes, cooked MB).
2. If the plan has more than 8 new cells, or more than about 2 GB cooked, ask the user before going on. Otherwise go ahead without asking.
   A cell marked `overlaps_spot1` is skipped unless the user wants `--replace-legacy spot1` (deletes spot1's actors and assets first); say so in the report.
3. Run the real command with `run_in_background` (it waits for the heavy lock, then needs roughly 10 min plus about 5 min per cell for extract/import, a 5 min cook, and the in-game run). Arm a Monitor on the log
   `<Workspace>/reports/sn1import_<area>_<timestamp>.log` (until the line `SUMMARY` appears; 30 min timeout, re-arm). Do not poll, do not end the turn while it runs.
4. Report the `STAGE <name> OK/FAIL` lines, the seam numbers, and what the verification screenshots show (open `shots/` of the run folder named in the log and describe them; the log alone proves nothing about the picture).

The run is restartable and idempotent: cells already imported (listed in `<Workspace>/sn1_import/state.json`, written from the editor) are skipped; a second identical run prints `SUMMARY NO-OP`.

## If a stage FAILS
- `resolve`: bad query. Run the resolver alone: `python -I src/tools/sn1_area_resolve.py "<query>"`.
- `lock`: another session holds the heavy lock; the script waits (3 h). Never `release --force`.
- `extract`: look at `sn1import_<area>_<ts>_extract_<set>.log`. A topology gate failure (`nonmanifold_edges` or `interior_open_edges` not 0) is a bug in the extractor cut, not something to skip: investigate `src/tools/sn1_extract_terrain.py` (research/terrain/extract.md §7). Empty cells (0 triangles) are skipped by design.
- `seams`: open edges across a shared face mean the two cells' cuts do not complement; fix the cut in the extractor and re-extract (delete `<Workspace>/sn1_extract/<set>`), do not bypass.
- `import`: read `..._import_<set>.log` (editor script `src/modkit/scripts/sn1terrain_import.py`). Triangles lost must be 0, reload check must pass. Close the editor via the script's trap, then rerun; finished cells are skipped.
- `cook`: see `..._cook.log` and research/code/modkit_setup.md. `SN2_ALLOW_ATTACH_ABORTS=1` is already set.
- `plan`: a cell has no seabed vertex near its centre (extract is empty or all air): check the cell with the resolver.
- `test`: look at `shots/stall_*.png` and `windows_*.txt` of the run folder first. Never rerun a failure other than an automatic CRASH retry; investigate, report.

## Add a named place
Edit `src/tools/sn1_areas.json` `places`: `"lifepod_crater": {"center": [x, y, z], "radius_m": 300}` (Unity metres, no machine paths). Then `import lifepod_crater` imports every cell the sphere touches that holds terrain surface.

## Research notes
After a real import update `research/terrain/import.md` "Import an area", `research/terrain/extract.md` and the `research/status.md` state table. Status words with dates; describe screenshots in text (images optional, under `research/terrain/img/`).
