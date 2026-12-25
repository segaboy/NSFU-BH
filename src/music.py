# SPDX-License-Identifier: Apache-2.0
"""Grid Lights, an original 150 BPM breakbeat for the NSFU-BH guest.

The Genesis sends one clock position per control tick. Each player sequences
its own voice registers in local memory and acknowledges only after playing.
"""
from hashlib import sha256
from math import exp, pi, sin
from pathlib import Path
from struct import pack, pack_into

PARTS = {
    "pulse": ("dreamcast.aica_arm7", "dreamcast.audio_ram_2m", "dreamcast.aica_dsp"),
    "chords": ("saturn.cpu_m68ec000", "saturn.sound_ram_512k", "saturn.scsp_fh1"),
    "lead": ("snes.cpu_spc700", "snes.aram_64k", "snes.dsp_sdsp"),
}
HOLD = tuple(PARTS)
DIRECT = ("3do.clio_dspp", "jaguar.jerry_asic", "n64.ai", "segacd.pcm_rf5c164")
STEPS = 8*24
BASE = 0x100A00


def dashboard():
    labels = {}
    for i, (role, (cpu, bank, _)) in enumerate(PARTS.items()):
        system, chip, job = (("Dreamcast", "ARM7", "Bass groove"), ("Saturn", "68EC000", "Chord stabs"),
                             ("SNES", "SPC700", "Lead + drums"))[i]
        ack = f"genesis.work_ram_64k:0x{BASE-0x100000+2+i:x}:1"
        labels[cpu] = dict(system=system, name=chip, role=job, depends="68000",
                           monitor=ack, request="genesis.work_ram_64k:0xa01:1", reply=ack)
        labels[bank] = dict(system=system, name=chip+" sound RAM")
    return labels


def hz(note):
    return round(440 * 2**((note-69)/12))


def arrange(n):
    """An eight-bar D minor phrase. Each beat lasts six 15 Hz ticks."""
    bar, t = divmod(n, 24)
    eighth, sub = divmod(t, 3)
    root, third = ((38,3), (38,3), (34,4), (36,4), (38,3), (41,4), (34,4), (33,4))[bar]
    bass = root + (0,0,12,0,0,7,0,12 if bar % 2 else 7)[eighth]
    bass_gain = (188,147,87)[sub] if eighth not in (1,6) else (65,40,15)[sub]
    pulse = [(hz(bass), bass_gain, 0), (hz(bass+12), bass_gain//5, 1)]
    stab = (0,19,0,31,0,14,32,12)[eighth] * (5,3,1)[sub]
    thick = root + (12 if root >= 38 else 24)
    chords = [(hz(thick+offset), stab*gain//8, wave) for offset,gain,wave in
              ((0,5,0), (third,4,0), (7,4,0), (12,2,1))]
    hook = ((74,0,77,76,0,69,72,74), (0,81,79,0,77,76,74,0),
            (70,0,74,77,0,72,74,0), (76,72,0,67,0,72,76,79),
            (81,0,77,76,74,0,72,69), (72,77,0,81,0,79,77,72),
            (70,0,74,77,81,0,82,81), (76,0,73,0,69,73,76,0))
    lead = hook[bar][eighth]
    kick = t in (0,9,12,21 if bar%2 else 16)
    clap = t in (6,18) or (bar == 7 and t in (20,22))
    hat = sub == 0 or (bar%2 and t == 23)
    return pulse, chords, (lead,sub,kick,clap,hat)


def clock_driver(ports):
    """Inline 68000 code. D0 is the clock byte, D1 is temporary."""
    code = bytearray()
    branches = []
    labels = {}

    def op(word, address=None):
        code.extend(pack(">H", word))
        if address is not None:
            code.extend(pack(">I", address))

    def branch(opcode, target):
        op(opcode)
        branches.append((len(code),target))
        op(0)

    op(0x1239, 0x100706)               # MOVE.B mute,D1
    branch(0x6700, "advance")
    op(0x7000)                         # mute sends tick zero
    op(0x1239, 0x100710)
    op(0x0201)
    op(63)                             # freeze=63, reset=0
    branch(0x6600, "send")
    branch(0x6000, "save")
    labels["advance"] = len(code)
    op(0x1039, BASE)
    op(0x5200)                         # ADDQ.B #1,D0
    op(0x0C00)
    op(STEPS+1)
    branch(0x6600, "save")
    op(0x7001)
    labels["save"] = len(code)
    op(0x13c0, BASE)
    op(0x0c00)                         # ticks 43..105 may use a high-rev fill
    op(43)
    branch(0x6500, "send")
    op(0x0c00)
    op(106)
    branch(0x6400, "send")
    op(0x1239, 0x100721)               # actual ColecoVision tach reply
    op(0x0201)
    op(63)
    op(0x0c01)
    op(10)
    branch(0x6500, "send")
    op(0x0600)                         # ADDI.B #150,D0
    op(150)
    labels["send"] = len(code)
    op(0x13c0, BASE+1)
    for addr in ports:
        op(0x13c0, addr)
    for i, addr in enumerate(ports):
        op(0x7200 + 41 + i)            # mailbox timeout diagnostic
        op(0x13c1, 0x100702)
        labels[i] = len(code)
        op(0x1239, addr)
        op(0xb200)                     # CMP.B D0,D1
        branch(0x6600, i)
        op(0x13c1, BASE+2+i)
    for pos,key in branches:
        pack_into(">h",code,pos,labels[key]-pos)
    return bytes(code)


def accents(score, sound_ports):
    """Clocked by the Genesis. Play four different responses to the rhythm section."""
    packets = []
    for n,(pulse,chords,(_,sub,kick,clap,hat)) in enumerate(score):
        beat = n % 24 if n < STEPS else (n-150) % 24
        root = chords[0][0]
        # Kick transient, syncopated answer, shaker and a trailing offbeat bell.
        packets.append(((102 if kick else 48, 205 if kick else 0, 0),
                        (root*3, (64,32,12)[sub] if beat//3 in (1,4,6) else 0, 1),
                        (2737 if clap else 3791, 19 if hat else 0, 2),
                        (chords[1][0]*2, (0,53,24)[sub] if beat//3 in (0,3,5) else 0, 0)))
    code = bytearray(pack(">HH",0x7400,0x1400))  # MOVEQ #0,D2 / MOVE.B D0,D2
    code.extend(pack(">HHH",0x41fa,0,0xd0c2))   # LEA table(PC),A0 / ADDA.W D2,A0
    table = bytearray()
    for i,device in enumerate(DIRECT):
        values = [(0,0,0,0)]
        for packet in packets:
            f,gain,wave = packet[i]
            values.append((f&255,f>>8,gain,(0x80|wave) if gain else 0))
        for off,col in enumerate(zip(*values)):
            # MOVE.B column(A0),abs.l
            code.extend(pack(">HHI",0x13e8,len(table),sound_ports[device]+off))
            table.extend(col)
    code.extend(pack(">HH",0x6000,len(table)+2))
    pack_into(">H",code,6,len(code)-6)
    return bytes(code+table)


def band_tick(row, n):
    """Arrange the remaining 26 ports as antiphonal groups. A zero command rests."""
    pulse,chords,(note,sub,kick,clap,hat) = row
    slot = n % 24
    track = {}
    root, third, fifth = (p for p,_,_ in chords[:3])
    parts = (root,third,fifth,root*2)
    f = hz(note) if note else third
    audible = n >= 0

    def on(*positions):
        return audible and slot in positions

    def latched(pairs):
        return [(off,val) for a,b in pairs for off,val in ((0,a),(1,b))]

    # A pitched drum and an answering clap occupy opposite beats.
    track["atari2600.tia_audio"] = [(0x15,8),(0x17,3),(0x19,1 if on(6,18) else 0)]
    track["atari7800.tia_audio"] = [(0x15,1),(0x17,7),(0x19,1 if on(7,19,22) else 0)]
    track["atari2600.addon_dpc"] = [(0,round(20000/(2*third))-1),(3,int(on(4,11,16,23)))]
    for i,key in enumerate(("atari5200.pokey","atari7800.addon_pokey")):
        period = round(1789773/(56 * parts[1+i]))-1
        track[key] = [(0,period),(1,0xa0 | (2 if on(2+3*i,14+3*i) else 0))]
    track["odyssey2.vdc_sound"] = [(0,0xb6),(1,0x65),(2,0x8d),(3,0xa2 if on(3,10,15,21) else 0)]
    track["lynx.mikey_audio"] = [(4,round(62500/(2*fifth))-1),(5,8),(0,16 if on(5,8,20) else 0)]
    # Short guitar harmonics jump between handhelds and the two PSG expanders.
    for i,key in enumerate(("gameboy.apu_dmg","gbc.apu_cgb")):
        period = 2048-round(131072/(f if i else fifth))
        volume = 2 if on(1+3*i,10+3*i,19+3*i) else 0
        track[key] = [(0x26,128),(0x11,128),(0x12,volume<<4),(0x13,period&255),(0x14,128|(period>>8))]
    for i,key in enumerate(("intellivision.psg_8914","intellivision.addon_ecs_psg","nes.addon_sunsoft5b")):
        period = round((1789773 if i==2 else 894886) / (16 * parts[i]))
        track[key] = [(0,period&255),(4,period>>8),(8,0),(11,3 if on(3+i,9+i,15+i,21+i) else 0)]
    for i,key in enumerate(("colecovision.psg_sn76489","gamegear.psg_stereo","sms.psg_sn76489")):
        period = round(3579545 / (32*parts[(i+slot//6)%4]))
        track[key] = [(0,128|(period&15)),(0,period>>4),(0,0x9b if on(3*i,12+3*i) else 0x9f)]
    # An arpeggiated high line passes through the three wavetable implementations.
    for i,key in enumerate(("pce.psg_huc6280","nes.addon_n163","wsc.sphinx_audio")):
        period = round(111860/parts[(slot//3+i)%4])
        gain = (11,8,4)[sub] if audible and (slot//3)%3==i else 0
        track[key] = [(0,0),(2,period&255),(3,period>>8),(4,128|gain)]
    # Short APU and expansion-chip accents use the respective device windows.
    p = round(111860/third)-1
    track["nes.apu_2a03"] = [(0x15,int(on(4,13,22))),(0,0xb3),(2,p&255),(3,0x18|(p>>8))]
    p = round(127840/(2*root))-1
    track["nes.addon_vrc6"] = [(8,14 if on(1,7,10,16,19) else 0),(9,p&255),(10,128|(p>>8))]
    p = pulse[0][0]*2
    track["nes.addon_mmc5"] = [(0,p&255),(1,p>>8),(2,64),(3,128 if on(1,2,13,14) else 0)]
    for i,key in enumerate(("nes.addon_vrc7","sms.addon_ym2413")):
        p = (fifth,third)[i]
        block = 4
        fnum = round(p * (1<<(19-block))/49716)
        gate = 16 if on(3+6*i,4+6*i,15+6*i,16+6*i) else 0
        track[key] = latched(((0x30,0x4a+16*i),(0x10,fnum&255),(0x20,gate|(block<<1)|(fnum>>8))))
    fnum = round(root * (1<<16)/53267.04)
    track["genesis.fm_ym2612"] = latched(((0x40,13),(0x48,23),(0xa4,32|(fnum>>8)),(0xa0,fnum&255),
                                           (0x28,0xf0 if on(0,3,9,12,15,18) else 0)))
    track["sega32x.pwm_audio"] = [(2,round(220000/(2*root))),(0,int(on(8,11,17,20)))]
    track["ps1.spu"] = [(0,9700),(2,9700),(4,round(f*4096/220)),(0x18c,1),
                        (0x188,int(audible and note and sub==0))]
    return track


def extra_band(score, contract, trims):
    """Inline 68000 code and column-compressed per-tick byte and word tables."""
    ports = contract["guest_abi"]["m68k_sound_ports"]
    rows = [band_tick(score[0],-1)] + [band_tick(row,i if i<STEPS else i-150) for i,row in enumerate(score)]
    # D2 holds the zero-extended command from accents(). A0 selects an octet,
    # A1 a word, so odd commands remain legal on the 68000 data bus.
    code = bytearray(pack(">HHHHH",0x41fa,0,0xd0c2,0x2248,0xd2c2))
    table, offsets = bytearray(), {}
    maps = {m["target_id"]:m for m in contract["address_maps"] if m["master_id"]=="genesis.cpu_m68000"}
    for chip,regs in rows[0].items():
        width = 2 if chip in ("ps1.spu","sega32x.pwm_audio") else 1
        m = maps[chip]
        if not m["write"] or width not in m["allowed_widths"] or m["base"] != ports[chip]:
            raise ValueError("invalid ensemble route for "+chip)
        for i,(reg,_) in enumerate(regs):
            values = [row[chip][i][1] for row in rows]
            if len(set(values)) == 1:
                opcode,operand = (0x33fc if width==2 else 0x13fc), values[0]
            else:
                opcode = 0x33e9 if width==2 else 0x13e8
                blob = pack(">256H",*values) if width==2 else bytes(values)
                if blob not in offsets:
                    offsets[blob]=len(table)
                    table.extend(blob)
                operand=offsets[blob]
            code.extend(pack(">HHI",opcode,operand,ports[chip]+reg))
        trims[chip] = 192
    trims.update({"atari2600.tia_audio":48, "nes.apu_2a03":24, "sega32x.pwm_audio":48,
                  "genesis.fm_ym2612":128, "ps1.spu":216})
    code.extend(pack(">HH",0x6000,len(table)+2))
    pack_into(">H",code,2,len(code)-2)
    return bytes(code+table),list(rows[0])


def bass_player(mailbox, device):
    """ARM7. Load one 16-byte record, set two little-endian voice registers."""
    code = [0xe59f0000, 0xe59f1000, 0xe3a02a01, 0xe3a03000]  # R0/R1 ports, R2 table, R3 last
    wait = len(code)
    code.extend([0xef000000]*10)          # scheduled standby
    code.extend([0xe5d04000, 0xe1540003]) # LDRB R4,[R0] / CMP R4,R3
    code.append(0x0a000000 | ((wait-len(code)-2)&0xffffff))
    code.extend([0xe1a03004, 0xe0825204,  # MOV R3,R4 / ADD R5,R2,R4,LSL #4
                 0xe5956000, 0xe5816000,  # LDR R6,[R5] / STR R6,[R1]
                 0xe5956004, 0xe5816008,  # second voice
                 0xe5c04000])             # return the completed tick
    code.append(0xea000000 | ((wait-len(code)-2)&0xffffff))
    for i,addr in enumerate((mailbox,device)):
        code[i] |= 4*(len(code)-i-2)
        code.append(addr)
    return pack(f"<{len(code)}I",*code)


def chord_player(mailbox, device):
    """68EC000. Four SCSP voices, two native word writes per voice."""
    code = bytearray(pack(">IIHH", 0x7fff0,8,0x7000,0x7200))
    wait = len(code)
    code.extend(pack(">HHHHHI",0x7400,0x84fc,1,0x7000,0x1039,mailbox))  # clear stale shifted D0.W
    code.extend(pack(">HHh",0xb001,0x6700,wait-len(code)-4))
    code.extend(pack(">HHIHH",0x1200,0x41f9,0x1000,0xe948,0xd0c0))  # A0 = $1000 + (D0.W << 4)
    for v in range(4):
        for off in (0,2):
            code.extend(pack(">HI",0x33d8,device+8*v+off))  # MOVE.W (A0)+,abs.l
    code.extend(pack(">HI",0x13c1,mailbox))
    code.extend(pack(">Hh",0x6000,wait-len(code)-2))
    return bytes(code)


def brr(wave, loop=False):
    """Filter-zero BRR. Each block stores 16 signed four-bit samples."""
    if not wave or len(wave)%16:
        raise ValueError("use whole BRR blocks")
    data = bytearray()
    for start in range(0,len(wave),16):
        final = start+16 == len(wave)
        data.append(0xc0 + (3 if loop else 1) * final)
        for j in range(start,start+16,2):
            a,b = (min(7,max(-8,round(x*7))) & 15 for x in wave[j:j+2])
            data.append((a<<4)|b)
    return data


def kit():
    """Synthesize one looping lead and three one-shot drums from scratch."""
    state = 31
    noise = []
    for i in range(1600):
        state = (state*1664525 + 1013904223) & 0xffffffff
        noise.append((state/2147483648)-1)
    return (
        brr([.67*sin(i*pi/16)+.21*sin(i*pi/8)+.12*sin(i*pi/4) for i in range(32)],True),
        brr([sin(.010*i + 4*(1-exp(-i/95))) * exp(-i/920) for i in range(1600)]),
        brr([(.7*noise[i]+.3*sin(.041*i))*exp(-i/780) for i in range(1600)]),
        brr([.6*(noise[i]-noise[i-1])*exp(-i/335) for i in range(752)]),
    )


def spc_player(score, hold):
    """SPC700 at $0200. CPUIO0 indexes four BRR voices and their key masks."""
    aram = bytearray(0x2000)
    code = bytearray([0x20])

    def dsp(reg, value):
        code.extend((0x8f,reg,0xf2,0x8f,value,0xf3))

    def lookup(page, *regs):
        code.extend((0xf5,0,page))  # MOV A,!abs+X
        for reg in regs:
            code.extend((0x8f,reg,0xf2,0xc4,0xf3))

    dsp(0x5d,4)
    dsp(0x0c,100)
    dsp(0x1c,100)
    ptr = 0x1000
    for i,sample in enumerate(kit()):
        pack_into("<HH",aram,0x400+4*i,ptr,ptr)
        aram[ptr:ptr+len(sample)] = sample
        ptr += len(sample)
        dsp(16*i+4,i)
        if i:
            for reg,value in enumerate((0,0,0,16)):
                dsp(16*i+reg,value)
    if ptr > len(aram):
        raise ValueError("sample bank overflow")
    for tick,(_,_,(note,sub,kick,clap,hat)) in enumerate(score,1):
        pitch = round(4096*hz(note)/1000) if note else 0
        row = [pitch&255,pitch>>8,(16,11,6)[sub] if note else 0,
               36 if kick else 0,23 if clap else 0,9 if hat else 0,
               int(bool(note)) | (kick<<1) | (clap<<2) | (hat<<3)]
        for i,v in enumerate(row):
            aram[0x500+i*256+tick] = 0 if hold else v
    wait = len(code)
    code.extend((0xe4,0xf4,0x64,0x30,0xf0,0xfa,0xc4,0x30,0x5d))
    dsp(0x5c,15)
    lookup(5,2)
    lookup(6,3)
    for i in range(4):
        lookup(7+i,16*i,16*i+1)
    dsp(0x5c,0)
    lookup(11,0x4c)
    code.extend((0xd8,0xf4))  # MOV CPUIO0,X confirms KON
    code.extend((0x5f,(wait+512)&255,(wait+512)>>8))
    if len(code)>512:
        raise ValueError("SPC driver overlaps directory")
    aram[0x200:0x200+len(code)] = code
    return bytes(aram[:ptr])


def add_audio(directory, manifest, contract, hold=None):
    maps = {(m["master_id"],m["target_id"]):m for m in contract["address_maps"]}

    def address(cpu, target, width):
        m = maps[cpu,target]
        if not m["write"] or not m["read"] or width not in m["allowed_widths"]:
            raise ValueError("invalid player route to "+target)
        return m["base"] + int(m.get("byte_lane") == "odd")

    score = [arrange(i) for i in range(STEPS)]
    for pulse,chords,(note,sub,kick,clap,hat) in score[42:105]:
        # Same bar positions with octave doubles and an open hi-hat fill.
        layers = [(2*p,v,w) for p,v,w in pulse]
        stabs = [(2*p if j==1 else p,v+12,w) for j,(p,v,w) in enumerate(chords)]
        score.append((layers,stabs,(note+12 if note else 0,sub,kick,clap,hat or sub==2)))
    ports = []
    for i,(role,(cpu,bank,device)) in enumerate(PARTS.items()):
        bridge = ("board.bridge_m68k_to_aica","board.bridge_m68k_to_sat68k",cpu)[i]
        ports.append(address("genesis.cpu_m68000",bridge,1))
        if address(cpu,bank,1) or not maps[cpu,bank]["exec"]:
            raise ValueError("invalid executable bank "+bank)
        if i == 2:
            fields = dict(entry_pc=0x200)
            image = spc_player(score,role==hold)
        else:
            fields = dict(cpu_id=cpu, paired_audio_id=device)
            if i == 0:
                fields.update(entry_pc=0,init_sp=0x1ff000)
                code = bass_player(address(cpu,bridge,1),address(cpu,device,4))
            else:
                code = chord_player(address(cpu,bridge,1),address(cpu,device,2))
            image = bytearray(code.ljust(0x2000,bytes(1)))
            if role != hold:
                for tick,row in enumerate(score,1):
                    for voice,(pitch,volume,wave) in enumerate(row[i]):
                        pack_into((">HH" if i else "<HH"), image, 0x1000 + 16*tick + 4*voice,
                                  pitch, (0x8000 | wave<<8 | volume) if volume else 0)
        path = Path(directory)/(role+".bin")
        with path.open("xb") as out:
            out.write(image)
        manifest["images"].append(dict(target_id=bank,path=path.name,sha256=sha256(image).hexdigest(),**fields))
    manifest.setdefault("mix_q8",{}).update({"dreamcast.aica_dsp":320,"saturn.scsp_fh1":320,
                                             "snes.dsp_sdsp":140})
    direct = contract["guest_abi"]["m68k_sound_ports"]
    for channel in DIRECT:
        m = maps["genesis.cpu_m68000",channel]
        if not m["write"] or 1 not in m["allowed_widths"] or m["base"] != direct[channel]:
            raise ValueError("invalid direct sound route to "+channel)
        manifest["mix_q8"][channel] = 384
    code = clock_driver(ports) + accents(score,direct)
    if manifest.pop("_ensemble",False):
        extra,channels = extra_band(score,contract,manifest["mix_q8"])
        return code+extra, [*DIRECT,*channels]
    return code, list(DIRECT)
