"""Garage packaging tests. ESC or simulated keys never touch a visible window."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import garage
import convert

BOARD = "idea0002-full-v11"


def tune_fixture():
    lines = [f"#define NSFU_{key} {value}" for key, value in zip(
        garage.PARAMS[:-1], [5, 900, 7200, 1900, 2500, 200, 800], strict=True)]
    for field, size in garage.TABLES:
        values = ",".join(map(str, range(1, 1 + (size // 6) * 5)))
        lines.append(f"static const int drive_{field}[] = {{{values}}};")
    return "\n".join(lines)


def fake_package(root):
    menu = garage.picker(BOARD, ["RX7"], [1001], [0])
    (root / garage.MENU).write_bytes(menu)
    (root / "garage").mkdir()
    images = []
    for name in ("race.arm", "gear.bin", "streets.arm"):
        payload = name.encode("ascii")
        (root / name).write_bytes(payload)
        images.append(dict(path=name, sha256=garage.digest(payload)))
    base = dict(board_id=BOARD, images=images)
    encoded = garage.encoded(base)
    (root / "nsfu.images.json").write_bytes(encoded)
    directory = root / "garage"
    cache = garage.Store(directory, root, base)
    profile = garage.selection(base, cache.put(b"new program"), cache.put(b"new car"),
                               cache.put(b"new tune"), cache.put(b"gear.bin"))
    raw = garage.encoded(profile)
    (directory / "RX7-1001-0.json").write_bytes(raw)
    index = dict(base_sha256=garage.digest(encoded), launcher_sha256=garage.digest(menu),
                 profiles={"RX7-1001-0.json": garage.digest(raw)}, cars=["RX7"], tracks=[1001],
                 tunes=[0], board=BOARD, images=cache.entries)
    (directory / "index.json").write_bytes(garage.encoded(index))
    return cache, profile


class GarageTests(unittest.TestCase):
    def test_body_layout_and_addresses(self):
        road, faces, _ = convert.fixture()
        binary = garage.body_image("RX7", faces)
        self.assertEqual(binary[:12], b"RX7".ljust(12, b"\0"))
        self.assertEqual(struct.unpack_from("<I", binary, 12)[0], len(faces))
        self.assertEqual(struct.unpack_from("<9hH", binary, 16), (*faces[0][0], faces[0][1]))
        self.assertLess(garage.BODY + len(binary), garage.TUNE)
        code = garage.guest_header(road, dict(course="1001", split1_q24=100, split2_q24=200))
        self.assertIn(f"((const struct Face *){garage.BODY + 16})", code)
        self.assertIn(f"((const int *){garage.TUNE + 32})", code)
        self.assertIn("#define COURSE_COUNT 128", code)
        with self.assertRaises(ValueError):
            garage.body_image("unknown", faces)

    def test_tune_word_order_and_padding(self):
        source = tune_fixture()
        payload = garage.tune_image(source)
        words = struct.unpack("<80i", payload)
        self.assertEqual(words[:8], (5, 900, 7200, 1900, 2500, 200, 800, (60 << 16) // 7200))
        self.assertEqual(words[8:14], (1, 2, 3, 4, 5, 0))
        self.assertEqual(words[20:65], tuple(range(1, 46)))
        self.assertEqual(words[65:74], (0,) * 9)
        self.assertLess(garage.TUNE + len(payload), 0x180000)
        for bad in (source.replace("GEARS 5", "GEARS 7"), source.replace("REDLINE 7200", "REDLINE 0"),
                    source.replace("drive_force_q8", "unused")):
            with self.assertRaises(ValueError):
                garage.tune_image(bad)

    def test_deduplicate_reuse_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store, profile = fake_package(root)
            self.assertEqual(profile["images"][1]["path"], "../gear.bin")
            self.assertEqual(profile["images"][2]["path"], "../streets.arm")
            self.assertEqual(store.put(b"new car")["path"], profile["images"][3]["path"])
            self.assertEqual(len(list((root / "garage").glob("*.bin"))), 3)
            self.assertEqual(len(garage.audit(root)["profiles"]), 1)
            (root / "garage" / profile["images"][3]["path"]).write_bytes(b"altered")
            with self.assertRaisesRegex(ValueError, "altered garage image"):
                garage.audit(root)

    def test_missing_profile_and_unsafe_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_package(root)
            path = root / "garage" / "index.json"
            index = json.loads(path.read_bytes())
            index["profiles"] = {}
            path.write_bytes(garage.encoded(index))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                garage.audit(root)
            index["images"]["1" * 64] = "../../outside.bin"
            path.write_bytes(garage.encoded(index))
            with self.assertRaisesRegex(ValueError, "unsafe image path"):
                garage.audit(root)

    def test_rehashed_timing_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _, profile = fake_package(root)
            profile["images"][0]["standby_cycles"] = 1
            name = "RX7-1001-0.json"
            raw = garage.encoded(profile)
            (root / "garage" / name).write_bytes(raw)
            path = root / "garage" / "index.json"
            index = json.loads(path.read_bytes())
            index["profiles"][name] = garage.digest(raw)
            path.write_bytes(garage.encoded(index))
            with self.assertRaisesRegex(ValueError, "timing"):
                garage.audit(root)

    def test_menu_allowlist(self):
        for cars in (["../other"], ["RX7", "RX7"], []):
            with self.assertRaises(ValueError):
                garage.picker(BOARD, cars, [1001], [0])
        text = garage.picker(BOARD, convert.CARS, convert.TRACKS, garage.TUNES)
        for value in (b"/c ABCDEFGHIJKLMNOPQRSTX", b"/c 12345678X", b"/c 0123X",
                      b'pushd "%~dp0"', b'".\\boothush.exe"', b"--check-stream"):
            self.assertIn(value, text)
        self.assertNotIn(b"python", text.lower())

    def test_board_selection_and_flags(self):
        abi = dict(ps1_gpu_base=1, arm60_timer_us=2, arm60_play_controls=3,
                   arm60_frame_publish=4, arm60_genesis_ram_base=5, st018_dram_base=6, pvr2_base=7)
        for version in (10, 11, 12, 13):
            board = f"idea0002-full-v{version}"
            self.assertIn((board + ".lock.json").encode(), garage.picker(board, ["RX7"], [1001], [0]))
            for crew in (False, True):
                if version == 13 and not crew:
                    with self.assertRaisesRegex(ValueError, "requires a --crew"):
                        garage.board_flags(dict(abi, version=version), crew)
                    continue
                flags = garage.board_flags(dict(abi, version=version), crew)
                self.assertEqual("-DNATIVE_480" in flags, version >= 11)
                self.assertEqual("-DPVR2_BASE=7" in flags, version >= 11)
                self.assertEqual("-DNSFU_TWINS=1" in flags, version >= 12)
                self.assertEqual("-DNSFU_GTE=1" in flags, version >= 12)
                self.assertEqual("-DNSFU_VECTOR=1" in flags, version >= 13)
                self.assertEqual("-DNSFU_CREW=1" in flags, crew)
        with self.assertRaisesRegex(ValueError, "unsupported board"):
            garage.board_flags(dict(abi, version=99), False)

    def test_v12_preserves_wait_states_and_audio(self):
        board = "idea0002-full-v12"
        text = garage.picker(board, ["RX7"], [1001], [0])
        self.assertIn(b"--board idea0002-full-v12.lock.json", text)
        self.assertIn(b"--dashboard-labels dashboard.json", text)
        base = dict(board_id=board, mix_q8={"master": 999}, images=[
            dict(path="race.arm", standby_cycles=512), dict(path="gear.bin", poll_wait_cycles=60),
            dict(path="bridge.bin", extra_audio_ids=["example"]), dict(path="stereo.bin", standby_cycles=64)])
        image = dict(path="new.bin", sha256="0" * 64)
        changed = garage.selection(base, image, image, image, image)
        self.assertEqual(changed["mix_q8"], base["mix_q8"])
        self.assertEqual(changed["images"][0]["standby_cycles"], 512)
        self.assertEqual(changed["images"][1]["poll_wait_cycles"], 60)
        self.assertEqual(changed["images"][2]["extra_audio_ids"], ["example"])
        self.assertEqual(changed["images"][3]["standby_cycles"], 64)
        self.assertEqual(base["images"][0]["path"], "race.arm")

    @unittest.skipUnless(os.name == "nt", "Windows CMD")
    def test_hidden_picker_exit_and_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "moved with spaces"
            root.mkdir()
            fake_package(root)  # Deliberately no emulator binary in this package.
            for flags, keys, expected in (("", b"X", 0), ("--check HELLO 1001 0", b"", 2),
                                          ("--check RX7 1009 4", b"", 2)):
                proc = subprocess.run(["cmd.exe", "/d", "/c", "call", str(root / garage.MENU), *flags.split()],
                                      cwd=tmp, capture_output=True, input=keys, timeout=5,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(proc.returncode, expected, (proc.stdout, proc.stderr))

    @unittest.skipUnless(os.name == "nt" and os.environ.get("NSFU_TEST_GARAGE"), "private built package")
    def test_private_profiles(self):
        root = Path(os.environ["NSFU_TEST_GARAGE"]).resolve(strict=True)
        index = garage.audit(root)
        car, track, tune = index["cars"][-1], index["tracks"][-1], index["tunes"][-1]
        self.check_boot(root, car, track, tune)
        if os.environ.get("NSFU_TEST_GARAGE_SAMPLE") == "1":
            choices = [index[key] for key in ("cars", "tracks", "tunes")]
            for i in range(max(map(len, choices))):
                sample = tuple(values[i % len(values)] for values in choices)
                if sample != (car, track, tune):
                    with self.subTest(profile=sample):
                        self.check_boot(root, *sample)

    def check_boot(self, root, car, track, tune):
        profile = root / "garage" / f"{car}-{track}-{tune}.json"
        expected = {entry["sha256"] for entry in json.loads(profile.read_bytes())["images"]}
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(["cmd.exe", "/d", "/c", "call", str(root / garage.MENU),
                                   "--check", car, str(track), str(tune)], cwd=tmp, capture_output=True,
                                  timeout=25, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            report = json.loads(proc.stdout.splitlines()[-1])
        except (IndexError, ValueError):
            self.fail((profile.name, proc.returncode, proc.stderr[:300], proc.stdout[:300]))
        self.assertEqual(proc.returncode, 0, (profile.name, report.get("fault"), report.get("status")))
        self.assertEqual({s["sha256"] for s in report["guest_image_segments"]}, expected)
        self.assertGreater(report["video"]["published_frames"], 0)
        self.assertEqual(report["play"]["input"], "headless")


if __name__ == "__main__":
    unittest.main()
