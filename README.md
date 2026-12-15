# NSFU-BH

Drive an RX7 through circuit 1001 on BootHush's full IDEA-0002 board. This independent, experimental port adapts [Michael Malura's re-nfsu](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e) to small guest processors. Electronic Arts and the upstream authors have not endorsed it. You need your own PC game data. Nothing in this source tree grants rights to retail data.

## Play 0.7.0

Start fourth behind a Skyline, an Eclipse and a Supra. They pick a line, overtake one another and defend gaps. The gray Golf is traffic. All five cars use textured 3D models in the forward view, drawn by the Dreamcast PowerVR2. The mirror uses smaller sprites. Read the [field guide](docs/pack.md) and [model notes](docs/fleet.md). The build uses your PC game data for the car models, road materials, scenery, font, gauges and course map. Start on Market Street in the RX7, then try a different car and track in the garage. Earlier versions keep their own progress. This is a playable quick-race adaptation. The original career and Windows rendering engine are absent.

Open **Play-NSFU-BH.cmd** for a stock RX7. **Garage-NSFU-BH.cmd** selects one of 20 cars, eight circuits and four tune levels before boot. The independent **Start-NSFU-BH.cmd** shortcut can be renamed and moved on the same PC. It points to the installed folder. Keep that folder together. Run either quick-start command with `--check` to boot the actual guest for 300 ms without opening a window.

| Action | Keyboard | XInput slot 1 |
| --- | --- | --- |
| Accelerate / brake, then reverse | W / S or up / down | Right / left trigger or D-pad up / down |
| Steer | A / D or left / right | Stick or D-pad left / right |
| Nitrous while accelerating | F | A |
| Recover | Space | B |
| Pause or resume | E | Start |
| Choose Club or Pro while paused, then restart | F, then R | A, then Back |
| Change paint while paused | A or D | D-pad left or right |
| Select 1–3 laps for next start | W or S while paused | D-pad up or down |
| Restart with selected laps | R | Back |
| Show monitor, resize, change page | F2, F11, Page Up / Down | Keyboard only |

To try a [brake slide](docs/handling.md), reach 100 km/h and hold **S + D** for about a quarter second. Release both, then press **W** and tap **A** to straighten out. Watch the chase camera and the slip bar. An amber arrow by the mirror indicates a car within 12 m. Red double arrows warn of very close or fast-closing traffic.

Pro raises the rivals' braking, cornering, acceleration and top speed limits. Riding a barrier in Pro scrubs off extra speed. The choice takes effect on restart and resets on exit. Once the start message clears, the mirror shows the road and any nearby cars behind you. Pause, results, a missed gate and a wrong-way warning suppress it.

The controller uses digital thresholds. Release a button before pressing it again for a menu action. The game runs a bounded 30-minute guest session. Pause before leaving the window. Focus loss clears controls. The automated tests never poll a physical pad.

## Eight-circuit challenge

The records build keeps paint, selected lap count, wins and a best lap for each circuit in **Circuit.sav** beside Play. Close the game normally to save. Win on any course for a third paint option and win four different circuits for a fourth. The pause and result screens show eight boxes in track order. The underline marks the current track. Each box fills after a win in any car at any tune. This is an original quick-race challenge. It does not import the PC career. The one-kilobyte RAM slice and checksum are private to the package. Both live launchers share the save. Checks and replays use clean RAM. If the battery file is damaged the emulator refuses to load it. Preserve a copy before moving it out of the folder for a fresh profile.

## What runs

The ARM60 runs 60 Hz fixed-point simulation in groups of four steps, polls controls at 15 Hz and requests a frame every 1/30 second. The SNES ST018 projects the road, scenery, three racing rivals and traffic. It fills the four additional PowerVR2 lists while the ARM60 prepares the player. The ARM60 transforms and lights the player mesh, submits textured triangle strips to the Dreamcast tile accelerator and places Saturn VDP1 lights and exhaust at the projected mounts. The PS1 GPU draws the city, road, shadows, light streaks and HUD. PVR2 combines a scrolling RGB565 background with the keyed PS1 foreground, a depth-tested car layer and the VDP1 effects at **640x480**. The v16 renderer implements a limited polygon path and custom board compositing. See [the render pipeline](docs/ta.md). The ARM60 renders a second view while the ST018 projects the forward road. The Sega 32X VDP reads one of two 128 KiB framebuffer banks each racing frame. A board-specific keyed crop doubles the 128×28 mirror to 256×56 native pixels. It occupies the game image without changing the projection. Other graphics processors compute data consumed by the scene and HUD. The RSP computes closing warnings, TOM moves traffic and COP2 processes bend lighting. BootHush schedules instructions, models devices and presents guest output. No host game engine computes live race results.

The default client and capture are **16:9**. The game occupies the left 75% at **4:3**. At 1920×1080 it uses 1440×1080 while the panel uses 480×1080. The overview pins the race CPU, scene CPU and Genesis bridge, ranks the remaining slots by measured recent activity, and reports active processors outside the visible page. CHG counts sampled changes, CMD counts commands. Memory bars measure distinct bytes loaded or written since boot. These are neither heap statistics nor CPU utilization. Host rates are unavailable in offline frames. Use the other pages for jobs, traffic and individual device information.

This is a quick-race milestone. The original meshes, road, marker and vehicle parameters are reduced offline. Near scenery uses reduced textured panels positioned along the route. The distant skyline rearranges materials from the disc. See the [mesh notes](docs/mesh.md) and [city renderer](docs/city.md) for limitations and the CPU and GPU division of work. Three rivals and a recycling traffic vehicle share a route-relative road model. Lapped rivals can appear on the map without occupying the same physical lane at the player's location. Tight side-by-side contact is approximate. In Club, bends can be negotiated too easily by holding the accelerator. The original game's menus, full physics, world geometry, traffic, career, customization catalogue, music recordings, movies and multiplayer remain incomplete. The current sound is guest synthesis. All 40 processor interfaces are present. The full board has **254 instances** and still has unused chips. See the [wiring audit](docs/board-gaps.md) and [processor evidence](docs/processors.md).

## Build on Windows

Use full CPython 3.11 or later with lzma, zlib, NumPy and Pillow (tested with NumPy 2.3.5 and Pillow 13), CMake, Ninja, Clang/LLD from LLVM-MinGW and an isolated **local** BootHush worktree in the sibling directory `boothush-nsfu-bh`. The dependency is the unpublished branch `ports/nsfu-bh` at `40acad69b9e4d79ff41f1f1c7e2edb3c17d647f5`. A public checkout alone cannot build this version. Put the tools on the process PATH and run from the NSFU-BH checkout. Set BOOTHUSH_ARM_LLVM_BIN if clang or ld.lld are elsewhere. Use a fresh output directory for each build.

```powershell
$bh = '..\boothush-nsfu-bh'
$local = '..\.nsfu-bh-local'
$pkg = "$local\NSFU-BH-build-01"
cmake -S $bh -B "$bh\out\arm" -G Ninja -DCMAKE_BUILD_TYPE=Release -DBOOTHUSH_GUEST_ONLY=ON -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++
cmake --build "$bh\out\arm" -j 3
python -B scripts/import_media.py --iso ..\NFSUNDERGROUND.ISO --cache "$local\media"
python -B scripts/build.py --v16 --crew --ensemble --records --data "$local\media\data" --out $pkg
python -B scripts/garage.py --crew --data "$local\media\data" --package $pkg
python -B scripts/garage.py --package $pkg --audit
python -B scripts/qualify.py $pkg "$local\verify-01"
```

The importer accepts the [verified ISO or an explicit existing data folder](docs/media.md). Keep installers, extracts, generated headers, populated packages, profiles, captures, evidence, logs and diagnostics private. No installer or bundled executable runs. The [garage](docs/garage.md) is optional. For the faster build run `python -B scripts/optimize.py --version 16 --data "$local\media\data" --out "$local\opt-01"` after building BootHush. Add `--exe "$local\opt-01\build\boothush.exe"` to the package build. Keep the whole package together and leave earlier versions in place. This requires LLVM-MinGW's profile runtime and llvm-profdata. With the data option, training uses a short private race. Omitting the data option trains on the original synthetic fixture, which intentionally omits the retail artwork and live mesh. For original synthetic data omit `--records` and replace the build's `--data PATH` with `--fixture` and skip both import and garage.

## Reproduce the tests

Use fresh private destinations. The race test adds a full win and loss. The benchmark alternates activity collection on and off. Film requires FFmpeg on PATH. A saved film uses the guest timeline and cannot establish interactive performance.

```powershell
$env:NSFU_EXE = (Resolve-Path "$bh\out\arm\boothush.exe").Path
$env:NSFU_TEST_V16 = $pkg
$env:NSFU_TEST_PACK = $pkg
$env:NSFU_TEST_GARAGE = $pkg
$env:NSFU_TEST_GARAGE_SAMPLE = "1"
$env:NSFU_TEST_DATA = "$local\media\data"
python -B -m unittest discover -s tests -v
python -B scripts/qualify.py $pkg "$local\race-01" --race --duel
python -B scripts/records.py $pkg --finish
python -B scripts/mirror.py --package $pkg --out "$local\rear-01"
python -B scripts/replay.py $pkg "$local\bench-01" --seconds 7.63 --benchmark 3
python -B scripts/replay.py $pkg "$local\capture-01" --film --seconds 15 --fps 30
python -B scripts/participation.py $pkg "$local\capture-01"
python -B scripts/layers.py $pkg "$local\layer-test-01"
```

Read the [engineering log](docs/engineering-log.md), [upstream map](docs/upstream.md), [conversion notes](docs/conversion.md), [worker protocols](docs/workers.md), [RSP evidence](docs/rsp.md) and [sound implementation](docs/music.md). The port changes the asset readers, simulation, AI, rendering, firmware, instrumentation and build process. Retain the upstream [LICENSE](LICENSE) and [NOTICE](NOTICE). BootHush, its bundled dependencies and all user-provided assets have separate terms. No Tideworks source, commercial game assets or compiled emulator binaries are distributed in this repository.
