# SPDX-License-Identifier: Apache-2.0
"""Read private Underground PC texture packs and decode individual mip levels.

Layout reference: Michael Malura's re-nfsu, Apache-2.0. Adapted for bounded
Python conversion, per-record decompression and Pillow RGBA output.
"""
from dataclasses import dataclass, field
from pathlib import Path
import struct

from PIL import Image

if __package__:
    from .convert import MAX_BYTES, aligned, chunks, require, solid_key, unpack
else:
    from convert import MAX_BYTES, aligned, chunks, require, solid_key, unpack


_BCN = {b"DXT1": 1, b"DXT3": 2, b"DXT5": 3}
_BGRA = struct.pack("<I", 21)
_P8 = struct.pack("<I", 41)


def _size(fmt, w, h):
    if fmt in _BCN:
        return ((w + 3) // 4) * ((h + 3) // 4) * (8 if fmt == b"DXT1" else 16)
    require(fmt in (_BGRA, _P8), f"unsupported PC texture format {fmt!r}")
    return w * h * (4 if fmt == _BGRA else 1)


@dataclass(frozen=True)
class Texture:
    name: str
    key: int
    pack: str
    width: int
    height: int
    fmt: bytes
    sizes: tuple
    offset: int
    palette: int
    compressed: int
    alpha: int      # What its transparency is for: 0 nothing, 1 holes, 2 soft edges.
    blend: int      # Not zero if it lies over what is behind it.
    raw: bytes = field(repr=False, compare=False)

    @property
    def adds_light(self):
        """Whether the game adds this picture to what is behind it, as with neon, lit windows and glows."""
        return self.blend == 2

    def image(self, mip=0):
        """Decode one mip into a new top-left-origin RGBA Pillow image."""
        require(isinstance(mip, int) and 0 <= mip < len(self.sizes), "invalid mip level")
        size = max(1, self.width >> mip), max(1, self.height >> mip)
        raw, base, palette = self.raw, self.offset, self.palette
        if self.compressed:
            raw = unpack(raw[base:base + self.compressed])
            base = 0
        offset = base + sum(self.sizes[:mip])
        pixels = raw[offset:offset + self.sizes[mip]]
        if self.fmt in _BCN:
            return Image.frombytes("RGBA", size, pixels, "bcn", _BCN[self.fmt])
        if self.fmt == _BGRA:
            return Image.frombytes("RGBA", size, pixels, "raw", "BGRA")
        image = Image.frombytes("P", size, pixels)
        image.putpalette(raw[palette:palette + 1024], "BGRA")
        return image.convert("RGBA")


def _pack(raw, start, end):
    fields = {}
    for tag, a, b in chunks(raw, start, end, recursive=True):
        if tag in (0x33310001, 0x33310002, 0x33310003, 0x33310004, 0x33310005,
                   0x33320001, 0x33320002):
            require(tag not in fields, f"duplicate texture field {tag:#x}")
            fields[tag] = (a, b)
    head, limit = fields.get(0x33310001, (0, 0))
    require(head + 100 <= limit, "missing texture pack header")
    pack = raw[head + 4:head + 32].partition(b"\0")[0].decode("ascii")
    node, stop = fields.get(0x33320001, (0, 0))
    require(node + 16 <= stop and raw[node + 12:node + 16] == raw[head + 96:head + 100],
            "mismatched texture pack data")
    a, b = fields.get(0x33310004, (0, 0))
    g, h = fields.get(0x33310005, (0, 0))
    count, padding = divmod(b - a, 124)
    require(a and g and not padding and count <= 65536 and h - g == count * 32,
            "invalid texture tables")
    hashes, hashes_end = fields.get(0x33310002, (0, 0))
    require(not hashes or hashes_end - hashes == count * 8, "invalid texture hash table")
    c, d = fields.get(0x33310003, (0, 0))
    require(not c or d - c == count * 20, "invalid compressed texture table")
    data, last = fields.get(0x33320002, (0, 0))
    base = aligned(data, 128)
    if count == 0:
        # Several traffic and equipment packs are intentionally empty.
        require(data and base == last, "invalid empty texture pack")
        return
    require(base < last, "missing texture pack payload")
    for i, pos in enumerate(range(a, b, 124)):
        key, = struct.unpack_from("<I", raw, pos + 36)
        name = raw[pos + 12:pos + 36].partition(b"\0")[0].decode("ascii")
        require(name and (len(name) >= 23 or solid_key(name.encode("ascii")) == key),
                "texture name and hash disagree")
        require(not hashes or struct.unpack_from("<I", raw, hashes + i * 8)[0] == key,
                "texture hash table mismatch")
        fmt = raw[g + 32 * i + 20:g + 32 * i + 24]
        width, height, mips = struct.unpack_from("<HH6xB", raw, pos + 68)
        alpha, blend = raw[pos + 85:pos + 87]
        require(0 < width <= 4096 and 0 < height <= 4096 and
                1 <= mips <= max(width, height).bit_length(), "invalid texture dimensions")
        offset, palette, length, pal_length, first = struct.unpack_from("<5I", raw, pos + 48)
        sizes = tuple(_size(fmt, max(1, width >> k), max(1, height >> k)) for k in range(mips))
        require(length == sum(sizes) and first == sizes[0], "invalid texture size")
        require(pal_length == (1024 if fmt == _P8 else 0), "invalid palette size")
        compressed = 0
        if c:
            mapped, p, compressed = struct.unpack_from("<III", raw, c + i * 20)
            require(key == mapped and base <= p and compressed >= 16 and p + compressed <= last
                    and raw[p:p + 4] == b"JDLZ", "invalid compressed texture entry")
            bound, packed = struct.unpack_from("<II", raw, p + 8)
            require(packed == compressed and
                    length <= bound <= min(MAX_BYTES, aligned(length, 128) + pal_length),
                    "invalid compressed texture sizes")
            palette -= offset
            offset = p
            require(not pal_length or palette >= length, "palette overlaps compressed texture")
        else:
            offset += base
            palette += base
            bound = last
            require(offset + length <= bound, "texture exceeds pack")
            require(not pal_length or palette >= offset + length or palette + pal_length <= offset,
                    "palette overlaps texture")
        require(not pal_length or 0 <= palette <= bound - pal_length, "palette exceeds pack")
        yield Texture(name, key, pack, width, height, fmt, sizes, offset, palette, compressed, alpha, blend, raw)


class TextureIndex:
    """First source wins if multiple packs expose the same key."""

    def __init__(self, data, sources):
        root = Path(data).resolve(strict=True)
        self.by_hash = {}
        self.by_name = {}
        if isinstance(sources, (str, Path)):
            sources = [sources]
        for source in sources:
            path = (root / source).resolve(strict=True)
            require(path.is_relative_to(root) and path.is_file(), "invalid texture source")
            if not path.stat().st_size:
                continue  # The game has empty files for tracks without textures of their own.
            with path.open("rb") as stream:
                raw = unpack(stream.read(MAX_BYTES + 1))
            for tag, start, end in chunks(raw, recursive=True):
                if tag == 0xb3300000:
                    for record in _pack(raw, start, end):
                        self.by_hash.setdefault(record.key, record)
                        self.by_name.setdefault(record.name, record)
        self.names = tuple(self.by_name)

    def lookup(self, key):
        if isinstance(key, str):
            # Long names are truncated in the 24-byte descriptor. Check the
            # original full-name hash first, then accept stored display names.
            return self.by_hash.get(solid_key(key.encode("ascii"))) or self.by_name.get(key)
        return self.by_hash.get(key)

    def get(self, key, mip=0):
        entry = self.lookup(key)
        return None if entry is None else entry.image(mip)

    def require(self, key, mip=0):
        image = self.get(key, mip)
        require(image is not None, f"missing texture {key!r}")
        return image
