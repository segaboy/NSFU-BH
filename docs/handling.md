# Four-car handling

## Try a brake slide

Accelerate to about 100 km/h. Hold **S** and **D** for a fifth of a
second, release both and accelerate. The nose rotates right, the rear
steps out and the car continues moving sideways as the steering unwinds.
Tap **A** on the way out to catch the slide earlier. Reverse left and
right for the opposite turn. You can keep **W** held through a brake tap.
With a controller, use the brake trigger and steer into the bend.

## Guest model

The four-car build enables `NSFU_PACK` in `src/driving.h`. The ARM60
integrates two 60 Hz steps per 30 Hz controls sample. The player car
retains its converted gearing, torque tables, drag and steering limit. These
additions approximate body motion and tyre loading in route coordinates.
The upstream `Vehicle::step` uses wheel contacts and a rigid body. This
guest version has one lateral velocity, a forward speed and a small set
of sprung body modes. It omits per-wheel torque and suspension geometry.

| Input | Guest response |
| --- | --- |
| Steering | Speed and steering angle set desired lateral velocity. Tyre grip limits the change on each step. Bend load grows with the square of speed. Above 144 km/h outward pull increases further, reaching 1.75 times the base load at 230 km/h. Steer into a bend early to keep off the outer barrier. |
| Brake plus steering | At 12 m/s or faster, deceleration loads the front axle and reduced rear grip starts a slide. The maximum slip angle is 14 degrees. |
| Slide | Lateral velocity responds more slowly. The brake force and lateral correction share grip. Scrub slows the car as the slip angle increases. |
| Power or countersteer | Power restores grip faster than coasting. Countersteer unwinds the wheel toward centre and damps yaw faster still. Below 8 m/s the car regains full traction. |
| Barrier impact | Contact removes forward speed, rebounds away from the edge and sends an impulse to the suspension. **Space** clears slip, rotation and spring motion along with the normal recovery. |
| Grade and acceleration | The change in road rise at each eight-metre sample excites the vertical spring. Forward acceleration raises the nose. Braking pitches it down. Cornering loads the outside of the car. |

Body pitch and roll are signed Q8 degrees, clamped to three degrees
either way. Positive roll lowers the right side. Positive pitch raises
the nose. Vertical motion is signed Q10 metres, limited to 48 units
(about 4.7 cm) either side of the resting position. The camera and
body projection use the states of the current frame. Suspension motion is computed
by the guest even when the monitor is hidden.

## Verification

Run `python -B -m unittest discover -s tests -p test_handling.py -v` with
Clang on the path. Set `NSFU_TEST_DATA` to the private extracted game
directory for a second test using the stock RX7 powertrain. Both use the
same header as the guest. They check opposite turns, drift thresholds,
countersteering, grip on exit, brake priority, vertical damping, wall
recovery and 30,000 steps of bounded variation in grade, bend and pedals.

The synthetic test in tests/pack.c compares steering into the curve and
driving straight at full throttle on matching left and right bends at 230 km/h. Steering into
the curve reduces lateral excursion in both directions.

In the stock RX7 host reference, twelve steps of braking and steering
from 108 km/h on level ground reach 14 degrees of slip. Eight steps of
power with opposite steering clear the slip. These are repeatable input
checks. They do not predict a lap result in traffic.

Set `NSFU_TEST_PACK` to the private four-car package directory and run
`python -B -m unittest discover -s tests -p test_handling_replay.py -v`.
This separate test samples ARM60 state from two headless Market Street
drives. Both accelerate from the grid and hit the brakes while steering
right. The second drive also coasts, countersteers and exits under power.
The test checks the active slide, camera, positive suspension travel peak,
tyre grip recovery, continued progress and PVR2 output.
