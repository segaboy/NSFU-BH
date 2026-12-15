# PC textures and the nighttime background

The offline reader in [textures.py](../scripts/textures.py) uses the pack layout
described by Michael Malura's [re-nfsu at 7587ed4](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e).
See [NOTICE](../NOTICE) for attribution. The Python adaptation validates the
tables, decompresses individual images on demand and uses Pillow's native
block decoder. The original media and every derivative image stay private.

## Reading a texture

Use the imported data root containing Cars, Tracks and Global. Pass relative
filenames in lookup priority order. A new index reads each source once. One
entry holds a reference to its unpacked file and a descriptor for each mip.
The decoded image belongs to its caller.

```python
from scripts.textures import TextureIndex

index = TextureIndex(data, ["Tracks/STREAML1RA.BUN", "Global/GLOBALB.BUN"])
entry = index.lookup("RDP_INTERSECTMIDTILE")
road = index.require(entry.key, mip=3)
assert road.mode == "RGBA" and road.size == (64, 64)
```

`get` returns None for a missing texture. `require` raises ValueError.
`lookup` returns the descriptor or None. `by_hash` maps unsigned 32-bit
material keys to descriptors. `by_name` and `names` expose the stored names.
Archives truncate long names after 23 bytes, so a name may describe multiple
keys. Use the full case-sensitive ASCII name or the key from the mesh material
when selecting a specific variant. Repeated keys use the first source.

| PC storage | Conversion |
| --- | --- |
| DXT1 | BC1 including transparent selectors |
| DXT3 | BC2 with explicit four-bit alpha |
| DXT5 | BC3 with interpolated alpha |
| D3DFMT_A8R8G8B8 | Four bytes per pixel in BGRA order |
| D3DFMT_P8 | Eight-bit indices and a 256-entry BGRA palette |

The reader accepts complete JDLZ streams and individually packed images.
It checks the file path against the data directory, caps each input and
unpacked file at 128 MiB, verifies record counts, hashes, dimensions, mip
lengths, palettes and payload ranges, and limits both dimensions to 4096.
A malformed compressed image can fail upon first decode. Some traffic and
equipment archives contain empty tables and no image data. Texture records
are indexed separately from geometry and material/shader semantics.

## Distant city

[nightscape.py](../scripts/nightscape.py) converts the sky band in
`Tracks/TEX{track}TRACK.BIN` and lit facade, antenna and beacon textures
in `Tracks/STREAML1RA.BUN`. When the selected track includes a moon texture,
the converter adds it to the band. The chase view uses a horizon at y = 212
and omits the overhead cap. A fixed seed for each circuit controls the
arrangement of distant buildings. The placement, atmospheric tint and
light halos are approximations. Nearer street objects use a separate path.

The output is a 1024 by 480 little-endian RGB565 strip. A small ordered
dither reduces visible color bands. The strip has a single depth and the
lights are static. A change to either source file or the converter should
invalidate the course art cache. Generated art belongs outside public Git.

## Verification

Use a Python environment with Pillow. Verification used Python 3.12 and
Pillow 13. The default tests build synthetic, original texture packs in a
temporary directory. Set the optional variable to exercise real media.

```powershell
python -B tests/test_textures.py
$env:NSFU_TEST_DATA = (Resolve-Path ../.nsfu-bh-local/media/data).Path
python -B tests/test_textures.py
Remove-Item Env:NSFU_TEST_DATA
```

The private tests check the city, HUD, font and frontend archives, sample
all twenty selectable car packs and convert each of the eight circuit
backgrounds. They also compare repeat conversions of circuit 1001. DXT5
is covered by an original synthetic block.
