# Sounds of the PC game

The menu of [board v22](menu.md) plays the recordings of the PC game: engines, gear
changes, tyres, wind, nitrous, crashes and the tones of its menus. The Dreamcast's sound
chip mixes them in stereo. Board v19 keeps the voices that its other sound chips
synthesize.

## Play

| Sound | When |
| --- | --- |
| Engine | Always, at the speed of the engine. Every car has one of four engines, and the ENGINE part picks one of four recordings of it. On the throttle it sounds different than while the car coasts. At the start line the engine follows the pedal, and so does the needle |
| Gears | The clutch opens and closes with each change |
| Tyres | When they slide to the side, spin or lock. TIRES from level 2 on and a drift event have other recordings |
| Wind | From 54 km/h on, louder and higher up to 250 km/h |
| Nitrous | It ignites, burns and goes out. NITROUS from level 2 on has another recording |
| Crashes | Three strengths each for a wall and for a car, and the scrape along a wall, on the side where it is. A car that comes down after a [jump](jumps.md) has the first or the second one for a car, as loud as it is hard |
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
every sound. For an engine it also says how many cylinders it has, how well each number of
them fits, how sure it is of the speeds from 0 to 1, whether it found the curves, where they
end in turns per minute, and how loud each loop is beside the others. `--pictures` draws the
spectrum of the loops of each engine, with a line at every multiple of the frequency at which
this program heard its cylinders ignite. The lines should lie on the peaks.

`scripts/demo_sounds.py` calculates engines, tyres and all the others for the
[made-up game](demo.md).

## From the PC game to the board

| Step | What happens |
| --- | --- |
| Banks | A bank has a table of sounds, each with a header of tags. The samples are plain or packed with EA's ADPCM. `scripts/sounds.py` reads both |
| Loops | An engine is four loops: a slow and a fast one while the car coasts, and the same two on the throttle. Its exhaust has four more |
| Curves | In front of the sounds of an engine lies a small program with eleven tables, and [the converter reads those that it needs](#the-curves-of-an-engine) |
| Speeds | No bank says how fast the engine turned in a loop, so the converter listens. A loop repeats after every ignition and nowhere between. One loop often fits at half or twice the right speed as well. But all of an engine play one note, the fast ones an octave higher, and its four recordings do the same. So the note wins that fits all 32 of them best |
| Cylinders | No two of them sound the same, so a loop is most like itself when all of them have ignited once. That says whether an engine has four, six or eight. Only numbers count with which its fastest loop turned 3,400 to 9,500 times a minute |
| Loudness | One table, `LOUD` in `scripts/soundbank.py`, says how loud each kind of sound is beside the others, whatever the level of its recording |
| Groups | The sounds that belong together become one file: those that every race needs, the engines of other cars, 16 engines, four sets of tyres and two of nitrous. A group that is too large for its place first gets four bits for each sample, the format of the Dreamcast's ADPCM, and then a lower rate |

`scripts/soundbank.py` keeps the groups in the folder `sounds` of the package, each one
once, with the engine of every car.

## The curves of an engine

No one has described the tables in the banks of the engines. Their number, order and size are
the same in all of them, and what each one is for follows from its shape. This is how the
converter reads them:

| Table | Values | Taken as |
| --- | --- | --- |
| 1 | 4 | How loud each loop is beside the others |
| 2, 3 | 128 | How loud the first and the second pair of loops are at each speed |
| 4, 5 | 128 | The share of the slow loop in each pair. It falls with the speed |
| 6, 7 | 128 | Unknown, and not used |
| 8 | 1,024 | How fast the loops play at each speed. 4,096 is as recorded |
| 9 | 1,024 | A quarter of a cosine, so that two loops which share a place are as loud together as one |
| 10, 11 | 128 | One is on without the pedal, the other one with it. So the first pair should belong to a car that coasts, and the second one to the throttle |

The rest is a decision of this port. The highest speed of table 8 is the redline of the car,
so every car goes through all of its engine. The pedal blends the two pairs in the 256 steps
that a trigger has. An engine sounds the same if all of its speeds are twice as high, so the
converter takes those that bring the redline closest to 8,000 turns per minute. A bank whose
tables look different gets curves that this project made up, and the printed row says so.

A group keeps the curves at 65 speeds from standstill to the redline, in 708 bytes behind the
list of its sounds.

## Two processors

The ARM60 decides what is heard. In every picture `src/sounds.h` writes a desk to the sound
memory: the speed of the engine as a share of its redline, the pedal, the level, pitch and
side of every other loop, and a list of the sounds that play once. The race program has no other part in it, and nothing
of this changes the race.

The ARM7 beside the sound chip runs `src/mixer.c`. It reads the desk when its number
changes and moves the levels and pitches of the chip there in steps of two milliseconds, so
that nothing clicks. `src/blend.h` blends the eight loops of the engine by the curves of its
group. A channel fades out before it takes another loop. The same program unpacks the
[songs](songs.md#three-processors) and plays the bass of Grid Lights on the clock of the
68000.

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
| `tests/test_soundbank.py` | Loops keep their length at another rate, packed sounds stay close to the plain ones, groups fit their places, damaged ones are refused. The blend of the ARM7, compiled for the PC, equals the curves at each speed and pedal |
| `tests/test_sounds.py` | Made-up sounds, written in the PC game's own file formats, come back from the converter, and so do the curves of their engines. It finds the speeds within 1 % and counts four, six and eight cylinders. Damaged banks are refused |
| `tests/test_hub.py` | The list on the disc has the layout of `src/hub.h`, and equal groups share their sectors |
| `check_hub.py`, sounds | A car with another engine and the best parts starts a drift event. The five groups in the sound memory are those of the disc, and the chip plays them without clipping. An engine that nobody can read is silent, and the race goes on |

All other checks of the menu run with the sounds too. Their races still equal those of the
v19 package, value by value.

The speeds were tried on 72 calculated engines with four recordings each, and noise that was
a tenth to more than four times as loud as the engine. They are right in all eight loops of
all 288 recordings. The number of cylinders is right for 69 engines. In the other three all
cylinders sound nearly the same.

## Listen to the files

`scripts/listen.py` lists every bank and every file of streams of the PC game, also those that nothing plays here yet. For
each sound it says how long it is, whether it goes round, how loud it is, around how many hertz it lies and by how much
its loudness goes up and down. So a steady hum of the city can be told from a passing car without hearing either. It
writes nothing:

```powershell
python -B scripts/listen.py --data $data > "$local\sounds.jsonl"
```

Of a stream it listens to the first ten seconds, or to as many as `--seconds` says. `--banks` leaves the streams out. The
list describes private files, so keep it on your PC.

## Differences from the PC game

| PC game | Here |
| --- | --- |
| It blends the loops of an engine by its own program. Nobody has described that, and re-nfsu plays the first loop alone | The same loops, blended [by the tables of that program](#the-curves-of-an-engine). What the tables mean was guessed from their shape, and two of them are not used |
| Cars rush past, exhausts crackle, the road hums, and the city has sounds of its own | Not yet |
| Speech | Not yet |
