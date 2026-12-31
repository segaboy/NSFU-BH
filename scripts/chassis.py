# SPDX-License-Identifier: Apache-2.0
"""Weight, tyres and brakes of one car for the guest's cornering model.

Adapted for NSFU-BH from Michael Malura's re-nfsu, physics/car_info.cpp and
physics/vehicle.cpp, Apache-2.0. See NOTICE. Changed to reduce four sprung
wheels to two axles and to bake the constants that src/driving.h works with.
"""
import math
from pathlib import Path
import re
import struct
from typing import NamedTuple

if __package__:
    from .convert import require
else:
    from convert import require

SOURCE = Path(__file__).resolve().parents[1]/"src"/"driving.h"
FIELDS = ("GRIP_FRONT", "GRIP_REAR", "ARM_FRONT", "ARM_REAR", "LEVER", "LEVER_FRONT", "LEVER_REAR",
          "HOLD_FRONT", "HOLD_REAR", "SHARE_FRONT", "DRIVE_REAR", "BRAKE", "LEAN", "SLIDE_REAR")
GRAVITY = 9.8
STREET = .85       # Vehicle::control scales every tyre in street races.
LOCKED = .95       # Part of the sliding grip that a full stop reaches upstream.
# Two axles without springs turn in as quickly as the four-wheel model does
# with this part of its yaw inertia.
TURNING = .56
# Wheel::LateralForceCurve past its peak slip, over .8 of the load in kN.
SIDE_FORCE = (0, 1.9, 3.8, 5.2, 6.3, 7.1)
CORNER = 9.        # m/s² sideways, for what the suspension does to the grip.
# Where a car's record has what a unique part adds to any level of the same part. The tyres have the grip of the front
# and the rear ones, and then the same for sliding. The weight is a factor less, and the gearbox has another split
# between the axles. A unique suspension changes nothing about a car.
UNIQUE = dict(weight=0x820, gearbox=0x824, nitrous=0x828, brakes=0x82c, tyres=0x830, engine=0x840, ecu=0x864, turbo=0x888)


class Levels(NamedTuple):
    """How far each performance part is tuned, 0 to 3, in the order of the game."""
    weight: int = 0
    suspension: int = 0
    engine: int = 0
    turbo: int = 0
    nitrous: int = 0
    ecu: int = 0
    gearbox: int = 0
    tyres: int = 0
    brakes: int = 0


def levels(tune):
    """A tune of the garage has all of its parts at one level."""
    fitted = tune if isinstance(tune, Levels) else Levels(*[tune]*len(Levels._fields))
    require(all(level in range(4) for level in fitted), "bad tuning level")
    return fitted


def constants(front, rear, grip_front, grip_rear, turning, drive, brake, lean=1, slide=None):
    """Fixed-point constants of a car in SI units per unit of mass.

    front and rear are the metres from the centre of mass to the axles, the
    grips and the brake are m/s², turning is the yaw inertia in m² and drive
    the part of the engine's force on the rear axle. lean compares the body's
    roll with that of the car as delivered. slide is what the rear axle still
    pushes while the hand brake locks its wheels, usually five sixths of its grip.
    """
    base = front+rear
    if slide is None:
        slide = grip_rear*5/6
    require(.5 <= front <= 2.2 and .5 <= rear <= 2.2 and 1.8 <= base <= 3.4, "unlikely wheelbase")
    require(3 <= grip_front <= 14 and 3 <= grip_rear <= 14 and 10 <= grip_front+grip_rear <= 24,
            "unlikely tyre grip")
    require(1 <= turning <= 4.5 and 0 <= drive <= 1 and 6 <= brake <= 22 and .2 <= lean <= 2 and 1 <= slide <= 18,
            "unlikely chassis")
    # A push in Q12 m/s turns the car by this many Q8 degrees per second, in Q8.
    lever = math.degrees(1)/turning*16
    axles = [round(lever*x) for x in (front, rear)]
    values = (*(round(x/60*4096) for x in (grip_front, grip_rear)),
              *(round(math.radians(1)*16384*x) for x in (front, rear)),
              round(lever), *axles, *(round(65536/x) for x in axles),
              round(256*rear/base), round(256*drive), round(256*brake), round(256*lean), round(slide/60*4096))
    return dict(zip(FIELDS, values, strict=True))


def _stance(val, level, mass, shares):
    """The body's roll in radians per m/s² sideways, and the kN that a wheel of each axle passes to the other one.

    vehicle.cpp aux_suspension: at each axle two springs and a bar between them
    hold the body up. None if the record has no springs.
    """
    row = 0x6e0+0x50*level
    axles = []
    for i, (springs, wheel) in enumerate(((0x170, 0x10), (0x190, 0x70))):
        at = row+0x20*i if level else springs
        track = 2*abs(val(wheel+4))
        centre = val(8)-(val(row+0x40) if level else 0)
        above = val(wheel+0x10)-val(wheel+8)-(val(row+0x44+4*i) if level else 0)+centre
        axles.append(((val(at+4)+2*val(at+16))*track*track/2, track, above))
    stiff = sum(axle[0] for axle in axles)
    if stiff <= 0:
        return None
    height = sum(share*axle[2] for share, axle in zip(shares, axles))
    require(.05 < height < 1.2 and all(.8 < track < 2.6 for _, track, _ in axles), "unlikely suspension")
    push = mass*CORNER*height
    return mass*height/stiff, [part/stiff*push/track for part, track, _ in axles]


def compile_chassis(record, tune=0, unique=()):
    """car_info.cpp parse_record and upgraded: weight, tyres, driveline and brakes. unique has the names of the unique parts."""
    require(len(record) == 0xc90, "bad record")
    fitted = levels(tune)
    p = memoryview(record)[0x110:]

    def val(index):
        value = struct.unpack_from("<f", p, index)[0]
        require(math.isfinite(value), f"invalid float at CarPhysicsInfo+{index:#x}")
        return value

    def extra(part, place=0):
        return val(UNIQUE[part]+4*place) if part in unique else 0

    weight = (fitted.weight+0x2a)*16
    mass = val(0x110)*((val(weight) if fitted.weight else 1)-extra("weight"))
    centre = val(0) + (val(weight+4) if fitted.weight else 0)
    yaw = val(weight+8) if fitted.weight else val(0x160)
    front, rear = val(0x10)-centre, centre-val(0x70)
    require(.1 < mass < 20 and front > 0 and rear > 0 and 0 < yaw < 20, "invalid weight distribution")
    shares = rear/(front+rear), front/(front+rear)

    stances = [_stance(val, level, mass, shares) for level in (0, fitted.suspension)]
    grips, slides = [], []
    tyres = (0x570+fitted.tyres*64, 0x590+fitted.tyres*64) if fitted.tyres else (0xd0, 0xf0)
    for axle, (share, tyre) in enumerate(zip(shares, tyres, strict=True)):
        scale, side, hold, sliding = (val(tyre+4*i) for i in range(1, 5))
        hold, sliding = hold+extra("tyres", axle), sliding+extra("tyres", 2+axle)
        load = mass*GRAVITY*share/2
        # A few tuned tyres grip slightly better sliding than holding.
        require(.1 < scale < 10 and .1 < side < 10 and 0 < hold < 10 and 0 < sliding <= 1.25*hold and load > 0,
                "invalid tyre")

        def reach(load):
            x = min(.8*load/scale/2, 5)
            i = min(int(x), 4)
            return min(STREET*hold*load, (SIDE_FORCE[i]+(SIDE_FORCE[i+1]-SIDE_FORCE[i])*(x-i))*side*2.5)

        grip = reach(load)/load*GRAVITY*share
        if all(stances):
            # A tyre does not carry twice as much with twice the load. The outer
            # wheel takes load from the inner one, and a stiff, low car less of it.
            stock, now = (reach(load+min(load, stance[1][axle]))+reach(max(0, load-stance[1][axle]))
                          for stance in stances)
            grip *= now/stock
        grips.append(grip)
        slides.append(STREET*sliding*GRAVITY*share)

    length, width = val(0x114), val(0x118)
    turning = (length*length+width*width)/12*yaw*TURNING
    drive = val(UNIQUE["gearbox"] if "gearbox" in unique else (0x2a0+fitted.gearbox*0x40 if fitted.gearbox else 0x1b0)+0x10)
    torque = val((fitted.brakes+0x6f)*16 if fitted.brakes else 0x274)+extra("brakes")
    radius = (val(0x20)+val(0x80))/2
    require(torque > 0 and .1 < radius < 1.5, "invalid brakes")
    brake = LOCKED*min(sum(slides), 16*torque/(radius*mass))
    lean = stances[1][0]/stances[0][0] if all(stances) else 1
    return constants(front, rear, *grips, turning, drive, brake, lean, slides[1])


def defines(values):
    return [f"#define NSFU_{name} {values[name]}" for name in FIELDS]


def synthetic():
    """The constants that src/driving.h uses when no car is baked in."""
    found = {k: int(v) for k, v in re.findall(r"^#define NSFU_(\w+) (\d+)\b", SOURCE.read_text("utf-8"), re.M)}
    require(set(FIELDS) <= set(found), "src/driving.h lacks a chassis constant")
    return {name: found[name] for name in FIELDS}
