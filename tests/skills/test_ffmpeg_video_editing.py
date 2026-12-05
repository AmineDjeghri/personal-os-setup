"""ffmpeg-video-editing: time parsing, keep-segment maths and filtergraphs offline; real edits when ffmpeg exists."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

scripts = (
    Path(__file__).resolve().parents[2]
    / "src/personal_os_setup/config/chezmoi/dot_claude/skills/ffmpeg-video-editing/scripts"
)
sys.path.insert(0, str(scripts))

import ffedit  # noqa: E402


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("72.5", 72.5),
        ("1:12", 72),
        ("1:02:03", 3723),
        ("2min21", 141),
        ("1m12s", 72),
        ("1h2m3s", 3723),
        ("90s", 90),
        ("0:08", 8),
    ],
)
def test_parse_time(text, seconds):
    assert ffedit.parse_time(text) == seconds


@pytest.mark.parametrize("text", ["", "abc", "1:2:3:4", "1:x", "min", "-5"])
def test_parse_time_rejects_nonsense(text):
    with pytest.raises(ValueError, match="bad time"):
        ffedit.parse_time(text)


def test_parse_range_needs_two_ordered_times():
    assert ffedit.parse_range("0:08-1:12") == (8, 72)
    for bad in ("5", "1-2-3", "5-3", "4-4"):
        with pytest.raises(ValueError, match="range"):
            ffedit.parse_range(bad)


def test_keep_segments_is_the_complement():
    assert ffedit.keep_segments(10, [(2, 4), (6, 7.5)]) == [(0, 2), (4, 6), (7.5, 10)]


def test_keep_segments_merges_overlaps_and_clamps():
    assert ffedit.keep_segments(10, [(3, 5), (2, 4), (8, 99)]) == [(0, 2), (5, 8)]


def test_keep_segments_edges():
    assert ffedit.keep_segments(10, [(0, 3)]) == [(3, 10)]
    with pytest.raises(ValueError, match="whole video"):
        ffedit.keep_segments(10, [(0, 10)])
    with pytest.raises(ValueError, match="after the end"):
        ffedit.keep_segments(10, [(12, 14)])


def test_cut_graph_with_and_without_audio():
    segs = [(0, 2), (5, 8)]
    video_only = ffedit.cut_graph(segs, has_audio=False)
    assert "[0:a]" not in video_only
    assert video_only.endswith("[v0][v1]concat=n=2:v=1:a=0[outv]")
    both = ffedit.cut_graph(segs, has_audio=True)
    assert "atrim=start=5.000:end=8.000" in both
    assert both.endswith("[v0][a0][v1][a1]concat=n=2:v=1:a=1[outv][outa]")


def test_parse_caption_keeps_equals_in_text():
    assert ffedit.parse_caption("1-3=Hello: a=b, c") == (1, 3, "Hello: a=b, c")
    for bad in ("1-3", "1-3=  ", "x=y"):
        with pytest.raises(ValueError, match="caption|time|range"):
            ffedit.parse_caption(bad)


def test_caption_filters_use_text_files_and_the_output_timeline(tmp_path):
    graph = ffedit.caption_filters(
        [(1, 3, "a"), (5, 7, "b")], [tmp_path / "c0.txt", tmp_path / "c1.txt"], "/f/a.ttf", 30, 20
    )
    assert graph.count("drawtext=") == 2
    assert f"textfile='{(tmp_path / 'c0.txt').as_posix()}'" in graph
    assert "enable='between(t,5.000,7.000)'" in graph


def test_output_guards(tmp_path):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    src.write_bytes(b"x")
    with pytest.raises(SystemExit, match="differ"):
        ffedit.check_output(src, src, force=True)
    out.write_bytes(b"y")
    with pytest.raises(SystemExit, match="already exists"):
        ffedit.check_output(src, out, force=False)
    ffedit.check_output(src, out, force=True)


needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not installed"
)


def make_clip(path, audio):
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=duration=6:size=320x180:rate=25"]
    cmd += ["-f", "lavfi", "-i", "sine=duration=6", "-shortest", "-c:a", "aac"] if audio else []
    subprocess.run([*cmd, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)


@needs_ffmpeg
@pytest.mark.parametrize("audio", [True, False])
def test_cut_real_clip(tmp_path, audio):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    make_clip(src, audio)
    assert (
        ffedit.main(
            [
                "cut",
                str(src),
                str(out),
                "--remove",
                "1-2",
                "--remove",
                "4-5",
                "--crf",
                "30",
                "--preset",
                "ultrafast",
            ]
        )
        == 0
    )
    info = ffedit.probe(out)
    assert info["has_audio"] is audio
    assert abs(info["duration"] - 4) < 0.6


@needs_ffmpeg
def test_cut_dry_run_writes_nothing(tmp_path, capsys):
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    make_clip(src, audio=False)
    assert ffedit.main(["cut", str(src), str(out), "--remove", "1-2", "--dry-run"]) == 0
    assert not out.exists()
    assert "concat=n=2" in capsys.readouterr().out


@needs_ffmpeg
def test_caption_real_clip(tmp_path):
    if not ffedit.has_drawtext() or not any(Path(f).is_file() for f in ffedit.FONTS):
        pytest.skip("this ffmpeg or machine cannot draw text")
    src, out = tmp_path / "in.mp4", tmp_path / "out.mp4"
    make_clip(src, audio=True)
    assert (
        ffedit.main(
            [
                "caption",
                str(src),
                str(out),
                "--text",
                "1-3=Hello: world, a=b",
                "--crf",
                "30",
                "--preset",
                "ultrafast",
            ]
        )
        == 0
    )
    assert abs(ffedit.probe(out)["duration"] - 6) < 0.6
    frame = tmp_path / "frame.png"
    assert ffedit.main(["frame", str(out), "2", str(frame)]) == 0
    assert frame.stat().st_size > 0
