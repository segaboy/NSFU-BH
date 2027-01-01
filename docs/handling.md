# Four-car handling

## Brake for corners, then slide

The tyres have a limit. A bend of 100 m radius holds the synthetic car up to
about 130 km/h. Go in faster and it runs wide into the barrier. Brake before
the bend, steer early and get back on the throttle on the way out.

To slide, turn into a right-hand bend at about 100 km/h. Hold **S** and **D**
for about half a second, then change to **W** and keep **D** held. The rear
steps out by 9 to 14 degrees and comes back within a second and a half. Tap
**A** to catch it sooner. Reverse left and right for the opposite bend. You
can keep **W** held through the brake tap. With a controller, use the brake
trigger and steer into the bend. A quick stab at the brake does not break
traction on a circuit.

Drift Track 2 and Drift Attack use looser tyres. A quarter of a second of
**S** and **D** is enough, and the slide lasts for as long as you hold the
key. Press **A** to swing the car over to the other side, or let go to
straighten out.

## Guest model

The four-car build enables `NSFU_PACK` in `src/driving.h`. The ARM60
integrates two 60 Hz steps per 30 Hz controls sample. The upstream
`Vehicle::step` moves a rigid body on four sprung wheels. The guest reduces
that to two axles in road coordinates. The car has a speed along the road, a
speed across it, a heading relative to it and a yaw rate. Each axle pushes
sideways up to its grip, and the two pushes turn the car.

| Input | Guest response |
| --- | --- |
| Steering | A key asks for more than the front tyres have. The nose turns in and the wheel eases once the car follows. A tyre reaches its limit at about seven degrees of slip. Without a key the wheel lines the car up with the road. That help fades as the load of the bend grows, so an easy bend holds itself and a fast one runs wide. |
| Throttle and brake | Braking moves load to the front axle, power to the rear. Both use up grip that cornering would need. As upstream, the engine's pull counts one and a half times, so a strong front-wheel-drive car runs wide on power. A key cannot ease the throttle, so the front axle always keeps 70% of its grip and the rear one 45%. Power alone brings the rear out by one to four degrees. |
| Brake plus steering | At 12 m/s or faster the rear axle works loose over a third of a second. Up to 10 more degrees of slip follow, or 18 in a drift event. |
| Slide | Power and the key keep it going. On a circuit the rear axle recovers within about two seconds. In a drift event it stays loose until you release the key. |
| Countersteer | The opposite key catches a slide and then steers the other way. |
| Barrier impact | The nearest corner of the car touches first, so a hit turns the nose or the tail along the rail. Restitution is 0.1 and friction 0.3, as upstream. Nose and tail count as one contact. Rubbing along the barrier takes over a third of the speed in a second. A car that leans on the barrier outside a bend stays there until you steer off or it has slowed to 54 km/h, and loses three quarters in a second, except in a drift event. Upstream has no such rules, but with keys alone a player could otherwise hold the throttle and let the barrier steer. **Space** clears slip, rotation and spring motion along with the normal recovery. |
| Other cars | A push away from the centre of the car turns it. See [the field](pack.md). |
| Grade and acceleration | The change in road rise at each eight-metre sample excites the vertical spring. Forward acceleration raises the nose. Braking pitches it down. Cornering loads the outside of the car. |
| Hills | On a slope the weight of the car pulls it back or pushes it on. A car without a pedal rolls out and stays where it stops. Over a sharp crest or a gap it [flies](jumps.md#the-flight), and no pedal does anything until it is down again. |

Body pitch and roll are signed Q8 degrees, clamped to three degrees
either way. Positive roll lowers the right side. Positive pitch raises
the nose. Vertical motion is signed Q10 metres, limited to 48 units
(about 4.7 cm) either side of the resting position. The camera and
body projection use the states of the current frame. Suspension motion is
computed by the guest even when the monitor is hidden. A mirrored drive gives
a mirrored result, step for step.

The nose stays within 24 degrees of the road's direction. On a straight a
slide ends early for that reason, and the car cannot spin round. Camber, wheel
spin and separate loads on the left and right wheels are not modelled. The
converter works out what springs do to the grip in a corner, as described
below.

## A stick and two triggers

From v21 on the board also tells the ARM60 how far a gamepad's stick and triggers go. A key goes all
the way, and so do a stick at its end and a trigger that is pulled through: they drive the
same race, to the last bit. On v19 and in the menus they are switches with a threshold.

| Input | Guest response |
| --- | --- |
| Stick | Upstream's curves for a part of the input: the angle of the front wheels, how fast they turn, and faster still if the stick moves quickly. The driver model blends between no key and a key by the same share, which is gentle in the middle: half the stick asks for 42% of a key. The help that lines the car up without a key stays, and the stick never takes it away. |
| Right trigger | Scales the pull of the engine. The part that is missing holds the car back like an engine without throttle. The nitrous stays as strong as it is, as upstream. |
| Left trigger | Scales the brakes, on top of what the engine holds back. As with the key, it cuts the throttle. |
| Brake plus steering | The rear axle works loose more slowly with less of either. |

In one second at 122 km/h, a quarter of the stick moves the synthetic car 0.3 m to the
side, half of it 1.1 m and all of it 6.3 m. On a [drag strip](drag.md) the stick asks for
the next lane from half way on, and the trigger holds the revs before the start.

A keyboard angle below one degree counts as straight, as upstream. With a stick this
would make a hole in the middle at high speed, so every angle counts there. Upstream
ignores the first tenth of a stick. BootHush already leaves out the first quarter, as
Windows recommends for these sticks, and begins at zero behind it.

## The hand brake

The menu's board has a key for it: **Shift**, or X on a gamepad. As upstream it only
brakes the rear wheels, and they lock at once. A locked wheel no longer rolls. It pushes
against the way in which it slides, with the friction of a sliding tyre, so hardly anything
is left that holds the rear of the car in the bend.

| What | Guest response |
| --- | --- |
| Rear axle | Its share of the car's weight times the sliding friction, the fourteenth of the [chassis constants](#weight-tyres-and-brakes-of-each-car). All of it works against the slide, and none of it against the bend |
| Front axle | It keeps its grip for the wheel, because it carries less of the load than with the pedal |
| Engine | It only reaches the front wheels. In a drift event the clutch is open |
| Slip | Up to 18 more degrees, as with the brake in a drift event. After a fifteenth of a second the axle is as loose as it gets, and it stays so until it has caught the car again |
| Straight on | From 100 km/h the synthetic car stops within 70 m. The pedal takes 31 m |

In a bend of 63 m at 90 km/h, half a second of hand brake and key turns the synthetic car to 22
degrees of slip and leaves it at 79 km/h. The same time on the pedal takes it to 7 degrees and
66 km/h. A tap at the entry of a corner, then **W** and the key, is the quickest way into a slide.
A drag race has no use for the hand brake and ignores it.

## Sparks

Sparks fly where the car rubs along a wall, and out of a hard hit. When they do follows the PC
game, as re-nfsu reads it in the table of its surface effects. How many there are, how they fly
and what they light up is the port's own.

| What | Guest response |
| --- | --- |
| Along a wall | From 54 km/h on. Three in every sixtieth of a second at first, and seven from 180 km/h on. 72 can be in the air, and new ones take the place of the oldest |
| In a hit | 16 of them if it changes the speed of the car by 8 m/s, and 40 from 12 m/s on. That is what 10 to 15 t m/s do to a car of 1.25 t |
| Where from | The nose or the tail, whichever touches the wall, or somewhere along the side if all of it does. Out of a hit with another car they fly to both sides, but the board draws the cars in front of most of them |
| Their way | Each one keeps its own speed over the road. So they fall behind a fast car, and fly on ahead of one that a wall has stopped. The air slows them down, they bounce once or twice, and after half a second at most they are gone |
| Their light | White at first, then yellow and dark orange. As long as new ones come, they light the wall and the wet road below |

`src/sparks.h` moves them, and the PlayStation's GPU draws each one as a thin triangle from its last
place to its present one. A full shower takes 2 of the 33 milliseconds of a picture. They change
nothing in the race, and they hang in the air during a pause. `tests/test_sparks.py` checks when they
fly and where to, and the case `sparks` of [`check_hub.py`](menu.md#checks) looks for them in the picture.

## Smoke

Tyres smoke where they slide, the exhaust bangs when the engine comes up again, and the nitrous
that goes off before GO rises out of the hood. When they do follows the PC game, as re-nfsu reads
it in its car effects. The way of the clouds and their looks are the port's own.

| What | Guest response |
| --- | --- |
| Tyres | They smoke from a slide of 5 m/s on, 0.15 seconds after it began. There is more after 0.7, 2 and 4 seconds, and more the faster they slide, up to 40 m/s |
| What counts as a slide | The way of the car to the side, and wheels that the hand brake holds. At the start the driven wheels turn on the spot up to 19 km/h, which are the front ones in a car with front wheel drive. Hard braking counts from 108 km/h on, and so does power that breaks the tyres loose |
| The other cars | Their wheels smoke at the start |
| A bang | Each time the engine comes up from half of its range to three quarters with the pedal down, from the second gear on. It has the flame of the nitrous for a sixth of a second, a larger one in a higher gear. The automatic gearbox changes down at higher revs than that of the PC game, so changing down counts as well |
| A purge | The key of the nitrous before GO, but not on a drag strip or a drift track. Two white jets come out of the hood. The bottle stays full |
| Their way | A cloud hangs over the road, and the car leaves it behind. It goes along for two or three metres, rises, grows and gets thinner for four seconds at most |
| Their light | White, and red where the tail lamps of a car that brakes shine into it |

`src/smoke.h` moves up to 36 clouds. The PlayStation's GPU adds them to the street, which lies below
the cars, so those between the car and the camera would be hidden behind it. The Saturn's VDP1
draws them once more on top of the car, as dots that are half clear. A frame in thick smoke takes
1.4 of its 33 milliseconds for them. They change nothing in the race, and they hang in the air
during a pause. `tests/test_smoke.py` checks the rules, the way of the clouds and both lists, and
the case `smoke` of [`check_hub.py`](menu.md#checks) looks for them in the picture.

## Weight, tyres and brakes of each car

`scripts/chassis.py` reads a car's weight, centre of mass, yaw inertia,
springs, tyres, driveline and brakes at each tune level. It reduces them to fourteen
constants in the [tune image](garage.md). Without game data the guest uses the
synthetic car in `src/driving.h`.

The grip is the upstream tyre curve at the resting load of each axle. In a
corner the outer wheels take load from the inner ones, and a tyre does not
carry twice as much with twice the load. The converter compares the fitted
springs, anti-roll bars and ride height with those of the car as delivered, at
9 m/s² sideways, and scales the grip of each axle by the difference. The same
comparison sets how far the body leans. A car with its original suspension
drives exactly as it did before this was added. Two
axles without springs answer the wheel more slowly than four sprung wheels.
Scaling the yaw inertia by 0.56 brings them in line with the upstream code.
Tyre grip and braking agree within 1% with the benchmark that upstream
publishes for one car, and cornering on the road within 5%.

## Compared with 0.14.0

Up to 0.14.0 a car had no cornering limit. A key set the speed across the
road, and the slip angle was set by the brake. `scripts/handling_trace.py`
plays the same keys on both models.

| Synthetic car | 0.14.0 | 0.15.0 |
| --- | ---: | ---: |
| Cornering, 250 m bend, m/s² | 18.6 | 14.8 |
| Cornering, 160 m bend, m/s² | 29.1 | 14.7 |
| Cornering, 100 m bend, m/s² | 46.5 | 14.6 |
| Cornering, 63 m bend, m/s² | 73.0 | 14.5 |
| Cornering, 36 m bend, m/s² | 127.7 | 14.6 |
| Cornering on full power, 100 m bend, m/s² | 67.3 | 13.9 |
| Braking from 100 km/h, m | 31.3 | 31.3 |
| Nose down after 0.2 s of braking, degrees | 2.05 | 2.05 |
| Nose after 0.1 s of a key at 120 km/h, degrees | 2.74 | 1.22 |
| Nose after 0.3 s of it, degrees | 7.89 | 7.55 |
| Moved by that 0.3 s, m | 1.85 | 2.07 |
| Settled after the key, s | 0.47 | 0.87 |
| Slip on power from 60 km/h, degrees | 0.00 | 1.46 |
| Slip after 12 steps of brake and key, degrees | 14.0 | 0.52 |
| Slip after 27 steps on a bend, degrees | 14.0 | 8.20 |
| Most slip with power and the key, degrees | 13.2 | 12.7 |
| Slip after 0.7 s of that, degrees | 0.00 | 10.5 |
| Opposite key until under 4 degrees, s | 0.00 | 0.15 |
| Steered into a rail at 160 km/h, km/h lost | 5.49 | 29.7 |
| Nose towards the rail before it, degrees | 6.21 | 6.89 |
| 0.2 s after it, degrees | -0.14 | -0.67 |
| 0.5 s after it, degrees | 0.00 | -1.92 |
| Off the rail 1.5 s after it, m | 0.05 | 0.63 |
| Key held into the rail for 1 s on power, km/h lost | 17.0 | 61.5 |
| Club rival, 100 m bend, m/s² | 9.00 | 6.75 |
| Pro rival, 100 m bend, m/s² | 20.0 | 10.2 |

In the cornering rows the throttle only holds the speed. 0.14.0 took every one
of these bends at its top speed of 245 km/h.

The older reference reached 14 degrees of slip after twelve steps of brake
and steering from 108 km/h, and lost it after eight steps of countersteer.
The rear axle now has to lose its grip first, so twelve steps leave less than
a degree. The slide builds over half a second and fades instead of stopping.

## Verification

```powershell
python -B -m unittest discover -s tests -p "test_handling*.py" -v
python -B -m unittest tests.test_chassis tests.test_pack -v
python -B scripts/handling_trace.py "$local\handling-01" --data "$local\media\data" --car RX7
```

The first two need Clang on the path and no game data. `test_handling.py`
runs the guest's own header with the synthetic car and eight made-up ones.
They cover front, rear and four-wheel drive, light and heavy weights and
strong engines. It checks turn-in, bends, slides, countersteering, load transfer, rails,
recovery and 60,000 mirrored steps of random grade, bend and keys for both
kinds of tyre, with keys and with parts of a stick and triggers. The answer to
the stick has to grow in 64 small steps without a jump, on a straight and in two
bends. Set `NSFU_TEST_DATA` to the private extracted game directory to run the
same checks on all 20 cars at all four tune levels.

The trace writes one row per 60 Hz step for this checkout and for an earlier
revision, `--before`, with a summary. Leave out `--data` for the synthetic
car. Traces of a private car stay private.

Set `NSFU_TEST_PACK` to the private four-car package directory to include
`test_handling_replay.py`. It samples ARM60 state from two headless Market
Street drives. Both accelerate from the grid and brake while steering right.
The second also holds the slide with power, countersteers and exits under
power. The test checks the active slide, camera, positive suspension travel
peak, tyre grip recovery, continued progress and PVR2 output.
