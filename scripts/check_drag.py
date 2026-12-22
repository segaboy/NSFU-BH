# SPDX-License-Identifier: Apache-2.0
"""Boot the stock 1201 guest and exercise the drag strip with a disposable save."""
import argparse
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import nsfu_machine as machine
from replay import NO_WINDOW, require, FIELDS


def test(package, case):
    pkg = package.resolve(strict=True)
    machine.lock_data(pkg/(machine.BOARD19+".lock.json"), machine.BOARD19)
    names = machine.read(pkg/"diagnostics/events.json")["fields"]
    require(len(names)==40, "expected the 160-byte drag event page")
    with TemporaryDirectory(dir=pkg.parent) as scratch:
        battery = Path(scratch)/"Drag.sav"
        def boot(seconds, controls):
            cmd = [pkg/machine.CLI, "--machine","custom","--board",pkg/"nsfu.bhm","--strict-full",
                   "--images","DragCourse.images.json","--input",controls,"--check-stream",
                   "--ticks",str(round(seconds*80000000)),"--until-us",str(round(seconds*1000000)),
                   "--timeout-ms","120000","--battery","3do.dram_2m:0x1a0000:1024","--battery-file",battery,
                   "--inspect-bank","3do.dram_2m:0x180000:656","--inspect-bank","3do.dram_2m:0x187000:160",
                   "--inspect-bank","3do.dram_2m:0x1a0000:108"]
            result = subprocess.run(cmd,cwd=pkg,capture_output=True,timeout=125,creationflags=NO_WINDOW)
            require(result.returncode==0, (result.stderr or result.stdout)[:300])
            report = json.loads(result.stdout)
            require(report["status"]=="guest_time_limit" and not report["trace"]["dropped"], "incomplete replay")
            bus, page, save = [bytes.fromhex(x["bytes"]) for x in report["inspections"]]
            state = dict(zip(FIELDS,struct.unpack_from(f"<{len(FIELDS)}i",bus),strict=True))
            event = dict(zip(names,struct.unpack("<40i",page),strict=True))
            require(state["late"]==state["fault"]==0 and event["mode"]==event["queued"]==4,
                    "deadline, fault or wrong mode")
            records = struct.unpack("<27I",save)
            require(records[:25]==(0x0142484e,0,1)+(0,)*22 and not records[26],
                    "changed another profile")
            require(battery.read_bytes().endswith(save+bytes(916)), "save differs from guest RAM")
            return state,event,records[25]

        controls = pkg/"drag.json"
        if case=="barrier":
            # Same revs, shifts and nitrous. Hold the starting lane through the works.
            sequence = machine.read(controls)
            for edge in sequence["events"]:
                edge["value"] &= ~60
            controls = Path(scratch)/"straight.json"
            controls.write_text(json.dumps(sequence),encoding="ascii")
        if case=="heat":
            controls = pkg/"gas.json"
        state, event, best = boot({"win":32,"barrier":20,"heat":11}[case],controls)
        if case=="win":
            require(state["phase"]==4 and state["place"]==state["lap"]==1 and not state["hits"]
                    and not event["retirement"] and event["launch_grade"]==3
                    # At 30 Hz the shift into third comes two steps before
                    # its Perfect band and grades Good. Nothing is retimed.
                    and event["shifts"]==5 and event["perfect"]==4 and event["cleared"]==event["changes"]==2
                    and event["new_record"]==1 and state["elapsed"]==event["drag_best"]==best>0,
                    f"unexpected finish {event}")
        else:
            require(state["phase"]==5 and event["retirement"]==(6 if case=="heat" else 7)
                    and state["hits"]==int(case=="barrier") and not event["new_record"] and not best,
                    f"unexpected retirement {event}")
        _, loaded, stored = boot(.45,pkg/"idle.json")
        require(loaded["drag_best"]==stored==best and not loaded["new_record"] and not loaded["shifts"],
                "restart lost the record or retained race state")
        print("PASS Drag",case,"ticks",state["elapsed"],"top km/h",event["top_kmh"],
              "perfect",event["perfect"],"retirement",event["retirement"],"reloaded",stored)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("--case",choices=["win","heat","barrier"],default="win")
    args=parser.parse_args()
    test(args.package,args.case)
