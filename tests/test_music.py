"""Audio firmware checks. Optional verification accepts a private run manifest."""
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
import music


def check_run(path):
    """Check a 16.4 second throttle run, including the transition across bar eight."""
    run = json.loads(Path(path).read_bytes())
    if run.get("status") != "guest_time_limit" or run["stop_boundary_ns"] < 16_000_000_000:
        raise ValueError("finish a complete score loop without a bus fault")
    if run["audio"]["mix"]["overrange_samples"]:
        raise ValueError("master clipped")
    sources = [p[2] for p in music.PARTS.values()] + list(music.DIRECT) + ["genesis.psg_sn76489"]
    for device in sources:
        if run["audio"]["stems"][device]["nonzero_samples"] < 100:
            raise ValueError(f"inactive {device}")
    rows = [i for i in run["inspections"]
            if i["bank_id"]=="genesis.work_ram_64k" and i["offset"]==0xa00]
    if len(rows) != 1:
        raise ValueError("inspect genesis.work_ram_64k:0xa00:8")
    raw = bytes.fromhex(rows[0]["bytes"])
    if not (len(raw)>=5 and 43<=raw[0]<=105 and raw[1:5]==bytes([raw[0]+150])*4):
        raise ValueError("second musical loop lacks three matching acknowledgements")
    print(f"{len(sources)} sources with signal, fill {raw[1]}, peak {run['audio']['mix']['peak']}")


def check_ensemble(path):
    """Use drive.json long enough to hear both a wall hit and tyre slip."""
    run = json.loads(Path(path).read_bytes())
    if run.get("status") != "guest_time_limit" or run["audio"]["mix"]["overrange_samples"]:
        raise ValueError("capture must finish without a fault or clipping")
    stems = run["audio"]["stems"]
    if len(stems) != 36 or len({v["wav_sha256"] for v in stems.values()}) != 36:
        raise ValueError("expected 36 distinct WAVs")
    for name, track in stems.items():
        if not track["nonzero_samples"] or track["truncated"] or track["dropped_samples"]:
            raise ValueError(f"silent or incomplete track {name}")
    print(f"36 distinct stems, peak {run['audio']['mix']['peak']}")


class TestMusic(unittest.TestCase):
    def test_samples(self):
        for i,sample in enumerate(music.kit()):
            self.assertEqual(len(sample)%9,0)
            self.assertEqual(sample[-9]&3,1 if i else 3)
            self.assertFalse(any(v&3 for v in sample[:-9:9]))
            self.assertTrue(any(sample[1:9]))
        with self.assertRaises(ValueError):
            music.brr([1]*15)

    def test_score(self):
        self.assertEqual(music.STEPS,192)
        score=[music.arrange(i) for i in range(music.STEPS)]
        self.assertGreater(len(set(row[2][0] for row in score)),10)
        self.assertTrue(any(row[2][3] for row in score))
        self.assertTrue(any(row[2][2] for row in score))
        self.assertEqual(music.hz(69),440)
        for pulse,chords,_ in score:
            for pitch,gain,wave in pulse+chords:
                self.assertTrue(20<=pitch<=2000 and 0<=gain<=255 and wave in range(3))

    def test_extended_band(self):
        parts = music.band_tick(music.arrange(0),-1)
        self.assertEqual(len(parts),26)
        self.assertFalse(set(parts).intersection(music.DIRECT))
        maps = []
        ports = {}
        for i,chip in enumerate(parts):
            ports[chip] = 0x480000 + i*512
            maps.append(dict(master_id="genesis.cpu_m68000",target_id=chip,
                             base=ports[chip],allowed_widths=[1,2],write=True))
        contract = {"address_maps":maps, "guest_abi":{"m68k_sound_ports":ports}}
        score = [music.arrange(i % music.STEPS) for i in range(255)]
        code,devices = music.extra_band(score, contract, {})
        self.assertEqual(set(devices),set(parts))
        self.assertLess(len(code)+4096+512,30000)
        self.assertEqual(len(code)%2,0)
        rows = [music.band_tick(entry,i) for i,entry in enumerate(score)]
        for chip, regs in parts.items():
            self.assertTrue(any(row[chip]!=regs for row in rows),chip)
            expected = [r for r,_ in regs]
            self.assertTrue(all([r for r,_ in row[chip]]==expected for row in rows),chip)
        maps[0]["write"]=False
        with self.assertRaises(ValueError):
            music.extra_band(score, contract, {})

    def test_firmware(self):
        maps = []
        direct = {}
        def route(cpu,target,addr,write=True,execute=False):
            maps.append(dict(master_id=cpu,target_id=target,base=addr,allowed_widths=[1,2,4],
                             read=True,write=write,exec=execute))
        bridge = "genesis.cpu_m68000"
        for i,(cpu,bank,device) in enumerate(music.PARTS.values()):
            route(cpu,bank,0,execute=True)
            latch = ("board.bridge_m68k_to_aica","board.bridge_m68k_to_sat68k",cpu)[i]
            route(bridge,latch,0x400001+2*i)
            if i < 2:
                route(cpu,latch,0x500000)
                route(cpu,device,0x510000)
        for i,device in enumerate(music.DIRECT):
            direct[device] = 0x600000+512*i
            route(bridge,device,direct[device])
        contract = {"address_maps":maps,"guest_abi":{"m68k_sound_ports":direct}}
        configs = {}
        for hold in (None,*music.HOLD):
            with tempfile.TemporaryDirectory() as directory:
                m = {"images":[]}
                code,channels=music.add_audio(directory,m,contract,hold)
                self.assertLess(len(code),30000)
                self.assertEqual(len(code)%2,0)
                self.assertEqual(channels,list(music.DIRECT))
                configs[hold] = {}
                for entry in m["images"]:
                    path = Path(directory)/entry["path"]
                    data = path.read_bytes()
                    self.assertEqual(entry["sha256"],sha256(data).hexdigest())
                    configs[hold][path.stem]=data
        for part in music.HOLD:
            altered=[p for p in music.HOLD if configs[part][p]!=configs[None][p]]
            self.assertEqual(altered,[part])
        for name in ("pulse","chords"):
            table = configs[None][name][4096:]
            self.assertEqual(len(table),256*16)
            self.assertEqual(table[:16],bytes(16))
            self.assertNotEqual(table[43*16:44*16],table[193*16:194*16])
        self.assertEqual(unpack_from("<HH",configs[None]["lead"],0x400),(0x1000,0x1000))
        # Clear D0.W before every byte load, including after large fill indices.
        self.assertIn(bytes.fromhex("70001039"),configs[None]["chords"][:48])
        maps[0]["exec"]=False
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            music.add_audio(directory,{"images":[]},contract)


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--check-run":
        check_run(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=="--check-ensemble":
        check_ensemble(sys.argv[2])
    else:
        unittest.main()
