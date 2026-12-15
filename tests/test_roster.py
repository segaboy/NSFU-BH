"""CPU ledger integrity, reply pairing and negative controls. No game data."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
import causal
import crew
import mirror
import music
import roster
import workers


BH = Path(os.environ.get("BOOTHUSH_ROOT") or os.environ.get("NSFU_BOOTHUSH")
          or ROOT.parent / "boothush").resolve()
BOARDS = BH / "boards"
ID = "idea0002-full-v10"


class Census(unittest.TestCase):
    def test_roles(self):
        for group, firmware in ((causal.JOBS, workers.JOBS), (causal.CREW, crew.JOBS)):
            self.assertEqual(list(group.items()), [(j.name, j.cpu) for j in firmware])
        self.assertEqual(causal.MUSIC, {k: v[0] for k, v in music.PARTS.items()})
        self.assertEqual(causal.CHIPS.keys(), causal.PREDICT.keys())
        self.assertEqual(causal.CHIPS.keys(), causal.ROUTES.keys())
        self.assertEqual(len(set(causal.CHIPS.values())), len(causal.CHIPS))

    def test_implicit_workers(self):
        self.assertEqual(roster.image_owner({"target_id": "genesis.boot_rom_128k"}), roster.BRIDGE)
        self.assertEqual(roster.image_owner({"target_id": "nes.boot_rom_32k"}), "nes.cpu_2a03")
        self.assertIsNone(roster.image_owner({"target_id": "snes.aram_64k", "data_only": True}))
        self.assertIsNone(roster.image_owner({"target_id": "dreamcast.main_ram_16m"}))

    def test_duplicate_id(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            roster.unique([{"instance_id": "one"}] * 2)

    @unittest.skipUnless((BOARDS / "idea0002-full-v11.lock.json").is_file(), "optional BootHush v11 contract")
    def test_successor(self):
        board = roster.load_boards(BOARDS, "idea0002-full-v11")
        report = roster.census(*board, {"board_lock_sha256": roster.V11_HASH,
                                "images": [{"target_id": "dreamcast.vram_8m", "data_only": True}]}, {})
        self.assertEqual(report["counts"]["enumerated"], 40)
        self.assertEqual(report["counts"]["packaged"], 0)
        pvr = next(x for x in report["other_devices"] if x["instance_id"] == "dreamcast.pvr2_clx2")
        self.assertEqual(pvr["backend_kind"], "pvr2_display")
        mapped = {row["instance_id"] for row in report["processors"] if row["mapped"]}
        self.assertEqual(mapped, set((causal.CORE | causal.CREW | causal.MUSIC).values()))

    @unittest.skipUnless((BOARDS / "idea0002-full-v12.lock.json").is_file(), "optional BootHush v12 contract")
    def test_command_coprocessor(self):
        board = roster.load_boards(BOARDS, "idea0002-full-v12")
        report = roster.census(*board, {"board_lock_sha256": roster.V12_HASH, "images": []}, {})
        self.assertEqual(report["counts"]["enumerated"], 40)
        self.assertEqual(report["counts"]["implemented"], 38)
        self.assertEqual(report["counts"]["mapped"], 37)
        mapped = {row["instance_id"] for row in report["processors"] if row["mapped"]}
        roles = causal.CORE | causal.CREW | causal.MUSIC | causal.ADDED
        self.assertEqual(mapped, set(roles.values()) - {roster.GTE})
        gte = next(row for row in report["processors"] if row["instance_id"] == roster.GTE)
        self.assertEqual(gte["model"], "command")
        self.assertFalse(gte["program"])
        self.assertEqual(gte["status"], "COP2 via R3000A")

    @unittest.skipUnless((BOARDS / "idea0002-full-v13.lock.json").is_file(), "optional BootHush v13 contract")
    def test_full_v13(self):
        board = roster.load_boards(BOARDS, "idea0002-full-v13")
        report = roster.census(*board, {"board_lock_sha256": roster.V13_HASH, "images": []}, {})
        self.assertEqual(report["counts"]["instances"], 254)
        self.assertEqual(report["counts"]["enumerated"], 40)
        self.assertEqual(report["counts"]["implemented"], 40)
        self.assertEqual(report["counts"]["mapped"], 39)
        self.assertEqual({row["instance_id"] for row in report["processors"]}, set(causal.CHIPS.values()))
        self.assertEqual({row["instance_id"] for row in report["processors"] if not row["mapped"]},
                         {roster.GTE})

    @unittest.skipUnless((BOARDS / "idea0002-full-v14.lock.json").is_file(), "optional BootHush v14 contract")
    def test_rear_display_v14(self):
        board = roster.load_boards(BOARDS, "idea0002-full-v14")
        report = roster.census(*board, {"board_lock_sha256": roster.V14_HASH, "images": []}, {})
        self.assertEqual(report["counts"]["instances"], 254)
        self.assertEqual(report["counts"]["implemented"], 40)
        self.assertEqual(report["counts"]["mapped"], 39)
        self.assertEqual(report["counts"]["packaged"], 0)
        self.assertIsNone(report["counts"]["causally_verified"])
        self.assertEqual({row["instance_id"] for row in report["processors"]}, set(causal.CHIPS.values()))
        other = {r["instance_id"]: r["backend_kind"] for r in report["other_devices"]}
        vdp = "sega32x.vdp_315_5781"
        self.assertEqual(other[vdp], "sega32x_vdp_direct")
        for owner in (roster.ARM, roster.ST):
            maps = {m["target_id"]: m for m in board[0]["address_maps"] if m["master_id"] == owner}
            self.assertEqual(maps[vdp]["base"], 0x09040000)
            self.assertEqual(maps[vdp]["allowed_widths"], [2])
            for i in (0, 1):
                bank = maps[f"sega32x.fb_dram_{i}_128k"]
                self.assertEqual(bank["base"], 0x09000000 + 0x20000*i)
                self.assertEqual(bank["size"], 0x20000)
                self.assertTrue(bank["read"] and bank["write"] and not bank["exec"])

    @unittest.skipUnless((BOARDS / "idea0002-full-v15.lock.json").is_file(), "optional BootHush v15 contract")
    def test_sprite_display_v15(self):
        board = roster.load_boards(BOARDS, "idea0002-full-v15")
        images = [{"target_id": bank, "data_only": True}
                  for bank in ("saturn.vdp1_vram_512k", "saturn.work_ram_low_1m")]
        report = roster.census(*board, {"board_lock_sha256": roster.V15_HASH, "images": images}, {})
        self.assertEqual(report["counts"]["instances"], 254)
        self.assertEqual(report["counts"]["implemented"], 40)
        self.assertEqual(report["counts"]["mapped"], 39)
        self.assertEqual(report["counts"]["packaged"], 0)
        other = {r["instance_id"]: r["backend_kind"] for r in report["other_devices"]}
        self.assertEqual(other["saturn.vdp1"], "saturn_vdp1")
        self.assertEqual(other["sega32x.vdp_315_5781"], "sega32x_vdp_direct")
        for owner in (roster.ARM, roster.ST):
            maps = {m["target_id"]: m for m in board[0]["address_maps"] if m["master_id"] == owner}
            for target, address, size, widths in (("saturn.vdp1_vram_512k", 0x0A000000, 0x80000, [2, 4]),
                                                  ("saturn.vdp1", 0x0A080000, 64, [2]),
                                                  ("saturn.work_ram_low_1m", 0x0B000000, 0x100000, [1, 2, 4])):
                w = maps[target]
                self.assertEqual((w["base"], w["size"], w["allowed_widths"]), (address, size, widths))
                self.assertTrue(w["read"] and w["write"] and not w["exec"])

    @unittest.skipUnless((BOARDS / "idea0002-full-v16.lock.json").is_file(), "optional BootHush v16 contract")
    def test_power_vr_v16(self):
        board = roster.load_boards(BOARDS, "idea0002-full-v16")
        images = [dict(target_id="dreamcast.vram_8m", offset=offset, data_only=True) for offset in (0, 0x100000)]
        report = roster.census(*board, {"board_lock_sha256": roster.V16_HASH, "images": images}, {})
        counts = report["counts"]
        self.assertEqual((counts["instances"], counts["implemented"], counts["mapped"], counts["packaged"]),
                         (254, 40, 39, 0))
        other = {r["instance_id"]: r["backend_kind"] for r in report["other_devices"]}
        self.assertEqual(other["dreamcast.pvr2_clx2"], "pvr2_ta")
        for owner in (roster.ARM, roster.ST):
            maps = {m["base"]: m for m in board[0]["address_maps"] if m["master_id"] == owner}
            for base, target, size, readable in ((0x0D000000, "dreamcast.vram_8m", 8 << 20, True),
                                                 (0x10000000, "dreamcast.pvr2_clx2", 32, False)):
                w = maps[base]
                self.assertEqual((w["target_id"], w["size"], w["allowed_widths"]), (target, size, [4]))
                self.assertEqual(w["read"], readable)
                self.assertTrue(w["write"] and not w["exec"])

    @unittest.skipUnless((BOARDS / (ID + ".lock.json")).is_file(), "optional BootHush v10 contract")
    def test_full_v10(self):
        lock, cpus, strap = roster.load_boards(BOARDS, ID)
        images = [dict(target_id="genesis.boot_rom_128k", path="bridge.bin", sha256="00"*32)]
        manifest = dict(board_id=ID, board_lock_sha256=roster.V10_HASH, images=images)
        report = roster.census(lock, cpus, strap, manifest, {})
        counts = report["counts"]
        self.assertEqual(counts["instances"], 254)
        self.assertEqual(counts["enumerated"], 40)
        self.assertEqual(counts["implemented"], 37)
        self.assertEqual(counts["mapped"], 35)
        self.assertEqual(counts["roles"], {"cpu": 24, "audio_cpu": 6, "sub_cpu": 10})
        self.assertEqual(counts["packaged"], 1)
        for key in ("executing", "consumed", "causally_verified"):
            self.assertIsNone(counts[key])
        self.assertEqual(strap[roster.ARM]["endianness"], ["big", "little"])
        self.assertEqual({x["instance_id"] for x in report["processors"] if x["model"] == "command"},
                         {"ps1.gte_cop2"})
        self.assertEqual({x["instance_id"] for x in report["processors"] if not x["implemented"]},
                         {"ps1.gte_cop2", "jaguar.tom_gpu", "n64.rsp"})
        self.assertEqual(len(report["other_devices"]), 214)
        self.assertIn("3do.cpu_arm60", roster.table(report))
        for bad in ({"cpu_id": "n64.rsp"}, {"cpu_id": "bogus"}, {"cpu_id": "saturn.cpu_sh2_slave"}, images[0]):
            with self.assertRaises(ValueError):
                roster.census(lock, cpus, strap, {**manifest, "images": [*images, {**images[0], **bad}]}, {})
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for file in ("catalog-v10.json", *(f"{ID}.{k}.json" for k in
                          ("selection", "ledger", "generated", "lock"))):
                (folder / file).write_bytes((BOARDS / file).read_bytes())
            ledger = folder / (ID + ".ledger.json")
            doc = json.loads(ledger.read_bytes())
            doc["rows"].pop()
            ledger.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ledger"):
                roster.load_boards(folder, ID)
            lock["instances"].pop()
            (folder / (ID + ".lock.json")).write_text(json.dumps(lock), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lock"):
                roster.load_boards(folder, ID)


class ReplayProof(unittest.TestCase):
    def test_mirror_counters(self):
        video = {"published_frames": 20}
        vdp = dict(frames=8, fs=0, swaps=8, register_writes=44, pixels_read=128*28*8,
                   line_reads=28*8, bank0_reads=129*28*4, bank1_reads=129*28*4,
                   visible_pixels=28000, output_pixels=112000)
        def checked(row):
            return causal.mirror_counters(dict(video=video, devices={"sega32x.vdp_315_5781": row}))
        self.assertEqual(checked(vdp), vdp)
        for bad in (dict(swaps=1), dict(fs=2), dict(pixels_read=0), dict(visible_pixels=0),
                    dict(output_pixels=111999), dict(register_writes=0), dict(frames=21),
                    dict(line_reads=0), dict(bank0_reads=0), dict(bank1_reads=0)):
            with self.assertRaisesRegex(ValueError, "32X"):
                checked(vdp | bad)

    def test_sprite_counters(self):
        banks = ("saturn.vdp1_vram_512k", "saturn.work_ram_low_1m")
        sprite = dict(swaps=3, starts=3, frames=7, commands=6, command_reads=96, sprites=3,
                      texture_reads=128, pixels_written=64, visible_pixels=120)
        m = dict(video=dict(published_frames=7), devices={"saturn.vdp1": sprite},
                 guest_image_hashes={bank: "12"*32 for bank in banks},
                 memory_banks={bank: dict(reads=224) for bank in banks})
        self.assertEqual(causal.sprite_counters(m), sprite)
        for bad in (dict(swaps=0), dict(starts=2), dict(frames=8), dict(command_reads=95),
                    dict(sprites=0), dict(texture_reads=0), dict(pixels_written=0),
                    dict(visible_pixels=0), dict(visible_pixels=7*512*256+1)):
            with self.assertRaisesRegex(ValueError, "Saturn VDP1"):
                causal.sprite_counters(m | dict(devices={"saturn.vdp1": sprite | bad}))
        for bank in banks:
            missing = deepcopy(m)
            missing["memory_banks"][bank]["reads"] = 0
            with self.assertRaisesRegex(ValueError, "unread Saturn"):
                causal.sprite_counters(missing)

    def test_mirror_publication_slot(self):
        self.assertEqual(mirror.window("next", roster.V15_HASH, mirror.CITY_Y), mirror.CASES["next"])
        self.assertEqual(mirror.window("next", roster.V16_HASH, mirror.Y), mirror.CASES["next"])
        for name in ("run", "next"):
            source, stop, phase = mirror.window(name, roster.V16_HASH, mirror.CITY_Y)
            self.assertEqual((source, phase), ("accelerate", 2))
            self.assertEqual(stop - mirror.CASES[name][1], 10_000)

    def test_power_vr_counters_and_split_vram(self):
        bank, gpu = "dreamcast.vram_8m", "dreamcast.pvr2_clx2"
        stats = dict(ta_renders=2, ta_vertices=8, ta_triangles=4, ta_tiles=4, ta_pixels=30,
                     ta_texture_reads=40, ta_writes=30, ta_visible_pixels=28, ta_dma_words=64,
                     ta_fifo_words=0)
        rows = []
        with TemporaryDirectory() as tmp:
            pkg = Path(tmp)
            for name, offset in (("night.rgb565", 0), ("mesh.pvr", 0x100000)):
                payload = name.encode("ascii")
                (pkg / name).write_bytes(payload)
                rows.append(dict(target_id=bank, offset=offset, sha256=sha256(payload).hexdigest()))
            # A bank-level digest identifies only the final segment.
            manifest = dict(devices={gpu: stats}, guest_image_hashes={bank: rows[1]["sha256"]},
                            guest_image_segments=rows)
            self.assertEqual(causal.ta_counters(manifest, pkg), stats)
            segments = causal.segment_hashes(manifest)
            segments["program", 0] = "ignored"
            self.assertEqual(causal.data_digests(segments, {"program"}),
                             {f"{bank}@0x0": rows[0]["sha256"], f"{bank}@0x100000": rows[1]["sha256"]})
            self.assertEqual(causal.data_digests({(bank, 0): "one"}, set()), {bank: "one"})
            for key in stats.keys() - {"ta_fifo_words"}:
                with self.assertRaisesRegex(ValueError, key):
                    causal.ta_counters(manifest | dict(devices={gpu: stats | {key: 0}}), pkg)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                causal.ta_counters(manifest | dict(guest_image_segments=rows + rows), pkg)
            for row in rows:
                changed = deepcopy(manifest)
                changed["guest_image_segments"][rows.index(row)]["sha256"] = "00"*32
                with self.assertRaisesRegex(ValueError, "stale"):
                    causal.ta_counters(changed, pkg)

    def test_wind_isolation(self):
        base = dict(frames={1:"a",2:"b",3:"c"}, jobs={"wind":{"replies":[0,7]}})
        variant = dict(frames={1:"d",2:"e",3:"f"}, jobs={"wind":{"replies":[6,7]}})
        self.assertEqual(list(causal.picture_changes(base, variant, "turn", None)), [3])
        self.assertEqual(list(causal.picture_changes(base, variant, "wind", None)), [1,2,3])

    def test_protocol(self):
        rows = [dict(value=x, master=who, time_ns=i, id=i) for i, (x, who) in enumerate((
            (65, roster.BRIDGE), (67, "worker"), (130, roster.BRIDGE), (132, "worker")))]
        self.assertEqual(causal.decode(rows, "worker"), [(1, 3, 0, 1, 1), (2, 4, 2, 3, 1)])
        for bad in ([], rows[:3], rows[1:], rows[:2]*2, [rows[0], rows[3]]):
            with self.assertRaises(ValueError):
                causal.decode(bad, "worker")
        with self.assertRaises(ValueError):
            causal.decode(rows, "another")

    def test_counterfactual(self):
        # Isolate the brake light. Neither a reply nor a changed image alone
        # can demonstrate that the guest's lamps were actually drawn.
        base = dict(programs={"gameboy.cpu_lr35902": "firmware", roster.ARM: "sim"},
                    jobs={"lights": dict(commands=[1, 2], replies=[0, 5],
                                         request_events=[1, 3], reply_events=[2, 4])},
                    host="emulator", input="replay", controls=[1, 2], lock="v10", data={}, config="original",
                    state=dict.fromkeys(causal.FIELDS, 0), frames={2: "lit"})
        idle = deepcopy(base)
        idle["frames"][2] = "dark"
        idle["jobs"]["lights"].update(commands=[1, 1], replies=[0, 0])
        altered = deepcopy(base)
        altered["programs"]["gameboy.cpu_lr35902"] = "hold"
        with self.assertRaisesRegex(ValueError, "independent"):
            causal.compare(base, idle, altered, "lights")
        altered["jobs"]["lights"]["replies"][1] = 0
        with self.assertRaisesRegex(ValueError, "picture"):
            causal.compare(base, idle, altered, "lights")
        altered["frames"][2] = "dark"
        self.assertEqual(causal.compare(base, idle, altered, "lights")["reply_event"], 4)
        altered["config"] = "different poll interval"
        with self.assertRaisesRegex(ValueError, "workload"):
            causal.compare(base, idle, altered, "lights")
        altered["config"] = base["config"]
        altered["programs"][roster.ARM] = "unrelated"
        with self.assertRaisesRegex(ValueError, "target"):
            causal.compare(base, idle, altered, "lights")


if __name__ == "__main__":
    unittest.main()
