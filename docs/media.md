# Private media import

Run these commands in the port checkout with Python 3.11 or later. The ISO reader accepts one measured distribution. For any other edition, use an existing data directory that you have permission to read.

```powershell
python -B scripts/import_media.py --list-only
python -B scripts/import_media.py
```

The defaults are `../NFSUNDERGROUND.ISO` and a dedicated cache in `../.nsfu-bh-local/media`. Specify `--iso PATH` and `--cache PATH` to change them. Reserve about 2.5 GB of free space. Use an empty, private cache outside all Git trees. The importer repairs stale files in that cache. It never mounts an image, launches the installer, evaluates its scripts, installs drivers, starts a game binary or downloads content.

When using an installed copy, point the importer at the folder containing `Cars` and `Tracks`. This mode reads files in place. Pass that same data folder to the converter or game build.

```powershell
python -B scripts/import_media.py --data-dir D:\Games\NFSU
python -B scripts/convert.py --data D:\Games\NFSU --out ../.nsfu-bh-local/inspection/course.h
```

For an ISO import, the data folder is `../.nsfu-bh-local/media/data`. The importer writes `inventory.json` next to this directory. An override writes `directory-inventory.json` in the private cache. Keep the entire cache, all converted headers, guest images, captures and logs local. The manifest contains per-file sizes, SHA-256 hashes, selected structural counts and deficiencies. A failed run leaves the last successful manifest intact. Only use results after a successful exit.

## Reader limits

The exact 856,147,968-byte ISO has SHA-256 `abc470718efcd2d4b20fb3b7414199ed268c399115e91551aea70bfd59500e81`. Its installer metadata identifies NFS Underground 1.4, Europe, English UK. These are package labels. The executable version and authenticity are unverified.

The importer checks the ISO 9660 root extents and stages only the three expected files. It checks each staged file against a separate SHA-256. No external extractor is needed. The built-in reader understands this distribution's Inno Setup 5.5.7 Unicode headers, fixed file table, independent LZMA1 members and two slices. It checks header CRCs and member sizes and uses the installer's SHA-1 as an additional file checksum. It handles the sound bank split across both slices. It skips installer tasks, support code, unrelated subtrees and all executable members. It rejects unfamiliar image hashes, unsupported data flags, invalid names, linked cache paths and excessive expansion. Rerunning rechecks the staged files and asset checksums before reusing them. Directory mode recalculates hashes and validates structure without inferring provenance.

The reference drive requires RX7 solids, an RX7 CarTypeInfo record in `Global/GLOBALB.BUN`, a route 1001 path and collision tables, and shared scenery. Missing optional categories or selected supporting files are reported. Corrupt inspected structures stop the import. The checks cover container boundaries and selected fields. They cannot guarantee that every asset will render or play.

## Measured inventory

The local import yielded 408 files and 1,321,109,095 bytes. There are 389 nonempty members and 19 zero-byte placeholders. The directory override produced the same 408 file records.

| Data | What the reader verified |
| --- | --- |
| Cars | 118 files in the car tree. 39 geometry folders include traffic vehicles and parts. RX7 has 399 solids, one texture pack and one vinyl pack. |
| Tracks | 31 route files with path nodes and all five collision chunks, 31 track texture files and 36 stream files. 16 route-specific streams are empty, including the one for 1001. |
| Route 1001 | 100 path nodes and 12,253 collision polygons. The shared L1RA stream has 423 scenery sections, 5,066 solids and 141 texture packs. |
| Frontend and global | Four nonempty frontend files and seven nonempty global files. FrontB contains 147 frontend package chunks. FRONTA, CHARACTERSA and INGAMEA are empty. |
| Fonts and effects | 23 language files. Six English font tables and one global table pass FNTF and glyph bounds checks. Seven effect files were hashed only. |
| Sound | 106 ABKC bank signatures and 14 event metadata files. Five AST banks have 759 complete streams, including 27 music streams. No playback test here. |
| Movies | 23 MAD files with MADk headers. `movies.py` [converts them](movies.md#build). No movie decoding test here. |

Validation follows Michael Malura's [re-nfsu format readers](https://github.com/maluramichael/re-nfsu/tree/7587ed4545e868df5ebd21ecae57d0c695b1506e/engine) for chunks, JDLZ, track paths, collision tables, fonts and audio stream boundaries. NSFU-BH uses Python for offline validation. Its directory scanner and installer reader are separate from the game. The counts describe available inputs, independently of guest feature support.

Run synthetic tests with `python -B -m unittest discover -s tests -p test_media.py -v`.
