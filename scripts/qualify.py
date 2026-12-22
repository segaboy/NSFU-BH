# SPDX-License-Identifier: Apache-2.0
"""Isolated launcher, controller, frame repeatability and race integration tests."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import nsfu_machine as machine
from replay import run, require, sha, dump, NO_WINDOW


def launches(pkg,shortcut):
    with tempfile.TemporaryDirectory() as home:
        downloads=Path(home)/"Downloads"
        downloads.mkdir()
        start=downloads/"Race shortcut (2).cmd"
        shutil.copy2(shortcut,start)
        for name in ("Play-NSFU-BH.cmd","Start-NSFU-BH.cmd"):
            (downloads/name).write_text("@exit /b 81\n",encoding="ascii")
        def check(launcher,*args):
            p=subprocess.run([os.environ["COMSPEC"],"/d","/c","call",launcher,"--check",*args],
                cwd=downloads,capture_output=True,creationflags=NO_WINDOW,timeout=30)
            require(p.returncode==0,f"launcher failed: {launcher}, exit {p.returncode}")
            d=json.loads(p.stdout.splitlines()[-1])
            require(d["status"]=="guest_time_limit" and d["video"]["published_frames"]>=4,
                    f"no guest from {launcher}")
            return d
        a,b=check(start),check(pkg/"Play-NSFU-BH.cmd")
        require(a==b,"movable shortcut launched a different board or different guest")
        if (pkg/"diagnostics/drift.json").is_file():
            d=check(pkg/"Drift-NSFU-BH.cmd")
            require(any(x["offset"]==0x187000 and bytes.fromhex(x["bytes"])[:8]==(1).to_bytes(4,"little")*2
                        for x in d["inspections"]), "Drift launcher failed to select the event")
            print("PASS direct Drift Attack startup",flush=True)
        if (pkg/"diagnostics/events.json").is_file():
            def mode(launcher, expected):
                d=check(pkg/launcher)
                require(any(x["offset"]==0x187000 and bytes.fromhex(x["bytes"])[52:60]==expected.to_bytes(4,"little")*2
                            for x in d["inspections"]), f"{launcher} loaded the wrong mode")
            mode("Knockout-NSFU-BH.cmd",2)
            if (pkg/"DriftCourse.images.json").exists():
                mode("Drift-Track-NSFU-BH.cmd",3)
            if (pkg/"DragCourse.images.json").exists():
                mode("Drag-NSFU-BH.cmd",4)
            print("PASS event launcher selection",flush=True)
        if (pkg/"Garage-NSFU-BH.cmd").is_file():
            c=check(pkg/"Garage-NSFU-BH.cmd","SKYLINE","1008","3")
            require(c["guest_image_hashes"]["3do.dram_2m"]!=a["guest_image_hashes"]["3do.dram_2m"],
                    "garage did not load a different course")
        print("PASS launchers, including stale neighbors",flush=True)


DUEL_S=140  # Long enough for the slowest rival to finish.


def supports_duel(pkg):
    return any((pkg/f"idea0002-full-v{version}.lock.json").is_file() for version in range(14,20))


def controls(pkg,out):
    base=[(180,1)]
    route=[*base,(3700,9),(4100,1)]
    drive=run(pkg,out/"drive",5,base,"off",True,5)
    if (pkg/"fleet.pvr").is_file() and not json.loads(
            (pkg/"diagnostics/course.manifest.json").read_bytes())["fixture"]:
        from causal import ta_counters, sprite_counters
        result=json.loads((out/"drive/result.json").read_bytes())
        ta=ta_counters(result,pkg)
        sprite_counters(result)
        print("PASS PowerVR2",ta["ta_triangles"],"triangles,",ta["ta_visible_pixels"],"visible pixels",flush=True)
    turn=run(pkg,out/"turn",5,route,"paint",True,5)
    again=run(pkg,out/"repeat",5,route,"off",True,5)
    for k in ("state_sha256","frames_sha256","pcm_sha256","ticks","frames"):
        require(turn[k]==again[k],f"monitor affected {k}")
    require(drive["state"]["lateral"]!=turn["state"]["lateral"] and
            drive["frames_sha256"]!=turn["frames_sha256"],"steering failed")
    require(turn["state"]["speed"]>0,"failed to accelerate")
    pause=run(pkg,out/"pause",5,[*route,(4300,65),(4600,0)],"off")["state"]
    require(pause["phase"]==3 and pause["elapsed"]<turn["state"]["elapsed"],"pause failed")
    recover=run(pkg,out/"recover",5,[*route,(4650,512),(4900,0)],"off")["state"]
    require(abs(recover["lateral"])<8 and abs(recover["speed"])<3,"recovery failed")
    back=run(pkg,out/"reverse",5,[(200,2)],"off")["state"]
    require(back["speed"]<0 and back["wrong"],"reverse warning failed")
    restart=run(pkg,out/"restart",5,[*route,(4300,256),(4500,0)],"off")["state"]
    require(restart["phase"]==1 and restart["elapsed"]==0 and restart["distance"]==0,"restart failed")
    print("PASS steering, throttle, pause, recovery, reverse, wrong-way and restart",flush=True)
    if supports_duel(pkg):
        rival_selection(pkg,out)


def rival_selection(pkg,out):
    # Both presets launch alike. They part in the first bend.
    def drive(mode,button):
        result=run(pkg,out/mode,10.1,[(135,64),(270,0),(385,button),(520,0),
                   (670,256),(790,1)],"stats")
        require(result["late"]==0, f"{mode} missed a deadline")
        return result["state"]
    a,b=drive("club",0),drive("pro",128)
    require(a["phase"]==b["phase"]==2 and a["elapsed"]==b["elapsed"],"rival start skew")
    require(b["opponent"]>a["opponent"]>0,"F did not select a faster opponent")
    print("PASS rival preset",a["opponent"],b["opponent"],"Q8 m",flush=True)


def driven_win(state,recorded):
    require(state["phase"]==4 and state["place"]==1 and state["lap"]>=1 and not state["late"],
            f"the driven Pro race did not win: {state}")
    require(all(state[k]==recorded[k] for k in ("elapsed","distance","hits")),
            "the package did not repeat the recorded race")


def throttle_loss(state):
    require(state["phase"]==5 and 2<=state["place"]<=4 and state["checkpoint"]==2
            and state["distance"]>0 and not state["late"],
            f"expected throttle alone to lose Pro after both splits: {state}")


def driven(pkg,out,root,name,start):
    """Let the test driver win a race, then repeat its presses on the package."""
    import line
    presses,recorded=line.record(pkg,root,(out/(name+"-line")).resolve(),DUEL_S,start=start)
    # More than 112 s fill the engine's 524,288-row trace. These checks only
    # read the final race state.
    state=run(pkg,out/name,DUEL_S,presses,"stats",whole_trace=False)["state"]
    driven_win(state,recorded)
    print(name,"place",state["place"],"time",state["elapsed"]/60,flush=True)


def duel(pkg,out,root):
    """Win one Pro race with brakes and steering, and lose one on throttle.

    The old check expected throttle alone to beat Pro. That held against the
    single opponent of v14. Three rivals now corner faster than a car that
    scrapes the rails, so the winning race needs a driver.
    """
    require((pkg/"fleet.pvr").is_file(), "the duel requires a four-car game data package")
    meta=json.loads((pkg/"diagnostics"/"course.manifest.json").read_bytes())
    require(str(meta["course"])=="1001" and meta["car"]=="RX7", "RX7 and track 1001 required")
    import line
    driven(pkg,out,root,"pro-driven",line.PRO)
    state=run(pkg,out/"pro-throttle",DUEL_S,line.PRO,"stats",whole_trace=False)["state"]
    throttle_loss(state)
    print("pro-throttle place",state["place"],"time",state["elapsed"]/60,flush=True)


def race_result(mode,s,pack):
    phase=5 if mode=="idle" else 4
    expected=4 if mode=="idle" and pack else phase-3
    require(s["phase"]==phase and s["place"]==expected and s["late"]==0, f"{mode}: {s}")
    if mode=="gas":
        # The training road is gentle enough to drive flat out.
        require(s["lap"]==1 and s["hits"]==0, f"no clean lap: {s}")


def race(pkg,out,root,fixture):
    """Win one Club race and lose one without touching the controls.

    Market Street needs a driver. Rubbing along its rails costs speed, so
    throttle alone no longer wins there.
    """
    if not fixture:
        import line
        driven(pkg,out,root,"club-driven",line.CLUB)
    for mode, stop in [("gas",33),("idle",40)] if fixture else [("idle",170)]:
        s=run(pkg,out/mode,stop,mode,"stats",whole_trace=fixture)["state"]
        race_result(mode,s,(pkg/"fleet.pvr").exists())
        print(mode, "finish",s["elapsed"]/60, "seconds", flush=True)

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package",type=Path)
    ap.add_argument("output",type=Path)
    ap.add_argument("--shortcut",type=Path)
    ap.add_argument("--race",action="store_true",help="a Club win and loss on RX7/1001, which needs the ARM compiler, or on the training road")
    ap.add_argument("--duel",action="store_true",help="a driven RX7 Pro win and a throttle-only loss, needs the ARM compiler")
    ap.add_argument("--boothush",type=Path,default=machine.default_root())
    ap.add_argument("--launch-only",action="store_true")
    ap.add_argument("--skip-launch",action="store_true")
    a=ap.parse_args()
    package=a.package.resolve(strict=True)
    if not a.skip_launch:
        shortcut=a.shortcut or package.with_name(package.name+"-shortcut")/"Start-NSFU-BH.cmd"
        launches(package,shortcut.resolve(strict=True))
    if not a.launch_only:
        controls(package,a.output)
        if a.duel:
            duel(package,a.output,a.boothush.resolve(strict=True))
        if a.race:
            fixture=json.loads((package/"diagnostics"/"course.manifest.json").read_bytes())["fixture"]
            race(package,a.output,a.boothush.resolve(strict=True),fixture)
