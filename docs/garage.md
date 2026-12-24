# Night Garage

Double-click **Garage-NSFU-BH.cmd** beside **Play-NSFU-BH.cmd**. Press the
letter beside a car, the digit beside a circuit, then the tune level from
**0** (stock) through **3**. The race opens automatically. Press **X** at
any prompt to leave. The full garage offers 20 cars × 8 circuits × 4 tunes,
or 640 choices. Selections apply to one launch. A records build shares the
local `Circuit.sav` across cars and tracks. Close the game and reopen the
garage to change the setup.

In 0.9.0 the menu requires a complete v18 board with strict validation.
The 0.8.1 menu boots `nsfu.bhm` from the package root. Profile paths
remain relative to the selected manifest under `garage`. The [upgrade
tool](../README.md) preserves a trusted v17 garage and regenerates just
the launcher and index metadata. New packages have a separate save.

In 0.6 each car has a distinct PVR2 mesh, texture atlas and 3D mounts.
The shared Saturn effect sheet stays installed. Course selection changes the
road, city panels, panorama and instruments independently of the car model.

The regular Play launcher and generated Start shortcut retain the original
quick start. In a default build this opens an RX7 on circuit 1001 at stock
power. To move the installation, keep the entire package together. Both
package-relative launchers follow the folder. Regenerate any PC-specific
Start shortcut if you move the installation.

The garage uses Windows' built-in `choice.exe`. Play requires no Python,
compiler, installer, disc access or network connection. Selection happens
before BootHush starts. The running guest owns the race.

## Build and check

Use the same BootHush worktree, toolchain and data directory as the base
build. Start from a fresh real-data package with its diagnostics directory.
The example runs from the repository root.

```powershell
$data = (Resolve-Path ../.nsfu-bh-local/media/data).Path
$package = (Resolve-Path ../.nsfu-bh-local).Path + "\Garage-01"
python -B scripts/build.py --data $data --out $package --v15 --crew --ensemble --records
python -B scripts/garage.py --data $data --package $package --crew
python -B scripts/garage.py --package $package --audit
& "$package\Garage-NSFU-BH.cmd" --check
& "$package\Garage-NSFU-BH.cmd" --check SKYLINE 1008 3
```

Replace `--check` with `--drive` for an explicit live launch. A check boots
the selected guest headlessly for 300 ms and exercises the stream checker.
The audit validates all profile and shared-object hashes without booting.
It reconstructs each image map from the base package to check the wait
cycles, worker bindings and memory addresses.
Use `--boothush PATH` to specify a different matching worktree. The board ID
comes from the base package. For v12 through v15 the garage enables the twin
workers and PS1 geometry coprocessor in each circuit program. Builds for
v13 through v15 require `--crew` and read the extended results from the N64 RSP
and Jaguar TOM GPU workers.

V14 and v15 use the 32X rear-view mirror. The garage validates both 128 KiB framebuffer addresses and the
VDP register base, compiles each race program with the mirror enabled, and
shares the base package's street renderer across all selections.

A garage built with `--reuse` takes its art and power tables from the older
package. That package has no chassis constants. Add `--chassis` with the
verified PC data directory to both `build.py` and `garage.py`, and each car
gets its own weight, tyres and brakes. The converter first requires the
older power tables to match the data. Without `--chassis` every car
sits on the synthetic chassis. Builds with `--data` always read it.

The streets of a reused package keep what an older converter did wrong, such
as mirrored signs. Add `--scenery` with the same directory to both commands,
and the streets of all eight circuits are converted again, several at a time.

Older v10 and v11 packages retain their own compile settings. The presence
of crew firmware enables its guest code automatically, and `--crew`
additionally requires this firmware. Music, audio bindings and wait cycles
come from the original image manifest.

For a smaller package add, for example, `--cars RX7 SKYLINE --tracks 1001
1008 --tunes 0 3` to the garage build. The menu lists only the converted
set. See [conversion details](conversion.md) for the supported IDs. A missing
required asset stops the build. To update inputs, use a new package directory.
Existing garages are preserved.

## Private artwork on v15

The circuit determines the skyline, map, sector geometry and texture pages.
The vehicle determines its Saturn chase views and lamp locations. Only the
guest selects the visible view and submits the draw commands. These banks
share their inputs across all tune levels. The private garage index records
their input hashes and per-track and per-car bindings. The old reduced mesh
slot remains for address compatibility. The v15 driver reads its name there.

## Storage and guest execution

The offline converter parses the city stream and builds the route program
once per circuit, and converts each vehicle mesh once. It bakes one table
per car and tune, with the same torque samples, gear ratios and fixed-point
scales used in the direct build. Each distinct shift threshold sequence is
assembled into the NES worker firmware. SHA-256 filenames deduplicate
identical results across profiles and reuse matching original images.

| Location | Contents |
| --- | --- |
| `garage/index.json` | Digests of the inputs, sources, menu, manifests and shared images |
| `garage/index.json`, `parts` | One table for each car with every mix of its nine performance parts, for the [menu](menu.md#how-it-works) of board v20 |
| `garage/CAR-TRACK-TUNE.json` | BootHush image map for one selection, retaining original standby periods, polling delays and mix bindings |
| 3DO DRAM below `0x140000` | ARM60 race program and selected circuit, constrained by the linker |
| 3DO DRAM at `0x140000` | Twelve-byte car name, 32-bit triangle count and 20-byte face records |
| 3DO DRAM at `0x144000` | Eight 32-bit scalar settings, 72 signed table entries with padding, and thirteen [chassis constants](handling.md) |
| NES boot ROM | Selected automatic shift thresholds in the same firmware as a direct build |

Guest programs and tables use little-endian data. The two added DRAM
segments have no CPU entry points. For a memory bank loaded in several parts,
inspect `guest_image_segments` to see the digest and address of each segment.
The single bank digest reflects the last loaded segment only. Keep the entire
garage private, including its menu index, manifests and payloads.

Run `python -B tests/test_garage.py` for the synthetic checks. Set the
process environment variable `NSFU_TEST_GARAGE` to a trusted local package
path to also audit every selection and boot the last choice. The test
checks the observed segment digests and a headless video publication.
Set `NSFU_TEST_GARAGE_SAMPLE=1` as well to boot a rotating sample covering
each car, circuit and tune at least once. The short checks stop after the first
300 ms. On v14 and v15 the sample also drives the final selection for 6.1 guest
seconds and checks visible mirror pixels, swaps and traffic on both banks.
For a records build it checks that a temporary save was written, without
accessing your `Circuit.sav`. This covers a subset of the 640 combinations.
