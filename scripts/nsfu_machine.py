# SPDX-License-Identifier: Apache-2.0
"""Bind NSFU's v17 through v22 guest ABIs to BootHush machine SDK v1."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

if __package__:
    from . import roster
else:
    import roster

ROOT = Path(__file__).resolve().parents[1]
BOARD = "idea0002-full-v17"
LOCK = BOARD + ".lock.json"
MACHINE = "nsfu.bhm"
CLI = "boothush.exe" if os.name == "nt" else "boothush"
PIN = roster.V17_HASH
BOARD18 = "idea0002-full-v18"
BOARD19 = "idea0002-full-v19"
BOARD20 = "idea0002-full-v20"
BOARD21 = "idea0002-full-v21"
BOARD22 = "idea0002-full-v22"
# V20 keeps every v19 device and window, and adds the media drive. V21 adds
# a sample player, stereo sound and a stick with triggers, and v22 a motion
# decoder, more buttons and motors.
AUX_BOARDS = (BOARD19, BOARD20, BOARD21, BOARD22)
PINS = {BOARD: PIN, BOARD18: roster.V18_HASH, BOARD19: roster.V19_HASH,
        BOARD20: roster.V20_HASH, BOARD21: roster.V21_HASH, BOARD22: roster.V22_HASH}
TEMPLATES = {BOARD: (MACHINE, "../../boothush/boards"),
             BOARD18: ("nsfu-v18.bhm", "../../boothush/boards/raster-v18"),
             BOARD19: ("nsfu-v19.bhm", "../../boothush/boards"),
             BOARD20: ("nsfu-v20.bhm", "../../boothush/boards"),
             BOARD21: ("nsfu-v21.bhm", "../../boothush/boards"),
             BOARD22: ("nsfu-v22.bhm", "../../boothush/boards")}


def strict_args(board):
    return ["--strict-full"] if board in (BOARD18, *AUX_BOARDS) else []


def aux_flags(abi):
    if abi["version"] < 19:
        return []
    if (abi.get("aux_base"), abi.get("history_base"), abi.get("history_stride")) != (
            0x18000000, 0x19000000, 4096):
        raise ValueError("unexpected auxiliary register layout")
    return ["-DNSFU_AUX19", *media_flags(abi)]


def media_flags(abi):
    if abi["version"] < 20:
        return []
    if (abi.get("media_base"), abi.get("media_sector_bytes")) != (0x1a000000, 2048):
        raise ValueError("unexpected media drive layout")
    return [f"-DNSFU_MEDIA_BASE=0x{abi['media_base']:08x}"]


def raster_flags(abi):
    if abi["version"] < 18:
        return []
    if abi.get("raster_base") != 0x12000000 or abi.get("raster_stride") != 256:
        raise ValueError("unexpected raster register layout")
    return [f"-DNSFU_RASTER_BASE=0x{abi['raster_base']:08x}"]


def default_root():
    return Path(os.environ.get("BOOTHUSH_ROOT") or os.environ.get("NSFU_BOOTHUSH")
                or ROOT.parent / "boothush")


def executable(root, override=None):
    if override or os.environ.get("NSFU_EXE"):
        return Path(override or os.environ["NSFU_EXE"]).resolve(strict=True)
    system, bundle = (("windows", "boothush-native-win64") if os.name == "nt"
                      else ("linux", "boothush-native-linux"))
    candidates = [root/"bin"/CLI, root/"out"/"package"/"bin"/CLI, root/"out"/bundle/"bin"/CLI,
                  root/"out"/system/CLI, root/"out"/"sdk"/"bin"/CLI, root/CLI]
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError(f"Pass --exe or a BootHush developer package with bin/{CLI}")


def sdk_path(root):
    for path in (root/"sdk"/"boothush.py", root/"share"/"boothush"/"boothush.py"):
        if path.is_file():
            return path
    raise FileNotFoundError(f"BootHush machine SDK missing from {root}")


def sdk(root, exe):
    # Import from the chosen local release, independent of site-packages. Load
    # it as a package so that its cartridge.py cannot resolve to ours. The
    # name depends on the path, which keeps two releases apart in one process.
    path = sdk_path(root).resolve()
    name = "_nsfu_boothush_sdk_" + sha256(str(path).encode()).hexdigest()[:16]
    module = sys.modules.get(name)
    if module is None:
        spec = importlib.util.spec_from_file_location(
            name, path, submodule_search_locations=[str(path.parent)])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[name]
            raise
    return module.BootHush(exe)


def read(path):
    return json.loads(path.read_bytes())


def lock_data(path, board=BOARD):
    lock = read(path)
    payload = {k: v for k, v in lock.items() if k != "lock_sha256"}
    if (board not in PINS or lock.get("board_id") != board or lock.get("lock_sha256") != PINS[board]
            or roster.digest(payload) != PINS[board]):
        raise ValueError(f"expected the pinned {board} lock and guest ABI")
    return lock


def board_dir(root, board):
    """BootHush has two boards named v18. The raster one has its own folder."""
    raster = root/"boards"/"raster-v18"
    return raster if board == BOARD18 and raster.is_dir() else root/"boards"


def contract(root, board):
    boards = board_dir(root, board)
    gen = boards/(board + ".generated.json")
    if board not in PINS or gen.is_file():
        return read(gen)
    # The binary SDK ships the complete lock without the generator's sidecars.
    lock = lock_data(boards/(board+".lock.json"), board)
    return dict(lock, board_lock_sha256=PINS[board])


def descriptor(base, board=BOARD):
    return dict(schema_version="boothush.machine.v1", hardware="all", base=base, base_sha256=PINS[board])


def board_file(package, fallback=None):
    package = package.resolve()
    machine = package/MACHINE
    if machine.is_file():
        if fallback:
            board = fallback.removesuffix(".lock.json")
            if board not in PINS or read(machine) != descriptor(fallback, board):
                raise ValueError("NSFU machine supplied for the wrong board revision")
        return machine
    if ((fallback and strict_args(fallback.removesuffix(".lock.json")))
            or (package/"diagnostics"/"platform.json").exists()):
        raise FileNotFoundError(machine)
    if fallback:
        return package/fallback
    locks = list(package.glob("*.lock.json"))
    if len(locks) != 1:
        raise ValueError("expected one legacy board lock")
    return locks[0]


def check_catalog(lock, catalog, board=BOARD):
    parts = roster.unique(lock["instances"])
    live = roster.unique(catalog["instances"])
    if (board not in PINS or catalog["lock_sha256"] != PINS[board] or catalog["board_id"] != board
            or parts.keys() != live.keys()):
        raise ValueError("runtime catalog does not match the pinned board")
    cpus = {}
    for name, part in parts.items():
        actual = live[name]
        processor = part["role"] in roster.ROLES or part["timing_model"] == "instruction_boundary"
        if (any(part[k] != actual[k] for k in ("role", "backend_kind", "timing_model"))
                or actual["programmable"] != (processor and name != roster.GTE)
                or actual["implemented"] != (part["backend_kind"] != "unimplemented")):
            raise ValueError(f"runtime catalog mismatch for {name}")
        if processor:
            cpus[name] = part
    return cpus


def stage(root, exe, out, manifest):
    """Resolve the actual portable machine before binding a single image."""
    board = manifest["board_id"]
    if board not in PINS or manifest["board_lock_sha256"] != PINS[board]:
        raise ValueError("wrong board for the selected firmware")
    pin = PINS[board]
    filename = board+".lock.json"
    boards = board_dir(root, board)
    src = boards/filename
    lock = lock_data(src, board)
    template_name, source = TEMPLATES[board]
    template = read(ROOT/"boards"/template_name)
    if template != descriptor(f"{source}/{filename}", board):
        raise ValueError(f"NSFU requires all hardware on the pinned {board} board")
    shutil.copy2(src, out/filename)
    shutil.copy2(exe, out/CLI)
    api = sdk(root, out/CLI)
    cpus = check_catalog(lock, api.catalog(out/filename), board)
    report = api.write_machine(out/MACHINE, out/filename, template["hardware"], base_sha256=pin)
    summary = report["summary"]
    if (not summary["valid"] or report["lock_sha256"] != pin
            or summary["counts"]["total_instances"] != len(lock["instances"])):
        raise ValueError("unexpected effective machine")
    if strict_args(board) and (not summary["full_board_runnable"] or summary["unsupported_instance_ids"]):
        raise ValueError(f"{board} requires a runtime with all device backends")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        resolved = Path(tmp)/filename
        api.resolve(out/MACHINE, resolved)
        if read(resolved) != lock:
            raise ValueError("machine resolution changed the guest contract")
    images = [dict(row, path=out/row["path"]) for row in manifest["images"]]
    path = out/"nsfu.images.json"
    drive = {}
    if "media" in manifest:
        drive["media"] = out/manifest["media"]["path"]
    if "save" in manifest:
        drive["save"] = tuple(manifest["save"][k] for k in ("target_id", "offset", "length"))
    bound = api.write_images(path, out/MACHINE, images, mix_q8=manifest.get("mix_q8"), **drive)
    if dict(bound, board_id=board) != manifest:
        raise ValueError("SDK binding changed guest image descriptors")
    # Preserve board_id and the project's stable ordering for the profile index.
    path.write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    details = {k: summary[k] for k in ("counts", "boot_cpu", "supported_instance_ids",
                                      "unsupported_instance_ids", "full_board_runnable")}
    details.update(schema_version="nsfu.platform.v1", machine=MACHINE, lock_sha256=pin,
                   machine_sha256=sha256((out/MACHINE).read_bytes()).hexdigest(),
                   sdk_sha256=sha256(sdk_path(root).read_bytes()).hexdigest(),
                   cli_sha256=sha256((out/CLI).read_bytes()).hexdigest())
    (out/"diagnostics"/"platform.json").write_text(json.dumps(details, indent=2)+"\n", encoding="utf-8")
    if (boards/(board+".generated.json")).exists():
        return roster.load_boards(boards, board)
    # The SDK has no donor-replacement history. The live catalog above still
    # checks each processor and peripheral against the whole pinned lock.
    return lock, cpus, {}
