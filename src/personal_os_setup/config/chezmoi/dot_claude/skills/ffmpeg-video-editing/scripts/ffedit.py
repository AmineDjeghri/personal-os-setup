#!/usr/bin/env python3
"""Cut time ranges out of a video and burn timed captions into it with ffmpeg (standard library only).

    ffedit.py probe   <video>
    ffedit.py cut     <video> <out> --remove 0:08-1:12 --remove 2min21-2min54 [--crf 18] [--preset medium]
    ffedit.py caption <video> <out> --text "77-81=Opening the dashboard" --text "133-137=Saving" [--font F]
    ffedit.py frame   <video> <seconds> <out.png>

Times accept seconds (72.5), 1:12 or 1:02:03, and 1min12 / 1m12s / 2min21. Both editing commands re-encode
(a stream copy would snap cuts to the nearest keyframe) and refuse to overwrite an existing output; `--dry-run`
prints the ffmpeg command without running it. Nothing is installed.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FONTS = (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
)
TIME = re.compile(r"(?:(\d+)h)?(?:(\d+)(?:min|m))?(?:(\d+(?:\.\d+)?)s?)?")
DRAWTEXT_HELP = (
    "this ffmpeg has no drawtext filter (Homebrew's default formula is built without freetype). "
    "Switching to the homebrew-ffmpeg/ffmpeg tap replaces the installed ffmpeg: ask the user first."
)


def parse_time(text: str) -> float:
    """Seconds from `72.5`, `1:12`, `1:02:03`, `1min12`, `1m12s` or `1h2m3s`."""
    s = text.strip().lower().replace(" ", "")
    if ":" in s:
        parts = s.split(":")
        if len(parts) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
            raise ValueError(f"bad time {text!r}")
        seconds = 0.0
        for p in parts:
            seconds = seconds * 60 + float(p)
        return seconds
    found = TIME.fullmatch(s)
    if not s or not found or not any(found.groups()):
        raise ValueError(f"bad time {text!r}")
    h, m, sec = (float(g) if g else 0.0 for g in found.groups())
    return h * 3600 + m * 60 + sec


def parse_range(text: str) -> tuple[float, float]:
    """`START-END` as two times, END after START."""
    if text.count("-") != 1:
        raise ValueError(f"range {text!r} must look like START-END")
    start, end = (parse_time(p) for p in text.split("-"))
    if end <= start:
        raise ValueError(f"range {text!r} ends before it starts")
    return start, end


def keep_segments(duration: float, remove: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The complement of the removed ranges: clamped to the video, merged when they overlap."""
    cuts: list[list[float]] = []
    for start, end in sorted(remove):
        if start >= duration:
            raise ValueError(f"range {start:g}-{end:g} starts after the end of the video ({duration:g}s)")
        end = min(end, duration)
        if cuts and start <= cuts[-1][1]:
            cuts[-1][1] = max(cuts[-1][1], end)
        else:
            cuts.append([start, end])
    keep, cursor = [], 0.0
    for start, end in cuts:
        if start - cursor > 0.01:
            keep.append((cursor, start))
        cursor = end
    if duration - cursor > 0.01:
        keep.append((cursor, duration))
    if not keep:
        raise ValueError("the removed ranges cover the whole video")
    return keep


def cut_graph(segments: list[tuple[float, float]], has_audio: bool) -> str:
    """The trim + concat filtergraph for the kept segments (audio only when the file has audio)."""
    parts, joined = [], ""
    for i, (a, b) in enumerate(segments):
        parts.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
        joined += f"[v{i}]"
        if has_audio:
            parts.append(f"[0:a]atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[a{i}]")
            joined += f"[a{i}]"
    out = "[outv][outa]" if has_audio else "[outv]"
    parts.append(f"{joined}concat=n={len(segments)}:v=1:a={1 if has_audio else 0}{out}")
    return ";".join(parts)


def parse_caption(text: str) -> tuple[float, float, str]:
    """`START-END=caption text` (the text may contain `=`)."""
    span, sep, caption = text.partition("=")
    if not sep or not caption.strip():
        raise ValueError(f"caption {text!r} must look like START-END=text")
    start, end = parse_range(span)
    return start, end, caption.strip()


def caption_filters(captions: list[tuple[float, float, str]], files: list[Path], font: str, size: int, margin: int) -> str:
    """One drawtext per caption, gated on the output timeline; the text comes from a file (no escaping)."""
    font = font.replace("\\", "/")
    return ",".join(
        f"drawtext=fontfile='{font}':textfile='{path.as_posix()}':fontsize={size}:fontcolor=white:box=1:"
        f"boxcolor=black@0.6:boxborderw=20:x=(w-text_w)/2:y=h-th-{margin}:enable='between(t,{a:.3f},{b:.3f})'"
        for (a, b, _), path in zip(captions, files, strict=True)
    )


def probe(path: Path) -> dict:
    """Duration, size and whether there is an audio stream."""
    if not shutil.which("ffprobe"):
        raise SystemExit("ffprobe not found: ffmpeg is not installed")
    run = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(path)],
        capture_output=True, text=True, check=False,
    )
    if run.returncode:
        raise SystemExit(f"ffprobe failed on {path}: {run.stderr.strip()}")
    info = json.loads(run.stdout)
    streams = info.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video:
        raise SystemExit(f"{path} has no video stream")
    return {
        "duration": float(info["format"]["duration"]), "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "width": int(video.get("width", 0)), "height": int(video.get("height", 0)),
    }


def has_drawtext() -> bool:
    """True when this ffmpeg build can draw text."""
    run = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True, check=False)
    return " drawtext " in run.stdout


def execute(cmd: list[str], dry_run: bool) -> None:
    """Print the command, then run it unless --dry-run."""
    print(shlex.join(cmd))
    if not dry_run and subprocess.run(cmd, check=False).returncode:
        raise SystemExit("ffmpeg failed")


def check_output(src: Path, dst: Path, force: bool) -> None:
    """Refuse to write onto the source or onto an existing file."""
    if dst.resolve() == src.resolve():
        raise SystemExit("the output must differ from the input")
    if dst.exists() and not force:
        raise SystemExit(f"{dst} already exists (use --force to overwrite)")


def report(dst: Path, expected: float) -> None:
    """Compare the real output length with the expected one (catches arithmetic mistakes)."""
    got = probe(dst)["duration"]
    flag = "ok" if abs(got - expected) <= 0.6 else "MISMATCH: re-check the ranges"
    print(f"output {got:.2f}s, expected {expected:.2f}s: {flag}")
    if flag != "ok":
        raise SystemExit(1)


def encode_args(args: argparse.Namespace) -> list[str]:
    """Video settings shared by both editing commands (yuv420p keeps QuickTime and browsers happy)."""
    return ["-c:v", "libx264", "-crf", str(args.crf), "-preset", args.preset, "-pix_fmt", "yuv420p"]


def cmd_probe(args: argparse.Namespace) -> int:
    info = probe(args.video)
    print(json.dumps({**info, "drawtext": has_drawtext()}, indent=2))
    return 0


def cmd_cut(args: argparse.Namespace) -> int:
    check_output(args.video, args.out, args.force)
    info = probe(args.video)
    segments = keep_segments(info["duration"], [parse_range(r) for r in args.remove])
    print("keeping: " + ", ".join(f"{a:.2f}-{b:.2f}" for a, b in segments))
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y", "-i", str(args.video), "-filter_complex", cut_graph(segments, info["has_audio"]), "-map", "[outv]"]
    cmd += ["-map", "[outa]"] if info["has_audio"] else []
    cmd += encode_args(args) + (["-c:a", "aac"] if info["has_audio"] else []) + [str(args.out)]
    execute(cmd, args.dry_run)
    if not args.dry_run:
        report(args.out, sum(b - a for a, b in segments))
    return 0


def cmd_caption(args: argparse.Namespace) -> int:
    check_output(args.video, args.out, args.force)
    if not has_drawtext():
        raise SystemExit(DRAWTEXT_HELP)
    font = args.font or next((f for f in FONTS if Path(f).is_file()), None)
    if not font:
        raise SystemExit("no font found: pass --font /path/to/font.ttf")
    info = probe(args.video)
    captions = [parse_caption(t) for t in args.text]
    work = Path(tempfile.mkdtemp(prefix="ffedit-"))
    files = []
    for i, (_, _, text) in enumerate(captions):
        files.append(work / f"caption{i}.txt")
        files[-1].write_text(text, encoding="utf-8")
    size = args.fontsize or max(18, round(info["width"] / 56))
    graph = caption_filters(captions, files, font, size, args.margin or max(20, round(info["height"] / 16)))
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y", "-i", str(args.video), "-vf", graph] + encode_args(args) + ["-c:a", "copy", str(args.out)]
    execute(cmd, args.dry_run)
    if not args.dry_run:
        report(args.out, info["duration"])
    return 0


def cmd_frame(args: argparse.Namespace) -> int:
    check_output(args.video, args.out, args.force)
    execute(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{parse_time(args.seconds):.3f}", "-i", str(args.video), "-frames:v", "1", "-update", "1", str(args.out)], args.dry_run)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def edit(name: str, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.add_argument("video", type=Path)
        p.set_defaults(fn=fn)
        return p

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("out", type=Path)
        p.add_argument("--crf", type=int, default=18)
        p.add_argument("--preset", default="medium")
        p.add_argument("--force", action="store_true", help="overwrite an existing output")
        p.add_argument("--dry-run", action="store_true", help="print the ffmpeg command only")

    edit("probe", cmd_probe, help="duration, size, audio, drawtext support")
    p = edit("cut", cmd_cut, help="remove time ranges and keep the rest")
    common(p)
    p.add_argument("--remove", action="append", required=True, metavar="START-END", help="range to remove (repeatable)")
    p = edit("caption", cmd_caption, help="burn timed captions (output timeline)")
    common(p)
    p.add_argument("--text", action="append", required=True, metavar="START-END=TEXT", help="caption (repeatable)")
    p.add_argument("--font", help="font file (a default is looked up per platform)")
    p.add_argument("--fontsize", type=int, help="default: video width / 56")
    p.add_argument("--margin", type=int, help="pixels above the bottom edge (default: height / 16)")
    p = edit("frame", cmd_frame, help="save one frame, to check an overlay or a cut")
    p.add_argument("seconds")
    p.add_argument("out", type=Path)
    p.add_argument("--force", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    try:
        return args.fn(args)
    except ValueError as error:
        raise SystemExit(f"error: {error}") from error


if __name__ == "__main__":
    sys.exit(main())
