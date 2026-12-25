"""Build a processor census from the locked board, before claiming any execution."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


ROLES = {"cpu", "sub_cpu", "audio_cpu"}
ARM, ST, BRIDGE = "3do.cpu_arm60", "snes.addon_st018", "genesis.cpu_m68000"
GTE = "ps1.gte_cop2"
V10_HASH = "19e550bd61975f976b59750e822ac9e2ff08c5bf6cbe1c2a3c5fb5935698c129"
V11_HASH = "2913bf3d2b8a95f7390cf92f6e307e3b470d4cf2a7ffca25ff7d882a58ca1a6b"
V12_HASH = "d92063f878f9091225a2ced97f51fbc2dfaeda1e054fb9c59bf8cb9ddb6aa361"
V13_HASH = "ddbf40404cd625cb835700bb5807f3c32aaa04a6bff65f0750e6cd8da6489337"
V14_HASH = "be0f7ca1f0cebaa348dd182d6eb95ff077a87efa6bbff42e7ffc734ebedf4dd3"
V15_HASH = "9c832de6bd705f9b07819cbb9d1bcb6582bc0522360e10eb9dbf7039d6f3de3b"
V17_HASH = "ccd62e0b46571c147eb3a003a2752845d5a98f9e26393ccba72623d0a9082c54"
V16_HASH = "e4c331b90c729fe0df6d220ce5d0ec81ac5168347cf38ec1e691a9796d531601"
V18_HASH = "3ffda29e6cf10cde6b824031c2abb7d08448b92483a528f7a4ecb7dfd695e8b2"
V19_HASH = "cede2a10eb89029444576d3810c07b36f9e513cb8bd707bdae4d1ea8fed1a7cc"
V20_HASH = "d57fa3e05e59c3c793f5e28130036bae27183f8d9fb21bc360ae2413d0e957b3"
V21_HASH = "ab7f217b2fad943873d32202bd4355d7640b356b879c5e22062555b732f71f42"
V22_HASH = "4b274cd683658d56634589592aac0e0f3cc742a952986799a9cfce6751e07b5b"
# custom_board.cpp starts these on image load without the optional cpu_id.
BOOT = {
    "genesis.boot_rom_128k": BRIDGE, "genesis.z80_sram_8k": "genesis.cpu_z80a",
    "atari2600.boot_rom_4k": "atari2600.cpu_6507", "nes.boot_rom_32k": "nes.cpu_2a03",
    "dreamcast.main_ram_16m": "dreamcast.cpu_sh4", "snes.aram_64k": "snes.cpu_spc700",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=False).encode("utf-8")).hexdigest()


def unique(rows):
    by_id = {x["instance_id"]: x for x in rows}
    require(len(rows) == len(by_id), "duplicate physical instance")
    return by_id


def load_boards(folder, board_id):
    require(re.fullmatch(r"idea0002-full-v[0-9]+", board_id), "expected a full IDEA-0002 board")
    lock, gen, selection, ledger = [
        json.loads((folder / f"{board_id}.{name}.json").read_bytes())
        for name in ("lock", "generated", "selection", "ledger")
    ]
    key = lock["lock_sha256"]
    require(digest({k: v for k, v in lock.items() if k != "lock_sha256"}) == key,
            "modified board lock")
    if board_id == "idea0002-full-v10":
        require(key == V10_HASH, "expected the complete historical v10 contract")
    if board_id == "idea0002-full-v11":
        require(key == V11_HASH, "expected the complete v11 contract")
    if board_id == "idea0002-full-v12":
        require(key == V12_HASH, "expected the complete v12 contract")
    if board_id == "idea0002-full-v13":
        require(key == V13_HASH, "expected the complete v13 contract")
    if board_id == "idea0002-full-v14":
        require(key == V14_HASH, "expected the complete v14 contract")
    if board_id == "idea0002-full-v15":
        require(key == V15_HASH, "expected the complete v15 contract")
    if board_id == "idea0002-full-v17":
        require(key == V17_HASH, "expected the complete v17 contract")
    if board_id == "idea0002-full-v18":
        require(key == V18_HASH, "expected the complete v18 contract")
    if board_id == "idea0002-full-v19":
        require(key == V19_HASH, "expected the complete v19 contract")
    if board_id == "idea0002-full-v20":
        require(key == V20_HASH, "expected the complete v20 contract")
    if board_id == "idea0002-full-v21":
        require(key == V21_HASH, "expected the complete v21 contract")
    if board_id == "idea0002-full-v22":
        require(key == V22_HASH, "expected the complete v22 contract")
    if board_id == "idea0002-full-v16":
        require(key == V16_HASH, "expected the complete v16 contract")
    require(all(doc["board_id"] == board_id for doc in (lock, gen, selection, ledger))
            and gen["board_lock_sha256"] == ledger["board_lock_sha256"] == key,
            "stale board revision")
    require(all(lock[k] == gen[k] for k in ("address_maps", "guest_abi", "boot_cpu")),
            "stale generated execution contract")
    catalog_path = selection["catalog_path"]
    require(Path(catalog_path).name == catalog_path, "invalid catalog path")
    catalog = json.loads((folder / catalog_path).read_bytes())
    require(digest(catalog) == lock["catalog_sha256"], "mismatched catalog")
    donor = unique([i for d in catalog["donors"] for i in d["instances"]])
    extra = unique(selection["extra_instances"])
    replacements = {}
    for name in selection["exclude_instances"]:
        require(name in donor and name in extra, f"lost donor instance {name}")
        replacements[name] = {k: [donor[name].get(k), v] for k, v in extra[name].items()
                              if k in donor[name] and v != donor[name][k]}
    instances = unique(lock["instances"])
    require(set(instances) == set(donor) | set(extra) | set(unique(selection["helpers"])),
            "selection omits a donor or helper")
    require(sorted(selection["exclude_instances"]) == sorted(lock["excluded_instances"])
            and all(instances[k] == v for k, v in extra.items()), "stale board replacement")
    registered = unique(ledger["rows"])
    require(instances.keys() == registered.keys() and len(instances) == ledger["total_expected_instances"],
            "missing or unexpected ledger instance")
    for name, part in instances.items():
        require(all(part[k] == registered[name][k] for k in ("backend_kind", "role")),
                f"stale ledger metadata for {name}")
    cpus = {k: v for k, v in instances.items() if v["role"] in ROLES or
            v["timing_model"] == "instruction_boundary"}
    implemented = {k for k, v in cpus.items() if v["backend_kind"] != "unimplemented"}
    # A COP2 instruction runs in the R3000A stream. The GTE itself has no PC.
    require(implemented - {GTE} == gen["toolchains"].keys(), "backend and toolchain coverage disagree")
    if GTE in implemented:
        require(cpus[GTE]["backend_kind"] == "ps1_gte" and cpus[GTE]["timing_model"] == "command_driven",
                "unexpected GTE execution model")
    for name, contract in gen["toolchains"].items():
        require(all(cpus[name].get(k, 0) == v for k, v in contract.items()),
                f"stale toolchain definition for {name}")
    return lock, cpus, replacements


def image_owner(image):
    target = image["target_id"]
    if image.get("data_only"):
        return None
    if target == "dreamcast.main_ram_16m" and "sh4_entry" not in image:
        return image.get("cpu_id")
    if target == "genesis.z80_sram_8k" and "entry_pc" not in image:
        return image.get("cpu_id")
    return image.get("cpu_id", BOOT.get(target))


def census(lock, cpus, replacements, manifest, labels):
    """Record build intent separately from runtime measurements."""
    require(manifest["board_lock_sha256"] == lock["lock_sha256"], "guest lock mismatch")
    programs = {}
    for im in manifest["images"]:
        name = image_owner(im)
        if name is None:
            continue
        require(name in cpus and name not in programs, f"unknown or duplicate guest CPU {name}")
        require(cpus[name]["backend_kind"] != "unimplemented", f"unavailable CPU {name}")
        require(any(m["master_id"] == name and m["exec"] and m["target_id"] == im["target_id"]
                    for m in lock["address_maps"]), f"no executable mapping for {name}")
        programs[name] = {k: im[k] for k in ("path", "target_id", "sha256")}
        programs[name]["offset"] = im.get("offset", 0)
    rows = []
    for name, chip in sorted(cpus.items()):
        implemented = chip["backend_kind"] != "unimplemented"
        row = {k: chip[k] for k in ("instance_id", "role", "clock_hz", "endianness", "bus_width_bits",
                                    "backend_kind", "parent_id", "is_subfunction", "timing_model")}
        row.update(model="command" if name == GTE else "autonomous",
                   implemented=implemented, program=programs.get(name),
                   job=labels.get(name, {}).get("role") if name in programs else None,
                   status="packaged" if name in programs else "unassigned" if implemented else "unsupported",
                   maps=[m for m in lock["address_maps"] if m["master_id"] == name])
        row["mapped"] = any(m["exec"] for m in row["maps"])
        if name == GTE and implemented:
            row["status"] = "COP2 via R3000A"
            if "ps1.cpu_r3000a" in programs:
                row["job"] = labels.get(GTE, {}).get("role")
        elif implemented and not row["mapped"]:
            row["status"] = "no executable mapping"
        rows.append(row)
    # Keep the entire remainder searchable. A programmable DSP in a donor
    # does not imply that its BootHush register model runs guest microcode.
    peripherals = [{k: chip.get(k) for k in ("instance_id", "role", "model", "backend_kind",
                                           "timing_model", "hardware_reference", "fidelity_notes")}
                   for chip in lock["instances"] if chip["instance_id"] not in cpus]
    counts = dict(instances=len(lock["instances"]), enumerated=len(rows),
                  implemented=sum(r["implemented"] for r in rows), mapped=sum(r["mapped"] for r in rows),
                  packaged=len(programs),
                  roles=dict(Counter(r["role"] for r in rows)),
                  executing=None, consumed=None, causally_verified=None)
    return dict(schema_version="nsfu.roster.v1", board_id=lock["board_id"],
                board_lock_sha256=lock["lock_sha256"], counts=counts, replacements=replacements,
                processors=rows, other_devices=peripherals)


def table(data):
    n = data["counts"]
    lines = ["# Processor inventory", "", f'Board `{data["board_id"]}` · `{data["board_lock_sha256"]}`', "",
             f'{n["instances"]} parts, {n["enumerated"]} processor entries, {n["implemented"]} '
             f'declared backends, {n["mapped"]} with executable maps and {n["packaged"]} processor images.',
             "", "Packaged means the guest image is present. Runtime proof requires a replay.",
             "", "| Instance | Role | Clock (Hz) | Backend | Status | Guest job |",
             "| --- | --- | ---: | --- | --- | --- |"]
    for row in data["processors"]:
        kind = row["role"] if row["model"] == "autonomous" else row["role"] + " (command)"
        lines.append(f'| `{row["instance_id"]}` | {kind} | {row["clock_hz"]:,} | '
                     f'{row["backend_kind"]} | {row["status"]} | {row["job"] or "—"} |')
    for key, fields in data["replacements"].items():
        change = ", ".join(f"{k} {a} → {b}" for k, (a, b) in fields.items() if k != "fidelity_notes")
        lines.extend(["", f"Selection replaces `{key}` once ({change})."])
    return "\n".join(lines) + "\n"


def write(board_dir, package_dir, *, board=None):
    """Write a fresh package census. Do not carry evidence between builds."""
    manifest = json.loads((package_dir / "nsfu.images.json").read_bytes())
    labels = json.loads((package_dir / "dashboard.json").read_bytes())
    if board is None:
        board = load_boards(board_dir, manifest["board_id"])
    report = census(*board, manifest, labels)
    for file, content in (("processors.json", json.dumps(report, indent=2) + "\n"),
                          ("processors.md", table(report))):
        with (package_dir / file).open("x", encoding="utf-8") as out:
            out.write(content)
    return report
