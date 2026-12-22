# SPDX-License-Identifier: Apache-2.0
"""Compare a packaged v17 through v20 machine and lock, optionally against an earlier package."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import wave

import nsfu_machine as machine


def probe(root, package, board, replay, evidence, board_id):
    sdk = machine.sdk(root, package / machine.CLI)
    # src/board.h extends the 74-word RaceBus with the six-car telemetry block.
    words = 164 if (package / "diagnostics/metro.json").is_file() else 74
    report = sdk.run(package / board, package / "nsfu.images.json", replay=replay,
                     strict_full=bool(machine.strict_args(board_id)), until_us=450_000, ticks=36_000_000, timeout_ms=15_000,
                     inspect=[("3do.dram_2m", 0x180000, words * 4)], evidence=evidence)

    def require(valid, message):
        if not valid:
            raise ValueError(f"{package / board} | {message}")

    require(report["status"] == "guest_time_limit" and not report["trace"]["dropped"],
            "incomplete guest run or trace")
    require(report["board_id"] == board_id and report["lock_sha256"] == machine.PINS[board_id],
            "unexpected board identity")
    require(report["input_sha256"] == sha256(replay.read_bytes()).hexdigest()
            and report["input_accounting"]["controls_reads"] > 0, "missing drive input")
    bus = bytes.fromhex(report["inspections"][0]["bytes"])
    require(len(bus) == words * 4, "incomplete RaceBus inspection")
    state = struct.unpack(f"<{words}i", bus)
    phase, request, reply, keys = state[1:5]
    fault, frames = state[23:25]
    require(phase == 1 and keys == 1 and not fault and request - reply in (0, 1),
            f"bad countdown state (phase {phase}, keys {keys}, fault {fault})")

    video = report["video"]
    require(frames > 0 and frames == video["published_frames"]
            and video["source"] == "dreamcast.pvr2_clx2", "missing Dreamcast publication")
    ppm = (evidence / "frame.ppm").read_bytes()
    header = b"P6\n640 480\n255\n"
    pixels = ppm[len(header):]
    require(ppm.startswith(header) and len(pixels) == 640 * 480 * 3
            and sha256(ppm).hexdigest() == video["frame_ppm_sha256"], "invalid 640x480 frame")

    if machine.strict_args(board_id):
        lock = machine.read(package / (board_id+".lock.json"))
        raster = [row["instance_id"] for row in lock["instances"] if row["backend_kind"].startswith("raster_")]
        require(len(raster) == 25, "missing raster devices")
        for device in raster:
            item = report["devices"][device]
            require(item["commands"] > 0 and item["result_reads"] == 8 * item["commands"],
                    "missing command or unconsumed results on " + device)
        # Each column in the 25-lamp row is one sample from a real guest read.
        strip = (464 * 640 + 220) * 3
        for i in range(25):
            offset = strip + i * 24
            require(pixels[offset:offset+3] != pixels[offset+9:offset+12], f"blank lamp {i}")

    if board_id in machine.AUX_BOARDS:
        devices = report["devices"]
        require(devices["board.display_compositor"]["frames"] == frames
                and devices["atari2600.riot_6532"]["io_reads"] >= frames
                and devices["atari2600.tia_co10444"]["scanlines_rendered"] >= 5 * frames
                and devices["genesis.vdp_315_5313"]["data_writes"] >= 4 * frames,
                "incomplete pedal lamp scanout")
        for bank in ("genesis.vram_64k", "genesis.cram_128b", "atari2600.addon_sara_ram_128b"):
            stats = report["memory_banks"].get(bank, {})
            require(stats.get("reads") and stats.get("writes"), "missing lamp traffic on " + bank)
        # drive.json holds throttle only. Sample the center of each of
        # the four lenses on both sides of the shift strip.
        for x, color in ((190, (36, 36, 72)), (422, (120, 216, 216))):
            for lens in range(4):
                offset = (464 * 640 + x + 8 * lens) * 3
                require(pixels[offset:offset+3] == bytes(color), f"bad pedal lamp at x={x + 8 * lens}")

    mix = report["audio"]["mix"]
    with wave.open(str(evidence / "mix.wav"), "rb") as sound:
        samples = sound.getnframes()
        pcm = sound.readframes(samples)
        require((sound.getnchannels(), sound.getsampwidth(), sound.getframerate()) == (1, 2, 44100)
                and samples == mix["samples"] > 0 and len(pcm) == 2 * samples
                and not report["audio"]["truncated"] and any(pcm), "invalid mixed PCM")
    return dict(lock_sha256=report["lock_sha256"], input_sha256=report["input_sha256"],
                state_sha256=sha256(bus).hexdigest(), phase=phase, keys=keys,
                frames=frames, rgb_sha256=sha256(pixels).hexdigest(),
                samples=samples, pcm_sha256=sha256(pcm).hexdigest())


def check(root, package, previous=None):
    replay = package / "drive.json"
    board_id = machine.read(package/"nsfu.images.json")["board_id"]
    lock = board_id+".lock.json"
    if board_id not in machine.PINS or machine.read(package / machine.MACHINE) != machine.descriptor(lock, board_id):
        raise ValueError("unexpected machine selector")
    machine.lock_data(package / lock, board_id)
    with tempfile.TemporaryDirectory(dir=package.resolve().parent) as tmp:
        evidence = Path(tmp)
        result = probe(root, package, machine.MACHINE, replay, evidence / "machine", board_id)
        checks = [("lock", package)]
        if previous:
            # Use the older package's runtime and guest with the exact same controls.
            checks.append(("previous", previous))
        for label, folder in checks:
            other = probe(root, folder, lock, replay, evidence / label, board_id)
            changed = [key for key in result if result[key] != other[key]]
            if changed:
                raise ValueError(f"{label} differs from {machine.MACHINE} in {', '.join(changed)}")
    return dict(result, matched=[label for label, _ in checks], guest_ms=450)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--boothush", type=Path, default=machine.default_root(),
                        help="BootHush source or SDK directory")
    parser.add_argument("--previous", type=Path, help="earlier package on the same board with its own runtime")
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.boothush, args.package, args.previous), indent=2))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, wave.Error) as exc:
        parser.exit(1, f"Machine check failed | {exc}\n")
