# SPDX-License-Identifier: Apache-2.0
"""Machine SDK regressions. Optional live tests use original synthetic inputs."""
from hashlib import sha256
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import build
import garage
import nsfu_machine as machine
import upgrade


class Packaging(unittest.TestCase):
    def test_legacy_and_missing_machine(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            lock = root/machine.LOCK
            lock.touch()
            self.assertEqual(machine.board_file(root), lock)
            (root/"diagnostics").mkdir()
            (root/"diagnostics/platform.json").touch()
            with self.assertRaises(FileNotFoundError):
                machine.board_file(root)
            (root/machine.MACHINE).touch()
            self.assertEqual(machine.board_file(root), root/machine.MACHINE)
            with self.assertRaises(ValueError):
                machine.board_file(root, "idea0002-full-v16.lock.json")

    def test_choose_developer_build(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"NSFU_EXE": ""}):
            root = Path(tmp)
            (root/"bin").mkdir()
            exe = root/"bin"/machine.CLI
            exe.touch()
            self.assertEqual(machine.executable(root), exe)
            explicit = root/"override"
            explicit.touch()
            self.assertEqual(machine.executable(root, explicit), explicit)

    def test_launcher_modes(self):
        menu = garage.picker(machine.BOARD, ["RX7"], [1001], [0], machine_file=True, records=True)
        self.assertIn(b"--board nsfu.bhm", menu)
        self.assertIn(b"--battery-file Circuit.sav", menu)
        self.assertNotIn(b"--battery", next(s for s in menu.splitlines() if b"--check-stream" in s))
        with self.assertRaises(ValueError):
            garage.picker("idea0002-full-v12", ["RX7"], [1001], [0], machine_file=True)

    def test_modified_lock_refused(self):
        with TemporaryDirectory() as tmp:
            lock = Path(tmp)/machine.LOCK
            build.dump(lock, dict(board_id=machine.BOARD, lock_sha256=machine.PIN, guest_abi={}))
            with self.assertRaisesRegex(ValueError, "pinned"):
                machine.lock_data(lock)

    def test_wrong_catalog_rejected(self):
        part = dict(instance_id="test", role="cpu", timing_model="instruction_boundary", backend_kind="arm")
        lock = dict(instances=[part])
        row = dict(part, implemented=True, programmable=True)
        catalog = dict(board_id=machine.BOARD, lock_sha256=machine.PIN, instances=[row])
        self.assertEqual(machine.check_catalog(lock, catalog), {"test": part})
        for field, value in (("instance_id", "missing"), ("implemented", False), ("role", "gpu"),
                             ("backend_kind", "unsupported"), ("programmable", False)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                machine.check_catalog(lock, dict(catalog, instances=[dict(row, **{field:value})]))


class LiveSDK(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = machine.default_root().resolve()
        try:
            cls.exe = machine.executable(cls.root)
            machine.sdk_path(cls.root)
        except FileNotFoundError as error:
            raise unittest.SkipTest(str(error))

    def test_resolve_relocate_and_upgrade(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            prev = root/"old package"
            prev.mkdir()
            shutil.copyfile(self.root/"boards"/machine.LOCK, prev/machine.LOCK)
            (prev/"diagnostics").mkdir()
            (prev/"Circuit.sav").write_bytes(b"keep this private")
            for name in ("drive", "idle", "gas", "dashboard"):
                build.dump(prev/(name+".json"), {})
            data = b"original synthetic input"
            (prev/"test.bin").write_bytes(data)
            row = dict(path="test.bin", target_id="3do.dram_2m", offset=0,
                       data_only=True, sha256=sha256(data).hexdigest())
            manifest = dict(schema_version="boothush.guest_images.v1", board_id=machine.BOARD,
                            board_lock_sha256=machine.PIN, images=[row])
            build.dump(prev/"nsfu.images.json", manifest)
            build.checksums(prev)
            out = root/"new"
            upgrade.upgrade(prev, out, self.root, self.exe)
            with self.assertRaisesRegex(ValueError, "new"):
                upgrade.upgrade(prev, out, self.root, self.exe)
            # Windows can briefly retain a handle to the packaged executable
            # just after the SDK process exits. Still require a real move.
            for attempt in range(11):
                try:
                    moved = out.rename(root/"moved package")
                    break
                except PermissionError:
                    if os.name != "nt" or attempt == 10:
                        raise
                    time.sleep(0.1)
            self.assertFalse((moved/"Circuit.sav").exists())
            self.assertEqual((prev/"Circuit.sav").read_bytes(), b"keep this private")
            self.assertEqual(machine.read(moved/"nsfu.images.json"), manifest)
            self.assertEqual(machine.read(moved/machine.MACHINE)["base"], machine.LOCK)
            abi = machine.sdk(self.root, moved/machine.CLI)
            self.assertEqual(abi.validate(moved/machine.MACHINE)["lock_sha256"], machine.PIN)
            details = machine.read(moved/"diagnostics/platform.json")
            self.assertEqual(details["counts"]["total_instances"], 254)
            self.assertEqual(details["counts"]["implemented_processors"], 40)
            (prev/"test.bin").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "modified"):
                upgrade.upgrade(prev, root/"bad", self.root, self.exe)

    def test_sdk_ignores_our_cartridge_script(self):
        # build.py runs with scripts/ first on sys.path, where cartridge.py is
        # the game's own packer. The SDK must still find its sibling module.
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import nsfu_machine as m; "
                "from pathlib import Path; api = m.sdk(Path(sys.argv[2]), sys.argv[3]); "
                "print(api.catalog(sys.argv[4])['lock_sha256'])")
        lock = self.root/"boards"/machine.LOCK
        run = subprocess.run([sys.executable, "-B", "-c", code, str(machine.ROOT/"scripts"), str(self.root),
                              str(self.exe), str(lock)], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), machine.PIN)

    def test_pinned_boards_in_checkout(self):
        for board in machine.PINS:
            path = machine.board_dir(self.root, board)/(board+".lock.json")
            with self.subTest(board=board):
                if not path.is_file():
                    self.skipTest("this BootHush release predates the board")
                machine.lock_data(path, board)

    def test_developer_kit_without_generator(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"boards").mkdir()
            shutil.copyfile(self.root/"boards"/machine.LOCK, root/"boards"/machine.LOCK)
            contract = machine.contract(root, machine.BOARD)
            self.assertEqual(contract["board_lock_sha256"], machine.PIN)
            self.assertEqual(contract["guest_abi"]["version"], 17)
            self.assertTrue(contract["address_maps"])


if __name__ == "__main__":
    unittest.main()
