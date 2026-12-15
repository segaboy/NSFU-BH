# SPDX-License-Identifier: Apache-2.0
"""Original scalar RSP traffic-closing job and its VR4300 producer."""

from struct import pack

CPU = "n64.cpu_vr4300"
RSP = "n64.rsp"
IMEM = "n64.rsp_imem_4k"
DMEM = "n64.rsp_dmem_4k"


def emit(held=False):
    """VR4300 t2 tagged request, t4 distance lamp plus closing intensity.

    A freeze command already leaves the full prior t4 result in place.
    The new reply always replaces its upper bits. Hold is enforced in IMEM.
    """
    return [
        0x3C0D0400,  # LUI t5,0x0400
        0xA1AA0F00,  # SB t2,0xf00(t5)   DMEM request
        0x3C0E0404,  # LUI t6,0x0404
        0x240B0005,  # ADDIU t3,zero,5   clear HALT and BROKE
        0xA1CB0013,  # SB t3,0x13(t6)    SP_STATUS low byte
        0x91CB0013,  # wait: LBU t3,0x13(t6)
        0x314F00C0,  # ANDI t7,t2,192
        0x316B0001,  # ANDI t3,t3,1      HALT
        0x1160FFFC,  # BEQ t3,zero,wait
        0x318C0007,  # ANDI t4,t4,7
        0x91AB0F01,  # LBU t3,0xf01(t5)  DMEM reply
        0,
        0x316E00C0,  # ANDI t6,t3,192
        0x15CFFFFF,  # BNE t6,t7,self    let the ARM deadline diagnose a stale tag
        0,
        0x316B0038,  # ANDI t3,t3,56
        0x018B6025,  # OR t4,t4,t3
    ]


def image(held=False):
    """DMEM +0xf00 holds request, tagged reply, raw intensity and prior gap.

    The gap is biased by one and quantized at 2 m. Retrigger on each step
    toward traffic. Decay on equal samples and clear on reset or separation.
    A paused race (63) holds both the previous gap and the envelope.
    """
    words = [
        0x90010F00,  # LBU r1,0xf00(zero)
        0x90020F02,  # LBU r2,0xf02(zero)  intensity
        0x90030F03,  # LBU r3,0xf03(zero)  prior gap
        0x3024003F,  # ANDI r4,r1,63
        0x2405003F,  # ADDIU r5,zero,63
        0x1085000E,  # BEQ r4,r5,reply
        0x302100C0,  # ANDI r1,r1,192      phase
        0xA0040F03,  # SB r4,0xf03(zero)   retain next gap
        0x00023021,  # ADDU r6,zero,r2     previous intensity
        0x10800009,  # BEQ r4,zero,save
        0x24020000,  # ADDIU r2,zero,0
        0x0083282B,  # SLTU r5,r4,r3       closing
        0x14A00006,  # BNE r5,zero,save
        0x24020007,  # ADDIU r2,zero,7
        0x14830004,  # BNE r4,r3,save      opening
        0x24020000,  # ADDIU r2,zero,0
        0x10C00002,  # BEQ r6,zero,save
        0,
        0x24C2FFFF,  # ADDIU r2,r6,-1      decay
        0xA0020F02,  # save: SB r2,0xf02(zero)
        0x30450000 | (0 if held else 7),  # reply: ANDI r5,r2,mask
        0x000528C0,  # SLL r5,r5,3
        0x00250825,  # OR r1,r1,r5
        0xA0010F01,  # SB r1,0xf01(zero)
        0x0000000D,  # BREAK              halt until next release
        0x08000000,  # J 0
        0,
    ]
    return pack(">" + "I" * len(words), *words)


def install(maps, emit, hold):
    for owner, target, base, size, width in (
        (CPU, DMEM, 0x04000000, 4096, 1),
        (CPU, RSP, 0x04040010, 4, 1),
        (RSP, IMEM, 0, 4096, 4),
        (RSP, DMEM, 0x1000, 4096, 1),
    ):
        m = maps[owner, target]
        if (m["base"] != base or m["size"] != size or m.get("target_offset", 0)
                or width not in m["allowed_widths"] or not m["read"]
                or m["exec"] != (target == IMEM) or m["write"] != (target != IMEM)):
            raise ValueError(f"unexpected N64 RSP route {owner} -> {target}")
    emit("closing.rsp", image(hold == "closing"), IMEM, cpu_id=RSP, entry_pc=0)
