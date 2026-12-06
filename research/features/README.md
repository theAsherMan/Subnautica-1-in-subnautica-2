# Features

Placing features: biome look, props, resources, vehicles, base building.

- [map_build_recipe.md](map_build_recipe.md) — **Start here to build an area:** every map-building step in order (terrain, base-building ground, water look, caustics, decorations, resources, spawns, temperature, music, nav, boundary), with tool, status and the note that holds the details.

- [base_building.md](base_building.md) — Base building and the builder probe.
- [biome_look.md](biome_look.md) — Biome water look (region actors, calibration, next steps).
- [sn1_biome_map.md](sn1_biome_map.md) — SN1 biomeMap.bin / biomes.csv: index table, axis orientation, Safe Shallows components.
- [caustics.md](caustics.md) — Caustics: animated caustic network in L_SN2World (FIXED 2026-11-29: ocean actor did not tick; CDO-flip bake recipe).
- [biome_shallows_boxes.md](biome_shallows_boxes.md) — Safe Shallows box regions.
- [sn2_water_lighting.md](sn2_water_lighting.md) — SN2 sun/sky water extinction (engine-level), why SN2 surfaces stay orange, the at-source change and test plan (OPEN).
- [sn2_water_calibration.md](sn2_water_calibration.md) — in-game calibration sweeps of water light/fog (redsweep, calib2, calib3): metrics tables vs SN1, weather pin, skylight leaking.
- [sn2_water_fog.md](sn2_water_fog.md) — Sky ExponentialHeightFog writer (UpdateWeather, weather-driven), why the "milky veil = sky fog" claim is unproven, test and at-source fog plan (OPEN).
- [biome_ambience.md](biome_ambience.md) — Per-biome ambience bundle: preset + tag + stamp recipe, open follow-ups (kelp/plateaus/jellyshroom calibration, audio, borders), cooked-cell decode and `bp_*` probe tools (OPEN).
- [biome_region_mechanism.md](biome_region_mechanism.md) — How SN2 applies a biome's look per region: what stock regions carry, size convention, tracker activation (why the SN1 boxes were ignored), per-biome audio data assets, dead ends.
- [placement.md](placement.md) — Placing props, spawns, climate, music, lights, scale.
- [resources.md](resources.md) — Resources and flora.
- [vehicles.md](vehicles.md) — Vehicles and the SN2Tadpole mod.
