# SPDX-License-Identifier: Apache-2.0
"""Run fresh, bounded guest replays and measure displayed frames and mixed audio."""
import argparse
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
from time import perf_counter

if __package__:
    from . import nsfu_machine as machine
else:
    import nsfu_machine as machine

FIELDS = """tick phase request reply keys distance lateral speed gear rpm boost shake rival
lights skid hits opponent place elapsed checkpoint lap wrong late fault frame render_us
max_us sim_us boosting steer segment countdown road count inverse progress hz_ticks laps
traffic collisions best mode selection rival_lane view pitch horizon style flame warning
turn gate shift slip""".split()
FIELD_NAMES = ["skyline","eclipse","supra","golf"]
PACK_FIELDS = ("""damage pace lane street launch wake backup rescue marker danger wind delta heat
                gate_pulse urgency corner_light closing avoidance pro next_pro""".split()
               +[phase+name+"_"+field for phase in ("","view_") for name in FIELD_NAMES
                 for field in ("distance","lateral","speed","yaw")]
               +"""passes blocks contacts bumps drift roll heave slip_angle camera_x camera_y camera_z body_yaw visible
               skyline_tri eclipse_tri supra_tri golf_tri skyline_frames eclipse_frames supra_frames golf_frames
               four_frames drift_ticks peak_slip peak_roll peak_pitch peak_heave
               near_side near_forward range_q6 approach_q4 alerts""".split())
# Distinguish the older four-list formats by the package's layout tag.
METRO_NAMES = FIELD_NAMES+["traffic2","traffic3"]
METRO_FIELDS = (PACK_FIELDS[:20]
    +[phase+name+"_"+field for phase in ("","view_") for name in METRO_NAMES
        for field in ("distance","lateral","speed","yaw")]
    +PACK_FIELDS[52:65]
    +[name+"_"+suffix for suffix in ("tri","frames") for name in METRO_NAMES]
    +PACK_FIELDS[73:]+["beam","skyline_cut","intersections","wet_lights","sidewalks","returns"])
assert len(FIELDS+METRO_FIELDS)==164
COURSE_DRIVES = "sprint","lap","strip","slides"  # Of courses.py.
TOURS = "menu","options","camera","controls","quick","paint","body","details","vinyls","decals","rivals","sounds","music","movies","prologue","new-career","career-race","prizes","papers","players","sparks","smoke","blur","jump","hills"  # Of tour.py.
NO_WINDOW = getattr(subprocess,"CREATE_NO_WINDOW",0)


def require(test, msg):
    if not test:
        raise ValueError(msg)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value,indent=2)+"\n",encoding="utf-8")


def run(package, output, seconds, inputs="drive", panel="stats", film=False, fps=15, exe=None, whole_trace=True, since=0):
    """Run the guest for so many seconds. A film can begin later than the run does."""
    package = package.resolve(strict=True)
    output = output.resolve()
    output.mkdir(exist_ok=False,parents=True)
    board = machine.read(package/"nsfu.images.json")["board_id"]
    lock = machine.board_file(package, board+".lock.json")
    source = package/(inputs+".json") if isinstance(inputs,str) else output/"controls.json"
    if not isinstance(inputs,str):
        dump(source,dict(schema_version="boothush.input_replay.v1",
             events=[dict(time_ns=int(ms*1e6),device_id="board.play_controls",pin="buttons",value=value)
                     for ms,value in inputs]))
    exe = exe or package/machine.CLI
    timeout = max(60,ceil(seconds*10))
    pack=(package/"fleet.pvr").is_file()
    metro=(package/"diagnostics"/"metro.json").is_file()
    fields=FIELDS+(METRO_FIELDS if metro else PACK_FIELDS) if pack else FIELDS
    manifest = ("DragCourse.images.json" if inputs=="drag" else
                "DriftCourse.images.json" if inputs=="drift-track" else
                f"courses/{machine.read(package/'courses/drives.json')[inputs]['course']}.json" if inputs in COURSE_DRIVES else
                "nsfu.images.json")
    args = [exe,"--machine","custom","--board",lock,*machine.strict_args(board),"--images",package/manifest,
            "--input",source,"--ticks",str(ceil(80_000_000*seconds)),"--until-us",str(round(seconds*1e6)),
            "--timeout-ms",str(timeout*1000),"--inspect-bank",f"3do.dram_2m:0x180000:{4*len(fields)}"]
    timing_pages=ceil(min(4096,seconds*30)/1024)
    for i in range(timing_pages):
        args += ["--inspect-bank",f"3do.dram_2m:0x{0x181000+i*4096:x}:4096"]
    if board in machine.AUX_BOARDS:
        for i in range(timing_pages):
            args += ["--inspect-bank",f"3do.dram_2m:0x{0x18a000+i*4096:x}:4096"]
    # With the menu, a run may start several race programs. Each one counts its own frames.
    has_menu="media" in machine.read(package/manifest) and (package/"hub.bin").is_file()
    if has_menu:
        args += ["--inspect-bank","3do.dram_2m:0x1b1000:16"]
    if isinstance(inputs,str) and source.with_suffix(".sav").is_file():
        # The recording goes on from a saved game. Leave its file as it is.
        args += ["--save-file",shutil.copyfile(source.with_suffix(".sav"),output/"Test.sav")]
    has_event=(package/"diagnostics"/"drift.json").is_file()
    if has_event:
        meta=package/"diagnostics"/"events.json"
        names=machine.read(meta if meta.exists() else meta.with_name("drift.json"))["fields"]
        require(0<len(names)<=40, "invalid event inspection")
        args += ["--inspect-bank",f"3do.dram_2m:0x187000:{4*len(names)}"]
    if film:
        args += ["--evidence",output/"movie","--video-fps",str(fps)]
        # The sound begins with the run in any case. encode() leaves out what comes before the film.
        args += ["--capture-seconds",str(ceil(seconds)),"--video-from-us",str(round(since*1e6))] if since else ["--extended-audio"]
        if panel == "paint":
            args += ["--dashboard-frames",output/"panels"]
    else:
        args += ["--check-stream"]
    if panel != "off":
        labels = json.loads((package/"dashboard.json").read_bytes())
        if panel=="paint":
            labels["$panel"]["profile"]=True
            args += ["--dashboard-bmp",output/"screen.bmp"]
        dump(output/"labels.json",labels)
        args += ["--activity-json",output/"activity.json","--dashboard-labels",output/"labels.json"]
    start = perf_counter()
    p = subprocess.run(args,cwd=package,capture_output=True,timeout=timeout+10,creationflags=NO_WINDOW)
    wall = perf_counter()-start
    (output/"result.json").write_bytes(p.stdout)
    require(p.returncode==0, f"BootHush exit {p.returncode} in {output}: {p.stderr[:300]}")
    d = json.loads(p.stdout)
    require(d["status"]=="guest_time_limit","fault or timeout")
    require(not whole_trace or not d["trace"]["dropped"],"incomplete trace")
    pieces = [bytes.fromhex(a["bytes"]) for a in d["inspections"]]
    if has_event:
        event=dict(zip(names,struct.unpack(f"<{len(names)}i",pieces.pop()),strict=True))
    _,loads,before,late = struct.unpack("<4I",pieces.pop()) if has_menu else (0,)*4
    s = dict(zip(fields,struct.unpack(f"<{len(fields)}i",pieces[0]),strict=True))
    require(not s["fault"] and s["phase"]!=6, f"guest fault {s['fault']}")
    frames = d["video"]["published_frames"]
    require(frames and frames==before+s["frame"] and s["request"]-s["reply"] in (0,1), "incomplete frame")
    require(d["input_accounting"]["controls_reads"]>0, "no guest input read")
    costs = [v for (v,) in struct.iter_unpack("<I",b"".join(pieces[1:1+timing_pages])) if v]
    require(costs,"missing frame timings")
    act = json.loads((output/"activity.json").read_bytes()) if panel!="off" else {}
    pcm = sha(output/"movie"/"mix.wav") if film else d["play"]["pcm_sha256"]
    stat = dict(seconds=seconds,wall_s=wall,realtime=seconds/wall,frames=frames,headless_fps=frames/wall,
                measured_guest_frames=len(costs),guest_work_us_median=median(costs),
                guest_work_us_p95=sorted(costs)[ceil(.95*len(costs))-1],late=late+s["late"],loads=loads,state=s,
                state_sha256=sha256(pieces[0]).hexdigest(),pcm_sha256=pcm,master_count=len(d["masters"]),
                video=d["video"],profile=act.get("host_profile"),ticks=d["ticks_completed"],
                populated_bytes=sum(a["populated_bytes"] for a in act.get("banks",{}).values()) or None,
                audio=d.get("play"),host_sha256=sha(exe))
    if has_event:
        stat["event"]=event
        stat["manifest"]=manifest
    if board in machine.AUX_BOARDS:
        raw=b"".join(pieces[1+timing_pages:])
        stamps=[v for (v,) in struct.iter_unpack("<I",raw)][:min(s["frame"],4096)]
        gaps=[b-a for a,b in zip(stamps,stamps[1:])]
        if gaps:
            require(min(gaps)>0,"non-monotonic guest presentation timer")
            stat.update(guest_interval_us_median=median(gaps),
                        guest_interval_us_p95=sorted(gaps)[ceil(.95*len(gaps))-1],
                        guest_interval_us_max=max(gaps),
                        guest_present_fps=1e6*len(gaps)/sum(gaps))
    if film:
        movie=output/"movie"
        pictures=sorted((movie/"frames").glob("*.ppm"))
        require(pictures and not d["video"]["dropped_frames"],"capture missing frames")
        stat["frames_sha256"]=sha256("".join(map(sha,pictures)).encode()).hexdigest()
        if panel=="paint":
            require(len(pictures)==len(list((output/"panels").glob("*.bmp"))),"panel count mismatch")
    dump(output/"summary.json",stat)
    print(output.name, s["phase"], frames, "frames,", s["speed"], "km/h,", round(seconds/wall,3),
          "x realtime,", stat["late"], "late",flush=True)
    return stat


def encode(output,fps,since=0):
    movie = output/"movie"
    with (output/"panels"/"000001.bmp").open("rb") as f:
        size=struct.unpack_from("<ii",f.read(32),18)
        require(size[0]==480 and abs(size[1])==1080, "wrong side panel size")
    graph=("[0:v]scale=1440:1080:flags=neighbor,format=rgb24[g];"
           "[1:v]format=rgb24[p];[g][p]hstack=inputs=2:shortest=1,"
           "tpad=start=1:color=black,setsar=1,format=yuv420p[v]")
    subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-n","-filter_complex_threads","2",
                   "-framerate",str(fps),"-start_number","0","-i",movie/"frames"/"frame_%04d.ppm",
                   "-framerate",str(fps),"-start_number","1","-i",output/"panels"/"%06d.bmp",
                   *(["-ss",str(since)] if since else []),"-i",movie/"mix.wav",
                   "-filter_complex",graph,"-map","[v]","-map","2:a",
                   "-c:v","libx264","-preset","veryfast","-crf","15","-threads","3",
                   "-c:a","aac","-b:a","192k","-movflags","+faststart",output/"NSFU-BH.mp4"],
                   check=True,creationflags=NO_WINDOW,timeout=300)


def benchmark(pkg,output,seconds,repeats,old=None,baseline=None):
    if baseline:
        require(sha(pkg/"drive.json")==sha(baseline/"drive.json"), "different input schedules")
    samples={}
    for i in range(repeats):
        cases=[("off",pkg,"off",None),("stats",pkg,"stats",None)]
        if old:
            cases.insert(0,("old",pkg,"off",old.resolve(strict=True)))
        if baseline:
            cases.insert(0,("baseline",baseline,"stats",None))
        for name,target,panel,exe in (reversed(cases) if i%2 else cases):
            item=run(target,output/f"{name}-{i}",seconds,panel=panel,exe=exe)
            samples.setdefault(name,[]).append(item)
    # Firmware and audio can differ between releases. Require every repeat
    # of a given version to match, including both monitor settings.
    for is_baseline in (False,True):
        runs=[s for name,group in samples.items() if (name=="baseline")==is_baseline for s in group]
        for k in ("state_sha256","pcm_sha256","frames","ticks"):
            require(len({s[k] for s in runs})<=1, f"replay changed {k}")
    metrics=("realtime","headless_fps","wall_s","frames","ticks","guest_work_us_median",
             "guest_work_us_p95","late","guest_present_fps","guest_interval_us_median",
             "guest_interval_us_p95","guest_interval_us_max")
    summary={name:{k:median(s[k] for s in group) for k in metrics if k in group[0]}
             for name,group in samples.items()}
    summary["collection_cost_pct"]=(summary["stats"]["wall_s"]/summary["off"]["wall_s"]-1)*100
    dump(output/"benchmark.json",summary)
    print(summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("package",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--seconds",type=float,default=10)
    p.add_argument("--input",choices=["gas","idle","drive","race","drift","knockout","drift-track","drag",*COURSE_DRIVES,*TOURS],default="drive")
    p.add_argument("--fps",type=int,choices=[10,15,30],default=15)
    p.add_argument("--from",dest="since",type=float,default=0,metavar="SECONDS",
                   help="begin the film that late in the run (needs a BootHush that knows --video-from-us)")
    comparison=p.add_mutually_exclusive_group()
    comparison.add_argument("--compare-exe",type=Path)
    comparison.add_argument("--baseline",type=Path,help="prior package with the same drive.json")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--film",action="store_true")
    g.add_argument("--benchmark",type=int,choices=range(2,11))
    args=p.parse_args()
    require(args.since>=0 and (args.film or not args.since),"--from needs --film")
    require(.3<=args.seconds-args.since<=(60 if args.film else 600) and not (args.film and args.seconds>240),"duration outside supported bounds")
    if args.benchmark:
        benchmark(args.package,args.output,args.seconds,args.benchmark,args.compare_exe,args.baseline)
    elif args.baseline or args.compare_exe:
        p.error("comparison requires --benchmark")
    else:
        run(args.package,args.output,args.seconds,args.input,"paint",args.film,args.fps,since=args.since)
        if args.film:
            encode(args.output,args.fps,args.since)
            from compact_video import compact
            compact(args.output/'NSFU-BH.mp4')
