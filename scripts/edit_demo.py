"""Cut the raw recording into the final demo: normal speed, except while the orange
"sped up · model thinking" badge is on screen, which plays N times faster.

The waits are found from the video itself (badge colour), so frame drops during
recording cannot shift them. Usage: python scripts/edit_demo.py RAW.webm OUT.mp4 [--speed 8]

With --sounds DIR (000.mp3, 001.mp3 ... in the order they played) the sounds are laid on the
video where they really played: the page flashes a magenta marker in the top-left corner the
moment each sound starts, so frame drops cannot shift the audio either. The marker is painted out.
"""
import json
from pathlib import Path
import argparse
import subprocess

import imageio_ffmpeg

FPS = 10  # sampling rate for badge detection


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("out")
    ap.add_argument("--speed", type=int, default=8)
    ap.add_argument("--start", type=float, default=0.6, help="seconds to cut from the start (page load)")
    ap.add_argument("--sounds", help="folder of sounds in play order (000.mp3, 001.mp3, ...)")
    a = ap.parse_args()
    ff = imageio_ffmpeg.get_ffmpeg_exe()

    # average colour of the badge area, one RGB pixel per sampled frame
    px = subprocess.run([ff, "-loglevel", "error", "-i", a.raw, "-vf",
                         f"fps={FPS},crop=120:14:iw-150:24,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                        capture_output=True, check=True).stdout
    hot = [px[i] > 150 and px[i + 2] < 100 for i in range(0, len(px) - 2, 3)]  # orange: high red, low blue
    waits, s = [], None
    for i, h in enumerate(hot + [False]):
        if h and s is None:
            s = i / FPS
        elif not h and s is not None:
            if i / FPS - s > 1.5:
                waits.append((s + 0.4, i / FPS - 0.4))
            s = None
    print("waits:", [(round(x, 1), round(y, 1)) for x, y in waits])

    onsets = []
    if a.sounds:
        mk = subprocess.run([ff, "-loglevel", "error", "-i", a.raw, "-vf", "fps=25,crop=8:8:2:2,scale=1:1",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        on = [mk[i] > 200 and mk[i + 1] < 90 and mk[i + 2] > 200 for i in range(0, len(mk) - 2, 3)]
        onsets = []
        for i in range(len(on)):
            if on[i] and (i == 0 or not on[i - 1]) and not (onsets and i / 25 - onsets[-1] < 1.0):
                onsets.append(i / 25)  # a dropped frame can split one marker in two: merge within 1 s
        sound_files = sorted(Path(a.sounds).glob("*.mp3"))
        print("sound markers:", [round(t, 1) for t in onsets], "| sounds:", len(sound_files))
        if len(onsets) != len(sound_files):
            raise SystemExit(f"found {len(onsets)} sound markers for {len(sound_files)} sounds")

    segs, cur = [], a.start
    for s, e in waits:
        segs.append((cur, s, 1))
        segs.append((s, e, a.speed))
        cur = e
    segs.append((cur, None, 1))
    # cut each segment to its own file (one input feeding many trims overflows ffmpeg's buffers at 1080p)
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="saathi_cut_"))
    files = []
    for i, (s, e, k) in enumerate(segs):
        f = tmp / f"seg{i:02d}.mp4"
        cmd = [ff, "-y", "-loglevel", "error", "-ss", f"{s:.2f}"] + (["-to", f"{e:.2f}"] if e else []) + \
              ["-i", a.raw, "-vf", f"setpts=PTS/{k},fps=30,format=yuv420p", "-c:v", "libx264", "-crf", "20",
               "-preset", "medium", "-an", str(f)]
        # -to with input -ss is absolute input time in recent ffmpeg; keep it simple and correct with -t instead
        if e:
            cmd[cmd.index("-to"):cmd.index("-to") + 2] = ["-t", f"{e - s:.2f}"]
        subprocess.run(cmd, check=True)
        files.append(f)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{f.as_posix()}'\n" for f in files))
    silent = tmp / "video.mp4"
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", str(silent)], check=True)

    if not a.sounds:
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(silent), "-c", "copy", "-movflags", "+faststart", a.out],
                       check=True)
    else:
        def out_time(t):  # raw time -> time in the edited video
            acc = 0.0
            for s, e, k in segs:
                end = e if e is not None else float("inf")
                if t < s:
                    return acc
                if t < end:
                    return acc + (t - s) / k
                acc += (end - s) / k
            return acc
        cmd = [ff, "-y", "-loglevel", "error", "-i", str(silent)]
        for f in sound_files:
            cmd += ["-i", str(f)]
        mix = [f"[{i + 1}:a]aresample=48000,adelay={int(out_time(t) * 1000)}:all=1[s{i}]" for i, t in enumerate(onsets)]
        mix.append("".join(f"[s{i}]" for i in range(len(sound_files))) + f"amix=inputs={len(sound_files)}:normalize=0:duration=longest[aud]")
        # paint out the sync marker with the colour just beside it
        mix.append("[0:v]drawbox=x=0:y=0:w=12:h=12:color=0xFDF1DC:t=fill[vid]")
        cmd += ["-filter_complex", ";".join(mix), "-map", "[vid]", "-map", "[aud]", "-c:v", "libx264", "-crf", "20",
                "-preset", "medium", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", a.out]
        subprocess.run(cmd, check=True)
        print("sounds at:", [round(out_time(t), 1) for t in onsets])
    print("wrote", a.out)


if __name__ == "__main__":
    main()
