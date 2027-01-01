# Made-up city

The training fixture runs an older program with one rival and flat scenery.
`build.py --demo` builds the four-car program that the game data gets, with
its city, wet road, mirror, field, traffic and events. It needs no game data.
`scripts/demo.py` paints every texture and invents every road, car and number.

```powershell
python -B scripts/build.py --demo --v19 --crew --ensemble --records --boothush $bh --exe $exe --out $pkg
python -B scripts/replay.py $pkg "$local\demo-film" --input race --film --seconds 30 --fps 30
```

It needs NumPy and Pillow, like a build with game data. Most of the time goes
into recording the two test drives. `--skip-drives` leaves them out and takes
a few seconds.

`garage.py --demo` adds two more circuits, a drift yard, a drag strip, a second
car and three levels of tuning to such a package, a [career](career.md) with
ten events, four of them with a [prize](career.md#prizes), and a borrowed coupe for the first one, 23
[magazines](papers.md) with their covers, eight [movies](movies.md), and for each car 28 [body parts](bodywork.md) to exchange, 22 [vinyls](vinyls.md)
and the [decals](decals.md) of seven makers. It is enough for the [in-game menu](menu.md).
If the package has recorded drives, a lap of the drift yard is recorded too.

```powershell
python -B scripts/garage.py --package $pkg --demo --boothush $bh
python -B scripts/hub.py --package $pkg --out "$local\demo-menu" --boothush $bh --exe $exe
```

The pictures of the [README](../README.md) in `docs/images` are cut from films of such a
package. Pictures with the art of the PC game stay out of the repository. FFmpeg makes a
GIF from the [tours](menu.md#checks) of the menu, here with the beginning of a race:

```powershell
python -B scripts/replay.py "$local\demo-menu" "$local\paint-film" --input paint --film --seconds 43 --fps 10
ffmpeg -ss 35.8 -t 6.2 -i "$local\paint-film\NSFU-BH.mp4" -filter_complex "scale=853:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer" race.gif
```

A scene late in a race needs no pictures of what comes before. `--from` begins the film that many seconds
after power-on, and `--seconds` is its end, up to 240 s. BootHush `48547fe` or newer can do that:

```powershell
python -B scripts/replay.py "$local\demo-menu" "$local\late-film" --input hills --film --from 20 --seconds 32 --fps 30
```

`.gitignore` names every picture. Look at a new one before adding its line there.

| Converted from the game | Stand-in |
| --- | --- |
| Texture packs | `Materials` paints each material by its name |
| Track stream | `Street` puts rounded corners on a closed plan, one sample every 8 m. HARBOR LANE has [hills](jumps.md) as steep as 30 percent, and RIVER RUN a ramp with a gap. The drag strip is straight and open. `_blocks` lines it with facades, shops, signs and trees in the layout of `city._route_cards` |
| Cars | A coupe and a hatchback for the player in plain paint, and the coupe in four colours for the field |
| Rivals and traffic | `scripts/demo_cast.py` puts other parts, stripes and neon lights on both cars for eight rivals, and builds a taxi, a van and a pickup |
| Body parts | `scripts/demo_car.py` cuts both cars into a shell, bumpers, skirts and so on, and invents other ones for each place, and two wide bodies |
| Vinyls | `scripts/demo_vinyls.py` draws stripes, flames, stars and so on onto the unfolded skins of both cars |
| Sounds and songs | `scripts/demo_sounds.py` calculates engines, tyres and all the other [sounds](sounds.md), and `scripts/demo_songs.py` plays five invented [songs](songs.md) |
| Movies | `scripts/demo_movies.py` draws eight invented [movies](movies.md) of three to six seconds, with the instruments of the songs |
| Rankings and magazines | `scripts/demo_papers.py` invents 64 racers, their places, and titles and texts for 23 [magazines](papers.md), and `scripts/demo_covers.py` paints a cover for each of these |
| Decals | `scripts/demo_decals.py` writes seven invented names in white and in black, and finds 30 places for them on each car |
| Car data | Two invented records, with rear-wheel and front-wheel drive. `powertrain.py` and `chassis.py` compile them like real ones |
| Paints | A colour wheel in each of the three finishes, eight window tints and twelve lights, and colours for vinyls |

Everything after that is the code of the real build: the atlases, the city
and mesh formats, the instruments and all guest programs.

Use it to try a change of the race, the renderer or the events. The private
build still decides. Its buildings are more varied, its circuits longer and
its cars have more triangles.

## A heavy garage

The cars and the tables of colours of the PC game are larger than the made-up ones, so a frame
of the garage can come late with them and not here. `demo_heavy.py` copies a finished made-up
package. In the copy every part of a car has as many points as [the converter](bodywork.md) allows
and a few more, and every table of colours is full. The cars look the same.

```powershell
python -B scripts/demo_heavy.py --package $pkg --out "$local\heavy-01"
python -B scripts/hub.py --package "$local\heavy-01" --out "$local\heavy-menu" --boothush $bh --exe $exe
python -B scripts/check_hub.py "$local\heavy-menu" --original "$local\heavy-01"
```
