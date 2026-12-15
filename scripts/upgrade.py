# SPDX-License-Identifier: Apache-2.0
"""Repackage a trusted local v17 build with the current BootHush SDK."""
import argparse
from pathlib import Path
import shutil

import build
import garage
import nsfu_machine as machine
from roster import require


def migrate_garage(previous, out, index):
    require(index["board"] == machine.BOARD, "wrong garage ABI")
    target = out/"garage"
    target.mkdir()
    # Only use the allowlisted profile names and hash-addressed blobs checked
    # by audit(). Shared ../ entries already belong to the verified base.
    files = set(index["profiles"]) | {p for p in index["images"].values() if "/" not in p}
    for name in sorted(files):
        src = (previous/"garage"/name).resolve(strict=True)
        require(src.parent == previous/"garage", "non-local garage input")
        shutil.copyfile(src, target/name)
    menu = garage.picker(index["board"], index["cars"], index["tracks"], index["tunes"],
                         machine_file=True, records=(out/"diagnostics/records.json").is_file())
    (out/garage.MENU).write_bytes(menu)
    updated = dict(index, base_sha256=garage.digest((out/"nsfu.images.json").read_bytes()),
                   launcher_sha256=garage.digest(menu))
    (target/"index.json").write_bytes(garage.encoded(updated))
    garage.audit(out)


def upgrade(previous, out, root, override=None):
    previous = previous.resolve(strict=True)
    out = out.resolve()
    require(not out.is_relative_to(previous) and (not out.is_relative_to(build.ROOT)
            or out.is_relative_to(build.ROOT/"out")), "use a separate private output folder")
    require(not out.exists() and not out.with_name(out.name+"-shortcut").exists(),
            "package and shortcut must both be new")
    root = root.resolve(strict=True)
    exe = machine.executable(root, override)
    machine.lock_data(previous/machine.LOCK)
    machine.lock_data(root/"boards"/machine.LOCK)
    checks = machine.read(previous/"checksums.json")

    def checked(name):
        require(Path(name).name == name and name in checks, "unlisted package file")
        path = garage.local(previous, name)
        require(garage.digest(path.read_bytes()) == checks[name], f"modified {name}")
        return path

    manifest = machine.read(checked("nsfu.images.json"))
    require(manifest["board_id"] == machine.BOARD and manifest["board_lock_sha256"] == machine.PIN,
            "only v17 packages can be upgraded without recompiling the guest")
    names = {"drive.json", "idle.json", "gas.json", "dashboard.json"}
    for image in manifest["images"]:
        name = image["path"]
        require(checks.get(name) == image["sha256"] and Path(name).suffix in
                {".arm", ".bin", ".rsp", ".pvr", ".vram", ".vdp2", ".rgb565"},
                f"unexpected guest file {name}")
        names.add(name)
    inputs = {name: checked(name) for name in names}
    index = garage.audit(previous) if (previous/"garage").exists() else None
    out.mkdir(parents=True)
    (out/"diagnostics").mkdir()
    for name, src in inputs.items():
        shutil.copyfile(src, out/name)
    for path in (previous/"diagnostics").iterdir():
        if path.is_file() and path.suffix in (".h", ".json") and path.name != "platform.json":
            shutil.copyfile(garage.local(previous, "diagnostics/"+path.name), out/"diagnostics"/path.name)
    build.finish(root, exe, out, manifest, (out/"diagnostics/records.json").is_file())
    if index is not None:
        migrate_garage(previous, out, index)
        build.checksums(out)
    print("Guest data preserved. Saves remain in the original folder.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--boothush", type=Path, default=machine.default_root())
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    upgrade(args.package, args.out, args.boothush, args.exe)
