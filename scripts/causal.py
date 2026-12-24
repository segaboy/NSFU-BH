"""Replay one race segment, then rebuild with one processor result held at a time.

Use a fresh private output directory, even for synthetic data. Do not publish
these files. All simulation, command dispatch, drawing and synthesis run in
the guest. This script observes completed runs and never feeds replies.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys

if __package__:
    from . import nsfu_machine as machine
    from .roster import ARM, BRIDGE, GTE, ST, digest, require
else:
    import nsfu_machine as machine
    from roster import ARM, BRIDGE, GTE, ST, digest, require


BUILD = Path(__file__).with_name("build.py").resolve()
FIELDS = """tick phase request reply keys distance lateral speed_kmh gear rpm boost shake
            rival lights skid hits opponent_distance place elapsed_ticks checkpoint lap
            wrong_way late_frames fault frame render_us max_us sim_us boosting steer
            segment countdown""".split()
JOBS = {
    "gear": "nes.cpu_2a03", "rpm": "colecovision.cpu_z80a",
    "boost": "atari5200.cpu_6502c", "shake": "atari7800.cpu_6502c",
    "rival": "sms.cpu_z80a", "lights": "gameboy.cpu_lr35902", "skid": "gamegear.cpu_z80a",
    "engine": "genesis.cpu_z80a", "tires": "ngpc.cpu_z80a", "impact": "neogeo.cpu_z80a",
    "flame": "gbc.cpu_cgb", "warning": "n64.cpu_vr4300", "turn": "ps1.cpu_r3000a",
    "gate": "saturn.cpu_sh2_master", "shift": "sega32x.cpu_sh2_master", "slip": "snes.cpu_5a22",
}
CORE = {"throttle": ARM, "view": ST, "bridge": BRIDGE, **JOBS}
MUSIC = {"pulse": "dreamcast.aica_arm7", "chords": "saturn.cpu_m68ec000", "lead": "snes.cpu_spc700"}
CREW = {
    "damage": "lynx.mikey_cpu", "pace": "jaguar.cpu_m68000", "lane": "neogeo.cpu_m68000",
    "street": "pce.cpu_huc6280", "launch": "intellivision.cpu_cp1610", "wake": "snes.addon_superfx",
    "backup": "odyssey2.cpu_8048", "rescue": "wsc.cpu_v30mz", "marker": "ngpc.cpu_tlcs900h",
    "danger": "segacd.cpu_m68000_sub", "wind": "atari2600.cpu_6507", "delta": "dreamcast.cpu_sh4",
    "heat": "snes.addon_sa1",
}
ADDED = {"gate_pulse": "saturn.cpu_sh2_slave", "urgency": "sega32x.cpu_sh2_slave", "gte": GTE}
LOCAL = {"closing": "n64.rsp", "avoidance": "jaguar.tom_gpu"}
PACKED = {"turn": ("gte", 4), "gate": ("gate_pulse", 3), "shift": ("urgency", 3)}
LOCAL_PACKED = {"warning": ("closing", 3), "pace": ("avoidance", 3)}
CHIPS = {**CORE, **MUSIC, **CREW, **ADDED, **LOCAL}
# Alternate interventions for the same two chips. Never count them twice.
ROAD = {"beam": "closing", "skyline_cut": "avoidance"}
TARGETS = CHIPS | {role: LOCAL[previous] for role, previous in ROAD.items()}
ROAD_PORTS = {"warning": "beam", "pace": "skyline_cut"}
ROAD_ROUTES = {
    "beam": ("two upcoming grades", "headlight reach", "different headlight illumination"),
    "skyline_cut": ("two upcoming bends", "distant building budget", "different city visibility"),
}
AUDIO = {"engine": "genesis.psg_sn76489", "tires": "ngpc.t6w28_psg", "impact": "neogeo.fm_ym2610",
         "pulse": "dreamcast.aica_dsp", "chords": "saturn.scsp_fh1", "lead": "snes.dsp_sdsp"}
PREDICT = {
    "throttle": "less travel and altered scene", "view": "different scene at the same position",
    "bridge": "changed engine command and sound", "gear": "changed tachometer and motor sound",
    "rpm": "changed tachometer and motor sound", "boost": "changed reserve and travel",
    "shake": "altered impact view", "rival": "less opponent progress",
    "lights": "different brake lights", "skid": "different tire sound",
    "engine": "different motor sound", "tires": "different tire sound", "impact": "different impact sound",
    "flame": "different exhaust flame", "warning": "different traffic warning",
    "turn": "different corner response", "gate": "different gate proximity",
    "shift": "different shift indicator", "slip": "different travel with drafting",
    "pulse": "loss of AICA bass", "chords": "loss of SCSP chords", "lead": "loss of BRR lead and drums",
    "damage": "different damage reading", "pace": "different traffic position",
    "lane": "different rival lane", "street": "different street lighting",
    "launch": "different start lights", "wake": "different speed streaks",
    "backup": "different reversing lamp", "rescue": "different recovery flash",
    "marker": "different gate number", "danger": "different braking advisory",
    "wind": "different rain tilt", "delta": "different gap indicator", "heat": "different brake heat",
    "gate_pulse": "different split light", "urgency": "different rev warning",
    "gte": "different corner lighting",
    "closing": "different approach warning", "avoidance": "different avoidance response",
}
# Each pair names the live sensor and its consumer. The batch request is
# posted after sampling, so a response is used before the next simulation step.
ROUTES = {
    "throttle": ("control pins and race state", "drivetrain, race rules and HUD"),
    "view": ("camera, vehicle positions and road sectors", "PS1 GP0 stream and ARM60 frame fence"),
    "bridge": ("tagged ARM60 request and worker replies", "worker mailboxes and engine command"),
    "gear": ("absolute speed in 6 km/h steps", "ARM60 gearing and next rev target"),
    "rpm": ("vehicle gearing, speed and throttle", "tachometer, motor voice and music arrangement"),
    "boost": ("nitrous button", "ARM60 acceleration and tank gauge"),
    "shake": ("previous impact", "ST018 camera offset"),
    "rival": ("whether the player is leading", "opponent speed integrator"),
    "lights": ("braking", "rear lamp glow"),
    "skid": ("wheel speed, steering and braking", "tire voice command"),
    "engine": ("RPM reply", "Genesis PSG"),
    "tires": ("skid reply", "T6W28"),
    "impact": ("shake reply", "YM2610"),
    "flame": ("throttle, nitrous and reserve", "tailpipe glow"),
    "warning": ("traffic gap in 2 m steps", "distance indicator"),
    "turn": ("absolute road bend 24 m ahead", "rival speed and bend indicator"),
    "gate": ("split gap in 4 m steps", "gate countdown"),
    "shift": ("previous tachometer sample", "shift lamps"),
    "slip": ("opponent lead in metres", "acceleration integrator"),
    "pulse": ("score position and rev-dependent arrangement", "AICA bass"),
    "chords": ("score position and rev-dependent arrangement", "SCSP chords"),
    "lead": ("score position and rev-dependent arrangement", "S-DSP lead and drums"),
    "damage": ("previous impact", "damage gauge"),
    "pace": ("absolute road bend 24 m ahead", "traffic speed integrator"),
    "lane": ("place, lap and split index", "rival lateral target"),
    "street": ("route progress", "roadside lamp intensity"),
    "launch": ("remaining countdown", "starting lights"),
    "wake": ("absolute speed in 24 km/h steps", "speed streaks"),
    "backup": ("negative speed and brake button", "reverse lamps"),
    "rescue": ("recovery button edge", "recovery wash"),
    "marker": ("current split index", "target split readout"),
    "danger": ("speed and bend bands", "braking advice"),
    "wind": ("free-running shift register sampled on acknowledgment", "rain direction"),
    "delta": ("opponent lead in metres", "draft proximity lamps"),
    "heat": ("brake applied above speed threshold", "temperature bar"),
    "gate_pulse": ("Saturn master split sample", "split pulse line"),
    "urgency": ("32X master tachometer sample", "rising rev warning"),
    "gte": ("R3000A bend sample and red multiplier", "RGB2 corner light via MFC2"),
    "closing": ("traffic gap and preceding gap", "approach flash"),
    "avoidance": ("Jaguar 68000 bend sample", "traffic lane position and collision test"),
}
# Let the rival lead, accelerate in its slipstream, drain the nitrous tank,
# upshift and pull ahead. Turn sharply into the wall, brake and release.
EVENTS = [(3470, 1), (3870, 129), (6360, 1), (12320, 9), (13780, 10), (14520, 1)]
STOP_US = 15_220_000


def save(file, obj):
    with file.open("x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def read(file):
    return json.loads(file.read_bytes())


def replay(file, idle, crew=False):
    sequence = EVENTS
    if crew:
        # Briefly show the reverse lamp before accelerating, and recover
        # after the collision. Restart the idle race to perturb start lights.
        sequence = [(2820, 2), (3180, 1), *EVENTS[1:], (14790, 512), (14900, 1)]
    if idle:
        sequence = [(560, 64), (710, 0), (950, 256), (1100, 0)] if crew else [(t, 0) for t, _ in sequence]
    events = [dict(time_ns=ms * 1_000_000, device_id="board.play_controls", pin="buttons",
                   value=mask) for ms, mask in sequence if ms * 1000 < STOP_US]
    save(file, dict(schema_version="boothush.input_replay.v1", events=events))


def command(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=360,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode:
        raise RuntimeError((p.stdout + p.stderr)[-1600:].decode("utf-8", errors="replace"))


def build(out, name, opts):
    pkg = out / name
    args = [sys.executable, "-B", BUILD, "--out", pkg]
    if opts.boothush:
        args.extend(["--boothush", opts.boothush.resolve()])
    # Preserve the original experiment's v11 default for historical captures.
    args.append(next((f"--v{n}" for n in range(10, 21) if getattr(opts, f"v{n}", False)), "--v11"))
    for flag in ("ensemble", "music", "crew", "records"):
        if getattr(opts, flag, False):
            args.append("--" + flag)
    args.extend(["--data", opts.data.resolve()] if opts.data else ["--fixture"])
    if name != "base":
        args.extend(["--hold", name, "--exe", out / "base" / machine.CLI])
    elif getattr(opts,"exe",None):
        args.extend(["--exe", opts.exe.resolve(strict=True)])
    if opts.basic:
        args.append("--basic")
    # This experiment plays its own schedule. The test driver could not record the
    # package's drives with a held ARM60 anyway, because its race program differs.
    args.append("--skip-drives")
    command(args, BUILD.parents[1])
    return pkg


def run(out, pkg, name):
    inp = out / ("idle.json" if name == "idle" else "attack.json")
    evidence = out / ("run-" + name)
    board = read(pkg / "processors.json")["board_id"]
    probes = []
    state_size = 656 if (pkg / "diagnostics" / "metro.json").is_file() else 288
    version = int(board.removeprefix("idea0002-full-v"))
    if version >= 12:
        for bank in ("saturn.work_ram_high_1m", "sega32x.sdram_256k"):
            probes.extend(["--inspect-bank", bank + ":0x1ff00:3"])
        probes.extend(["--inspect-bank", "ps1.main_ram_2m:0x70:20"])
    if version >= 13:
        for bank in ("n64.rsp_dmem_4k", "jaguar.tom_local_ram_4k"):
            probes.extend(["--inspect-bank", bank + ":0xf00:4"])
    command([pkg / machine.CLI, "--machine", "custom", "--board", machine.board_file(pkg, board + ".lock.json"),
             *machine.strict_args(board), "--images", "nsfu.images.json", "--input", inp, "--ticks", "1600000000",
             "--until-us", str(STOP_US), "--timeout-ms", "330000",
             "--coalesce-polls", "--evidence", evidence, "--video-fps", "8", "--extended-audio",
             "--inspect-bank", f"3do.dram_2m:0x180000:{state_size}", "--inspect-bank", "genesis.work_ram_64k:0x700:773",
             "--inspect-bank", "3do.dram_2m:0x186000:1024", *probes],
            pkg)


def decode(events, cpu):
    """Return completed request/response pairs, rejecting stale or missing tags."""
    result = []
    for cmd, reply in zip(events[::2], events[1::2], strict=True):
        req, rsp = cmd["value"], reply["value"]
        expected = 64 if len(result) % 2 == 0 else 128
        require(cmd["master"] == BRIDGE and reply["master"] == cpu and
                req & 192 == rsp & 192 == expected and cmd["time_ns"] <= reply["time_ns"],
                f"bad transaction {len(result)} for {cpu}")
        result.append((req & 63, rsp & 63, cmd["id"], reply["id"], reply["time_ns"] - cmd["time_ns"]))
    require(result, f"no work returned by {cpu}")
    return result


def decode_road(events, cpu, role, box, expected, held=False):
    """Validate each geometry pair and return the ordinary traffic pairs separately."""
    require(events and len(events) % 4 == 0, "unpaired road and traffic transactions")
    traffic, geometry = [], []
    for i in range(0, len(events), 4):
        cmd, reply, drive, ack = events[i:i+4]
        x, y = cmd["value"], reply["value"]
        require(cmd["master"] == BRIDGE and reply["master"] == cpu and x & 192 == y & 192 == 192
                and cmd["time_ns"] <= reply["time_ns"] <= drive["time_ns"],
                f"invalid geometry transaction for {cpu}")
        a, b = x & 7, (x >> 3) & 7
        value = 7 - abs(a-b) if role == "beam" else min(7, ((a+b)**2 + 8) >> 4)
        require((y >> 3) & 7 == (0 if held else value), f"wrong geometry result for {role}")
        geometry.append((x & 63, (y >> 3) & 7, cmd["id"], reply["id"],
                         reply["time_ns"] - cmd["time_ns"]))
        traffic.extend((drive, ack))
    offset = 0x90 if role == "beam" else 0x91
    require(box[offset] == x and box[offset+2] == y and geometry[-1][1] == expected,
            f"uncommitted road reply for {role}")
    return decode(traffic, cpu), geometry


def mirror_counters(manifest):
    """Check the optional v14 display layer independently of processor work."""
    vdp = manifest["devices"]["sega32x.vdp_315_5781"]
    frames = vdp["frames"]
    per_bank = (128 + 1) * 28   # A line pointer followed by 128 color words
    require(0 < frames <= manifest["video"]["published_frames"] and vdp["fs"] == frames % 2
            and vdp["swaps"] == frames and vdp["register_writes"] >= frames
            and vdp["line_reads"] == 28 * frames and vdp["pixels_read"] == 128 * 28 * frames
            and vdp["bank0_reads"] == per_bank * (frames // 2)
            and vdp["bank1_reads"] == per_bank * ((frames + 1) // 2)
            and 0 < vdp["visible_pixels"] <= vdp["pixels_read"]
            and vdp["output_pixels"] == 4 * vdp["visible_pixels"],
            "missing, unflipped or incomplete 32X rear view")
    return vdp


def sprite_counters(manifest):
    """Require both the command/texture fetches and visible VDP1 output."""
    vdp = manifest["devices"]["saturn.vdp1"]
    vram, low = "saturn.vdp1_vram_512k", "saturn.work_ram_low_1m"
    images, banks = manifest["guest_image_hashes"], manifest["memory_banks"]
    require(vram in images and low in images and banks[vram]["reads"] and banks[low]["reads"],
            "missing or unread Saturn guest data")
    require(0 < vdp["swaps"] <= vdp["starts"] and vdp["swaps"] <= vdp["frames"]
            and vdp["frames"] <= manifest["video"]["published_frames"]
            and 0 < vdp["sprites"] < vdp["commands"] and vdp["command_reads"] == 16 * vdp["commands"]
            and vdp["texture_reads"] and vdp["pixels_written"]
            and 0 < vdp["visible_pixels"] <= 512 * 256 * vdp["frames"],
            "missing or incomplete Saturn VDP1 sprite output")
    return vdp


def segment_hashes(manifest):
    """A bank can contain multiple programs or data images, each with its own digest."""
    rows = manifest["guest_image_segments"]
    segments = {(s["target_id"], s["offset"]): s["sha256"] for s in rows}
    require(len(segments) == len(rows), "duplicate boot segment")
    return segments


def data_digests(segments, program_banks):
    # Retain the original key for each single-image bank. Include the offset
    # for each image in a split bank so neither image can mask a changed peer.
    by_bank = defaultdict(dict)
    for (bank, offset), digest in sorted(segments.items()):
        if bank not in program_banks:
            by_bank[bank][offset] = digest
    return {bank if len(rows) == 1 else f"{bank}@0x{offset:x}": digest
            for bank, rows in by_bank.items() for offset, digest in rows.items()}


def ta_counters(manifest, pkg):
    """Validate both Dreamcast VRAM preloads and the rendered PVR2 layer."""
    pvr = manifest["devices"]["dreamcast.pvr2_clx2"]
    segments = segment_hashes(manifest)
    images = [(0, "night.rgb565"), (0x100000, "mesh.pvr")]
    if (pkg/"fleet.pvr").is_file():
        images.append((0x380000,"fleet.pvr"))
        require(pvr["ta_headers"]>pvr["ta_renders"] and
                pvr["ta_dma_words"]==8*(pvr["ta_vertices"]+pvr["ta_headers"]), "missing field lists")
    for offset,name in images:
        require(segments.get(("dreamcast.vram_8m", offset)) == sha256((pkg / name).read_bytes()).hexdigest(),
                f"stale or absent {name} at 0x{offset:x}")
    for key in ("ta_renders", "ta_vertices", "ta_triangles", "ta_tiles", "ta_pixels",
                "ta_texture_reads", "ta_writes", "ta_visible_pixels", "ta_dma_words"):
        require(pvr.get(key, 0) > 0, f"missing PowerVR2 work in {key}")
    # The guest can submit entire lists by DMA, leaving the CPU FIFO idle.
    require(pvr.get("ta_fifo_words", -1) >= 0, "missing PowerVR2 FIFO accounting")
    return pvr


def observe(out, name):
    pkg = out / ("base" if name in ("repeat", "idle") else name)
    evidence = out / ("run-" + name)
    manifest = read(evidence / "run_manifest.json")
    roster = read(pkg / "processors.json")
    chips = {p["instance_id"]: p for p in roster["processors"] if p["program"]}
    executing = {k for k, m in manifest["masters"].items() if m["instructions"] > 0}
    require(executing == chips.keys(), f"{name}: packaged and executing IDs differ")
    require(set(CORE.values()) <= executing, f"{name}: missing required guest")
    require(manifest["status"] == "guest_time_limit" and manifest["requested_stop_us"] == STOP_US
            and not manifest["trace"]["dropped"] and not manifest["video"]["dropped_frames"]
            and not manifest["input_accounting"]["pending"] and manifest["audio"]["mix"]["samples"]
            and manifest["lock_sha256"] == roster["board_lock_sha256"],
            f"{name}: incomplete capture or mismatched board")
    # A pair of SH-2s boots at distinct offsets in the same physical bank.
    # The bank-level digest alone identifies only the last loaded segment.
    segments = segment_hashes(manifest)
    config = read(pkg / "nsfu.images.json")
    offsets = {s["path"]: s.get("offset", 0) for s in config["images"]}
    # Retain mixer gains, sleep periods, start PCs, offsets and routing in
    # the workload identity. Only the selected firmware digest may change.
    for segment in config["images"]:
        require(segments.get((segment["target_id"], segment.get("offset", 0))) == segment.pop("sha256"),
                f"{name}: loaded segment differs from boot configuration")
    require(len(config["images"]) == len(segments), f"{name}: boot segment count changed")
    for cpu, row in chips.items():
        program = row["program"]
        offset = offsets[program["path"]]
        require(segments.get((program["target_id"], offset)) == program["sha256"]
                and program.get("offset", offset) == offset,
                f"{name}: stale program for {cpu}")
    data = data_digests(segments, {r["program"]["target_id"] for r in chips.values()})
    state_raw, box_raw, *extra = [bytes.fromhex(i["bytes"]) for i in manifest["inspections"]]
    state = dict(zip(FIELDS, struct.unpack_from("<32i", state_raw), strict=True))
    crew = CREW["damage"] in chips
    reset_control = crew and name == "idle"
    if len(state_raw) >= 216:
        state["traffic"] = struct.unpack_from("<i", state_raw, 152)[0]
        state.update(zip(tuple(JOBS)[10:], struct.unpack_from("<6i", state_raw, 192), strict=True))
    if crew:
        state.update(zip(CREW, struct.unpack_from("<13i", state_raw, 216), strict=True))
    if len(state_raw) >= 280:
        state.update(zip(ADDED, struct.unpack_from("<3i", state_raw, 268), strict=True))
    metro = (pkg / "diagnostics" / "metro.json").is_file()
    if metro:
        require(len(state_raw) == 656, "capture missing 0.8 road geometry readback")
        state.update(zip(ROAD, struct.unpack_from("<2i", state_raw, 158*4), strict=True))
    if len(state_raw) >= 288:
        state.update(zip(LOCAL, struct.unpack_from("<2i", state_raw, 280), strict=True))
    require(state["phase"] == 2 and not state["fault"] and not state["late_frames"]
            and state["request"] == state["reply"] == manifest["video"]["published_frames"]
            # Two 30 Hz frames read the controls for each worker tick.
            and (0 <= 2*state["tick"] - manifest["input_accounting"]["controls_reads"] <= 1 or reset_control)
            and box_raw[0] == box_raw[1] and not box_raw[2],
            f"{name}: fault, pending work or missed deadline {state}, box {box_raw[:5].hex()}")
    gp = manifest["devices"]["ps1.gpu"]
    require(gp["gp0_st018"] and gp["triangles"] and gp["display_reads"], "no ST018 geometry")
    version = int(roster["board_id"].removeprefix("idea0002-full-v"))
    lanes = PACKED | LOCAL_PACKED if version >= 13 else PACKED
    if version >= 11:
        pvr = manifest["devices"]["dreamcast.pvr2_clx2"]
        require(pvr["frames"] and pvr["pixels_read"] and manifest["video"]["native_width"] == 640
                and manifest["video"]["native_height"] == 480, "no 640x480 PVR display")
    mirror = mirror_counters(manifest) if version >= 14 else None
    sprites = ta = None
    if version >= 15 and not read(pkg / "diagnostics" / "course.manifest.json")["fixture"]:
        sprites = sprite_counters(manifest)
        if version >= 16:
            ta = ta_counters(manifest, pkg)
    samples = {s["publication"]: s["sha256"] for s in manifest["video"]["samples"]}
    frames = {s["publication"]: s["file"] for s in manifest["video"]["samples"]}
    trace = evidence / "trace.jsonl"
    require(sha256(trace.read_bytes()).hexdigest() == manifest["artifacts"]["trace_sha256"],
            "trace hash mismatch")
    calls = defaultdict(list)
    controls = []
    outputs = defaultdict(list)
    ticks = []
    with trace.open("rb") as stream:
        for raw in stream:
            entry = json.loads(raw)
            if entry["op"] in ("m68k_mbox_cmd", "m68k_to_z80_cmd", "m68k_to_nes_cmd",
                               "worker_mbox_ack", "z80_mbox_ack", "nes_mbox_ack"):
                calls[entry["device"]].append(entry)
            if entry["op"] == "controls_read" and entry["master"] == ARM:
                controls.append(entry["value"])
            if entry["op"] == "spc_port_write":
                ticks.append(entry["value"])
            if entry["device"] in AUDIO.values() and entry["op"].endswith("_write"):
                outputs[entry["device"]].append((entry["address"], entry["value"]))
    schedule = read(out / ("idle.json" if name == "idle" else "attack.json"))
    expected = [0]
    for event in schedule["events"]:
        if event["value"] != expected[-1]:
            expected.append(event["value"])
    require(controls[-len(expected):] == expected, f"{name}: controls observed as {controls}")
    jobs = {}
    for slot, (job, cpu) in enumerate((JOBS | CREW if crew else JOBS).items()):
        idx = slot if slot < 16 else slot + 240
        if job in ("wind", "delta"):
            # The one-way 2600 return latch and the SH-4 shared RAM are not
            # tagged mailboxes. The ARM60 records the first 256 accepted ticks.
            offset = 0 if job == "wind" else 2
            log = extra[0][:4*min(256, state["tick"])]
            require(log and (state["tick"] > 256 or log[-4+offset+1] == state[job]),
                    f"{name}: missing secondary telemetry {job}")
            count = len(jobs["gear"]["commands"])
            if job == "wind":
                controller = manifest["devices"]["board.bridge_2600_to_m68k"]
                require(controller["acks_by_m68k"] == controller["reads_by_m68k"] == count
                        and count <= controller["writes_from_2600"] <= count+1,
                        f"{name}: inconsistent wind ACK count")
            else:
                require(manifest["devices"]["board.sh4_reset_ctrl"]["releases"] == count,
                        f"{name}: SH-4 release count mismatch")
            require(box_raw[48+idx] == box_raw[64+idx] == box_raw[0]
                    and state[job] == box_raw[80+idx] == box_raw[32+idx] & 63,
                    f"{name}: unconsumed secondary reply {job}")
            jobs[job] = dict(port="board.bridge_2600_to_m68k" if job == "wind" else "dreamcast.main_ram_16m",
                             commands=list(log[offset::4]), replies=list(log[offset+1::4]))
            continue
        port = next(m["target_id"] for m in chips[cpu]["maps"]
                    if m["target_id"].startswith("board.bridge_m68k_to_"))
        geometry = []
        if metro and job in ROAD_PORTS:
            role = ROAD_PORTS[job]
            pairs, geometry = decode_road(calls[port], cpu, role, box_raw, state[role], name == role)
            jobs[role] = dict(port=port, commands=[p[0] for p in geometry], replies=[p[1] for p in geometry],
                              request_events=[p[2] for p in geometry], reply_events=[p[3] for p in geometry],
                              worst_ns=max(p[4] for p in geometry))
        else:
            pairs = decode(calls[port], cpu)
        counters = manifest["devices"][port]
        require(len(pairs) + len(geometry) == counters["host_writes"] == counters["dev_writes"]
                and (len(pairs) == state["tick"] + 1 or reset_control)
                and len(pairs) % 256 == box_raw[0] == box_raw[48+idx] == box_raw[64+idx],
                f"{name}: missing or duplicate reply from {cpu}")
        require(box_raw[0x20+idx] & 63 == pairs[-1][1], f"{name}: unconsumed final reply {cpu}")
        jobs[job] = dict(port=port, commands=[p[0] for p in pairs], replies=[p[1] for p in pairs],
                         request_events=[p[2] for p in pairs], reply_events=[p[3] for p in pairs],
                         worst_ns=max(p[4] for p in pairs))
        if version >= 12 and job in lanes:
            role, shift = lanes[job]
            jobs[role] = {**jobs[job], "replies": [p[1] >> shift for p in pairs]}
            jobs[job]["replies"] = [p[1] & ((1 << shift) - 1) for p in pairs]
        if job in state:
            require(state[job] == jobs[job]["replies"][-1], f"{name}: uncommitted reply {cpu}")
    stems = manifest["audio"]["stems"]
    coprocessor = None
    if version >= 12:
        for i, role in enumerate(("gate_pulse", "urgency")):
            req, ack, result = extra[1+i]
            row = jobs[role]
            require(req == ack and req & 63 == row["commands"][-1]
                    and req & 192 == (64 if len(row["commands"]) % 2 else 128)
                    and result == row["replies"][-1] == state[role],
                    f"{name}: broken secondary exchange {role}")
        gpf, readback, _, _, mask = struct.unpack("<5I", extra[3])
        coprocessor = manifest["devices"][GTE]
        count = sum(1 for x in jobs["gte"]["commands"] if 0 < x < 63)
        require(gpf == 0x4b90043d and readback == 0x480fb000
                and mask == (0x31ef0000 if name == "gte" else 0x31ef0030)
                and coprocessor["commands"] == coprocessor["reads"] == count > 0
                and coprocessor["writes"] == count * 2 and coprocessor["cycles"] == count * 5
                and state["gte"] == jobs["gte"]["replies"][-1],
                f"{name}: COP2 command consumption mismatch")
    if version >= 13:
        for i, role in enumerate(LOCAL):
            req, ack, result, _ = extra[4+i]
            row = jobs[role]
            require(req & 63 == row["commands"][-1] and req & 192 == ack & 192
                    and req & 192 == (64 if len(row["commands"]) % 2 else 128)
                    and ((ack & 63) >> (3 if role == "closing" else 0)) == row["replies"][-1] == state[role]
                    and (name == role or result == state[role]), f"{name}: failed {role} local exchange")
    require(all(not s["dropped_samples"] for s in stems.values()), "truncated audio capture")
    if MUSIC["lead"] in chips:
        require(len(ticks) == len(jobs["gear"]["commands"]) and
                all(ack == ticks[-1] for ack in box_raw[0x301:0x305]) and len(box_raw) >= 773,
                "unacknowledged music tick")
        edges = [v for old,v in zip([0]+ticks, ticks) if v != old]
        for suffix, cpu in (("aica", MUSIC["pulse"]), ("sat68k", MUSIC["chords"])):
            events = calls["board.bridge_m68k_to_" + suffix]
            require([e["value"] for e in events if e["master"] == BRIDGE] == ticks
                    and [e["value"] for e in events if e["master"] == cpu] == edges,
                    f"unpaired note on {cpu}")
        spc = manifest["masters"][MUSIC["lead"]]
        require(spc["spc_port_writes"] == len(edges), "missing SPC700 voice acknowledgment")
        # SPC700 writes the S-DSP through ARAM-mapped registers. Its internal
        # events appear as device counters rather than generic bus trace rows.
        outputs[AUDIO["lead"]] = [spc["sdsp_reg_writes"], spc["sdsp_kon_events"]]
    return dict(manifest=digest(manifest), host=sha256((pkg / machine.CLI).read_bytes()).hexdigest(),
                config=digest(config), data=data,
                lock=manifest["lock_sha256"], input=manifest["input_sha256"], controls=controls,
                programs={k: v["program"]["sha256"] for k, v in chips.items()},
                instructions={k: m["instructions"] for k, m in manifest["masters"].items()},
                state=state, jobs=jobs, frames=samples, files=frames, gpu=gp, coprocessor=coprocessor, mirror=mirror, sprites=sprites, ta=ta,
                pcm=manifest["audio"]["mix"]["wav_sha256"],
                music=ticks, nonzero={k: stems[v]["nonzero_samples"] for k,v in AUDIO.items() if v in stems},
                stems={k: stems[v]["wav_sha256"] for k, v in AUDIO.items() if v in stems},
                writes={k: digest(outputs[v]) for k, v in AUDIO.items()})


def difference(a, b):
    """Index of the first changed value. Length differences alone do not count."""
    return next((i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y), None)


def picture_changes(base, changed, job, out):
    """Exclude a different 6507 wind sample as the cause of a picture change."""
    wind = base["jobs"].get("wind")
    def pixels(record, folder, n):
        raw = (out / folder / "frames" / record["files"][n]).read_bytes()
        require(sha256(raw).hexdigest() == record["frames"][n], "sampled frame hash mismatch")
        header, size, depth, rgb = raw.split(b"\n", 3)
        require(header == b"P6" and depth == b"255" and size in (b"640 480", b"320 240"),
                "unexpected sampled picture format")
        return rgb
    changed_wind = changed["jobs"].get("wind")
    for n, frame in sorted(base["frames"].items()):
        if n not in changed["frames"] or frame == changed["frames"][n]:
            continue
        # The ARM displays two frames per worker tick. The free-running LFSR
        # can see a different ACK time even if all race inputs agree.
        if wind and job != "wind":
            tick = (n-1)//2
            if tick >= len(wind["replies"]):
                continue
            if wind["replies"][tick] != changed_wind["replies"][tick]:
                if job != "rescue" or out is None:
                    continue
                # The full-viewport recovery wash changes most RGB bytes.
                # The 33 sparse rain triangles cannot cover half the picture.
                a, b = pixels(base, "run-base", n), pixels(changed, "run-" + job, n)
                if sum(x != y for x, y in zip(a, b, strict=True)) <= len(a)//2:
                    continue
        yield n


def compare(base, idle, changed, job, out=None):
    """Require workload isolation, varying source inputs and a downstream change."""
    cpu = TARGETS[job]
    firmware = JOBS["turn"] if job == "gte" else cpu
    require(base["programs"].keys() == changed["programs"].keys()
            and {k for k, v in base["programs"].items() if changed["programs"][k] != v} == {firmware},
            f"{job}: must alter only the target program")
    require(all(base[k] == changed[k] for k in ("host", "lock", "data", "input", "controls", "config")),
            f"{job}: different workload")
    a, b = base["state"], changed["state"]
    stable = ["tick", "frame", "keys", "elapsed_ticks", "phase"]
    if job not in ("boost", "throttle", "gear", "slip"):
        stable += ["distance", "speed_kmh", "lateral", "hits"]
    require(all(a[k] == b[k] for k in stable), f"{job}: unrelated state changed {stable}")
    if job in ROAD:
        source, destination, prediction = ROAD_ROUTES[job]
        for other in (*LOCAL, *ROAD):
            if other != job:
                require(base["jobs"][other]["replies"] == changed["jobs"][other]["replies"],
                        f"{job}: unrelated lane {other} changed")
    else:
        source, destination = ROUTES[job]
        prediction = PREDICT[job]
    trigger = {"throttle": "30 Hz controls", "view": "30 Hz frame request",
               "wind": "68000 ACK", "gte": "R3000A GPF", "delta": "SH-4 release"}.get(job, "batch request")
    evidence = dict(cpu=cpu, intervention=job, predicted=prediction, stable=stable,
                    trigger=trigger, source_inputs=source, consumer=destination)
    if job in {"turn", "gte"} and base.get("coprocessor"):
        other = "gte" if job == "turn" else "turn"
        require(base["jobs"][other]["replies"] == changed["jobs"][other]["replies"]
                and base["coprocessor"] == changed["coprocessor"], f"{job}: unrelated COP2 lane changed")
    for role, entry in base["jobs"].items():
        require(len(entry["commands"]) == len(changed["jobs"][role]["commands"]),
                f"{job}: command count drift on {role}")
    if job in JOBS or job in CREW or job in ADDED or job in LOCAL or job in ROAD or job == "bridge":
        role = "engine" if job == "bridge" else job
        target = base["jobs"][role]
        field = "commands" if job == "bridge" else "replies"
        index = difference(target[field], changed["jobs"][role][field])
        control = idle["jobs"][role]
        require(index is not None and any(x != y for x,y in zip(target[field], control[field])),
                f"{job}: output independent of intervention or driver")
        # Skip reset and mute transactions when looking for a real sensor
        # response. Their gear command is 0 or 63. Wind and delta logs already
        # contain only live ticks. A 6507 request is an ACK edge with no data.
        gear = idle["jobs"].get("gear")
        live = None if role in ("wind", "delta") or not gear else gear["commands"]
        paired = zip(target["commands"], control["commands"], target[field], control[field])
        sample = next((dict(index=i, source=x, alternate_source=y, output=p, alternate_output=q)
                       for i, (x, y, p, q) in enumerate(paired)
                       if (not live or live[i] not in (0, 63)) and p != q and (job == "wind" or x != y)), None)
        require(sample, f"{job}: no driver-dependent sensor response")
        evidence["alternate_input"] = sample
        if job != "bridge":
            require(target["commands"][:index+1] == changed["jobs"][role]["commands"][:index+1],
                    f"{job}: upstream command diverged before intervention")
        evidence.update(first_index=index, source=target["commands"][index],
                        before=target[field][index], after=changed["jobs"][role][field][index])
        if "request_events" in target:
            evidence.update(request_event=target["request_events"][index], reply_event=target["reply_events"][index])
    if job in {"throttle", "gear", "rpm", "view", "shake", "lights", "boost", "flame",
               "warning", "turn", "gate", "shift"} | (CREW.keys() - {"pace"}) | ADDED.keys() | LOCAL.keys() | ROAD.keys():
        differences = list(picture_changes(base, changed, job, out))
        require(differences and base["frames"] != idle["frames"], f"{job}: no picture change")
        evidence.update(first_changed_publication=differences[0], changed_samples=len(differences))
    sound = {"gear": "engine", "rpm": "engine", "bridge": "engine", "skid": "tires"}.get(job, job)
    if sound in AUDIO:
        require(all(base[k][sound] != changed[k][sound] for k in ("writes", "stems"))
                and base["pcm"] != changed["pcm"], f"{job}: no confirmed sound change")
        evidence.update(changed_stem=AUDIO[sound])
    if job in MUSIC:
        arrangement = next((i for i, x in enumerate(base["music"]) if 193 <= x <= 255), None)
        require(base["music"] == changed["music"] and base["music"] != idle["music"]
                and base["stems"][job] != idle["stems"][job] and base["nonzero"][job] > 0
                and changed["nonzero"][job] == 0, f"{job}: no dynamic or isolated music response")
        require(arrangement is not None and all(x <= 192 for x in idle["music"]),
                f"{job}: no RPM-driven arrangement detected")
        evidence.update(completed=len(base["music"])-1, nonzero_samples=base["nonzero"][job],
                        arrangement_change=arrangement, first_accent=base["music"][arrangement])
    if job == "rival":
        require(a["opponent_distance"] > b["opponent_distance"], "rival progress unchanged")
        evidence.update(before_q8=a["opponent_distance"], after_q8=b["opponent_distance"])
    if job == "pace":
        require(a["traffic"] != b["traffic"], "unchanged traffic position")
        evidence.update(before_q8=a["traffic"], after_q8=b["traffic"])
    if job in {"boost", "throttle", "slip"}:
        require(a["distance"] != b["distance"] and a["distance"] > idle["state"]["distance"],
                "travel unchanged")
        evidence.update(before_q8=a["distance"], after_q8=b["distance"])
    return evidence


def measured(effect):
    """Human-readable observations for one successful intervention."""
    facts = []
    if "first_changed_publication" in effect:
        facts.append(f'frame {effect["first_changed_publication"]}')
    if "changed_stem" in effect:
        facts.append(effect["changed_stem"].split(".")[-1] + " and mix")
    if "before_q8" in effect:
        facts.append(f'{effect["before_q8"]/256:.2f} to {effect["after_q8"]/256:.2f} m')
    return ", ".join(facts)


def check(out, jobs):
    base, repeat, idle = (observe(out, name) for name in ("base", "repeat", "idle"))
    require(base == repeat, "identical replay failed determinism test")
    require(all(base[k] == idle[k] for k in ("programs", "data", "lock", "host", "config"))
            and base["input"] != idle["input"], "idle control must change only input")
    if {"shake", "impact"} & set(jobs):
        require(base["state"]["hits"] > 0, "replay did not reach the wall")
    measurements = {}
    for job in jobs:
        variant = observe(out, job)
        effect = compare(base, idle, variant, job, out)
        holder = JOBS["turn"] if job == "gte" else TARGETS[job]
        effect.update(manifest=variant["manifest"], held_image=variant["programs"][holder], holder=holder)
        measurements[TARGETS[job]] = effect
        print(job, effect["predicted"], "PASS", flush=True)
    roster = read(out / "base" / "processors.json")
    info = roster["counts"]
    info.update(executing=len(base["instructions"]) + int(bool(base["coprocessor"])),
                firmware_executing=len(base["instructions"]), command_executing=int(bool(base["coprocessor"])),
                consumed=len(measurements),
                causally_verified=len(measurements))
    result = dict(schema_version="nsfu.causal.v1", counts=info, programs=base["programs"], data=base["data"],
                  instructions=base["instructions"], coprocessor=base["coprocessor"],
                  board=base["lock"], executable=base["host"],
                  manifests=dict(base=base["manifest"], repeat=repeat["manifest"], idle=idle["manifest"]),
                  input=base["input"], controls=base["controls"], state=base["state"],
                  configuration=base["config"], results=measurements)
    if base["mirror"]:
        result["mirror"] = base["mirror"]
    if base["sprites"]:
        result["sprites"] = base["sprites"]
    if base["ta"]:
        result["pvr2_ta"] = base["ta"]
    for role, cpu in (JOBS | CREW | ADDED | LOCAL).items():
        if cpu in measurements:
            record = base["jobs"][measurements[cpu]["intervention"]]
            measurements[cpu].update(port=record["port"], completed=len(record["replies"]),
                                     max_response_ns=record.get("worst_ns"))
    for cpu, calls in ((ARM, base["state"]["tick"]), (ST, base["state"]["reply"]),
                       (BRIDGE, len(base["jobs"]["engine"]["replies"]))):
        if cpu in measurements:
            measurements[cpu]["completed"] = calls
    if GTE in measurements:
        measurements[GTE].update(completed=base["coprocessor"]["reads"],
                                 command_stream="ps1.main_ram_2m:0x70 GPF / 0x74 MFC2 RGB2")
    save(out / "causal.json", result)
    lines = ["# Processor replay evidence", "", f'Board {roster["board_id"]}, {STOP_US/1e6:g} guest seconds.',
             "", "| Processor | Instructions | Completed | Intervention | Observed effect |",
             "| --- | ---: | ---: | --- | --- |"]
    for row in roster["processors"]:
        cpu = row["instance_id"]
        rec = measurements.get(cpu, {})
        effect = measured(rec) if rec else "unverified" if row["program"] else row["status"]
        instructions = "via R3000A" if cpu == GTE and base["coprocessor"] else f'{base["instructions"].get(cpu, 0):,}'
        lines.append(f'| {cpu} | {instructions} | {rec.get("completed", "-")} '
                     f'| {rec.get("intervention", "—")} | {effect} |')
    with (out / "causal.md").open("x", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(json.dumps(info))


def main():
    global STOP_US
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--fixture", action="store_true")
    group.add_argument("--data", type=Path)
    ap.add_argument("--basic", action="store_true")
    revision = ap.add_mutually_exclusive_group()
    revision.add_argument("--v10", action="store_true")
    revision.add_argument("--v12", action="store_true")
    revision.add_argument("--v13", action="store_true")
    revision.add_argument("--v14", action="store_true")
    revision.add_argument("--v15", action="store_true")
    revision.add_argument("--v16", action="store_true")
    revision.add_argument("--v17", action="store_true")
    revision.add_argument("--v18", action="store_true")
    revision.add_argument("--v19", action="store_true")
    revision.add_argument("--v20", action="store_true")
    ap.add_argument("--music", action="store_true", help="include the three board music players")
    ap.add_argument("--ensemble", action="store_true", help="include music players and additional accents")
    ap.add_argument("--crew", action="store_true", help="include the secondary race workers")
    ap.add_argument("--records", action="store_true", help="enable the records guest with blank private RAM")
    ap.add_argument("--boothush", type=Path)
    ap.add_argument("--exe", type=Path, help="use one specific emulator build for all runs")
    ap.add_argument("--parallel", type=int, choices=(1, 2, 3), default=1)
    ap.add_argument("--seconds", type=int, choices=range(5, 60), default=15, metavar="5..59",
                    help="guest time plus 220 ms to settle (230 ms for v16 through v18 game data, 232 ms for v19 and v20)")
    ap.add_argument("--only", nargs="+", choices=tuple(TARGETS))
    ap.add_argument("--analyze", action="store_true", help="inspect an existing, unreported capture")
    opts = ap.parse_args()
    # Observe the same frame at +30 ms with TA data. +20 ms can land
    # between the ST018 reply and the ARM60 publishing the HUD and car.
    # V19 and v20 hold every frame until +30 ms, and the next starts at +33.3.
    settle = 232_000 if opts.v19 or opts.v20 else 230_000 if (opts.v16 or opts.v17 or opts.v18) and opts.data else 220_000
    STOP_US = opts.seconds * 1_000_000 + settle
    vector = opts.v13 or opts.v14 or opts.v15 or opts.v16 or opts.v17 or opts.v18 or opts.v19 or opts.v20
    require(not vector or opts.crew, "v13 through v20 require --crew for Jaguar control")
    require(not opts.records or (vector and opts.data), "--records requires --data with v13 through v20")
    enabled = [*CORE, *(MUSIC if opts.music or opts.ensemble else ()), *(CREW if opts.crew else ()),
               *(ADDED if opts.v12 or vector else ()), *(LOCAL if vector else ())]
    out, jobs = opts.out.resolve(), opts.only or enabled
    if (opts.v16 or opts.v17 or opts.v18 or opts.v19 or opts.v20) and opts.data:
        enabled = [*enabled, *ROAD]
    require(set(jobs) <= set(enabled), "missing optional worker group")
    require(len({TARGETS[j] for j in jobs}) == len(jobs), "use a single intervention per processor")
    require(len(set(jobs)) == len(jobs), "duplicate intervention")
    if opts.analyze:
        package = out / "base"
        version = next((v for v in (10, 12, 13, 14, 15, 16, 17, 18, 19, 20) if getattr(opts, f"v{v}")), 11)
        require(read(package / "processors.json")["board_id"] == f"idea0002-full-v{version}",
                "capture uses a different board revision")
        require(opts.records == (package / "diagnostics" / "records.json").is_file(),
                "capture uses a different records option")
    if not opts.analyze:
        out.mkdir(parents=True)
        replay(out / "attack.json", False, opts.crew)
        replay(out / "idle.json", True, opts.crew)
        base = build(out, "base", opts)
        def capture(name):
            print("Running", name, flush=True)
            pkg = base if name in ("repeat", "idle") else build(out, name, opts)
            run(out, pkg, name)
        run(out, base, "base")
        snapshot = observe(out, "base")
        print(snapshot["state"], flush=True)
        print("Reply maxima", {k: max(v["replies"]) for k, v in snapshot["jobs"].items()}, flush=True)
        with ThreadPoolExecutor(max_workers=opts.parallel) as pool:
            list(pool.map(capture, ("repeat", "idle", *jobs)))
    check(out, jobs)


if __name__ == "__main__":
    main()
