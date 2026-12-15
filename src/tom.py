# SPDX-License-Identifier: Apache-2.0
"""Jaguar M68000 producer and TOM local RAM image installation."""

import jag_gpu

GPU = "jaguar.tom_gpu"
M68K = "jaguar.cpu_m68000"
LOCAL = "jaguar.tom_local_ram_4k"


def emit(held=False):
    """D1 contains a tagged request. Append three traffic bits to D0.

    Holding changes the TOM mask only. Keep the 68000 handshake identical,
    including on pause and reset. A stalled or stale reply remains visible
    to the upstream transport timeout. D2 and D3 are scratch.
    """
    def pair(longword):
        return longword >> 16, longword & 65535

    request = pair(jag_gpu.EXCHANGE)
    control = pair(jag_gpu.CTRL)
    words = [
        0x7400, 0x1401, 0xE09A,         # MOVEQ #0,D2 / MOVE.B D1,D2 / ROR.L #8,D2
        0x23C2, *request,                # MOVE.L D2,(exchange).L
        0x23FC, 7, 7, *pair(0xF0210C),  # G_END, big-endian in either half
        0x23FC, *pair(jag_gpu.RAM), *pair(0xF02110),  # fresh G_PC
        0x23FC, 0, 1, *control,          # set GPUGO
        0x2439, *control, 0x0802, 0, 0x66F4,  # poll bit 0 until GPU self-stop
    ]
    poll = len(words)
    words.extend((
        0x2439, *request, 0x4842,        # MOVE.L exchange,D2 / SWAP D2
        0x1602, 0xB303, 0x0203, 0xC0,   # MOVE.B D2,D3 / EOR.B D1,D3 / ANDI.B
    ))
    words.append(0x6600 | ((2 * (poll - len(words) - 1)) & 255))
    words.extend((0x0202, 7, 0xE74A, 0x8002))  # ANDI.B #7,D2 / LSL.W #3,D2 / OR.B D2,D0
    return words


def install(maps, emit, hold, urban=False):
    for cpu, target, base, size in (
            (GPU, LOCAL, jag_gpu.RAM, 4096),
            (M68K, LOCAL, jag_gpu.RAM, 4096),
            (M68K, GPU, 0xF02100, 32)):
        route = maps[cpu, target]
        if (route["base"] != base or route["size"] != size or route["target_offset"]
                or not route["read"] or not route["write"] or route["exec"] != (cpu == GPU)
                or not {2, 4}.issubset(route["allowed_widths"])):
            raise ValueError(f"unexpected TOM route {cpu} -> {target}")
    emit("avoidance.bin", jag_gpu.assemble(hold == "avoidance", urban, hold == "skyline_cut"), LOCAL,
         cpu_id=GPU, entry_pc=jag_gpu.RAM)
