# SPDX-License-Identifier: Apache-2.0
"""Optional v11 worker bank and second-phase 68000 dispatch."""
from struct import pack

from workers import BRIDGE, RAM, ByteCode, Job

JOBS = (
    Job("damage","lynx.mikey_cpu","lynx.dram_64k","lynx","Lynx","Mikey","Damage meter"),
    Job("pace","jaguar.cpu_m68000","jaguar.dram_2m","jaguar","Jaguar","68000","Traffic pace"),
    Job("lane","neogeo.cpu_m68000","neogeo.work_ram_64k","neogeo","Neo Geo","68000","Rival lane"),
    Job("street","pce.cpu_huc6280","pce.ram_8k","pce","PC Engine","HuC6280","Light falloff"),
    Job("launch","intellivision.cpu_cp1610","intellivision.ram_scratch_240b","intv","Intellivision","CP1610","Starting tree"),
    Job("wake","snes.addon_superfx","snes.superfx_ram_64k","superfx","SNES","Super FX","Speed trails"),
    Job("backup","odyssey2.cpu_8048","odyssey2.ram_ext_128b","o2","Odyssey 2","8048","Reverse lamp"),
    Job("rescue","wsc.cpu_v30mz","wsc.sram_64k","wsc","WonderSwan","V30MZ","Reset beacon"),
    Job("marker","ngpc.cpu_tlcs900h","ngpc.ram_12k","ngpc","NGP Color","TLCS900H","Next gate"),
    Job("danger","segacd.cpu_m68000_sub","segacd.prg_ram_512k","segacd","Sega CD","68000","Brake advisory"),
    Job("wind","atari2600.cpu_6507","atari2600.riot_ram_128b","2600","Atari 2600","6507","Crosswind"),
    Job("delta","dreamcast.cpu_sh4","dreamcast.main_ram_16m","sh4","Dreamcast","SH-4","Draft range"),
    Job("heat","snes.addon_sa1","snes.sa1_iram_2k","sa1","SNES","SA-1","Brake heat"),
)
HOLD = tuple(job.name for job in JOBS)
BOX = 0x100800


def dashboard():
    labels = {}
    for i, j in enumerate(JOBS):
        def probe(n):
            return f"{RAM}:0x{0x800+n+i:x}:1"
        labels[j.cpu] = dict(system=j.system, name=j.model, role=j.role, monitor=probe(80),
                             request=probe(48), reply=probe(64),
                             depends="Ready / ACK" if j.link=="2600" else "68000")
        labels[j.bank] = dict(system=j.system, name=j.model+" RAM")
    labels["atari2600.boot_rom_4k"] = dict(system="Atari 2600", name="Boot ROM")
    return labels


def mos(name, port, held):
    a = ByteCode()
    wire = pack("<H", port)
    a.put(0xa2,0)                       # X integrator
    a.at("poll")
    a.put(0xad,*wire,0xc5,0x90)
    a.rel(0xf0, "poll")
    a.put(0x85,0x90,0x29,0 if held else 63)
    a.rel(0xf0, "zero")
    a.put(0xc9,63)
    a.rel(0xf0, "emit")
    if name == "street":
        # Periodic luminous falloff, two pools per 32 progress units.
        a.put(0x38,0xe9,1,0x29,15,0xc9,8)
        a.rel(0x90,"intensity")
        a.put(0x49,15)
        a.at("intensity")
        a.put(0xaa)
        a.rel(0x10,"emit")
    else:
        a.put(0xc9,2)
        a.rel(0xd0,"coast")
        if name == "damage":
            a.put(0x8a,0x18,0x69,3,0xc9,16)    # TXA / CLC / ADC
            a.rel(0x90,"damage")
            a.put(0xa9,15)
            a.at("damage")
            a.put(0xaa)
            a.rel(0x10,"emit")
        else:
            a.put(0xe0,7)
            a.rel(0xb0,"emit")
            a.put(0xe8)
            a.rel(0xd0,"emit")
        a.at("coast")
        if name == "heat":
            a.put(0xe6,0x92,0xa5,0x92,0x29,3)
            a.rel(0xd0,"emit")
            a.put(0xe0,0)
            a.rel(0xf0,"emit")
            a.put(0xca)
            a.rel(0x10,"emit")
        else:
            a.rel(0xd0,"emit")
    a.at("zero")
    a.put(0xa2,0,0x86,0x92)
    a.at("emit")
    a.put(0x86,0x91,0xa5,0x90,0x29,192,0x05,0x91,0x8d,*wire)
    a.rel(0xd0,"poll")
    return a.finish()


def wind(held):
    # Free-running right shifting LFSR, polynomial taps b8. Stop writing
    # when the one-slot latch is full, keep integrating in the meantime.
    a = ByteCode()
    a.put(0xa9,0x57,0x85,0x80)
    a.at("step")
    a.put(0xa5,0x80,0x4a)
    a.rel(0x90,"store")
    a.put(0x49,0xb8)
    a.at("store")
    a.put(0x85,0x80,0xad,0x81,0x0f)
    a.rel(0xd0,"step")
    a.put(0xa5,0x80,0x29,0 if held else 7,0x8d,0x80,0x0f,0x4c,4,0x10)
    return a.finish().ljust(4090,b"\xff") + pack("<HHH",0x1000,0x1000,0x1000)


def road68(name, port, held, vector=False, hold_tom=False):
    # D0 packet, D1 state, D2 index, A0 program-local lookup curve.
    b = bytearray(pack(">II",0x7ff0,8))
    def emit(*words):
        b.extend(pack(">"+len(words)*"H",*words))
    emit(0x207c,0,0x100,0x7200)           # LEA table,A0 / MOVEQ 0,D1
    top = len(b)
    emit(0x7000,0x80fc,1,0x1039,port>>16,port&65535,0xb001)
    emit(0x6700,(top-len(b)-2)&65535)
    emit(0x1200,0x7400,0x1400,0x0202,0 if held else 63)
    emit(0x0200,192,0x1630,0x2000,0x8003) # ANDI.B / MOVE.B (A0,D2.W),D3 / OR.B
    if vector and name == "pace":
        import tom
        emit(*tom.emit(hold_tom))
    emit(0x13c0,port>>16,port&65535)
    emit(0x6000,(top-len(b)-2)&65535)
    def curve(cmd):
        if cmd in (0,63):
            return 0
        x = cmd-1
        if name == "lane":
            # Vary the line by race progress and pass side.
            return (3,6,4,1,2,5,6,3,4,7,1,5,2,6,3,7)[x&15]
        if name == "pace":
            return min(7,(x*x+12)//24)
        return min(3, ((x>>3) * (x&7))//2)
    if len(b) > 256:
        raise ValueError("68000 worker code overlaps lookup table")
    return bytes(b).ljust(256,b"\0")+bytes(curve(i) for i in range(64))


def tiny(name, port, held):
    """The smaller cores implement the finite sensor alphabets as decision trees.
    Their program counters carry phase. No simulated host ALU is involved.
    """
    b = bytearray()
    labels, patches = {}, []
    if name=="backup":
        b.extend((0xb8,port&255))              # R0 MOVX address
        table = {0:0,1:0,2:1,5:0,6:1,63:0}
    elif name=="launch":
        table = {0:0,1:0,2:3,3:2,4:1,63:0}  # stages to lamp counts
    elif name=="marker":
        table = {0:0,1:1,2:2,3:3,4:3,63:0}
    else:
        table = {0:0,1:0,2:4,63:0}

    def branch(target, equal=False):
        if name=="backup":
            b.extend((0xc6 if equal else 0x04,0))
        elif name=="launch":
            b.extend(pack(">HH",0x0204 if equal else 0x0200,0))
        else:
            b.extend(((0x74 if equal else 0xeb) if name=="rescue" else (0x66 if equal else 0x68),0))
        patches.append((len(b), target))

    for phase in (64,128):
        labels[phase,"read"] = len(b)
        if name=="backup":
            b.append(0x80)                        # MOVX A,@R0
        elif name=="launch":
            b.extend(pack(">HH",0x280,port//2))  # MVI addr,R0
        else:
            b.append(0xa0 if name=="rescue" else 0xc1)
            b.extend(pack("<H",port))
        prev=0
        for cmd,out in table.items():
            x = phase|cmd
            if name=="backup":
                b.extend((0xd3,prev^x))           # XRL A,#imm
                prev=x
            elif name=="launch":
                b.extend(pack(">HH",0x3b8,x))    # CMPI
            else:
                b.extend((0x3c if name=="rescue" else 0xcf,x))
            branch((phase,out),True)
        branch((phase,"read"))
        for out in sorted(set(table.values())):
            labels[phase,out]=len(b)
            result=phase|(0 if held else out)
            if name=="backup":
                b.extend((0x23,result))
            elif name=="launch":
                b.extend(pack(">HH",0x2b8,result))
            else:
                b.extend((0xb0 if name=="rescue" else 0x20,result))
            branch((phase,"send"))
        labels[phase,"send"]=len(b)
        if name=="backup":
            b.append(0x90)
        elif name=="launch":
            b.extend(pack(">HH",0x240,port//2))
        else:
            b.append(0xa2 if name=="rescue" else 0xf1)
            b.extend(pack("<H",port))
        branch((192-phase,"read"))
    for end,label in patches:
        if name=="launch":
            b[end-2:end]=pack(">H",labels[label]//2)
        elif name=="backup":
            b[end-1]=labels[label]
        else:
            b[end-1:end]=pack("b",labels[label]-end)
    return bytes(b)


def superfx(held):
    # R8 port, R7 phase, R6 sum of phases, R5 previous packet, R4 falloff LUT.
    a = ByteCode()
    a.put(0xf8,0,0xf0, 0xa7,64, 0xf6,192,0, 0xf4,0,1, 0xa5,0)
    a.at("poll")
    a.put(0x3d,0x48, 0x11,0x65)  # ALT1 LDB (R8) / R1=R0-R5
    a.rel(0x09,"poll")
    a.put(0x15,0x59, 0x67, 0x13,0x54)   # R5=R0+R9(0), index and offset
    a.put(0x3d,0x43,0x57,0x3d,0x38)      # LDB (R3), ADD R7, STB (R8)
    a.put(0x17,0xb6,0x67)                # R7=R6-R7
    a.rel(0x05,"poll")
    return a.finish().ljust(256,b"\0")+bytes(
        0 if held or i in (0,63) else min(7,(i-1)*(i-1)//12) for i in range(64))


def dreamcast(held):
    # R1 points to main RAM +$300. One reset release per sample by the 68000.
    # R0 is the raw command, R4 holds its phase, R6 the closing-range value.
    words=[0xd10f,0x6010,0x6403,0xc900 if held else 0xc93f,
           0xe600,0x8800,0x8907,0x8800|63,0x8905,0x70ff,0x4009,
           0xe607,0x3608,0x4615,0x8900,0xe600,
           0x6043,0xc9c0,0x206b,0x8011,0x3000,0x001b,0x89fd]
    return pack("<"+"H"*len(words),*words).ljust(64,b"\0")+pack("<I",0x0c000300)

def install(maps,emit,hold,vector=False):
    ports=[]
    for j in JOBS:
        muted=hold==j.name
        fields={"cpu_id":j.cpu,"entry_pc":0}
        target=j.bank
        if j.link=="2600":
            target="atari2600.boot_rom_4k"
            image=wind(muted)
            fields={}
            ports.append(maps[BRIDGE,"board.bridge_2600_to_m68k"]["base"]+1)
        elif j.link=="sh4":
            image=dreamcast(muted)
            fields=dict(sh4_entry=0x0c000000, sh4_sp=0x0cfffff0, auto_start=False)
            ports.append(maps[BRIDGE,j.bank]["base"]+0x300)
        else:
            endpoint="board.bridge_m68k_to_"+j.link
            ports.append(maps[BRIDGE,endpoint]["base"]+1)
            port=maps[j.cpu,endpoint]["base"]
            if j.link in ("sa1","pce","lynx"):
                image=mos(j.name,port,muted)
                fields.update(entry_pc=512,offset=512)
            elif j.link in ("jaguar","neogeo","segacd"):
                image=road68(j.name,port,muted,vector,hold=="avoidance")
            elif j.link=="superfx":
                image=superfx(muted)
            else:
                image=tiny(j.name,port,muted)
        emit(j.name+".bin",image,target,**fields)

    data=bytearray()
    def op(*words):
        data.extend(pack(">"+len(words)*"H",*words))
    def put(r,addr):
        op(0x13c0|r,addr>>16,addr&65535)
    def get(r,addr):
        op(0x1039|(r<<9),addr>>16,addr&65535)
    def retry(pos):
        op(0x6600,(pos-len(data)-2)&65535)
    reset=maps[BRIDGE,"board.sh4_reset_ctrl"]["base"]
    for i,port in enumerate(ports):
        put(6,BOX+48+i)
        if i==10: continue
        get(0,BOX+16+i)
        put(0,port)
        if i==11:
            op(0x7001)
            put(0,reset)
    for i,port in enumerate(ports):
        op(0x7000|41+i)
        put(0,0x100702)
        poll=len(data)
        if i==10:
            # The Atari supplies a sample asynchronously. Ack exactly once.
            get(1,port+2)
            op(0x0201,1,0x0c01,1)
            retry(poll)
            get(0,port)
            put(0,port+4)
            op(0x8005)               # OR.B D5,D0
        else:
            get(0,port+(i==11))
            op(0x1200,0x0201,192,0xb205)
            retry(poll)
        put(0,BOX+32+i)
        op(0x0200,63)
        put(0,BOX+80+i)
        put(6,BOX+64+i)
        if i==11:
            op(0x7000)
            put(0,reset)
    return bytes(data)
