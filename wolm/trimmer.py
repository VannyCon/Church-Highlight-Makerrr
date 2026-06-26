"""Video trimming utilities using ffmpeg/ffprobe."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from wolm.ffmpeg_util import ensure_ffmpeg_on_path, ffmpeg_env, find_ffprobe_executable


class FFmpegNotFoundError(RuntimeError):
    pass


def _require_ffmpeg() -> str:
    try:
        return ensure_ffmpeg_on_path()
    except RuntimeError as exc:
        raise FFmpegNotFoundError(str(exc)) from exc


def _require_ffprobe() -> str:
    probe = find_ffprobe_executable()
    if probe:
        ensure_ffmpeg_on_path()
        return probe
    raise FFmpegNotFoundError(
        "ffprobe not found (comes with ffmpeg). "
        "Install via: winget install ffmpeg"
    )


def get_duration(path: Path) -> float:
    ffprobe = _require_ffprobe()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True, env=ffmpeg_env())
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def trim_media(
    in_path: Path,
    start_sec: float,
    end_sec: float,
    out_path: Path,
) -> Path:
    ffmpeg = _require_ffmpeg()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.1, end_sec - start_sec)

    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        str(start_sec),
        "-i",
        str(in_path),
        "-t",
        str(duration),
        "-c",
        "copy",
        "-avoid_negative_ts",
        "make_zero",
        str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, env=ffmpeg_env())
    if result.returncode != 0:
        cmd_reencode = [
            ffmpeg,
            "-y",
            "-ss",
            str(start_sec),
            "-i",
            str(in_path),
            "-t",
            str(duration),
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-preset",
            "fast",
            str(out_path),
        ]
        result = subprocess.run(cmd_reencode, capture_output=True, text=True, env=ffmpeg_env())
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg trim failed: {result.stderr[-500:]}")

    return out_path


def format_timestamp(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
