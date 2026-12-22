# SPDX-License-Identifier: Apache-2.0
"""Assemble NSFU-BH drivetrain, race and audio firmware on board v10 onward.

These byte builders run at build time. All sensor evaluation and register
writes happen on the board. See docs/workers.md for the wire protocol.
"""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from struct import pack


@dataclass(frozen=True)
class Job:
    name: str
    cpu: str
    bank: str
    link: str
    system: str
    model: str
    role: str
    reset: int = 0
    sound: str = ""


JOBS = (
    Job("gear", "nes.cpu_2a03", "nes.ram_2k", "nes", "NES", "2A03", "Auto shift", 1),
    Job("rpm", "colecovision.cpu_z80a", "colecovision.ram_1k", "coleco", "ColecoVision", "Z80A", "Rev response"),
    Job("boost", "atari5200.cpu_6502c", "atari5200.ram_16k", "5200", "Atari 5200", "6502C", "Nitrous tank", 30),
    Job("shake", "atari7800.cpu_6502c", "atari7800.sram_4k", "7800", "Atari 7800", "6502C", "Impact decay"),
    Job("rival", "sms.cpu_z80a", "sms.ram_8k", "sms", "Master Sys.", "Z80A", "Rival pursuit"),
    Job("lights", "gameboy.cpu_lr35902", "gameboy.wram_8k", "gb", "Game Boy", "LR35902", "Brake lamps"),
    Job("skid", "gamegear.cpu_z80a", "gamegear.ram_8k", "gg", "Game Gear", "Z80A", "Tire slip"),
    Job("engine", "genesis.cpu_z80a", "genesis.z80_sram_8k", "z80", "Genesis", "Z80A", "Exhaust", sound="genesis.psg_sn76489"),
    Job("tires", "ngpc.cpu_z80a", "ngpc.z80_ram_4k", "ngpc_z80a", "NGP Color", "Z80A", "Tire noise", sound="ngpc.t6w28_psg"),
    Job("impact", "neogeo.cpu_z80a", "neogeo.z80_ram_2k", "neogeo_z80a", "Neo Geo", "Z80A", "Crash impact", sound="neogeo.fm_ym2610"),
    Job("flame", "gbc.cpu_cgb", "gbc.wram_32k", "gbc", "GB Color", "CGB", "Boost flame"),
    Job("warning", "n64.cpu_vr4300", "n64.rdram_4m", "n64", "N64", "VR4300", "Traffic range"),
    Job("turn", "ps1.cpu_r3000a", "ps1.main_ram_2m", "ps1", "PS1", "R3000A", "Rival cornering"),
    Job("gate", "saturn.cpu_sh2_master", "saturn.work_ram_high_1m", "saturn", "Saturn", "SH-2 M", "Gate proximity"),
    Job("shift", "sega32x.cpu_sh2_master", "sega32x.sdram_256k", "32x", "32X", "SH-2 M", "Shift lamps"),
    Job("slip", "snes.cpu_5a22", "snes.wram_128k", "snes5a22", "SNES", "5A22", "Draft strength"),
)
HOLD = ("bridge",) + tuple(j.name for j in JOBS)
TWINS = {"gate": "gate_pulse", "shift": "urgency"}
EXTRA_HOLD = (*TWINS.values(), "gte")
VECTOR_HOLD = ("closing", "avoidance")
RAM = "genesis.work_ram_64k"
BRIDGE = "genesis.cpu_m68000"
AUDIO_INPUTS = (1, 6, 3)
RESULT, INPUT, CLOCK = 0xD0, 0xD1, 0xD2
SHIFT_TABLE = 0x5CF0  # MMC5 memory on the NES bus. src/front.h writes it.


def dashboard(crew=False, twins=False, vector=False):
    def probe(offset):
        return f"{RAM}:0x{0x700 + offset:x}:1"
    labels = {
        BRIDGE: dict(system="Genesis", name="68000", role="Drive and sound", monitor=probe(23),
                     request=probe(0), reply=probe(1), depends="3DO sensors"),
        RAM: dict(system="Genesis", name="Work RAM"),
        "genesis.boot_rom_128k": dict(system="Genesis", name="Bridge ROM"),
        "nes.boot_rom_32k": dict(system="NES", name="Shift ROM"),
    }
    for slot, job in enumerate(JOBS):
        labels[job.cpu] = dict(
            system=job.system, name=job.model, role=job.role,
            monitor=f"{job.bank}:0x{0x200 if vector and job.link == 'n64' else RESULT:x}:1",
            request=probe(48 + slot), reply=probe(64 + slot),
            depends=JOBS[AUDIO_INPUTS[slot - 7]].role if job.sound else "68000")
        labels[job.bank] = dict(system=job.system, name=job.model + " RAM")
        if twins and job.name in TWINS:
            labels[job.cpu.replace("_master", "_slave")] = dict(
                system=job.system, name="SH-2 S", depends=job.model,
                role="Gate pulse" if job.name == "gate" else "Shift urgency",
                request=job.bank + ":0x1ff00:1", reply=job.bank + ":0x1ff01:1",
                monitor=job.bank + ":0x1ff02:1")
    if twins:
        labels["ps1.gte_cop2"] = dict(system="PS1", name="GTE",
                                      role="Corner light", depends="R3000A")
    if crew:
        import crew as road
        labels.update(road.dashboard())
    if vector:
        for cpu, bank, system, name, role, depends in (
            ("n64.rsp", "n64.rsp_dmem_4k", "N64", "RSP", "Closing flash", "VR4300"),
            ("jaguar.tom_gpu", "jaguar.tom_local_ram_4k", "Jaguar", "TOM GPU", "Traffic line", "68000"),
        ):
            labels[cpu] = dict(system=system, name=name, role=role, depends=depends,
                               request=bank + ":0xf00:1", reply=bank + ":0xf01:1",
                               monitor=bank + ":0xf02:1", tag_mask=192)
            labels[bank] = dict(system=system, name=name + " RAM")
        labels["n64.rsp_imem_4k"] = dict(system="N64", name="RSP IMEM")
    return labels


class ByteCode:
    """A short relative branch has the same layout on the three 8-bit cores."""
    def __init__(self):
        self.data = bytearray()
        self.labels = {}
        self.edges = []

    def put(self, *values):
        self.data.extend(values)

    def at(self, name):
        if name in self.labels:
            raise ValueError(f"duplicate {name}")
        self.labels[name] = len(self.data)

    def rel(self, op, destination):
        self.put(op, 0)
        self.edges.append((len(self.data), destination))

    def finish(self):
        for pc, label in self.edges:
            self.data[pc-1:pc] = pack("b", self.labels[label] - pc)
        if len(self.data) > RESULT:
            raise ValueError("code overwrote state")
        return bytes(self.data)


def _mos(job, port, hold, shifts):
    """6502. A holds the command, X the result, bit 7:6 the phase.

    Without shifts, the gearbox compares with the five bytes at SHIFT_TABLE.
    """
    a = ByteCode()
    addr = pack("<H", port)
    a.put(0xA2, job.reset, 0x86, RESULT)            # LDX / STX
    a.at("wait")
    a.put(0xAD, *addr, 0xC5, INPUT)                  # LDA port / CMP last
    a.rel(0xF0, "wait")
    a.put(0x85, INPUT, 0x29, 0 if hold else 63)
    a.rel(0xF0, "reset")
    a.put(0xC9, 63)
    a.rel(0xF0, "post")                             # freeze while paused
    if job.name == "gear":
        a.put(0xA2, 1)
        compares = ([(0xC9, 1 + threshold // 6) for threshold in shifts] if shifts is not None else
                    [(0xCD, *pack("<H", SHIFT_TABLE + i)) for i in range(5)])
        for compare in compares:
            a.put(*compare)
            a.rel(0x90, "post")                     # BCC
            a.put(0xE8)                             # INX
        a.rel(0xD0, "post")
    elif job.name == "slip":
        # A 0..30 metre gap builds a draft. Moving outside sheds one level.
        a.put(0xC9, 32)
        a.rel(0xB0, "drain")
        a.put(0xE0, 7)
        a.rel(0xB0, "post")
        a.put(0xE8)
        a.rel(0xD0, "post")
    elif job.name == "boost":
        a.put(0xC9, 2)
        a.rel(0xF0, "drain")
        a.put(0xE6, CLOCK, 0xA5, CLOCK, 0x29, 7)    # INC / LDA / AND
        a.rel(0xD0, "post")
        a.put(0xE0, 30)                             # CPX
        a.rel(0xB0, "post")
        a.put(0xE8)
        a.rel(0xD0, "post")
    else:
        a.put(0xC9, 2)
        a.rel(0xD0, "drain")
        a.put(0xA2, 7)
        a.rel(0xD0, "post")
    a.at("drain")
    a.put(0xE0, 0)
    a.rel(0xF0, "post")
    a.put(0xCA)                                     # DEX
    a.rel(0x10, "post")
    a.at("reset")
    a.put(0xA9, 0, 0x85, CLOCK, 0xA2, job.reset)
    a.at("post")
    a.put(0x86, RESULT, 0xA5, INPUT, 0x29, 192, 0x05, RESULT, 0x8D, *addr)
    a.rel(0xD0, "wait")                             # valid phase is nonzero
    image = a.finish()
    if job.name == "gear":
        return image.ljust(32762, b"\xff") + pack("<HHH", 0x8000, 0x8000, 0x8000)
    return image


def _voice(role, v, start_cues=False):
    """Register curves for independent engine, skidding and crash voices."""
    if role == "impact":
        if start_cues and 8 <= v <= 12:
            # A4 and E5 over a quiet A3, with a longer release at launch.
            hz = 440 if v < 10 else 660
            level = (92, 32, 112, 62, 24)[v-8]
            return [(0, hz & 255), (2, level), (3, 128),
                    (8, 220), (10, level // 4), (11, 128), (1, hz >> 8)]
        v = min(7, v)
        # Two detuned descending partials on the board's diagnostic YM2610.
        curve = [(0, 45 + v*11), (2, v*32), (3, 128),
                 (8, 86 + v*18), (10, v*21), (11, 129)]
        return curve + [(1, 0)] if start_cues else curve
    if role == "tires":
        if start_cues and 8 <= v <= 12:
            # A brief noise attack, softer than full tire slip.
            return [(0, 0xE4), (0, (0xFC, 0xFF, 0xFB, 0xFE, 0xFF)[v-8])]
        v = min(7, v)
        return [(0, 0xE4), (0, 0xFF - v)]
    values = []
    for i, pitch in enumerate((111 + 3*v, 116 + 3*v, 222 + 6*v)):
        div = round(3579545 / (32 * pitch))
        attenuation = (4, 8, 10)[i] + (2 if v < 13 else 0) if v else 15
        values.extend([(0, 128 | i << 5 | (div & 15)), (0, div >> 4),
                       (0, 144 | i << 5 | attenuation)])
    return values


def _zilog(job, port, hold, device=0, *, start_cues=False):
    """BC retains the tagged request and current value between polls."""
    a = ByteCode()
    gb = job.link in ("gb", "gbc")
    read, write = (0xFA, 0xEA) if gb else (0x3A, 0x32)
    ram = 0xC0 if gb else 0
    addr = pack("<H", port)
    a.put(0x01, 0, 0, 0x16, 0)                      # LD BC,0 / LD D,0
    a.at("wait")
    a.put(read, *addr, 0xB8)
    a.rel(0x28, "wait")
    a.put(0x47, write, INPUT, ram, 0xE6, 0 if hold else 63)
    tables = []
    if job.sound:
        # One aligned page per register. L chooses the current sound level.
        rows = [_voice(job.name, v, start_cues) for v in range(64)]
        a.put(0x4F, 0x6F, 0x26, 1)                  # LD C,A / LD L,A / LD H,1
        for column in zip(*rows, strict=True):
            tables.append(bytes(value for _, value in column))
            a.put(0x7E, write, *pack("<H", device + column[0][0]), 0x24)
    else:
        a.rel(0x28, "clear")
        a.put(0xFE, 63)
        a.rel(0x28, "post")
        if job.name == "rpm":
            # Integrate toward the target at most four tach units per step.
            a.put(0x5F, 0x16, 4)                   # LD E,A / LD D,4
            a.at("slew")
            a.put(0x7B, 0xB9)                      # LD A,E / CP C
            a.rel(0x28, "post")
            a.rel(0x38, "down")
            a.put(0x0C)
            a.rel(0x18, "count")
            a.at("down")
            a.put(0x0D)
            a.at("count")
            a.put(0x15)
            a.rel(0x20, "slew")
            a.rel(0x18, "post")
        elif job.name in ("lights", "flame"):
            a.put(0xFE, 2)
            a.rel(0x20, "less")
            a.put(0x0E, 5 if job.name == "lights" else 7)
            a.rel(0x18, "post")
        elif job.name == "rival":
            # Adjust pursuit after each four measurements of the lead.
            a.put(0x14, 0x7A, 0xE6, 3)
            a.rel(0x20, "post")
            a.put(0x78, 0xE6, 2)
            a.rel(0x28, "less")
            a.put(0x79, 0xFE, 3)
            a.rel(0x30, "post")
            a.put(0x0C)
            a.rel(0x18, "post")
        elif job.name == "skid":
            # Heavy braking locks at 64 km/h, a steering-only slide at 112.
            a.put(0xFE, 36)
            a.rel(0x30, "slide")
            a.put(0xFE, 32)
            a.rel(0x30, "less")
            a.put(0xFE, 23)
            a.rel(0x38, "less")
            a.at("slide")
            a.put(0x79, 0xFE, 7)
            a.rel(0x30, "post")
            a.put(0x0C)
            a.rel(0x18, "post")
        a.at("less")
        a.put(0x79, 0xB7)
        a.rel(0x28, "post")
        a.put(0x0D)
        a.rel(0x18, "post")
        a.at("clear")
        a.put(0x0E, 0, 0x16, 0)
    a.at("post")
    a.put(0x79, write, RESULT, ram, 0x78, 0xE6, 192, 0xB1, write, *addr)
    a.rel(0x18, "wait")
    image = a.finish()
    for i, table in enumerate(tables, 1):
        image = image.ljust(i * 256, bytes(1)) + table
    return image

def _mips(job, port, hold, gte=False, hold_gte=False, vector=False, hold_rsp=False, urban=False):
    """R3000A and VR4300. No stack or shared instruction memory."""
    big = job.link == "n64"
    result = 0x200 if big and vector else RESULT
    # t0 port, t1 last request, t2 packet, t3 input, t4 result, t5/t6 temp.
    words = [0x3c080000 | (port >> 16), 0x35080000 | (port & 65535), 0x24090000]
    wait = len(words)
    words += [0x0000000c] * (20 if big else 8)  # board SYSCALL standby
    words += [0x910a0000, 0]                    # LBU t2,0(t0) / load delay
    words += [0x11490000 | ((wait-len(words)-1) & 65535),
              0x314b0000 | (0 if hold and (big or not gte) else 63)]  # BEQ t2,t1,wait / ANDI
    words += [0x01404821, 0xa00a0000 | (result+1), 0x240d003f]
    geometry = None
    if urban and big:
        # Do not disturb the VR4300 range latch on an RSP geometry request.
        words += [0x2D4D00C0]  # SLTIU t5,t2,192
        geometry = len(words)
        words += [0x11A00000, 0x240D003F]  # BEQ t5,zero,post / ADDIU t5,zero,63
    frozen = len(words)
    words += [0x116d0000, 0]                   # BEQ t3,t5,post
    reset = len(words)
    words += [0x11600000, 0x240c0000]          # clear in delay slot
    words += [0x256bffff]                      # remove wire bias
    if big:
        # Five warning levels at 16 m intervals.
        words += [0x000b68c2, 0x240e0005, 0x01cd6023]  # SRL t5,t3,3 / 5 - t5
        words += [0x05810002, 0, 0x240c0000]          # BGEZ t4,post / clamp
    else:
        if gte:
            from gte import emit_gpf
            words += emit_gpf(hold_gte)
        # Quadratic corner penalty. Saturate at 15 km/h.
        words += [0x016b0019, 0x00006012, 0x000c6102]  # MULTU, MFLO, SRL 4
        words += [0x2d8d0010, 0x15a00002, 0, 0x240c000f]
        if gte:
            words += [0x000f6025 if hold else 0x018f6025]  # OR t4,t4,t7
    for pos in (frozen, reset):
        words[pos] |= len(words) - pos - 1
    if geometry is not None:
        words[geometry] |= len(words) - geometry - 1
    if big and vector:
        import rsp
        words += rsp.emit(hold_rsp)
    words += [0xa00c0000 | result, 0x314a00c0, 0x014c5025]
    words += [0x10000000 | ((wait-len(words)-1) & 65535),
              0xa10a0000]                    # SB t2,0(t0) in branch delay
    if len(words)*4 > result:
        raise ValueError("MIPS image overlaps state")
    return pack((">" if big else "<") + "I"*len(words), *words)


def _sh2(job, base, port, hold, exchange=None):
    """SH-2, big endian. R1 port, R2 local records, R4 packet, R6 value."""
    code = [0xd12f, 0xd230, 0xe400, 0xe600]   # literals at c0, c4
    literals = pack(">II", port, base+RESULT)
    if exchange is not None:
        code.append(0xd32f)                     # MOV.L @(c8,PC),R3
        literals += pack(">I", exchange)
    wait = len(code)
    code += [0x001b] * 8                      # SLEEP in the custom ABI
    code += [0x6010, 0x3040]                  # MOV.B @R1,R0 / CMP/EQ R4,R0
    code += [0x8900 | ((wait-len(code)-2) & 255)]
    code += [0x6403, 0x8021, 0xc900 | (0 if hold else 63), 0x883f]
    frozen = len(code)
    code += [0x8900, 0xe600, 0x8800, 0x8900]
    if job.name == "gate":
        # Saturating countdown over the final 192 metres (4 m wire units).
        code += [0x70ff, 0x4009, 0x4001, 0xe606, 0x3608]   # 6 - ((cmd - 1) >> 3)
        code += [0x4615, 0x8900, 0xe600]                    # CMP/PL / BT / clamp
    else:
        code += [0x4009, 0x4001, 0x6603]       # SHLR2 / SHLR / MOV R0,R6
    for pos in (frozen, frozen + 3):
        code[pos] |= len(code) - pos - 2
    code += [0x2260]                           # record R6 locally
    if exchange is not None:
        # Send the original packet to the secondary, retain R6 across pause.
        code += [0x2340, 0x001b, 0x8431, 0x3040, 0x8bfb]  # poll ACK
        code += [0x8432, 0x4008, 0x4000, 0x6563, 0x250b]  # R5 = (reply<<3) | R6
        code += [0x6043, 0xc9c0, 0x205b]
    else:
        code += [0x6043, 0xc9c0, 0x206b]       # merge phase
    code += [0xa000 | ((wait-len(code)-2) & 4095), 0x2100]  # BRA / MOV.B R0,@R1
    if len(code)*2 > 0xc0:
        raise ValueError("SH-2 image overlaps literals")
    return pack(">" + "H"*len(code), *code).ljust(0xc0, bytes(1)) + literals


def _secondary(job, exchange, held):
    """SH-2 secondary. R1 exchange page, R4 packet, R6 level, R7 previous RPM."""
    code = [0xd12f, 0xe400, 0xe600, 0xe700]
    labels = {}
    edges = []
    def branch(op, destination):
        edges.append((len(code), destination))
        code.append(op)
        if op == 0xa000:
            code.append(0x0009)               # BRA delay slot
    labels["wait"] = len(code)
    code += [0x001b, 0x6010, 0x3040]          # SLEEP / MOV.B @R1,R0 / CMP/EQ R4,R0
    branch(0x8900, "wait")
    code += [0x6403, 0xc900 if held else 0xc93f, 0x883f]
    branch(0x8900, "post")                    # pause
    code += [0x8800]
    branch(0x8900, "clear")
    if job.name == "gate":
        # Advance twice as quickly in the last 64 m. Blank beyond 192 m.
        code += [0xe531, 0x3052]              # CMP/HS R5,R0
        branch(0x8900, "clear")
        code += [0x7601, 0xe511, 0x3052]
        branch(0x8900, "mask")
        code += [0x7601]
        labels["mask"] = len(code)
        code += [0x6063, 0xc907, 0x6603]      # R6 &= 7
        branch(0xa000, "post")
    else:
        # A rising tach sample lights the shift flash, which fades at rest.
        code += [0x6503, 0x3578, 0x6703, 0x4515]
        branch(0x8b00, "decay")
        code += [0xe607]
        branch(0xa000, "post")
        labels["decay"] = len(code)
        code += [0x4615]
        branch(0x8b00, "post")
        code += [0x76ff]
        branch(0xa000, "post")
    labels["clear"] = len(code)
    code += [0xe600, 0xe700]
    labels["post"] = len(code)
    code += [0x6063, 0x8012, 0x6043, 0x8011]  # publish level then echo packet
    branch(0xa000, "wait")
    for pos, label in edges:
        code[pos] |= (labels[label] - pos - 2) & (4095 if code[pos] == 0xa000 else 255)
    return pack(">" + "H"*len(code), *code).ljust(0xc0, bytes(1)) + pack(">I", exchange)


def _proximity():
    """68000 coprocessor lane. Read a signed pair and return polar warnings."""
    out=bytearray()
    def op(code):
        out.extend(pack(">H",code))
    def read(address):
        op(0x3039)                  # MOVE.W abs.l,D0
        out.extend(pack(">I",address))
    def write(address):
        op(0x33c0)                  # MOVE.W D0,abs.l
        out.extend(pack(">I",address))
    def signed(address):
        write(address)
        op(0x48c0)                  # EXT.L D0
        op(0x4840)                  # SWAP D0
        write(address+2)
    def go(port):
        op(0x7001)
        write(port)
    # These v16 device apertures use low halfword first. The RAM
    # mailbox uses big-endian pairs, ordered by the posting ARM.
    box=0x100780
    svp,dsp,cx,div=0x410000,0x410100,0x410200,0x410400
    read(box); write(dsp+4); go(dsp)
    for src,dst in ((36,12),(32,16)):
        read(dsp+src)
        op(0xe640)                  # ASR.W #3,D0 (Q15 to Q12)
        signed(svp+dst)
    read(box+2); signed(svp+4)
    read(box+4); signed(svp+8)
    go(svp)
    for src,dst in ((32,4),(36,8)):
        read(svp+src); write(box+8+((src-32)>>1)); signed(cx+dst)
    go(cx)
    read(cx+32); write(box+12); write(div+4)
    read(box+6); write(div+8); go(div)
    read(div+36); write(box+14)
    return bytes(out)


def _reflections(maps, address):
    """v19. Feed the driver's light level through the last rendered wet road."""
    arm = "board.bridge_m68k_to_3do"
    st = "board.bridge_m68k_to_st018"
    if (address("3do.cpu_arm60", arm) != 0x03400000
            or address("snes.addon_st018", st) != 0x10000):
        raise ValueError("unexpected ARM reflection mailboxes")
    driver, street = address(BRIDGE, arm), address(BRIDGE, st)
    selector = "board.bank_sel_m68k_xfer"
    control = maps[BRIDGE, selector]
    window = maps[BRIDGE, "dreamcast.main_ram_16m"]
    timer = maps[BRIDGE, "dreamcast.tmu0"]
    if (not control["write"] or 2 not in control["allowed_widths"]
            or window.get("via_id") != selector or window.get("bank_register") != control["base"]
            or window.get("bank_count") != 256 or window.get("bank_size") != 65536
            or window.get("target_offset", 0) or not timer["read"]
            or 2 not in timer["allowed_widths"] or timer["size"] < 4):
        raise ValueError("expected banked Dreamcast SDRAM and split TMU0 counter")
    history = address(BRIDGE, "dreamcast.main_ram_16m")
    data = bytearray()

    def select(bank):
        data.extend(pack(">HHI", 0x33FC, bank, control["base"]))  # MOVE.W #bank,abs.l

    def smooth(bank, port):
        # Both producers keep their values below 128. No carry in the byte sum.
        select(bank)
        data.extend(pack(">HIHIH", 0x1039, port, 0xD039, history, 0xE208))
        # MOVE.B port,D0 / ADD.B history,D0 / LSR.B #1,D0
        data.extend(pack(">HI", 0x13C0, history))

    # Each bidirectional latch retains the ARM's most recent completed frame.
    # Sampling never stalls the 68000 waiting for a render inside a worker tick.
    smooth(254, driver)
    data.extend(pack(">HI", 0x13C0, street))
    smooth(255, street)
    select(0)  # the SH-4 draft worker uses bank 0, offsets $300 and $301
    # The high word alone measures 65.536 ms steps. Fold five bits into a
    # 2.097 s triangle wave and add the running-light floor before posting.
    data.extend(pack(">HI", 0x3239, timer["base"] + 2))  # MOVE.W TMU0.hi,D1
    data.extend(pack(">9H", 0x0201, 31, 0x0401, 16,     # ANDI.B / SUBI.B
                     0x6A02, 0x4401, 0xD001, 0x0600, 16))  # BPL / NEG / ADD / ADDI
    data.extend(pack(">HI", 0x13C0, driver))
    return bytes(data)


def _bridge(ports, hold, audio=b"", road_ports=(), *, start_cues=False):
    """68000 master. D6 is the sequence, D5 the phase, D0/D1 scratch."""
    data = bytearray(pack(">II", 0x110000, 8))
    box = 0x100700

    def op(word):
        data.extend(pack(">H", word))

    def load(address, dn):
        op(0x1039 | (dn << 9))  # MOVE.B abs.l,Dn
        data.extend(pack(">I", address))

    def store(dn, address):
        op(0x13C0 | dn)         # MOVE.B Dn,abs.l
        data.extend(pack(">I", address))

    def jump(opcode, destination):
        op(opcode)
        op((destination - len(data)) & 0xFFFF)

    def send(i):
        store(6, box+48+i)
        load(box+16+i, 0)
        store(0, ports[i])

    def receive(i):
        op(0x7001 + i)          # MOVEQ i+1,D0 (fault index)
        store(0, box+2)
        poll = len(data)
        load(ports[i], 0)
        op(0x1200)              # MOVE.B D0,D1
        op(0x0201)              # ANDI.B #$c0,D1
        op(192)
        op(0xB205)              # CMP.B D5,D1
        jump(0x6600, poll)      # BNE.W
        store(0, box+32+i)
        store(6, box+64+i)

    op(0x7C00)                  # MOVEQ #0,D6
    top = len(data)
    # Trade a bounded polling interval for lower idle instruction pressure.
    op(0x7000)
    op(0x80FC)                  # DIVU.W #1,D0
    op(1)
    load(box, 0)
    op(0xB006)                  # CMP.B D6,D0
    jump(0x6700, top)
    op(0x1C00)                  # MOVE.B D0,D6
    load(box+3, 5)
    # Two geometry requests on existing bidirectional latches. Previous
    # traffic exchanges always leave a distinct tag on these ports.
    for i, port in enumerate(road_ports):
        load(box+0x90+i, 0)
        store(0, port)
    for i, port in enumerate(road_ports):
        op(0x704C+i)
        store(0, box+2)
        poll = len(data)
        load(port, 0)
        op(0x1200)
        op(0x0201)
        op(192)
        op(0x0C01)
        op(192)
        jump(0x6600, poll)
        store(0, box+0x92+i)
    direct = (*range(7), *range(10, len(JOBS)))
    for i in direct:
        send(i)
    for i in direct:
        receive(i)
    # The 68000 gates sound during pause, reset and results. A controlled
    # bridge fault suppresses only the rev-dependent exhaust pitch.
    for i, source in enumerate(AUDIO_INPUTS, 7):
        load(box+32+source, 0)
        op(0x0200)              # ANDI.B
        op(192 if hold and i == 7 else 255)
        if start_cues and i in (8, 9):
            op(0xB005)          # CMP.B D5,D0
            op(0x660A)          # BNE.S +10, skid and collision take priority
            load(box+5, 1)
            op(0x6702)          # BEQ.S +2, no cue this batch
            op(0x1001)          # MOVE.B D1,D0
        load(box+4, 1)
        op(0x6702)              # BEQ.S +2
        op(0x1005)              # MOVE.B D5,D0 (phase only)
        store(0, box+16+i)
        store(6, box+48+i)
        store(0, ports[i])
    for i in range(7, 10):
        receive(i)
    if len(audio) % 2 or len(audio) > 30_000:
        raise ValueError("68000 inline audio driver needs even size under the branch limit")
    data.extend(audio)
    op(0x7000)
    store(0, box+2)
    store(6, box+1)             # commit only a complete batch
    jump(0x6000, top)
    return bytes(data)


def add_workers(directory, manifest, contract, hold=None, shifts=None, *, audio=False, crew=False, gte=False):
    """Append guest images and register private build diagnostics."""
    abi = contract["guest_abi"]
    version = abi["version"]
    if version not in (10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20):
        raise ValueError("expected board v10..v20")
    urban = version >= 16 and any(m["path"] == "fleet.pvr" for m in manifest["images"])
    vector = version >= 13
    twins = version >= 12
    if vector:
        import rsp
        import tom
        if not crew:
            raise ValueError(f"The v{version} TOM GPU needs the Jaguar 68000 crew worker")
    if gte and not twins:
        raise ValueError("GTE support needs board v12")
    if audio:
        import music
    if crew:
        import crew as road
        if version < 11:
            raise ValueError("The optional crew needs board v11 Super FX byte transfers")
    if (hold is not None and hold not in HOLD and not (audio and hold in music.HOLD)
            and not (crew and hold in road.HOLD) and not (twins and hold in TWINS.values())
            and not (gte and hold == "gte") and not (vector and hold in VECTOR_HOLD)
            and not (urban and hold in ("beam", "skyline_cut"))):
        raise ValueError(f"unknown worker {hold}")
    if shifts is None:
        shifts = (48, 90, 138, 180, 222)
    if (not 0 <= len(shifts) <= 5 or any(type(v) is not int or not 6 <= v < 372 for v in shifts)
            or any(a//6 >= b//6 for a, b in zip(shifts, shifts[1:]))):
        raise ValueError("upshifts must be increasing wheel-speed bands in 1..366 km/h")
    if any(abi[k] != v for k, v in (
            ("arm60_genesis_ram_base", 0x06000000),
            ("m68k_work_ram_base", 0x100000), ("m68k_work_ram_size", 65536),
            ("arm60_timer_us", 0x05000004))):
        raise ValueError("expected board v10..v20 Genesis work RAM and timer")
    if twins and any(abi[k] != v for k,v in (
            ("sh2_secondary_base", 0x06000000), ("sh2_secondary_offset", 0x10000),
            ("sh2_secondary_size", 0x10000), ("sh2_exchange_size", 0x100),
            ("sh2_master_exchange", 0x0601ff00), ("sh2_secondary_exchange", 0x0600ff00))):
        raise ValueError("unexpected SH-2 shared RAM layout")
    maps = {(m["master_id"], m["target_id"]): m for m in contract["address_maps"]}

    def address(owner, target, write_only=False):
        m = maps[owner, target]
        if not m["write"] or (not write_only and not m["read"]) or 1 not in m["allowed_widths"]:
            raise ValueError(f"invalid worker route {owner} -> {target}")
        return m["base"] + (1 if m.get("byte_lane") == "odd" else 0)

    def emit(filename, payload, target, **kwargs):
        if len(payload) + kwargs.get("offset", 0) > limits[target]:
            raise ValueError(f"image too large for {target}")
        with (Path(directory) / filename).open("xb") as output:
            output.write(payload)
        manifest["images"].append(dict(
            target_id=target, path=filename, sha256=sha256(payload).hexdigest(), **kwargs))

    limits = {}
    for m in maps.values():
        if m["exec"]:
            target = m["target_id"]
            limits[target] = max(limits.get(target, 0), m.get("target_offset", 0) + m["size"])
    ports = []
    for job in JOBS:
        latch = "board.bridge_m68k_to_" + job.link
        ports.append(address(BRIDGE, latch))
        local = address(job.cpu, latch)
        fields = {}
        target = job.bank
        if job.link in ("5200", "7800", "nes", "snes5a22"):
            image = _mos(job, local, hold == job.name, shifts)
            if job.link == "nes":
                target = "nes.boot_rom_32k"
            else:
                fields.update(cpu_id=job.cpu, entry_pc=512, offset=512)
        elif job.link in ("n64", "ps1", "saturn", "32x"):
            base = address(job.cpu, job.bank)
            fields.update(cpu_id=job.cpu, entry_pc=base)
            if job.link in ("n64", "ps1"):
                image = _mips(job, local, hold == job.name, gte, hold == "gte",
                              vector, hold == "closing", urban)
            else:
                image = _sh2(job, base, local, hold == job.name,
                             abi["sh2_master_exchange"] if twins else None)
                if twins:
                    owner = job.cpu.replace("_master", "_slave")
                    slave = maps[owner, target]
                    if (address(owner,target) != abi["sh2_secondary_base"]
                            or slave["target_offset"] != abi["sh2_secondary_offset"]):
                        raise ValueError("unexpected secondary RAM offset")
                    name = TWINS[job.name]
                    payload = _secondary(job, abi["sh2_secondary_exchange"], hold == name)
                    emit(name + ".bin", payload, target, cpu_id=owner, entry_pc=slave["base"],
                         offset=slave["target_offset"])
        else:
            device = address(job.cpu, job.sound, True) if job.sound else 0
            image = _zilog(job, local, hold == job.name, device, start_cues=version >= 19 and crew)
            fields.update(entry_pc=address(job.cpu, job.bank))
            if job.link != "z80":
                fields["cpu_id"] = job.cpu
                if job.sound:
                    fields["paired_audio_id"] = job.sound
        emit(job.name + ".bin", image, target, **fields)
    manifest.setdefault("mix_q8", {}).update({
        "master": 1024, "genesis.psg_sn76489": 256,
        "ngpc.t6w28_psg": 512, "neogeo.fm_ym2610": 384,
    })
    extra = road.install(maps, emit, hold, vector=vector) if crew else b""
    if vector:
        rsp.install(maps, emit, hold, urban)
        tom.install(maps, emit, hold, urban)
    code, channels = music.add_audio(directory, manifest, contract, hold) if audio else (b"", [])
    options = {"extra_audio_ids": channels} if channels else {}
    road_ports = ()
    if urban:
        road_ports = (ports[11], address(BRIDGE, "board.bridge_m68k_to_jaguar"))
        extra += _proximity()
    if version >= 19:
        extra += _reflections(maps, address)
    image = _bridge(ports, hold == "bridge", extra + code, road_ports, start_cues=version >= 19 and crew)
    emit("bridge.bin", image, "genesis.boot_rom_128k", **options)
