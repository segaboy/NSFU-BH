# SPDX-License-Identifier: Apache-2.0
"""v19 game-side invariants. No retail data needed."""
import hashlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import cart19
import nsfu_machine as machine
from participation import classify


class Aux19(unittest.TestCase):
    def test_aux_contract(self):
        self.assertEqual(machine.aux_flags(dict(version=18)),[])
        abi=dict(version=19,aux_base=0x18000000,history_base=0x19000000,history_stride=4096)
        self.assertEqual(machine.aux_flags(abi),["-DNSFU_AUX19"])
        for field in ("aux_base","history_base","history_stride"):
            with self.assertRaises(ValueError):
                machine.aux_flags(dict(abi,**{field:abi[field]+1}))

    def test_cartridges(self):
        with TemporaryDirectory() as tmp:
            m=dict(images=[])
            cart19.add_images(Path(tmp),m)
            self.assertEqual(len({i["target_id"] for i in m["images"]}),5)
            for item in m["images"]:
                data=(Path(tmp)/item["path"]).read_bytes()
                self.assertTrue(item["data_only"])
                self.assertEqual(item["sha256"],hashlib.sha256(data).hexdigest())
                self.assertNotIn("cpu_id",item)
                if item["target_id"]=="gameboy.mbc3_rom_128k":
                    self.assertEqual((len(data),data[0],data[-1]),(181,0,64))
                    self.assertEqual(data,bytes(sorted(data)))

    def test_no_credit_for_incomplete_transfers(self):
        def observation(key,**stats):
            chip=dict(instance_id=key,backend_kind="helper")
            data=dict(board_id=machine.BOARD19,masters={},devices={key:stats},
                      memory_banks={},audio={"stems":{}})
            return classify(chip,data)[0]
        key="board.bridge_m68k_to_st018"
        self.assertEqual(observation(key,dev_writes=3,host_writes=3),"unproven")
        self.assertEqual(observation(key,dev_writes=3,host_writes=3,dev_reads=3,host_reads=2),"bridge")
        self.assertEqual(observation("nes.addon_mmc3",bank_writes=2),"unproven")
        self.assertEqual(observation("snes.addon_dsp2",commands=1,data_reads=2,rejected=1),"unproven")
        self.assertEqual(observation("snes.addon_dsp2",commands=1,data_reads=2,rejected=0),"cartridge")
        self.assertEqual(observation("board.audio_mixer",nonzero_samples=0),"unproven")
