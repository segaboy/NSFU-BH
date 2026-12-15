# Headless C host

This example runs the default NSFU-BH guest through BootHush's version 1 board
library. It opens a single in-process session, supplies digital controls,
drains mono PCM and reads the latest RGB frame and the ARM60 race state.
No window, physical device, media file, battery save or external game process
is used. Supply a trusted local package. A machine or manifest can refer to
other files.

## Windows

Use the installed BootHush SDK with the board DLL, C headers and CMake package.
Run from the NSFU-BH checkout using the same compiler family as the SDK.
Set the three paths to your BootHush source tree, installation prefix
and an unused private build directory. The synthetic fixture uses the
guest compiler described in the project README.

~~~powershell
$bh = (Resolve-Path ../boothush).Path
$sdk = "$bh/out/boothush-native-win64"
$out = "$PWD/../.nsfu-bh-local/embedded-first"
python -B scripts/build.py --fixture --boothush $sdk --out "$out/fixture"
cmake -S examples/embedded -B "$out/build" -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$sdk" -DNSFU_FIXTURE="$out/fixture"
cmake --build "$out/build"
ctest --test-dir "$out/build" --output-on-failure
& "$out/build/nsfu-host.exe" "$out/fixture" right 4500
~~~

The build copies the board DLL alongside the executable. The optional
CTest uses the synthetic package to compare the full JSON from the machine and
the frozen lock. It also checks opposite steering from guest memory, different
video output, PCM counts and rejection of invalid commands. Omit NSFU_FIXTURE
to build just the host and pass a game package directory in place of the
fixture when launching it.

## Linux

The Linux Makefile can provide the shared library directly. From the NSFU-BH
checkout, use the same trusted v17 guest data with paths valid on Linux.

~~~sh
bh="$(cd ../boothush && pwd)"
make -C "$bh" -f Makefile.linux board-api BOOTHUSH_GUEST_ONLY=ON OUT=out/linux
cmake -S examples/embedded -B out/embedded -DBOOTHUSH_SOURCE="$bh" -DBOOTHUSH_LINUX_BUILD="$bh/out/linux"
cmake --build out/embedded
out/embedded/nsfu-host "$PACKAGE" right 4500
~~~

## Interpreting output

The program accepts `PACKAGE [straight|left|right|idle] [milliseconds] [--lock]`.
The default is straight for 4,500 ms. Each run allows 300 through 10,000
guest milliseconds. The host holds the throttle unless idle, adding the
chosen direction at 3,700 ms. It steps to absolute deadlines no more than
20 ms apart with a tick and wall-time budget per call.

The program opens `nsfu.bhm` with `nsfu.images.json`. Missing or malformed
machines fail the run. Add `--lock` to select `idea0002-full-v17.lock.json`
for an older package. When a v18 lock is present the explicit lock
comparison uses that version first. A v18 package requires the matching
BootHush library from the isolated v18 build.

The JSON reports published frames, drained samples, digital reads and the
guest's own phase, buttons, speed and progress. Distance and lateral position
are signed metres times 256. The last RGB byte stream and cumulative PCM
sample words use 32-bit FNV-1a comparison fingerprints. These compact values
help compare deterministic runs. Use the CLI for full evidence captures,
timing analysis or the interactive dashboard.
