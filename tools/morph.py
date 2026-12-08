#!/usr/bin/env python3
"""The "morph" look: each frame laid over a fading echo of the frames before it, drifting slightly inward.

Usage: morph.py IN.mp4 OUT.mp4 [--feedback 0.86] [--zoom 0.996] [--audio TRACK.flac] [--size 1920x1080]

out[t] = (1 - k) * in[t] + k * zoom_in(out[t-1])   (k = feedback; zoom < 1 samples a slightly smaller centre, so the
echo creeps inward). With --audio, k follows the music: louder passages shorten the echo (k toward 0.80), quiet ones
lengthen it (toward 0.92), measured as short-term loudness per video frame. Output has no audio; Concat adds it.
"""
import argparse, subprocess
import numpy as np


def loudness_curve(path, fps, n):
    import soundfile as sf
    x, sr = sf.read(path, always_2d=True); x = x.mean(axis=1)
    hop = sr / fps; win = int(sr * 0.4)
    rms = np.array([np.sqrt(np.mean(x[max(0, int(i * hop) - win):int(i * hop) + 1] ** 2) + 1e-12) for i in range(n)])
    db = 20 * np.log10(rms); lo, hi = np.percentile(db, 10), np.percentile(db, 95)
    return np.clip((db - lo) / max(hi - lo, 1e-6), 0, 1)


def main():
    a = argparse.ArgumentParser(); a.add_argument("inp"); a.add_argument("out")
    a.add_argument("--feedback", type=float, default=0.86); a.add_argument("--zoom", type=float, default=0.996)
    a.add_argument("--audio"); a.add_argument("--size", default="1920x1080"); a.add_argument("--fps", type=float, default=30)
    o = a.parse_args(); W, H = map(int, o.size.split("x"))
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", o.inp],
                               capture_output=True, text=True).stdout)
    n = int(dur * o.fps)
    k = np.full(n, o.feedback) if not o.audio else 0.92 - 0.12 * loudness_curve(o.audio, o.fps, n)
    src = subprocess.Popen(["ffmpeg", "-v", "error", "-i", o.inp, "-vf",
                            f"fps={o.fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    dst = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(o.fps),
                            "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", o.out],
                           stdin=subprocess.PIPE)
    # inward drift: sample from a centre box (zoom) of the previous output, resized back up (nearest-free bilinear via index math)
    ys = (np.arange(H) - H / 2) / o.zoom + H / 2; xs = (np.arange(W) - W / 2) / o.zoom + W / 2  # zoom<1 shrinks the echo toward the centre
    y0 = np.clip(ys.astype(int), 0, H - 2); x0 = np.clip(xs.astype(int), 0, W - 2)
    fy = (ys - y0)[:, None, None].astype(np.float32); fx = (xs - x0)[None, :, None].astype(np.float32)
    prev = None; i = 0
    while True:
        b = src.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            break
        f = np.frombuffer(b, np.uint8).reshape(H, W, 3).astype(np.float32)
        if prev is None:
            prev = f
        else:
            p = prev
            z = (p[y0][:, x0] * (1 - fy) * (1 - fx) + p[y0 + 1][:, x0] * fy * (1 - fx)
                 + p[y0][:, x0 + 1] * (1 - fy) * fx + p[y0 + 1][:, x0 + 1] * fy * fx)
            kk = k[min(i, n - 1)]
            prev = (1 - kk) * f + kk * z
        dst.stdin.write(prev.clip(0, 255).astype(np.uint8).tobytes()); i += 1
    dst.stdin.close(); dst.wait(); src.wait()
    print("frames", i)


if __name__ == "__main__":
    main()
