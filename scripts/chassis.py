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

if __package__:
    from .convert import require
else:
    from convert import require

SOURCE = Path(__file__).resolve().parents[1]/"src"/"driving.h"
FIELDS = ("GRIP_FRONT", "GRIP_REAR", "ARM_FRONT", "ARM_REAR", "LEVER", "LEVER_FRONT", "LEVER_REAR",
          "HOLD_FRONT", "HOLD_REAR", "SHARE_FRONT", "DRIVE_REAR", "BRAKE")
GRAVITY = 9.8
STREET = .85       # Vehicle::control scales every tyre in street races.
LOCKED = .95       # Part of the sliding grip that a full stop reaches upstream.
# Two axles without springs turn in as quickly as the four-wheel model does
# with this part of its yaw inertia.
TURNING = .56
# Wheel::LateralForceCurve past its peak slip, over .8 of the load in kN.
SIDE_FORCE = (0, 1.9, 3.8, 5.2, 6.3, 7.1)


def constants(front, rear, grip_front, grip_rear, turning, drive, brake):
    """Fixed-point constants of a car in SI units per unit of mass.

    front and rear are the metres from the centre of mass to the axles, the
    grips and the brake are m/s², turning is the yaw inertia in m² and drive
    the part of the engine's force on the rear axle.
    """
    base = front+rear
    require(.5 <= front <= 2.2 and .5 <= rear <= 2.2 and 1.8 <= base <= 3.4, "unlikely wheelbase")
    require(3 <= grip_front <= 14 and 3 <= grip_rear <= 14 and 10 <= grip_front+grip_rear <= 24,
            "unlikely tyre grip")
    require(1 <= turning <= 4.5 and 0 <= drive <= 1 and 6 <= brake <= 22, "unlikely chassis")
    # A push in Q12 m/s turns the car by this many Q8 degrees per second, in Q8.
    lever = math.degrees(1)/turning*16
    axles = [round(lever*x) for x in (front, rear)]
    values = (*(round(x/60*4096) for x in (grip_front, grip_rear)),
              *(round(math.radians(1)*16384*x) for x in (front, rear)),
              round(lever), *axles, *(round(65536/x) for x in axles),
              round(256*rear/base), round(256*drive), round(256*brake))
    return dict(zip(FIELDS, values, strict=True))


def compile_chassis(record, tune=0):
    """car_info.cpp parse_record and upgraded: weight, tyres, driveline and brakes."""
    require(len(record) == 0xc90 and tune in range(4), "bad record or tuning level")
    p = memoryview(record)[0x110:]

    def val(index):
        value = struct.unpack_from("<f", p, index)[0]
        require(math.isfinite(value), f"invalid float at CarPhysicsInfo+{index:#x}")
        return value

    weight = (tune+0x2a)*16
    mass = val(0x110)*(val(weight) if tune else 1)
    centre = val(0) + (val(weight+4) if tune else 0)
    yaw = val(weight+8) if tune else val(0x160)
    front, rear = val(0x10)-centre, centre-val(0x70)
    require(.1 < mass < 20 and front > 0 and rear > 0 and 0 < yaw < 20, "invalid weight distribution")
    shares = rear/(front+rear), front/(front+rear)

    grips, slide = [], 0
    for share, tyre in zip(shares, (0x570+tune*64, 0x590+tune*64) if tune else (0xd0, 0xf0), strict=True):
        scale, side, hold, sliding = (val(tyre+4*i) for i in range(1, 5))
        load = mass*GRAVITY*share/2
        # A few tuned tyres grip slightly better sliding than holding.
        require(.1 < scale < 10 and .1 < side < 10 and 0 < hold < 10 and 0 < sliding <= 1.25*hold and load > 0,
                "invalid tyre")
        x = min(.8*load/scale/2, 5)
        i = min(int(x), 4)
        curve = (SIDE_FORCE[i]+(SIDE_FORCE[i+1]-SIDE_FORCE[i])*(x-i))*side*2.5
        grips.append(min(STREET*hold, curve/load)*GRAVITY*share)
        slide += STREET*sliding*GRAVITY*share

    length, width = val(0x114), val(0x118)
    turning = (length*length+width*width)/12*yaw*TURNING
    drive = val((0x2a0+tune*0x40 if tune else 0x1b0)+0x10)
    torque = val((tune+0x6f)*16 if tune else 0x274)
    radius = (val(0x20)+val(0x80))/2
    require(torque > 0 and .1 < radius < 1.5, "invalid brakes")
    brake = LOCKED*min(slide, 16*torque/(radius*mass))
    return constants(front, rear, *grips, turning, drive, brake)


def defines(values):
    return [f"#define NSFU_{name} {values[name]}" for name in FIELDS]


def synthetic():
    """The constants that src/driving.h uses when no car is baked in."""
    found = {k: int(v) for k, v in re.findall(r"^#define NSFU_(\w+) (\d+)\b", SOURCE.read_text("utf-8"), re.M)}
    require(set(FIELDS) <= set(found), "src/driving.h lacks a chassis constant")
    return {name: found[name] for name in FIELDS}
