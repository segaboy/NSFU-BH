"""Build two ARM programs, the mailbox firmware and an isolated Windows package."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
import workers
import music
import crew
import convert
import powertrain
import roster
import nsfu_machine as machine
import surfaces
from skyline import panorama

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def schedule(sequence):
    tick = 0
    events = []
    for value, count in sequence:
        events.append(dict(device_id="board.play_controls", pin="buttons",
                           time_ns=(100000 + tick*66667 + 22000)*1000, value=value))
        tick += count
    return dict(schema_version="boothush.input_replay.v1", events=events)


def launcher(out, shortcut, manifest, records=False):
    lock = manifest["board_id"] + ".lock.json"
    strict = " --strict-full" if machine.strict_args(manifest["board_id"]) else ""
    board = machine.board_file(out, lock).name
    images = "nsfu.images.json"
    if (out/"play.images.json").is_file():  # The menu package has another one for the player, see hub.py.
        images = "play.images.json"
        manifest = json.loads((out/images).read_bytes())
    check = ["boothush.exe", lock, *([board] if board != lock else []), images, "dashboard.json", "processors.json",
             *([manifest["media"]["path"]] if "media" in manifest else []), *[i["path"] for i in manifest["images"]]]
    cmd = ["@echo off", "setlocal EnableExtensions DisableDelayedExpansion",
           'pushd "%~dp0" || exit /b 2']
    cmd += [f'if not exist "{f}" goto error' for f in check]
    cmd += ['set "mode=--play-window --gamepad --dashboard --dashboard-labels dashboard.json --ticks 75000000000 --until-us 1800000000 --timeout-ms 3600000"',
            'if /i "%~1"=="--check" set "mode=--ticks 16000000 --until-us 300000 --timeout-ms 15000 --check-stream"',
            'echo NSFU-BH   W/S drive   A/D steer   F nitrous   Space recover   E pause   R restart',
            'echo See processors.md for the complete board inventory. F2 monitor   F11 size   PgUp/PgDn pages',
            f'".\\boothush.exe" --machine custom --board {board}{strict} --images {images} %mode%',
            'set "rc=%errorlevel%"', "popd", "exit /b %rc%", ":error",
            "echo Missing NSFU-BH data. Keep the whole package together.", "popd", "exit /b 2"]
    if records:
        # Both boards write the same file, so a player can take it along.
        keep = "--save-file" if "save" in manifest else "--battery 3do.dram_2m:0x1a0000:1024 --battery-file"
        cmd = [s.replace("--play-window ", f"--play-window {keep} Circuit.sav ") for s in cmd]
    (out/"Play-NSFU-BH.cmd").write_text("\n".join(cmd)+"\n", newline="\r\n", encoding="ascii")
    if (out/"diagnostics"/"drift.json").is_file() and "save" not in manifest:  # The menu has every event.
        drift = [s.replace("--images nsfu.images.json %mode%",
                           "--images nsfu.images.json --overlay 3do.dram_2m:0x18f000:44524654 %mode%")
                  .replace("--check-stream","--check-stream --inspect-bank 3do.dram_2m:0x187000:52")
                  for s in cmd]
        knockout = [s.replace("44524654","4c4b4f21").replace("0x187000:52","0x187000:84") for s in drift]
        (out/"Knockout-NSFU-BH.cmd").write_text("\n".join(knockout)+"\n",newline="\r\n",encoding="ascii")
        (out/"Drift-NSFU-BH.cmd").write_text("\n".join(drift)+"\n",newline="\r\n",encoding="ascii")
    location = str(out).replace("%", "%%")
    lines = ["@echo off", "setlocal EnableExtensions DisableDelayedExpansion",
             f'pushd "{location}" || exit /b 2', 'if not exist ".\\Play-NSFU-BH.cmd" exit /b 2',
             'set "flag="', 'if /i "%~1"=="--check" set "flag=--check"',
             'call ".\\Play-NSFU-BH.cmd" %flag%', 'set "rc=%errorlevel%"', "popd", "exit /b %rc%"]
    shortcut.mkdir(exist_ok=False, parents=True)
    (shortcut/"Start-NSFU-BH.cmd").write_text("\n".join(lines)+"\n", newline="\r\n",
                                             encoding="oem" if os.name=="nt" else "utf-8")


def build(args):
    version = next((n for n in range(10, 21) if getattr(args, f"v{n}", False)), None)
    if version is None:
        version = 17
        args.crew = args.ensemble = True
    board = f"idea0002-full-v{version}"
    bh = args.boothush.resolve(strict=True)
    boards = machine.board_dir(bh, board)
    contract = machine.contract(bh, board)
    lock = json.loads((boards/(board+".lock.json")).read_bytes())
    abi = contract["guest_abi"]
    if (abi != lock["guest_abi"] or abi["version"] != version
            or contract["board_lock_sha256"] != lock["lock_sha256"]
            or lock["lock_sha256"] != getattr(roster, f"V{version}_HASH")):
        raise ValueError("Use the matching BootHush v10 through v20 contract and lock")
    exe = machine.executable(bh, args.exe)
    if not exe.is_file():
        raise FileNotFoundError(exe)
    out = args.out.resolve()
    if out.is_relative_to(ROOT) and not out.is_relative_to(ROOT/"out"):
        raise ValueError("Keep the private package outside the checkout or in ignored out/")
    out.mkdir(exist_ok=False, parents=True)
    tmp = out/"diagnostics"
    tmp.mkdir()
    reuse=getattr(args,"reuse",None) or getattr(args,"demo",False)
    # Converted game data still compiles one course into the firmware.
    on_disc = version >= 20 and not args.data and not reuse
    if reuse:
        if board not in machine.PINS or (args.track,args.car,args.tune)!=(1001,"RX7",0):
            raise ValueError("--reuse and --demo require a v17 through v20 stock RX7 base")
        if reuse is True:
            import demo
            source=demo.Source()
            args.car=demo.CAR
        else:
            import converted
            source=converted.Previous(reuse,args.scenery,out.parent/"art-cache")
        source.headers(tmp,args.chassis)
        args.data=reuse
    else:
        convert.convert(tmp/"course.h",args.data,args.track,args.car,disc=on_disc)
    shifts = None
    defines = ["-D"+k.upper()+"="+str(abi[k]) for k in (
        "ps1_gpu_base","arm60_timer_us","arm60_play_controls","arm60_frame_publish",
        "arm60_genesis_ram_base","st018_dram_base")]
    if args.data:
        meta = (json.loads((tmp/"powertrain.json").read_bytes()) if reuse else
                powertrain.bake(args.data, tmp/"car.h", car=args.car, tune=args.tune))
        shifts = meta["shifts"]
        dump(tmp/"powertrain.json",meta)
    def tool(cmd):
        subprocess.run(cmd, cwd=tmp, timeout=60, check=True, creationflags=NO_WINDOW)
    search = os.environ.get("BOOTHUSH_ARM_LLVM_BIN") or os.environ["PATH"]
    clang, linker = (shutil.which(f, path=search) for f in ("clang","ld.lld"))
    if not clang or not linker:
        raise FileNotFoundError("Set BOOTHUSH_ARM_LLVM_BIN to LLVM-MinGW's bin directory")
    manifest = dict(schema_version="boothush.guest_images.v1", board_id=board,
                    board_lock_sha256=lock["lock_sha256"], images=[])
    if on_disc:
        import disc
        raw = disc.build(disc.fixtures())
        (out/"courses.disc").write_bytes(raw)
        manifest["media"] = dict(path="courses.disc", sha256=sha256(raw).hexdigest())
        defines.append("-DNSFU_DISC")
    if version >= 19:
        import cart19
        defines.extend(machine.aux_flags(abi))
        cart19.add_images(out, manifest)
    if not args.v10:
        defines += ["-DPVR2_BASE="+str(abi["pvr2_base"]),"-DNATIVE_480"]
    if version >= 15 and args.data:
        import visuals
        defines.extend(visuals.flags(abi))
        sources=source.images(tmp) if reuse else visuals.images(
            args.data,args.track,args.car,out.parent/"art-cache",tmp,ta=version>=16,vdp2=version>=17)
        for name,raw in sources:
            (out/name).write_bytes(raw)
            manifest["images"].append(visuals.image(name,raw))
        if version>=16:
            import grid
            defines.append("-DNSFU_PACK")
            if reuse:
                source.field(out,tmp,manifest)
            else:
                grid.install(args.data,out,tmp,manifest)
            dump(tmp/"metro.json",dict(schema=1,racers=4,traffic=3,scene=6,words=164))
            model = json.loads((tmp/"art.json").read_bytes())["assets"]["mesh-"+args.car]
            print(f"Live TA {args.car}: {model['vertices']} positions, {model['faces']} triangles")
    elif not args.v10:
        (out/"night.rgb565").write_bytes(panorama())
        dump(tmp/"asphalt.json",surfaces.bake(args.data,args.track,out/"asphalt.bin"))
        for target,offset,name in [("dreamcast.vram_8m",0,"night.rgb565"),
                                   ("ps1.vram_1m",640*2,"asphalt.bin")]:
            if name == "asphalt.bin":
                # One contiguous preload. First 640 columns are cleared by GP0.
                tile = (out/name).read_bytes()
                rows = [tile[i:i+128].ljust(2048,b"\0") for i in range(0,8192,128)]
                name = "surface.vram"
                (out/name).write_bytes(b"".join(rows))
            manifest["images"].append(dict(target_id=target,offset=offset,path=name,data_only=True,
                sha256=sha256((out/name).read_bytes()).hexdigest()))
    # Reciprocal indices measure eighths of a metre. All perspective is evaluated on the board.
    inv = ",".join(str(65536//max(i,1)) for i in range(2048))
    (tmp/"inverse.h").write_text("static const int inverse[2048]={"+inv+"};\n", encoding="ascii")
    if args.records:
        if version<13 or not args.data:
            raise ValueError("--records requires v13 or later with game data")
        defines.append("-DNSFU_RECORDS=1")
        dump(tmp/"records.json",dict(offset=0x1a0000,size=1024,bank="3do.dram_2m"))
    if args.hold in ("view","throttle"):
        defines += ["-DHOLD_"+args.hold.upper()]
    if version>=12:
        defines += ["-DNSFU_TWINS=1","-DNSFU_GTE=1"]
    if version>=14:
        defines += ["-DNSFU_MIRROR=1"]+["-D"+key.upper()+"="+str(abi[key]) for key in
                    ("sega32x_fb0_base","sega32x_fb1_base","sega32x_vdp_base")]
    if version>=13:
        if not args.crew:
            raise ValueError("v13 and later require --crew for Jaguar control")
        defines += ["-DNSFU_VECTOR=1"]
    if args.crew:
        defines += ["-DNSFU_CREW=1"]
    for name, cpu, bank, sp, budget in [
            ("race","3do.cpu_arm60","3do.dram_2m",0x1ffff0,0x180000),
            # The street program needs 600 bytes of stack, and the one for the look back 632. This leaves them 736. The last
            # 32 bytes belong to src/swap.c.
            ("streets","snes.addon_st018","snes.st018_ram_16k",0x3fe0,0x3d00 if version>=16 and args.data else 0x3000)]:
        filename = name+".arm"
        options = ["-include", "car.h"] if args.data and name=="race" else []
        if name == "race":
            options.extend(machine.raster_flags(abi))
        tool([clang,"--target=arm-none-eabi","-march=armv4","-marm","-Oz" if name=="streets" and args.data and version>=16 else "-O2","-std=c11",
              "-fomit-frame-pointer","-ffreestanding","-fno-builtin","-fno-unwind-tables",
              "-Wall","-Wextra","-Werror","-I",tmp,*defines,*options,"-c",SRC/(name+".c"),"-o",name+".o"])
        tool([linker,"-m","armelf","-T",SRC/"guest.ld","--defsym=budget="+str(budget),
              "--oformat=binary","-Map="+name+".map","-o",out/filename,name+".o"])
        image = (out/filename).read_bytes()
        if not 0 < len(image) <= budget:
            raise ValueError("invalid firmware size for "+name)
        manifest["images"].append(dict(cpu_id=cpu, target_id=bank, path=filename,
            sha256=sha256(image).hexdigest(), entry_pc=0, init_sp=sp))
    if args.ensemble:
        args.music = True
        manifest["_ensemble"]=True
    workers.add_workers(out,manifest,contract,hold=None if args.hold in ("view","throttle") else args.hold,
                        shifts=shifts, audio=args.music, **({"gte":True} if version>=12 else {}), **({"crew":True} if args.crew else {}))
    if not args.v10 and not args.short_wait:
        periods = {"3do.cpu_arm60":512, "snes.addon_st018":1024,"dreamcast.aica_arm7":512,
                   "saturn.cpu_sh2_slave":512, "sega32x.cpu_sh2_slave":512,
                   "saturn.cpu_sh2_master":1024, "sega32x.cpu_sh2_master":1024,
                   "ps1.cpu_r3000a":2048, "n64.cpu_vr4300":4096}
        if version >= 19:
            periods.update({"saturn.cpu_sh2_slave":2048, "sega32x.cpu_sh2_slave":2048,
                            "dreamcast.aica_arm7":1024})
        for image in manifest["images"]:
            if image.get("cpu_id") in periods:
                image["standby_cycles"]=periods[image["cpu_id"]]
            if "sh4_entry" in image:
                image["standby_cycles"]=4096
    if not args.v10 and not args.no_poll_wait:
        poll_hz = 40000
        if version >= 19:
            poll_hz = max(500, min(40000, int(os.environ.get("NSFU_POLL_HZ", "4000"))))
        clocks = {row["instance_id"]:row["clock_hz"] for row in lock["instances"] if "clock_hz" in row}
        sampled = {j.cpu for j in (*workers.JOBS,*crew.JOBS)
                   if j.name in ("rpm","boost","shake","rival","lights","skid","tires","impact","flame",
                                 "slip","damage","street","wake","backup","rescue","marker","heat")}
        if version >= 19:
            sampled.update({"jaguar.cpu_m68000", "saturn.cpu_m68ec000",
                            "segacd.cpu_m68000_sub", "neogeo.cpu_m68000"})
        for image in manifest["images"]:
            cpu = image.get("cpu_id")
            if cpu in sampled:
                image["poll_wait_cycles"]=max(1,min(4096,clocks[cpu]//poll_hz))
    if "_ensemble" in manifest:
        raise ValueError("music.py lacks ensemble support")
    labels = workers.dashboard(twins=version>=12,crew=args.crew,vector=version>=13)
    if args.music:
        labels.update(music.dashboard())
    labels["3do.cpu_arm60"] = dict(system="3DO",name="ARM60",role="Race + HUD",monitor="3do.dram_2m:0x180000:4")
    labels["snes.addon_st018"] = dict(system="SNES",name="ST018",role="City + road",
        monitor="3do.dram_2m:0x18000c:4",request="3do.dram_2m:0x180008:4",
        reply="3do.dram_2m:0x18000c:4",depends="ARM60")
    if version>=16 and args.data:
        labels["3do.cpu_arm60"]["role"]="Race + camera"
        labels["snes.addon_st018"]["role"]="City + cars"
        labels["n64.rsp"]["role"]="Beam + approach"
        labels["jaguar.tom_gpu"]["role"]="Sight + traffic"
    labels["ps1.vram_1m"] = dict(system="PS1",name="VRAM")
    labels["3do.dram_2m"] = dict(system="3DO",name="Race RAM")
    labels["snes.st018_ram_16k"] = dict(system="SNES",name="City RAM")
    if version>=14:
        for i in (0,1):
            labels[f"sega32x.fb_dram_{i}_128k"]=dict(system="32X", name=f"Mirror {i}",priority=5-i)
    if version >= 15 and args.data:
        labels["saturn.vdp1_vram_512k"]=dict(system="Saturn",name="VDP1 VRAM",priority=6)
        labels["saturn.work_ram_low_1m"]=dict(system="Saturn",name="City mesh",priority=5)
    if version>=17 and args.data:
        labels["saturn.vdp2_vram_512k"]=dict(system="Saturn",name="Skyline",priority=6)
    labels["dreamcast.vram_8m"]=dict(system="DC",name="PVR2 VRAM")
    for priority, cpu, bank in [
        (9,"3do.cpu_arm60","3do.dram_2m"),
        (8,"snes.addon_st018","ps1.vram_1m"),
        (7,"genesis.cpu_m68000","dreamcast.vram_8m"),
    ]:
        labels[cpu]["priority"]=priority
        labels[bank]["priority"]=priority
    for entry in labels.values():
        if "system" in entry:
            entry["system"]={"Atari 5200":"A5200","Atari 7800":"A7800","ColecoVision":"Coleco",
                             "Master Sys.":"SMS","NGP Color":"NGPC"}.get(entry["system"],entry["system"])
    if args.basic:
        for v in labels.values():
            for k in ("request","reply","depends"):
                v.pop(k,None)
    else:
        labels["$panel"] = dict(details=True,borderless=True,title="NSFU-BH   /   W S drive   A D steer   F boost   E pause   R restart",
             simulation="3do.dram_2m:0x180000:4",phase="3do.dram_2m:0x180004:1",
             phase_names=["Menu","Countdown","Racing","Paused","Victory","Defeat","Fault"])
    dump(out/"dashboard.json",labels)
    start = [(512,1)] if on_disc else []
    if version>=16 and args.data:
        # The demonstration launches, boosts, taps the brake into a right
        # bend and countersteers under power before the next boost.
        dump(out/"drive.json",schedule([(1,76),(129,18),(10,4),(0,2),(5,2),(1,8),(129,21),
                                        (1,24),(2,9),(1,100)]))
    else:
        dump(out/"drive.json",schedule([*start,(1,76),(129,21),(5,4),(9,3),(1,27),(2,9),(1,100)]))
    if version>=19 and args.data:
        dump(tmp/"drift.json",dict(event="Drift Attack",duration_ticks=3600,rate_hz=60,
             status_offset=0x187000,fields="active selected ticks score chain multiplier best_chain grace banked lost medal personal new_record".split()))
        dump(tmp/"events.json",dict(version=1,status_offset=0x187000,
             modes=["Circuit","Drift Attack","Lap Knockout","Drift","Drag"],
             fields="active selected ticks score chain multiplier best_chain grace banked lost medal personal new_record mode queued survivors last_out skyline_out eclipse_out supra_out player_out focus civic eclipse zones drag_rpm grade shifts perfect temperature critical retirement top_kmh lane changes launch_grade cleared drag_best winner_ticks quality".split()))
        dump(out/"knockout.json",schedule([(64,2),(0,2),(512,2),(0,2),(512,2),(0,2),(256,1),(1,6000)]))
    dump(out/"gas.json",schedule([*start,(1,1800)]))
    dump(out/"idle.json",schedule([*start,(0,1800)]))
    finish(bh, exe, out, manifest, args.records, args.shortcut, not getattr(args,"skip_drives",False))


def finish(bh, exe, out, manifest, records, shortcut=None, drives=True):
    board = manifest["board_id"]
    inventory = None
    if board in machine.PINS:
        inventory = machine.stage(bh, exe, out, manifest)
    else:
        dump(out/"nsfu.images.json", manifest)
        shutil.copy2(exe, out/machine.CLI)
        shutil.copy2(machine.board_dir(bh, board)/(board+".lock.json"), out/(board+".lock.json"))
    report = roster.write(machine.board_dir(bh, board), out, board=inventory)
    print(report["counts"])
    documents(bh, out)
    if os.name == "nt":
        launcher(out, shortcut or out.with_name(out.name+"-shortcut"), manifest, records)
    if drives and (out/"diagnostics"/"drift.json").is_file():
        # The test driver plays a minute of a Club race and of Drift Attack on this very build.
        import line
        with tempfile.TemporaryDirectory(dir=out.parent) as scratch, ThreadPoolExecutor(2) as pool:
            jobs = {name: pool.submit(line.record, out, bh, Path(scratch)/name, seconds, start=start)
                    for name, (start, seconds) in line.DRIVES.items()}
            for name, job in jobs.items():
                presses, state = job.result()
                dump(out/(name+".json"), line.replay(presses))
                print(f"Recorded {name}: place {state['place']}, {state['hits']} hits,",
                      state["event"]["score"], "drift points")
    checksums(out)
    print(out/("Play-NSFU-BH.cmd" if os.name == "nt" else machine.CLI))


def documents(bh, out):
    for name in ["NOTICE","LICENSE","README.md"]:
        if (ROOT/name).is_file():
            shutil.copyfile(ROOT/name,out/name)
    (out/"docs").mkdir(exist_ok=True)
    for document in (ROOT/"docs").glob("*.md"):
        shutil.copyfile(document,out/"docs"/document.name)
    (out/"docs"/"images").mkdir(exist_ok=True)
    for picture in (ROOT/"docs"/"images").iterdir():
        shutil.copyfile(picture,out/"docs"/"images"/picture.name)
    example = out/"examples"/"embedded"
    example.mkdir(parents=True, exist_ok=True)
    for name in ("README.md", "CMakeLists.txt", "main.c", "verify.py"):
        shutil.copyfile(ROOT/"examples"/"embedded"/name, example/name)
    for name in ("moira","agnes","mame-i286"):
        license_file = bh/"third_party"/name/"LICENSE"
        if name != "agnes" or license_file.is_file():
            shutil.copyfile(license_file, out/(name+"-LICENSE.txt"))


def checksums(out):
    dump(out/"checksums.json", {p.name:sha256(p.read_bytes()).hexdigest()
         for p in sorted(out.iterdir()) if p.is_file() and p.name not in ("checksums.json", "Circuit.sav")})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", action="store_true")
    mode.add_argument("--data", type=Path)
    mode.add_argument("--reuse", type=Path, help="trusted previous 0.7 package and local converted cache")
    mode.add_argument("--demo", action="store_true", help="a made-up city, car and field in the four-car renderer")
    p.add_argument("--chassis", type=Path,
                   help="game data to read the car's weight, tyres and brakes from, with --reuse")
    p.add_argument("--scenery", type=Path, help="game data to convert the streets from again, with --reuse")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--boothush",type=Path,default=machine.default_root())
    p.add_argument("--exe",type=Path)
    p.add_argument("--tune",type=int,choices=range(4),default=0)
    p.add_argument("--shortcut",type=Path)
    p.add_argument("--skip-drives",action="store_true",
                   help="do not record race.json and drift.json, for a quick test build")
    p.add_argument("--hold",choices=["throttle","view",*workers.HOLD,*music.HOLD,*crew.HOLD,*workers.EXTRA_HOLD,*workers.VECTOR_HOLD,"beam","skyline_cut"])
    p.add_argument("--short-wait",action="store_true",help="use default 64-cycle processor standby")
    p.add_argument("--no-poll-wait",action="store_true")
    p.add_argument("--ensemble",action="store_true")
    p.add_argument("--music",action="store_true")
    p.add_argument("--crew",action="store_true")
    versions=p.add_mutually_exclusive_group()
    versions.add_argument("--v11",action="store_true",help="historical default board")
    versions.add_argument("--v16",action="store_true")
    versions.add_argument("--v17",action="store_true")
    versions.add_argument("--v18",action="store_true",help="full raster board, requires --crew")
    versions.add_argument("--v19",action="store_true",help="full auxiliary board, requires --crew")
    versions.add_argument("--v20",action="store_true",help="full board with the media drive, requires --crew")
    versions.add_argument("--v15",action="store_true")
    versions.add_argument("--v14",action="store_true")
    versions.add_argument("--v13",action="store_true")
    versions.add_argument("--v12",action="store_true")
    versions.add_argument("--v10",action="store_true",help="legacy 320x240 PS1-only output")
    p.add_argument("--track",type=int,choices=convert.TRACKS,default=1001)
    p.add_argument("--car",choices=convert.CARS,default="RX7")
    p.add_argument("--records",action="store_true",help="enable the eight-circuit challenge and local battery save")
    p.add_argument("--basic",action="store_true",help="development build without wide-format instrumentation")
    options = p.parse_args()
    if (options.chassis or options.scenery) and not options.reuse:
        p.error("--chassis and --scenery belong to --reuse, --data already reads them")
    build(options)
