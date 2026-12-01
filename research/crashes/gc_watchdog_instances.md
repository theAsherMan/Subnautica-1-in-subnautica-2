# GC watchdog: list of instances and ending variants (OPEN crash)

Moved verbatim out of the `process/core_rules.md` crash table in research pass 2 (2026-11-28). Summary and explanation chain: `gc_watchdog.md`.

**Signature, lobby -> world LoadMap:** `LogGarbage: Spent more than 20.00s on routing FinishDestroy to objects (objects in queue: 227xx)` -> `Spent too much time waiting for FinishDestroy for 227xx object(s) (last object: SphereComponent)` -> `UObject::AbortInsideMemberFunction`.

## Dates (queue size)
- 2026-11-14 13:24 and 18:33 (~10 s after the menu, L_Main).
- 2026-11-17 17:27:51 (22790, ~59 s after the menu, SN2IntroSkip v4 + IntroProbe loaded) and 17:30:21 (22791, LoadMap 17:30:00, crash exactly 20 s later).
- 2026-11-18 16:08:18 (22797, new Creative save, **all our Lua mods disabled**).
- 2026-11-22 08:34:36 UTC (22795, run 163326, `L_SN2World`, lobby-teardown stall then 0xC0000005 write).
- 2026-11-23 10:04:53 UTC (22783, user-started launch, new Creative world into `savegame_1` on `L_SN2World`, ~23 s after the lobby loaded; Lua mods loaded: SN2Census (arms only from the ClientRestart hook), SN2AutoTest idle, SN2Tadpole + SN2BugShot keybinds only; no `LogExit`, no new minidump in `%LOCALAPPDATA%\Subnautica2\Saved\Crashes` or `%LOCALAPPDATA%\CrashDumps`; logs copied to `<Workspace>\crashes\20261123_180518_user_load\`).
- 2026-11-23 10:52:49 UTC (22808, harness run `holes_recheck`, new Survival world on `L_SN2World`, 28.3 s after the lobby LoadMap, boot -> lobby 28.4 s with ~80 `LogShaderLibrary: Warning: Spent N ms in a blocking wait for shader preload` lines, up to 505 ms).
- 2026-11-23 11:10:54 UTC (22798, harness run `vanish_proof` attempt 1, 27.8 s after the lobby LoadMap, boot -> lobby 28.3 s).
- 2026-11-24 ~17:37 local (22785, bugreport run `20261124_173454_bugreport`, dump `crash_2026_11_24_17_37_00.4065658.dmp`, no slot created; investigated in another session).
- 2026-11-28 14:16:56 UTC (22791, harness run `20261128_221159_sn1area_safe_shallows` attempt 1, dump `crash_2026_11_28_22_16_56.5793336.dmp`, 20.2 s after `LoadMap L_SN2World`; boot -> lobby 167 s, a slow cold boot). Same signature as every instance above (lobby-to-world purge, before the world content exists), so NOT caused by the safe-shallows content (6 new cells, 112 tiles per cell) - attempt 2 loaded the same cooked content and passed the load. Harness retried once (allowed CRASH retry). **LOGGED (2026-11-28)**.
- 2026-11-29 16:41:19 UTC (22801, harness run `20261129_003930_sn1area_safe_shallows` attempt 1, dump `crash_2026_11_29_00_41_19.7537922.dmp`, `LoadMap L_SN2World` 16:40:58 -> `Spent too much time waiting for FinishDestroy for 22801 object(s)` 16:41:19 = 20.3 s; driver showed FAIL_MENU after 300 s, harness re-labelled CRASH; auto-retry attempt 2 DONE). Same signature. **Rate vs the 6-cell level (LOGGED 2026-11-29):** queue size 22801 / 22791 (runs 7 / 5) equals the 22785-22798 seen on L_Main and the 3-cell level, so the queue is the lobby set, not our level; the 6-cell test runs crashed on attempt 1 in 2 of 5 loads (runs 5, 7; run 6 and both retries loaded), the same range as the 2/8 partial A/B (2026-11-24). No evidence the larger level raised the rate; not opened as a new bug.

- 2026-12-01 (VERIFIED, run logs + dumps; [gc_watchdog_drain_2026-12-01.md](gc_watchdog_drain_2026-12-01.md)): `20261201_071021_samples` (22805, `LoadMap L_SN2World` 23:13:55.8 UTC -> watchdog 23:14:15.9, dump `crash_2026_12_01_07_14_15`, engine init 135 s, variant (d): hang with audio-mixer timeouts until force-kill; retry `20261201_073837_samples` passed, purge 12.6 s) and `20261201_074554_sn1stream_spike` (22799, destination `L_SN2WorldWPTest`, dump `crash_2026_12_01_07_47_43`; retry `20261201_075514_sn1stream_spike` passed with a **19.68 s** purge). Both dumps: null write at exe+0x1626F24, RenderThread in the VT producer release. The tool totals over `<Workspace>/autotest` at that date: 224 lobby to world loads, 53 GC_CRASH (`gc_purge_stats.py`).

Always intermittent (many loads succeed). Same engine behaviour on L_Main and L_SN2World, with and without our Lua mods.

## Variants of the ending (LOGGED 2026-11-23)
- (a) dump-less exit after the SkyLight lines (10:04:53).
- (b) AV WRITE 0x0 at `Subnautica2-Win64-Shipping.exe+0x1626F24` (11-17).
- (c) **hang, no exit:** 10:52:49 logged `LogAudioMixer: Warning: AudioMixerPlatformInterface Timeout [15 Seconds] waiting for h/w` 10:53:24.965, two SkyLight lines 10:53:53.856, then nothing, frame counter stuck at 712, process alive at ~7.5 GB.
- (d) **dump written 1 s later, then hang:** 11:10:54 minidump `crash/crash_2026_11_23_19_11_15.0394906.dmp` (not analysed), frame counter stuck at 475, harness force-killed it after its 300 s menu-step timeout (FAIL_MENU, harness re-labelled CRASH from the dump); its retry `20261123_191841_vanish_proof` had boot -> lobby 43.3 s and purge 14.34 s and completed.
- (e) **2026-11-29 (VERIFIED, run logs):** `20261129_025326_bakediag2` (FAIL_MENU, dump) and its harness retry `20261129_030213_bakediag2` (CRASH, dump `crash_2026_11_29_03_03_54`, `LogGarbage: Spent too much time waiting for FinishDestroy for 22792 object(s)`, last object a SphereComponent) both died at the lobby to L_SN2World LoadMap. Both hit the same build; the next run after a recook (`bakeverify`) loaded fine.
- (f) **2026-11-29 bakediag3/4/5 (VERIFIED, run `result.txt` + dump names; cause text not read from the dumps):** 4 more lobby-to-L_SN2World crashes, each followed by a harness retry that completed (DONE): `20261129_192836_bakediag3` (dump `crash_2026_11_29_19_32_54`), `20261129_194035_bakediag3` (`crash_2026_11_29_19_45_48`), `20261129_201312_bakediag4` (`crash_2026_11_29_20_14_51`), `20261129_203634_bakediag5` (`crash_2026_11_29_20_38_22`). Together with the two bakediag2 crashes in (e) that is 6 crashes in 11 launches (about 55 %).

Harness verdicts must treat dump-less exit, AV and hang as this bug.
