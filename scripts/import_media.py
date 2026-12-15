"""Read-only NFSU media import. No setup, installer script, or game code is executed."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import zlib

if __package__:
    from .convert import chunks, unpack
else:
    from convert import chunks, unpack


BASE = Path(__file__).resolve().parents[2]
ISO_BYTES = 856_147_968
ISO_SHA256 = "abc470718efcd2d4b20fb3b7414199ed268c399115e91551aea70bfd59500e81"
STAGE = {
    "SETUP.EXE": "d3545e8e7bdb2c19f22b27187d617517f636fdb74dfa61c1d7a4910d7986d918",
    "SETUP-1.BIN": "d71afd6d3d6308c212f6595dec496840c6a61e0b93a600255258670c3b1454e3",
    "SETUP-2.BIN": "e1147057f40ba3540a085049899ffc297cdabedc7956b6212d125006b5349655",
}
ASSET_TYPES = {
    "cars": {".bin"},
    "tracks": {".bin", ".lzc", ".bun"},
    "frontend": {".bin", ".lzc", ".bun"},
    "global": {".bin", ".lzc", ".bun"},
    "languages": {".bin"},
    "fx": {".efx"},
    "movies": {".mad"},
    "sound": {".abk", ".a1c", ".csi"},
    "sndstreams": {".ast"},
    "speechstreams": {".ast"},
}
MIB = 1 << 20
LOCATION = struct.Struct("<IIIQQQ20sQIIH")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def asset_path(raw):
    """Validate selected package paths as Windows names even on non-Windows hosts."""
    parts = raw.replace("\\", "/").split("/")
    if parts[0].lower() not in ASSET_TYPES:
        return None
    require(2 <= len(parts) <= 8 and len(raw) <= 240, "invalid asset path depth or length")
    for part in parts:
        require(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}", part)
                and not part.endswith(".")
                and not re.fullmatch(r"(?i)(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", part),
                f"unsafe asset path {raw!r}")
    path = Path(*parts)
    return path if path.suffix.lower() in ASSET_TYPES[parts[0].lower()] else None


def no_link(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            f"links and reparse points are not allowed here: {path}")
    require(stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode), f"not an ordinary path: {path}")


def private_root(path):
    path = Path(os.path.abspath(path))
    for p in (path, *path.parents):
        no_link(p)
        require(not (p / ".git").exists(), f"place the private media cache outside Git: {path}")
    path.mkdir(exist_ok=True, parents=True)
    return path


def output(root, relative):
    path = root / relative
    require(path.is_relative_to(root) and ".." not in relative.parts, "cache path escaped root")
    for p in reversed([path, *path.parents[:len(relative.parts) - 1]]):
        no_link(p)
    path.parent.mkdir(exist_ok=True, parents=True)
    return path


def digest(path, algo="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algo).hexdigest()


def write_verified(path, blocks, size, algo, expected):
    """Never expose a partially decoded file. A stale private cache may be repaired."""
    if path.is_file() and path.stat().st_size == size and digest(path, algo) == expected:
        return False
    h = hashlib.new(algo)
    count = 0
    tmp = tempfile.NamedTemporaryFile(delete=False, dir=path.parent)
    try:
        with tmp:
            for b in blocks:
                count += len(b)
                require(count <= size, f"oversized asset: {path.name}")
                tmp.write(b)
                h.update(b)
        require(count == size and h.hexdigest() == expected, f"failed {algo} or size: {path.name}")
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return True


def read_exact(f, n):
    b = f.read(n)
    require(len(b) == n, "truncated input")
    return b


def sectors(f, count):
    while count:
        part = read_exact(f, min(count, MIB))
        count -= len(part)
        yield part


def iso_root(f, length):
    """Single-sector ISO 9660 root for the supported distribution, no mount required."""
    f.seek(16 * 2048)
    pvd = read_exact(f, 2048)
    require(pvd[:7] == b"\x01CD001\x01", "missing ISO 9660 primary descriptor")
    root = int.from_bytes(pvd[158:162], "little") * 2048
    size = int.from_bytes(pvd[166:170], "little")
    require(68 <= size <= 2048 and root + size <= length, "invalid ISO root")
    f.seek(root)
    records = read_exact(f, size)
    files = {}
    while records:
        n = records[0]
        require(34 <= n <= len(records) and 0 < records[32] <= n - 33, "invalid ISO record")
        name = records[33:33 + records[32]].decode("ascii")
        if name not in ("\0", "\1"):
            require(name in STAGE and name not in files and records[25] == 0, "unexpected ISO entry")
            start = int.from_bytes(records[2:6], "little") * 2048
            count = int.from_bytes(records[10:14], "little")
            require(count > 0 and start + count <= length, f"bad ISO extent for {name}")
            files[name] = (start, count)
        records = records[n:]
    require(files.keys() == STAGE.keys(), "installer is incomplete")
    return files


def stage_iso(source, cache, list_only=False):
    require(source.stat().st_size == ISO_BYTES and digest(source) == ISO_SHA256,
            "unrecognized image size or SHA-256, use --data-dir for another edition")
    print(f"Verified ISO SHA-256: {ISO_SHA256}")
    with source.open("rb") as f:
        for name, (start, count) in iso_root(f, ISO_BYTES).items():
            print(f"  {name}  {count:,} bytes")
            if not list_only:
                f.seek(start)
                write_verified(output(cache, Path("installer", name)), sectors(f, count),
                               count, "sha256", STAGE[name])


def lz_blocks(stream, max_bytes):
    """Decode one Inno raw LZMA1 member under explicit memory and output limits."""
    decoder = None
    for block in stream:
        if decoder is None:
            require(len(block) >= 5 and block[0] == 0x5D, "unsupported LZMA properties")
            dictionary = int.from_bytes(block[1:5], "little")
            require(4096 <= dictionary <= 8 * MIB, "invalid LZMA dictionary")
            decoder = lzma.LZMADecompressor(format=lzma.FORMAT_RAW, filters=[
                dict(id=lzma.FILTER_LZMA1, dict_size=dictionary, lc=3, lp=0, pb=2)])
            block = block[5:]
        require(not decoder.eof, "data after LZMA stream")
        while True:
            chunk = decoder.decompress(block, max_length=min(MIB, max_bytes + 1))
            max_bytes -= len(chunk)
            require(max_bytes >= 0, "LZMA output exceeds declared size")
            yield chunk
            if decoder.eof or decoder.needs_input:
                break
            block = b""
    require(decoder and decoder.eof and not decoder.unused_data, "incomplete or trailing LZMA data")


def header_block(f):
    crc, length, compressed = struct.unpack("<IIB", read_exact(f, 9))
    require(crc == zlib.crc32(struct.pack("<IB", length, compressed)), "invalid Inno header CRC")
    require(4 < length < MIB and compressed in (0, 1), "bad Inno header")
    blocks = []
    while length:
        require(length > 4, "invalid Inno block length")
        expected = int.from_bytes(read_exact(f, 4), "little")
        block = read_exact(f, min(4096, length - 4))
        require(zlib.crc32(block) == expected, "invalid Inno block CRC")
        blocks.append(block)
        length -= 4 + len(block)
    return b"".join(lz_blocks(blocks, 2 * MIB) if compressed else blocks)


def directory(installer):
    # Only valid for the SHA-256 pinned Inno 5.5.7 Unicode layout. Its file table
    # has one app path per data location, empty component fields and a fixed tail.
    with (installer / "SETUP.EXE").open("rb") as f:
        f.seek(0x1DA00)
        require(read_exact(f, 64).rstrip(b"\0") == b"Inno Setup Setup Data (5.5.7) (u)",
                "unsupported installer format")
        meta, table = header_block(f), header_block(f)
    prefix = "{app}\\".encode("utf-16-le")
    pos = meta.find(prefix) - 4
    require(pos > 0 and len(table) == 543 * LOCATION.size, "unexpected installer table")
    used = set()
    for i, record in enumerate(LOCATION.iter_unpack(table)):
        n, = struct.unpack_from("<I", meta, pos)
        pos += 4
        require(12 < n <= 512 and n % 2 == 0 and meta.startswith(prefix, pos)
                and pos + n + 79 <= len(meta), "invalid filename field")
        relative = asset_path(meta[pos + len(prefix):pos + n].decode("utf-16-le"))
        require(struct.unpack_from("<I", meta, pos + n + 52)[0] == i, "bad location index")
        pos += n + 79
        if relative is None:
            continue
        key = relative.as_posix().lower()
        require(key not in used, "duplicate data path")
        used.add(key)
        first, last, offset, skip, raw, packed, sha1, _, _, _, flags = record
        require(0 <= first <= last <= 1 and offset >= 12 and skip == 0
                and flags == 0x80 and raw <= 160 * MIB and 5 < packed <= 160 * MIB,
                f"unsupported data member: {relative}")
        yield relative, raw, sha1.hex(), (first, last, offset, packed)


def compressed_blocks(installer, first, last, offset, packed):
    for index in range(first, last + 1):
        path = installer / f"SETUP-{index + 1}.BIN"
        size = path.stat().st_size
        with path.open("rb") as f:
            require(read_exact(f, 12) == b"idska32\x1a" + struct.pack("<I", size),
                    f"invalid slice header: {path.name}")
            if index == first:
                f.seek(offset)
                require(read_exact(f, 4) == b"zlb\x1a", "missing compressed data")
            count = min(size - f.tell(), packed)
            require(count > 0, "invalid compressed data range")
            yield from sectors(f, count)
            packed -= count
    require(packed == 0, "incomplete multi-slice data")


def extract(cache):
    installer = cache / "installer"
    items = list(directory(installer))
    total = sum(raw for _, raw, _, _ in items)
    require(total <= 2 * 1024 * MIB, "expanded data exceeds budget")
    data = cache / "data"
    if data.exists():
        expected = {item[0] for item in items}
        require(all(rel in expected for rel in discover(data)),
                "unexpected assets in private cache, select a fresh --cache directory")
    written = 0
    for relative, raw, sha1, location in items:
        target = output(cache, Path("data") / relative)
        blocks = compressed_blocks(installer, *location)
        written += write_verified(target, lz_blocks(blocks, raw), raw, "sha1", sha1)
    print(f"Verified {len(items)} data files, {written} written, {total:,} bytes")
    return data


def count_streams(raw):
    """Check SCHl/SCEl boundaries in EA stream banks without playing audio."""
    pos = count = blocks = 0
    active = False
    while pos < len(raw):
        if not active and raw[pos] == 0:
            pos += 1
            continue
        require(pos + 8 <= len(raw), "truncated stream record")
        tag, n = struct.unpack_from("<4sI", raw, pos)
        require(8 <= n <= len(raw) - pos, "bad stream record size")
        if not active:
            require(tag == b"SCHl" and n >= 12, "missing SCHl header")
            blocks = 0
            active = True
        elif tag == b"SCEl":
            require(blocks, "empty stream")
            count += 1
            active = False
        else:
            require(tag in (b"SCCl", b"SCDl") and n >= 12, "bad stream body")
            blocks += int(tag == b"SCDl")
        pos += n
    require(count and not active, "missing complete audio stream")
    return count


def inspect_asset(path, raw):
    suffix = path.suffix.lower()
    if not raw:
        return {"placeholder": True}
    if suffix == ".ast":
        return {"streams": count_streams(raw)}
    tags = {".mad": b"MADk", ".abk": b"ABKC", ".a1c": b"A1CL", ".csi": b"MOIR"}
    if suffix in tags:
        require(len(raw) >= 8 and raw[:4] == tags[suffix], "bad media header")
        return {"magic": tags[suffix].decode("ascii")}
    if suffix == ".efx":
        return {}  # Count and hash only. Never load effects in a host graphics API.
    data = unpack(raw)
    info = Counter()
    names = {0x80134010: "solids", 0x80034100: "sections", 0xB3300000: "texture_packs",
             0x30210: "frontend_packages"}
    for tag, a, b in chunks(data, recursive=True):
        if tag in names:
            info[names[tag]] += 1
        elif tag == 0x34600:
            start = (a + 15) & ~15
            require(b >= start and (b - start) % 0xC90 == 0, "bad CarTypeInfo table")
            info["car_records"] += (b - start) // 0xC90
            for pos in range(start, b, 0xC90):
                if data[pos:pos + 32].partition(b"\0")[0] == b"RX7":
                    info["rx7_records"] += 1
        elif tag == 0x34149:
            info["path_nodes"] += (b - a) // 20
        elif tag == 0x30201:
            require(b - a >= 0x218 and data[a + 0x200:a + 0x204] == b"FNTF", "bad font")
            n, flags = struct.unpack_from("<HI", data, a + 0x20A)
            table, = struct.unpack_from("<I", data, a + 0x214)
            require(flags & 0x40000 and table + n * 16 <= b - a - 0x200, "bad glyph table")
            info["fonts"] += 1
    if re.fullmatch(r"TRACKB\d+\.LZC", path.name.upper()):
        sizes = {tag: b - a for tag, a, b in chunks(data) if 0x34130 <= tag <= 0x34134}
        require(len(sizes) == 5 and sizes[0x34132] >= 32, "missing collision data")
        require(info["path_nodes"] >= 2, "missing track path")
        info["collision_polygons"] = sizes[0x34132] // 32
    if path.name.lower() == "geometry.bin":
        require(info["solids"], "no vehicle solids")
    return dict(info)


def discover(root):
    """Bound directory traversal. Do not follow links out of a supplied installation."""
    no_link(root)
    require(root.is_dir(), f"expected game data folder: {root}")
    todo = [root]
    budget = 20_000
    seen = set()
    while todo:
        current = todo.pop()
        for p in current.iterdir():
            budget -= 1
            require(budget >= 0, "too many directory entries")
            if current == root and p.name.lower() not in ASSET_TYPES:
                continue
            no_link(p)
            rel = p.relative_to(root)
            require(len(rel.parts) <= 8, "excessively deep data directory")
            key = rel.as_posix().lower()
            require(key not in seen, f"duplicate path: {rel}")
            seen.add(key)
            if p.is_dir():
                todo.append(p)
            elif asset_path(rel.as_posix()):
                yield rel


def inventory(root, image=False):
    files = {}
    counts = Counter()
    total = 0
    for rel in sorted(discover(root), key=lambda p: p.as_posix().lower()):
        p = root / rel
        size = p.stat().st_size
        total += size
        require(size <= 160 * MIB and total <= 3 * 1024 * MIB, f"asset budget exceeded: {rel}")
        with p.open("rb") as f:
            raw = read_exact(f, size)
            require(not f.read(1), f"changed while reading: {rel}")
        try:
            info = inspect_asset(rel, raw)
        except (ValueError, struct.error) as e:
            raise ValueError(f"{rel}: {e}") from e
        files[rel.as_posix()] = {"bytes": size, "sha256": hashlib.sha256(raw).hexdigest(), **info}
        if size:
            counts[rel.parts[0].lower()] += 1
    keys = {key.lower(): row for key, row in files.items()}
    required = {"cars/rx7/geometry.bin": "solids", "global/globalb.bun": "rx7_records",
                "tracks/trackb1001.lzc": "collision_polygons",
                "tracks/streaml1ra.bun": "sections"}
    missing = [key for key, field in required.items() if not keys.get(key, {}).get(field)]
    require(not missing, "missing or empty first-drive assets: " + ", ".join(missing))
    optional = {"cars/rx7/textures.bin": "texture_packs", "tracks/tex1001track.bin": "texture_packs",
                "global/globala.bun": "fonts", "frontend/frontb.lzc": "frontend_packages",
                "languages/english.bin": "fonts", "sndstreams/strm_music_ug0_mb.ast": "streams"}
    unavailable = [key for key, field in optional.items() if not keys.get(key, {}).get(field)]
    return {
        "schema": 1,
        "source": {"iso_sha256": ISO_SHA256, "installer": "Inno Setup 5.5.7 (u)",
                   "package_version": "1.4", "region": "Europe", "language": "English UK"}
        if image else {"edition": "unverified directory override"},
        "bytes": total,
        "nonempty": dict(counts),
        "missing_categories": sorted(set(ASSET_TYPES) - counts.keys()),
        "unavailable_reference_assets": unavailable,
        "geometry_folders": sorted(k.split("/")[1] for k in files
                                   if k.lower().endswith("/geometry.bin") and files[k].get("solids")),
        "routes": sorted(k[13:-4] for k in keys if re.fullmatch(r"tracks/trackb\d+\.lzc", k)
                         and keys[k].get("collision_polygons")),
        "files": files,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--iso", type=Path, default=BASE / "NFSUNDERGROUND.ISO")
    source.add_argument("--data-dir", type=Path, help="read a different installation in place")
    parser.add_argument("--cache", type=Path, default=BASE / ".nsfu-bh-local" / "media")
    parser.add_argument("--list-only", action="store_true", help="verify and list ISO without writes")
    args = parser.parse_args(argv)
    try:
        if args.list_only:
            require(not args.data_dir, "--list-only requires an ISO")
            stage_iso(args.iso, None, list_only=True)
            return
        if args.data_dir:
            require(not args.cache.resolve().is_relative_to(args.data_dir.resolve()),
                    "choose a cache outside the supplied data directory")
        cache = private_root(args.cache)
        if args.data_dir:
            data = Path(os.path.abspath(args.data_dir))
            name = "directory-inventory.json"
        else:
            stage_iso(args.iso, cache)
            data = extract(cache)
            name = "inventory.json"
        report = inventory(data, image=not args.data_dir)
        raw = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode()
        checksum = hashlib.sha256(raw).hexdigest()
        target = output(cache, Path(name))
        write_verified(target, [raw], len(raw), "sha256", checksum)
        print(f"Data directory: {data}")
        print(f"{len(report['geometry_folders'])} geometry folders, {len(report['routes'])} route files")
        if report["missing_categories"]:
            print("Unavailable: " + ", ".join(report["missing_categories"]))
        if report["unavailable_reference_assets"]:
            print("Unavailable reference assets: " + ", ".join(report["unavailable_reference_assets"]))
        print(f"Inventory: {target}\nSHA-256: {checksum}")
    except (OSError, ValueError, struct.error, lzma.LZMAError) as e:
        parser.exit(2, f"Media import failed: {e}\n")


if __name__ == "__main__":
    main()
