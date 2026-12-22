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

| Converted from the game | Stand-in |
| --- | --- |
| Texture packs | `Materials` paints each material by its name |
| Track stream | `Street` puts rounded corners on a closed plan, one sample every 8 m. `_blocks` lines it with facades, shops, signs and trees in the layout of `city._route_cards` |
| Cars | One coupe, in four colours for the field and in plain paint for the player |
| Car data | An invented record with rear-wheel drive. `powertrain.py` and `chassis.py` compile it like a real one |

Everything after that is the code of the real build: the atlases, the city
and mesh formats, the instruments and all guest programs.

Use it to try a change of the race, the renderer or the events. The private
build still decides. Its buildings are more varied, its circuits longer and
its cars have more triangles.
