# SPDX-License-Identifier: Apache-2.0
"""Complete the dedicated Drift Track 2 profile and check isolated records."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import line
import nsfu_machine as machine
from replay import NO_WINDOW, require


def test(pkg):
    pkg = pkg.resolve(strict=True)
    machine.lock_data(pkg/(machine.BOARD19+".lock.json"), machine.BOARD19)
    meta = machine.read(pkg/"diagnostics/events.json")
    with TemporaryDirectory(dir=pkg.parent) as scratch:
        battery = Path(scratch)/"Track2.sav"
        def boot(seconds, route):
            cmd = [pkg/machine.CLI, "--machine","custom","--board",pkg/"nsfu.bhm","--strict-full",
                   "--images","DriftCourse.images.json","--input",route,"--check-stream",
                   "--ticks","4000000000","--until-us",str(round(seconds*1000000)),"--timeout-ms","200000",
                   "--battery","3do.dram_2m:0x1a0000:1024","--battery-file",battery,
                   "--inspect-bank","3do.dram_2m:0x180000:656","--inspect-bank","3do.dram_2m:0x187000:100",
                   "--inspect-bank","3do.dram_2m:0x1a0000:100"]
            result = subprocess.run(cmd,cwd=pkg,capture_output=True,timeout=205,creationflags=NO_WINDOW)
            require(result.returncode==0, (result.stderr or result.stdout)[:300])
            report = json.loads(result.stdout)
            require(report["status"]=="guest_time_limit" and not report["trace"]["dropped"], "run incomplete")
            bus, status, save = [bytes.fromhex(x["bytes"]) for x in report["inspections"]]
            state = struct.unpack("<164i",bus)
            event = dict(zip(meta["fields"][:25],struct.unpack("<25i",status),strict=True))
            require(state[22]==state[23]==state[39]==0 and event["mode"]==3, "late, fault, traffic or wrong mode")
            require(battery.read_bytes().endswith(save+bytes(924)), "record write failed")
            return state,event,struct.unpack("<25I",save)

        race, result, before = boot(line.TRACK_S,"drift-track.json")
        require(race[1]==4 and race[17]==race[20]==1 and result["zones"]==4 and
                result["score"]>max(result["focus"],result["civic"],result["eclipse"]) and
                result["score"]==result["personal"]==before[22] and result["new_record"]==1,
                f"Drift Track 2 result mismatch {result}")
        require(before[:22]==(0x0142484e,0,1)+(0,)*19 and before[23:]==(0,0), "other records changed")
        race, record, after = boot(.45,"idle.json")
        require(race[1]==1 and record["personal"]==result["score"] and not record["new_record"]
                and not record["score"] and before==after, "personal best lost on restart")
        print("PASS Drift Track 2, four zones, record reload, isolated save", record["personal"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    test(parser.parse_args().package)
