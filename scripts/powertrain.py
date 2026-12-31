"""Bake the chosen car's physical parameters into a private guest header.

Adapted for NSFU-BH from Michael Malura's re-nfsu, Apache-2.0. See NOTICE.
Changed to validate a bounded BUN, apply selected upgrade paths, precompute
fixed-point wheel force and shift tables, and leave the live lookup to ARM.
"""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import tempfile
from typing import NamedTuple

if __package__:
    from .chassis import UNIQUE, compile_chassis, defines, levels
    from .convert import chunks, unpack, require
else:
    from chassis import UNIQUE, compile_chassis, defines, levels
    from convert import chunks, unpack, require


def find_record(raw, car):
    """CarTypeInfo starts on a file-relative 16-byte boundary."""
    name = car.encode("ascii")
    require(0 < len(name) < 32 and b"\0" not in name, "invalid vehicle name")
    found = None
    for tag, start, end in chunks(raw):
        if tag != 0x34600:
            continue
        start = (start + 15) & ~15
        require(start <= end and (end - start) % 0xc90 == 0, "bad CarTypeInfo length")
        for offset in range(start, end, 0xc90):
            if raw[offset:offset+32].split(b"\0", 1)[0] == name:
                require(found is None, "duplicate CarTypeInfo name")
                found = raw[offset:offset+0xc90]
    require(found is not None, f"no CarTypeInfo record for {car}")
    require(struct.unpack_from("<I", found, 0xc54)[0] == 0, "traffic car cannot be tuned")
    return found


def uniform(values, t):
    """UniformTable::Lookup truncates the index, but uses floor for its fraction."""
    x = t * (len(values) - 1)
    i = int(x)
    if i < 0:
        return values[0]
    if i >= len(values)-1:
        return values[-1]
    f = x - math.floor(x)
    return values[i] * (1-f) + values[i+1] * f


class Driveline(NamedTuple):
    """What turns the wheels of a car at one tuning level, in the game's units."""
    mass: float
    drag: float
    steering: float
    split: float      # The rear axle's part of the force.
    drive: float      # Final drive over wheel radius.
    ratios: tuple
    idle: float
    redline: float
    maximum: float
    torque: tuple     # Of the engine and its turbo, from idle to the maximum.
    nitro: float
    boost: float      # What a unique bottle adds to that.
    launch: float     # The way from idle to the redline at which a drag race starts best.

    def curve(self, rpm):
        return uniform(self.torque, (rpm-self.idle)/(self.maximum-self.idle))


def driveline(record, tune=0, unique=()):
    """physics/car_info.cpp parse_record and upgraded. unique has the names of the unique parts, see chassis.py."""
    require(len(record) == 0xc90, "bad record")
    require(struct.unpack_from("<I", record, 0xc54)[0] == 0, "traffic car cannot be tuned")
    fitted = levels(tune)
    p = memoryview(record)[0x110:]

    def val(index):
        value = struct.unpack_from("<f", p, index)[0]
        require(math.isfinite(value), f"invalid float at CarPhysicsInfo+{index:#x}")
        return value

    def engine(offset):
        value = val(0x1f0 + offset)
        for base, level in ((0x360, fitted.engine), (0x420, fitted.ecu)):
            if level:
                value += val(base + level * 0x40 + offset)
        return value

    def extra(part, place=0):
        return val(UNIQUE[part] + 4*place) if part in unique else 0

    mass = val(0x110) * ((val((fitted.weight + 0x2a) * 16) if fitted.weight else 1) - extra("weight"))
    steering = val(0x270)
    trans = 0x2a0 + fitted.gearbox * 0x40 if fitted.gearbox else 0x1b0
    launch, split = val(trans), val(UNIQUE["gearbox"] if "gearbox" in unique else trans + 0x10)
    radius = (1 - split)*val(0x20) + split*val(0x80)
    final = (1 - split)*val(trans + 8) + split*val(trans + 12)
    ratios = [val(trans + 0x28 + 4*i) for i in range(6)]
    if fitted.gearbox:
        count = ratios.index(0) if 0 in ratios else 6
    else:
        count = struct.unpack_from("<i", p, 0x1c8)[0]
    require(1 <= count <= 6 and all(0.1 < r <= 10 for r in ratios[:count]), "invalid gear ratios")
    require(0.1 < mass < 20 and 0.1 < radius < 1.5 and 0 <= split <= 1 and 0 <= launch <= 1 and
            0.1 < final < 10 and 0.1 <= steering <= 3, "invalid driveline")
    idle, redline, maximum = (engine(i) for i in (0, 4, 8))
    require(100 <= idle < redline <= maximum < 30000 and redline - idle >= 1000,
            "invalid engine rpm range")
    turbo = 0x4f0 + 0x30*fitted.turbo if fitted.turbo else 0x224
    torque = tuple(engine(16 + 4*i) + val(turbo + 4*i) + sum(extra(part, i) for part in ("engine", "ecu", "turbo")) for i in range(9))
    require(all(0 <= x <= 10 for x in torque) and any(torque), "invalid torque")
    drag = val(0x260)
    require(0 <= drag/mass <= .005, "invalid drag")
    # This quick race includes one nitrous kit even at stock power.
    nitro, boost = val((0x66 + max(fitted.nitrous, 1))*16 + 12), extra("nitrous")
    require(0 <= nitro <= 5 and 0 <= boost <= 5, "invalid nitrous strength")
    return Driveline(mass, drag, steering, split, final/radius, tuple(ratios[:count]), idle, redline, maximum,
                     torque, nitro, boost, launch)


def upshifts(car):
    """The engine speed at which every gear but the last gives way to the next (0x46d1c0). The weight does not matter."""
    return _upshifts(car._replace(mass=1., drag=0., nitro=0., boost=0.))


@lru_cache(4096)
def _upshifts(car):
    points = []
    for low, high in zip(car.ratios, car.ratios[1:]):
        step = high / low
        rpm = (car.idle + car.redline) * .5
        while rpm < car.redline and car.curve(rpm) >= car.curve(rpm*step) * step:
            rpm += 50
        points.append(rpm if rpm < car.redline else car.redline - 100)
    return tuple(points)


def performance_class(car, limits):
    """The class 0 to 3 that sets a drag race's shift windows, from MakeAccelerationTable
    (0x581b30) and RebuildPhysicsInfo (0x57f2b0). limits is the top engine speed of each gear."""
    step, limit = 1.341082, 98.346
    accel = [0.0] * 75
    gear = 0
    count = 0
    for i in range(len(accel)):
        rpm = i * step * car.drive * car.ratios[gear] * 9.5493
        if rpm >= limits[gear]:
            gear += 1
            if gear == len(car.ratios):
                break
        # Use the old gear's RPM and the new gear's wheel multiplier.
        accel[i] = car.curve(rpm) * car.ratios[gear] * car.drive / car.mass
        count += 1
    # The original zero fill starts with the last sample it computed.
    if count:
        accel[count-1] = 0.0
    ride = [uniform(accel, i / 63) for i in range(64)]
    integral = 0.0
    speed = 0.0
    while speed < limit:
        net = uniform(ride, speed / limit) - speed * speed * car.drag / car.mass
        if net < 0:
            break
        integral += net * step
        speed += step
    return sum(integral <= threshold for threshold in (280, 390, 500))


def launch_rpm(car):
    """The best engine speed at the start of a drag race (0x46d390, drive row 23)."""
    # Match the stored single-precision boundaries.
    low, high = struct.unpack("<2f", struct.pack("<2f", .2, .8))
    factor = 1 if car.split < low else 1.2 if car.split <= high else 1.1
    return (car.idle + (car.redline - car.idle) * car.launch) * factor


def compile_record(record, tune=0, unique=()):
    """The guest's header for one car and tune, and the km/h of its automatic upshifts. unique has the names of its unique parts."""
    car = driveline(record, tune, unique)
    spin = [ratio * car.drive * 9.5493 for ratio in car.ratios]
    require(all(1 <= x <= 1024 for x in spin), "rpm conversion overflow")
    points = upshifts(car)
    shifts = [round(rpm * 3.6 / x) for rpm, x in zip(points, spin)]
    require(all(a < b for a, b in zip([0] + shifts, shifts)), "invalid upshift sequence")

    # Use the same wheel force per unit mass as compute_performance_class.
    power = [ratio * car.drive / car.mass for ratio in car.ratios]
    require(max(power) * max(max(car.torque), car.nitro+car.boost) <= 128, "wheel force overflow")
    limits = [*points, car.redline]
    values = dict(GEARS=len(car.ratios), IDLE=round(car.idle), REDLINE=round(car.redline),
                  RPM_SCALE=round(2**24/(car.maximum-car.idle)),
                  NITRO_SCALE=round(2**24/(car.redline-car.idle)),
                  STEER_Q8=round(256*car.steering), DRAG_Q20=round(car.drag/car.mass * 2**20))
    lines = ["/* Private generated data. Rebuild from the owner's game. */"]
    lines.extend(f"#define NSFU_{name} {value}" for name, value in values.items())

    def table(name, numbers):
        row = ",".join(str(round(x)) for x in numbers)
        lines.append(f"static const int drive_{name}[] = {{{row}}};")

    table("shift_kmh", shifts + [1024])
    table("spin_q5", [32*x for x in spin])
    table("force_q8", [pwr*x*256 for pwr in power for x in car.torque])
    table("nitro_q8", [round(pwr*car.nitro*256)+round(pwr*car.boost*256) for pwr in power])  # The guest adds the two.
    table("target_rpm", [launch_rpm(car), *limits])
    # What an old package does not have comes last. converted.py compares the beginning with its header.
    lines.append(f"#define NSFU_DRAG_CLASS {performance_class(car, limits)}")
    lines.extend(defines(compile_chassis(record, tune, unique)))
    return "\n".join(lines) + "\n", shifts


def bake(data, out, car="RX7", tune=0):
    data = Path(data).resolve(strict=True)
    path = data
    for part in ("Global", "GLOBALB.BUN"):
        matches = [f for f in path.iterdir() if f.name.casefold() == part.casefold()]
        require(len(matches) == 1, "missing or ambiguous Global/GLOBALB.BUN")
        path = matches[0].resolve(strict=True)
        require(path.is_relative_to(data), "GLOBALB path escapes game directory")
    require(path.is_file(), "invalid GLOBALB path")
    with path.open("rb") as stream:
        raw = stream.read(16 * 1024 * 1024 + 1)
    require(len(raw) <= 16 * 1024 * 1024, "oversized GLOBALB")
    header, shifts = compile_record(find_record(unpack(raw), car), tune)
    out = Path(out).absolute()
    require(out.suffix == ".h" and not out.is_symlink() and not out.resolve().is_relative_to(data),
            "use a separate .h output")
    out.parent.mkdir(exist_ok=True, parents=True)
    encoded = header.encode("ascii")
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        fresh = Path(tmp) / "new.h"
        fresh.write_bytes(encoded)
        fresh.replace(out)
    return dict(car=car, tune=tune, shifts=shifts, source_sha256=sha256(raw).hexdigest(),
                converter_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                header_sha256=sha256(encoded).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--car", default="RX7")
    parser.add_argument("--tune", type=int, choices=range(4), default=0)
    opts = parser.parse_args()
    try:
        print(json.dumps(bake(opts.data, opts.out, opts.car, opts.tune)))
    except (OSError, ValueError, struct.error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
