"""Audit backend registration and wiring independently of guest activity."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

if __package__:
    from .nsfu_machine import board_dir, default_root
    from .roster import load_boards, require, unique
else:
    from nsfu_machine import board_dir, default_root
    from roster import load_boards, require, unique


ROOT = Path(__file__).resolve().parents[1]
GROUPS = ("Backend missing", "Registered without a known path",
          "Device-local storage bindings", "Explicit route or address map")


def local_banks(source):
    # These connections are made without individual lock routes. Do not infer
    # access just because the catalog lists a required companion.
    cart = (source / "board_cartridges.h").read_text(encoding="utf-8")
    stores = cart.split("static constexpr Backing stores[] = {", 1)[-1].split("};", 1)[0]
    links = {bank: owner for owner, bank in re.findall(r'\{"([\w.]+)",\s*"([\w.]+)"', stores)}
    runner = (source / "custom_board.cpp").read_text(encoding="utf-8")
    vdp = re.search(r'vdp\.reset\(banks\["([^"]+)"\].*?banks\["([^"]+)"\]', runner)
    require(vdp and links, "review VDP and cartridge bindings for this BootHush revision")
    links.update({bank: "genesis.vdp_315_5313" for bank in vdp.groups()})
    return links


def audit(bh, board_id):
    boards = board_dir(bh, board_id)
    lock, cpus, _ = load_boards(boards, board_id)
    ledger = json.loads((boards / (board_id + ".ledger.json")).read_bytes())
    parts = unique(lock["instances"])
    registered = {i["instance_id"] for i in ledger["rows"] if i["evidence_status"] == "registered"}
    require(registered == {name for name, i in parts.items() if i["backend_kind"] != "unimplemented"},
            "unexpected ledger registration statuses")
    links = local_banks(bh / "src")
    require(set(links) | set(links.values()) <= registered, "unregistered storage binding")
    routes, windows, neighbors = defaultdict(list), defaultdict(list), defaultdict(set)
    for name, part in parts.items():
        for peer in part.get("requires", []):
            neighbors[name].add(peer)
            neighbors[peer].add(name)
    for rows, fields, dest in [(lock["address_maps"], ("master_id", "target_id"), windows),
                               (lock["routes"], ("from_id", "to_id"), routes)]:
        for row in rows:
            endpoints = {row[field] for field in fields}
            if "via_id" in row:
                endpoints.add(row["via_id"])
            require(endpoints <= parts.keys(), "route or window references an unknown instance")
            for name in endpoints:
                dest[name].append(row)
    groups = [[] for _ in GROUPS]
    for name, part in sorted(parts.items()):
        wired = bool(routes[name] or windows[name])
        if name not in registered:
            idx = 0
        elif wired:
            idx = 3
        elif name in links:
            idx = 2
        else:
            idx = 1
        if routes[name]:
            example = "`" + routes[name][0]["route_id"] + "`"
        elif windows[name]:
            w = windows[name][0]
            example = f"`{w['master_id']}` at `0x{w['base']:08x}`"
        elif name in links:
            example = "`" + links[name] + "`"
        else:
            example = ", ".join(f"`{p}`" for p in sorted(neighbors[name])) or "None listed"
        groups[idx].append(f"| `{name}` | {part['role']} | `{part['backend_kind']}` | "
                           f"{len(routes[name])} | {len(windows[name])} | {example} |")
    mapped = {m["master_id"] for m in lock["address_maps"] if m["exec"]} & cpus.keys()
    abi = lock["guest_abi"]
    display = lock["output_contracts"]["play_display"]
    overlay = display.get("sega32x_overlay")
    video = []
    if overlay:
        video = [
            f"The ARM60 and ST018 share two {abi['sega32x_fb_size'] // 1024} KiB 32X framebuffer banks at "
            f"`0x{abi['sega32x_fb0_base']:08x}` and `0x{abi['sega32x_fb1_base']:08x}`. "
            f"The control window at `0x{abi['sega32x_vdp_base']:08x}` accepts 16-bit transfers. "
            f"The VDP selects a bank at frame publication and reads a {overlay['width']}×{overlay['height']} "
            f"direct-color window through its line table. The custom bridge applies the color key, priority and "
            f"{overlay['scale']}× scaling for the {display['width']}×{display['height']} PVR2 output.", "",
        ]
    sprites = display.get("saturn_vdp1_overlay")
    if sprites:
        video.extend([
            f"The same processors share the 512 KiB Saturn VDP1 command and texture bank at "
            f"`0x{abi['saturn_vdp1_vram_base']:08x}` and 1 MiB of low work RAM at "
            f"`0x{abi['saturn_low_base']:08x}`. The VDP1 registers at "
            f"`0x{abi['saturn_vdp1_base']:08x}` take 16-bit writes. The sprite engine renders into "
            f"two internal {sprites['width']}x{sprites['height']} buffers and sends the front buffer "
            f"to PVR2 at {sprites['scale']}x scale.", "",
        ])
    if display.get("pvr2_ta_overlay"):
        video.extend([
            f"Both ARM chips can reach the existing 8 MiB Dreamcast VRAM through a 32-bit aperture at "
            f"`0x{abi['pvr2_vram_base']:08x}` and submit commands to the PowerVR2 tile accelerator at "
            f"`0x{abi['pvr2_fifo_base']:08x}`. Board registers in the existing "
            f"`0x{abi['pvr2_base']:08x}` window can also start list DMA from VRAM. The renderer writes "
            "a keyed RGB565 layer between the PS1 scene and Saturn sprites.", "",
        ])
    if "aica_channels" in abi:
        ports = ", ".join(f"the {name} with registers at `0x{abi['aica_bases'][cpu]['registers']:08x}` and samples at "
                          f"`0x{abi['aica_bases'][cpu]['memory']:08x}`" for name, cpu in
                          (("ARM7", "dreamcast.aica_arm7"), ("ARM60", "3do.cpu_arm60"), ("SH-4", "dreamcast.cpu_sh4")))
        video.extend([
            f"Three processors reach the {abi['aica_channels']} channels of the Dreamcast sound chip and its 2 MiB of sample memory: "
            f"{ports}. It mixes in stereo. The ARM60 also reads a gamepad's stick and triggers at "
            f"`0x{abi['arm60_play_axes']:08x}`.", "",
        ])
    if "ps1_mdec_base" in abi:
        video.extend([
            f"The R3000A reaches the motion decoder at `0x{abi['ps1_mdec_base']:08x}`, DMA channels 0 to 2 at "
            f"`0x{abi['ps1_dma_base']:08x}` and the PS1's GPU at `0x{abi['ps1_gpu_local_base']:08x}`. The decoder finishes "
            f"{abi['mdec_macroblocks_per_second']:,} color squares a second. The ARM60 sees the PS1's main memory at "
            f"`0x{abi['arm60_ps1_ram_base']:08x}`, and the motors of a gamepad at `0x{abi['arm60_play_motors']:08x}`.", "",
        ])
    command = "python -B scripts/board_gaps.py" + (f" --v{abi['version']}" if abi["version"] >= 18 else "")
    lines = [
        "# Full board wiring audit", "",
        f"Board `{board_id}` at `{lock['lock_sha256']}`.", "",
        f"**{len(parts)} instances** include board helpers, memory banks and chip subfunctions. "
        f"The ledger lists {len(registered)} instances with registered backends. {len(groups[0])} instances still need backends "
        f"and {len(groups[1])} registered instances lack a known data path. "
        "Each instance still needs separate evidence of useful, consumed work in the running game.", "",
        f"Of {len(cpus)} processor entries, {len(registered & cpus.keys())} have backends "
        f"and {len(mapped)} have executable windows. "
        "GTE shares the R3000A's COP2 instruction path. Its GPF vector multiply has no private program. "
        "The little-endian ARM60 replaces the donor CPU under the same ID and counts once.", "",
        "The Saturn and 32X secondaries each map the second 64 KiB of their own donor RAM. "
        "The last 256 bytes at physical offset `0x1ff00` are shared with the corresponding primary. "
        "The RSP has separate 4 KiB instruction and data banks. The VR4300 shares its data bank. "
        "The Jaguar GPU shares 4 KiB with the Jaguar 68000. Each producer controls its local worker "
        "through a register window. The other TOM functions and N64 graphics pipeline remain incomplete.", "",
        *video,
        f"The lock declares {len(lock['routes'])} routes and {len(lock['address_maps'])} address windows. "
        "Counts include endpoints and intermediate bridges. A dependency alone establishes no data flow. "
        "The local-storage group comes from `CartridgeBus::stores` and the Genesis VDP reset bindings. "
        + ("See the runtime participation report for actual traffic. " if abi["version"] >= 19 else
           "These bindings still need guest-side use. ") + "The last group shows one example per instance.", "",
        f"Regenerate with `{command}`. Add `--check` to test the checked-in table.", "",
        "## Display and auxiliary processor paths", "",
        "| Route | Producer | Destination | Protocol | Width (bits) |",
        "| --- | --- | --- | --- | ---: |",
    ]
    for route in lock["routes"]:
        if (route["route_id"].startswith(("route.v22.", "route.v21.", "route.v20.", "route.v19.", "route.v18.", "route.v17_", "route.v16_", "route.v15_", "route.v14_", "route.v13_", "route.v12_", "route.v11_", "route.v10_")) or
                route["protocol"] in {"arm60_shared_vram", "st018_vram", "arm60_publish", "mips_cop2"}):
            lines.append(f"| `{route['route_id']}` | `{route['from_id']}` | `{route['to_id']}` | "
                         f"`{route['protocol']}` | {route['width_bits']} |")
    for i, (title, rows) in enumerate(zip(GROUPS, groups)):
        label = "Required companions or dependents" if i < 2 else "Owner" if i == 2 else "Route or window"
        lines.extend(["", f"## {title} ({len(rows)})", "",
                      f"| Instance | Role | Backend | Routes | Windows | {label} |",
                      "| --- | --- | --- | ---: | ---: | --- |", *rows])
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--boothush", type=Path, default=default_root())
    versions = ap.add_mutually_exclusive_group()
    versions.add_argument("--v18", action="store_true")
    versions.add_argument("--v19", action="store_true")
    versions.add_argument("--v20", action="store_true")
    versions.add_argument("--v21", action="store_true")
    versions.add_argument("--v22", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    version = 22 if args.v22 else 21 if args.v21 else 20 if args.v20 else 19 if args.v19 else 18 if args.v18 else 17
    target = ROOT / "docs" / (f"board-v{version}.md" if version >= 18 else "board-gaps.md")
    content = audit(args.boothush, f"idea0002-full-v{version}")
    if args.check:
        require(target.read_text(encoding="utf-8") == content, "stale full-board audit")
    else:
        target.write_text(content, encoding="utf-8", newline="\n")
    print(target)


if __name__ == "__main__":
    main()
