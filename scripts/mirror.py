# SPDX-License-Identifier: Apache-2.0
"""Verify a v14 through v22 RX7 / 1001 package in five headless replays.

Use the stock tune and a fresh private output directory. Captures contain game
data. The check never opens the player's battery save or the live window.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

if __package__:
    from . import nsfu_machine as machine
    from .causal import FIELDS, command, mirror_counters, read, save, segment_hashes, ta_counters
    from .roster import V14_HASH, V15_HASH, V16_HASH, V17_HASH, V18_HASH, V19_HASH, V20_HASH, V21_HASH, V22_HASH, require
else:
    import nsfu_machine as machine
    from causal import FIELDS, command, mirror_counters, read, save, segment_hashes, ta_counters
    from roster import V14_HASH, V15_HASH, V16_HASH, V17_HASH, V18_HASH, V19_HASH, V20_HASH, V21_HASH, V22_HASH, require


W, H, X, Y = 128, 28, 192, 68
CITY_Y = 48
CITY_INSET = (12, 9, 8, 7, 7, 7, 7, 7, 8, 8, 8, 8, 9, 9,
              9, 9, 10, 10, 10, 10, 11, 11, 11, 12, 12, 13, 14, 17)
LOCKS = {V14_HASH: "idea0002-full-v14.lock.json", V15_HASH: "idea0002-full-v15.lock.json",
         V16_HASH: "idea0002-full-v16.lock.json", V17_HASH: machine.LOCK,
         V18_HASH: machine.BOARD18 + ".lock.json", V19_HASH: machine.BOARD19 + ".lock.json",
         V20_HASH: machine.BOARD20 + ".lock.json", V21_HASH: machine.BOARD21 + ".lock.json",
         V22_HASH: machine.BOARD22 + ".lock.json"}
BANKS = ("sega32x.fb_dram_0_128k", "sega32x.fb_dram_1_128k")
VDP = "sega32x.vdp_315_5781"
EVENTS = {"accelerate": [(100, 1), (3100, 129), (5000, 1)],
          "idle": [(100, 0)], "pause": [(100, 1), (6400, 64), (6700, 0)]}
# Replay file stem, guest microseconds, expected race phase.
CASES = {"run": ("accelerate", 8_220_000, 2), "next": ("accelerate", 8_253_334, 2),
         "idle": ("idle", 8_220_000, 2), "countdown": ("accelerate", 2_220_000, 1),
         "paused": ("pause", 8_220_000, 3)}


def layout(pkg):
    key = read(pkg / "processors.json")["board_lock_sha256"]
    require(key in LOCKS, "mirror capture requires v14 through v22")
    city = key in (V15_HASH, V16_HASH, V17_HASH, V18_HASH, V19_HASH, V20_HASH, V21_HASH, V22_HASH) and not read(pkg / "diagnostics/course.manifest.json")["fixture"]
    return key, CITY_Y if city else Y


def window(name, key, top):
    source, stop, phase = CASES[name]
    # The game starts drawing at 100 ms and publishes every 33.333 ms.
    # A TA frame can take over 20 ms. Sample 30 ms into this same slot,
    # after the HUD and publication, before the next simulation request.
    if key in (V16_HASH,V17_HASH,V18_HASH,V19_HASH,V20_HASH,V21_HASH,V22_HASH) and top == CITY_Y:
        stop += 10_000
    return source, stop, phase


def capture(pkg, out, name):
    key, top = layout(pkg)
    source, stop, _ = window(name, key, top)
    args = [pkg / machine.CLI, "--machine", "custom", "--board", machine.board_file(pkg, LOCKS[key]),
            *machine.strict_args(LOCKS[key].removesuffix(".lock.json")),
            "--images", "nsfu.images.json", "--input", out / (source + ".json"), "--ticks", "1000000000",
            "--until-us", str(stop), "--timeout-ms", "160000", "--coalesce-polls",
            "--evidence", out / name, "--video-fps", "1", "--extended-audio"]

    def inspect(bank, offset, length):
        args.extend(["--inspect-bank", f"{bank}:{offset}:{length}"])

    inspect("3do.dram_2m", 0x180000, 488 if (pkg/"diagnostics/metro.json").is_file() else 424 if (pkg / "fleet.pvr").is_file() else 288)
    # Each inspection has a 4096-byte limit. Include the line table and all
    # tapped color words in both pages, plus PS1 pixels behind the keyed corners.
    for bank in BANKS:
        end = 2 * (256 + 320 * (H - 1) + W)
        for offset in range(0, end, 4096):
            inspect(bank, offset, min(4096, end - offset))
    for y in range(H):
        inspect("ps1.vram_1m", (top + 2*y) * 2048 + 2 * (X - 2), 2048 + 4 * (W + 2))
    command(args, pkg)


def c5(x):
    return (x << 3) | (x >> 2)


def c6(x):
    return (x << 2) | (x >> 4)


def rgb555(word):
    return bytes((c5(word & 31), c5((word >> 5) & 31), c5((word >> 10) & 31)))


def underlying(ps1, pvr):
    if ps1:
        green = (ps1 >> 5) & 31
        return bytes((c5(ps1 & 31), c6((green << 1) | (green >> 4)), c5((ps1 >> 10) & 31)))
    return bytes((c5(pvr >> 11), c6((pvr >> 5) & 63), c5(pvr & 31)))


def decode_page(parts):
    data = b"".join(piece for _, piece in sorted(parts.items()))
    pointers = unpack_from("<28H", data)
    require(pointers == tuple(256 + 320*i for i in range(H)), "malformed mirror line table")
    samples = [unpack_from("<128H", data, 2*ptr) for ptr in pointers]
    require(len({p for row in samples for p in row}) >= 5, "unpopulated mirror")
    return samples


def pixels(frame, pages, fs, ps1, panorama, origin, top=Y, skyline=None):
    """Check every output pixel and two columns on each side independently."""
    covered = keyed = margin = different = 0
    for y in range(H*2):
        for x in range(-2, W*2 + 2):
            index = 3 * ((top + y) * 640 + X + x)
            rgb = frame[index:index+3]
            sample = pages[fs][y//2][x//2] if pages and 0 <= x < W*2 else 0
            if pages and top == CITY_Y:
                edge = CITY_INSET[y // 2] * 2
                require(bool(sample & 32767) == (edge <= x < W*2 - edge),
                        "incorrect tapered city mirror silhouette")
            if sample & 32767:
                require(sample & 32768, "direct color lacks through flag")
                expected = rgb555(sample)
                covered += 1
                other = pages[fs ^ 1][y//2][x//2]
                different += bool(other and sample != other)
            else:
                offset = 2048 * (y % 2) + 2 * (x + 2)
                address = origin + (top + y)*2048 + (X + x)*2
                pixel=unpack_from("<H",ps1[y//2],offset)[0]
                if not pixel and skyline:
                    sky,scroll=skyline
                    j=(top+y+scroll["y"])&255
                    i=(X+x+scroll["x"])&1023
                    word=unpack_from("<H",sky,2*(j*1024+i))[0]
                    if word & 32768:
                        pixel=word
                expected=underlying(pixel,unpack_from("<H",panorama,address)[0])
                if 0 <= x < W*2:
                    keyed += 1
                else:
                    margin += 1
            require(rgb == expected, f"RGB mismatch at {x+X},{y+top}: expected {expected.hex()}, got {rgb.hex()}")
    if pages:
        expected_keyed = sum(CITY_INSET)*8 if top == CITY_Y else 160
        require(covered == W*H*4 - expected_keyed and keyed == expected_keyed,
                "incorrect mirror coverage or cut corners")
    else:
        require(keyed == W*H*4, "overlay visible when disabled")
    return dict(checked_rgb=covered, checked_keyed=keyed, checked_margin=margin, active_vs_inactive=different)


def rear_samples(ram, program):
    """Project vehicle lamps and roof strips from guest telemetry and the resident route."""
    distance, lateral = unpack_from("<ii", ram, 20)
    sector, = unpack_from("<i", ram, 120)
    road, count = unpack_from("<II", ram, 128)
    require(24 <= count <= 4096 and road + count*8 <= len(program), "unmapped rear road")
    offsets = [0]
    heading = 0
    for n in range(1, 16):
        bend, = unpack_from("<h", program, road + 8*((sector-n) % count))
        heading = min(960, max(-960, heading+min(220, max(-220, bend))))
        offsets.append(offsets[-1] + 2*heading)
    paints = (0x69aaf9, 0x91dc39, 0xff7d26, 0x858897)
    if len(ram)>=488:
        paints+=(0x9b4361,0x43a59e)
    cars = []
    for car, paint in enumerate(paints):
        # The scene published for this 30 Hz frame.
        d, lane = unpack_from("<ii", ram, (392 if len(ram)>=488 else 360)+car*16)
        gap = distance - d
        if len(ram)>=488:
            gap=(gap+count*1024)%(count*2048)-count*1024
        if not 256 <= gap <= 120*256:
            continue
        idx, fract = divmod(gap, 2048)
        off = offsets[idx]
        if fract:
            off += (offsets[idx+1]-off) * fract // 2048
        inv = 65536 // (gap//256 + 3)
        size = min(10, max(1, 64*inv//65536))
        bottom = min(25, max(12, 10+100*inv//65536))
        center = 64+(off+lane-lateral)*size//256
        cars.append((gap, -car, center, bottom, size, paint))

    # Check front to back. Occluded or clipped samples are deliberately
    # excluded. A bright pair can lose a single lamp on a close pass.
    covered, lights, roofs = set(), set(), {}
    for _, neg_car, x, y, size, paint in sorted(cars):
        if x < -size or x >= W+size:
            continue
        for row in range(size+2):
            yy = y-row
            edge = CITY_INSET[yy]+2
            taper = max(0, row-(size+1)//2)
            width = max(1, size-(taper+1)//2)
            for xx in range(max(edge, x-width-1), min(W-edge, x+width+2)):
                pt = (xx, yy)
                if pt in covered:
                    continue
                covered.add(pt)
                if row == 1+size//4 and size-size//2 <= abs(xx-x) <= size:
                    lights.add(pt)
                if row == size+1 and abs(xx-x) <= width:
                    rgb = 0x8000 | (paint>>19) | ((paint>>6)&992) | ((paint<<7)&31744)
                    roofs[pt] = (-neg_car, rgb)
    return lights, roofs


def observe(pkg, out, name):
    key, top = layout(pkg)
    folder = out / name
    m = read(folder / "run_manifest.json")
    source, stop, phase = window(name, key, top)
    require(m["lock_sha256"] == key and m["status"] == "guest_time_limit"
            and m["requested_stop_us"] == stop, f"{name} did not reach the requested boundary")
    pending = sum(t * 1000 > stop for t, _ in EVENTS[source])
    require(m["input_sha256"] == sha256((out / (source + ".json")).read_bytes()).hexdigest()
            and m["input_accounting"]["pending"] == pending, "input mismatch")
    require(not m["trace"]["dropped"] and not m["video"]["dropped_frames"], f"{name} dropped evidence")
    images = read(pkg / "nsfu.images.json")["images"]
    require([(p["target_id"], p.get("offset", 0), p["sha256"]) for p in images] ==
            [(p["target_id"], p["offset"], p["sha256"]) for p in m["guest_image_segments"]],
            "capture and package have different guest images")
    require(sum(row["instructions"] > 0 for row in m["masters"].values()) == 39
            and m["devices"]["ps1.gte_cop2"]["commands"] > 0, "missing processor")
    raw = (folder / "frame.ppm").read_bytes()
    require(sha256(raw).hexdigest() == m["video"]["frame_ppm_sha256"], "corrupt PPM")
    fmt, size, depth, frame = raw.split(b"\n", 3)
    require(fmt == b"P6" and size == b"640 480" and depth == b"255" and len(frame) == 640*480*3,
            "unexpected native picture format")
    banks = {}
    for inspection in m["inspections"]:
        buf = banks.setdefault(inspection["bank_id"], {})
        buf[inspection["offset"]] = bytes.fromhex(inspection["bytes"])
    ram = banks["3do.dram_2m"][0x180000]
    state = dict(zip(FIELDS, unpack_from("<32i", ram), strict=True))
    require(state["phase"] == phase and not state["late_frames"] and not state["fault"]
            and state["request"] == state["reply"] == state["frame"] == m["video"]["published_frames"],
            f"{name} incomplete frame or unexpected state {state}")
    vdp = m["devices"][VDP]
    require(vdp["mode"] == (2 if phase == 2 else 0), f"{name} unexpected display mode")
    pages = []
    if phase == 2:
        mirror_counters(m)
        pages = [decode_page(banks[bank]) for bank in BANKS]
    elif name == "countdown":
        require(not vdp["frames"] and not vdp["pixels_read"], "countdown read a framebuffer")
    else:
        require(0 < vdp["frames"] < state["frame"], "no active frames before pause")

    ps1 = [row for _, row in sorted(banks["ps1.vram_1m"].items())]
    panorama = (pkg / "night.rgb565").read_bytes()
    bank = "dreamcast.vram_8m"
    segments = segment_hashes(m)
    require(sha256(panorama).hexdigest() == segments.get((bank, 0)), "stale panorama")
    if key in (V16_HASH,V17_HASH,V18_HASH,V19_HASH,V20_HASH,V21_HASH,V22_HASH) and top == CITY_Y:
        # The same physical bank now contains a mesh and a writable render target.
        if phase == 2:
            ta_counters(m, pkg)
    else:
        require(not m["memory_banks"][bank]["writes"], "unexpected panorama writes")
    origin = m["devices"]["dreamcast.pvr2_clx2"]["fb_r_sof1"]
    skyline=None
    if key in (V17_HASH, V18_HASH, V19_HASH, V20_HASH, V21_HASH, V22_HASH) and (pkg/"sky.vdp2").is_file():
        sky=(pkg/"sky.vdp2").read_bytes()
        require(sha256(sky).hexdigest()==segments.get(("saturn.vdp2_vram_512k",0)), "stale skyline")
        skyline=sky,m["devices"]["saturn.vdp2"]
    result = pixels(frame, pages, vdp["fs"], ps1, panorama, origin, top, skyline)
    traffic, = unpack_from("<i", ram, 152)
    lamps = []
    gap = state["distance"] - state["opponent_distance"]
    if pages:
        bright = 0x8000 | 31 | (31 << 5) | (30 << 10)
        lamps = [[x, y] for y, row in enumerate(pages[vdp["fs"]]) for x, p in enumerate(row) if p == bright]
        if (pkg / "fleet.pvr").is_file():
            expected, roofs = rear_samples(ram, (pkg / "race.arm").read_bytes())
            require(expected == {tuple(xy) for xy in lamps}, "mismatched rear vehicle lamps")
            for (x,y), (_,color) in roofs.items():
                require(pages[vdp["fs"]][y][x] == color, f"incorrect vehicle paint at {x},{y}")
            visible = sorted({car for car, _ in roofs.values()})
            if name == "idle":
                require(not lamps and not visible, "reflected a vehicle that was ahead")
            else:
                require(lamps and visible, "no visible pursuit in rear-view check")
            result.update(visible_roofs=visible, roof_samples=len(roofs))
        else:
            require(traffic > state["distance"], "traffic must stay ahead for this isolated rival probe")
            if name == "idle":
                require(gap < 0 and not lamps, "reflected a vehicle that was ahead")
            else:
                require(256 <= gap <= 120*256 and len(lamps) == 2, "missing pair of rival headlamps")
    result.update(vdp=vdp, publication=state["frame"], distance_q8=state["distance"],
                  rival_q8=state["opponent_distance"], controls=state["keys"], traffic_q8=traffic,
                  rival_headlights=lamps, frame=m["video"]["frame_ppm_sha256"])
    print(name, "frame", state["frame"], "bank", vdp["fs"], "display pixels", result["checked_rgb"])
    return pages, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--analyze", action="store_true", help="recheck captures from the same build")
    opts = parser.parse_args()
    pkg, out = opts.package.resolve(), opts.out.resolve()
    roster = read(pkg / "processors.json")
    key, _ = layout(pkg)
    require(roster["counts"]["packaged"] == 39, "expected a complete mirror package")
    if not opts.analyze:
        out.mkdir(parents=True)
        for kind, events in EVENTS.items():
            save(out / (kind + ".json"), dict(schema_version="boothush.input_replay.v1",
                 events=[dict(time_ns=t*1000000, device_id="board.play_controls", pin="buttons", value=mask)
                         for t, mask in events]))
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda name: capture(pkg, out, name), CASES))
    frames, results = {}, {}
    for name in CASES:
        frames[name], results[name] = observe(pkg, out, name)
    a, b, idle = (results[k] for k in ("run", "next", "idle"))
    require(a["publication"] + 1 == b["publication"] and a["publication"] == idle["publication"],
            "unmatched replay stops")
    require(a["distance_q8"] > 0 and idle["distance_q8"] == 0 and a["controls"] == 1 and not idle["controls"],
            "unexpected guest input")
    fs = a["vdp"]["fs"]
    require(fs != b["vdp"]["fs"] and b["vdp"]["swaps"] == a["vdp"]["swaps"] + 1
            and b["vdp"]["frames"] == a["vdp"]["frames"] + 1, "no adjacent swap")
    require(frames["run"][fs] == frames["next"][fs], "scanned bank overwritten too early")
    require(frames["run"][fs] != frames["idle"][idle["vdp"]["fs"]], "rear image independent of player")
    require(frames["run"][fs] != frames["next"][fs ^ 1], "consecutive rear images identical")
    result = dict(schema_version="nsfu.mirror.v2", board=key,
                  host=sha256((pkg / machine.CLI).read_bytes()).hexdigest(), replays=results)
    report = out / "mirror-v2.json"
    if report.exists():
        require(read(report) == result, "captured result drifted")
    else:
        save(report, result)
    print("PASS: page flip, retained page, changing rear image, headlamps and disabled overlay")


if __name__ == "__main__":
    main()
