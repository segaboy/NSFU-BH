# Traffic approach pulse

On board v13 the VR4300 and scalar RSP share one 4 KiB data bank.
The VR4300 measures distance bands. A separate RSP program in
`src/rsp.py` tracks whether the car is closing the gap to traffic and
fades that signal between changes. The program is 108 bytes and runs
from the RSP instruction bank. No retail data is needed for this job.

The VR4300 stores a tagged range sample and clears HALT and BROKE via
SP_STATUS. It waits for the RSP to post the new reply and execute BREAK.
The reply must carry the same two phase bits. A mismatch prevents the
VR4300 from acknowledging that job, leaving the ARM deadline to report
the fault.

| DMEM byte | Value |
| --- | --- |
| `0xf00` | Producer phase in bits 7–6 and range code in bits 5–0 |
| `0xf01` | Echoed phase and RSP intensity in bits 5–3 |
| `0xf02` | Internal intensity, 0–7 |
| `0xf03` | Previous range code |

Code 0 resets the envelope. Codes 1–62 encode distance in 2 m steps
with a bias of one. A smaller code triggers intensity 7, an equal code
fades by one per job down to zero, and an increasing distance clears
the pulse. Code 63 preserves both samples during pause. The VR4300
packs this signal with its own independent distance lamp in bits 2–0
for the Genesis bridge. A controlled `--hold closing` build changes
one mask in RSP IMEM. The internal intensity and phase echo remain
live while the published magnitude stays at zero.

Run `python tests/test_rsp.py -v` from the game project root. For the
native test set `NSFU_BOOTHUSH` to a source checkout supporting v13
if it is outside the default sibling path. Set `BOOTHUSH_ARM_LLVM_BIN`
to LLVM-MinGW's bin directory if clang++ is outside PATH. Missing board
headers or a missing compiler skip the native pair test.

The native test feeds the two emitted programs to BootHush's processor
cores on a small test bus. It covers all pairs of six-bit sensor codes,
reset and freeze at nonzero intensity, slow RSP execution and the held
output. An injected stale tag must suppress completion. This component
test is independent of the full board check below.

## Measured frame effect

The v13 training fixture runs with `--fixture --v13 --ensemble --crew`.
Build two copies, adding `--hold closing` to the second. In this test
the only guest image difference was one byte in `closing.rsp`. From
the game source root, set `$normal` and `$held` to the package directories
and `$evidence` to a new private directory outside the project.

```powershell
foreach ($name in 'normal','held') {
    $game = if ($name -eq 'normal') { $normal } else { $held }
    $argsBoard = @('--machine','custom','--board',"$game/idea0002-full-v13.lock.json",
        '--images',"$game/nsfu.images.json",'--ticks','2200000000','--timeout-ms','120000',
        '--inspect-bank','n64.rsp_dmem_4k:0xf00:4','--inspect-bank','n64.rdram_4m:0x200:2',
        '--input',"$game/gas.json",'--until-us','11300000','--evidence',"$evidence/$name")
    & "$game/boothush.exe" @argsBoard
}
python tests/test_rsp.py --check-pulse "$evidence/normal" "$evidence/held"
```

Both runs retired 4,347 RSP instructions over 169 starts and published
336 frames. The RSP monitor read 7 on both. The tagged reply changed
from `78` to `40` hex, and the VR4300 result changed from `38` to `00`.
Exactly 504 pixels differed on the final 640×480 frame. These were the
84×6 amber pulse at x=22–105, y=342–347. Publication times differed by
16,960 ns and audio hashes differed too. This comparison isolates the
final frame effect and makes no audio-invariance claim.
