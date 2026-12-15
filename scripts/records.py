# SPDX-License-Identifier: Apache-2.0
"""Black-box guest record checks. Never open or replace a player's save."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import nsfu_machine as machine
from replay import FIELDS, NO_WINDOW, dump, require


def test(package, finish=False):
    pkg=package.resolve(strict=True)
    board_id=machine.read(pkg/"nsfu.images.json")["board_id"]
    board=machine.board_file(pkg, board_id+".lock.json")
    require((pkg/"diagnostics"/"records.json").is_file(), "build with --records first")
    with TemporaryDirectory() as folder:
        home=Path(folder)
        save=home/"Private test.sav"
        inp=home/"keys.json"

        def boot(manifest="nsfu.images.json", events=(), duration=.75, corrupt=False):
            dump(inp,dict(schema_version="boothush.input_replay.v1",
                events=[dict(time_ns=t*1000000,device_id="board.play_controls",pin="buttons",value=v)
                        for t,v in events]))
            cmd=[pkg/machine.CLI,"--machine","custom","--board",board,*machine.strict_args(board_id),"--images",pkg/manifest,
                 "--input",inp,"--ticks","10000000000","--until-us",str(int(1000000*duration)),
                 "--battery","3do.dram_2m:0x1a0000:1024","--battery-file",save,
                 "--inspect-bank","3do.dram_2m:0x180000:216","--inspect-bank","3do.dram_2m:0x1a0000:56",
                 "--check-stream","--timeout-ms",str(int(20000+duration*6000))]
            p=subprocess.run(cmd,cwd=pkg,capture_output=True,timeout=30+duration*6,creationflags=NO_WINDOW)
            d=json.loads(p.stdout)
            if corrupt:
                require(p.returncode!=0 and d.get("error_code")=="battery_load_error",str(d)[:300])
                return
            require(p.returncode==0 and d["status"]=="guest_time_limit",str(d)[:300])
            fields,data=[bytes.fromhex(x["bytes"]) for x in d["inspections"]]
            state=dict(zip(FIELDS,struct.unpack("<54i",fields),strict=True))
            require(state["fault"]==0 and state["late"]==0 and save.read_bytes().endswith(data+bytes(968)),
                    "lost battery write or missed frame")
            return state, struct.unpack("<14I",data)

        state,b=boot(events=[(130,64),(220,0),(320,9),(510,0)])
        require(state["phase"]==3 and b[:6]==(0x0142484e,1,2,0,0,0), "paint/laps not saved")
        state,b=boot("garage/SKYLINE-1008-3.json")
        require(state["style"]==1 and state["laps"]==2,"different garage launch lost profile")
        state,b=boot(events=[(130,64),(220,0),(320,6),(510,0)])
        require(b[1:3]==(0,1), "return to stock failed")
        print("PASS shared profile after car, circuit, tune, lap and paint changes",flush=True)
        if finish:
            state,b=boot(events=[(0,1)],duration=100)
            require(state["phase"]==4 and b[3:6]==(1,1,1) and b[6]>0 and b[6]==state["best"],
                    f"race record mismatch {b}")
            state,c=boot(events=[(130,64),(220,0),(320,4),(510,0)])
            require(state["best"]==b[6] and c[1]==2 and c[3:]==b[3:],"first paint unlock or lap lost")
            state,c=boot("garage/SKYLINE-1008-3.json")
            require(state["best"]==0 and c[6]==b[6],"mixed records across circuits")
            print("PASS RX7/1001 win, lap record, first unlock and cross-circuit isolation",flush=True)
        bad=save.read_bytes()[:-1]+b"!"
        save.write_bytes(bad)
        boot(corrupt=True)
        require(save.read_bytes()==bad,"damaged profile was overwritten")
        print("PASS corrupt save rejection",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("--finish",action="store_true")
    args=parser.parse_args()
    test(args.package,args.finish)
