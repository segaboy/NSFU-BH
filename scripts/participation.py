# SPDX-License-Identifier: Apache-2.0
"""Conservative whole-board activity audit for a local, unmodified film replay."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re
from replay import require, dump, sha
import nsfu_machine as machine


def classify(chip, data):
    key=chip["instance_id"]
    if chip["backend_kind"]=="unimplemented":
        return "unsupported", "No backend"
    if key in data["masters"]:
        n=data["masters"][key]["instructions"]
        if n: return "firmware", f"{n:,} retired"
    v=data["devices"].get(key,{})
    if chip["backend_kind"].startswith("raster_") and v.get("commands") and v.get("result_reads"):
        count=v.get("dma_bytes") or v["output_samples"]
        unit="DMA bytes" if v.get("dma_bytes") else "samples"
        return "raster", f"{v['commands']:,} commands, {count:,} {unit}, {v['result_reads']:,} result reads"
    if key in ("genesis.addon_svp","snes.addon_dsp1","snes.addon_cx4","snes.addon_spc7110") and v.get("ops_executed"):
        return "math", f"{v['ops_executed']:,} proximity commands"
    if key=="ps1.gte_cop2" and v.get("commands") and v.get("reads"):
        return "commands", f"{v['commands']:,} commands, {v['reads']:,} reads"
    if key in data["audio"]["stems"]:
        stem=data["audio"]["stems"][key]
        if stem["nonzero_samples"] and stem["gain_q8"] and not stem["dropped_samples"]:
            return "audio", f"{stem['nonzero_samples']:,} nonzero samples"
    if key in data["memory_banks"]:
        b=data["memory_banks"][key]
        if b["reads"]:
            return "memory", f"{b['reads']:,} reads, {b['writes']:,} writes"
    if key=="ps1.gpu" and v.get("display_reads") and v.get("pixels_written"):
        return "display", f"{v['pixels_written']:,} pixels written"
    if key=="sega32x.vdp_315_5781" and v.get("output_pixels") and v.get("swaps"):
        return "display", f"{v['swaps']:,} swaps, {v['output_pixels']:,} output pixels"
    if key=="saturn.vdp2" and v.get("frames") and v.get("visible_pixels") and v.get("register_writes"):
        return "display", f"{v['frames']:,} scans, {v['visible_pixels']:,} opaque samples"
    if key=="saturn.vdp1" and v.get("sprites") and v.get("swaps") and v.get("visible_pixels"):
        return "display", f"{v['sprites']:,} sprites, {v['swaps']:,} swaps, {v['visible_pixels']:,} visible pixels"
    if key=="dreamcast.pvr2_clx2" and v.get("frames") and v.get("pixels_read"):
        if chip["backend_kind"]=="pvr2_ta":
            if not all(v.get(f) for f in ("ta_renders","ta_triangles","ta_pixels","ta_visible_pixels",
                    "ta_texture_reads","ta_dma_words","ta_fifo_words")):
                return "unproven", "Missing polygon activity"
            return "display", (f"{v['ta_renders']:,} renders, {v['ta_triangles']:,} triangles, "
                               f"{v['ta_visible_pixels']:,} visible pixels")
        return "display", f"{v['frames']:,} frames"
    if data.get("board_id") in machine.AUX_BOARDS:
        # Report only transfers that completed. Configuration alone cannot
        # demonstrate that the mapped cartridge data reached the program.
        observed={
            "board.audio_mixer": ("mix", "nonzero_samples"),
            "board.display_compositor": ("display", "frames"),
            "board.bank_sel_m68k_xfer": ("bus", "writes"),
            "dreamcast.tmu0": ("timer", "reads"),
            "atari2600.riot_6532": ("input", "io_reads"),
            "atari2600.tia_co10444": ("display", "wsync_writes", "scanlines_rendered"),
            "genesis.vdp_315_5313": ("display", "ctrl_writes", "data_writes"),
            "snes.addon_dsp2": ("cartridge", "commands", "data_reads"),
            "snes.addon_sdd1": ("cartridge", "ops_executed"),
            "snes.addon_srtc": ("timer", "writes", "reads"),
            "snes.addon_obc1": ("cartridge", "indexed_writes", "packed_writes", "reads"),
            "gameboy.addon_mbc3": ("cartridge", "rom_reads", "ram_writes", "ram_reads"),
            "gameboy.addon_mbc7": ("cartridge", "rom_reads", "tilt_reads", "eeprom_reads", "eeprom_writes"),
            "nes.addon_mmc3": ("cartridge", "bank_writes"),
            "ps1.mdec": ("video", "squares", "words_out")
        }
        if key in observed:
            category,*required=observed[key]
            if any(v.get(f) for f in ("blocked_reads","blocked_writes","rejected","aborted","invalid_writes")):
                return "unproven", "Rejected transaction"
            if key=="nes.addon_mmc3" and not all(
                    data["memory_banks"].get("nes.mmc3_"+bank,{}).get("reads")
                    for bank in ("prg_rom_256k","chr_rom_128k","prg_ram_8k")):
                return "unproven", "Missing MMC3 bus transfers"
            if all(v.get(f) for f in required):
                return category, ", ".join(f"{v[f]:,} {f}" for f in required)
        if key=="ps1.dma":
            words=[v.get(channel,{}).get("words",0) for channel in ("mdec_in","mdec_out","gpu")]
            if all(words): return "bus", "{:,} words to the decoder, {:,} from it, {:,} to the GPU".format(*words)
        if key in ("board.bridge_m68k_to_3do","board.bridge_m68k_to_st018"):
            if not v.get("dev_reads") or not v.get("host_reads"):
                return "unproven", "Incomplete duplex link"
    if key=="board.play_controls" and data["input_accounting"]["controls_reads"]:
        return "input", f"{data['input_accounting']['controls_reads']:,} reads"
    if key.startswith("board."):
        for f,g in (("host_writes","dev_writes"),("writes_from_2600","acks_by_m68k")):
            if v.get(f) and v.get(g):
                return "bridge", f"{v[f]:,} {f}, {v[g]:,} {g}"
        for field in ("transactions","releases"):
            if v.get(field): return "bus", f"{v[field]:,} {field}"
    return "unproven", "No qualifying observation"


def audit(pkg,film):
    read=lambda path:json.loads(path.read_bytes())
    data=read(film/"result.json")
    summary=read(film/"summary.json")
    manifest=summary.get("manifest","nsfu.images.json")
    require(re.fullmatch(r"nsfu\.images\.json|Dr(ift|ag)Course\.images\.json|courses/\d{4}\.json",manifest),
            "unknown race manifest")
    images,folder=read(pkg/manifest),(pkg/manifest).parent
    lock=read(pkg/(images["board_id"]+".lock.json"))
    require(data["status"]=="guest_time_limit" and not data["trace"]["dropped"],"incomplete run")
    require(data["board_id"]==images["board_id"]==lock["board_id"] and
            data["lock_sha256"]==images["board_lock_sha256"]==lock["lock_sha256"],"board mismatch")
    require(summary["host_sha256"]==sha(pkg/machine.CLI),"different executable")
    expect=Counter((x["target_id"],x.get("offset",0),sha(folder/x["path"])) for x in images["images"])
    found=Counter((x["target_id"],x["offset"],x["sha256"]) for x in data["guest_image_segments"])
    require(expect==found, "film and package segments differ")
    require(data["audio"]["mix"]["nonzero_samples"] and data["video"]["published_frames"],
            "record --film with working audio and video")
    rows=[]
    for chip in sorted(lock["instances"],key=lambda x:x["instance_id"]):
        state,detail=classify(chip,data)
        rows.append(dict(id=chip["instance_id"],role=chip["role"],observation=state,detail=detail))
    parts={machine.BOARD20:255,machine.BOARD21:255,machine.BOARD22:257}
    require(len({r["id"] for r in rows})==len(rows)==parts.get(data["board_id"],254),"incomplete or duplicate census")
    totals=Counter(r["observation"] for r in rows)
    observed=len(rows)-totals["unproven"]-totals["unsupported"]
    dump(film/"participation.json",dict(board=data["board_id"],lock=data["lock_sha256"],
         replay=sha(film/"result.json"),observed=observed,counts=dict(totals),rows=rows))
    table=["# Whole-board activity","",
           f"{observed} of {len(rows)} IDs have a measured signal in this replay.",
           "An observed signal alone cannot establish causal use. Unproven includes missing counters.",
           "", "| Instance | Role | Observation | Signal |","| --- | --- | --- | --- |"]
    table.extend("| {id} | {role} | {observation} | {detail} |".format(**x) for x in rows)
    (film/"participation.md").write_text("\n".join(table)+"\n",encoding="utf-8")
    print(observed,"observed",dict(totals))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package",type=Path)
    parser.add_argument("film",type=Path)
    args=parser.parse_args()
    audit(args.package,args.film)
