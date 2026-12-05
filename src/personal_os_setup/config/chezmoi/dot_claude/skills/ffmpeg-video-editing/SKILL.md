---
name: ffmpeg-video-editing
description: Cut time ranges out of a video and burn timed text captions into it with ffmpeg. Use when asked to trim or remove sections by timestamp, or to put on-screen text over a video at given times.
metadata:
  hermes:
    origin: repo:personal-os-setup
    tags: [ffmpeg, video, trim, cut, captions, drawtext]
---

# ffmpeg video editing

Two jobs: **cut** (remove time ranges, keep the rest) and **caption** (timed text over the picture). Both
re-encode: a stream copy snaps cuts to the nearest keyframe, so it never lands on the asked timestamp.
`scripts/ffedit.py` (standard library plus ffmpeg) does the error-prone parts; resolve its path relative to
this skill directory.

## Workflow

1. **Probe first**: `python3 scripts/ffedit.py probe in.mp4` prints duration, size, whether there is an audio
   stream and whether this ffmpeg can draw text. Never assume audio: a filtergraph that names a missing audio
   stream fails with "matches no streams". The script handles both cases.
2. **Restate the request before encoding.** Give back the ranges the user wants *removed* and the segments that
   will be *kept*; the script prints the kept segments too. For captions, propose the exact wording unless
   they gave final text. Changing either is cheap now and costs a full encode later.
3. **Ask when it is ambiguous**: a new list that could replace or extend the previous one; caption times
   on the original or on the edited timeline (captions use the **output** timeline, so after a cut, remap).
4. **Run** (see the commands below). Long files take minutes: run in the background and poll.
5. **Verify**: `cut` and `caption` compare the real output length with the expected one and fail on a mismatch.
   Then look at the result: `ffedit.py frame out.mp4 <seconds> frame.png` for a time inside each caption and
   one outside, and read the image. Do not claim an overlay looks right unseen.

## Commands

```bash
python3 scripts/ffedit.py cut in.mp4 out.mp4 --remove 0:08-1:12 --remove 2min21-2min54
python3 scripts/ffedit.py caption in.mp4 out.mp4 --text "77-81=Opening the dashboard" --text "133-137=Saving"
python3 scripts/ffedit.py frame out.mp4 79 frame.png
```

Times: `72.5`, `1:12`, `1:02:03`, `1min12`, `1m12s`. Ranges are `START-END`; overlapping removals merge and
ranges are clamped to the video. `--dry-run` prints the ffmpeg command without running it, `--crf 18` and
`--preset medium` are the quality/speed defaults (raise `--crf` or use `veryfast` for a quick draft), and an
existing output is never overwritten without `--force`. Captions need a font (`--font`; a default is looked
up on macOS, Linux and Windows) and scale with the video width (`--fontsize`, `--margin` override).

## Gotchas

- **`No such filter: 'drawtext'`**: Homebrew's default `ffmpeg` is built without freetype/fontconfig.
  The fix, `brew tap homebrew-ffmpeg/ffmpeg`, `brew uninstall ffmpeg`, `brew install
  homebrew-ffmpeg/ffmpeg/ffmpeg`, replaces the installed build: confirm with the user first, like any package change.
- **Caption text** goes through a text file, so colons, commas, quotes and `=` need no escaping.
- **Output** uses `yuv420p`, which plays the same in QuickTime, browsers and VLC. If a file looks corrupt in
  one player only, that is almost always a colour-tag decoding quirk: compare with `ffprobe` and a second
  player before blaming the encode.
- **Reported artifact at a timestamp of the edited file**: its timeline was shifted by the cuts. Add the
  removed durations before it to get the original timestamp, then pull a short burst of frames
  (`-vf fps=5` over a few seconds) from both files; a single `-frames:v 1` grab can miss a one-frame glitch.
- **Without the script** (an unusual graph): chain `trim=start=S:end=E,setpts=PTS-STARTPTS` per kept segment
  (plus `atrim`/`asetpts` with audio) into `concat=n=N:v=1:a=1`, and one `drawtext` per caption with
  `enable='between(t,S,E)'`.
