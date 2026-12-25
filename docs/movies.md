# Movies of the PC game

[Board v22](menu.md) plays the movies of the PC game. The disc drive brings them into the
memory of the PlayStation. There its R3000A unpacks every picture, its motion decoder draws it,
and its GPU shows it in 16.7 million colours. The Dreamcast's sound chip plays the sound.

## Play

| When | What plays |
| --- | --- |
| The game starts | The logos and the title |
| A new career begins | The two movies around the PC game's first race |
| Before a race of the career, after a win, after a loss | What the career names for this event. A tournament shows it before its first race and behind its last one, and a race that starts again does not show it again |
| The first visit to the shop, the first drag race and the first drift race of a career | A look at the garage and two lessons |
| OPTIONS, MOVIES | Every movie of the disc, with its length and the time at which it plays. **Space** plays it. **A** and **D** turn it off and on again |

Any key ends the movie that runs, and the next one follows. The page for the
[sound](songs.md#play) has a volume for the movies, and they are heard without music too. What
is turned off and what the career has shown already is kept in `Circuit.sav`.

Only `Play-NSFU-BH.cmd` begins with the movies for the start. It takes `play.images.json`.
The checks and the recorded tours use `nsfu.images.json`, which goes straight to the menu, so they
keep their timing.

## Build

`movies.py` converts the movies from the player's own copy of the game. Run it on the v19
package before `hub.py`. Without it there are none. It reads the MAD files in the folder
`Movies` with [FFmpeg](https://ffmpeg.org), which has to be on the path, and takes from
`FrontEnd/FrontB.lzc` where the career names them.

```powershell
python -B scripts/movies.py --package $pkg --data $data --pictures "$local\movie-pictures"
```

The program prints a row for each movie: its file, when it plays, its length and size, the usual
and the coarsest quantizer of its pictures, and the length of its sound. The last row names
movies that the career asks for and the game data does not have. `--pictures` writes five
pictures of each one as the board shows them.

A minute of film takes 32 MB of the disc at most, because no picture has more than 18,000 bytes.

`scripts/demo_movies.py` draws eight invented movies for the [made-up game](demo.md): a street at
night, a rev counter, a slide, and words in front of them. Together they last 30 seconds.

## From the PC game to the board

| Step | What happens |
| --- | --- |
| Names | The files have a mark for their language. `movies.py` finds a movie by the rest of its name, so any edition of the game will do. Which one belongs to which event is in the table of the career |
| Pictures | FFmpeg unpacks them. They become 320 pixels wide and lose their black bars. A picture has 224 lines at most, so one that fills the whole screen loses eight at the top and at the bottom |
| Speed | The movies have 29.97 pictures in a second and the board shows 30. The sound runs faster by the same thousandth |
| Bits | `scripts/moviebank.py` packs each picture as the PlayStation's own games have it on their discs, in the second version of its bitstream: the mean of every block of 8 by 8 pixels, then run lengths and levels with the codes of MPEG-1. It takes the finest quantizer that keeps a picture below 18,000 bytes and 22,000 codes |
| Sound | It becomes a [song](songs.md#from-the-pc-game-to-the-board) for the disc. A loud movie is turned down to the level of the songs |

## Five parts of the board

**The ARM60** decides what plays, `src/movies.h`. It fades out the menu's music, waits for the
drive, and hands the PlayStation over to the player. From then on it does two things in each
picture. It asks the drive for whatever is shorter, 64 KB of pictures or 32 KB of sound. And when the
time of the next picture has come, it tells the PlayStation's GPU to show the other one of two pages.

**The R3000A** plans the corners of the rivals in a race, and looks for a movie while it waits
for the next one. `src/movie.py` is its program, written with the small assembler in
`src/r3000.py`. One look into a table gives it one or two codes at a time. It puts them where
the motion decoder can read them, and after each square it looks whether the decoder or the GPU
has nothing to do.

**The motion decoder** turns the codes into pixels, 9,000 squares of 16 by 16 pixels in a second. A
picture has 280 of them at most, which takes 31.1 of the 33.3 milliseconds. Three channels of
direct memory access carry the codes in, the pixels out, and the pixels on to the GPU.

**The PlayStation's GPU** has room for two pictures beside the textures of the city, one above the
other. While one is on the screen the next one comes in, and never more than one waits.

**The ARM7 and the sound chip** play the sound as they play a [song](songs.md#three-processors). It
begins together with the first picture.

A picture that is not there in time stays out, and the one before it stays on the screen. `late`
on the desk counts these. A made-up movie of noise, whose pictures have up to 21,974 codes and
17,000 bytes on average, plays without one. If the disc cannot be read three times, or if
nothing comes for three seconds, the movie ends and the game goes on.

While a movie plays, the ARM60 sends nothing to the GPU of the PlayStation and gives no work
to the race's processors, because the player is one of them. It stops the player, waits
until that has put everything back, and only then draws the menu again.

## Memory

| Where | Contents |
| --- | --- |
| PlayStation `0x000100` | The desk, `src/movie.h`: the movie's shape and what the ARM60 and the player tell each other |
| PlayStation `0x000200`, `0x000c00`, `0x001000` | The player, the decoder's two tables, and the table of the codes |
| PlayStation `0x020000`, `0x040000` | The codes for two pictures, and the two pictures themselves |
| PlayStation `0x100000` | A ring of 1 MB with what the drive has read. No picture goes over its end |
| Video memory of its GPU | Two pages of 480 columns at the rows 0 and 240, where a race has the street |
| Sound memory `0x020000` | The sound, in the ring of the [songs](songs.md#memory) |
| ARM60 `0x1c6000` | The list of all movies: sectors, shape, level and title, which ones play at the start, and the events of the career |
| Session, last word | Whether the movies for the start play |
| Save page, last words | A bit for each movie that is turned off, and one for each that this career has shown |

## Checks

| Check | What must hold |
| --- | --- |
| `tests/test_moviebank.py` | The codes are those of MPEG-1. Packed pictures come back, FFmpeg's own decoder for PlayStation pictures reads them too, and none is larger than allowed. The assembler makes the same words as LLVM |
| `tests/test_movies.py` | Made-up files in the PC game's own format: every picture arrives, with its colours, without its bars and in its order. Names, events and sounds are found, and damaged files are refused |
| `tests/test_hub.py` | The list on the disc and the desk have the layout of `src/hub.h` and `src/movie.h` |
| `check_hub.py`, movies | A movie from the page: its pictures on the screen are those that an exact decoder makes from the disc, its sound has no gap, none of its pictures is late, and the menu comes back. A key ends it. One that is turned off stays silent, and the save file keeps that. The launcher's start plays the logos and the title. A damaged movie does not stop the game |
| `check_hub.py`, story movies | A new career, the shop, the first drag and drift race and a lost event play their movies, and none of them comes twice |

`hub.py` records a tour of the movies as `movies.json`, for a [film](menu.md#build).

## Differences from the PC game

| PC game | Here |
| --- | --- |
| Pictures with 512 pixels in a line | 320, which is what the motion decoder can do thirty times a second |
| The first race of the career lies between two movies | The port does not have that race. Both movies play when a career begins |
| re-nfsu does not play the garage and the two lessons, because nothing in the game's tables says when they come | The first visit to the shop, the first drag race and the first drift race of a career. That is a guess of this port |
| The second movie of the first race exists in a longer form too. re-nfsu does not know when the game takes it | It is on the page MOVIES |
| One volume for speech and movies | The movies have their own, because there is no speech yet |
