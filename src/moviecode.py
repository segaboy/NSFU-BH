# SPDX-License-Identifier: Apache-2.0
"""The code of the PlayStation's movie pictures: the run lengths and levels of
MPEG-1 (ISO 11172-2, table B.5c to B.5f), and the two tables that every
program gives to the motion decoder. movie.py builds the R3000A's lookup table
from it, and scripts/moviebank.py packs the pictures.
"""
from functools import lru_cache
from math import cos, floor, pi, sqrt
from struct import pack

END, ESCAPE = "10", "000001"
END_CODE = 0xFE00  # What the motion decoder takes for the end of a block.
LOOK = 13          # The bits that index the lookup table. No code is longer here. The rare ones that are escape.
# The codes for level 1, 2 and so on behind a run of so many zeros. The sign follows as one more bit.
CODES = {
    0: "11 0100 00101 0000110 00100110 00100001 0000001010 000000011101 000000011000 000000010011 000000010000",
    1: "011 000110 00100101 0000001100 000000011011",
    2: "0101 0000100 0000001011 000000010100",
    3: "00111 00100100 000000011100",
    4: "00110 0000001111 000000010010",
    5: "000111 0000001001",
    6: "000101 000000011110",
    7: "000100 000000010101",
    8: "0000111 000000010001",
    9: "0000101", 10: "00100111", 11: "00100011", 12: "00100010", 13: "00100000",
    14: "0000001110", 15: "0000001101", 16: "0000001000",
    17: "000000011111", 18: "000000011010", 19: "000000011001", 20: "000000010111", 21: "000000010110",
}
CODES = {(run, level): code for run, codes in CODES.items() for level, code in enumerate(codes.split(), 1)}
DIAGONAL = sorted(range(64), key=lambda i: (i//8+i % 8, i % 8 if (i//8+i % 8) % 2 == 0 else i//8))
STEPS = (2, 16, 19, 22, 26, 27, 29, 34, 16, 16, 22, 24, 27, 29, 34, 37, 19, 22, 26, 27, 29, 34, 34, 38,
         22, 22, 26, 27, 29, 34, 37, 40, 22, 26, 27, 29, 32, 35, 40, 48, 26, 27, 29, 32, 35, 40, 48, 58,
         26, 27, 29, 34, 38, 46, 56, 69, 27, 29, 35, 38, 46, 56, 69, 83)


def decoder_tables():
    """The steps for brightness and color, in the diagonal order, and the waves of the transform."""
    steps = bytes(STEPS[i] for i in DIAGONAL)
    waves = [floor(32768*(cos((2*x+1)*u*pi/16) if u else sqrt(.5))) for u in range(8) for x in range(8)]
    return steps*2+pack("<64h", *waves)


def word(run, level):
    """A run and a level as the motion decoder reads them."""
    return run << 10 | level & 1023


@lru_cache
def table():
    """For the next 13 bits, the one or two codes that they begin with, and what the player has to know:
    the length of both, above eight bits the bytes that they give, bit 30 for an escape and bit 31 for
    everything but a plain code."""
    plain = {code+sign: word(run, -level if sign == "1" else level)
             for (run, level), code in CODES.items() for sign in "01"}
    special = 1 << 31

    def first(bits):
        for length in range(2, min(len(bits), LOOK)+1):
            if bits[:length] in plain:
                return length, plain[bits[:length]]
        return 0, 0
    rows = []
    for index in range(1 << LOOK):
        bits = format(index, f"0{LOOK}b")
        if bits.startswith(ESCAPE):
            rows.append((0, len(ESCAPE) | 1 << 30 | special))
            continue
        length, one = first(bits)
        if not length:  # The end of a block, and what no picture has.
            rows.append((END_CODE, len(END) | 2 << 8 | special))
            continue
        more, two = first(bits[length:])
        if bits[length:].startswith(END):
            rows.append((one | END_CODE << 16, length+len(END) | 4 << 8 | special))
        elif more:
            rows.append((one | two << 16, length+more | 4 << 8))
        else:
            rows.append((one, length | 2 << 8))
    return tuple(rows)
