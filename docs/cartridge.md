# Private stock cartridge

Build the native game first. The [cartridge command](../scripts/cartridge.py)
packages its default race into a single BootHush Cartridge. The archive carries
the board design, inventory, frozen lock, guest programs, required game data,
licenses, monitor labels and the drive replay. The road-event replays
`drift.json` and `knockout.json` travel under `tests/` when present.
The dedicated Drift Track 2 profile stays in the Windows folder. The command takes the title,
game ID and version from this checkout's `game.json`. Always give it a fresh
native build from the same checkout.

**Keep the file private.** A player needs their own original media for the
full game. Store the archive outside Git in `Builds/org.segaboy.nsfu-bh`.
The packer sets `private_media` even on a training fixture. It never includes
the Windows executable, the garage selector, the collection of alternate
profiles or a player's existing save.

## Build and verify on Windows

The Python adapter comes from the cartridge-capable BootHush checkout. The
actual runtime comes from the isolated v19 build in [project.lock.json](../project.lock.json).
Keep the matching `boothush_board.dll` beside its CLI or set
`BOOTHUSH_BOARD_LIBRARY` to that file. The tool verifies both Windows hashes.
No engine update or board revision is needed.

Run from the game repository after [building the native package](../README.md#build-on-windows).
Set `$pkg` to your actual package and choose a fresh destination each time.

~~~powershell
$workspace = Get-Item ..
if ($workspace.Name -eq 'Projects') { $workspace = $workspace.Parent }
$builds = "$workspace\Builds\org.segaboy.nsfu-bh"
$pkg = "$builds\NSFU-BH-0.13.0"
$sdk = "$workspace\boothush"
$exe = "$workspace\boothush-nsfu-platform\out\perf19\boothush.exe"
$cart = "$builds\NSFU-BH-0.13.0.bhc"
python -B scripts/cartridge.py $pkg $cart --sdk $sdk --exe $exe --build 1
~~~

The SDK re-resolves the board, checks member hashes and loads the guest
through the C interface. The command then reopens the archive with design
checking enabled and uses its embedded controls in a 450 ms headless run.
It checks the guest countdown, throttle, frame count, 640 by 480 Dreamcast
publication, audio and trace. Only a passing archive moves into place. The
JSON result includes the final digest and guest observations.

## Playing

The SDK can start the stock race on Windows with an explicit play request.

~~~powershell
python -B "$sdk\sdk\cartridge.py" --boothush $exe play $cart --gamepad
~~~

The SDK's default player leaves the monitor labels as passive data and
does not bind a battery file. Use `Play-NSFU-BH.cmd` for the full 16:9
monitor layout and saved records, or `Garage-NSFU-BH.cmd` to change
car, course and tune. Keep the native directory together. A successful
headless run does not establish interactive input or Linux compatibility.
