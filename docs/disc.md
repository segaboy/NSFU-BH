# Course disc and menu

A `--v20` build made without `--data` or `--reuse` starts in a main menu and reads its courses from BootHush's media drive while it runs. Builds with game data still compile one course into the firmware.

`scripts/disc.py` writes `courses.disc`, and `nsfu.images.json` names it with its SHA-256. The build includes three original test courses: TRAINING, HARBOR and RIDGE.

## Layout

All fields are little-endian 32-bit words unless noted. A sector is 2048 bytes.

| Block | Contents |
| --- | --- |
| Sector 0 | `NBD1`, course count, 24 zero bytes, then up to 63 entries of start sector, sector count and a 24-byte name |
| Course header, one sector | `NBC1`, segment count, two Q24 lap splits, test-course flag, load count, 24-byte name, then up to 16 loads of sector, sector count, target and byte offset |
| Road | Eight bytes per 8 m segment: bend, slope, width and scenery, as in `course.h` |
| Loads | Data that the drive copies straight to another memory, such as textures |

Load targets use the drive's target numbers. The writer refuses a load whose last sector would pass the end of its memory or cover another load.

`src/disc.h` keeps the index at `0x1b0000` in ARM60 RAM, the current course header at `0x1b0800` and its road at `0x1b1000`, for at most 4096 segments. A drive error stops the game with fault 60 plus the drive's error code: 68 means no answer, 69 an invalid disc.

## Controls

W and S pick a row, A and D change it, and Space confirms. E pauses a race and offers resume, restart and the main menu. After a finish, R races again and E returns to the menu.

`tests/test_disc.py` checks the layout and drives the menu in BootHush when `BOOTHUSH_ROOT` and `NSFU_EXE` are set.
