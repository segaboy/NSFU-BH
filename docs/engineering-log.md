# NSFU-BH engineering log

## 2026-12-15 · 0.3.1 release candidate

The target is one 254-instance IDEA-0002 motherboard running a source adaptation of Michael Malura's re-nfsu. The v13 lock SHA-256 is `ddbf40404cd625cb835700bb5807f3c32aaa04a6bff65f0750e6cd8da6489337`. The matching unpublished BootHush code is `ce6bdf6f87bd57630bcce36de55ba18cb9ebeead` on `ports/nsfu-bh`, branched from local `92a0d143b9c5880c7f0ea1546b0a7002e52166f5`. Tideworks remains at `27110202c6c6179be5e8400a928da97d1601ae54`. Development uses an isolated checkout. Do not publish game data or recordings. See [upstream](upstream.md) for the implementation map and fidelity gaps.

| Checkpoint | Result |
| --- | --- |
| Media | Read the supplied ISO without mounting it or starting setup. Verified the distribution and extracted 408 members in a private cache. Nineteen are empty. See [media](media.md). |
| v10 | Interactive ARM60 and ST018 drive, 320×240 PS1 path. Race, controls, replay and garage tools established. |
| v11 · 0.1.0 | PVR2 display, textured 640×480 PS1 foreground, 35 executing processors, 36 synthesis devices. A first 8.3-second drive dropped from 15.5 to 8.14 seconds after reducing idle work. These two early wall times are single samples. |
| v12 | Two shared-RAM SH-2 pairs plus command-driven GTE lighting. Separate mapped offsets for secondary firmware. |
| v13 · 0.2.0 | Added scalar RSP and Jaguar GPU control and local execution. All 39 independently scheduled processors and one command coprocessor exercised. Full [processor table](processors.md) includes a 43-run synthetic experiment. No claim of full instruction coverage. |
| v13 · 0.3.0 | Shared personal file, lap times and eight circuit wins. Additional paint choices after the first and fourth distinct wins. The ARM60 interprets the record area. BootHush only persists a bounded RAM slice. |
| v13 · 0.3.1 | LLVM profile-guided build trained on the synthetic board. Uses the same v13 game inputs and firmware as 0.3.0. |

## Verification

- RX7 / 1001 with the 40-processor configuration won on throttle in 88.35 race seconds, with 19 contacts and 3,297 frames across the 110-second replay. An idle start lost at 136.50 race seconds, with 4,707 frames across the 157-second replay. Neither missed a guest deadline. The wall times varied with concurrent builds. The win is too easy. The model needs stronger steering, braking and rival demands.
- The records build completed a second 100-second win replay. Verified the first unlock, best lap reload, separate circuit records, paint and lap settings across car changes, and rejection of a damaged test save. No user profile is used in qualification.
- The garage audits 640 manifests. Sample starts include all 20 cars, eight circuits and four tunes. These are 300 ms smoke tests. Full races for all combinations remain open.
- Hidden launcher checks use a renamed Start in an unrelated Downloads folder beside invalid launchers. The direct launcher and moved shortcut must produce the same JSON. The control suite compares different steering, throttle, reversing, wrong-way detection, pause, restart and recovery. Identical steering replays with and without panel observation must produce identical state, sampled image sequence and PCM digests.
- The recorded 14-second RX7 drive had 417 published game frames, 420 samples in a 30 fps 1920×1080 stream, 44.1 kHz audio, 36 nonzero sources and no mix clipping. The overview showed 14 processor rows with three pins, 40 active entries, 26 active off-page and 43 memory banks. The [board audit](board-gaps.md) lists the entire topology. In the recording, 155 distinct IDs had measurable signals, 71 lacked qualifying observations and 28 lacked backends. Signals alone cannot certify that all 155 affect play.
- All 65 port tests passed with private media and garage checks enabled. All 36 BootHush CTest groups passed with the release build. The large Python group ran 401 cases and skipped 32 unavailable or optional cases. Link-fixture creation is restricted on the development PC. The original Tideworks campaign's 224 evidence files matched across instrumented and baseline runs, with 1,091 published frames and zero drops. All six Vault cases passed. Keep those tests isolated and headless.

## Timings

A three-pass alternating 5.9-second RX7 drive measured 5.646 s median wall time on the ordinary release executable and 4.720 s on the profiled executable, with 174 publications each. State, PCM digest and tick count agreed. Guest work including drawing measured 12.322 ms median and 13.857 ms p95 with zero late frames. This measures modeled work between the start of an update and publish. Game cadence is 33.33 ms. The ordinary release executable measured 5.804 s with activity collection versus 5.646 s without it in this series. Rendering the panel has additional cost. A separate hidden GDI test painted 144 distinct frames, taking 651 ms inside panel drawing and synchronization. It suppressed audio output. Host audio underruns, physical controller response, visible DPI behavior and interactive scanout require human testing.

## Next run

From the repository root, with the tools described in the README and a fresh private output path, run the following to repeat the processor experiment.

```powershell
python -B scripts/causal.py --fixture --v13 --crew --ensemble --parallel 3 --out ..\.nsfu-bh-local\proof-next
```

Keep the 40 processor tests distinct from non-CPU work. The next hardware step is a versioned route and device implementation for the 32X framebuffer pair. Exercise it in the game and compare controlled replays before crediting any new chip. Other open work includes remaining video devices, programmable add-ons, exact collision surfaces, richer AI, event types, full career, recorded media and real-world pacing. The game package is private. No public push is established by this log.
