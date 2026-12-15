# SPDX-License-Identifier: Apache-2.0
"""Train Clang on a private drive, using a new private output tree."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import nsfu_machine as machine

ROOT=Path(__file__).resolve().parents[1]


def optimize(bh,out,jobs,version,data=None):
    out=out.resolve()
    if out.is_relative_to(ROOT) and not out.is_relative_to(ROOT/"out"):
        raise ValueError("choose a private output outside the checkout")
    out.mkdir(parents=True,exist_ok=False)
    build=out/"build"
    seed=out/"training"
    raw=out/"board.profraw"
    prof=out/"board.profdata"
    exe=build/machine.CLI

    def call(*cmd,cwd=out,output=None):
        subprocess.run(cmd,cwd=cwd,check=True,timeout=900,stdout=output,
            env=dict(os.environ,LLVM_PROFILE_FILE=str(raw)),
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

    config=["cmake","-S",bh,"-B",build,"-G","Ninja","-DCMAKE_BUILD_TYPE=Release",
            "-DBOOTHUSH_GUEST_ONLY=ON","-DCMAKE_C_COMPILER=clang","-DCMAKE_CXX_COMPILER=clang++",
            "-DPython3_EXECUTABLE="+sys.executable]
    make=["cmake","--build",build,"-j",str(jobs),"--target","boothush"]
    call(*config,"-DCMAKE_CXX_FLAGS_RELEASE=-O3 -DNDEBUG -fprofile-generate")
    call(*make)
    call(sys.executable,"-B",ROOT/"scripts"/"build.py",f"--v{version}","--ensemble","--crew",
         *(["--data",data.resolve(strict=True),"--records"] if data else ["--fixture"]),"--out",seed,"--exe",exe,"--boothush",bh)
    with (out/"training.json").open("xb") as result:
        board = f"idea0002-full-v{version}"
        call(exe,"--machine","custom","--board",machine.board_file(seed,board+".lock.json"),
             *machine.strict_args(board),"--images","nsfu.images.json",
             "--input","drive.json","--dashboard-labels","dashboard.json","--activity-json","activity.json",
             "--check-stream","--ticks","500000000","--until-us","6300000","--timeout-ms","90000",
             cwd=seed,output=result)
    run=json.loads((out/"training.json").read_bytes())
    if run["status"]!="guest_time_limit" or run["video"]["published_frames"]<180:
        raise RuntimeError("training did not complete")
    call("llvm-profdata","merge","-o",prof,raw)
    call(*config,"-DCMAKE_CXX_FLAGS_RELEASE=-O3 -DNDEBUG -fprofile-use="+prof.as_posix())
    call(*make)
    print("Use scripts/build.py --exe",exe)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boothush",type=Path,default=machine.default_root())
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--jobs",type=int,choices=range(1,9),default=3)
    parser.add_argument("--version",type=int,choices=range(13,19),default=17)
    parser.add_argument("--data",type=Path,help="exercise the retail-data path during private profile training")
    args=parser.parse_args()
    optimize(args.boothush.resolve(strict=True),args.out,args.jobs,args.version,args.data)
