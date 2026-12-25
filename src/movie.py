# SPDX-License-Identifier: Apache-2.0
"""The movie player of board v22: the program of the PlayStation's R3000A.

Between two movies the processor does its usual job in the race, see
workers.py. When the race program asks for a movie, it unpacks the pictures
that the media drive has put into its memory, hands them to the motion decoder
and sends what comes back to the PS1's GPU. movie.h has the other half, and
docs/movies.md describes both. scripts/moviebank.py packs the pictures.
"""
from pathlib import Path
import re
from struct import pack, unpack_from

import moviecode
from r3000 import Program
from workers import RESULT

HEADER = (Path(__file__).parent/"movie.h").read_text(encoding="ascii")
AT = {name: int(value, 16) for name, value in re.findall(r"#define MOVIE_(\w+) (0x[0-9a-f]+)u", HEADER)}
FIELDS = re.search(r"typedef struct \{([^}]*)\} MovieDesk;", HEADER)[1]
DESK = {name: AT["DESK"]+4*i for i, name in enumerate(
    name for line in re.findall(r"unsigned ([^;]*);", FIELDS) for name in line.replace(" ", "").split(","))}
TURN_WAIT = 3  # Where workers.py waits for its next packet: eight words of sleep.

PLAYER = """
; The unpacker's registers: the next bits with the first one on top, 16 minus how many these are, the
; next halfword, the place for the next code, the table, the picture's quantizer above ten bits, the
; blocks left of the square, the squares left of the picture.
; The belt behind it: the devices, the pictures unpacked and decoded, whether the decoder works, the
; pictures in the video memory, the next slice of this one and its address, how much of the picture may
; still lack when that slice is complete.
; a0 to a3 belong to the unpacker. The belt has v0, v1, t8 and t9.

open:   lw    v0, WANT(zero)
        sw    t0, KEEP(zero)
        sw    t1, KEEP1(zero)
        sw    v0, WORKS(zero)
        li    IO, 0x1f801000
        lui   v0, 0x8000                ; Reset the decoder. Then it may ask for both channels.
        sw    v0, MDEC+4(IO)
        lui   v0, 0x6000
        sw    v0, MDEC+4(IO)
        li    v0, 0x07654ba9            ; Channels 0 to 2 are on.
        sw    v0, DPCR(IO)
        lui   v0, 0x4000                ; Its two tables.
        ori   v0, v0, 1
        sw    v0, MDEC(IO)
        li    v0, TABLES
        jal   table
        lui   v1, 0x6000
        sw    v1, MDEC(IO)
        jal   table
        addiu v0, v0, 128
        li    v0, 0x04000002            ; The GPU takes its data from channel 2.
        sw    v0, GPU+4(IO)
        li    TAB, CODES
        move  UN, zero
        move  DN, zero
        move  VN, zero
        move  ON, zero
        move  SLICE, zero
        li    AT, PICTURES
        lw    v0, SLICED(zero)
        lw    LACK, WHOLE(zero)
        move  a3, zero                  ; How much of the film has been read.
        subu  LACK, LACK, v0

; The next picture. It needs a place for its codes, and all of its data.
next:   lw    v0, WANT(zero)
        lw    v1, WORKS(zero)
        lw    a0, COUNT(zero)
        bne   v0, v1, close
        subu  v0, UN, DN
        beq   UN, a0, rest
        sltiu v0, v0, 2
        beqz  v0, rest
        lw    a1, FED(zero)
        li    a2, RING_BYTES-1
        subu  a1, a1, a3                ; What the drive has brought since.
        beqz  a1, rest
        and   a2, a3, a2
        lui   IN, RING >> 16
        addu  IN, IN, a2
        lw    a0, 0(IN)                 ; The length of the picture, or zero if the next one is at the start of the ring.
        li    a2, RING_BYTES-1
        beqz  a0, around
        sltu  v0, a1, a0
        bnez  v0, rest
        lw    v1, 4(IN)
        addu  a3, a3, a0
        lw    Q, 8(IN)
        andi  v1, v1, 0xffff            ; The words for the decoder.
        sll   Q, Q, 10
        andi  v0, UN, 1
        sll   a0, v0, 2
        sw    v1, WORDS(a0)
        sll   v0, v0, 16
        lui   OUT, RUNS >> 16
        addu  OUT, OUT, v0
        sll   v1, v1, 2
        addu  a2, OUT, v1               ; Their end.
        sw    a2, END(zero)
        lhu   W, 12(IN)
        lhu   v0, 14(IN)
        sll   W, W, 16
        or    W, W, v0
        addiu IN, IN, 16
        li    S, -16
        lw    SQUARE, SQUARES(zero)
        li    BLOCK, 6
        b     first
        srl   a0, W, 22

around: addu  a3, a3, a2                ; Go on at the next multiple of its size.
        nor   a2, a2, zero
        and   a3, a3, a2
        sw    a3, USED(zero)
        b     next
        nop

; Nothing to unpack: only the belt runs. After the last picture it waits here until somebody stops it.
rest:   jal   belt
        nop
        syscall
        b     next
        nop

; One or two codes at a time. An entry of the table has both, and then their length in bits, above
; eight bits the bytes to go on by, and flags on top.
code:   srl   a2, W, 16
        andi  a2, a2, 0xfff8
        addu  a2, a2, TAB
        lw    a0, 0(a2)
        lw    a1, 4(a2)
        sh    a0, 0(OUT)
        srl   a0, a0, 16
        sh    a0, 2(OUT)
        srl   a2, a1, 8
        andi  a0, a1, 31
        addu  S, S, a0
        bltz  a1, special
        sllv  W, W, a1
        blez  S, code
        addu  OUT, OUT, a2
fill:   lhu   a0, 0(IN)
        addiu IN, IN, 2
        sllv  a0, a0, S
        or    W, W, a0
        b     code
        addiu S, S, -16

special:
        sll   a1, a1, 1
        andi  a2, a2, 0xff
        bltz  a1, escape
        addu  OUT, OUT, a2
        blez  S, ended                  ; The block has ended. The next one starts with ten bits for its mean.
        addiu BLOCK, BLOCK, -1
        lhu   a0, 0(IN)
        addiu IN, IN, 2
        sllv  a0, a0, S
        or    W, W, a0
        addiu S, S, -16
ended:  beqz  BLOCK, square
        srl   a0, W, 22
first:  or    a0, a0, Q
        sh    a0, 0(OUT)
        addiu OUT, OUT, 2
        addiu S, S, 10
        blez  S, code
        sll   W, W, 10
        b     fill
        nop
square: addiu SQUARE, SQUARE, -1
        jal   belt
        li    BLOCK, 6
        bnez  SQUARE, first
        srl   a0, W, 22

        lw    a2, END(zero)             ; The decoder takes 32 words at a time and passes over these.
        li    a0, 0xfe00
fluff:  sltu  v0, OUT, a2
        beqz  v0, packed
        nop
        sh    a0, 0(OUT)
        b     fluff
        addiu OUT, OUT, 2
packed: addiu UN, UN, 1
        jal   belt
        sw    a3, USED(zero)
        b     next
        nop

escape: blez  S, rare                   ; Sixteen bits as they are.
        nop
        lhu   a0, 0(IN)
        addiu IN, IN, 2
        sllv  a0, a0, S
        or    W, W, a0
        addiu S, S, -16
rare:   srl   a0, W, 16
        sh    a0, 0(OUT)
        addiu OUT, OUT, 2
        addiu S, S, 16
        b     fill
        sll   W, W, 16

; The belt: look at the decoder and at the way to the video memory, and keep both busy.
belt:   beqz  ON, begin
        lw    v0, DMA+0x14(IO)
        nop
        srl   v0, v0, 16                ; How much of the picture still lacks.
        bnez  v0, upload
        nop
        move  ON, zero
        addiu DN, DN, 1
begin:  beq   DN, UN, upload            ; The next one needs its codes, and the place of the last but one.
        subu  v1, DN, VN
        sltiu v1, v1, 2
        beqz  v1, upload
        andi  v1, DN, 1
        sll   v0, v1, 2
        lw    t8, WORDS(v0)
        lui   t9, 0x3000                ; Three bytes for each pixel.
        or    t9, t9, t8
        sw    t9, MDEC(IO)
        sll   t8, t8, 11
        ori   t8, t8, 32
        sll   v0, v1, 16
        lui   t9, RUNS >> 16
        addu  t9, t9, v0
        sw    t9, DMA(IO)
        sw    t8, DMA+4(IO)
        lw    t8, WHOLE(zero)
        lui   t9, PICTURES >> 16
        sll   v0, v1, 18
        addu  t9, t9, v0
        sw    t9, DMA+0x10(IO)
        sll   v0, t8, 16
        ori   v0, v0, 32
        sw    v0, DMA+0x14(IO)
        li    t9, 0x01000201
        sw    t9, DMA+8(IO)
        addiu t9, t9, -1
        sw    t9, DMA+0x18(IO)
        li    ON, 1
        move  v0, t8

upload: lw    v1, DMA+0x28(IO)
        bne   VN, DN, whole
        srl   v1, v1, 24
        beqz  ON, done
        sltu  t8, LACK, v0
        bnez  t8, done
whole:  andi  v1, v1, 1
        bnez  v1, done                  ; The last slice is still on its way.
        lw    t8, COLUMNS(zero)
        lw    v1, SHOWN(zero)
        beq   SLICE, t8, finish
        sltu  v1, v1, VN
        bnez  v1, done                  ; Its place is still on the screen.
        lw    t8, GPU+4(IO)
        lui   v0, 0x0400
        and   t8, t8, v0
        beqz  t8, done
        lui   v0, 0xa000
        sw    v0, GPU(IO)
        lw    t8, CORNER(zero)
        sll   v0, SLICE, 3
        sll   v1, SLICE, 4
        addu  v0, v0, v1
        addu  t8, t8, v0
        andi  v1, VN, 1
        beqz  v1, upper
        lui   v0, 240
        addu  t8, t8, v0
upper:  sw    t8, GPU(IO)
        lw    v0, SIZE(zero)
        lw    v1, BLOCKS(zero)
        sw    v0, GPU(IO)
        sw    AT, DMA+0x20(IO)
        sw    v1, DMA+0x24(IO)
        li    v0, 0x01000201
        sw    v0, DMA+0x28(IO)
        lw    v0, SLICED(zero)
        addiu SLICE, SLICE, 1
        subu  LACK, LACK, v0
        sll   v0, v0, 7
        jr    ra
        addu  AT, AT, v0
finish: addiu VN, VN, 1
        sw    VN, READY(zero)
        sb    VN, RESULT(zero)          ; The panel beside the game looks at this one, as in a race.
        move  SLICE, zero
        lw    v0, SLICED(zero)
        lw    LACK, WHOLE(zero)
        andi  v1, VN, 1
        subu  LACK, LACK, v0
        sll   v1, v1, 18
        lui   AT, PICTURES >> 16
        addu  AT, AT, v1
done:   jr    ra
        nop

; 32 words at v0 for a table of the decoder.
table:  sw    v0, DMA(IO)
        li    v0, 0x00010020
        sw    v0, DMA+4(IO)
        li    v0, 0x01000201
        sw    v0, DMA+8(IO)
wait:   lw    v0, DMA+8(IO)
        nop
        srl   v0, v0, 24
        bnez  v0, wait
        nop
        jr    ra
        li    v0, TABLES

; The end, or somebody has pressed a key. No slice may stay on its way.
close:  lw    v0, DMA+0x28(IO)
        nop
        srl   v0, v0, 24
        bnez  v0, close
        nop
        sw    zero, DMA+8(IO)
        sw    zero, DMA+0x18(IO)
        lui   v0, 0x8000
        sw    v0, MDEC+4(IO)
        lui   v0, 0x0400
        sw    v0, GPU+4(IO)
        sw    zero, READY(zero)
        sw    zero, WORKS(zero)
        lw    t0, KEEP(zero)
        lw    t1, KEEP1(zero)
        j     TURN
        nop
"""

REGISTERS = dict(W="t0", S="t1", IN="t2", OUT="t3", TAB="t4", Q="t5", BLOCK="t6", SQUARE="t7",
                 IO="s0", UN="s1", DN="s2", ON="s3", VN="s4", SLICE="s5", LACK="s6", AT="s7")


def program(turn):
    """The image for the R3000A: its worker for the race, the player and the tables of both."""
    fields = {name.upper(): at for name, at in DESK.items()}
    code = Program(PLAYER, AT["PLAYER"], dict(
        fields, **REGISTERS, TURN=4*TURN_WAIT, RESULT=RESULT, DMA=0x80, DPCR=0xF0, GPU=0x810, MDEC=0x820,
        TABLES=AT["TABLES"], CODES=AT["CODES"], RUNS=AT["RUNS"], PICTURES=AT["PICTURES"], RING=AT["RING"],
        RING_BYTES=1 << int(re.search(r"MOVIE_RING_BYTES=1<<(\d+)", HEADER)[1])))
    turn = bytearray(turn)
    sleep = pack("<I", 12)
    if turn[4*TURN_WAIT:4*TURN_WAIT+32] != 8*sleep or len(turn) > AT["DESK"]:
        raise ValueError("the R3000A's worker has another layout")
    # While it waits for the next packet, it looks whether there is a film to show.
    look = Program(f"""
        lw    t7, WANT(zero)
        syscall
        bnez  t7, PLAYER
        syscall
        syscall
        syscall
        syscall
        syscall
    """, 4*TURN_WAIT, dict(WANT=DESK["want"], PLAYER=AT["PLAYER"]))
    turn[4*TURN_WAIT:4*TURN_WAIT+32] = look.bytes()
    image = bytearray(AT["CODES"]+8*len(moviecode.table()))
    parts = ((0, bytes(turn)), (AT["PLAYER"], code.bytes()), (AT["TABLES"], moviecode.decoder_tables()),
             (AT["CODES"], b"".join(pack("<2I", *entry) for entry in moviecode.table())))
    end = 0
    for at, raw in parts:
        if at < end:
            raise ValueError("the movie player does not fit its place")
        image[at:at+len(raw)] = raw
        end = at+len(raw)
    return bytes(image)
