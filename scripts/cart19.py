# SPDX-License-Identifier: Apache-2.0
"""Data for the v19 guest steering strip. No vehicle or player data is sampled here."""
from hashlib import sha256
from struct import pack


def add_images(out, manifest):
    def image(name, target, offset, data):
        (out / name).write_bytes(data)
        manifest["images"].append(dict(target_id=target, offset=offset, path=name,
                                       data_only=True, sha256=sha256(data).hexdigest()))

    # Quarter degrees, 0..45. Expand small high-speed inputs near centre.
    # 80*q/(q+45) places the locks at 64 pixels without a guest division.
    scale = bytes((80*q + (q+45)//2)//(q+45) for q in range(181))
    image("wheel.mbc3", "gameboy.mbc3_rom_128k", 0x4000, scale)

    # Slip magnitude in quarter degrees. Warn at 3.5 and 10.5 degrees.
    image("slip.mbc7", "gameboy.mbc7_rom_1m", 0x4000,
          bytes(0 if q < 14 else 1 if q < 42 else 2 for q in range(57)))
    # The virtual fixture rests two counts high on X and one low on Y.
    image("idle.tilt", "board.mbc7_tilt_input", 0, pack("<HH", 0x81d2, 0x81cf))

    # Three RGB triplets in R6 bank 1. Straight, sliding, high slip.
    image("wheel.prg", "nes.mmc3_prg_rom_256k", 0x2000,
          bytes.fromhex("70eaff ffca45 ff603c"))

    # Monochrome NES tiles in R0 pages 2/3. Each pair of equal rows
    # contains a single two-pixel run. The bottom mirrors the top.
    def tile(edge, middle):
        return bytes([edge]*2 + [middle]*4 + [edge]*2 + [0]*8)

    image("wheel.chr", "nes.mmc3_chr_rom_128k", 0x800,
          tile(0x18, 0x18) + tile(0x0c, 0x30) + tile(0x30, 0x0c))
