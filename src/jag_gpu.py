# SPDX-License-Identifier: Apache-2.0
"""TOM local-RAM firmware for the Jaguar traffic worker."""

from struct import pack

RAM = 0xF03000
EXCHANGE = RAM + 0xF00
CTRL = 0xF02114


def assemble(held=False, urban=False, uncut=False):
    """Run one request, retain the accepted displacement in R7, self-stop."""
    words = []

    def op(code, a, b):
        if not 0 <= code < 64 or not 0 <= a < 32 or not 0 <= b < 32:
            raise ValueError("invalid Jaguar instruction field")
        words.append((code << 10) | (a << 5) | b)

    def movei(value, register):
        op(0x26, 0, register)
        words.extend((value & 65535, value >> 16))  # low half first

    # Big-endian local long word [request, tagged reply, raw result, zero].
    movei(EXCHANGE, 1)
    op(0x29, 1, 2)         # LOAD (R1),R2
    movei(0xC0, 5)
    op(0x22, 2, 3)         # MOVE R2,R3
    op(0x19, 24, 3)        # SHRQ #24,R3
    op(0x22, 3, 4)
    op(0x09, 5, 4)         # AND R5,R4 (phase tag)
    movei(0x3F, 5)
    op(0x09, 5, 3)         # AND R5,R3 (biased bend)
    op(0x22, 3, 6)
    op(0x02, 1, 6)         # ADDQ #1,R6
    op(0x19, 6, 6)
    op(0x06, 1, 6)         # SUBQ #1,R6. All ones unless paused (63).

    if urban:
        # For a geometry packet, convert two absolute bend samples to a
        # quadratic visibility cut, saturating at seven. Keep traffic state.
        op(0x22, 4, 9)
        op(0x19, 6, 9)
        op(0x02, 1, 9)
        op(0x19, 2, 9)
        op(0x06, 1, 9)     # R9 is all ones for traffic, zero for geometry
        op(0x09, 9, 6)     # retain R7 while evaluating road visibility
        op(0x22, 3, 8)
        op(0x23, 7, 10)
        op(0x09, 10, 8)
        op(0x22, 3, 10)
        op(0x19, 3, 10)
        op(0x00, 10, 8)    # R8 = near + far
        op(0x10, 8, 8)
        op(0x02, 8, 8)
        op(0x18, 31, 8)
        op(0x20, 0, 8)
        op(0x19, 8 if uncut else 5, 8)  # Hold keeps the same GPU instruction count.

    # Debias, square, round and clamp to seven lateral steps.
    op(0x06, 1, 3)
    op(0x20, 0, 3)         # SAT8 R3 also clamps reset to zero
    op(0x10, 3, 3)         # MULT R3,R3
    op(0x02, 8, 3)
    op(0x18, 32-1, 3)      # SHLQ #1,R3
    op(0x20, 0, 3)
    op(0x19, 5, 3)         # SHRQ #5,R3
    op(0x09, 6, 3)
    op(0x0C, 0, 6)         # NOT R6
    op(0x09, 6, 7)         # preserve R7 only during pause
    op(0x0A, 7, 3)         # OR R7,R3
    op(0x23, 0 if held else 7, 5)
    op(0x09, 5, 3)         # hold masks only the published displacement
    op(0x22, 3, 7)
    if urban:
        op(0x09, 9, 3)
        op(0x0C, 0, 9)
        op(0x09, 9, 8)
        op(0x0A, 8, 3)
    op(0x0A, 3, 4)
    op(0x18, 32-16, 4)
    op(0x18, 32-8, 3)
    op(0x0A, 4, 2)
    op(0x0A, 3, 2)
    op(0x2F, 1, 2)         # STORE R2,(R1)
    movei(CTRL, 0)
    op(0x23, 0, 6)
    op(0x2F, 0, 6)         # STORE R6,(R0), clear GPUGO
    op(0x39, 0, 0)         # safe trailing prefetch
    op(0x39, 0, 0)

    image = pack(">" + "H" * len(words), *words)
    if RAM + len(image) > EXCHANGE:
        raise ValueError("TOM image overlaps exchange")
    return image
