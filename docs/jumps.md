# Hills and jumps

The streets climb and fall as steeply as those of the PC game. A car that is fast enough leaves
the road over a crest, and some streets end at a ramp and go on behind a gap. Every course with
the heights of the [made-up city](demo.md) or of your own data has this, in the menu and in the
v19 package. Drag strips stay nearly level.

## Play

| What | What happens |
| --- | --- |
| A crest | The faster the car and the sharper the crest, the farther it flies. A slow car stays on the road |
| In the air | Pedals, steering and the nitrous do nothing. The car keeps its direction and only loses a little speed to the air |
| A ramp with a gap | Take it fast. Who is too slow falls into the gap and goes on behind it from a standstill, without points for the flight |
| Coming down | The springs give way, the tyres smoke for a moment, and a gamepad shakes. Hard landings strike sparks. None of it costs speed or counts as a hit |
| Up and down a hill | The car loses or gains speed by its weight. Without a pedal it rolls out and stays where it stops |
| Points | [HANG TIME](style.md) in the menu package, for the time that the car is more than 0.75 m above the road |

**The camera at the roadside.** For a long jump the menu package leaves the car alone and watches
it from the side of the road, in slow motion. In the middle of the flight the next camera takes over.
JUMP CAMERA on the page INSTRUMENTS of the options says for which jumps, and a pause
can change it in the middle of a race. All three values of a line must be met. After one of
them it waits for five seconds.

| Choice | Speed | Height | Time in the air |
| --- | ---: | ---: | ---: |
| OFF | | | |
| RARE | 139 km/h | 2 m | 2 s |
| USUAL | 99 km/h | 1.5 m | 1.5 s |
| OFTEN | 58 km/h | 1 m | 1 s |

These are the values of the PC game's own slider at a quarter, at half and at three quarters of its
way. As there, the one in the middle is the usual one.

## The flight

`src/flight.h` has the way of a car through the air, for every car of the race and sixty times a
second. It only knows two numbers: how high the car is above the line of the road, and how fast it
goes up. Gravity takes 9.81 m/s² from that, and the road comes closer or falls away below. Where the
car meets it again, it stands on it.

| Rule | Value |
| --- | --- |
| The wheels follow a road that falls away | 10 cm. A car higher than that is in the air |
| The road between two sectors | It bends evenly from the middle of one to the middle of the next. Where it falls by more than 20 percent at once, it has an edge |
| In a gap | There is no road. 1.5 m below the edges the car is lost |
| The far edge | The wheels climb 30 cm of it. Lower than that the car is lost, too |
| Who is lost | Goes on 4 m behind the gap, as after **Space** in a road race |
| On a hill | 9.81 m/s² times the slope, along the road. The rivals feel the same |

The rivals fly by the same rules. Only a gap does not stop them: a rival that is too slow for it gets
across at the height of its edges. The traffic never flies, because it is never fast enough. It stops in
front of a ramp with a gap, and no civilian car appears on a ramp or right behind one.

A hill decides no race. In [the race model](pack.md#verifying-behavior) the same drivers win on
made-up roads with hills as steep as 30 percent and ramps with a gap as on level ones, and a lap
takes a twentieth longer.

**Slow motion changes nothing.** A picture has one step of the race in place of two then. The two steps
of a pair share the keys of the first one, and the work of the rivals stays with its pair. What the
player presses in between comes to the next pair. So a race is the same step by step with and
without these cameras.

## What the picture shows

| What | How |
| --- | --- |
| The camera | It rises with the car, a little late, so one sees the car fly. Down a hill it tips with the road, up to 45 percent. So one sees where the road leads. Up a hill it tips by 8 percent at most, because the road would leave the picture at the top |
| The sky, the towers and the dark ground | They go up and down as much as a level road far away would. The ARM60 works that out, and the ST018 writes it to the PVR2, the Saturn and the PlayStation |
| The cars | Each one leans with the road below it, and the nose of the player's car follows its way through the air, down only by half |
| What is behind a crest | It is hidden. The cars lie on a layer above the street, so black sheets hang behind every crest and leave them out there. The street program leaves out the lights of cars and lamps |
| A gap | The road, its barriers and its rails end at the edge. On the other side one sees the ground that carries the road, and below it is dark |
| The cameras at the roadside | They stand 1.1 m above the road or higher, on the side that is farther from the car, where no wall hides it. The lens is up to twice as long as that of the street |

The camera at the roadside is a view of its own, like the one behind the car. It uses the program
of the [look back](city.md#the-look-back), because it looks back at the car.

## Where the heights come from

The ground of the PC game is a heap of polygons. Under the line that a race follows there can be a
bridge and a street below it, a box that somebody left on the road, or nothing at all, where the line cuts a
corner. `scripts/hills.py` looks at all heights below the line and up to 12 m beside it, for
every metre of a course. Then it takes the cheapest way through them from one end to the other, a
shortest path.

| What the way pays for | Price |
| --- | ---: |
| A metre without the road | 1 |
| A metre to one side | 1 |
| A metre along the road beside the middle | 0.02 for each metre beside it |
| A metre up or down beside the middle, if no road is close to it there | 4 |
| A step of more than 45 cm from one metre to the next | 2, and 20 for each metre more |
| Across a hole, steeper than 10 percent | 5 for each metre of height, and 20 for what is steeper than 30 percent |
| A metre that it climbs more than the road does in front of the lower end | 8 |
| A hole, a step or a hop to a road more than 3 m away, where the road in front of it goes on, and where the one behind it was there before | 5 for each of the two |
| A metre along a surface with another one close above it, on which cars stand | 30 |

So it stays on the road, keeps its level where a bridge crosses a street, and gets across a hole at the
height of the road. It is the same in both directions. What is left is put right behind that:

- Each hole begins and ends where the ground does, also where that lies beside the middle. Where two levels
  meet, cars stay on the upper one as long as it goes on in the middle.
- A box on the road goes away: something up to 64 m long that climbs 1.3 m within 6 m at both ends, is
  level over most of its length, and has the road below it.
- Where the line cuts a corner without any ground, a steep way begins earlier and ends later. The real
  road takes a longer way there.

**Gaps.** A hole in the road is one to fly across if a ramp leads up to it with at least 10 percent,
if it is 16 to 64 m long, if a car with 119 km/h reaches the other side, and if no other ground is there that
would catch it. The edge is where the ramp stops climbing, so its last 4 m can be flat. Every other hole gets
a road. A course has at most twelve gaps, with six sectors of road between two, and none at the line.

The guest's table has one row for every 8 m. Near the two edges of a gap the rows move so that each
edge lies between two of them. A course in which no sector is steeper than 7 percent has no hills
for the guest, and runs the same code as before 0.33.0. Drag strips always do. Their [lanes and
walls](drag.md#lanes-and-walls) need heights of their own, which are limited to 7 percent.

As a program it prints what it finds: how steep a course is, its gaps, the places that are left out with the
reason, and how often a fast car flies. `--pictures` draws the heights of each course.

```powershell
python scripts/hills.py --data $data --courses 1001 1102 --pictures "$local\hills-01"
```

## Checks

`tests/test_jumps.py` compares the flights with the formula of a throw, for slow and fast cars, over
edges, round hills and gaps. It lets the cameras at the roadside follow cars at six speeds and
checks that the car is in the picture, that no wall stands between them and that each choice takes the
jumps of its line of the table. It compares the black sheets with what the road hides, and the sky
with a level road far away. `tests/test_hills.py` runs the search on made-up
roads with holes, lanes, forks, boxes, bridges and the foot of a steep hill, each in both directions.
`tests/test_street.py` has the gaps, the tipping camera and the hidden lights in both street programs, and
`tests/test_race_lab.py` the races over hills.

The case `jump` of [`check_hub.py`](menu.md#checks) lets the test driver race over a gap in the
menu package. The camera at the roadside comes and goes with its choice, the time runs slowly only while
it watches, and the race stays the same one, value by value. Who stops in front of the gap and rolls into it
goes on behind it. [`check_courses.py`](menu.md#checks) counts how often the test driver's car leaves the
road on each course. It has to be equally often in both packages, and at least once for each gap.

## Differences from re-nfsu

re-nfsu has the rules that the tables above name: gravity, the thresholds of the jump camera, its pause
and the points. Its cars are bodies with four wheels that stand on polygons. These belong to the port:

| re-nfsu | The port |
| --- | --- |
| A car has four wheels with springs and can turn over in the air | It is a point above the line of the road that leans with its way. It always lands on its wheels |
| The ground has its height everywhere | The road is level from one side to the other |
| Who falls into a gap drives on below, if there is a road | Goes on behind the gap |
| The camera turns with the car and zooms in as far as it likes, at 0.4 times the speed for up to eight seconds | It turns a little, its lens is at most twice as long, and the time runs at half the speed |
| A slider with 256 steps | Four choices |
| The engine turns faster in the air | It keeps its speed |

The mirror shows a level road, and while the car is high up, its shadow lies below the picture. In the
dark of a gap one sees the reflections of the lamps.
