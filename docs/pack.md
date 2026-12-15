# Four-car quick race

The ARM60 keeps the player, three racing rivals and a separate traffic car
in one race. The player starts fourth. Each rival starts 5 m farther ahead
than the previous rival on a staggered grid. All three run on the same
route as the player. Starting positions, personality offsets and traffic
spacing are reproducible from the circuit sector count and first split.

## Decisions and timing

The simulation adapts Michael Malura's re-nfsu AI driver, pairwise vehicle
contact and race ranking at the [pinned revision](upstream.md). The guest
uses signed Q8 metres and Q8 metres per second. A 15 Hz controller plans
from the previous completed motion state and the current worker replies.
The ARM60 advances the field in four 60 Hz substeps, then posts the final
positions to shared DRAM. The display interpolates the field at 30 Hz.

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

Pro raises the cornering, acceleration, braking and speed limits. Club and
Pro both allow pursuit when the SMS has authorized a response and the rival
is behind its gap target. A rival can request up to twice its normal corner
target, limited by the worker, distance and speed caps. Longitudinal and
lateral acceleration limits still apply. This approximates rubber banding.
The full RacerAITuning tables, lane graph, AI nitrous strategy, per-wheel
suspension and vehicle-specific opponent drivetrains remain outside this
version.

## Contact and scoring

After all cars have moved, the guest checks each pair once. The model
uses a 4.25 by 1.75 m rectangle aligned to the road. The smaller overlap
selects an end or side strike. A closing pair exchanges normal velocity,
with a separate tangential loss on a side scrape. The player also receives
a pitch or roll impulse. Traffic can deflect sideways from an offset hit.
Player distance remains governed by the ordered checkpoint integrator.
Recovery gives the player 15 ticks of separation from other vehicles.

This discrete lane-space approximation can leave residual overlap in a
pileup or at a narrow road edge. A single traffic vehicle recycles only
after falling more than 40 m behind the player. Its next position is 340
to 467 m ahead, moved farther if needed to avoid spawning on a racer.
Traffic does not count toward rank.

Rank follows unwrapped race distance. A finished rival retains precedence.
The result freezes on the player's finish or once all three rivals have
finished. The placement is 1 through 4. The legacy finish field remains
1 for a win and 2 for a loss. First place is required to record a win.

## Known limits

The radar wraps around the circuit. Proximity checks, forward projection
and contact use absolute progress. A rival a full lap away can appear at
the same map location without appearing alongside the player. The race ends
when the player finishes or all three rivals finish. In the latter case,
fourth place displays the time at which the result became final.

## Verifying behavior

The shared field contains three rivals in stable grid order, then traffic.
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
spring impulses and contact debouncing.

```powershell
python -B -m unittest discover -s tests -p test_pack.py -v
```
