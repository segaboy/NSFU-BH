"""Bake the chosen car's physical parameters into a private guest header.

Adapted for NSFU-BH from Michael Malura's re-nfsu, Apache-2.0. See NOTICE.
Changed to validate a bounded BUN, apply selected upgrade paths, precompute
fixed-point wheel force and shift tables, and leave the live lookup to ARM.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import tempfile

if __package__:
    from .chassis import compile_chassis, defines
    from .convert import chunks, unpack, require
else:
    from chassis import compile_chassis, defines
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


def compile_record(record, tune=0):
    """physics/car_info.cpp parse_record and upgraded, then vehicle.cpp shift scan."""
    require(len(record) == 0xc90 and tune in range(4), "bad record or tuning level")
    p = memoryview(record)[0x110:]

    def val(index):
        value = struct.unpack_from("<f", p, index)[0]
        require(math.isfinite(value), f"invalid float at CarPhysicsInfo+{index:#x}")
        return value

    def engine(offset):
        value = val(0x1f0 + offset)
        if tune:
            for base in (0x360, 0x420):  # engine and ECU
                value += val(base + tune * 0x40 + offset)
        return value

    mass = val(0x110) * (val((tune + 0x2a) * 16) if tune else 1)
    steering = val(0x270)
    trans = 0x2a0 + tune * 0x40 if tune else 0x1b0
    split = val(trans + 0x10)
    radius = (1 - split)*val(0x20) + split*val(0x80)
    final = (1 - split)*val(trans + 8) + split*val(trans + 12)
    ratios = [val(trans + 0x28 + 4*i) for i in range(6)]
    if tune:
        count = ratios.index(0) if 0 in ratios else 6
    else:
        count = struct.unpack_from("<i", p, 0x1c8)[0]
    require(1 <= count <= 6 and all(0.1 < r <= 10 for r in ratios[:count]), "invalid gear ratios")
    require(0.1 < mass < 20 and 0.1 < radius < 1.5 and 0 <= split <= 1 and
            0.1 < final < 10 and 0.1 <= steering <= 3, "invalid driveline")
    idle, redline, maximum = (engine(i) for i in (0, 4, 8))
    require(100 <= idle < redline <= maximum < 30000 and redline - idle >= 1000,
            "invalid engine rpm range")
    torque = [engine(16 + 4*i) + val((0x4f0 + 0x30*tune if tune else 0x224) + 4*i) for i in range(9)]
    require(all(0 <= x <= 10 for x in torque) and any(torque), "invalid torque")
    drag = val(0x260) / mass
    require(0 <= drag <= .005, "invalid drag")
    # This quick race includes one nitrous kit even at stock power.
    nitro = val((0x66 + max(tune, 1))*16 + 12)
    require(0 <= nitro <= 5, "invalid nitrous strength")
    ratios = ratios[:count]
    spin = [ratio * final / radius * 9.5493 for ratio in ratios]
    require(all(1 <= x <= 1024 for x in spin), "rpm conversion overflow")

    def curve(rpm):
        return uniform(torque, (rpm - idle)/(maximum - idle))

    shifts = []
    for i in range(count-1):
        step = ratios[i+1] / ratios[i]
        rpm = (idle + redline) * .5
        while rpm < redline and curve(rpm) >= curve(rpm*step) * step:
            rpm += 50
        if rpm >= redline:
            rpm = redline - 100
        shifts.append(round(rpm * 3.6 / spin[i]))
    require(all(a < b for a, b in zip([0] + shifts, shifts)), "invalid upshift sequence")

    # Use the same wheel force per unit mass as compute_performance_class.
    power = [ratio * final / (radius * mass) for ratio in ratios]
    require(max(power) * max(max(torque), nitro) <= 128, "wheel force overflow")
    values = dict(GEARS=count, IDLE=round(idle), REDLINE=round(redline),
                  RPM_SCALE=round(2**24/(maximum-idle)),
                  NITRO_SCALE=round(2**24/(redline-idle)),
                  STEER_Q8=round(256*steering), DRAG_Q20=round(drag * 2**20))
    lines = ["/* Private generated data. Rebuild from the owner's game. */"]
    lines.extend(f"#define NSFU_{name} {value}" for name, value in values.items())

    def table(name, numbers):
        row = ",".join(str(round(x)) for x in numbers)
        lines.append(f"static const int drive_{name}[] = {{{row}}};")

    table("shift_kmh", shifts + [1024])
    table("spin_q5", [32*x for x in spin])
    table("force_q8", [pwr*x*256 for pwr in power for x in torque])
    table("nitro_q8", [pwr*nitro*256 for pwr in power])
    lines.extend(defines(compile_chassis(record, tune)))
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
