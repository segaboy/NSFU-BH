# Upstream and guest implementation

NSFU-BH adapts Michael Malura's [re-nfsu at 7587ed4545e868df5ebd21ecae57d0c695b1506e](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e).
This revision is a C++17 engine reimplementation for Windows and Direct3D 9.
Its asset readers and simulation are separate from drawing. The guest adopts
that division, with bounded Python conversion before boot and fixed-point C
on the motherboard during play. No original executable or DLL runs.

## V19 update

The new instruments, start sounds and frame scheduling are port extensions.
They operate on the guest's current controls, course and vehicle state.
See [v19 instrumentation](machine.md) for the wiring and sampling details.

## V18 update

The 0.9.0 build uses the new graphics and DMA backends for a segmented
countdown and shift indicator. The existing scene and audio paths remain
in place. See [the register and rendering notes](machine.md) for the limits
of the integration and [the verification log](engineering-log.md) for results.

## Host integration

| Feature | 0.30.0 status |
| --- | --- |
| Drag | All six strips in both directions for every car, with manual shifts, four lanes of the road network, barriers and best times. See [source map and limits](drag.md) |
| Nitrous | Guest lamp trails and road reflections in the v19 field renderer. The effect uses the existing PS1 additive lamp texture and a speed-dependent decay |
| Lap Knockout | Four starters, three cuts, flashing and collision removal. The local race ends at player elimination |
| Sprint | Tracks 1102 to 1109 from line to line against three rivals, in the menu of board v22. See [events](events.md#sprint) |
| Other direction | All circuits and sprints backwards, each converted as a course of its own |
| Quick race | Laps, rivals, their skill, traffic and catching up for each kind of event, in the menu of board v22. See [the race page](menu.md#a-race-of-your-own) |
| Free Run | Every circuit without an end and every sprint, without rivals, in the menu of board v22. See [events](events.md#free-run) |
| Drift | All eight drift tracks for every car. Guest fixed-point scoring, off-screen rivals and two to four projected zones. See [events](events.md) for approximations |
| Career | The first race in the car on loan, then all events with their purses, difficulties, unlocks, tournaments, time trials, safety races and [prizes](career.md#prizes), in the menu of board v22. See [the differences](career.md#differences-from-re-nfsu) |
| Rankings and magazines | The four rankings with the player's name, 23 magazines with the player's car on their covers, the records of all tracks, and the credits, in the menu of board v22. See [the differences](papers.md#differences-from-re-nfsu) |
| Body parts | Bumpers, skirts, hoods, roof scoops, spoilers, lights, rims, exhausts and wide bodies of the player's car, in the garage and in the career's shop. See [the differences](bodywork.md#differences-from-the-pc-game) |
| Rivals and traffic | All rivals of the PC game in their own cars with their parts, paint, vinyls, stickers, tints and neon lights, and its traffic in all skins, in the menu of board v22. See [the differences](rivals.md#differences-from-the-pc-game) |
| Vinyls | All vinyls of the shop on the player's car, in four layers with their colours. See [the differences](vinyls.md#differences-from-the-pc-game) |
| Decals | The decals of all makers on the player's car, in every zone and layout. See [the differences](decals.md#differences-from-the-pc-game) |
| Style points | What a race pays for how it was driven, the vinyls that the points unlock in the career, and the stars for a car's looks, which some tournaments ask for. See [the differences](style.md#differences-from-re-nfsu) |
| Colours | All paints, window tints and neon lights for the player's car, and paints of their own for its spoiler, rims, exhaust and brake calipers, in the garage and in the career's shop. See [their limits](looks.md#not-there-yet) |
| Sounds | The recordings of engines, gears, tyres, wind, nitrous, crashes, other cars and menu tones on the Dreamcast's sound chip, in the menu of board v22. See [the differences](sounds.md#differences-from-the-pc-game) |
| Songs | All 26 songs with their names, a list with a place for each one, and volumes, in the menu of board v22. See [the differences](songs.md#differences-from-the-pc-game) |
| Pause and statistics | A [pause](menu.md#the-pause) with all options inside, and a page of the records that counts races, wins, style points and the distance, in the menu of board v22 |
| Movies | At the start of the game, in the career, and all of them on a page of the options, in the menu of board v22. See [the differences](movies.md#differences-from-the-pc-game) |
| Cameras | Far, close and at the bumper, in the options, in a pause and on a key, and a [look back](city.md#the-look-back), in the menu of board v22. At the roadside for [long jumps](jumps.md), in slow motion |
| Hills and jumps | Streets as steep as the original's, gravity, cars that fly over crests and gaps, points for it, and landings that one hears and feels. See [the differences](jumps.md#differences-from-re-nfsu) |
| Controls | All twelve actions of a race, each on the key that the player likes, with a [hand brake](handling.md#the-hand-brake), a key that hides the instruments and [a switch for each of them](menu.md#instruments), a gamepad's stick and triggers in fine steps and its vibration, in the menu of board v22 |
| Drift Attack | Separate timed event designed for the board. Eight circuits, live rivals, score chains, medals and records |
| Cartridge | Stock RX7 / 1001 machine and guest verified with the cartridge SDK. Other profiles require the native folder |
| Port instrumentation | Steering, shift and pedal lights, course cues, 21 histories, start sounds and two-way lamp reflections on board v19 |
| Display pacing | Guest reads controls and takes two 60 Hz steps for each frame, with a common 30 Hz publication phase |
| Hardware selection | All 254 v19 entries registered and observed on a strict, pinned machine. Some backends implement only selected operations |
| Windows player and capture | Existing 4:3 game and right-hand activity panel, 16:9 total. Headless launch and panel output checked |
| Car and circuit selection | 640 audited v19 profiles across 20 cars, 8 tracks and 4 tune levels |
| Embedded host | C session example for controls, guest RAM, RGB and PCM. A separate frontend would be needed to display it |
| Linux | Developer paths included. This revision was tested on Windows only |

## Source review

The pin was checked through GitHub, including the README, architecture and
progress documents, CMake files, tests, and engine modules below. Upstream
fetches [anvil v0.1.0](https://github.com/maluramichael/anvil/tree/v0.1.0)
through CMake. Its NOTICE covers Apache-2.0, optional SDL2 and Lua 5.4.9.
This port links none of those libraries. The upstream [LICENSE](../LICENSE)
and [NOTICE](../NOTICE) are preserved verbatim, with Git blob IDs
`d645695673349e3947e8e5ae42332d0ac3164cd7` and
`d803e2c1bae5483103f5b175d3177d39ac019330`. Game art, data and trademarks
remain with their owners. BootHush has its own dependencies and licensing.

Useful source identifiers at this revision include the following Git blobs.

| File | Blob |
| --- | --- |
| engine/game/race_simulation.h | 85b2462ca95c70fe3f2820b7e5405e22f016b4a5 |
| engine/game/race.cpp | 9fd52e499c9c67bfe4c423f7575d69766bb5840a |
| engine/physics/car_info.cpp | 4d8a79ab605bcd5bee8a374944df65e6c33a2497 |
| engine/physics/vehicle.cpp | 2fee52794a9ec0fc708f1fef18a680a5ba002b49 |
| engine/game/ai_driver.cpp | eab18c5915131652fa9938deb53a73dea2938549 |

## Changes for NSFU-BH

| Upstream | Guest counterpart | Scope and differences | Checks |
| --- | --- | --- | --- |
| assets/chunk, track_data, game/route | scripts/convert.py and scripts/markers.py | Project aligned 48-byte start and split markers onto the closest XY segment. Preserve the segment's stored route distance. Rotate the closed course to its actual start, scale to 8 m sectors and pass split fractions in Q24. Synthetic circuits without a marker block keep their original origin. | Wraparound and corrupt marker cases, 8 private circuit paths |
| physics/car_info.cpp | scripts/powertrain.py | CarTypeInfo 0x34600, 16-byte alignment, 0xc90-byte records. Read mass, power curve, turbo, steering, tyres, gearing and drag. Levels 1–3 combine engine, ECU, turbo, transmission, tyre, brake, driveline and mass upgrades. scripts/chassis.py reduces weight distribution, yaw inertia, springs, tyre curves, driveline and brakes to fourteen constants. The quick race always equips at least level 1 nitrous. Junkman bonuses are omitted. | Synthetic two-speed car, invalid floats and truncated records, private 20-car matrix |
| physics/vehicle.cpp, dynamics_tables.h | scripts/powertrain.py and src/driving.h | Scan adjacent wheel-torque curves every 50 RPM starting halfway between idle and redline. Fall back to redline minus 100 RPM. Bake 9 torque samples per gear using the wheel-force term in compute_performance_class. The guest interpolates by live wheel RPM using the NES gear result, with a 12 m/s² acceleration cap. The NES shifts at 6 km/h bands rounded down. The host harness can use exact rounded thresholds. | Shift threshold, forced gears, nitrous, acceleration and stopping ranges |
| Vehicle::step, steering, resolve_contact | src/driving.h | Reverse latch, speed-sensitive steering, the gain and the rates for a part of the input, input-edge rate and angle quantization. A key has the 1° dead band, a [stick](handling.md#a-stick-and-two-triggers) has none. Two axles in road coordinates replace the four sprung wheels. The body has its own heading and yaw rate, tyres with a smooth limit, load transfer and a friction circle. See [handling](handling.md). Road limits use the width at this sector. Wall response preserves restitution 0.1 and friction 0.3 at the corner that touches. | Bends, slides, load, contact, recovery, mirrored steps, parts of a stick and triggers, eight made-up chassis |
| game/race.cpp and race_simulation.cpp | src/race.c and src/driving.h | Fixed 60 Hz updates grouped two per 30 Hz input poll and displayed frame. Countdown digits last 0.9 s. Ordered splits, 25% crossing window, lap-best timing, checkpoint IDs 1, 2, 5, 6, 7, 10, stable grid tie and two-second reset hold. Recovery recentres the car at its current route distance. | Countdown, two laps, missed split, reversing across the line, win and loss freeze |
| game/ai_driver.cpp | src/rival.h | One opponent evaluates corner speed with 6.75 m/s² lateral acceleration instead of the upstream 9, 10 m/s² braking, 30 m horizon margin and a 220 m cap. Use 8 m samples, 41 m/s top target, Q4 squared speeds and an integer square root. Rival and caution replies adjust the target. Keep the 0.5 throttle and 0.3 brake gains. | Straight, curvature sign, wrap, future braking, worker corrections |
| game/rubber_band, traffic, collision | src/workers.py and src/race.c | A bounded pursuit correction and a recycling obstacle. The full RacerAITuning curves, road graph, per-wheel slip and multi-vehicle impulses are outstanding. | Guest replay and worker holds |
| assets/car_parts.cpp, game/parts_shop.cpp, scene/car_model.cpp | scripts/kits.py | The shop's parts of every car, each reduced to a small block with its own page of pictures. See [body parts](bodywork.md). | Made-up car files, limits, seams and mounts |
| scene/car_model.cpp, game/parts_shop.cpp, frontend/garage_livery_screens.cpp | scripts/looks.py, scripts/kits.py, src/looks.h, src/shares.h and src/rims.h | The paints of the shop and which parts take one. The mask of a rim says how much paint each texel takes, as in the original, and the guest mixes the picture. Exhausts shine in their colour. The brakes behind the spokes are the port's own drawing. See [the colours](looks.md#how-it-works). | A made-up list of parts, rims with masks, the guest's picture against the converter's to the last bit |
| assets/car_presets.cpp, assets/car_livery.cpp, gfx/car_skin.cpp | scripts/presets.py, scripts/rivals.py and src/riders.h | What a rival has chosen, with paint, vinyls and decals baked onto one page of 256 texels. A program traces the shape. The quick race draws different models, as `pick_opponents` does, and the traffic comes by its weights. See [rivals](rivals.md). | Made-up presets, vinyls with masks and colours, shells within 3 cm, six cars in memory |
| assets/car_livery.cpp, gfx/car_skin.cpp, game/livery_shop.cpp | scripts/vinyls.py, scripts/skins.py and src/skin.h | The shop's vinyls of every car, each packed to 16 entries. The guest mixes paint, four layers and the lines of the doors into one texture, once for each change. See [vinyls](vinyls.md). | Made-up vinyls with masks and colours, the guest's picture against the converter's to the last bit |
| assets/car_livery.cpp, scene/car_model.cpp, game/livery_shop.cpp | scripts/decals.py, scripts/stickers.py, src/sticker.h and src/panes.h | The decal models of every zone become places on the car's skin. The decals on the paint go into the vinyls' texture, and those on the windows into the texture of the body. See [decals](decals.md). | Made-up decal models and makers, the guest's picture against the converter's to the last bit |
| game/career.cpp, career_run.cpp, frontend/career_screens.cpp, front_end_flow.cpp | scripts/career.py, scripts/loan.py, src/career.h, src/career_race.h and src/career_menu.h | The table of the events, what wins unlock and what things cost, tournaments, safety races, and the first race in the car on loan. The pages are the port's own. See [the career](career.md#differences-from-re-nfsu). | 60 random careers step by step against the same rules in Python, a made-up table in the game's format, and the menu on the board |
| assets/character_roster.cpp, assets/track_data.cpp, game/magazines.cpp, frontend/credits_screen.cpp | scripts/papers.py, src/papers.h, src/name.h and src/papers_menu.h | The lists of the rankings, what brings a place or a magazine, the records of the tracks, and the lines of the credits. The pages are the port's own. See [the papers](papers.md). | 600 random careers against the same rules in Python, made-up tables in files like the game's, the letters on the screen |
| assets/magazine_cover_data.cpp, game/magazine_cover.cpp, scene/fe_scene.cpp, frontend/feng_package.cpp, feng_player.cpp, feng_renderer.cpp | scripts/covers.py, scripts/screens.py, src/room.h, src/shape.h and src/blocks.h | The tables, textures, screens and cameras of the covers. The converter paints everything but the car into one picture, with a mask for what is in front of the car. Each magazine always has the same look. See [the covers](papers.md#a-cover-on-the-board). | Made-up screens, tables and textures in the game's formats, the guest's lens against the converter's, picture and mask in memory |
| game/style_points.cpp, race_simulation_style.cpp, car_reputation.cpp, assets/style_rewards.cpp, hud/hud_model.cpp | scripts/style.py, src/style.h and src/style_race.h | All rules but those for full spins, shortcuts and bonus zones, in fixed point. Close passes need half the difference in speed, and chained drifts two thirds of the angles. See [style points](style.md). | 48 made-up races against the rules in floating point, tables in files like the game's |
| audio/sound_bank.cpp, pt_header.cpp, ea_xa.cpp, game_sounds.cpp, race_sounds.cpp | scripts/sounds.py, scripts/soundbank.py, src/sounds.h and src/mixer.c | The banks of the game for the Dreamcast's sound chip, and the rules for tyres, wind, hits, gears and other cars in fixed point. All four loops of an engine play instead of the first one, blended by the curves of its bank, and the converter finds their speeds. See [sounds](sounds.md). | Made-up banks in files like the game's, calculated engines, the sound memory against the disc |
| audio/stream_bank.cpp, scdl.cpp, ea_xa.cpp, playlist.cpp, music_player.cpp, song_titles.cpp, frontend/song_chyron | scripts/songs.py, scripts/songbank.py, src/songs.h, src/songs_menu.h and src/xa.h | The game's songs, packed again in sectors that can be unpacked alone. The list, the places and the names are the same. The menu and the races each have their own turn, and the order is fixed. See [songs](songs.md). | A made-up file like the game's, sample by sample, the sound memory against the disc |
| media/movie_names.cpp, assets/track_data.cpp, app/post_race.cpp | scripts/movies.py, scripts/moviebank.py, src/movie.py, src/movies.h and src/movies_menu.h | What the names of the movies mean, where the career names them, and when they play. FFmpeg reads the files, and the PlayStation's motion decoder plays them. The garage and the two lessons play too. See [movies](movies.md). | Made-up movies in the PC game's own format, the picture on the screen against an exact decoder, and FFmpeg's decoder for PlayStation pictures |
| engine/config/bindings.cpp, scene/camera_cubic_mover.cpp, fx/lamp_flares.h | src/options.h, src/motion.h, src/pictures.h and src/blocks.h | The keys for the hand brake, the look back, the camera and the instruments, on other places of the keyboard. While the look back is held, the camera and the point that it looks at are mirrored in the car, without a way in between. The ST018 has a [program of its own](city.md#the-look-back) for it. All cars have lit headlights then. | The view back on a made-up road against the view ahead on the same road the other way, writing on walls and boards, and the race against v19 |
| scene/camera_jump.cpp, game/style_points.cpp, physics/vehicle.cpp | src/flight.h, src/jumps.h, src/landing.h and scripts/hills.py | For which jumps the camera goes to the roadside and how long it waits for the next one, from the curves of its slider, gravity, and what a jump pays. The flight of a car as a point, its places for the camera and how the heights of a road are found are the port's own. See [hills and jumps](jumps.md). | Flights against the formula of a throw, cameras for 30 drives over a gap, made-up ground in both directions, and a race over a gap with and without the camera, value by value |
| fx/car_effects.cpp | src/sparks.h | When sparks fly: the closing speeds along a wall and the impulses of a hit, from the table of the surface effects. Number, flight and light are the port's own. See [the sparks](handling.md#sparks). | Speeds and hits at both ends of the table, places, flight and limits, and the dots in the picture of the board |
| fx/car_effects.cpp | src/smoke.h | When a tyre smokes and how much: its slip, and the four steps of time. The revs and the gears of a bang in the exhaust, and that the nitrous can go off before the start. The slip of each axle, where a cloud goes and how it looks are the port's own. See [the smoke](handling.md#smoke). | Slips, times and revs at both ends of each rule, places, way and limits, both lists for the board, and the same race with and without a car in the picture |
| fx/speed_blur.cpp, fx/filter_quad.cpp | src/blur.h | How the blur grows with the speed, its most, and how far sixteen places of the picture lie apart. The layers of the PS1 GPU, which reach as far on average, their order and the tables of colors are the port's own. See [the blur](city.md#the-blur-at-speed). | Speeds at both ends of the rule, each pixel of each layer in a model of the chip, the light of the picture, and a wall in front of the sky |
| game/race_stats.h, frontend/options_screens.cpp, frontend/pause_menu, hud/hud_model.cpp | src/quick.h, src/quick_race.h, src/stats.h, src/options.h and src/front.h | The options of the quick race, a word for each kind of event, with three levels of skill and four of traffic. Counting up to three rivals and nine laps is the port's own. The statistics follow the same rules: once for each race, a knockout with the circuits, whole percents. The switches of the instruments are the original's, and one more for the style points. Free Run, which re-nfsu leaves out, has the port's own rules. | All words against the rules, two races with half of the instruments each, picture by picture |
| gfx, scene, fx, hud, audio | src/streets.c, src/display.h, workers and music | Board-native geometry, HUD and synthesized sound. Missing original shader passes and many frontend details. | Guest image and audio comparisons |

The player starts at the line. Progress uses the unwrapped signed distance,
so backing across a completed gate cannot award it twice. An out-of-order
crossing blocks advance until the missing gate is crossed correctly. This
is stricter than upstream. The first finisher ends the race. The reverse
warning uses the upstream 10 mph threshold and persists at low reverse
speed. This guest cannot rotate 180° independently of the course, so it
uses the direction of travel in place of upstream's heading and zone tests.

## Qualification limits

The public tests use original generated data. Run from the project root
with LLVM-MinGW's bin directory in `BOOTHUSH_ARM_LLVM_BIN`.

```powershell
python -B tests/test_powertrain.py -v
```

The native C harness exercises the same header as ARM. It checks all
signed 60 Hz integral inputs from −65535 to 65535, split fractions within
one Q8 unit, the full-input steering edge within 12/256° and the settled
angle within 32/256°. It checks a 4 m/s normal wall contact within 2/256 m/s
and a braking-envelope point within 2/256 m/s.

Private validation ran the host harness with integer overflow traps for
20 cars at four levels, passing 80 of 80 combinations. On a straight with
the stock RX7 and no nitrous, 100 km/h took 4.07 s, braking took 31.77 m,
and speed at 60 s was 274 km/h. The corresponding bounds in upstream
`tests/test_vehicle.cpp` are 3–9 s, 20–60 m and 180–340 km/h.
These are handling checks against specified ranges. The original C++
Windows test suite has not been built here. Exact trajectory equivalence
and all 640 car, tuning and circuit combinations remain unverified.

## Upstream gaps versus port gaps

The pinned [progress report](https://github.com/maluramichael/re-nfsu/blob/7587ed4545e868df5ebd21ecae57d0c695b1506e/docs/progress.md)
counts 58 of 68 upstream features passing. Its open entries include the
rear-view mirror, time-trial records, sparks, split screen, some
career movies, unique rewards, statistics and covers, commentary,
installer qualification, and online play. Those counts belong to upstream.
The port has a [mirror](machine.md) and [sparks](handling.md#sparks) of its own, all 26 songs, the [movies](movies.md), the options of the
quick race, Free Run, and the [unique rewards](career.md#prizes), [rankings, magazines and covers](papers.md) of the career. Its
save file has room for eight [players](menu.md#players), where the PC game has 30. It lacks paint for the engine, which nobody
sees here, and does not read the save files of the PC game.

## Additions on the board

The optional challenge profile keeps course wins and best laps across cars. The v14 rear-view camera projects signed gaps, line markings and the rear road in guest code, using a clipped 32X direct-color surface. It is an independent implementation. The Pro AI preset and scrape penalty extend the port's Club controller. These additions are separate from the feature counts at the pinned revision. The v15 display uses textured facade strips and the mirror uses a reduced rear projection.

## v15 presentation

| PC source area | Guest implementation | Verification and limits |
| --- | --- | --- |
| Asset texture packs and static city geometry | scripts/textures.py, scripts/city.py, src/downtown.h | Pack bounds and formats, eight circuits, vertical quads and approximated widths |
| Vehicle part solids and transforms | scripts/car_art.py, src/body.h | 220 offline projections, real wheel and exhaust mounts, discrete yaw and approximated lighting |
| HUD assets and course data | scripts/instruments.py, src/instruments.h | Original font, gauge, course map and markers with custom layout |
| Display and materials | scripts/nightscape.py, scripts/visuals.py, src/rear.h | Guest command streams on four devices. Keyed VRAM, affine textured surfaces, simplified light pools and no Direct3D renderer |

## City and traffic in 0.8

| Source area | Guest work and conversion | Remaining approximation |
| --- | --- | --- |
| scenery.cpp and solid.cpp | ST018 projects side walls, inset shops and parapets using [reduced track data](city.md). PS1 draws streets and colored highlights. | Wall depths are fitted. The added crossing locations use route width, spacing and curvature. Side streets are scenery and cannot be driven. |
| Track texture pages | PowerVR2 shows the clouds and Saturn VDP2 independently scrolls the lit towers. | The towers use recomposed materials. The incremental 1008 build keeps the previous combined skyline. |
| Vehicle motion and interactions | Six independent non-player slots with shared projection and shortest-arc contact. Higher power increases understeer. | All three civilian models share one stock assembly. Contacts are lane-space approximations. |
| Lighting and visibility | [RSP and TOM](road-jobs.md) evaluate road grade and curvature. Mirror shows the enlarged field. | The light streaks are projected textures. Full scene reflections and driver-selected alternate routes remain open. |

## Four-car race in 0.7

| Upstream area | Adaptation | Verification and limits |
| --- | --- | --- |
| game/ai_driver.cpp and race_simulation.h | [Three AI cars and traffic](pack.md) extend the single-opponent port below. | Four finish ranks in synthetic tests. Pro wins and losses on the board. The field uses route-relative boxes. |
| physics/vehicle.cpp | [Two-axle tyres, load transfer and yaw](handling.md), sprung camera and car motion | Guest brake-turn replay and before-and-after traces. No separate loads for the left and right wheels. |
| Car assemblies and materials | [Fitted exterior meshes](fleet.md) run through the same [tile renderer](ta.md) as the player | The texture mask removes the three visible rivals at the start. Wheels are static. |
| Race presentation | Updated standings, map, mirror stamps and an original side alert | A dual-bank readback checks driver-relative position and closing time. |

## v16 presentation

| PC source area | Adaptation | Evidence and remaining differences |
| --- | --- | --- |
| Car part geometry, normals, textures and mounts | scripts/mesh.py and scripts/polygons.py compile each car, src/chase.h transforms it on ARM60 | The garage audit checks 640 profiles. The 20 models use 867 to 1,027 triangles. Thin geometry and wheels are simplified. |
| Chase camera and shading | ARM60 yaw, height, steering interpolation and illumination, PVR2 textured triangles | Opposite steering changes vertex positions, depth and light values in VRAM while preserving UVs. This is a custom chase camera. |
| Road and city | ST018 sector interpolation and staggered detail levels, PS1 lights and shadows | The first course uses 4,734 panels. Upright panels and a rearranged distant skyline limit accuracy. |
| Vehicle effects | VDP1 draws lamps and boost plumes at projected mounts | The isolated lamp mask changes emitted light. The mirror retains reduced car sprites. |
