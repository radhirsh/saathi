"""Cut the raw recording into the final demo: normal speed, except while the orange
"sped up · model thinking" badge is on screen, which plays N times faster.

The waits are found from the video itself (badge colour), so frame drops during
recording cannot shift them. Usage: python scripts/edit_demo.py RAW.webm OUT.mp4 [--speed 8]
"""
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

    segs, cur = [], a.start
    for s, e in waits:
        segs.append((cur, s, 1))
        segs.append((s, e, a.speed))
        cur = e
    segs.append((cur, None, 1))
    # cut each segment to its own file (one input feeding many trims overflows ffmpeg's buffers at 1080p)
    import tempfile
    from pathlib import Path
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
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", a.out], check=True)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
