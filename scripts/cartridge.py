# SPDX-License-Identifier: Apache-2.0
"""Pack and boot a single private v19 race with BootHush's cartridge SDK."""
import argparse
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

if __package__:
    from . import nsfu_machine as machine
else:
    import nsfu_machine as machine


def require(valid, message):
    if not valid:
        raise ValueError(message)


def cartridge_sdk(root, exe, pins):
    # Load the selected SDK as a package. Its sibling cartridge.py must
    # resolve relative to that SDK, independently of this script's name.
    path = machine.sdk_path(root)
    require((path.parent / "cartridge.py").is_file(), "choose the cartridge-capable SDK")
    if os.name == "nt":
        library = Path(os.getenv("BOOTHUSH_BOARD_LIBRARY") or exe.parent / "boothush_board.dll")
        for file, key in ((exe, "cli_sha256"), (library, "board_library_sha256")):
            require(sha256(file.read_bytes()).hexdigest() == pins["windows_x64"][key],
                    f"expected the pinned v19 build for {file.name}")
    spec = importlib.util.spec_from_file_location(
        "_nsfu_cartridge_sdk", path, submodule_search_locations=[str(path.parent)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.BootHush(exe)


def check_cart(sdk, archive, stage, game, pin):
    with sdk.open_cartridge(archive, check_design=True, scratch_parent=stage) as cart:
        require(cart.manifest.get("private_media") is True and cart.lock_sha256 == pin
                and all(cart.manifest[k] == game[k] for k in ("game_id", "title", "version")),
                "wrong cartridge identity or privacy flag")
        replay = cart.root / "tests/drive.json"
        evidence = stage / "capture"
        report = sdk.run(cart.board, cart.images, strict_full=True, replay=replay, evidence=evidence,
                         ticks=36_000_000, until_us=450_000, timeout_ms=15_000,
                         inspect=[("3do.dram_2m", 0x180000, 74 * 4)])
        require(report["status"] == "guest_time_limit" and report["lock_sha256"] == pin
                and not report["trace"]["dropped"], "incomplete cartridge run")
        state = struct.unpack("<74i", bytes.fromhex(report["inspections"][0]["bytes"]))
        frames = state[24]
        require(report["input_sha256"] == sha256(replay.read_bytes()).hexdigest()
                and state[1] == 1 and state[4] == 1 and not state[23] and not state[22],
                "expected a clean countdown and throttle input")
        video = report["video"]
        ppm = (evidence / "frame.ppm").read_bytes()
        require(frames == video["published_frames"] and frames > 0
                and video["source"] == "dreamcast.pvr2_clx2"
                and ppm.startswith(b"P6\n640 480\n255\n")
                and sha256(ppm).hexdigest() == video["frame_ppm_sha256"],
                "missing 640x480 Dreamcast output")
        mix = report["audio"]["mix"]
        require(mix["nonzero_samples"] > 0 and not report["audio"]["truncated"],
                "missing cartridge audio")
        return dict(sha256=cart.sha256, lock_sha256=pin, private_media=True, guest_ms=450,
                    frames=frames, frame_sha256=video["frame_ppm_sha256"], samples=mix["samples"])


def pack(package, destination, sdk_root, executable, build):
    game = machine.read(machine.ROOT / "game.json")
    pins = machine.read(machine.ROOT / "project.lock.json")
    pin = machine.PINS[machine.BOARD19]
    require(game["game_id"] == pins["game_id"] and pins["board_id"] == machine.BOARD19
            and pins["board_lock_sha256"] == pin, "unexpected game or board pin")
    package = package.resolve(strict=True)
    require(not destination.is_symlink() and not destination.exists(), "choose a fresh output path")
    destination = destination.resolve()
    require(destination.suffix.lower() == ".bhc" and not destination.is_relative_to(package)
            and any(p.name == game["game_id"] and p.parent.name == "Builds" for p in destination.parents)
            and not any((p / ".git").exists() for p in destination.parents),
            "write outside the package and Git under Builds/" + game["game_id"])
    lock = machine.BOARD19 + ".lock.json"
    machine.lock_data(package / lock, machine.BOARD19)
    design = machine.board_file(package, lock)
    sdk = cartridge_sdk(sdk_root.resolve(strict=True), executable.resolve(strict=True), pins)
    extras = {"game/assets/dashboard.json": package / "dashboard.json",
              "tests/drive.json": package / "drive.json",
              "licenses/LICENSE": machine.ROOT / "LICENSE", "licenses/NOTICE": machine.ROOT / "NOTICE"}
    for route in ("drift.json", "knockout.json"):
        if (package / route).is_file():
            extras["tests/"+route] = package / route
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage = Path(tmp)
        archive = stage / destination.name
        sdk.pack_cartridge(archive, design, package / "nsfu.images.json", game_id=game["game_id"],
                           title=game["title"], version=game["version"], build=build,
                           private_media=True, expected_lock_sha256=pin, extras=extras)
        proof = check_cart(sdk, archive, stage, game, pin)
        # Both operations refuse to replace a concurrent build.
        if os.name == "nt":
            archive.rename(destination)
        else:
            os.link(archive, destination)
    return dict(proof, path=str(destination), version=game["version"], build=build)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--sdk", type=Path, default=machine.default_root())
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--build", type=int, default=1)
    args = parser.parse_args()
    try:
        print(json.dumps(pack(args.package, args.destination, args.sdk, args.exe, args.build), indent=2))
    except (ValueError, OSError, RuntimeError, subprocess.TimeoutExpired, struct.error) as exc:
        parser.exit(1, f"Cartridge check failed | {exc}\n")
