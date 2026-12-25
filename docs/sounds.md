# Sounds of the PC game

The menu of [board v22](menu.md) plays the recordings of the PC game: engines, gear
changes, tyres, wind, nitrous, crashes and the tones of its menus. The Dreamcast's sound
chip mixes them in stereo. Board v19 keeps the voices that its other sound chips
synthesize.

## Play

| Sound | When |
| --- | --- |
| Engine | Always, at the speed of the engine. Every car has one of four engines, and the ENGINE part picks one of four recordings of it. On the throttle the exhaust comes to the front. At the start line the engine follows the pedal, and so does the needle |
| Gears | The clutch opens and closes with each change |
| Tyres | When they slide to the side, spin or lock. TIRES from level 2 on and a drift event have other recordings |
| Wind | From 54 km/h on, louder and higher up to 250 km/h |
| Nitrous | It ignites, burns and goes out. NITROUS from level 2 on has another recording |
| Crashes | Three strengths each for a wall and for a car, and the scrape along a wall, on the side where it is |
| Other cars | The engines of the two that are heard best, each with the engine of its model. One that comes closer sounds higher |
| Tones | The countdown and the keys of the menu |

The [songs](songs.md) of the PC game or [Grid Lights](music.md) go on beside them.

## Build

`sounds.py` converts the recordings from the player's own copy of the game. Run it on the
v19 package before `hub.py`. Without it the menu sounds like the v19 package.

```powershell
python -B scripts/sounds.py --package $pkg --data $data --pictures "$local\sounds"
```

It prints a row for each group: the rate, length, format, loudness and engine speed of
every sound, and for an engine how many cylinders it has, how well each number of them
fits, and how sure it is of the speeds, from 0 to 1. `--pictures` draws the spectrum of the
loops of each engine, with a line at every multiple of the frequency at which this program
heard its cylinders ignite. The lines should lie on the peaks.

`scripts/demo_sounds.py` calculates engines, tyres and all the others for the
[made-up game](demo.md).

## From the PC game to the board

| Step | What happens |
| --- | --- |
| Banks | A bank has a table of sounds, each with a header of tags. The samples are plain or packed with EA's ADPCM. `scripts/sounds.py` reads both |
| Speeds | An engine is four loops, and four more of its exhaust. No bank says how fast the engine turned in one, so the converter listens. A loop repeats after every ignition and nowhere between, all loops of an engine have the same pattern of tones at other heights, and the loops at the same place of both banks have the same speed. The set that fits all of that best wins. There are four recordings of each engine, one for each of its levels, and they were made at about the same speeds. So one that lies an octave beside the others has to fit better there |
| One note | In the game the loops of an engine play one note, some of them an octave higher than the others. Those of the made-up game have four different speeds. The converter tries both for all recordings of an engine together and takes what fits better. Of loops with the same speed the loudest one plays |
| Cylinders | No two of them sound the same, so a loop is most like itself when all of them have ignited once. That says whether an engine has four, six or eight. Only numbers count with which its fastest loop turned 3,400 to 9,500 times a minute |
| Loudness | One table, `LOUD` in `scripts/soundbank.py`, says how loud each kind of sound is beside the others, whatever the level of its recording |
| Groups | The sounds that belong together become one file: those that every race needs, the engines of other cars, 16 engines, four sets of tyres and two of nitrous. A group that is too large for its place first gets four bits for each sample, the format of the Dreamcast's ADPCM, and then a lower rate |

`scripts/soundbank.py` keeps the groups in the folder `sounds` of the package, each one
once, with the engine of every car.

## Two processors

The ARM60 decides what is heard. In every picture `src/sounds.h` writes a desk to the sound
memory: the speed of the engine and the pedal, the level, pitch and side of every loop, and
a list of the sounds that play once. The race program has no other part in it, and nothing
of this changes the race.

The ARM7 beside the sound chip runs `src/mixer.c`. It reads the desk when its number
changes and moves the levels and pitches of the chip there in steps of two milliseconds, so
that nothing clicks. The two loops around the speed of the engine share the sound, with the
same power at every speed. A channel fades out before it takes another loop. The same
program unpacks the [songs](songs.md#three-processors) and plays the bass of Grid Lights on
the clock of the 68000.

| Channels | Sounds |
| --- | --- |
| 0, 1 | The bass |
| 2, 3 | The left and the right side of a song |
| 4 to 8 | Wind, scrape, tyres to the side, tyres that spin, nitrous |
| 9 to 16 | The loops of the engine and of its exhaust |
| 17, 18 | Two other cars |
| 32 to 47 | Sounds that play once, in turn |

While the recordings play, the three voices that they replace rest: the engine on the
Mega Drive's PSG, the tyres on the Neo Geo Pocket's sound chip and the crashes on the
Neo Geo's YM2610. Their processors still answer to every command.

## Memory

| Sound memory | Contents |
| --- | --- |
| `0x000000` | The program of the ARM7 |
| `0x006000`, `0x007000` | The bass: its notes, and a turn of each wave |
| `0x008000` | The desk of `src/voices.h` |
| `0x008400` | What the ARM7 reports: the last desk it has read, and what it has played |
| `0x010000` to `0x060000` | The [song](songs.md#memory) that plays |
| `0x060000` to `0x1fe000` | The five groups. `scripts/hub.py` gives each of them room for its largest choice |

On the ARM60 the list of all groups lies at `0x1c5000`. The session says which ones are in
memory. The first two come once. The engine, the tyres and the nitrous of the car load
when the page of a race opens, or while the race is launched, one at a time beside the
other work of the menu. Before the drive writes over a group, the ARM60 takes it off the
desk and waits until the ARM7 has read that.

A group that cannot be read three times stays silent, and the race starts without it.

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_soundbank.py` | Loops keep their length at another rate, packed sounds stay close to the plain ones, groups fit their places, damaged ones are refused |
| `tests/test_sounds.py` | Made-up sounds, written in the PC game's own file formats, come back from the converter. It finds the speeds of engines within 1 %, also when their loops play one note, counts four, six and eight cylinders, and lets the recordings of an engine agree. Damaged banks are refused |
| `tests/test_hub.py` | The list on the disc has the layout of `src/hub.h`, and equal groups share their sectors |
| `check_hub.py`, sounds | A car with another engine and the best parts starts a drift event. The five groups in the sound memory are those of the disc, and the chip plays them without clipping. An engine that nobody can read is silent, and the race goes on |

All other checks of the menu run with the sounds too. Their races still equal those of the
v19 package, value by value.

The speeds were tried on 72 calculated engines with four recordings each, and noise that was
a tenth to more than four times as loud as the engine. The loops of 48 of them play one note.
287 of the 288 recordings are right in all eight loops, and the number of cylinders is right
for 71 of the 72 engines.

## Differences from the PC game

| PC game | Here |
| --- | --- |
| It blends four voices for an engine by curves that nobody has decoded. re-nfsu plays the first loop alone | The loops share the sound, each around its speed. Of those with the same speed the loudest one plays |
| Cars rush past, exhausts crackle, the road hums, and the city has sounds of its own | Not yet |
| Speech | Not yet |
