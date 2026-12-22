# SPDX-License-Identifier: Apache-2.0
"""Exercise Drift Attack on an isolated v19 garage, without touching Circuit.sav."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import line
import nsfu_machine as machine
from replay import FIELDS, NO_WINDOW, dump, require


def test(package):
    pkg = package.resolve(strict=True)
    board_id = machine.read(pkg/"nsfu.images.json")["board_id"]
    board = machine.board_file(pkg, board_id+".lock.json")
    event = machine.read(pkg/"diagnostics/drift.json")
    route = machine.read(pkg/"drift.json")
    with TemporaryDirectory(dir=pkg.parent) as folder:
        home = Path(folder)
        save, inp = home/"Private test.sav", home/"keys.json"

        def boot(seconds, keys=None, manifest="nsfu.images.json"):
            replay = route if keys is None else dict(schema_version=route["schema_version"],
                events=[dict(time_ns=t*1000000, device_id="board.play_controls", pin="buttons", value=v)
                        for t,v in keys])
            dump(inp, replay)
            cmd = [pkg/machine.CLI, "--machine", "custom", "--board", board,
                   *machine.strict_args(board_id), "--images", pkg/manifest,
                   "--input", inp, "--ticks", "10000000000", "--until-us", str(round(1000000*seconds)),
                   "--battery", "3do.dram_2m:0x1a0000:1024", "--battery-file", save,
                   "--inspect-bank", "3do.dram_2m:0x180000:216",
                   "--inspect-bank", "3do.dram_2m:0x187000:52",
                   "--inspect-bank", "3do.dram_2m:0x1a0000:88",
                   "--check-stream", "--timeout-ms", "200000"]
            p = subprocess.run(cmd, cwd=pkg, capture_output=True, timeout=215, creationflags=NO_WINDOW)
            require(p.returncode==0, (p.stderr or p.stdout)[:400])
            d = json.loads(p.stdout)
            require(d["status"]=="guest_time_limit" and not d["trace"]["dropped"], str(d)[:300])
            race, drift, data = [bytes.fromhex(x["bytes"]) for x in d["inspections"]]
            state = dict(zip(FIELDS, struct.unpack("<54i",race), strict=True))
            result = dict(zip(event["fields"], struct.unpack("<13i",drift), strict=True))
            require(state["fault"]==state["late"]==0 and save.read_bytes().endswith(data+bytes(936)),
                    "guest error, missed frame or lost battery write")
            return state, result, struct.unpack("<22I",data)

        state, finish, old = boot(line.ATTACK_S)
        require(state["phase"]==4 and finish["active"]==1 and finish["ticks"]==3600 and
                finish["chain"]==0 and finish["medal"]>=1 and
                finish["score"]==finish["personal"]==old[14] and finish["new_record"]==1,
                f"timed result or record failed {finish}")
        require(old[:14]==(0x0142484e,0,1)+(0,)*11 and not any(old[15:]), "Circuit or other records changed")
        print("PASS finished", finish, "frame", state["frame"], "late", state["late"], flush=True)
        for track, expected in ((1001,old[14]),(1008,0)):
            _, e, b = boot(.75, [], f"garage/SKYLINE-{track}-3.json")
            require(e["personal"]==expected and e["active"]==0 and b==old, "cross-course save leak")
        print("PASS Skyline reload and per-course isolation",flush=True)

        # Five seconds of throttle, then brake and steer for 0.4 s and hold the slide.
        start = [(122,64),(255,0),(389,512),(522,0),(655,256),(722,1),(8522,10),(8922,9)]
        # The held slide meets the wall 10.9 s after boot on Market Street.
        a, wall, b = boot(11.4, start)
        require(a["hits"]>0 and wall["lost"]>0 and wall["score"]==0 and b==old, f"wall {wall}")
        _, recovery, b = boot(9.9, start+[(9222,512),(9355,1)])
        require(recovery["lost"]>0 and recovery["chain"]==0 and b==old, "recovery kept the chain")
        print("PASS lost", wall["lost"], "on wall and", recovery["lost"], "on recovery", flush=True)

        pause = start+[(9222,64),(9355,0)]
        a, held, _ = boot(9.7, pause)
        c, later, _ = boot(10.8, pause)
        require(a["phase"]==c["phase"]==3 and held==later and held["chain"]>0, "pause advanced the event")
        a, reset, b = boot(10.8, pause+[(9522,512),(9655,0),(9788,512),(9922,0),(10055,256),(10188,1)])
        require(a["phase"]==1 and reset["ticks"]==reset["active"]==reset["selected"]==0 and b==old,
                "Circuit restart failed")
        print("PASS pause, switch back to Circuit, saved score retained", flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    test(parser.parse_args().package)
