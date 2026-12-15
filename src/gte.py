# SPDX-License-Identifier: Apache-2.0
"""R3000A turn-worker fragment for the local GTE lighting channel."""


def emit_gpf(hold=False):
    """Read debiased bend in t3. Return lamp brightness in t7 bits 5:4.

    Red intensity uses the GTE's saturating color conversion. Green and blue
    stay zero after reset. The R3000A computes its own speed penalty separately.
    Holding this output preserves the full command stream and instruction cost.
    """
    return [
        0x488B4000,  # MTC2 t3, IR0
        0x240D0140,  # ADDIU t5, zero, 320 (20 red levels per unit, Q4)
        0x488D4800,  # MTC2 t5, IR1
        0, 0,        # separate the final transfer from the command
        0x4B90043D,  # GPF sf=0, lm=1
        0x480FB000,  # MFC2 t7, RGB2
        0,           # load delay
        0x000F7882,  # SRL t7, t7, 2
        0x31EF0000 | (0 if hold else 0x30),
    ]
