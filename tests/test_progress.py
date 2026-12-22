"""Public checks for persistent guest progression and coverage reporting."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from participation import audit, classify, machine


class Progress(unittest.TestCase):
    def test_challenge(self):
        cc=shutil.which("clang",path=os.environ.get("BOOTHUSH_ARM_LLVM_BIN")) or shutil.which("cc")
        if not cc:
            self.skipTest("requires a host C compiler")
        with tempfile.TemporaryDirectory() as folder:
            exe=Path(folder)/"records.exe"
            subprocess.run([cc,"-O2","-std=c11","-Wall","-Wextra","-Werror","-I",ROOT/"src",
                            ROOT/"tests/progress.c","-o",exe],cwd=folder,check=True,timeout=30)
            subprocess.run([exe],cwd=folder,timeout=10,check=True)

    def test_counter_is_not_coverage(self):
        data=dict(masters={},devices={"test":{"last_seq":25}},memory_banks={},
                  audio={"stems":{"test":dict(nonzero_samples=0, gain_q8=255,dropped_samples=0)}})
        chip=dict(instance_id="test",backend_kind="sound")
        self.assertEqual(classify(chip,data)[0],"unproven")
        data["audio"]["stems"]["test"]["nonzero_samples"]=99
        self.assertEqual(classify(chip,data)[0],"audio")
        data["audio"]["stems"]["test"]["gain_q8"]=0
        self.assertEqual(classify(chip,data)[0],"unproven")
        data["masters"]["test"]=dict(instructions=42)
        chip["backend_kind"]="unimplemented"
        self.assertEqual(classify(chip,data)[0],"unsupported")

    def test_film_of_another_course(self):
        board="idea0002-full-v19"
        with tempfile.TemporaryDirectory() as folder:
            package, film=Path(folder)/"package", Path(folder)/"film"
            (package/"courses").mkdir(parents=True)
            film.mkdir()
            files={machine.CLI:b"program","shared.bin":b"board","courses/street.bin":b"street"}
            for name,raw in files.items():
                (package/name).write_bytes(raw)
            keys={name:sha256(raw).hexdigest() for name,raw in files.items()}
            (package/(board+".lock.json")).write_text(json.dumps(dict(board_id=board,lock_sha256="lock",instances=[
                dict(instance_id=f"chip{i}",role="",backend_kind="unimplemented") for i in range(254)])))
            (package/"courses/1102.json").write_text(json.dumps(dict(board_id=board,board_lock_sha256="lock",images=[
                dict(target_id="street",path="street.bin"),dict(target_id="shared",offset=8,path="../shared.bin")])))
            segments=[dict(target_id="street",offset=0,sha256=keys["courses/street.bin"]),
                      dict(target_id="shared",offset=8,sha256=keys["shared.bin"])]
            (film/"result.json").write_text(json.dumps(dict(
                status="guest_time_limit",trace=dict(dropped=0),board_id=board,lock_sha256="lock",
                guest_image_segments=segments,audio=dict(mix=dict(nonzero_samples=1),stems={}),
                video=dict(published_frames=1),masters={},devices={},memory_banks={},input_accounting={})))
            summary=dict(manifest="courses/1102.json",host_sha256=keys[machine.CLI])
            (film/"summary.json").write_text(json.dumps(summary))
            audit(package,film)
            self.assertEqual(json.loads((film/"participation.json").read_bytes())["counts"],{"unsupported":254})
            (film/"summary.json").write_text(json.dumps(dict(summary,manifest="../1102.json")))
            with self.assertRaises(ValueError):
                audit(package,film)

    def test_sprite_visibility(self):
        chip=dict(instance_id="saturn.vdp1",backend_kind="saturn_vdp1")
        counters=dict(swaps=3,sprites=3,visible_pixels=120)
        data=dict(masters={},devices={"saturn.vdp1":counters},memory_banks={},audio={"stems":{}})
        self.assertEqual(classify(chip,data)[0],"display")
        for field in counters:
            data["devices"]["saturn.vdp1"]=counters | {field:0}
            self.assertEqual(classify(chip,data)[0],"unproven")

    def test_both_directions(self):
        chip=dict(instance_id="board.bridge",backend_kind="mailbox")
        data=dict(masters={},devices={"board.bridge":dict(host_writes=1,dev_writes=0)},
                  memory_banks={},audio={"stems":{}})
        self.assertEqual(classify(chip,data)[0],"unproven")
        data["devices"]["board.bridge"]["dev_writes"]=1
        self.assertEqual(classify(chip,data)[0],"bridge")


if __name__=="__main__":
    unittest.main()
