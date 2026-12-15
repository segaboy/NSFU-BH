# SPDX-License-Identifier: Apache-2.0
"""Deliver a second 19.8 MB version of a large BootHush MP4."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

LIMIT = 19_800_000
NO_WINDOW = getattr(subprocess,"CREATE_NO_WINDOW",0)


def run(*args):
    return subprocess.check_output(args,timeout=300,creationflags=NO_WINDOW)


def probe(path):
    return json.loads(run("ffprobe","-v","error","-show_entries",
        "stream=codec_type,width,height,r_frame_rate,nb_frames,duration,bit_rate:format=duration",
        "-of","json",path))


def audio_hash(path):
    return run("ffmpeg","-nostdin","-v","error","-i",path,"-map","0:a:0","-c","copy","-f","hash","-")


def compact(source):
    source=Path(source).resolve(strict=True)
    if source.stat().st_size<=LIMIT:
        return None
    dest=source.with_name(source.stem+"-19.8MB.mp4")
    if dest.exists():
        raise FileExistsError(dest)
    meta=probe(source)
    seconds=float(meta["format"]["duration"])
    video,audio=meta["streams"]
    if (video["codec_type"],audio["codec_type"])!=("video","audio") or not .1<seconds<=65:
        raise ValueError("expected a short BootHush capture")
    rate=int(((LIMIT-115000)*8/seconds-float(audio["bit_rate"]))/1000)
    if rate<=0:
        raise ValueError("insufficient room for stream")
    with tempfile.TemporaryDirectory(dir=source.parent) as folder:
        tmp=Path(folder)
        cmd=["ffmpeg","-nostdin","-v","error","-n","-i",source,"-map","0:v:0",
             "-c:v","libx264","-preset","medium","-threads","5","-pix_fmt","yuv420p",
             "-passlogfile",tmp/"stats"]
        run(*cmd,"-b:v",f"{rate}k","-pass","1","-an","-f","null",os.devnull)
        for i in range(4):
            path=tmp/f"encode{i}.mp4"
            run(*cmd,"-b:v",f"{rate}k","-pass","2","-map","0:a:0","-c:a","copy",
                "-movflags","+faststart",path)
            gap=LIMIT-path.stat().st_size
            if 8<=gap<350000:
                break
            rate+=int((gap-75000)*8/seconds/1000)
        else:
            raise ValueError("rate control outside tolerance")
        # Legal ISO BMFF free space makes the byte count exact.
        with path.open("ab") as stream:
            stream.write(struct.pack(">I4s",gap,b"free"))
            stream.write(bytes(gap-8))
        new=probe(path)
        expected=["width","height","r_frame_rate","nb_frames","duration"]
        if any(video[k]!=new["streams"][0][k] for k in expected) or path.stat().st_size!=LIMIT:
            raise ValueError("unexpected image format or length")
        if audio_hash(path)!=audio_hash(source):
            raise ValueError("audio changed")
        run("ffmpeg","-nostdin","-v","error","-xerror","-i",path,"-f","null",os.devnull)
        path.rename(dest)
    return dest


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source",type=Path)
    print(compact(cli.parse_args().source))
