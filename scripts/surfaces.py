"""Private road tile conversion for NSFU-BH's PS1 GPU.

Adapted the asset record layout from Michael Malura's re-nfsu (Apache-2.0).
Changed to select one road mesh material, decode one DXT3 mip on the CPU
offline and transfer a 64 x 64, BGR555 little-endian tile to the guest.
"""
import hashlib
from pathlib import Path
import struct
import tempfile

if __package__:
    from .convert import MAX_BYTES, TRACKS, aligned, chunks, require, rgb, solid_key, unpack
else:
    from convert import MAX_BYTES, TRACKS, aligned, chunks, require, rgb, solid_key, unpack

TILE = b"RDP_INTERSECTMIDTILE"
SIDE = 64


def decode_mip(raw):
    """Decode DXT3 color blocks, dropping the separate four-bit alpha plane."""
    require(len(raw) == SIDE * SIDE, "incorrect DXT3 mip size")
    out = bytearray(SIDE * SIDE * 2)

    def expand(color):
        r, g, b = color >> 11, (color >> 5) & 63, color & 31
        return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)

    for i, (a, b, selectors) in enumerate(struct.iter_unpack("<8xHHI", raw)):
        first, second = expand(a), expand(b)
        colors = [rgb(*first), rgb(*second)]
        for weight in (2, 1):
            colors.append(rgb(*((weight * x + (3 - weight) * y + 1) // 3
                                for x, y in zip(first, second))))
        y, x = divmod(i, SIDE // 4)
        for j in range(16):
            row, col = divmod(j, 4)
            pixel = (4 * y + row) * SIDE + 4 * x + col
            # A zero texel is transparent on PS1. Preserve opaque black using bit 15.
            struct.pack_into("<H", out, 2 * pixel, colors[selectors & 3] or 0x8000)
            selectors >>= 2
    return bytes(out)


def road_tile(raw, meta):
    key = solid_key(TILE)
    for tag, start, end in chunks(raw, recursive=True):
        if tag != 0xb3300000:
            continue
        fields = {t: (a, b) for t, a, b in chunks(raw, start, end, recursive=True)}
        head, limit = fields.get(0x33310001, (0, 0))
        if limit < head + 100 or raw[head + 4:head + 32].partition(b"\0")[0] != b"TRACK":
            continue
        a, b = fields.get(0x33310004, (0, 0))
        gpu, gpu_end = fields.get(0x33310005, (0, 0))
        count, padding = divmod(b - a, 124)
        require(not padding and count <= 65536 and gpu_end - gpu == 32 * count, "invalid texture tables")
        for i in range(count):
            pos = a + i * 124
            if struct.unpack_from("<I", raw, pos + 36)[0] != key:
                continue
            require(raw[pos + 12:pos + 36].partition(b"\0")[0] == TILE, "road texture name mismatch")
            fmt = raw[gpu + 32 * i + 20:gpu + 32 * i + 24]
            offset, n = struct.unpack_from("<I4xI", raw, pos + 48)
            width, height, mips = struct.unpack_from("<HH6xB", raw, pos + 68)
            require(fmt == b"DXT3" and width == height == 512 and 4 <= mips <= 10,
                    "expected a 512-square DXT3 road texture with mipmaps")
            sizes = [max(4, width >> j) ** 2 for j in range(mips)]
            node, stop = fields.get(0x33320001, (0, 0))
            require(node + 16 <= stop and raw[node + 12:node + 16] == raw[head + 96:head + 100],
                    "mismatched texture pack data")
            data, last = fields.get(0x33320002, (0, 0))
            base = aligned(data, 128) + offset
            require(n == sum(sizes) and base + n <= last, "road texture exceeds its pack")
            m = base + sum(sizes[:3])
            meta.update(texture=TILE.decode("ascii"), texture_hash=f"{key:08x}", source_size=[width, height],
                        source_format="DXT3", mip=3, source_mips=mips, pack="TRACK")
            return decode_mip(raw[m:m + sizes[3]])
    raise ValueError("missing TRACK road surface in STREAML1RA.BUN")


def fixture_tile():
    # Original training surface. Commercial imports never substitute this tile.
    out = bytearray()
    seed = 0x713BC4
    for y in range(SIDE):
        for x in range(SIDE):
            seed = (1664525 * seed + 1013904223) & 0xffffffff
            v = 38 + (seed >> 28) + (8 if x in (14, 15, 43, 44) else 0)
            out.extend(struct.pack("<H", rgb(v, v + 3, v + 29)))
    return bytes(out)


def bake(data, track, out):
    out = Path(out).absolute()
    require(out.suffix == ".bin" and not out.is_symlink(), "select a regular .bin destination")
    meta = dict(width=SIDE, height=SIDE, format="BGR555_LE", fixture=data is None)
    if data is None:
        tile = fixture_tile()
    else:
        root = Path(data).resolve(strict=True)
        repo = Path(__file__).resolve().parents[1]
        require(type(track) is int and track in TRACKS, "unknown circuit")
        require(not out.resolve().is_relative_to(root), "write outside the input data directory")
        require(not out.resolve().is_relative_to(repo) or out.resolve().is_relative_to(repo / "out"),
                "choose a private surface destination")
        source = "Tracks/STREAML1RA.BUN"
        path = (root / source).resolve(strict=True)
        require(path.is_relative_to(root) and path.is_file(), "invalid track stream path")
        with path.open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        meta.update(track=track, source=source, source_sha256=hashlib.sha256(raw).hexdigest())
        tile = road_tile(unpack(raw), meta)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        fresh = Path(tmp) / out.name
        fresh.write_bytes(tile)
        fresh.replace(out)
    meta.update(bytes=len(tile), sha256=hashlib.sha256(tile).hexdigest())
    return meta
