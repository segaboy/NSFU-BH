# Songs of the PC game

The menu of [board v22](menu.md) plays the 26 songs of the PC game and shows the name of
each one. The disc drive brings them in small pieces, the Dreamcast's ARM7 unpacks them, and
its sound chip plays them in stereo beside the [engine and the tyres](sounds.md).

## Play

At first 19 songs play in the races and 7 in the menu. A song plays once, and the next one of
the list that is meant for this place follows. The same happens on the way from the menu to a
race and back. The menu and the races each have their own turn in the list, and the next start
of the game goes on from there. A race that starts again keeps its song. When one begins, its title and its artist come in from the side and stay
for five seconds, in a race after the countdown.

OPTIONS has a page for the sound:

| Row | Choices |
| --- | --- |
| Music | From the disc, [Grid Lights](music.md) or off |
| Song list | Opens the list. **A** and **D** say where a song plays: off, menu, races or everywhere. **Space** plays it at once, and the list goes on behind it |
| Songs, Effects, Engine, Tires, Movies | A volume from 0 to 10. The game comes with 9, as the PC game does. The last one is for the sound of the [movies](movies.md) |

All of that is kept in `Circuit.sav`.

## Build

`songs.py` converts the songs from the player's own copy of the game. Run it on the v19
package before `hub.py`. Without it the menu plays Grid Lights. It needs the file
`SNDSTREAMS/STRM_Music_UG0_MB.ast` of the game data.

```powershell
python -B scripts/songs.py --package $pkg --data $data
```

97 minutes of music make the disc 138 MB larger and take between one and two minutes. The
program prints a row for each song: its length and size, how loud it is, how far the noise of
packing it lies below that, how many blocks it has in the file, and how many of those end
within a frame.

`scripts/demo_songs.py` plays five invented songs for the [made-up game](demo.md): drum and
bass, rock and techno for the races, a slow beat and house for the menu.

## From the PC game to the board

| Step | What happens |
| --- | --- |
| File | It has 27 pieces, one behind the other. The first one is not on the game's list of songs. Each piece is a chain of blocks with samples for both sides, packed with EA's ADPCM: four bits for each sample, and a filter and a step for each frame of 28 |
| Samples | Every sample follows from the two before it. `scripts/songs.py` cuts a song into lanes and plays all of them at once, first to learn what comes before each lane, and then again. The filters forget a wrong start long before the end of a lane |
| Loudness | The converter turns loud songs down to the same level, `LOUD` in `scripts/songbank.py`. Quiet ones stay as they are |
| Sectors | `scripts/songbank.py` packs the samples again in the same way, but cut for the disc. A sector of 2,048 bytes starts with the two samples before it, for each side. 68 pairs of frames follow. That makes 1,904 samples on each side, or 86 milliseconds, and any sector can be unpacked alone |

Packing for a second time costs little. Where the frames lie as in the file, the noise of it
is 48 to 57 decibels below the made-up songs.

## Three processors

**The ARM60** picks the songs, `src/songs.h`. Once in every picture it looks how much of the
song waits in the sound memory, and asks the drive for the next 16 sectors when there is room
for them. That takes 12 milliseconds. A ring of 128 sectors holds 11 seconds of music, so a
song goes on while another course loads. The drive does one thing at a time. The parts of a
car go first, but when less than three seconds of music are left, the song does.

**The ARM7** unpacks one frame for each side whenever nothing else is due, `src/xa.h` and
`src/mixer.c`. It fills two rings of samples, one for each side, which hold 0.65 seconds. When
there is nothing to unpack, silence follows. At the end of a song or for a new one the
music fades within a quarter of a second.

**The sound chip** plays the two rings on channels 2 and 3 without an end, at 22,050 samples a
second. Both start with the same command, so the sides stay together. In a race the songs are
quieter than in the menu, in the proportion of re-nfsu, 0.35 to 0.6.

A song that cannot be read three times is left out, and the next one follows. If none can be
read, it stays quiet until the place changes.

While a song plays, or without music, all voices of Grid Lights rest. The Mega Drive's 68000
sends them the clock position zero, and their processors still answer to that. The
dashboard shows no new work of them then: a film of the made-up game with songs has a measured
signal from 217 of the board's 257 parts. The v19 package always plays Grid Lights, and in the
menu it is one of the choices.

## Memory

| Where | Contents |
| --- | --- |
| Sound memory `0x010000`, `0x017000` | The rings of samples for the left and the right side |
| Sound memory `0x020000` | The ring of sectors, up to the [groups of the sounds](sounds.md#memory). The sound of a [movie](movies.md) takes it too |
| The desk at `0x008000`, last words | The number of songs that were started, the sectors that have arrived, and how loud it is |
| The report at `0x008400`, last words | The song that the ARM7 plays, the sectors that it has unpacked, and the frames of silence that had to follow |
| ARM60 `0x1c5800` | The list of all songs: sectors, level, title and artist |
| Session, last words | The song, its place, and what the drive has brought |
| Save page | Two bits for each song and four for each volume, as differences to what the game comes with, and whose turn it is in the menu and in the races |

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_songbank.py` | Songs come back from their sectors, silence stays silent, any sector can be unpacked alone, and `src/xa.h` gives the same samples as the converter, to the last bit |
| `tests/test_songs.py` | A made-up file with 27 pieces, in the PC game's own format, gives every sample as if they were unpacked one after another. Damaged files are refused |
| `tests/test_hub.py` | The list on the disc has the layout of `src/hub.h`, and equal songs share their sectors |
| `check_hub.py`, music | A song goes from the menu into a race on another course. What waits in the sound memory and what the chip plays are the samples of the disc, without a gap and without clipping, and the race equals the one of the v19 package. Short songs follow each other. A song that nobody can read is left out |
| `check_hub.py`, sound page | Grid Lights, no music, the volumes, the place of a song and a song that is played from the list. The save file keeps the choices, and the next start goes on with the list |

## Differences from the PC game

| PC game | Here |
| --- | --- |
| The player can change the order of the songs | They have the order of the game's list |
| re-nfsu assumes one turn for the menu and the races together | Each has its own. With one, a player who goes back and forth hears the same two songs, because the songs for the menu lie at the end of the list |
| The name of the song comes with its album, on the display of the car's own radio | Title and artist, always in the same form |
| Volumes for speech and for the city | There is no speech and no sound of the city yet |
