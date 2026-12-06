#!/usr/bin/env python3
"""Render a .cast into a clip a video editor can drop on a timeline.

The canvas is exact and the frame rate constant. Type is as large as the
canvas allows (agg draws cols+2 by rows+1 cells of 0.6 x 1.4 font-size px);
the terminal is centred and padded with the theme's own background, so there
is no scaling blur and no visible seam.

Usage:
  render_clip.py IN.cast OUT.mp4 [--size 1920x1080] [--fps 30] [--theme github-dark]
                 [--hold 2] [--speed 1] [--idle 2] [--select SEL] [--font-size PX]

--font-size may only go below the fitted size; the frame is never scaled.
  render_clip.py --self-test

Needs agg, ffmpeg and ffprobe on PATH. Exit codes: 0 = ok, 2 = error.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile


def cast_size(path):
    """(cols, rows) from an asciicast v2 or v3 header."""
    with open(path, encoding="utf-8") as f:
        header = json.loads(f.readline())
    term = header.get("term") if isinstance(header, dict) else None
    size = term if isinstance(term, dict) else header  # v3 nests the size, v2 has it on top
    try:
        cols, rows = int(size.get("cols") or size["width"]), int(size.get("rows") or size["height"])
    except (AttributeError, KeyError, TypeError, ValueError):
        raise ValueError(
            f"{path}: first line is not an asciicast header with a terminal size"
        ) from None
    return cols, rows


def fit_font(cols, rows, width, height):
    """Largest whole font size whose agg frame fits the canvas."""
    return int(min(width / ((cols + 2) * 0.6), height / ((rows + 1) * 1.4)))


def run(*argv):
    proc = subprocess.run(argv, capture_output=True, check=False)
    if proc.returncode:
        tail = proc.stderr.decode(errors="replace").strip()[-400:]
        raise RuntimeError(f"{argv[0]} failed: {tail}")
    return proc.stdout


def self_test():
    assert fit_font(72, 18, 1920, 1080) == 40  # 1776x1064 inside 1920x1080
    assert fit_font(100, 30, 1920, 1080) == 24, "a wide cast must come out small"
    assert fit_font(42, 33, 1080, 1920) == 40
    with tempfile.TemporaryDirectory() as d:
        for name, header in (
            ("v3.cast", {"version": 3, "term": {"cols": 72, "rows": 18}}),
            ("v2.cast", {"version": 2, "width": 72, "height": 18}),
        ):
            path = os.path.join(d, name)
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps(header) + "\n")
            assert cast_size(path) == (72, 18), name
        for bad in ('[0.1, "o", "x"]', '{"version": 3, "term": null}', '{"version": 3}'):
            with open(path, "w", encoding="utf-8") as f:
                f.write(bad + "\n")
            try:
                cast_size(path)
            except ValueError as e:
                assert "asciicast header" in str(e), e
            else:
                raise AssertionError(f"accepted header {bad}")
    print("self-test OK")


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("input", nargs="?", help="source .cast")
    p.add_argument("output", nargs="?", help="destination .mp4")
    p.add_argument("--size", default="1920x1080", help="canvas WxH, even numbers")
    p.add_argument("--fps", type=int, default=30, help="constant frame rate of the host video")
    p.add_argument("--theme", default="github-dark", help="agg theme name or custom hex list")
    p.add_argument("--hold", type=float, default=2, help="seconds the last frame stays up")
    p.add_argument("--speed", type=float, default=1, help="playback multiplier")
    p.add_argument("--idle", type=float, default=2, help="cap on any pause, in seconds")
    p.add_argument("--select", help="agg selector, e.g. marker:ask..marker:done")
    p.add_argument("--font-size", type=int, help="smaller type than the fitted size (px)")
    p.add_argument("--self-test", action="store_true", help="run the built-in verification suite")
    args = p.parse_args()
    if args.self_test:
        self_test()
        return 0
    if not (args.input and args.output):
        p.error("usage: IN.cast OUT.mp4")
    size = re.fullmatch(r"(\d+)x(\d+)", args.size.lower())
    if not size:
        p.error("--size must look like 1920x1080")
    width, height = int(size[1]), int(size[2])
    if width % 2 or height % 2:
        p.error("--size must use even numbers (yuv420p)")
    # agg accepts speed 0 and writes an hours-long GIF; non-finite values encode garbage.
    limits = {"speed": (0.05, 50), "hold": (0, 600), "idle": (0.05, 600), "fps": (1, 120)}
    for name, (low, high) in limits.items():
        value = getattr(args, name)
        if not (math.isfinite(value) and low <= value <= high):
            p.error(f"--{name} must be between {low} and {high}")

    cols, rows = cast_size(args.input)
    fitted = fit_font(cols, rows, width, height)
    font = args.font_size or fitted
    if not 8 <= font <= fitted:
        raise RuntimeError(
            f"{font}px type does not fit: a {cols}x{rows} cast on {args.size} takes 8-{fitted}px"
            if fitted >= 8
            else f"a {cols}x{rows} cast cannot be drawn legibly on {args.size}"
        )
    with tempfile.TemporaryDirectory() as tmp:
        gif = os.path.join(tmp, "clip.gif")
        agg = ["agg", "-q", "--font-size", str(font), "--theme", args.theme]
        agg += ["--fps-cap", str(args.fps), "--speed", str(args.speed)]
        agg += ["--idle-time-limit", str(args.idle), "--last-frame-duration", str(args.hold)]
        if args.select:
            agg += ["--select", args.select]
        run(*agg, args.input, gif)
        # Pad with the colour agg actually drew, so any theme (custom ones too) stays seamless.
        probe = ["ffmpeg", "-v", "error", "-i", gif, "-frames:v", "1", "-vf", "crop=1:1:0:0"]
        background = run(*probe, "-f", "rawvideo", "-pix_fmt", "rgb24", "-").hex()
        vf = (
            f"fps={args.fps},"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x{background},format=yuv420p"
        )
        encode = ["-c:v", "libx264", "-crf", "18", "-an", "-movflags", "+faststart"]
        run("ffmpeg", "-v", "error", "-y", "-i", gif, "-vf", vf, *encode, args.output)

    fields = "stream=codec_name,pix_fmt,width,height,r_frame_rate:format=duration"
    show = ["-select_streams", "v:0", "-show_entries", fields, "-of", "json"]
    info = json.loads(run("ffprobe", "-v", "error", *show, args.output))
    stream = info["streams"][0]
    got = tuple(stream[k] for k in ("codec_name", "pix_fmt", "width", "height", "r_frame_rate"))
    want = ("h264", "yuv420p", width, height, f"{args.fps}/1")
    if got != want:
        raise RuntimeError(f"clip does not match the request: got {got}, want {want}")
    seconds = float(info["format"]["duration"])
    print(
        f"OK {args.output} {width}x{height} {args.fps}fps {seconds:.1f}s "
        f"- {cols}x{rows} cells at {font}px on #{background}"
    )
    if font < min(width, height) / 36:
        print(
            f"WARNING: {font}px type is small on a {width}x{height} canvas - "
            "re-author or re-record at fewer columns and rows for marketing-size type",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, RuntimeError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(2)
