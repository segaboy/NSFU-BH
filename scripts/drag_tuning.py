"""Bake stock launch RPM, shift targets and performance class for the drag guest.

Adapted from Michael Malura's re-nfsu (Apache-2.0, see NOTICE), revision
7587ed4545e868df5ebd21ecae57d0c695b1506e, engine/physics/vehicle.cpp and
dynamics_tables.h. Changed to validate stock records via powertrain, run the
physics scans offline and emit integer RPM targets for the guest.
"""
import struct

if __package__:
    from .powertrain import compile_record, require, uniform
else:
    from powertrain import compile_record, require, uniform


def _performance_class(curve, targets, ratios, drive, mass, drag):
    """MakeAccelerationTable (0x581b30) and RebuildPhysicsInfo (0x57f2b0)."""
    step, limit = 1.341082, 98.346
    accel = [0.0] * 75
    gear = 0
    count = 0
    for i in range(len(accel)):
        rpm = i * step * drive * ratios[gear] * 9.5493
        if rpm >= targets[gear]:
            gear += 1
            if gear == len(ratios):
                break
        # Use the old gear's RPM and the new gear's wheel multiplier.
        accel[i] = curve(rpm) * ratios[gear] * drive / mass
        count += 1
    # The original zero fill starts with the last sample it computed.
    if count:
        accel[count-1] = 0.0
    ride = [uniform(accel, i / 63) for i in range(64)]
    integral = 0.0
    speed = 0.0
    while speed < limit:
        net = uniform(ride, speed / limit) - speed * speed * drag / mass
        if net < 0:
            break
        integral += net * step
        speed += step
    return sum(integral <= threshold for threshold in (280, 390, 500))


def compile_drag(record):
    """Return a private C header and JSON-ready metadata for one stock car."""
    compile_record(record)  # Validate all shared fields before the RPM scan.
    require(struct.unpack_from("<I", record, 0xc54)[0] == 0, "traffic car cannot be tuned")
    p = memoryview(record)[0x110:]
    fraction, _, front, rear, split = struct.unpack_from("<5f", p, 0x1b0)
    require(0 <= fraction <= 1, "invalid launch fraction")
    count = struct.unpack_from("<i", p, 0x1c8)[0]
    ratios = struct.unpack_from("<6f", p, 0x1d8)[:count]
    idle, redline, maximum = struct.unpack_from("<3f", p, 0x1f0)
    torque = struct.unpack_from("<9f", p, 0x200)
    turbo = struct.unpack_from("<9f", p, 0x224)
    combined = [a+b for a, b in zip(torque, turbo)]

    def curve(rpm):
        return uniform(combined, (rpm - idle) / (maximum - idle))

    # 0x46d1c0. Retain RPM before the usual conversion to integer km/h.
    targets = []
    for current, following in zip(ratios, ratios[1:]):
        ratio = following / current
        rpm = (idle + redline) * .5
        while rpm < redline and curve(rpm) >= ratio * curve(rpm * ratio):
            rpm += 50
        targets.append(rpm if rpm < redline else redline - 100)
    targets.append(redline)

    front_radius = struct.unpack_from("<f", p, 0x20)[0]
    rear_radius = struct.unpack_from("<f", p, 0x80)[0]
    radius = front_radius * (1-split) + rear_radius * split
    drive = (front * (1-split) + rear * split) / radius
    mass = struct.unpack_from("<f", p, 0x110)[0]
    drag = struct.unpack_from("<f", p, 0x260)[0]
    rating = _performance_class(curve, targets, ratios, drive, mass, drag)

    # 0x46d390, drive row 23. Match the stored single-precision boundaries.
    low, high = struct.unpack("<2f", struct.pack("<2f", .2, .8))
    factor = 1 if split < low else 1.2 if split <= high else 1.1
    launch = round((idle + (redline - idle) * fraction) * factor)
    table = [launch] + [round(rpm) for rpm in targets]
    row = ",".join(map(str, table))
    header = (f"#define DRAG_CLASS {rating}\n"
              f"#define DRAG_LAUNCH {launch}\n"
              f"#define DRAG_REDLINE {table[-1]}\n"
              f"static const int drag_target[] = {{{row}}};\n")
    return header, dict(performance_class=rating, launch_rpm=launch, target_rpm=table)
