# Burst comparison

Pass-1 text: `git show 3449200:research/process/burst.md`.

## Burst comparison: time-varying effects, mod vs stock (built 2026-11-28)
- `bash src/tools/burst.sh [--only mod|stock] [--offset X,Y,Z] [--views NAME:YAW:PITCH,...] [--frames 8] [--span 1.0]` (run_in_background; ~2 game runs). For effects that change over time (caustics); a single shot cannot show them.
- Pose is pod-relative (pawn = first `BP_StaticLifepod_Surface_C` + offset), because the terrain differs between L_SN2World and L_Main; default = 8 m straight below the pod origin (`0,0,-800`), views `down` (pitch -85) and `angled` (pitch -40), yaw 0.
- `--mod-at X,Y,Z` (added 2026-11-28, UNTESTED in game until the first run): absolute camera position (UE cm) for the mod run only, waypoint key `at`
  instead of `offset`; use with `--only mod` for an L_SN2World spot that has no stock equivalent (e.g. shallow seabed: small_hill sample
  `--mod-at -11511,-2871,-213 --views shallow_down:147.49:-80,shallow_angled:147.49:-31.65`).
- Steps: takes the heavy lock for the whole job; `burst.py plan` writes the gitignored plans `plans/burst_mod.json` (L_SN2World) and `burst_stock.json` (L_Main, `pioneer`); `SN2_START=Shallows autotest_retry.sh burst_mod`; then moves `Content/Paks/LogicMods/{SN2EmptyWorld,SN2BugShot}` to `Content/Paks_burst_disabled/` (true stock world; the UE4SS harness mods stay), runs `burst_stock`, moves the paks back (also in the EXIT trap, and at the next start if a stash is left over); deletes the temp plans.
- Output `<Workspace>/burst/<ts>/`: `compare_<view>.png` (mod 4x2 frame grid above the stock grid, frames half size, captioned `#k t=<ms> diff=<..>`), `montage_mod*.png`, `montage_stock*.png`, `burst_info.txt` (run dirs + BURST/VIEWERR lines), copies of the plans. `python src/tools/burst.py compare <mod_run> <stock_run> <out_dir>` rebuilds the images from existing runs.
- First run VERIFIED (2026-11-28, `<Workspace>/burst/20261128_173754/`, result in `research/features/caustics.md`): both runs DONE, paks moved out and back, images built. Capture timing: PrintWindow takes 90-200 ms per frame (one outlier 585 ms), so frames land 125-190 ms apart; `span` 1.0 is met only roughly (0.88-1.32 s for 8 frames).
- The modded run needed 3 attempts: attempts 1-2 hit the lobby GC-watchdog crash (`LogGarbage: Spent too much time waiting for FinishDestroy for ~22790 object(s)`, runs `20261128_173756_burst_mod`, `20261128_174713_burst_mod`; also `20261128_162827`, `20261128_163658` earlier that day). The stock run (no LogicMods paks) passed at the first try.
- Render stalls: in the stock run the `down` burst had frames 2-7 pixel-identical (a hitch right after the teleport). Since 2026-11-28 the driver repeats a burst once (after 4 s) when any frame equals the previous one and logs `BURST_STALL <wp>: n of m frames identical` (UNTESTED in game).
