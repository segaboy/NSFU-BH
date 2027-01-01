# Four-car quick race

The ARM60 keeps the player, three racing rivals and three civilian cars
in one race. The player starts fourth. Each rival starts 5 m farther ahead
than the previous rival on a staggered grid. All three run on the same
route as the player. Starting positions, personality offsets and traffic
spacing are reproducible from the circuit sector count and first split.

## Decisions and timing

The simulation adapts Michael Malura's re-nfsu AI driver, pairwise vehicle
contact and race ranking at the [pinned revision](upstream.md). The guest
uses signed Q8 metres and Q8 metres per second. A 15 Hz controller plans
from the previous completed motion state and the current worker replies.
The ARM60 advances the field two 60 Hz steps per displayed frame, then
posts the positions to shared DRAM. Each plan covers two frames.

| Producer | Result used by the race |
| --- | --- |
| Master System Z80A | Pursuit allowance after the player takes the lead |
| PlayStation R3000A | Corner speed penalty from the bend sample |
| Neo Geo 68000 | Lateral line preference by lap, split and leader |
| Jaguar 68000 | Traffic speed adjustment |
| Jaguar TOM | Lateral displacement of traffic |
| SNES 5A22 | Draft strength from the leading rival's gap |

The guest reuses the existing Genesis bridge and tagged replies described
in [worker protocols](workers.md). These inputs supplement a per-rival
search for braking points along the route. Each rival aims toward the bend
at the current sector and 16 m ahead, and sets up on the outside for a
bend 48 m away. The plan checks available road width now and 16 m ahead.

A closing rival considers two passing lines about 2.9 m either side of the
blocker. It rejects occupied or out-of-bounds candidates, favors a nearby
line and reduces target speed if both sides are closed. An unblocked driver
can move once toward an approaching racer's lane, hold for 0.6 s, then wait
until at least 32 controller samples have elapsed before attempting another
move. A contact risk overrides the defensive hold.

All three rivals drive cars of the player's class. At the start of a race
the guest samples the player's own pull at full throttle, less the air, for
every 8 m/s. A tuned car meets tuned rivals. Club drives these cars gently.
Pro brakes as late as the player can and corners below the limit of the
player's tyres, so clean fast bends win the race.

| Limit | Club | Pro |
| --- | --- | --- |
| Cornering | 6.75 m/s² | Two thirds of the player's tyre grip, about 10 m/s² |
| Braking | 10 m/s² | 12 m/s² |
| Planned top speed | 41 m/s | 60 m/s |

A player can use about five sixths of the tyre grip round a long bend. Up to
0.14.0 Pro cornered at 20 m/s² in every car, more than the new tyres hold, and
Club at the upstream default of 9 m/s². Both values come from races of model
drivers on the eight circuits with `scripts/race_lab.py`.

Club and Pro both allow pursuit when the SMS has authorized a response and
the rival is behind its gap target. A rival can request up to twice its normal
corner target, limited by the worker, distance and speed caps. Longitudinal
and lateral acceleration limits still apply. This approximates rubber banding.
The full RacerAITuning tables, lane graph, AI nitrous strategy, per-wheel
suspension and vehicle-specific opponent drivetrains remain outside this
version.

## Civilian traffic

The three civilians start 140, 174 and 210 m from the line, clear of the
starting grid. Their cruise targets are 18, 14 and 23 m/s before subtracting
the Jaguar speed adjustment. They use separate acceleration limits and
staggered merge timers. They stop in front of a [ramp with a gap](jumps.md#the-flight). A driver scans ahead and behind over the nearest
arc of the route, waits for the road to clear before changing sides and
brakes when approaching a slower or stopped vehicle in the same lane.
The legacy traffic sensor reports the nearest forward civilian to the
worker bridge. All three receive the resulting avoidance correction.

## Contact and scoring

After all cars have moved, the guest checks the 21 possible contact
pairs once each. One bit per pair debounces repeated contacts. The signed
shortest distance around the circuit controls physical contact, passing
and blocking. An idle driver at the start can be nudged by a rival coming
through to finish. The model
uses a 4.25 by 1.75 m rectangle aligned to the road. The smaller overlap
selects an end or side strike. A closing pair exchanges normal velocity,
with a separate tangential loss on a side scrape. The player also receives
a pitch or roll impulse, and an offset hit [turns the car](handling.md).
Traffic can deflect sideways from an offset hit.
Player distance remains governed by the ordered checkpoint integrator.
Recovery gives the player 15 ticks of separation from other vehicles.

This discrete lane-space approximation can leave residual overlap in a
pileup or at a narrow road edge. A civilian recycles only after falling
more than 40 m behind the player. Each new position starts 340 to 467 m
ahead. The guest advances by 24 m for each occupied candidate until the
new arrival has at least 10 m of clearance from every other vehicle.
Traffic does not count toward rank.

Rank follows unwrapped race distance. A finished rival retains precedence.
The result freezes on the player's finish or once all three rivals have
finished. The placement is 1 through 4. The legacy finish field remains
1 for a win and 2 for a loss. First place is required to record a win.

## Known limits

The race ends
when the player finishes or all three rivals finish. In the latter case,
fourth place displays the time at which the result became final.

## Verifying behavior

The shared field contains three rivals in stable grid order, then three
civilian cars.
Each record holds distance, lateral offset, speed and signed Q8 yaw in
degrees. The opponent and rival_lane fields identify the leading rival.
The following counters reset with the race.

| Counter | Meaning |
| --- | --- |
| passes | One rival moved from more than 4 m behind another to at least 4 m ahead |
| blocks | A rival initiated a defensive lane change, regardless of its success |
| contacts | New player versus rival contact pairs |
| collisions | New player contacts with rivals or traffic |
| bumps | New contact pairs among non-player cars, including traffic |

The synthetic tests compile the production guest header in a host harness.
They check repeated starts, traffic recycling, both passing sides, braking
on a narrow road, defensive cooldown, all four finish positions, idle loss,
spring impulses, all 21 contact bits, lapped contacts in both directions,
lane-change safety, high-speed understeer, rivals that match the player's
car and wins on both presets using synthetic direct boost inputs. These wins
are independent of the retail vehicle tables and worker-controlled boost
duration.

```powershell
python -B -m unittest discover -s tests -p test_pack.py -v
python -B scripts/race_lab.py "$local\races-01.json" --data "$local\media\data" --cars RX7
```

The second command races made-up drivers of different skill on the eight
circuits and prints their wins and places. It runs the guest's driving, rival
and contact code on the PC with stand-ins for the worker replies. Leave out
`--data` for synthetic roads. On a course with hills every car flies and feels the slope, as in the game. `--event attack` runs a minute of Drift Attack
instead, and `--define RIVAL_PRO_GRIP=90` tries another value for a constant
of the guest. `test_race_lab.py` keeps Club easy, Pro winnable and the
barriers slower than the brakes on six synthetic roads, and the same drivers in front when
these have hills and gaps.
