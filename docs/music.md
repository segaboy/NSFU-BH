# Grid Lights

Grid Lights is an original eight-bar D minor breakbeat written for this
guest. A full loop takes 12.8 seconds. The hook, voicings, BRR samples
and device programs are built from [music.py](../src/music.py). There are
no imported samples, recordings, MIDI files or retail tracks in this score.

Use `--music` for seven musical devices or `--ensemble` for the full
arrangement. Both options preserve the existing Genesis PSG engine, Neo
Geo impact and Neo Geo Pocket Color skid voices. The full arrangement
uses 33 musical sources plus those three effects. Each sound processor
counts once in the board inventory irrespective of voice count.

## How the players stay together

The 68000 advances one pulse per live 15 Hz worker batch, six per
quarter note at 150 BPM. It sends clock commands even while the start
lights count down. Mute sends zero, releasing the music. Pause preserves
the pulse cursor while a race reset rewinds it. The three dedicated
players read local score and instrument tables, write device registers and
return the completed command. The 68000 checks every acknowledgement
before committing the batch. The main ARM timeout bounds this exchange.
The sound players use no host code once the guest starts.

In the menu of board v21 the player can choose between Grid Lights and the
[songs](songs.md) of the PC game. While a song plays, or without music, the clock
position stays zero and all players of Grid Lights rest.

| Job | CPU and memory | Wire | Action |
| --- | --- | --- | --- |
| Pulse | dreamcast.aica_arm7 in dreamcast.audio_ram_2m | Genesis byte 0x40007D to ARM7 0x802000 | Two bass layers from a little-endian 16-byte row, 32-bit writes to AICA 0x801000 |
| Chords | saturn.cpu_m68ec000 in saturn.sound_ram_512k | Genesis byte 0x400079 to 68EC000 0x100800 | Four clipped chord accents from a big-endian 16-byte row, word writes to SCSP 0x100000 |
| Lead | snes.cpu_spc700 in snes.aram_64k | Genesis byte 0x300001 to CPUIO0 at 0xF4 | Index pitch, level and key-on columns. Play looping BRR lead, kick, clap and hat via S-DSP 0xF2/0xF3 |
| Percussion and answering lines | genesis.cpu_m68000 in genesis.boot_rom_128k | Mapped direct sound ports from the selected board | 3DO kick, Jaguar reply, N64 shaker and Sega CD bell. The full mix adds 26 independently arranged device parts. |

The Genesis owns work RAM offsets 0xA00 through 0xA04 for cursor, transmitted
index and the three returned indices in the order above. The normal range
is 1–192. While the cursor is 43–105, a ColecoVision tachometer result of
at least 10 selects an alternative figure at index 193–255. It raises the
bass, opens the chords and adds a second hat pulse. This branch preserves
tempo. The physical clock and mailbox timing come from the selected lock.
Dashboard labels observe the actual 68000 responses.

The optional arrangement alternates Game Boy, Game Boy Color, Intellivision,
ECS and Sunsoft PSG harmonics. ColecoVision, Game Gear and Master System
share the high answer. PC Engine, Namco 163 and WonderSwan trade broken
chords. The Atari, Odyssey and Lynx devices add pitched percussion. The
NES APU, VRC6, VRC7, MMC5, YM2413, YM2612, PlayStation SPU and 32X PWM
contribute short accents. The 68000 indexes compressed byte and word
columns in ROM, with even word addresses for the SPU and PWM.
The emulator models several sound interfaces with simplified oscillators.
The tests establish signal and consumption on the board, without a claim
of acoustic equivalence to the original chips.

## Check the score

From the project root, run the synthetic tests. Each of the three
`--hold` choices `pulse`, `chords` and `lead` leaves the handshake intact
while replacing only that player's instrument data with silence.

```powershell
python -B tests/test_music.py -v
```

For a v11 package built with `--ensemble`, set `$game` to that package
and `$evidence` to a fresh private output directory outside the repo.
The v11 measurements below use the default stock RX7 on circuit 1001.

```powershell
$base = @('--machine','custom','--board',"$game/idea0002-full-v11.lock.json",
          '--images',"$game/nsfu.images.json",'--ticks','2200000000','--timeout-ms','120000',
          '--inspect-bank','genesis.work_ram_64k:0xa00:8')
& "$game/boothush.exe" @base --input "$game/drive.json" --until-us 14300000 --evidence $evidence
python -B tests/test_music.py --check-ensemble "$evidence/run_manifest.json"
python -B ../boothush/scripts/check_idea0002_mix.py --images "$game/nsfu.images.json" --evidence $evidence
& "$game/boothush.exe" @base --input "$game/gas.json" --until-us 16400000 --evidence "$evidence-loop"
python -B tests/test_music.py --check-run "$evidence-loop/run_manifest.json"
```

A 14.3 s private ensemble replay produced 36 distinct nonzero WAVs with
630,630 samples apiece and zero clipping. BootHush's independent checker
reconstructed the master hash from the stems and gain settings. This is
a reconstruction check, separate from a 36-device mute sweep. A 16.4 s
seven-device score run crossed the loop boundary and returned index 203
from all three processors. The default per-stem capture buffer in the
tested build holds 15 s. The longer check tests loop state, not a lossless
recording across that boundary.
