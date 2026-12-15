# SPDX-License-Identifier: Apache-2.0
"""Bind NSFU's existing v17 guest ABI to BootHush machine SDK v1."""
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shutil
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
    # Import from the chosen local release, independent of site-packages.
    spec = importlib.util.spec_from_file_location("boothush_sdk", sdk_path(root))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BootHush(exe)


def read(path):
    return json.loads(path.read_bytes())


def lock_data(path):
    lock = read(path)
    payload = {k: v for k, v in lock.items() if k != "lock_sha256"}
    if (lock.get("board_id") != BOARD or lock.get("lock_sha256") != PIN
            or roster.digest(payload) != PIN):
        raise ValueError("expected the pinned v17 lock and guest ABI")
    return lock


def contract(root, board):
    gen = root/"boards"/(board + ".generated.json")
    if board != BOARD or gen.is_file():
        return read(gen)
    # The binary SDK ships the complete lock without the generator's sidecars.
    lock = lock_data(root/"boards"/LOCK)
    return dict(lock, board_lock_sha256=PIN)


def descriptor(base):
    return dict(schema_version="boothush.machine.v1", hardware="all", base=base, base_sha256=PIN)


def board_file(package, fallback=None):
    package = package.resolve()
    machine = package/MACHINE
    if machine.is_file():
        if fallback and fallback != LOCK:
            raise ValueError("NSFU machine supplied for the wrong board revision")
        return machine
    if (package/"diagnostics"/"platform.json").exists():
        raise FileNotFoundError(machine)
    if fallback:
        return package/fallback
    locks = list(package.glob("*.lock.json"))
    if len(locks) != 1:
        raise ValueError("expected one legacy board lock")
    return locks[0]


def check_catalog(lock, catalog):
    parts = roster.unique(lock["instances"])
    live = roster.unique(catalog["instances"])
    if (catalog["lock_sha256"] != PIN or catalog["board_id"] != BOARD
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
    src = root/"boards"/LOCK
    lock = lock_data(src)
    if manifest["board_id"] != BOARD or manifest["board_lock_sha256"] != PIN:
        raise ValueError("wrong board for v17 firmware")
    template = read(ROOT/"boards"/MACHINE)
    if template != descriptor("../../boothush/boards/"+LOCK):
        raise ValueError("NSFU requires all hardware on the pinned v17 board")
    shutil.copy2(src, out/LOCK)
    shutil.copy2(exe, out/CLI)
    api = sdk(root, out/CLI)
    cpus = check_catalog(lock, api.catalog(out/LOCK))
    report = api.write_machine(out/MACHINE, out/LOCK, template["hardware"], base_sha256=PIN)
    summary = report["summary"]
    if (not summary["valid"] or report["lock_sha256"] != PIN
            or summary["counts"]["total_instances"] != len(lock["instances"])):
        raise ValueError("unexpected effective machine")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        resolved = Path(tmp)/LOCK
        api.resolve(out/MACHINE, resolved)
        if read(resolved) != lock:
            raise ValueError("machine resolution changed the guest contract")
    images = [dict(row, path=out/row["path"]) for row in manifest["images"]]
    path = out/"nsfu.images.json"
    bound = api.write_images(path, out/MACHINE, images, mix_q8=manifest.get("mix_q8"))
    if dict(bound, board_id=BOARD) != manifest:
        raise ValueError("SDK binding changed guest image descriptors")
    # Preserve board_id and the project's stable ordering for the profile index.
    path.write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    details = {k: summary[k] for k in ("counts", "boot_cpu", "supported_instance_ids",
                                      "unsupported_instance_ids", "full_board_runnable")}
    details.update(schema_version="nsfu.platform.v1", machine=MACHINE, lock_sha256=PIN,
                   machine_sha256=sha256((out/MACHINE).read_bytes()).hexdigest(),
                   sdk_sha256=sha256(sdk_path(root).read_bytes()).hexdigest(),
                   cli_sha256=sha256((out/CLI).read_bytes()).hexdigest())
    (out/"diagnostics"/"platform.json").write_text(json.dumps(details, indent=2)+"\n", encoding="utf-8")
    if (root/"boards"/(BOARD+".generated.json")).exists():
        return roster.load_boards(root/"boards", BOARD)
    # The SDK has no donor-replacement history. The live catalog above still
    # checks each processor and peripheral against the whole pinned lock.
    return lock, cpus, {}
